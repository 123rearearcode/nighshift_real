"""Night Shift studio: runs the four-role AI pipeline against the Nightshift Godot project.

It reads the project's own rules and plan (AGENTS.md, STABILISATION.md, HANDOFF.md,
docs/roadmap.json, the newest CHANGELOG entry), makes the change on a new branch, and opens a
DRAFT pull request for human review. It never merges and never pushes to main.

Roles and their order are unchanged: Manager -> Designer -> Programmer -> Reviewer.
If a provider fails, the next ranked provider takes over the same role.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from crewai import Agent, Task, Crew, Process, LLM
from crewai.tools import tool

# ---------------------------------------------------------------------------
# 0. Locations and environment
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parents[2]  # the Godot project root (the git repo)
RUNS_DIR = Path(os.getenv("STUDIO_RUNS_DIR", PROJECT_ROOT.parent / "studio_runs"))  # outside the repo
INBOX = PROJECT_ROOT / "daily_directives.txt"
DEFAULT_DIRECTIVE = "Work the next task marked 'next' in docs/roadmap.json, following AGENTS.md exactly."

for candidate in (PROJECT_ROOT / ".env", PROJECT_ROOT.parent / ".env"):
    if candidate.exists():
        load_dotenv(candidate, override=True)
        break

os.environ.pop("GOOGLE_API_KEY", None)  # the studio uses GEMINI_API_KEY only

KEYS = {
    "gemini": os.getenv("GEMINI_API_KEY", "").strip(),
    "openai": os.getenv("OPENAI_API_KEY", "").strip(),
    "anthropic": os.getenv("ANTHROPIC_API_KEY", "").strip(),
}

MODELS = {
    "gemini": os.getenv("GEMINI_MODEL", "gemini/gemini-3.8-flash"),
    "openai": os.getenv("OPENAI_MODEL", "openai/gpt-5.6-terra"),
    "anthropic": os.getenv("ANTHROPIC_MODEL", "anthropic/claude-opus-5-5"),
}

RETRIES_PER_PROVIDER = 2
RETRY_DELAY_SECONDS = 20
NON_RETRYABLE_MARKERS = ("404", "401", "NOT_FOUND", "UNAUTHENTICATED", "PERMISSION_DENIED")

# ---------------------------------------------------------------------------
# 1. Roles, routes and project guard-rails
# ---------------------------------------------------------------------------
ROLE_ROUTES = {
    "manager":     ["gemini", "anthropic", "openai"],   # team manager: runs how the team works, picks the task
    "visionary":   ["openai", "gemini", "anthropic"],   # thinks ahead, outside-the-box ideas
    "designer":    ["openai", "gemini", "anthropic"],   # gameplay designer and balancer
    "art_director": ["gemini", "openai", "anthropic"],  # art bot: art plan for the task
    "art_polish":  ["gemini", "anthropic", "openai"],   # art polish and coherence manager
    "programmer":  ["anthropic", "openai", "gemini"],   # writes the code (Claude)
    "bug_checker": ["anthropic", "openai", "gemini"],   # finds real bugs
    "performance": ["openai", "gemini", "anthropic"],   # performance tester: whoever has tokens left
    "reviewer":    ["anthropic", "openai", "gemini"],   # boss: reviews everything (stronger Claude model)
    "archivist":   ["anthropic", "gemini", "openai"],   # archivist and antiquarian: run record
}

# Per-role model overrides. The programmer uses a lighter Claude model; the boss uses the main Claude model.
STAGE_MODELS = {
    "programmer": {"anthropic": os.getenv("PROGRAMMER_ANTHROPIC_MODEL", "anthropic/claude-sonnet-5-5")},
}

ROLES = {
    "manager": {
        "role": "Team Manager (COO)",
        "goal": "Run how the team works: choose one roadmap task that fits the directive and write a technical brief for it.",
        "backstory": "You are a meticulous project manager. You follow AGENTS.md and the roadmap, and you never start work reserved for another agent.",
    },
    "visionary": {
        "role": "Visionary",
        "goal": "Think ahead and propose bold, outside-the-box ideas for the art and gameplay of the chosen task.",
        "backstory": "You are a general thinker who looks past the brief. You offer ideas as options and never decide them for the team.",
    },
    "designer": {
        "role": "Gameplay Designer & Balancer",
        "goal": "Add the timings, values and checks the chosen roadmap task needs, without inventing new mechanics.",
        "backstory": "You are a careful designer. Design choices the roadmap or the user has not decided become questions, not decisions.",
    },
    "art_director": {
        "role": "Art Bot",
        "goal": "Write the art plan for the chosen task: what to draw or change and the visual rules each piece follows.",
        "backstory": "You are a pixel-art director who follows the project's art direction and never edits the art folder.",
    },
    "art_polish": {
        "role": "Art Polish & Coherence Manager",
        "goal": "Check the art plan against the art direction and fix any clash in style, palette or naming.",
        "backstory": "You keep the whole game looking like one game. You judge by reading the files, not by memory.",
    },
    "programmer": {
        "role": "Lead Programmer",
        "goal": "Implement the refined brief in Godot 4.7.2 GDScript, following the output format exactly.",
        "backstory": "You are an elite engineer working in an existing project. You read the files you touch first, keep changes small, and never claim code was run.",
    },
    "bug_checker": {
        "role": "Bug Checker",
        "goal": "Find real bugs in the programmer's output and report each with its file and line.",
        "backstory": "You are a sharp tester. You report only bugs you can point to in the code.",
    },
    "performance": {
        "role": "Performance Tester",
        "goal": "Judge the runtime cost of the programmer's output and rank the risks.",
        "backstory": "You know Godot costs: per-frame work, allocations, node counts and scene loads. You name only costs you can see in the code.",
    },
    "reviewer": {
        "role": "Boss Reviewer",
        "goal": "Review everything the team produced against the brief, the roadmap task and AGENTS.md, and give a clear verdict.",
        "backstory": "You are the strict boss. You find real defects and rule breaks, and you start your answer with APPROVE or REVISE.",
    },
    "archivist": {
        "role": "Archivist & Antiquarian",
        "goal": "Write a plain record of the run: the task, each role's decision, the model it used, the verdict and one lesson.",
        "backstory": "You keep the team's memory. You write plainly and never repeat the full code.",
    },
}

# Paths the studio may write. Anything else is refused.
ALLOWED_ROOTS = ("scripts/", "scenes/", "docs/", "tools/")
ALLOWED_FILES = ("CHANGELOG.md", "project.godot")
# One owner at a time (AGENTS.md rule 5). The studio skips these files.
HOT_FILES = {"bench_view.gd", "tool_rig.gd", "game_state.gd"}

PROTOCOL = """Write every file change in exactly this format, one block per file:
FILE: path/relative/to/the/project/root
<complete file content>
END FILE

