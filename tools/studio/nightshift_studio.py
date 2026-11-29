"""Night Shift studio: runs the ten-member AI team against the Nightshift Godot project.

It reads the project's own rules and plan (AGENTS.md, STABILISATION.md, HANDOFF.md,
docs/roadmap.json, the newest CHANGELOG entry), makes the change on a new branch, and opens a
DRAFT pull request for human review. It never merges and never pushes to main.

The boss picks the task, the team manager plans the work, the planners refine it, the visionary hosts
meetings and relays what matters, the archivist sends bug reports back to the programmer for fix rounds,
and the boss reviews everything. Who reports to whom, meetings and fix rounds are set in the dashboard
(studio_config.json). If a provider fails, the next ranked provider takes over the same step.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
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
    "mistral": os.getenv("MISTRAL_API_KEY", "").strip(),   # needs: pip install "crewai[litellm]"
}

# Models, retries and the wait between them are set in the dashboard (team_defaults.py holds the defaults).
NON_RETRYABLE_MARKERS = ("404", "401", "NOT_FOUND", "UNAUTHENTICATED", "PERMISSION_DENIED")

# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# 1. The team. Defaults live in team_defaults.py; the dashboard saves changes to studio_config.json.
# ---------------------------------------------------------------------------
sys.path.insert(0, str(Path(__file__).resolve().parent))
import team_defaults as td  # noqa: E402  (shared with the dashboard)
import godot_tests as gt     # noqa: E402  (runs the project's Godot suites on this PC)

STUDIO_DIR = RUNS_DIR.parent                          # holds .env, studio_runs and the dashboard files
CONFIG_PATH = STUDIO_DIR / "studio_config.json"
MEMORY_DIR = STUDIO_DIR / "studio_memory"             # long memory across runs (outside the repo)
STOP_FLAG = STUDIO_DIR / "stop_requested.flag"        # the dashboard's Stop button creates it
STUDIO_INBOX = STUDIO_DIR / "daily_directives.txt"    # the dashboard's order box writes it

# Each member's instructions and models come from team_defaults.py plus the dashboard's edits.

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

# ---------------------------------------------------------------------------
# 2. Helpers: log, run state, stop, providers
# ---------------------------------------------------------------------------
STEP_LOG = None   # set in main(): the run folder's 00_steps.txt
STATE = None      # set in main(): the live run state the dashboard reads


class StopRequested(Exception):
    pass


class BudgetReached(Exception):
    pass


def log(message):
    line = f"[{time.strftime('%H:%M:%S')}] {message}"
    print(line, flush=True)
    if STEP_LOG is not None:
        with open(STEP_LOG, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")


class RunState:
    """run_state.json in the run folder: every step, its status and provider. Written atomically."""

    def __init__(self, run_dir, team, settings, planned):
        self.path = run_dir / "run_state.json"
        self.lock = threading.Lock()
        self.data = {
            "status": "running", "pid": os.getpid(), "run": run_dir.name,
            "started": time.time(), "alive_at": time.time(), "message": "",
            "planned_steps": planned, "steps": [], "relay": "", "notes": {},
            "task": "", "team": team, "settings": settings,
            "spent_usd": 0.0, "spent_tokens": 0, "spent_requests": 0, "spent_cached": 0, "spent_input": 0,
            "spent_by_role": {}, "unpriced_models": [],
            "budget_usd": settings["run_budget_usd"], "budget_tokens": settings["run_budget_tokens"],
        }
        self.write()

    def write(self):
        with self.lock:
            self.data["alive_at"] = time.time()
            text = json.dumps(self.data, ensure_ascii=False, indent=1)
            tmp = self.path.with_name("run_state.json.tmp")
            tmp.write_text(text, encoding="utf-8")
            for _ in range(5):  # the dashboard may be reading the file on Windows
                try:
                    os.replace(tmp, self.path)
                    return
                except PermissionError:
                    time.sleep(0.2)

    def add_step(self, role, kind, title):
        step = {"n": len(self.data["steps"]) + 1, "role": role, "kind": kind, "title": title,
                "status": "running", "provider": "", "file": "", "started": time.time(), "ended": None}
        self.data["steps"].append(step)
        self.write()
        return step

    def finish_step(self, step, status, provider="", file="", usage=None):
        step.update(status=status, provider=provider, file=file, ended=time.time())
        if usage:
            step.update(tokens_in=usage["in"], tokens_out=usage["out"], cost=usage["cost"], estimated=usage.get("estimated", False),
                        requests=usage.get("requests", 0), cached=usage.get("cached", 0))
            self.data["spent_tokens"] += usage["in"] + usage["out"]
            self.data["spent_requests"] += usage.get("requests", 0)
            self.data["spent_cached"] += usage.get("cached", 0)
            self.data["spent_input"] += usage["in"]
            self.data["spent_usd"] = round(self.data["spent_usd"] + (usage["cost"] or 0.0), 6)
            mine = self.data["spent_by_role"].setdefault(step["role"], {"usd": 0.0, "tokens": 0})
            mine["tokens"] += usage["in"] + usage["out"]
            mine["usd"] = round(mine["usd"] + (usage["cost"] or 0.0), 6)
            if usage["cost"] is None and usage["model"] not in self.data["unpriced_models"]:
                self.data["unpriced_models"].append(usage["model"])
        self.write()

    def set(self, **values):
        self.data.update(values)
        self.write()


def heartbeat():
    while STATE is not None and STATE.data["status"] == "running":
        time.sleep(10)
        STATE.write()


ASKING = False   # True while answering a chat question: the Stop button belongs to the night shift


def check_stop():
    if ASKING:
        return
    if STOP_FLAG.exists():
        try:
            STOP_FLAG.unlink()
        except OSError:
            pass
        raise StopRequested()


def check_run_budget():
    """Stop before the next step once the night shift has spent its budget (set at Start)."""
    data = STATE.data
    if data["budget_usd"] and data["spent_usd"] >= data["budget_usd"]:
        raise BudgetReached(f"Budget reached: ${data['spent_usd']:.2f} of ${data['budget_usd']:.2f} spent.")
    if data["budget_tokens"] and data["spent_tokens"] >= data["budget_tokens"]:
        raise BudgetReached(f"Token budget reached: {data['spent_tokens']:,} of {data['budget_tokens']:,} tokens used.")


def member_over_budget(role):
    """A short reason if this member has used up its own budget for this night shift, else ''."""
    team, _ = team_now()
    spent = STATE.data["spent_by_role"].get(role, {"usd": 0.0, "tokens": 0})
    if team[role]["budget_usd"] and spent["usd"] >= team[role]["budget_usd"]:
        return f"${spent['usd']:.2f} of ${team[role]['budget_usd']:.2f}"
    if team[role]["budget_tokens"] and spent["tokens"] >= team[role]["budget_tokens"]:
        return f"{spent['tokens']:,} of {team[role]['budget_tokens']:,} tokens"
    return ""


def team_now():
    return td.load_config(CONFIG_PATH)


def role_enabled(stage):
    """Read the dashboard's switch for this role before every step, so a switch can change during a run."""
    team, _ = team_now()
    return team[stage]["enabled"]


def get_llm(provider, model):
    """The LLM for a provider and model, None if there is no key. Raises if the provider cannot load."""
    if (provider, model) not in _llm_cache:
        key = KEYS.get(provider, "")
        _llm_cache[(provider, model)] = LLM(model=model, api_key=key) if key else None
    return _llm_cache[(provider, model)]


def llm_totals(llm):
    """The connection's running token total (CrewAI keeps one per LLM object), or None if it has none."""
    try:
        summary = llm.get_token_usage_summary()
    except Exception:
        return None
    return (int(getattr(summary, "prompt_tokens", 0) or 0), int(getattr(summary, "completion_tokens", 0) or 0),
            int(getattr(summary, "total_tokens", 0) or 0), int(getattr(summary, "successful_requests", 0) or 0),
            int(getattr(summary, "cached_prompt_tokens", 0) or 0))


def usage_between(before, after, result, settings, model, prompt_chars, answer_chars):
    """Tokens and dollars of one step. CrewAI's totals grow across steps that share a connection, so the step's
    share is the difference before and after it. If nothing was reported, estimate from the text (about 4
    characters per token) and say so."""
    tokens_in = tokens_out = requests = cached = 0
    if before is not None and after is not None:
        tokens_in, tokens_out = after[0] - before[0], after[1] - before[1]
        requests = max(0, after[3] - before[3])
        cached = max(0, after[4] - before[4])
        if not tokens_in and not tokens_out and after[2] > before[2]:
            tokens_in = after[2] - before[2]
    if not tokens_in and not tokens_out and result is not None:
        metrics = getattr(result, "token_usage", None)
        tokens_in = int(getattr(metrics, "prompt_tokens", 0) or 0)
        tokens_out = int(getattr(metrics, "completion_tokens", 0) or 0)
    estimated = False
    if not tokens_in and not tokens_out and (prompt_chars or answer_chars):
        tokens_in, tokens_out, estimated = prompt_chars // 4, answer_chars // 4, True
    if not requests and (tokens_in or tokens_out) and result is not None:
        requests = 1
    return {"in": max(0, tokens_in), "out": max(0, tokens_out), "model": model, "estimated": estimated,
            "requests": requests, "cached": min(cached, max(0, tokens_in)),
            "cost": td.cost_of(settings, model, max(0, tokens_in), max(0, tokens_out), cached)}