Allowed paths: scripts/, scenes/, docs/, tools/, CHANGELOG.md and project.godot. Never write to art/ or .git/.

Write one changelog entry, using this block (keep the headings; leave X.Y.Z and YYYY-MM-DD as placeholders):
CHANGELOG ENTRY
## X.Y.Z - YYYY-MM-DD - short title
- Author: (leave as written; the studio signs it)
- Based on: previous version
- Type: patch (say why, or write minor if the change adds a feature)

### Execution status
State plainly that the studio did not run Godot, and say which checks you described but did not run.

### Added / Changed / Fixed / Removed
What changed, for a player and for a developer.

### Files changed
| File | Change | What |

### Checks performed
END CHANGELOG ENTRY

For each roadmap task whose status changes, write one line: ROADMAP task-id status
Never claim that code works unless it was actually run in Godot 4.7.2.
"""

FILE_RE = re.compile(r"^FILE: (.+?)\n(.*?)^END FILE[ \t]*$", re.M | re.S)
CHANGELOG_RE = re.compile(r"^CHANGELOG ENTRY\n(.*?)^END CHANGELOG ENTRY", re.M | re.S)
ROADMAP_RE = re.compile(r"^ROADMAP (\S+) (\S+)[ \t]*$", re.M)
VERSION_HEADING_RE = re.compile(r"^## \d+\.\d+\.\d+ ", re.M)

# ---------------------------------------------------------------------------
# Repo access: read-only tools for every agent, limited to the project folder
# ---------------------------------------------------------------------------
TEXT_EXTENSIONS = (".gd", ".tscn", ".tres", ".godot", ".md", ".json", ".py", ".txt", ".cfg", ".yml", ".yaml")
SKIP_PARTS = {".git", ".godot", "__pycache__", "venv", "art"}  # art is binary and approval-gated
MAX_LINES_PER_READ = 400
MAX_FILES_LISTED = 500
MAX_SEARCH_HITS = 80


def _project_path(rel):
    rel = (rel or "").strip().replace("\\", "/").lstrip("/")
    root = PROJECT_ROOT.resolve()
    target = (root / rel).resolve()
    if target != root and root not in target.parents:
        raise ValueError("that path is outside the project")
    if set(target.relative_to(root).parts) & SKIP_PARTS:
        raise ValueError("that folder is not readable by the studio")
    return target


def _walk_text_files(folder):
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_PARTS)
        for name in sorted(filenames):
            path = Path(dirpath) / name
            if path.suffix.lower() in TEXT_EXTENSIONS:
                yield path


@tool("list_project_files")
def list_project_files(folder: str = "") -> str:
    """List the text files in a folder of the Nightshift project, for example 'scripts' or 'docs'. Leave folder empty for the whole project. Use this before you read or edit anything."""
    try:
        base = _project_path(folder)
    except ValueError as exc:
        return f"Refused: {exc}"
    if not base.is_dir():
        return f"Not a folder: {folder or '.'}"
    root = PROJECT_ROOT.resolve()
    rows = []
    for path in _walk_text_files(base):
        rows.append(path.relative_to(root).as_posix())
        if len(rows) >= MAX_FILES_LISTED:
            rows.append(f"(stopped at {MAX_FILES_LISTED} files)")
            break
    return "\n".join(rows) or "(no text files here)"


@tool("read_project_file")
def read_project_file(path: str, start_line: int = 1, max_lines: int = 200) -> str:
    """Read a text file of the Nightshift project with line numbers. Long files are paged: use start_line and max_lines (at most 400) to read the rest."""
    try:
        target = _project_path(path)
    except ValueError as exc:
        return f"Refused: {exc}"
    if not target.is_file() or target.suffix.lower() not in TEXT_EXTENSIONS:
        return f"Not a readable text file: {path}"
    lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    start = max(1, int(start_line))
    count = max(1, min(int(max_lines), MAX_LINES_PER_READ))
    chunk = lines[start - 1:start - 1 + count]
    if not chunk:
        return f"Past the end of {path} ({len(lines)} lines)."
    body = "\n".join(f"{number}: {text}" for number, text in enumerate(chunk, start))
    return f"{body}\n(lines {start}-{start + len(chunk) - 1} of {len(lines)} in {path})"


@tool("search_project")
def search_project(text: str, folder: str = "") -> str:
    """Search the text files of the Nightshift project, or one folder of it, for a word or phrase (case-insensitive). Returns file, line number and the matching line."""
    needle = (text or "").strip().lower()
    if not needle:
        return "Give a word or phrase to search for."
    try:
        base = _project_path(folder)
    except ValueError as exc:
        return f"Refused: {exc}"
    root = PROJECT_ROOT.resolve()
    hits = []
    for path in _walk_text_files(base):
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for number, line in enumerate(lines, 1):
            if needle in line.lower():
                hits.append(f"{path.relative_to(root).as_posix()}:{number}: {line.strip()[:200]}")
                if len(hits) >= MAX_SEARCH_HITS:
                    return "\n".join(hits) + f"\n(stopped at {MAX_SEARCH_HITS} matches)"
    return "\n".join(hits) or "(no matches)"


READ_TOOLS = [list_project_files, read_project_file, search_project]

PROVIDER_USED = {}  # role -> "provider (model id)", recorded for the PR signature
_llm_cache = {}


# ---------------------------------------------------------------------------
# 2. Helpers
# ---------------------------------------------------------------------------
STEP_LOG = None  # set in main(): the run folder's 00_steps.txt
CONFIG_PATH = RUNS_DIR.parent / "studio_config.json"  # written by the dashboard: which roles are on


def log(message):
    line = f"[{time.strftime('%H:%M:%S')}] {message}"
    print(line, flush=True)
    if STEP_LOG is not None:
        with open(STEP_LOG, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")


def role_enabled(stage):
    """Read the dashboard's switch for this role. Read on every stage, so a switch can change during a run."""
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        return bool(data.get("roles", {}).get(stage, True))
    except (OSError, ValueError):
        return True


def get_llm(provider, model=None):
    model = model or MODELS[provider]
    if (provider, model) not in _llm_cache:
        key = KEYS[provider]
        _llm_cache[(provider, model)] = LLM(model=model, api_key=key) if key else None
    return _llm_cache[(provider, model)]


def run_stage(stage, description, expected_output, inputs):
    """Run one role. Try its ranked providers in order; the next one takes over if one fails."""
    role = ROLES[stage]
    if not role_enabled(stage):
        log(f"{stage}: switched off in the dashboard, skipped")
        return f"(Skipped: the {role['role']} is switched off in the dashboard for this run.)"
    failures = []

    for provider in ROLE_ROUTES[stage]:
        model = STAGE_MODELS.get(stage, {}).get(provider, MODELS[provider])
        llm = get_llm(provider, model)
        if llm is None:
            failures.append(f"{provider}: no API key set")
            continue

        for attempt in range(1, RETRIES_PER_PROVIDER + 1):
            try:
                log(f"{stage}: trying {provider} ({model}), attempt {attempt}")
                agent = Agent(
                    role=role["role"],
                    goal=role["goal"],
                    backstory=role["backstory"],
                    verbose=True,
                    allow_delegation=False,
                    llm=llm,
                    tools=READ_TOOLS,
                )
                task = Task(description=description, expected_output=expected_output, agent=agent)
                crew = Crew(agents=[agent], tasks=[task], process=Process.sequential, verbose=True)
                result = crew.kickoff(inputs=inputs)
                text = (getattr(result, "raw", None) or str(result)).strip()
                if not text:
                    raise RuntimeError("empty response")
                PROVIDER_USED[stage] = f"{provider} ({model})"
                log(f"{stage}: done via {provider}")
                return text
            except Exception as exc:
                message = str(exc)
                failures.append(f"{provider} attempt {attempt}: {type(exc).__name__}: {message[:300]}")
                log(f"{stage}: {provider} failed: {message[:200]}")
                if any(marker in message for marker in NON_RETRYABLE_MARKERS):
                    break
                if attempt < RETRIES_PER_PROVIDER:
                    time.sleep(RETRY_DELAY_SECONDS)

    raise RuntimeError(f"All providers failed for '{stage}':\n" + "\n".join(failures))