def add_usage(total, extra):
    if not extra:
        return total
    if not total:
        return dict(extra)
    total = dict(total, **{"in": total["in"] + extra["in"], "out": total["out"] + extra["out"],
                           "requests": total.get("requests", 0) + extra.get("requests", 0),
                           "cached": total.get("cached", 0) + extra.get("cached", 0),
                           "estimated": total["estimated"] or extra["estimated"]})
    if total.get("cost") is not None and extra.get("cost") is not None:
        total["cost"] = total["cost"] + extra["cost"]
    elif extra.get("cost") is not None and total.get("cost") is None:
        total["cost"] = None
    return total


class StepFailed(RuntimeError):
    """Every provider failed; carries the tokens the failed attempts still used."""

    def __init__(self, message, usage=None):
        super().__init__(message)
        self.usage = usage


SHARED_PERSONA = {
    "role": "Night Shift studio member",
    "goal": "Do the task you are given for tonight's night shift on the Nightshift game repository, in the format asked.",
    "backstory": "You work in a small AI team on a Godot 4.7.2 game. Your own role, goal and instructions are in the task. "
                 "You read files with your tools before you rely on them, and you never claim code was run.",
}


def run_stage(stage, description, expected_output, inputs, shared_persona=False):
    """Run one call for a role. Try its ranked providers in order; the next one takes over if one fails.
    Returns (text, "provider (model)", usage)."""
    team, settings = team_now()   # read before every call: dashboard changes apply from the next step
    role = SHARED_PERSONA if shared_persona else td.role_prompt(team, stage)
    retries, delay = settings["retries"], settings["retry_delay"]
    failures, spent = [], None
    prompt_chars = len(description) + sum(len(str(v)) for v in inputs.values())
    for provider in team[stage]["providers"]:
        model = td.resolve_model(team, settings, stage, provider, os.environ)
        try:
            llm = get_llm(provider, model)
        except Exception as exc:
            hint = ' Run "Set up Mistral.bat" to install it.' if provider == "mistral" else ""
            failures.append(f"{provider}: could not load ({exc}).{hint}")
            log(f"{stage}: {provider} skipped, it could not load: {str(exc)[:150]}.{hint}")
            continue
        if llm is None:
            failures.append(f"{provider}: no API key set")
            log(f"{stage}: {provider} skipped, no API key")
            continue
        for attempt in range(1, retries + 1):
            before = None
            check_stop()
            try:
                log(f"{stage}: trying {provider} ({model}), attempt {attempt}")
                agent = Agent(role=role["role"], goal=role["goal"], backstory=role["backstory"],
                              verbose=False, allow_delegation=False, llm=llm, tools=READ_TOOLS)
                task = Task(description=description, expected_output=expected_output, agent=agent)
                crew = Crew(agents=[agent], tasks=[task], process=Process.sequential, verbose=False)
                before = llm_totals(llm)
                result = None
                result = crew.kickoff(inputs=inputs)
                text = (getattr(result, "raw", None) or str(result)).strip()
                if not text:
                    raise RuntimeError("empty response")
                used = f"{provider} ({model})"
                PROVIDER_USED[stage] = used
                usage = add_usage(spent, usage_between(before, llm_totals(llm), result, settings, model, prompt_chars, len(text)))
                cost = "unknown cost" if usage["cost"] is None else f"${usage['cost']:.4f}"
                approx = "about " if usage["estimated"] else ""
                log(f"{stage}: done via {provider} ({approx}{usage['in'] + usage['out']} tokens, {approx}{cost})")
                return text, used, usage
            except StopRequested:
                raise
            except Exception as exc:
                message = str(exc)
                if "before" in locals() and before is not None:   # a failed attempt can still have used tokens
                    wasted = usage_between(before, llm_totals(llm), None, settings, model, 0, 0)
                    if wasted["in"] or wasted["out"]:
                        spent = add_usage(spent, wasted)
                failures.append(f"{provider} attempt {attempt}: {type(exc).__name__}: {message[:300]}")
                log(f"{stage}: {provider} failed: {message[:200]}")
                if any(marker in message for marker in NON_RETRYABLE_MARKERS):
                    break
                if attempt < retries:
                    time.sleep(delay)
    raise StepFailed(f"All providers failed for '{stage}':\n" + "\n".join(failures), spent)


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


def build_context(settings):
    """The shared project context every member reads. Lean: a slim brief with pointers; members read more with tools."""
    if not settings["lean"]["slim_context"]:
        chars = settings["handoff_chars"]
        return "\n\n".join([
            "=== AGENTS.md (project rules) ===\n" + read_project("AGENTS.md"),
            "=== STABILISATION.md (current milestone) ===\n" + read_project("STABILISATION.md"),
            f"=== HANDOFF.md (first {chars} characters) ===\n" + read_project("HANDOFF.md", chars),
            "=== docs/roadmap.json (the plan) ===\n" + read_project("docs/roadmap.json"),
            "=== Newest CHANGELOG entry ===\n" + newest_changelog_entry(),
            f"=== Current version: {current_version()} ===",
        ])
    return "\n\n".join([
        f"=== Project: Nightshift, Godot 4.7.2, version {current_version()} ===\nThis is a slim brief. Read any file you need "
        "with your tools (list_project_files, read_project_file, search_project); never guess what a file contains.",
        "=== AGENTS.md (project rules) ===\n" + read_project("AGENTS.md"),
        "=== STABILISATION.md (current milestone) ===\n" + read_project("STABILISATION.md", 6000),
        "=== HANDOFF.md, current section only ===\n" + current_handoff(),
        "=== Open roadmap work (docs/roadmap.json; 'who' says who can do it) ===\n" + open_roadmap(),
        "=== Newest CHANGELOG entry (start) ===\n" + newest_changelog_entry()[:1500],
    ])


def current_handoff():
    text = read_project("HANDOFF.md")
    cut = text.find("\n## Previous")
    return (text[:cut] if cut > 0 else text)[:6000]


def open_roadmap():
    """The phases in progress and their unfinished items, one line each, with who can do them."""
    try:
        data = json.loads(read_project("docs/roadmap.json"))
    except ValueError:
        return "(docs/roadmap.json could not be read)"
    lines = []
    for phase in sorted(data.get("phases", []), key=lambda p: p.get("order", 0)):
        if phase.get("state") != "next":
            continue
        items = [i for i in phase.get("items", []) if i.get("status") != "done"]
        lines.append(f"{phase.get('id')} {phase.get('title')} ({phase.get('version', '')}): {len(items)} open")
        for item in sorted(items, key=lambda i: i.get("order", 0)):
            lines.append(f"  - {item['id']} [{item.get('who', '?')}] {item['title']}")
    planned = [p for p in data.get("phases", []) if p.get("state") == "planned"]
    if planned:
        lines.append("Later phases (planned): " + "; ".join(f"{p['id']} {p['title']}" for p in planned))
    return "\n".join(lines) or "(no open work)"