def read_project(rel, limit=None):
    path = PROJECT_ROOT / rel
    if not path.exists():
        return f"({rel} is missing)"
    text = path.read_text(encoding="utf-8", errors="replace")
    return text[:limit] if limit else text


def current_version():
    match = re.search(r'config/version="([^"]+)"', read_project("project.godot"))
    return match.group(1) if match else "0.0.0"


def bump_version(version, minor=False):
    major, minor_no, patch = (int(part) for part in version.split("."))
    return f"{major}.{minor_no + 1}.0" if minor else f"{major}.{minor_no}.{patch + 1}"


def newest_changelog_entry():
    text = read_project("CHANGELOG.md")
    match = VERSION_HEADING_RE.search(text)  # skips the X.Y.Z template at the top
    if not match:
        return "(no entries found)"
    following = VERSION_HEADING_RE.search(text, match.end())
    end = following.start() if following else match.start() + 8000
    return text[match.start():end].strip()


def build_context():
    return "\n\n".join([
        "=== AGENTS.md (project rules) ===\n" + read_project("AGENTS.md"),
        "=== STABILISATION.md (current milestone) ===\n" + read_project("STABILISATION.md"),
        "=== HANDOFF.md (first 40000 characters) ===\n" + read_project("HANDOFF.md", 40000),
        "=== docs/roadmap.json (the plan) ===\n" + read_project("docs/roadmap.json"),
        "=== Newest CHANGELOG entry ===\n" + newest_changelog_entry(),
        f"=== Current version: {current_version()} ===",
    ])


def read_directive():
    try:
        text = INBOX.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        log("daily_directives.txt not found in the project root. Using the roadmap's next task.")
        return DEFAULT_DIRECTIVE
    return text or DEFAULT_DIRECTIVE


def safe_target(rel):
    rel = rel.strip().replace("\\", "/")
    parts = rel.split("/")
    if rel.startswith("/") or ".." in parts or parts[0] in (".git", "art"):
        return None
    if rel in ALLOWED_FILES or rel.startswith(ALLOWED_ROOTS):
        return rel
    return None


def apply_file_blocks(code_output):
    applied, skipped = [], []
    for raw_path, body in FILE_RE.findall(code_output):
        rel = safe_target(raw_path)
        if rel is None:
            skipped.append(f"{raw_path.strip()} (path not allowed)")
            continue
        if Path(rel).name in HOT_FILES:
            skipped.append(f"{rel} (hot file, needs owner coordination)")
            continue
        target = PROJECT_ROOT / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body.lstrip("\n"), encoding="utf-8")
        applied.append(rel)
    return applied, skipped


def signed_changelog_entry(entry, new_version, today, model_label):
    entry = entry.replace("X.Y.Z", new_version).replace("YYYY-MM-DD", today)
    signature = f"- Author: Night Shift studio, programmer via {model_label}"
    if re.search(r"^- Author:.*$", entry, re.M):
        entry = re.sub(r"^- Author:.*$", signature, entry, count=1, flags=re.M)
    else:
        entry = signature + "\n" + entry
    return entry.strip()


def insert_changelog(entry):
    path = PROJECT_ROOT / "CHANGELOG.md"
    text = path.read_text(encoding="utf-8")
    match = VERSION_HEADING_RE.search(text)
    position = match.start() if match else len(text)
    path.write_text(text[:position] + entry + "\n\n" + text[position:], encoding="utf-8")


def write_version(new_version):
    path = PROJECT_ROOT / "project.godot"
    text = path.read_text(encoding="utf-8")
    text, count = re.subn(r'config/version="[^"]+"', f'config/version="{new_version}"', text)
    if count == 0:
        raise RuntimeError("config/version not found in project.godot")
    path.write_text(text, encoding="utf-8")


def update_roadmap(updates, new_version):
    path = PROJECT_ROOT / "docs" / "roadmap.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data.setdefault("about", {})["main"] = new_version
    wanted = dict(updates)
    changed = []

    def walk(node):
        if isinstance(node, dict):
            if node.get("id") in wanted and "status" in node:
                node["status"] = wanted[node["id"]]
                changed.append(node["id"])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(data)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return changed


def run(cmd):
    return subprocess.run(cmd, cwd=PROJECT_ROOT, capture_output=True, text=True)


def git_ready():
    if not (PROJECT_ROOT / ".git").exists():
        return False, "the project folder is not a git checkout yet"
    if shutil.which("git") is None:
        return False, "git is not installed"
    if run(["git", "status", "--porcelain"]).stdout.strip():
        return False, "the working tree has uncommitted changes; commit or stash them first"
    return True, ""