def read_directive():
    """The dashboard's order box (studio folder) first, then daily_directives.txt in the project root."""
    for path in (STUDIO_INBOX, INBOX):
        try:
            text = path.read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if text:
            log(f"Directive read from {path.name} in {path.parent.name}.")
            return text
    log("No directive given. Using the roadmap's next task.")
    return DEFAULT_DIRECTIVE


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
    """Commit on a new branch, push, open a draft PR, then return to the branch we started on
    (so the launcher's git pull keeps updating main)."""
    original = run(["git", "rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip() or "main"
    branch = f"studio/{datetime.now().strftime('%Y%m%d-%H%M')}"
    message = None
    for cmd in (
        ["git", "checkout", "-b", branch],
        ["git", "add", "-A"],
        ["git", "commit", "-m", f"{title}\n\n{signature}"],
        ["git", "push", "-u", "origin", branch],
    ):
        result = run(cmd)
        if result.returncode != 0:
            message = f"Stopped at '{' '.join(cmd)}':\n{result.stderr.strip()}"
            break
    if message is None:
        if shutil.which("gh") is None:
            message = f"Pushed branch {branch}. Install the GitHub CLI (gh) to open the pull request automatically."
        else:
            result = run(["gh", "pr", "create", "--draft", "--title", title, "--body", body])
            message = result.stdout.strip() or result.stderr.strip()
    back = run(["git", "checkout", original])
    if back.returncode != 0:
        message += f"\nCould not return to {original}: {back.stderr.strip()}"
    return message


def print_key_diagnostic():
    team, settings = team_now()
    print("\n=== KEY DIAGNOSTIC ===")
    for provider, key in KEYS.items():
        if key:
            print(f"{provider:<10}: starts '{key[:6]}', length {len(key)}, default model "
                  f"{td.resolve_model(team, settings, 'reviewer', provider, os.environ)}")
        else:
            print(f"{provider:<10}: NOT FOUND (provider will be skipped)")
    print("======================\n")


# ---------------------------------------------------------------------------
# 3. The night shift
# ---------------------------------------------------------------------------
RESUME_FROM = os.getenv("STUDIO_RESUME", "").strip()   # an unfinished run to continue (set by the dashboard's Start)


def clip(text, limit):
    text = text or ""
    return text if len(text) <= limit else text[:limit] + "\n[... cut for length ...]"


def title_of(key):
    return td.title(team_now()[0], key)


def tree_text(team):
    lines = []

    def walk(key, depth):
        role = team[key]
        state = "on" if role["enabled"] else "OFF"
        providers = " > ".join(td.PROVIDER_LABELS[p] for p in role["providers"])
        lines.append(f"{'  ' * depth}- {role['title']} [{key}] ({state}; {providers}): {role.get('does') or role.get('task', '')}")
        for child in td.order(team):
            if team[child]["reports_to"] == key:
                walk(child, depth + 1)

    for key in td.order(team):
        if team[key]["reports_to"] is None:
            walk(key, 0)
    return "\n".join(lines)


def past_archives(limit, skip_run, summaries=False):
    """What a member remembers of earlier nights: one line per night (lean), or the start of each run record."""
    if limit <= 0:
        return []
    if summaries:
        path = MEMORY_DIR / "night_summaries.md"
        lines = [l for l in path.read_text(encoding="utf-8", errors="replace").splitlines() if l.startswith("- ")] \
            if path.exists() else []
        lines = [l for l in lines if f"run {skip_run}:" not in l]
        if lines:
            return ["\n".join(lines[-limit:])]
    if not RUNS_DIR.exists():
        return []
    out = []
    for run_dir in sorted((p for p in RUNS_DIR.iterdir() if p.is_dir()), key=lambda p: p.name, reverse=True):
        if run_dir.name == skip_run:
            continue
        for name in ("archive.md", "boss_report.md", "10_archive.md"):
            record = run_dir / name
            if record.exists():
                out.append(f"--- run {run_dir.name} ---\n" + clip(record.read_text(encoding="utf-8", errors="replace"), 1500))
                break
        if len(out) >= limit:
            break
    return out


def night_number(run_dir):
    """Tonight's night number: how many night shifts have been started, this one included."""
    return sum(1 for p in RUNS_DIR.iterdir() if p.is_dir() and re.match(r"^\d{8}-\d{6}$", p.name)) if RUNS_DIR.exists() else 1


def notes_path(role):
    return MEMORY_DIR / f"{role}_notes.md"


def trim_notes(role, keep_runs):
    """Keep the notes of the last keep_runs runs only."""
    path = notes_path(role)
    if not path.exists():
        return
    sections = [s for s in re.split(r"(?m)^(?=## Run )", path.read_text(encoding="utf-8", errors="replace")) if s.strip()]
    runs = []
    for section in sections:
        name = section.split(",", 1)[0]
        if name not in runs:
            runs.append(name)
    kept = set(runs[-keep_runs:]) if keep_runs > 0 else set()
    path.write_text("".join(s for s in sections if s.split(",", 1)[0] in kept), encoding="utf-8")


def remember(name, text):
    """Append to a long-memory file in studio_memory (outside the repo)."""
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    with open(MEMORY_DIR / name, "a", encoding="utf-8") as handle:
        handle.write(text.rstrip() + "\n\n")


def recent_memory(name, chars):
    path = MEMORY_DIR / name
    return path.read_text(encoding="utf-8", errors="replace")[-chars:] if path.exists() else ""


def load_carry(run_name):
    """The finished steps of an unfinished run, by kind, so this run reuses them instead of paying for them again."""
    if not run_name or not re.fullmatch(r"\d{8}-\d{6}", run_name):
        return {}
    folder = RUNS_DIR / run_name
    try:
        state = json.loads((folder / "run_state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    carry = {}
    for step in state.get("steps", []):
        path = folder / (step.get("file") or "-")
        if step.get("status") in ("done", "reused") and step.get("file") and path.exists():
            carry[step["kind"]] = {"text": path.read_text(encoding="utf-8", errors="replace"),
                                   "provider": step.get("provider", ""), "from": state.get("resumed_from") or run_name}
    return carry


class Shift:
    """One night shift: who said what, the latest meeting minutes, and how reports travel up the hierarchy."""

    def __init__(self, run_dir, team, settings, context, carry=None):
        self.run_dir, self.team, self.settings, self.context = run_dir, team, settings, context
        self.carry = dict(carry or {})
        self.latest = {}      # role -> its latest output this run
        self.history = []     # (role, step title, text), in order
        self.minutes, self.notes = "", {}
        self.meetings_held, self.mark = 0, 0
        self.tests = ""   # the latest Godot results from this PC
        self.lane, self.door, self.stuck = "full", "two-way", False
        self.night = night_number(run_dir)
        self.results = {}  # meeting type -> what it concluded (the backbrief, the bar raiser's findings, the andon decision)

    @property
    def lean(self):
        return self.settings["lean"]

    def team_notes(self, role):
        reach = self.settings["report_reach"]
        team = self.team
        above = td.chain_up(team, role)
        below = [k for k in td.order(team) if team[k]["reports_to"] == role]
        parts = [
            f"You are the {team[role]['title']}. You report to: "
            f"{team[above[0]]['title'] + f' ({len(above)} level(s) below the top)' if above else 'the user; you are at the top'}.\n"
            f"Reporting to you: {', '.join(team[k]['title'] for k in below) or 'nobody'}."
        ]
        if above and above[0] in self.latest:
            parts.append(f"FROM YOUR SUPERVISOR ({team[above[0]]['title']}):\n" + clip(self.latest[above[0]], 5000))
        for key in td.order(team):
            if key != role and key in self.latest and role in td.chain_up(team, key)[:reach]:
                parts.append(f"REPORT FROM {team[key]['title']}:\n" + clip(self.latest[key], 4000))
        if self.minutes:
            parts.append("LATEST MEETING MINUTES:\n" + clip(self.minutes, 5000))
        if self.notes.get(role):
            parts.append("CONCLUSIONS FOR YOUR AREA FROM THE MEETING:\n" + "\n".join(f"- {n}" for n in self.notes[role]))
        records = past_archives(team[role]["memory_runs"], self.run_dir.name, self.lean["summary_memory"])
        if records:
            parts.append(f"YOUR MEMORY OF EARLIER NIGHTS:\n" + "\n\n".join(records))
        if notes_path(role).exists():
            keep = 3000 if self.lean["summary_memory"] else 12000
            parts.append("YOUR OWN NOTES FROM EARLIER MEETINGS:\n" + notes_path(role).read_text(encoding="utf-8", errors="replace")[-keep:])
        return "\n\n".join(parts)

    def skip(self, role, kind, title, reason):
        """Show a step the studio skipped on purpose (no AI call), so the steps list explains itself."""
        record = STATE.add_step(role, kind, title)
        record["detail"] = reason
        STATE.finish_step(record, "skipped")
        log(f"{role}: {reason}")

    def step(self, role, kind, title, description, expected, inputs, critical=False, words=0, blind=False):
        """Run one step for a role. Returns its text, or None if the role is off, over budget or (non-critical) failed."""
        check_stop()
        check_run_budget()
        record = STATE.add_step(role, kind, title)
        if kind in self.carry:  # continuing an unfinished run: reuse its finished work, at no cost
            saved = self.carry.pop(kind)
            name = f"{record['n']:02d}_{kind}.md"
            (self.run_dir / name).write_text(saved["text"], encoding="utf-8")
            STATE.finish_step(record, "reused", saved["provider"], name)
            log(f"{role}: reused from run {saved['from']} ({title})")
            self.latest[role] = saved["text"]
            self.history.append((role, title, saved["text"]))
            return saved["text"]
        if role not in team_now()[0] or not role_enabled(role):
            log(f"{role}: switched off in the dashboard, skipped ({title})")
            STATE.finish_step(record, "skipped")
            return None
        over = member_over_budget(role)
        if over:
            log(f"{role}: its budget is used up ({over}), skipped ({title})")
            STATE.finish_step(record, "skipped")
            if critical:
                raise BudgetReached(f"The {title_of(role)}'s budget is used up ({over}) and the night shift cannot go on without it.")
            return None
        if words and self.lean["short_answers"]:
            expected += f" At most {words} words."
        persona = td.role_prompt(team_now()[0], role)
        notes = "(a blind poll: you answer on your own, without the team's reports)" if blind else self.team_notes(role)
        inputs = dict(inputs, context=self.context, team_notes=notes, my_role=persona["role"], my_goal=persona["goal"],
                      my_backstory=persona["backstory"])
        if self.lean["cache_order"]:
            # the shared part first, identical for every member, so the provider can bill it as cached input
            description = ("PROJECT CONTEXT (shared by the whole team):\n{context}\n\n=== YOUR TASK ===\nYou are the "
                           "{my_role}. Your goal: {my_goal}\n{my_backstory}\n\n" + description +
                           "\n\nYOUR PLACE IN THE TEAM, WHAT THEY SENT YOU, AND YOUR MEMORY:\n{team_notes}")
        else:
            description += ("\n\nYOUR PLACE IN THE TEAM, WHAT THEY SENT YOU, AND YOUR MEMORY:\n{team_notes}"
                            "\n\nPROJECT CONTEXT:\n{context}")
        # keep what this member was given, so the user can inspect the step (the shared project context is left out)
        try:
            shown = description.format(**dict(inputs, context=f"(project context: {len(self.context):,} characters, the same for every step)"))
        except (KeyError, IndexError, ValueError):
            shown = description
        prompt_name = f"{record['n']:02d}_{kind}.prompt.md"
        (self.run_dir / prompt_name).write_text(
            f"# {title}\n\nMember: {title_of(role)} ({persona['role']})\nGoal: {persona['goal']}\nBackstory: {persona['backstory']}"
            f"\n\nExpected: {expected}\n\n## What it was asked\n\n{shown}", encoding="utf-8")
        record["prompt"] = prompt_name
        STATE.write()
        try:
            text, used, usage = run_stage(role, description, expected, inputs, shared_persona=self.lean["cache_order"])
        except StopRequested:
            STATE.finish_step(record, "stopped")
            raise
        except Exception as exc:
            STATE.finish_step(record, "failed", usage=getattr(exc, "usage", None))
            if critical:
                raise
            log(f"{role}: gave up on this step, the team carries on without it ({str(exc)[:200]})")
            return None
        name = f"{record['n']:02d}_{kind}.md"
        (self.run_dir / name).write_text(text, encoding="utf-8")
        STATE.finish_step(record, "done", used, name, usage)
        self.latest[role] = text
        self.history.append((role, title, text))
        return text

    def meeting(self, m, work):
        """Hold one meeting of the types in team_defaults.MEETING_TYPES. `work` holds what the meeting needs:
        brief, design, code_output, bug_report. Returns what it concluded, or None."""
        team, settings = team_now()
        kind, label, who = m["type"], m["name"], m.get("members", {})
        info = td.MEETING_TYPES[kind]
        trigger = info.get("trigger")
        if not m["enabled"]:
            return None
        if trigger == "stuck" and not self.stuck:
            return None
        if trigger == "one_way_door" and self.door != "one-way":
            return None
        if not trigger and (self.lane == "fast" or not td.meeting_held(m, self.night)):
            if self.lane != "fast":
                log(f"{label}: not due tonight (held every {m['every']} nights; this is night {self.night})")
            return None
        if trigger and td.meeting_calls(team, m):
            STATE.set(planned_steps=STATE.data["planned_steps"] + td.meeting_calls(team, m))  # pulled: now planned
        self.meetings_held += 1
        n = self.meetings_held
        agenda = m["agenda"] or ""
        log(f"meeting {n}: {label} ({info['name']})")
        since = "\n\n".join(f"{title_of(r)} - {t}:\n{clip(x, 2500)}" for r, t, x in self.history[self.mark:]) \
            or "(no new work since the last meeting)"
        keys = ", ".join(td.order(team))
        result = None

        if kind == "silent_read":
            result = self.step(
                who.get("recorder"), f"meeting{n}_silent_read", f"{label}: {title_of(who.get('recorder'))} reads the work and sends the minutes",
                description=("Silent Read ({label}). Nobody talks: you read everything the team wrote since the last meeting "
                             "and write the minutes. First DECISIONS: (what is settled), then one line per member who needs "
                             "it in the form FOR role_key: conclusion (at most {bullets} per member, concrete and "
                             "actionable), then OPEN: (what is still undecided). Valid role keys: {keys}.{agenda}"
                             "\n\nWHAT THE TEAM WROTE:\n{since}"),
                expected="DECISIONS, FOR role_key lines, OPEN.", words=300,
                inputs={"label": label, "bullets": str(settings["relay_bullets"]), "keys": keys, "since": since,
                        "agenda": f"\n\nAGENDA: {agenda}" if agenda else ""})
            self.keep_minutes(result, label, n, [who.get("recorder")])

        elif kind == "backbrief":
            doer, approver = who.get("doer"), who.get("approver")
            said = self.step(
                doer, f"meeting{n}_backbrief", f"{label}: {title_of(doer)} says back the plan",
                description=("Backbrief ({label}). Before you build, say back the order in your own words so a mistake is "
                             "caught now, not after the expensive build. Read the files you name with your tools. Write "
                             "exactly these lines: INTENT: (what the change is for), FILES: (each file you will change), "
                             "NOT TOUCHING: (what you will leave alone), RISK: (the riskiest part), CHECK: (how the result "
                             "can be checked).{agenda}\n\nBRIEF:\n{brief}\n\nREFINED BRIEF:\n{design}"),
                expected="Five lines: INTENT, FILES, NOT TOUCHING, RISK, CHECK.", words=150,
                inputs={"label": label, "brief": work.get("brief", ""), "design": work.get("design", ""),
                        "agenda": f"\n\nAGENDA: {agenda}" if agenda else ""})
            if said:
                answer = self.step(
                    approver, f"meeting{n}_backbrief_answer", f"{label}: {title_of(approver)} answers GO or corrects",
                    description=("Backbrief ({label}). The {doer_title} said back tonight's order. Compare it with the brief. "
                                 "Answer GO on the first line if it is right. Otherwise write CORRECT on the first line and "
                                 "then each correction on its own line.\n\nBRIEF:\n{brief}\n\nWHAT THEY SAID BACK:\n{said}"),
                    expected="GO, or CORRECT followed by the corrections.", words=120,
                    inputs={"label": label, "doer_title": title_of(doer), "brief": work.get("brief", ""), "said": said})
                result = f"{said}\n\nANSWER FROM THE {title_of(approver).upper()}:\n{answer or 'GO (no answer)'}"

        elif kind == "bar_raiser":
            outsider = who.get("reviewer")
            result = self.step(
                outsider, f"meeting{n}_bar_raiser", f"{label}: {title_of(outsider)} looks for how it would fail",
                description=("Bar Raiser ({label}). You did not work on this change, so you see it fresh. Assume it was "
                             "merged and failed in the game. Read the files it changes with your tools, then name the three "
                             "likeliest reasons it failed, each with file, line and the symptom a player would see. "
                             "Symptoms only: do not rewrite the code. Say NONE FOUND if you truly see no risk.{agenda}"
                             "\n\nBRIEF:\n{brief}\n\nTHE CHANGE:\n{code_output}"),
                expected="Up to three numbered failure reasons with file, line and symptom, or NONE FOUND.", words=250,
                inputs={"label": label, "brief": work.get("brief", ""), "code_output": work.get("code_output") or "(no code)",
                        "agenda": f"\n\nAGENDA: {agenda}" if agenda else ""}, blind=True)

        elif kind == "andon":
            recorder, approver = who.get("recorder"), who.get("approver")
            report = self.step(
                recorder, f"meeting{n}_andon", f"{label}: {title_of(recorder)} pulls the cord",
                description=("Andon Cord ({label}). The work is stuck: {why}. Write exactly four lines: SITUATION: what is "
                             "wrong now. BACKGROUND: what was tried tonight. ASSESSMENT: why it is still failing. "
                             "RECOMMENDATION: publish as a draft with a warning, or stop and leave it for the next night, and "
                             "why.\n\nLATEST BUG REPORT:\n{bug_report}\n\nGODOT TESTS:\n{tests}"),
                expected="Four lines: SITUATION, BACKGROUND, ASSESSMENT, RECOMMENDATION.", words=150,
                inputs={"label": label, "why": self.stuck_reason, "bug_report": clip(work.get("bug_report", ""), 4000),
                        "tests": self.tests or "(not run)"})
            decision = self.step(
                approver, f"meeting{n}_andon_decision", f"{label}: {title_of(approver)} decides",
                description=("Andon Cord ({label}). Read the report and decide. The first line must be exactly SHIP-DRAFT "
                             "(open the draft PR with a clear warning for the user) or STOP (publish nothing; the next night "
                             "picks it up). Then one line saying why.\n\nREPORT:\n{report}"),
                expected="SHIP-DRAFT or STOP, then one line why.", words=60,
                inputs={"label": label, "report": report or self.stuck_reason})
            stop = bool(decision and re.match(r"\s*STOP", decision, re.I))
            result = f"{report or ''}\n\nDECISION: {'STOP' if stop else 'SHIP-DRAFT'}\n{decision or '(no answer: ship as a draft)'}"
            self.results["andon_stop"] = stop
            remember("open_bugs.md", f"Andon Cord pulled in run {self.run_dir.name}:\n{result}")

        elif kind == "delphi":
            panel = [k for k in who.get("panel", []) if k in team]
            recorder = who.get("recorder")
            question = agenda or ("Tonight's task is a one-way door (hard to undo). Should the team do it tonight, and how "
                                  "should it be done to keep it safe? Give your answer and your single strongest reason.")
            answers = []
            for key in panel:
                answer = self.step(
                    key, f"meeting{n}_delphi_{key}", f"{label}: {title_of(key)} answers on its own",
                    description=("Delphi Poll ({label}). Answer the question below on your own: you cannot see the others' "
                                 "answers. First line: your answer. Then your reasons and what would change your mind."
                                 "\n\nQUESTION:\n{question}\n\nTONIGHT'S BRIEF:\n{brief}"),
                    expected="Your answer on the first line, then reasons.", words=150,
                    inputs={"label": label, "question": question, "brief": work.get("brief", "")}, blind=True)
                if answer:
                    answers.append(answer)
            if answers:
                anonymous = "\n\n".join(f"PANELLIST {chr(65 + i)}:\n{a}" for i, a in enumerate(answers))
                result = self.step(
                    recorder, f"meeting{n}_delphi_merge", f"{label}: {title_of(recorder)} merges the answers",
                    description=("Delphi Poll ({label}). Merge the anonymous answers. Write AGREED: (where they agree), "
                                 "SPLIT: (where they differ, keeping the minority view and its reason), DECISIONS: (what the "
                                 "team should do), and FOR role_key: conclusion lines for members who need one. Valid role "
                                 "keys: {keys}.\n\nQUESTION:\n{question}\n\nANSWERS:\n{answers}"),
                    expected="AGREED, SPLIT, DECISIONS and FOR role_key lines.", words=300,
                    inputs={"label": label, "question": question, "answers": anonymous, "keys": keys})
                self.keep_minutes(result, label, n, [recorder])

        if result:
            self.results[kind] = result
        self.mark = len(self.history)
        return result

    def keep_minutes(self, minutes, label, n, keepers):
        if not minutes:
            return
        self.minutes = minutes
        self.notes = self.parse_conclusions(minutes)
        STATE.set(relay=minutes, notes={k: "\n".join(v) for k, v in self.notes.items()})
        entry = f"## Run {self.run_dir.name}, meeting {n} ({label})\n{minutes}\n"
        remember("minutes.md", entry)
        for keeper in {k for k in keepers if k in self.team}:
            with open(notes_path(keeper), "a", encoding="utf-8") as handle:
                handle.write("\n" + entry)
            trim_notes(keeper, self.team[keeper]["memory_runs"])

    def parse_conclusions(self, minutes):
        out = {}
        for key, text in re.findall(r"^\s*(?:FOR|TO)\s+([a-z0-9_]+)\s*:\s*(.+)$", minutes or "", re.M):
            if key in self.team:
                out.setdefault(key, []).append(text.strip())
        return out

    def meetings_at(self, when, **work):
        for m in team_now()[1]["meetings"]:
            if m["when"] == when:
                self.meeting(m, work)

    stuck_reason = ""

    def custom_steps(self, phase, so_far):
        """The members the user created for this phase. Returns [(title, text)]."""
        out = []
        for key in td.custom_in(self.team, phase):
            task = self.team[key]["task"]
            text = self.step(
                key, f"{phase}_{key}", f"{self.team[key]['title']}: {clip(task, 60).splitlines()[0]}",
                description=("Your task tonight: {task}\n\nUse your tools to read the files you need, and name them. Stay on "
                             "tonight's task. Do not write code unless your task says so.\n\nWHAT THE TEAM HAS SO FAR:\n{so_far}"),
                expected="Your report for tonight.", inputs={"task": task, "so_far": clip(so_far, 12000)})
            if text:
                out.append((self.team[key]["title"], text))
        return out


def godot_round(shift, code_output, round_no):
    """Run the project's Godot suites on this PC with the change applied (a studio step, not an AI call).
    Returns a plain summary, or "" when local tests are off."""
    _, settings = team_now()
    if not settings["godot_path"] or settings["godot_when"] == "off":
        return ""
    blocks = FILE_RE.findall(code_output or "")
    if not blocks:
        return ""
    check_stop()
    record = STATE.add_step("godot", f"godot_r{round_no}", f"Godot runs the tests on your PC (round {round_no})")
    record["ai"] = False

    def progress(text):
        record["detail"] = text
        STATE.write()
        log(f"godot: {text}")

    try:
        result = gt.run_suites(settings["godot_path"], PROJECT_ROOT, STUDIO_DIR / "godot_scratch", blocks, safe_target,
                               shift.run_dir / f"godot_r{round_no}",
                               only=[x for x in settings["godot_suites"].split(",") if x.strip()] or None,
                               timeout=settings["godot_timeout"], stop_check=check_stop, progress=progress)
        summary = gt.summarize(result)
        status = "done"
        log(f"godot: {result['passed']} of {len(result['results'])} suites passed, {result['failures']} failures")
    except StopRequested:
        STATE.finish_step(record, "stopped")
        raise
    except Exception as exc:
        summary = f"The studio could not run Godot on this PC: {str(exc)[:500]}"
        status = "failed"
        log(f"godot: {summary}")
    name = f"{record['n']:02d}_godot_r{round_no}.md"
    (shift.run_dir / name).write_text(summary, encoding="utf-8")
    STATE.finish_step(record, status, "Godot (this PC)", name)
    shift.tests = summary
    return summary


def automatic_report(run_dir, status, message):
    """A report written by the studio itself (no AI call) when a night shift ends early."""
    steps = STATE.data["steps"]
    done = [s for s in steps if s["status"] in ("done", "reused")]
    left = [s for s in steps if s["status"] in ("running", "stopped", "failed")]
    lines = [f"# Night shift {run_dir.name}: {status}", "",
             "Automatic report written by the studio (no AI was asked, so nothing was spent on it).", "",
             f"Why it ended: {message}", "", f"Task: {STATE.data.get('task') or 'not chosen yet'}", "",
             f"## Done ({len(done)} steps)"]
    lines += [f"- {s['title']} ({s['provider'] or 'reused'})" for s in done] or ["- nothing"]
    lines += ["", "## Not finished"]
    lines += [f"- {s['title']}: {s['status']}" for s in left] or ["- the next step had not started"]
    lines += ["", "## Next",
              "Press Start in the dashboard with 'Continue the unfinished night shift' ticked. The finished steps are",
              "reused at no cost, and the team picks up at the step it stopped on.", "",
              f"## Spending\n${STATE.data['spent_usd']:.2f}, {STATE.data['spent_tokens']:,} tokens"]
    text = "\n".join(lines)
    (run_dir / "boss_report.md").write_text(text, encoding="utf-8")
    remember("boss_reports.md", f"## Run {run_dir.name} ({status}, automatic)\n{text}")
    STATE.set(report="boss_report.md")


def main():
    global STEP_LOG, STATE
    print_key_diagnostic()
    if not any(KEYS.values()):
        sys.exit("No API keys found. Check that .env is in the project folder or its parent.")

    run_dir = RUNS_DIR / datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)
    STEP_LOG = run_dir / "00_steps.txt"
    try:
        STOP_FLAG.unlink()  # a stale stop request from an earlier run
    except OSError:
        pass
    team, settings = team_now()
    carry = load_carry(RESUME_FROM)
    STATE = RunState(run_dir, team, settings,
                     max(0, td.plan_count(team, settings, "full", night_number(run_dir), with_triggered=False) - len(carry)))
    STATE.set(resumed_from=RESUME_FROM if carry else "", outcome="", pr="", report="")
    if carry:
        log(f"Continuing run {RESUME_FROM}: {len(carry)} finished steps will be reused at no cost.")
    threading.Thread(target=heartbeat, daemon=True).start()
    try:
        night_shift(run_dir, team, settings, carry)
        STATE.set(status="finished")
    except StopRequested:
        log("Stopped from the dashboard. The finished steps are in the run folder.")
        STATE.set(status="stopped", message="Stopped from the dashboard.")
        automatic_report(run_dir, "stopped", "you pressed Stop in the dashboard")
    except BudgetReached as exc:
        log(f"{exc} The night shift stopped; the finished steps are in the run folder.")
        STATE.set(status="budget", message=str(exc))
        automatic_report(run_dir, "budget reached", str(exc))
    except Exception as exc:
        log(f"The night shift failed: {str(exc)[:500]}")
        STATE.set(status="failed", message=str(exc)[:2000])
        automatic_report(run_dir, "failed", str(exc)[:500])
        raise


BRIEF_CONTRACT = (
    "Write the dispatch contract, exactly these lines and nothing else:\n"
    "TASK: <roadmap task id> <task title>\n"
    "LANE: FAST or FULL\n"
    "DOOR: ONE-WAY or TWO-WAY (ONE-WAY means hard to undo: save files, data formats, ownership of hot files, deleting things)\n"
    "GOAL: <one sentence: what changes for the player or the project>\n"
    "FILES: <the files to read or change, comma-separated>\n"
    "DONE WHEN: <how anyone can check it is done>\n"
    "LEAVE TO THE USER: <what needs a human playtest, a look at the screen or an art approval, or 'nothing'>\n"
    "WHY: <one line: why this task tonight>\n{lanes}")
LANE_RULE = ("Write LANE: FAST only for a small, reversible fix in one or two files that needs no design or art decision; "
             "the night then skips planning and meetings. Anything else is LANE: FULL.")


def night_shift(run_dir, team, settings, carry):
    today = datetime.now().strftime("%Y-%m-%d")
    directive = read_directive()
    context = build_context(settings)
    current = current_version()
    log(f"Project version {current}. Starting the Night Shift. Run folder: {run_dir}")
    log("Team: " + "; ".join(f"{k} reports to {team[k]['reports_to'] or 'the user'}" for k in td.order(team)))
    shift = Shift(run_dir, team, settings, context, carry)
    lean = settings["lean"]
    STATE.set(night=shift.night, lean=[k for k, v in lean.items() if v])
    log(f"Night {shift.night}. Cost savers on: {', '.join(k for k, v in lean.items() if v) or 'none'}. "
        f"Shared context: about {len(context) // 4:,} tokens per call.")
    last_report = recent_memory("boss_reports.md", 3000 if lean["summary_memory"] else 6000) or "(no earlier report)"

    # ---- 1. The boss (or the chosen lead) picks the task: the dispatch contract ----
    lead = next((k for k in [settings["lead"], "reviewer", "manager"] if k in team and role_enabled(k)), settings["lead"])
    brief = shift.step(
        lead, "brief", f"{title_of(lead)} picks the task",
        description=("You lead tonight's night shift. Read the project context, the directive and your last report to the "
                     "user. If the last night shift left work unfinished, continue it unless the directive says otherwise. "
                     "Before you choose, check the repo with your tools: read the files the task touches. Never guess what "
                     "a file contains. Choose the single open roadmap task marked [team] that best fits. Do not choose work "
                     "reserved for another agent or marked [you]. Do not build anything in docs/DESIGN_PROPOSALS.md unless "
                     "the directive asks for it. {abilities} Choose a task, or the part of a task, that the team can finish. "
                     "Follow what the user told you in the chat.\n\n{brief_format}"
                     "\n\nDIRECTIVE:\n{directive}\n\nYOUR LAST REPORT TO THE USER:\n{last_report}"
                     "\n\nRECENT CHAT WITH THE USER:\n{chat}"),
        expected=("The dispatch contract, line by line." if lean["short_answers"] else
                  "A three-point technical brief whose first line names one roadmap task id."),
        words=250,
        inputs={"brief_format": BRIEF_CONTRACT.replace("{lanes}", LANE_RULE if lean["fast_lane"] else "Always write LANE: FULL.")
                if lean["short_answers"] else "Write a three-point technical brief whose first line names the task id, "
                "then a line DOOR: ONE-WAY or DOOR: TWO-WAY (ONE-WAY means hard to undo)." +
                (" Add a line LANE: FAST for a small, reversible fix in one or two files, otherwise LANE: FULL."
                 if lean["fast_lane"] else ""),
                "directive": directive, "last_report": last_report, "chat": recent_chat(12, 5000),
                "abilities": ("The team reads and edits files, and the studio runs the project's automated Godot 4.7.2 "
                              "test suites on the user's PC after each build; nobody can playtest, look at the screen or "
                              "approve art." if settings["godot_path"] and settings["godot_when"] != "off" else
                              "The team can only read and edit files: it cannot run Godot, playtest, look at the screen "
                              "or approve art.")}, critical=True)
    if not brief:
        raise RuntimeError("Nobody could pick the task: the lead is switched off.")
    task_line = next((l for l in brief.strip().splitlines() if l.strip()), "")
    STATE.set(task=re.sub(r"^\s*TASK\s*:\s*", "", task_line)[:200])
    if lean["fast_lane"] and re.search(r"^\W*LANE\s*:\s*\W*FAST", brief, re.M | re.I):
        shift.lane = "fast"
    if re.search(r"^\W*DOOR\s*:\s*\W*ONE[- ]WAY", brief, re.M | re.I):
        shift.door = "one-way"
    if shift.lane == "fast":   # fewer steps tonight
        done = len(STATE.data["steps"])
        STATE.set(planned_steps=done + 1 + max(0, td.plan_count(team, settings, "fast", shift.night, False) - 1 - len(shift.carry)))
    STATE.set(lane=shift.lane, door=shift.door)
    log(f"Lane: {shift.lane.upper()}; door: {shift.door}")
    shift.meetings_at("start", brief=brief)

    # ---- 2. Planning (the fast lane skips it: the brief is the plan) ----
    design, art_notes, extra_planning = brief, "", ""
    if shift.lane == "fast":
        shift.skip("manager", "planning_skipped", "Planning is skipped (fast lane)",
                   "the boss marked tonight's task LANE: FAST, so the brief goes straight to the programmer")
    else:
        design, art_notes, extra_planning = planning(shift, lead, brief)
        shift.meetings_at("after_planning", brief=brief, design=design)
    shift.meetings_at("before_build", brief=brief, design=design)
    backbrief = shift.results.get("backbrief", "")

    # ---- 3. Build, then the fix loop: test -> check -> bug report -> fix, until clean or out of rounds ----
    code_output, bug_report = "", ""
    if role_enabled("programmer"):
        code_output = shift.step(
            "programmer", "code_r0", f"{title_of('programmer')} writes the code",
            description=("Before you write, read every file you will change in full, using your tools (page long files with "
                         "start_line). Each FILE block must contain the complete updated file, and you must not change lines "
                         "you did not read. Implement the brief in the Godot project. Work only on the chosen roadmap task. "
                         "Follow the art notes, the backbrief answer and the meeting conclusions for your area where they "
                         "apply. Follow the output format below exactly.\n\nOUTPUT FORMAT:\n{protocol}\n\nBRIEF:\n{design}"
                         "\n\nBACKBRIEF:\n{backbrief}\n\nART NOTES:\n{art_notes}\n\nOTHER PLANNING:\n{extra}"),
            expected="File blocks, one changelog entry block and any roadmap status lines, in the required format.",
            inputs={"protocol": PROTOCOL, "design": design, "backbrief": backbrief or "(none)",
                    "art_notes": art_notes or "(none)", "extra": extra_planning or "(none)"},
            critical=True) or ""
        code_output, bug_report = fix_loop(shift, brief, code_output)
    else:
        log("programmer: switched off in the dashboard, so no code is written this run")
    if code_output:
        shift.meetings_at("after_build", brief=brief, design=design, code_output=code_output, bug_report=bug_report)

    # ---- 4. Review: the user's review members, the Bar Raiser, then the boss ----
    reviewers = shift.custom_steps("review", f"BRIEF:\n{brief}\n\nPROGRAMMER OUTPUT:\n{code_output or '(no code)'}\n\nBUG REPORT:\n{bug_report}")
    if code_output:
        shift.meetings_at("before_review", brief=brief, design=design, code_output=code_output, bug_report=bug_report)
    outside = shift.results.get("bar_raiser", "")
    review = shift.step(
        "reviewer", "review", f"{title_of('reviewer')} reviews everything",
        description=("Use your tools to read each original file the programmer changed, and check the output against what is "
                     "really there. Review the change against the brief, the roadmap task and AGENTS.md. Weigh the final bug "
                     "report, the Bar Raiser's failure reasons and the review reports. Find real defects and rule breaks: a "
                     "missing changelog entry, unsigned work, claims that code was tested, edits to art or hot files. Start "
                     "your answer with APPROVE or REVISE, then the issues ranked by severity.\n\nBRIEF:\n{brief}"
                     "\n\nPROGRAMMER OUTPUT:\n{code_output}\n\nFINAL BUG REPORT:\n{bug_report}\n\nGODOT TESTS ON THE USER'S "
                     "PC (latest):\n{tests}\n\nBAR RAISER:\n{outside}\n\nREVIEW REPORTS:\n{reviews}"),
        expected="A verdict line (APPROVE or REVISE) followed by severity-ranked issues.", words=400,
        inputs={"brief": brief, "code_output": code_output or "(no code this run)", "bug_report": bug_report or "(no bug report)",
                "tests": shift.tests or "(not run)", "outside": outside or "(no Bar Raiser tonight)",
                "reviews": "\n\n".join(f"FROM {t.upper()}:\n{x}" for t, x in reviewers) or "(none)"}) \
        or "(not reviewed: the Boss is switched off)"
    notes = "\n\n".join(f"{title_of(r)} - {t}:\n{clip(x, 2000)}" for r, t, x in shift.history if r != "programmer")
    archive = shift.step(
        "archivist", "archive", f"{title_of('archivist')} records the night",
        description=("Write a plain record of this night: the task, the lane, what each member decided, what the meetings "
                     "concluded, the bugs found and fixed, the boss's verdict, and one lesson for next time. Do not repeat "
                     "the code. End with one line that starts SUMMARY: and sums up the night in at most 30 words; the team "
                     "remembers earlier nights by that line.\n\nMODELS USED:\n{models}\n\nNOTES FROM THE NIGHT:\n{notes}"),
        expected="A short record in plain English, ending with a SUMMARY: line.", words=350,
        inputs={"models": "\n".join(f"{k}: {v}" for k, v in PROVIDER_USED.items()), "notes": notes}) \
        or f"Task: {task_line}\nVerdict: {review.splitlines()[0] if review else 'none'}"
    (run_dir / "archive.md").write_text(archive, encoding="utf-8")
    summary = re.search(r"^\W*SUMMARY\s*:\s*(.+)$", archive, re.M | re.I)
    summary = summary.group(1).strip() if summary else \
        f"{STATE.data.get('task', '')[:80]}; boss verdict {review.split(None, 1)[0] if review.strip() else 'none'}"
    remember("night_summaries.md", f"- night {shift.night}, run {run_dir.name}: {clip(summary, 300)}")

    # ---- 5. Publish (unless the Andon Cord said STOP), then the boss reports to the user ----
    if shift.results.get("andon_stop"):
        outcome, message = "held", ("The Andon Cord was pulled and the decision was STOP: nothing was published. The work "
                                    "is in the run folder and the next night shift picks it up.")
    else:
        outcome, message = apply_and_publish(shift, brief, code_output, review, archive, current, today)
    STATE.set(outcome=outcome, pr=message if "/pull/" in message else "")
    log(message)
    reporter = "reviewer" if role_enabled("reviewer") else lead
    steps = "\n".join(f"- {s['title']}: {s['status']}" + (f" ({s['provider']})" if s.get("provider") else "")
                      for s in STATE.data["steps"])
    spend = (f"${STATE.data['spent_usd']:.2f} and {STATE.data['spent_tokens']:,} tokens so far; "
             f"{STATE.data.get('spent_cached', 0):,} input tokens were billed as cached")
    report = shift.step(
        reporter, "boss_report", f"{title_of(reporter)} reports to you",
        description=("You report to the user, who owns the studio. Write tonight's report in plain English, with these "
                     "headings: 1. What was done tonight (who did what, with results and file names). 2. What is in progress "
                     "or unfinished, and why. 3. What is next: the plan for the next night shift. 4. What you need from the "
                     "user: decisions, approvals, answers (say plainly if nothing). 5. Problems and risks. 6. Spending. Use "
                     "the meetings and the review. Do not claim anything was played in Godot.\n\nTASK:\n{brief}\n\nLANE: "
                     "{lane}\n\nEVERY STEP:\n{steps}\n\nREVIEW:\n{review}\n\nANDON CORD:\n{andon}\n\nPUBLISHING:\n{publish}"
                     "\n\nSPENDING:\n{spend}\n\nYOUR LAST REPORT:\n{last_report}"),
        expected="A report with the six headings.", words=700,
        inputs={"brief": brief, "lane": shift.lane, "steps": steps, "review": clip(review, 4000), "publish": message,
                "andon": shift.results.get("andon", "(not pulled)"), "spend": spend, "last_report": clip(last_report, 2500)})
    if report:
        (run_dir / "boss_report.md").write_text(report, encoding="utf-8")
        remember("boss_reports.md", f"## Run {run_dir.name}\n{report}")
        STATE.set(report="boss_report.md")
    else:
        automatic_report(run_dir, "finished", "the boss could not write the report (switched off, over budget or failed)")
    shift.meetings_at("end", brief=brief, code_output=code_output, bug_report=bug_report)
    log(f"Run folder: {run_dir}")
    print("\n########## SHIFT COMPLETE ##########")


def planning(shift, lead, brief):
    """The full lane's planning: work plan, ideas, design, art plan, coherence, and the user's planning members.
    Returns (design, art_notes, extra_planning)."""
    team = shift.team
    plan = ""
    if lead != "manager":
        plan = shift.step(
            "manager", "plan", f"{title_of('manager')} writes the work plan",
            description=("You run how the team works. Turn the brief into a work plan for tonight: for each switched-on "
                         "member, what they must do and hand over, and to whom. Keep everyone on the one task. Point out "
                         "any member whose work is not needed tonight.\n\nBRIEF:\n{brief}\n\nTHE TEAM:\n{tree}"),
            expected="A work plan: one short line per team member.", words=250,
            inputs={"brief": brief, "tree": tree_text(team)}) or ""
    ideas = shift.step(
        "visionary", "ideas", f"{title_of('visionary')} thinks ahead",
        description=("Think ahead beyond the brief. Using your tools, read the art and design docs the task touches, then "
                     "propose up to three bold, outside-the-box ideas for its art and gameplay that fit the project's "
                     "direction. Mark each idea as optional. Use your memory of earlier nights. Do not write code."
                     "\n\nBRIEF:\n{brief}\n\nWORK PLAN:\n{plan}"),
        expected="Up to three optional ideas, each with a one-line reason and the doc it draws on.", words=250,
        inputs={"brief": brief, "plan": plan or "(none)"}) or "(the Visionary did not work tonight)"
    design = shift.step(
        "designer", "design", f"{title_of('designer')} refines the brief",
        description=("Before you refine, read the scripts and docs the chosen task touches, using your tools, and name them. "
                     "Refine the brief with the timings, values and checks its roadmap task needs. Do not invent new "
                     "mechanics. Where the roadmap or the user has not decided a design point, write it as a question. "
                     "Adopt a visionary idea only where the roadmap supports it.\n\nBRIEF:\n{brief}\n\nWORK PLAN:\n{plan}"
                     "\n\nVISIONARY IDEAS:\n{ideas}"),
        expected="A refined brief, plus a list of open design questions.", words=400,
        inputs={"brief": brief, "plan": plan or "(none)", "ideas": ideas}) or brief
    art_plan = shift.step(
        "art_director", "art_plan", f"{title_of('art_director')} writes the art plan",
        description=("Using your tools, read docs/ART_PRODUCTION_PROGRESS.md, docs/ART_DIRECTION.md and any art or room doc "
                     "the task touches. Write the art plan for this task: what must be drawn or changed, and the visual "
                     "rules each piece must follow. Never change files under art/; new art always needs the user's "
                     "approval. Say so plainly if no art change is needed.\n\nREFINED BRIEF:\n{design}\n\nVISIONARY IDEAS:\n{ideas}"),
        expected="An art plan, or 'no art change needed'.", words=250,
        inputs={"design": design, "ideas": ideas}) or "(no art plan tonight)"
    art_notes = shift.step(
        "art_polish", "art_polish", f"{title_of('art_polish')} checks coherence",
        description=("Check the art plan against docs/ART_DIRECTION.md and the existing art docs. Read the files with your "
                     "tools before you judge them. Find clashes in style, palette or naming, and say how to fix each."
                     "\n\nART PLAN:\n{art_plan}"),
        expected="Coherence notes: approved items, and a fix for each clash.", words=200,
        inputs={"art_plan": art_plan}) or art_plan
    planners = shift.custom_steps("planning", f"BRIEF:\n{brief}\n\nREFINED BRIEF:\n{design}\n\nART NOTES:\n{art_notes}")
    return design, art_notes, "\n\n".join(f"FROM {t.upper()}:\n{x}" for t, x in planners)


def tests_clean(summary):
    """True when local Godot tests are off or every suite passed."""
    return not summary or "All suites passed." in summary


def fix_loop(shift, brief, code_output):
    """Test -> check -> bug report -> fix, repeated up to the set number of fix rounds; stops early when clean.
    Returns (final code_output, final bug_report). Sets shift.stuck when problems are left at the end."""
    _, settings = team_now()
    lean = settings["lean"]
    performance, other_checks, bug_report, tests = "", "", "", ""
    team = shift.team

    def rounds_unused(round_no):   # the loop ended early: take the rounds it did not need off tonight's plan
        left = settings["fix_rounds"] - round_no
        per_round = sum(1 for k in ("programmer", "bug_checker", "archivist") if td._on(team, k))
        if left > 0:
            STATE.set(planned_steps=max(len(STATE.data["steps"]), STATE.data["planned_steps"] - left * per_round))

    old_bugs = recent_memory("open_bugs.md", 3000 if lean["summary_memory"] else 6000) or "(no open bugs recorded)"
    for round_no in range(settings["fix_rounds"] + 1):
        tests = godot_round(shift, code_output, round_no) if settings["godot_when"] == "every_round" else ""
        bugs = shift.step(
            "bug_checker", f"bugs_r{round_no}", f"{title_of('bug_checker')} checks the code (round {round_no})",
            description=("Read the programmer's output and each original file it changes, using your tools. Look for real "
                         "bugs: broken references, wrong types, null access, missing signals, edits to hot files or art. "
                         "Report only bugs you can point to. Use the Godot test results where there are any. If you find "
                         "none, write exactly NO BUGS FOUND on the first line.\n\nBRIEF:\n{brief}\n\nGODOT TESTS ON THE "
                         "USER'S PC:\n{tests}\n\nPROGRAMMER OUTPUT:\n{code_output}"),
            expected="A numbered list of bugs, each with file, line and severity, or NO BUGS FOUND.", words=300,
            inputs={"brief": brief, "code_output": code_output, "tests": tests or "(not run this round)"})
        checker_worked = bugs is not None
        bugs = bugs or (tests or "(the Bug Checker did not work this round)")
        if round_no == 0:
            performance = shift.step(
                "performance", "performance", f"{title_of('performance')} judges the cost",
                description=("Judge the cost of the programmer's output: per-frame work, allocations, node counts and scene "
                             "loads. Name only costs you can see in the code. Refer to docs/PERFORMANCE.md where it "
                             "applies. If you see none, write NO RISKS FOUND.\n\nPROGRAMMER OUTPUT:\n{code_output}"),
                expected="Performance risks ranked by severity, or NO RISKS FOUND.", words=200,
                inputs={"code_output": code_output}) or "(no performance check tonight)"
            checks = shift.custom_steps("checks", f"BRIEF:\n{brief}\n\nPROGRAMMER OUTPUT:\n{code_output}")
            other_checks = "\n\n".join(f"FROM {t.upper()}:\n{x}" for t, x in checks) or "(none)"
        clean = checker_worked and re.match(r"\W*NO BUGS FOUND", bugs, re.I) and tests_clean(tests) \
            and (round_no or not re.search(r"\b(high|critical)\b", performance, re.I))
        if lean["skip_clean_report"] and clean:
            shift.skip("archivist", f"bug_report_r{round_no}", f"{title_of('archivist')}'s bug report is skipped (round {round_no})",
                       "everything is clean: the bug checker found nothing" +
                       (" and every Godot suite passed" if tests else "") + ", so no report and no fix are needed")
            bug_report = "NO FIX NEEDED (clean: the bug checker found nothing" + (", all Godot suites passed)" if tests else ")")
            rounds_unused(round_no)
            break
        bug_report = shift.step(
            "archivist", f"bug_report_r{round_no}", f"{title_of('archivist')} reports the bugs to the Programmer (round {round_no})",
            description=("Collect the findings into one bug report for the programmer. Include the bug checker's, the "
                         "performance tester's and the other checks' real findings, every failing Godot test suite, and any "
                         "old open bug that concerns the files this change touches. Leave out anything outside tonight's "
                         "task. Start with exactly FIX NEEDED or NO FIX NEEDED on the first line, then a numbered list: "
                         "file, line, what is wrong, what to do. If a Godot suite failed, it is FIX NEEDED.\n\nGODOT TESTS "
                         "ON THE USER'S PC:\n{tests}\n\nBUG CHECKER:\n{bugs}\n\nPERFORMANCE TESTER:\n{performance}"
                         "\n\nOTHER CHECKS:\n{other}\n\nOLD OPEN BUGS:\n{old_bugs}\n\nPROGRAMMER OUTPUT:\n{code_output}"),
            expected="FIX NEEDED or NO FIX NEEDED, then a numbered bug list.", words=350,
            inputs={"bugs": bugs, "performance": performance, "other": other_checks, "old_bugs": old_bugs,
                    "code_output": code_output, "tests": tests or "(not run this round)"}) or bugs
        if re.match(r"\W*NO FIX NEEDED", bug_report, re.I) or round_no == settings["fix_rounds"]:
            rounds_unused(round_no)
            break
        fixed = shift.step(
            "programmer", f"code_r{round_no + 1}", f"{title_of('programmer')} fixes the reported bugs (round {round_no + 1})",
            description=("The archivist reports these bugs in your output. Fix them. Read the files again with your tools "
                         "where you need to. Your new output replaces your previous one completely: repeat every FILE "
                         "block that belongs in the change, with the fixes applied, the changelog entry and the roadmap "
                         "lines.\n\nOUTPUT FORMAT:\n{protocol}\n\nBUG REPORT:\n{bug_report}\n\nYOUR PREVIOUS OUTPUT:\n{code_output}"),
            expected="The complete corrected output in the required format.",
            inputs={"protocol": PROTOCOL, "bug_report": bug_report, "code_output": code_output})
        if fixed:
            code_output = fixed
    if settings["godot_when"] == "final":   # in every_round mode the last code was already tested in its round
        tests = godot_round(shift, code_output, "final")
    problems_left = not re.match(r"\W*NO FIX NEEDED", bug_report or "", re.I)
    if problems_left or not tests_clean(tests):
        shift.stuck = True
        shift.stuck_reason = ("Godot tests still fail after the fix loop" if not tests_clean(tests) else
                              "the last bug report still says FIX NEEDED after every fix round")
        log(f"stuck: {shift.stuck_reason}")
    if bug_report:
        MEMORY_DIR.mkdir(parents=True, exist_ok=True)
        (MEMORY_DIR / "open_bugs.md").write_text(f"From run {shift.run_dir.name}:\n{bug_report}", encoding="utf-8")
    return code_output, bug_report


def apply_and_publish(shift, brief, code_output, review, archive, current, today):
    """Apply the programmer's change and open a draft PR. Returns (outcome, message)."""
    file_blocks = FILE_RE.findall(code_output)
    entry_match = CHANGELOG_RE.search(code_output)
    if not file_blocks:
        return "nothing", "The programmer produced no file changes. Nothing to publish."
    if not team_now()[1]["open_pr"]:
        return "off", "Publishing is switched off in the dashboard: the change stays in the run folder, nothing was applied."
    if not entry_match:
        return "not_applied", "The programmer did not write a changelog entry (AGENTS.md rule 1). No PR was opened."
    ready, reason = git_ready()
    if not ready:
        return "not_applied", f"The change was saved in the run folder but not applied: {reason}."

    minor = bool(re.search(r"^- Type:\s*minor", entry_match.group(1), re.M | re.I))
    new_version = bump_version(current, minor=minor)
    model_label = PROVIDER_USED.get("programmer", "unknown model").replace("(", "model id ").replace(")", "")
    entry = signed_changelog_entry(entry_match.group(1), new_version, today, model_label)
    if shift.tests and "### Checks performed" in entry:   # facts the studio itself measured, not the programmer's claims
        entry = entry.replace("### Checks performed", "### Checks performed\n- Run by the studio on the user's PC: "
                              + shift.tests.splitlines()[0], 1)
    applied, skipped = apply_file_blocks(code_output)
    insert_changelog(entry)
    write_version(new_version)
    roadmap_changed = update_roadmap(ROADMAP_RE.findall(code_output), new_version)

    title = f"Night Shift {new_version}: {brief.strip().splitlines()[0][:60]}"
    signature = "Signed-by: Night Shift studio\n" + "\n".join(f"{k}: {v}" for k, v in PROVIDER_USED.items())
    body = "\n".join([
        "## Night Shift studio change (draft, for human review)",
        "",
        f"- Base version: {current}; new version: {new_version}",
        f"- Files changed: {', '.join(applied) if applied else 'none'}",
        f"- Roadmap tasks updated: {', '.join(roadmap_changed) if roadmap_changed else 'none'}",
        f"- Skipped: {'; '.join(skipped) if skipped else 'nothing'}",
        "",
        "### Execution status",
        "No one played the game. " + ("The studio ran the automated suites below on the user's PC." if shift.tests
                                      else "The studio did not run Godot.") + " Please play it in Godot 4.7.2 before merging.",
        "",
        "### Godot tests run by the studio on the user's PC",
        shift.tests[:3000] or "(local tests are off; CI runs the suites on this PR)",
        "",
        "### Boss verdict",
        review[:3000],
        "",
        "### Latest meeting minutes",
        shift.minutes[:2500] or "(no meeting)",
        "",
        "### Run record (archivist)",
        archive[:2000],
        "",
        "### Models",
        signature,
    ])
    STATE.set(version=new_version, files=applied)
    message = publish(title, body, signature)
    return ("published" if "/pull/" in message else "failed"), message


# ---------------------------------------------------------------------------
# 4. Ask the boss: the dashboard's chat
# ---------------------------------------------------------------------------
CHAT_PATH = MEMORY_DIR / "boss_chat.jsonl"


def read_chat():
    messages = []
    try:
        for line in CHAT_PATH.read_text(encoding="utf-8").splitlines():
            try:
                messages.append(json.loads(line))
            except ValueError:
                pass
    except OSError:
        pass
    return messages


def recent_chat(count, chars):
    lines = [f"{'User' if m.get('role') == 'user' else m.get('who', 'Boss')}: {m.get('text', '')}" for m in read_chat()[-count:]]
    return clip("\n\n".join(lines), chars) or "(no chat yet)"


def team_briefing():
    """What the boss knows right now: the newest night shift, its steps and outputs, the minutes, the last report."""
    team, settings = team_now()
    parts = ["THE TEAM:\n" + tree_text(team)]
    runs = sorted((p for p in RUNS_DIR.iterdir() if p.is_dir()), key=lambda p: p.name, reverse=True) if RUNS_DIR.exists() else []
    if runs:
        run = runs[0]
        try:
            state = json.loads((run / "run_state.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            state = {}
        alive = state.get("status") == "running" and time.time() - state.get("alive_at", 0) < 60
        status = "running now" if alive else (state.get("status") or "unknown")
        steps = state.get("steps", [])
        lines = [f"{s['n']}. {s['title']}: {s['status']}" + (f" ({s.get('provider')})" if s.get("provider") else "")
                 + (f", ${s['cost']:.4f}" if isinstance(s.get("cost"), (int, float)) else "") for s in steps]
        parts.append(f"NEWEST NIGHT SHIFT: {run.name}, {status}. Task: {state.get('task') or 'not chosen yet'}. "
                     f"Spent ${state.get('spent_usd', 0):.2f}, {state.get('spent_tokens', 0):,} tokens; "
                     f"up to {state.get('planned_steps', '?')} steps. {state.get('message', '')}\nSTEPS:\n" + "\n".join(lines))
        outputs = []
        for s in steps[-12:]:
            path = run / (s.get("file") or "-")
            if s.get("file") and path.exists():
                outputs.append(f"--- {s['title']} ---\n" + clip(path.read_text(encoding="utf-8", errors="replace"), 1500))
        if outputs:
            parts.append("LATEST OUTPUTS:\n" + "\n\n".join(outputs))
        if state.get("relay"):
            parts.append("LATEST MEETING MINUTES:\n" + clip(state["relay"], 3000))
        log_path = run / "00_steps.txt"
        if log_path.exists():
            parts.append("LATEST ACTIVITY:\n" + "\n".join(log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-30:]))
    report = recent_memory("boss_reports.md", 4000)
    if report:
        parts.append("YOUR LAST REPORTS:\n" + report)
    bugs = recent_memory("open_bugs.md", 2000)
    if bugs:
        parts.append("OPEN BUGS:\n" + bugs)
    return "\n\n".join(parts)


def ask_boss(message_id):
    """Answer one question from the dashboard's chat and append the answer to boss_chat.jsonl."""
    global ASKING
    ASKING = True
    messages = read_chat()
    question = next((m for m in messages if m.get("id") == message_id and m.get("role") == "user"), None)
    if question is None:
        return
    team, settings = team_now()
    boss = settings["lead"] if team.get(settings["lead"], {}).get("enabled") else "reviewer"
    history = "\n\n".join(f"{'User' if m.get('role') == 'user' else m.get('who', 'Boss')}: {m.get('text', '')}"
                           for m in messages[-12:] if m.get("id") != message_id)
    answer = {"id": message_id + "-a", "role": "boss", "who": td.title(team, boss), "time": time.time()}
    try:
        text, used, usage = run_stage(
            boss,
            description=("The user, who owns the studio, asks you a question in the dashboard's chat. Answer as the boss of "
                         "the team: plainly and precisely, from what is really in the team's state below. Use your tools to "
                         "read project files when the question needs them. Say so when something is not known. If the user "
                         "gives an instruction for the team, confirm it and say you will act on it at the next night shift."
                         "\n\nTHE QUESTION:\n{question}\n\nEARLIER IN THE CHAT:\n{history}\n\nTHE TEAM RIGHT NOW:\n{briefing}"),
            expected_output="A clear answer to the user.",
            inputs={"question": question.get("text", ""), "history": history or "(nothing earlier)", "briefing": team_briefing()})
        answer.update(text=text, provider=used, tokens=usage["in"] + usage["out"], cost=usage["cost"],
                      estimated=usage["estimated"])
    except Exception as exc:
        answer.update(text=f"The boss could not answer: {str(exc)[:600]}", error=True)
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    with open(CHAT_PATH, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(answer, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--ask":
        ask_boss(sys.argv[2])
    else:
        main()