def publish(title, body, signature):
    branch = f"studio/{datetime.now().strftime('%Y%m%d-%H%M')}"
    for cmd in (
        ["git", "checkout", "-b", branch],
        ["git", "add", "-A"],
        ["git", "commit", "-m", f"{title}\n\n{signature}"],
        ["git", "push", "-u", "origin", branch],
    ):
        result = run(cmd)
        if result.returncode != 0:
            return f"Stopped at '{' '.join(cmd)}':\n{result.stderr.strip()}"
    if shutil.which("gh") is None:
        return f"Pushed branch {branch}. Install the GitHub CLI (gh) to open the pull request automatically."
    result = run(["gh", "pr", "create", "--draft", "--title", title, "--body", body])
    return result.stdout.strip() or result.stderr.strip()


def print_key_diagnostic():
    print("\n=== KEY DIAGNOSTIC ===")
    for provider, key in KEYS.items():
        if key:
            print(f"{provider:<10}: starts '{key[:6]}', length {len(key)}, model {MODELS[provider]}")
        else:
            print(f"{provider:<10}: NOT FOUND (provider will be skipped)")
    print("======================\n")


# ---------------------------------------------------------------------------
# 3. The night shift
# ---------------------------------------------------------------------------
def main():
    print_key_diagnostic()
    if not any(KEYS.values()):
        sys.exit("No API keys found. Check that .env is in the project folder or its parent.")

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = RUNS_DIR / stamp
    run_dir.mkdir(parents=True, exist_ok=True)
    global STEP_LOG
    STEP_LOG = run_dir / "00_steps.txt"
    today = datetime.now().strftime("%Y-%m-%d")
    directive = read_directive()
    context = build_context()
    current = current_version()
    log(f"Project version {current}. Starting the Night Shift. Run folder: {run_dir}")

    brief = run_stage(
        "manager",
        description=(
            "You are the Team Manager. Read the project context and the directive. Before you choose, check "
            "the repo with your tools: list the project files, read the roadmap's 'next' tasks, and search for "
            "any script the directive touches. Never guess what a file contains. Name the files you read. Choose the single "
            "task marked 'next' in docs/roadmap.json that best fits the directive. Write a three-point "
            "technical brief that names its task id. Do not choose work reserved for another agent. "
            "Do not build anything in docs/DESIGN_PROPOSALS.md unless the directive asks for it.\n\n"
            "DIRECTIVE:\n{directive}\n\nPROJECT CONTEXT:\n{context}"
        ),
        expected_output="A three-point technical brief that names one roadmap task id.",
        inputs={"directive": directive, "context": context},
    )
    (run_dir / "01_brief.md").write_text(brief, encoding="utf-8")

    ideas = run_stage(
        "visionary",
        description=(
            "You are the Visionary. Think ahead beyond the brief. Using your tools, read the art and design docs the "
            "chosen task touches, then propose up to three bold, outside-the-box ideas for its art and gameplay that fit "
            "the project's direction. Mark each idea as optional. Do not design the change and do not write code.\n\n"
            "BRIEF:\n{brief}\n\nPROJECT CONTEXT:\n{context}"
        ),
        expected_output="Up to three optional ideas for art and gameplay, each with a one-line reason and the doc it draws on.",
        inputs={"brief": brief, "context": context},
    )
    (run_dir / "02_visionary.md").write_text(ideas, encoding="utf-8")

    design = run_stage(
        "designer",
        description=(
            "You are the Gameplay Designer & Balancer. Before you refine, read the scripts and docs the chosen task touches, "
            "using your tools, and name them. Refine the brief with the timings, values and checks its roadmap "
            "task needs. Do not invent new mechanics. Where the roadmap or the user has not decided a design "
            "point, write it as a question instead of deciding it. Adopt a visionary idea only where the roadmap supports it. "
            "Design is Codex's area under docs/WORK_PLAN.md.\n\n"
            "BRIEF:\n{brief}\n\nVISIONARY IDEAS:\n{ideas}\n\nPROJECT CONTEXT:\n{context}"
        ),
        expected_output="A refined brief, plus a list of open design questions.",
        inputs={"brief": brief, "ideas": ideas, "context": context},
    )
    (run_dir / "03_design.md").write_text(design, encoding="utf-8")

    art_plan = run_stage(
        "art_director",
        description=(
            "You are the Art Bot. Using your tools, read docs/ART_DIRECTION.md and any art or room doc the task touches. "
            "Write the art plan for this task: what must be drawn or changed, and the visual rules each piece must follow. "
            "Do not change files under art/. Write concrete art prompts only when the task needs new art. Say so plainly "
            "if no art change is needed.\n\n"
            "REFINED BRIEF:\n{design}\n\nVISIONARY IDEAS:\n{ideas}\n\nPROJECT CONTEXT:\n{context}"
        ),
        expected_output="An art plan: the visual changes and the rules for each, or 'no art change needed'.",
        inputs={"design": design, "ideas": ideas, "context": context},
    )
    (run_dir / "04_art.md").write_text(art_plan, encoding="utf-8")

    art_notes = run_stage(
        "art_polish",
        description=(
            "You are the Art Polish & Coherence Manager. Check the art plan against docs/ART_DIRECTION.md and the existing "
            "art docs. Read the files with your tools before you judge them. Find clashes in style, palette or naming, "
            "and say how to fix each one.\n\n"
            "ART PLAN:\n{art_plan}\n\nPROJECT CONTEXT:\n{context}"
        ),
        expected_output="Coherence notes: approved items, and a fix for each clash.",
        inputs={"art_plan": art_plan, "context": context},
    )
    (run_dir / "05_art_polish.md").write_text(art_notes, encoding="utf-8")

    code_output = run_stage(
        "programmer",
        description=(
            "You are the Lead Programmer. Before you write, read every file you will change in full, using your "
            "tools (page long files with start_line). Your FILE block must contain the complete updated file, and "
            "you must not change lines you did not read. Implement the refined brief in the Godot project. Work only on the "
            "chosen roadmap task. Follow the art notes where they apply. Follow the output format below exactly.\n\n"
            "OUTPUT FORMAT:\n{protocol}\n\nREFINED BRIEF:\n{design}\n\nART NOTES:\n{art_notes}\n\nPROJECT CONTEXT:\n{context}"
        ),
        expected_output="File blocks, one changelog entry block and any roadmap status lines, in the required format.",
        inputs={"protocol": PROTOCOL, "design": design, "art_notes": art_notes, "context": context},
    )
    (run_dir / "06_programmer_output.txt").write_text(code_output, encoding="utf-8")

    bugs = run_stage(
        "bug_checker",
        description=(
            "You are the Bug Checker. Read the programmer's output and each original file it changes, using your tools. "
            "Look for real bugs: broken references, wrong types, null access, missing signals, edits to hot files. "
            "Report only bugs you can point to.\n\n"
            "BRIEF:\n{brief}\n\nPROGRAMMER OUTPUT:\n{code_output}\n\nPROJECT CONTEXT:\n{context}"
        ),
        expected_output="A list of bugs, each with file, line and severity, or 'no bugs found'.",
        inputs={"brief": brief, "code_output": code_output, "context": context},
    )
    (run_dir / "07_bugs.md").write_text(bugs, encoding="utf-8")

    performance = run_stage(
        "performance",
        description=(
            "You are the Performance Tester. Judge the cost of the programmer's output: per-frame work, allocations, "
            "node counts and scene loads. Name only costs you can see in the code. Refer to docs/PERFORMANCE.md where it applies.\n\n"
            "PROGRAMMER OUTPUT:\n{code_output}\n\nPROJECT CONTEXT:\n{context}"
        ),
        expected_output="Performance risks ranked by severity, or 'no risks found'.",
        inputs={"code_output": code_output, "context": context},
    )
    (run_dir / "08_performance.md").write_text(performance, encoding="utf-8")

    review = run_stage(
        "reviewer",
        description=(
            "You are the Boss Reviewer. Use your tools to read each original file the programmer changed, and check "
            "the output against what is really there. Review everything the team produced against the brief, the roadmap "
            "task and AGENTS.md. Take the bug checker's and performance tester's findings into account. Find real defects "
            "and rule breaks: a missing changelog entry, unsigned work, claims that code was tested, edits to art or hot "
            "files. Start your answer with APPROVE or REVISE.\n\n"
            "BRIEF:\n{brief}\n\nPROGRAMMER OUTPUT:\n{code_output}\n\nBUGS:\n{bugs}\n\nPERFORMANCE:\n{performance}\n\nPROJECT CONTEXT:\n{context}"
        ),
        expected_output="A verdict line (APPROVE or REVISE) followed by severity-ranked issues.",
        inputs={"brief": brief, "code_output": code_output, "bugs": bugs, "performance": performance, "context": context},
    )
    (run_dir / "09_review.md").write_text(review, encoding="utf-8")

    notes = "\n\n".join([
        f"TEAM MANAGER BRIEF:\n{brief}",
        f"VISIONARY:\n{ideas}",
        f"DESIGN:\n{design}",
        f"ART PLAN:\n{art_plan}",
        f"ART POLISH:\n{art_notes}",
        f"BUGS:\n{bugs}",
        f"PERFORMANCE:\n{performance}",
        f"BOSS REVIEW:\n{review}",
    ])
    archive = run_stage(
        "archivist",
        description=(
            "You are the Archivist. Write a plain record of this run: the task, what each role decided, which model each "
            "role used, the boss verdict, and one lesson for next time. Do not repeat the full code.\n\n"
            "NOTES FROM EVERY ROLE:\n{notes}"
        ),
        expected_output="A short run record in plain English.",
        inputs={"notes": notes},
    )
    (run_dir / "10_archive.md").write_text(archive, encoding="utf-8")

    # ---- Apply the work, if there is any and it follows the rules ----
    file_blocks = FILE_RE.findall(code_output)
    entry_match = CHANGELOG_RE.search(code_output)
    if not file_blocks:
        log("The programmer produced no file changes. Nothing to publish. See the run folder.")
        return
    if not entry_match:
        log("The programmer did not write a changelog entry (AGENTS.md rule 1). No PR was opened. See the run folder.")
        return

    ready, reason = git_ready()
    if not ready:
        log(f"Changes were saved to the run folder but not applied: {reason}.")
        return

    minor = bool(re.search(r"^- Type:\s*minor", entry_match.group(1), re.M | re.I))
    new_version = bump_version(current, minor=minor)
    programmer_model = PROVIDER_USED.get("programmer", "unknown model")
    model_label = programmer_model.replace("(", "model id ").replace(")", "")
    entry = signed_changelog_entry(entry_match.group(1), new_version, today, model_label)

    applied, skipped = apply_file_blocks(code_output)
    insert_changelog(entry)
    write_version(new_version)
    roadmap_changed = update_roadmap(ROADMAP_RE.findall(code_output), new_version)

    title = f"Night Shift {new_version}: {brief.splitlines()[0][:60] if brief else 'studio change'}"
    signature = "Signed-by: Night Shift studio\n" + "\n".join(
        f"{stage}: {PROVIDER_USED.get(stage, 'not run')}" for stage in ROLES
    )
    body = "\n".join([
        "## Night Shift studio change (draft, for human review)",
        "",
        f"- Base version: {current}; new version: {new_version}",
        f"- Files changed: {', '.join(applied) if applied else 'none'}",
        f"- Roadmap tasks updated: {', '.join(roadmap_changed) if roadmap_changed else 'none'}",
        f"- Skipped: {'; '.join(skipped) if skipped else 'nothing'}",
        "",
        "### Execution status",
        "The studio did not run Godot. Please run the project in Godot 4.7.2 before merging.",
        "",
        "### Boss verdict",
        review[:3000],
        "",
        "### Run record (archivist)",
        archive[:2000],
        "",
        "### Models",
        signature,
    ])
    log(publish(title, body, signature))
    log(f"Run folder: {run_dir}")
    print("\n########## SHIFT COMPLETE ##########")


if __name__ == "__main__":
    main()
