"""Night Shift dashboard: a local app window to watch the AI team, give it orders, and set how it works.

Start it with Night Shift Dashboard.bat, or: python tools/studio/studio_dashboard.py
It serves a page at http://127.0.0.1:8765 (this PC only) and opens it as a Chrome (or Edge) app window.
Standard library only. Model names are read from .env; API keys are never read or shown.

A night shift started here runs as its own process: closing the dashboard does not stop it.
"""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import team_defaults as td  # noqa: E402  (shared with the studio)
import godot_tests as gt     # noqa: E402  (checks the Godot path)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RUNS_DIR = Path(os.getenv("STUDIO_RUNS_DIR", PROJECT_ROOT.parent / "studio_runs"))
STUDIO_DIR = RUNS_DIR.parent                          # same folder the studio uses
CONFIG_PATH = STUDIO_DIR / "studio_config.json"
STOP_FLAG = STUDIO_DIR / "stop_requested.flag"
ORDERS = STUDIO_DIR / "daily_directives.txt"          # the studio reads this before the project's own file
CONSOLE_LOG = STUDIO_DIR / "studio_console.log"       # everything the studio prints, for errors
LOG_FILE = STUDIO_DIR / "dashboard_log.txt"
ROADMAP = PROJECT_ROOT / "docs" / "roadmap.json"
STUDIO_SCRIPT = Path(__file__).resolve().parent / "nightshift_studio.py"
PORT = 8765
PR_RE = re.compile(r"https://github\.com/\S+/pull/\d+")
RUN_RE = re.compile(r"\d{8}-\d{6}")
FILE_RE = re.compile(r"(\d\d_[a-z0-9_]+(\.prompt)?\.(md|txt)|archive\.md|boss_report\.md|00_steps\.txt)")
RESUMABLE = ("stopped", "budget", "failed", "lost")
ALIVE_SECONDS = 60                                    # the studio writes a heartbeat every 10 seconds

CHAT_PATH = STUDIO_DIR / "studio_memory" / "boss_chat.jsonl"
ASK = {"proc": None, "id": "", "at": 0.0}
SERVER = None
LAST_SEEN = None      # last poll from the page
BYE_AT = None         # the page said it was closing
LAUNCHED = {"at": 0.0, "proc": None}


# ---------------------------------------------------------------- small helpers
def say(message):
    """Print when there is a console; always append to dashboard_log.txt."""
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {message}"
    if sys.stdout is not None:
        try:
            print(line, flush=True)
        except OSError:
            pass
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
    except OSError:
        pass


def read_text(path, limit=None):
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return text[-limit:] if limit else text


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def read_env():
    values = {}
    for line in read_text(STUDIO_DIR / ".env").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            name, value = line.split("=", 1)
            values[name.strip()] = value.strip()
    return values


def model_for(role, provider, team=None, settings=None):
    if team is None:
        team, settings = td.load_config(CONFIG_PATH)
    return td.resolve_model(team, settings, role, provider, read_env())


def find_app_browser():
    """Chrome first, then Edge: both can open a window with no tabs or address bar.
    Checks the install folders (and the version subfolders they sometimes use), then the PATH."""
    roots = [os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
             os.environ.get("ProgramFiles", r"C:\Program Files"),
             os.environ.get("LOCALAPPDATA", "")]
    for install, exe in ((r"Google\Chrome\Application", "chrome.exe"), (r"Microsoft\Edge\Application", "msedge.exe")):
        for root in roots:
            if not root:
                continue
            folder = Path(root, install)
            if (folder / exe).exists():
                return str(folder / exe)
            if folder.exists():
                for match in sorted(folder.glob("*/" + exe), reverse=True):
                    return str(match)
    for exe in ("chrome.exe", "msedge.exe"):
        found = shutil.which(exe)
        if found:
            return found
    return None


def open_window(url):
    browser = find_app_browser()
    say(f"App window browser: {browser or 'not found'}")
    if browser:
        profile = STUDIO_DIR / "dashboard_profile"  # its own profile keeps it a separate app window
        subprocess.Popen([browser, f"--app={url}", "--window-size=1440,900",
                          f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check"])
    else:
        webbrowser.open(url)


def project_version():
    match = re.search(r'config/version="([^"]+)"', read_text(PROJECT_ROOT / "project.godot"))
    return match.group(1) if match else "unknown"


# ---------------------------------------------------------------- runs and progress
def all_runs():
    if not RUNS_DIR.exists():
        return []
    return sorted((p for p in RUNS_DIR.iterdir() if p.is_dir() and RUN_RE.fullmatch(p.name)),
                  key=lambda p: p.name, reverse=True)


def run_log(run):
    return [line.rstrip() for line in read_text(run / "00_steps.txt").splitlines() if line.strip()]


def run_status(state):
    if not state:
        return "none"
    if state.get("status") == "running":
        return "running" if time.time() - state.get("alive_at", 0) < ALIVE_SECONDS else "lost"
    return state.get("status", "none")


def macro_progress():
    data = read_json(ROADMAP)
    if not data:
        return {"error": "docs/roadmap.json could not be read", "phases": [], "done": 0, "total": 0}
    phases, done_total, total = [], 0, 0
    for phase in sorted(data.get("phases", []), key=lambda p: p.get("order", 0)):
        items = phase.get("items", [])
        done = sum(1 for i in items if i.get("status") == "done")
        phases.append({
            "title": phase.get("title", ""), "state": phase.get("state", ""), "done": done, "total": len(items),
            "open": [i.get("title", "") for i in items if i.get("status") != "done"][:4] if phase.get("state") == "next" else [],
        })
        done_total += done
        total += len(items)
    return {"phases": phases, "done": done_total, "total": total}


VERSION_RE = re.compile(r"^## (\d+\.\d+(?:\.\d+)?) - (\d{4}-\d{2}-\d{2}) - (.+)$", re.M)


def timeline():
    """The project timelapse: roadmap phases with their dates, every released version, and every night shift."""
    data = read_json(ROADMAP) or {}
    phases = []
    for phase in sorted(data.get("phases", []), key=lambda p: p.get("order", 0)):
        items = [i for i in phase.get("items", []) if i.get("status") != "cancelled"]
        phases.append({
            "id": phase.get("id", ""), "title": phase.get("title", ""), "state": phase.get("state", ""),
            "version": phase.get("version", ""), "start": phase.get("start"), "end": phase.get("end"),
            "forecast": bool(phase.get("forecast")), "summary": phase.get("summary", ""), "gate": phase.get("gate", ""),
            "done": sum(1 for i in items if i.get("status") == "done"), "total": len(items),
            "open": [{"id": i.get("id"), "title": i.get("title", ""), "who": i.get("who", ""), "status": i.get("status", ""),
                      "note": i.get("whoNote", "")} for i in sorted(items, key=lambda i: i.get("order", 0))
                     if i.get("status") != "done"],
        })
    versions = [{"version": v, "date": d, "title": t.strip()} for v, d, t in VERSION_RE.findall(read_text(PROJECT_ROOT / "CHANGELOG.md"))]
    nights = []
    for run in all_runs():
        state = read_json(run / "run_state.json") or {}
        nights.append({"run": run.name, "date": f"{run.name[:4]}-{run.name[4:6]}-{run.name[6:8]}",
                       "status": run_status(state) if state else "old", "task": state.get("task", ""),
                       "outcome": state.get("outcome", ""), "version": state.get("version", ""),
                       "lane": state.get("lane", ""), "usd": state.get("spent_usd", 0.0)})
    return {"phases": phases, "versions": versions, "nights": nights, "today": time.strftime("%Y-%m-%d"),
            "main": project_version(), "decisions": len(data.get("decisions", [])),
            "updated": (data.get("about") or {}).get("updatedAt", "")}


def next_night():
    return sum(1 for r in all_runs() if RUN_RE.fullmatch(r.name)) + 1


def run_summary(run):
    state = read_json(run / "run_state.json")
    verdict = ""
    review_files = [s.get("file") for s in (state or {}).get("steps", []) if s.get("kind") == "review" and s.get("file")]
    review_text = read_text(run / review_files[-1]) if review_files else read_text(run / "09_review.md")
    head = review_text[:80].upper()
    if "APPROVE" in head:
        verdict = "APPROVE"
    elif "REVISE" in head:
        verdict = "REVISE"
    pr = ""
    for line in run_log(run):
        match = PR_RE.search(line)
        if match:
            pr = match.group(0)
    return {
        "spent": (state or {}).get("spent_usd", 0.0),
        "has_report": (run / "boss_report.md").exists(),
        "name": run.name, "status": run_status(state) if state else ("finished" if (run / "10_archive.md").exists() else "old"),
        "task": (state or {}).get("task", ""), "steps": len((state or {}).get("steps", [])),
        "verdict": verdict, "pr": pr,
    }


PR_CACHE = {}   # url -> (checked_at, state)


def pr_state(url):
    """open / merged / closed / draft, from GitHub through the gh tool (cached for two minutes), or '' if unknown."""
    if not url:
        return ""
    cached = PR_CACHE.get(url)
    if cached and time.time() - cached[0] < 120:
        return cached[1]
    state = ""
    if shutil.which("gh"):
        try:
            kwargs = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
            match = re.match(r"https://github\.com/([^/]+/[^/]+)/pull/(\d+)", url)
            if match:
                out = subprocess.run(["gh", "api", f"repos/{match.group(1)}/pulls/{match.group(2)}"], capture_output=True,
                                     text=True, timeout=15, cwd=str(PROJECT_ROOT), **kwargs)
                if out.returncode == 0:
                    data = json.loads(out.stdout)
                    state = ("merged" if data.get("merged") else "draft" if data.get("draft") and data.get("state") == "open"
                             else str(data.get("state", "")))
        except (OSError, ValueError, subprocess.SubprocessError):
            state = ""
    PR_CACHE[url] = (time.time(), state)
    return state


def final_version(run):
    """The end result of one night: the last code the programmer handed in, what was published, and the verdict."""
    state = read_json(run / "run_state.json") or {}
    steps = state.get("steps", [])
    code = [s for s in steps if str(s.get("kind", "")).startswith("code_r") and s.get("status") in ("done", "reused") and s.get("file")]
    final_code = code[-1]["file"] if code else ""
    files = state.get("files") or (re.findall(r"(?m)^FILE: (.+?)\s*$", read_text(run / final_code)) if final_code else [])
    review = [s for s in steps if s.get("kind") == "review" and s.get("file")]
    verdict_text = read_text(run / review[-1]["file"])[:80].upper() if review else ""
    verdict = "APPROVE" if "APPROVE" in verdict_text else ("REVISE" if "REVISE" in verdict_text else "")
    pr = state.get("pr", "")
    return {
        "run": run.name, "status": run_status(state) if state else "old", "task": state.get("task", ""),
        "outcome": state.get("outcome", ""), "pr": pr, "pr_state": pr_state(pr), "version": state.get("version", ""),
        "files": files[:30], "final_code": final_code, "verdict": verdict, "spent": state.get("spent_usd", 0.0),
        "report": (run / "boss_report.md").exists(), "resumed_from": state.get("resumed_from", ""),
    }


def build_state():
    runs = all_runs()
    run = runs[0] if runs else None
    state = read_json(run / "run_state.json") if run else None
    status = run_status(state) if run else "none"
    proc = LAUNCHED["proc"]
    message = (state or {}).get("message", "")
    if status != "running" and proc is not None:
        no_new_run = run is None or run.stat().st_mtime < LAUNCHED["at"] - 1
        if proc.poll() is None and time.time() - LAUNCHED["at"] < 45:
            status = "starting"
        elif proc.poll() not in (None, 0) and no_new_run:
            status, message = "failed", "The night shift stopped before its first step. Open Studio console (errors) to see why."
    team, settings = td.load_config(CONFIG_PATH)
    log = run_log(run) if run else []
    steps = (state or {}).get("steps", [])
    current = next((s for s in reversed(steps) if s.get("status") == "running"), None) if status == "running" else None

    roles = []
    for key in td.order(team):
        mine = [s for s in steps if s.get("role") == key]
        last = mine[-1] if mine else None
        my_lines = [line for line in log if f"] {key}:" in line]
        if last and last.get("status") == "running" and status == "running":
            failing = my_lines and "failed" in my_lines[-1]
            state_word = "TROUBLE" if failing else "WORKING"
        elif not team[key]["enabled"]:
            state_word = "OFF"
        elif last:
            state_word = {"done": "DONE", "skipped": "SKIPPED", "failed": "FAILED", "stopped": "STOPPED",
                          "running": "STOPPED"}.get(last.get("status"), "DONE")
        else:
            state_word = "WAITING" if status == "running" else "IDLE"
        roles.append({
            "key": key, "title": team[key]["title"], "does": team[key]["does"] or team[key]["task"], "custom": team[key]["custom"],
            "enabled": team[key]["enabled"], "status": state_word,
            "reports_to": team[team[key]["reports_to"]]["title"] if team[key]["reports_to"] in team else "",
            "level": td.distance(team, key),
            "chain": [f"{td.PROVIDER_LABELS[p]} ({model_for(key, p, team, settings)})" for p in team[key]["providers"]],
            "last_line": my_lines[-1] if my_lines else "",
            "spent": (state or {}).get("spent_by_role", {}).get(key, {"usd": 0.0, "tokens": 0}),
            "budget_usd": team[key]["budget_usd"], "budget_tokens": team[key]["budget_tokens"],
            "steps": [{"n": s["n"], "title": s["title"], "status": s["status"], "file": s.get("file", ""),
                       "prompt": s.get("prompt", ""), "provider": s.get("provider", "")} for s in mine],
        })

    return {
        "version": project_version(),
        "status": status,
        "run": run.name if run else None,
        "message": message,
        "task": (state or {}).get("task", ""),
        "planned": (state or {}).get("planned_steps", 0),
        "steps": [{k: s.get(k) for k in ("n", "role", "title", "status", "provider", "file", "started", "ended",
                                         "tokens_in", "tokens_out", "cost", "prompt", "estimated", "ai", "detail",
                                         "requests", "cached", "kind")} for s in steps],
        "spent_usd": (state or {}).get("spent_usd", 0.0), "spent_tokens": (state or {}).get("spent_tokens", 0),
        "spent_requests": (state or {}).get("spent_requests", 0),
        "spent_cached": (state or {}).get("spent_cached", 0), "spent_input": (state or {}).get("spent_input", 0),
        "lane": (state or {}).get("lane", ""), "door": (state or {}).get("door", ""), "night": (state or {}).get("night", 0),
        "lean": (state or {}).get("lean", []),
        "budget_usd": (state or {}).get("budget_usd", 0.0), "budget_tokens": (state or {}).get("budget_tokens", 0),
        "unpriced": (state or {}).get("unpriced_models", []),
        "current": current,
        "relay": (state or {}).get("relay", ""),
        "notes": (state or {}).get("notes", {}),
        "roles": roles,
        "lead": settings["lead"],
        "refresh": settings["refresh_seconds"],
        "log": log[-400:],
        "console": read_text(CONSOLE_LOG, 12000).splitlines()[-80:],
        "macro": macro_progress(),
        "runs": [run_summary(r) for r in runs[:15]],
        "now": time.time(),
        "next_budget": {"usd": settings["run_budget_usd"], "tokens": settings["run_budget_tokens"]},
        "report": latest_report(runs),
        "chat": read_chat(),
        "finals": [final_version(r) for r in runs[:15]] if want_finals() else None,
        "chat_pending": chat_pending(),
        "chat_error": chat_error(),
        "resumable": resumable(run, state, status),
        "outcome": (state or {}).get("outcome", ""),
        "resumed_from": (state or {}).get("resumed_from", ""),
    }


FINALS = {"at": 0.0}


def want_finals():
    """The final-versions table asks GitHub about each PR, so build it at most every 20 seconds."""
    if time.time() - FINALS["at"] < 20:
        return False
    FINALS["at"] = time.time()
    return True


ACTIVITY_NAMES = [
    ("brief", "Task and plan"), ("plan", "Task and plan"), ("ideas", "Planning"), ("design", "Planning"),
    ("art_plan", "Planning"), ("art_polish", "Planning"), ("planning_", "Planning"), ("meeting", "Meetings"),
    ("code_r0", "Build"), ("code_r", "Fix rounds"), ("bugs_r", "Checks and bug reports"),
    ("performance", "Checks and bug reports"), ("checks_", "Checks and bug reports"),
    ("bug_report_r", "Checks and bug reports"), ("review", "Review"), ("archive", "Run record"),
    ("boss_report", "Boss report"),
]


def activity_of(kind):
    for prefix, name in ACTIVITY_NAMES:
        if kind == prefix or kind.startswith(prefix):
            return name
    return "Other"


def usage_records():
    """One record per AI call that was made: every night shift's finished or failed steps (reused and skipped steps
    cost nothing) and every chat answer. Godot runs are not AI calls."""
    team, _ = td.load_config(CONFIG_PATH)
    records = []

    def add(when, member, provider_text, activity, usd, tokens, requests, estimated, run):
        provider_text = provider_text or ""
        provider = provider_text.split(" ")[0] if provider_text else "unknown"
        model = provider_text[provider_text.find("(") + 1:provider_text.rfind(")")] if "(" in provider_text else provider
        records.append({"day": time.strftime("%Y-%m-%d", time.localtime(when or 0)), "member": member,
                        "ai": td.PROVIDER_LABELS.get(provider, provider), "model": model, "activity": activity,
                        "usd": usd, "tokens": tokens, "requests": requests, "estimated": bool(estimated), "run": run})

    for run in all_runs():
        state = read_json(run / "run_state.json") or {}
        known = state.get("team") or {}
        for step in state.get("steps", []):
            if step.get("ai") is False or step.get("status") not in ("done", "failed"):
                continue
            role = step.get("role", "")
            member = (known.get(role) or team.get(role) or {}).get("title") or td.ROLE_INFO.get(role, {}).get("title") or role
            cost = step.get("cost")
            add(step.get("started"), member, step.get("provider"), activity_of(str(step.get("kind", ""))),
                cost if isinstance(cost, (int, float)) else None, (step.get("tokens_in") or 0) + (step.get("tokens_out") or 0),
                step.get("requests") or 0, step.get("estimated"), run.name)
    for message in read_chat(100000):
        if message.get("role") == "boss" and not message.get("error"):
            cost = message.get("cost")
            add(message.get("time"), message.get("who") or "Boss", message.get("provider"), "Chat",
                cost if isinstance(cost, (int, float)) else None, message.get("tokens") or 0, 1 if message.get("tokens") else 0,
                message.get("estimated"), "chat")
    return records


def chat_error():
    """If the last question's process ended without an answer, show why."""
    proc = ASK["proc"]
    if proc is None or proc.poll() is None or not ASK["id"]:
        return ""
    if any(m.get("id") == ASK["id"] + "-a" for m in read_chat(10)):
        return ""
    tail = read_text(STUDIO_DIR / "boss_chat_console.log", 1500).strip().splitlines()
    return "The boss could not answer. " + (tail[-1] if tail else "")


def latest_report(runs):
    for run in runs[:30]:
        text = read_text(run / "boss_report.md")
        if text:
            return {"run": run.name, "text": text}
    return None


def resumable(run, state, status):
    """The newest run, if it ended before its work was published, so Start can continue it."""
    if not run or not state or status in ("running", "starting"):
        return None
    done = [s for s in state.get("steps", []) if s.get("status") in ("done", "reused")]
    unfinished = status in RESUMABLE or (status == "finished" and state.get("outcome") in ("not_applied", "failed", "off"))
    if not done or not unfinished:
        return None
    return {"run": run.name, "task": state.get("task", ""), "done": len(done), "why": state.get("message") or state.get("outcome", "")}


# ---------------------------------------------------------------- actions
def save_key(provider, key):
    """Write one API key into .env (the line for that key only; a backup of the old file is kept as .env.backup)."""
    if provider not in td.KEY_VARS:
        raise ValueError("Unknown provider.")
    key = (key or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9._:+/=-]{10,400}", key):
        raise ValueError("That does not look like an API key. Paste the whole key, with no spaces.")
    var = td.KEY_VARS[provider]
    path = STUDIO_DIR / ".env"
    old = read_text(path)
    if old:
        (STUDIO_DIR / ".env.backup").write_text(old, encoding="utf-8")
    lines, done = [], False
    for line in old.splitlines():
        if line.split("=", 1)[0].strip() == var:
            lines.append(f"{var}={key}")
            done = True
        else:
            lines.append(line)
    if not done:
        lines.append(f"{var}={key}")
    tmp = path.with_name(".env.tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    say(f"{var} saved to .env (value not logged).")


def key_status():
    env = read_env()
    return {p: bool(env.get(var)) for p, var in td.KEY_VARS.items()}


def read_chat(limit=60):
    out = []
    for line in read_text(CHAT_PATH).splitlines()[-limit:]:
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def chat_pending():
    proc = ASK["proc"]
    return proc is not None and proc.poll() is None


def ask_boss(text):
    """Send a question to the boss: it is answered by the studio in its own process (an AI call, so it costs a little)."""
    text = (text or "").strip()[:4000]
    if not text:
        raise ValueError("Type a question first.")
    if chat_pending():
        raise ValueError("The boss is still answering your last question.")
    message_id = f"m{int(time.time() * 1000)}"
    CHAT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CHAT_PATH, "a", encoding="utf-8") as handle:
        handle.write(json.dumps({"id": message_id, "role": "user", "text": text, "time": time.time()}, ensure_ascii=False) + "\n")
    kwargs = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    log = open(STUDIO_DIR / "boss_chat_console.log", "w", encoding="utf-8")
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    ASK.update(proc=subprocess.Popen([sys.executable, "-u", str(STUDIO_SCRIPT), "--ask", message_id], cwd=str(PROJECT_ROOT),
                                     env=env, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **kwargs),
               id=message_id, at=time.time())
    return message_id


def start_studio(budget=None, resume=""):
    if budget is not None:
        team, settings = td.load_config(CONFIG_PATH)
        settings["run_budget_usd"] = td._money(budget.get("usd", 0))
        settings["run_budget_tokens"] = max(0, int(float(budget.get("tokens", 0) or 0)))
        td.save_config(CONFIG_PATH, team, settings)
    state = read_json(all_runs()[0] / "run_state.json") if all_runs() else None
    if run_status(state) == "running":
        return "A night shift is already running."
    proc = LAUNCHED["proc"]
    if proc is not None and proc.poll() is None:
        return "A night shift is starting."
    try:
        STOP_FLAG.unlink()
    except OSError:
        pass
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    env.pop("STUDIO_RESUME", None)
    if resume and RUN_RE.fullmatch(resume) and (RUNS_DIR / resume / "run_state.json").exists():
        env["STUDIO_RESUME"] = resume
    console = open(CONSOLE_LOG, "w", encoding="utf-8")
    kwargs = {}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    # its own process: it keeps working if the dashboard is closed
    LAUNCHED["proc"] = subprocess.Popen([sys.executable, "-u", str(STUDIO_SCRIPT)], cwd=str(PROJECT_ROOT), env=env,
                                        stdout=console, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **kwargs)
    LAUNCHED["at"] = time.time()
    say(f"Night shift started{' (continuing ' + resume + ')' if env.get('STUDIO_RESUME') else ''}.")
    if env.get("STUDIO_RESUME"):
        return f"Continuing the night shift from {resume}. Its finished steps are reused at no cost."
    return "Night shift started. The first step appears in a few seconds."


def request_stop():
    STOP_FLAG.write_text("stop", encoding="utf-8")
    return "Stop requested. The night shift stops after the step it is on."


def force_stop():
    runs = all_runs()
    state = read_json(runs[0] / "run_state.json") if runs else None
    pid = (state or {}).get("pid")
    proc = LAUNCHED["proc"]
    if run_status(state) not in ("running", "lost") and not (proc and proc.poll() is None):
        return "No night shift is running."
    if pid:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
    if proc and proc.poll() is None:
        proc.terminate()
    if state is not None:
        state.update(status="stopped", message="Force-stopped from the dashboard.")
        tmp = runs[0] / "run_state.json.tmp"
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, runs[0] / "run_state.json")
    try:
        STOP_FLAG.unlink()
    except OSError:
        pass
    say("Night shift force-stopped.")
    return "Force-stopped. Finished steps stay in the run folder."


def config_payload():
    team, settings = td.load_config(CONFIG_PATH)
    env = read_env()
    blank = {k: dict(v, models={p: "" for p in td.PROVIDERS}) for k, v in team.items()}
    plain = dict(settings, models={p: "" for p in td.PROVIDERS})
    return {
        "team": team, "settings": settings, "order": td.order(team), "builtin": td.ROLE_ORDER, "limits": td.LIMITS,
        "prompts": td.ROLE_PROMPTS, "providers": td.PROVIDERS, "labels": td.PROVIDER_LABELS,
        "phases": td.PHASES, "when": td.MEETING_WHEN, "meeting_types": td.MEETING_TYPES, "triggers": td.TRIGGERS,
        "lean_levers": td.LEAN_LEVERS, "cost_saver": td.COST_SAVER, "meeting_defaults": td.DEFAULT_MEETINGS,
        "max_custom": td.MAX_CUSTOM,
        "max_meetings": td.MAX_MEETINGS, "plan": td.plan_count(team, settings), "godot_when": td.GODOT_WHEN,
        "suites": [f"{f}|{n}" for f, n in gt.list_suites(PROJECT_ROOT)],
        # what each member actually uses now, and what a blank box would mean
        "models": {k: {p: td.resolve_model(team, settings, k, p, env) for p in td.PROVIDERS} for k in team},
        "member_defaults": {k: {p: td.resolve_model(blank, settings, k, p, env) for p in td.PROVIDERS} for k in team},
        "team_defaults": {p: td.resolve_model(blank, plain, "reviewer", p, env) for p in td.PROVIDERS},
        "keys": key_status(),
        "prices": {m: td.price_of(settings, m) for m in sorted(
            {td.resolve_model(team, settings, k, p, env) for k in team for p in td.PROVIDERS} | set(td.DEFAULT_PRICES))},
    }


def output_text(run_name, file_name):
    if not RUN_RE.fullmatch(run_name or "") or not FILE_RE.fullmatch(file_name or ""):
        return None
    path = RUNS_DIR / run_name / file_name
    return read_text(path) if path.is_file() else None


def shutdown_dashboard(reason):
    say(f"Dashboard closing: {reason}")
    if SERVER is not None:
        threading.Thread(target=SERVER.shutdown, daemon=True).start()


def watch_page():
    """Close the dashboard when its window is gone. A night shift keeps running either way."""
    started = time.time()
    while True:
        time.sleep(3)
        now = time.time()
        if BYE_AT and (LAST_SEEN is None or LAST_SEEN < BYE_AT) and now - BYE_AT > 10:
            return shutdown_dashboard("the window was closed")
        if LAST_SEEN is None and now - started > 90:
            return shutdown_dashboard("the window never connected")
        if LAST_SEEN is not None and now - LAST_SEEN > 20 * 60:
            return shutdown_dashboard("no contact with the window for 20 minutes")


# ---------------------------------------------------------------- web server
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        return

    def _send(self, code, body, content_type):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False), "application/json; charset=utf-8")

    def do_GET(self):
        global LAST_SEEN
        if self.headers.get("Host", "") not in {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}:   # B101: no DNS rebinding
            return self._json({"error": "Refused: wrong host."}, 403)
        url = urlparse(self.path)
        query = parse_qs(url.query)
        if url.path == "/":
            return self._send(200, PAGE, "text/html; charset=utf-8")
        if url.path == "/api/state":
            LAST_SEEN = time.time()
            return self._json(build_state())
        if url.path == "/api/config":
            return self._json(config_payload())
        if url.path == "/api/usage":
            return self._json({"records": usage_records(), "today": time.strftime("%Y-%m-%d")})
        if url.path == "/api/orders":
            return self._json({"text": read_text(ORDERS)})
        if url.path == "/api/timeline":
            return self._json(timeline())
        if url.path == "/api/run":
            name = query.get("run", [""])[0]
            state = read_json(RUNS_DIR / name / "run_state.json") if RUN_RE.fullmatch(name) else None
            files = sorted(p.name for p in (RUNS_DIR / name).glob("*") if FILE_RE.fullmatch(p.name)) if RUN_RE.fullmatch(name) else []
            return self._json({"state": state, "files": files})
        if url.path == "/api/output":
            text = output_text(query.get("run", [""])[0], query.get("file", [""])[0])
            if text is None:
                return self._json({"error": "not found"}, 404)
            return self._send(200, text, "text/plain; charset=utf-8")
        self._json({"error": "not found"}, 404)

    def not_from_dashboard(self):
        """B101: refuse changes that do not come from the dashboard's own page. Another web page open in the browser
        could otherwise post to 127.0.0.1 (start a night shift, change keys or settings)."""
        hosts = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
        if self.headers.get("Host", "") not in hosts:
            return "Refused: wrong host."
        origin = self.headers.get("Origin")
        if origin and origin not in {f"http://{h}" for h in hosts}:
            return "Refused: the request did not come from the dashboard."
        if self.headers.get("X-Night-Shift") != "1":
            return "Refused: the request did not come from the dashboard."
        return ""

    def do_POST(self):
        global BYE_AT
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        if path == "/api/bye":   # sent by the closing window (no custom header possible); it only starts the idle timer
            BYE_AT = time.time()
            return self._json({"ok": True})
        refusal = self.not_from_dashboard()
        if refusal:
            return self._json({"error": refusal}, 403)
        if path == "/api/quit":
            self._json({"message": "Dashboard closed. A running night shift keeps going."})
            return shutdown_dashboard("Quit was pressed")
        try:
            body = json.loads(raw or b"{}")
        except ValueError:
            return self._json({"error": "The request could not be read."}, 400)
        if path == "/api/start":
            try:
                return self._json({"message": start_studio(body.get("budget"), str(body.get("resume") or ""))})
            except (TypeError, ValueError):
                return self._json({"error": "The budget must be a number."}, 400)
        if path == "/api/key":
            try:
                save_key(body.get("provider"), body.get("key"))
            except ValueError as exc:
                return self._json({"error": str(exc)}, 400)
            return self._json({"message": f"{td.PROVIDER_LABELS[body['provider']]} key saved. It is used from the next night shift.",
                               "keys": key_status()})
        if path == "/api/stop":
            return self._json({"message": request_stop()})
        if path == "/api/kill":
            return self._json({"message": force_stop()})
        if path == "/api/ask":
            try:
                ask_boss(body.get("text"))
            except ValueError as exc:
                return self._json({"error": str(exc)}, 400)
            return self._json({"message": ""})
        if path == "/api/orders":
            text = str(body.get("text", ""))[:20000]
            ORDERS.write_text(text, encoding="utf-8")
            return self._json({"message": "Orders saved. The next night shift reads them first." if text.strip()
                               else "Orders cleared. The next night shift works the roadmap's next task."})
        if path == "/api/toggle":
            team, settings = td.load_config(CONFIG_PATH)
            role = body.get("role")
            if role not in team:
                return self._json({"error": "Unknown role."}, 400)
            if role == settings["lead"] and not body.get("enabled", True):
                return self._json({"error": f"The {team[role]['title']} picks the task and cannot be switched off. "
                                            "Choose another lead in Team setup first."}, 400)
            team[role]["enabled"] = bool(body.get("enabled", True))
            td.save_config(CONFIG_PATH, team, settings)
            return self._json({"message": f"{team[role]['title']} switched {'on' if team[role]['enabled'] else 'off'}. "
                                          "It applies from the next step."})
        if path == "/api/config":
            try:
                team, settings = td.validate(body)
            except ValueError as exc:
                return self._json({"error": str(exc)}, 400)
            td.save_config(CONFIG_PATH, team, settings)
            return self._json({"message": "Team setup saved. On/off applies from the next step; the rest from the next night shift.",
                               "config": config_payload()})
        if path == "/api/plan":
            team, settings = td.normalise(body)
            night = next_night()
            parts = td.plan_breakdown(team, settings, "full", night)
            return self._json({"steps": td.plan_count(team, settings, "full", night, False), "parts": parts,
                               "pulled": parts["meetings when pulled"], "night": night,
                               "fast": td.plan_count(team, settings, "fast", night, False),
                               "fast_parts": td.plan_breakdown(team, settings, "fast", night),
                               "meetings": [td.meeting_calls(team, m) for m in settings["meetings"]],
                               "due": [td.meeting_held(m, night) for m in settings["meetings"]]})
        if path == "/api/godot/check":
            try:
                version = gt.godot_version(str(body.get("path", "")).strip().strip('"'))
            except (ValueError, OSError, subprocess.SubprocessError) as exc:
                return self._json({"error": str(exc)}, 400)
            return self._json({"message": f"Found Godot {version}. " + ("" if version.startswith("4.7.2") else
                               "The project uses 4.7.2; another version may give different results.")})
        if path == "/api/config/reset":
            team, settings = td.normalise({})
            td.save_config(CONFIG_PATH, team, settings)
            return self._json({"message": "Team setup reset to the defaults.", "config": config_payload()})
        self._json({"error": "not found"}, 404)


PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Night Shift Studio</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" href="data:,">
<style>
  :root { --bg:#111318; --panel:#1a1d24; --panel2:#20242d; --line:#2b303b; --text:#e6e8ee; --dim:#949cab;
          --done:#3fb98a; --work:#4f9dfb; --wait:#5f6676; --trouble:#f0a03c; --off:#3c414c; --skip:#8b6fd6; --fail:#e5534b; }
  * { box-sizing:border-box; }
  html, body { height:100%; }
  body { margin:0; font:13.5px/1.45 "Segoe UI",system-ui,Arial,sans-serif; background:var(--bg); color:var(--text); }
  header { display:flex; align-items:center; gap:10px; padding:10px 18px; background:#161920; border-bottom:1px solid var(--line); position:sticky; top:0; z-index:10; flex-wrap:wrap; }
  header h1 { font-size:15px; margin:0 6px 0 0; display:flex; align-items:center; gap:8px; letter-spacing:.02em; }
  header h1::before { content:""; width:10px; height:10px; border-radius:50%; background:var(--done); box-shadow:0 0 0 3px rgba(63,185,138,.18); }
  .spacer { flex:1; }
  .muted { color:var(--dim); }
  button { font:inherit; color:var(--text); background:var(--panel2); border:1px solid var(--line); border-radius:6px; padding:6px 12px; cursor:pointer; }
  button:hover:not(:disabled) { border-color:var(--work); }
  button.primary { background:#1f4f8a; border-color:#2c66ad; }
  button.danger:hover:not(:disabled) { border-color:var(--fail); }
  button.link { background:none; border:none; color:var(--work); padding:0 4px; }
  button:disabled { opacity:.35; cursor:default; }
  .pill { display:inline-block; padding:1px 9px; border-radius:99px; font-size:11.5px; font-weight:600; background:var(--wait); color:#fff; white-space:nowrap; }
  .DONE,.finished { background:var(--done); } .WORKING,.running,.starting { background:var(--work); } .TROUBLE,.lost { background:var(--trouble); }
  .OFF,.IDLE,.none,.old { background:var(--off); } .SKIPPED,.skipped { background:var(--skip); } .FAILED,.failed { background:var(--fail); }
  .STOPPED,.stopped,.budget { background:#6b5a3c; } .WAITING { background:var(--wait); }
  .money { font-variant-numeric:tabular-nums; color:var(--dim); font-size:12px; white-space:nowrap; }
  nav { display:flex; gap:2px; padding:0 18px; background:#161920; border-bottom:1px solid var(--line); }
  nav button { background:none; border:none; border-bottom:2px solid transparent; border-radius:0; padding:9px 14px; color:var(--dim); }
  nav button.on { color:var(--text); border-bottom-color:var(--work); }
  .banner { margin:10px 18px 0; padding:8px 12px; border-radius:6px; background:var(--panel2); border:1px solid var(--line); display:none; }
  .banner.error { border-color:var(--fail); }
  .tab { display:none; padding:14px 18px 40px; }
  .tab.on { display:block; }
  section { background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:12px 14px; min-width:0; }
  section h2 { font-size:11.5px; text-transform:uppercase; letter-spacing:.07em; color:var(--dim); margin:0 0 10px; font-weight:600; }
  .grid { display:grid; gap:14px; }
  .live-top { grid-template-columns: 2fr 1fr; margin-bottom:14px; }
  .live-main { grid-template-columns: 260px minmax(0,1.25fr) minmax(0,1fr); margin-bottom:14px; }
  .live-bottom { grid-template-columns: minmax(0,1fr) minmax(0,1.4fr); }
  @media (max-width: 1150px) { .live-main { grid-template-columns: 1fr 1fr; } .live-main > :first-child { grid-column:1 / -1; } }
  @media (max-width: 800px) { .live-top, .live-main, .live-bottom { grid-template-columns: 1fr; } }
  .bar { height:8px; background:#0d0f13; border-radius:99px; overflow:hidden; border:1px solid var(--line); }
  .bar > span { display:block; height:100%; background:var(--done); transition:width .4s; }
  .bar.blue > span { background:var(--work); }
  .now-task { font-size:15px; font-weight:600; margin:4px 0 8px; }
  .now-step { margin:8px 0 0; }
  textarea { width:100%; min-height:92px; resize:vertical; font:inherit; color:var(--text); background:#0f1115; border:1px solid var(--line); border-radius:6px; padding:8px; }
  .row { display:flex; gap:8px; align-items:center; flex-wrap:wrap; }
  .phase { margin:9px 0; font-size:12.5px; }
  .phase .head { display:flex; justify-content:space-between; gap:8px; margin-bottom:3px; }
  .phase small { color:var(--dim); display:block; margin-top:2px; }
  .phase.current .bar > span { background:var(--work); }
  .scroll { max-height:520px; overflow:auto; }
  .steps { list-style:none; margin:0; padding:0; }
  .steps li { display:grid; grid-template-columns: 28px 12px minmax(0,1fr) auto; gap:8px; align-items:center; padding:6px 4px; border-bottom:1px solid var(--line); }
  .steps li.running { background:rgba(79,157,251,.08); }
  .steps .n { color:var(--dim); text-align:right; font-variant-numeric:tabular-nums; }
  .dot { width:10px; height:10px; border-radius:50%; background:var(--wait); }
  .dot.done { background:var(--done); } .dot.running { background:var(--work); animation:pulse 1.2s infinite; } .dot.failed { background:var(--fail); }
  .dot.skipped { background:var(--skip); } .dot.stopped { background:#6b5a3c; }
  @keyframes pulse { 50% { opacity:.35; } }
  .steps .meta { font-size:11.5px; color:var(--dim); }
  .team { display:grid; gap:8px; }
  .card { background:var(--bg); border:1px solid var(--line); border-radius:8px; padding:8px 10px; }
  .card.off { opacity:.5; }
  .card .top { display:flex; align-items:center; gap:8px; }
  .card .name { font-weight:600; flex:1; min-width:0; }
  .card .line { font-size:11.5px; color:var(--dim); margin-top:4px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .switch { position:relative; width:32px; height:18px; flex:none; }
  .switch input { opacity:0; width:0; height:0; }
  .switch span { position:absolute; inset:0; background:var(--off); border-radius:99px; cursor:pointer; transition:.2s; }
  .switch span::before { content:""; position:absolute; width:14px; height:14px; left:2px; top:2px; background:#fff; border-radius:50%; transition:.2s; }
  .switch input:checked + span { background:var(--done); }
  .switch input:checked + span::before { transform:translateX(14px); }
  pre { white-space:pre-wrap; word-break:break-word; font:12px/1.5 Consolas,"Cascadia Mono",monospace; background:#0d0f13; border:1px solid var(--line); border-radius:6px; padding:9px; margin:0; }
  pre.log { max-height:360px; overflow:auto; }
  input.wide { width:100%; }
  .drawer label.block { display:block; color:var(--dim); margin:12px 0 4px; }
  .drawer input[type=text] { width:100%; }
  .tag { font-size:11px; color:var(--trouble); margin-left:6px; }
  .meet { background:var(--bg); border:1px solid var(--line); border-radius:8px; padding:10px 12px; margin-bottom:10px; }
  .meet .field { grid-template-columns: 150px minmax(0,1fr); margin-bottom:6px; }
  .live-talk { grid-template-columns: minmax(0,1.3fr) minmax(0,1fr); }
  @media (max-width: 1000px) { .live-talk { grid-template-columns: 1fr; } }
  .chat { display:flex; flex-direction:column; }
  .chat-log { flex:1; min-height:220px; max-height:420px; overflow:auto; display:flex; flex-direction:column; gap:8px; padding:4px 2px 8px; }
  .bubble { max-width:88%; padding:8px 11px; border-radius:10px; white-space:pre-wrap; word-break:break-word; font-size:13px; line-height:1.5; }
  .bubble.user { align-self:flex-end; background:#1f4f8a; border:1px solid #2c66ad; }
  .bubble.boss { align-self:flex-start; background:var(--panel2); border:1px solid var(--line); }
  .bubble.error { border-color:var(--fail); }
  .bubble .who { display:block; font-size:11px; color:var(--dim); margin-bottom:3px; }
  .bubble.thinking { color:var(--dim); font-style:italic; }
  .chat-input { display:flex; gap:8px; align-items:flex-end; }
  .chat-input textarea { min-height:52px; height:52px; }
  .org { overflow-x:auto; padding:6px 0 18px; }
  .org ul { display:flex; justify-content:center; padding:22px 0 0; margin:0; position:relative; list-style:none; }
  .org li { position:relative; padding:22px 6px 0; display:flex; flex-direction:column; align-items:center; }
  .org li::before, .org li::after { content:""; position:absolute; top:0; right:50%; width:50%; height:22px; border-top:2px solid #3a4150; }
  .org li::after { right:auto; left:50%; border-left:2px solid #3a4150; }
  .org li:only-child::before, .org li:only-child::after { display:none; }
  .org li:only-child { padding-top:0; }
  .org li:first-child::before, .org li:last-child::after { border:0 none; }
  .org li:last-child::before { border-right:2px solid #3a4150; border-radius:0 8px 0 0; }
  .org li:first-child::after { border-radius:8px 0 0 0; }
  .org ul ul::before { content:""; position:absolute; top:0; left:50%; height:22px; border-left:2px solid #3a4150; }
  .org > ul { padding-top:0; }
  .node { background:var(--bg); border:1px solid var(--line); border-radius:10px; padding:9px 11px; min-width:150px; max-width:200px; text-align:left;
          cursor:pointer; transition:border-color .15s, transform .15s; }
  .node:hover { border-color:var(--work); transform:translateY(-1px); }
  .node.you { cursor:default; text-align:center; min-width:90px; background:#1f2a3a; border-color:#2c66ad; }
  .node.lead { border-color:#c9a227; box-shadow:0 0 0 1px rgba(201,162,39,.25); }
  .node.custom { border-color:var(--skip); }
  .node.off { opacity:.45; border-style:dashed; }
  .node .t { font-weight:600; font-size:13px; }
  .node .d { font-size:11px; color:var(--dim); margin-top:2px; line-height:1.35; }
  .node .chips { display:flex; flex-wrap:wrap; gap:4px; margin-top:6px; }
  .chip { font-size:10.5px; padding:1px 6px; border-radius:99px; background:var(--panel2); border:1px solid var(--line); color:var(--dim); white-space:nowrap; }
  .chip.gold { color:#e3c35a; border-color:#6b5a1f; } .chip.blue { color:#8cbcff; border-color:#2c4f80; } .chip.violet { color:#b9a3f0; border-color:#4b3b80; }
  .seg { display:inline-flex; border:1px solid var(--line); border-radius:7px; overflow:hidden; }
  .seg button { border:0; border-radius:0; background:transparent; padding:6px 12px; }
  .seg button.on { background:var(--panel2); color:var(--text); box-shadow:inset 0 -2px 0 var(--work); }
  .tiles { grid-template-columns: repeat(4, minmax(0,1fr)); }
  @media (max-width: 900px) { .tiles { grid-template-columns: repeat(2, minmax(0,1fr)); } }
  .tile { background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:12px 14px; }
  .tile .k { font-size:11.5px; text-transform:uppercase; letter-spacing:.07em; color:var(--dim); }
  .tile .v { font-size:24px; font-weight:600; margin-top:4px; font-variant-numeric:tabular-nums; }
  .tile .s { font-size:12px; color:var(--dim); margin-top:2px; }
  .usage3 { grid-template-columns: repeat(3, minmax(0,1fr)); }
  @media (max-width: 1100px) { .usage3 { grid-template-columns: 1fr; } }
  .cols { display:flex; align-items:flex-end; gap:2px; height:190px; padding:6px 0 0; border-bottom:1px solid var(--line); position:relative; }
  .col { flex:1; display:flex; flex-direction:column; justify-content:flex-end; align-items:center; height:100%; cursor:default; min-width:6px; }
  .col .bar { width:100%; max-width:24px; background:#4f9dfb; border-radius:4px 4px 0 0; min-height:0; }
  .col:hover .bar { filter:brightness(1.2); }
  .col.empty .bar { background:transparent; }
  .daylabels { display:flex; gap:2px; font-size:10.5px; color:var(--dim); margin-top:4px; }
  .daylabels span { flex:1; text-align:center; white-space:nowrap; overflow:hidden; min-width:6px; }
  .hrow { display:grid; grid-template-columns: minmax(90px, 38%) 1fr auto; gap:8px; align-items:center; padding:5px 0; font-size:12.5px; }
  .hrow .lab { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .hrow .track { height:12px; }
  .hrow .bar { height:12px; background:#4f9dfb; border-radius:0 4px 4px 0; min-width:2px; }
  .hrow .val { font-variant-numeric:tabular-nums; color:var(--dim); text-align:right; min-width:64px; }
  .hrow:hover .bar { filter:brightness(1.2); }
  .tip { position:fixed; pointer-events:none; background:#0d0f13; border:1px solid var(--line); border-radius:7px; padding:7px 9px;
         font-size:12px; line-height:1.5; z-index:30; display:none; max-width:300px; box-shadow:0 6px 18px rgba(0,0,0,.4); }
  .tip b { font-weight:600; }
  .report { max-height:420px; overflow:auto; white-space:pre-wrap; font-size:13px; line-height:1.55; }
  select, input[type=number], input[type=text] { font:inherit; color:var(--text); background:#0f1115; border:1px solid var(--line); border-radius:6px; padding:4px 6px; }
  table { width:100%; border-collapse:collapse; }
  td, th { text-align:left; padding:6px 8px; border-bottom:1px solid var(--line); vertical-align:middle; }
  th { color:var(--dim); font-weight:600; font-size:12px; }
  a { color:var(--work); }
  .setup { grid-template-columns: minmax(0,1.6fr) minmax(0,1fr); }
  @media (max-width: 1000px) { .setup { grid-template-columns: 1fr; } }
  .field { display:grid; grid-template-columns: 210px minmax(0,1fr); gap:8px 12px; align-items:center; margin-bottom:8px; }
  .field .hint { grid-column:2; color:var(--dim); font-size:12px; margin-top:-4px; }
  .checks { display:flex; flex-wrap:wrap; gap:6px 14px; }
  .checks label { display:flex; gap:5px; align-items:center; }
  .tree { font-family:Consolas,monospace; font-size:12.5px; line-height:1.7; }
  .drawer-back { position:fixed; inset:0; background:rgba(0,0,0,.45); display:none; z-index:20; }
  .drawer { position:fixed; top:0; right:0; bottom:0; width:min(760px, 92vw); background:var(--panel); border-left:1px solid var(--line); z-index:21; display:none; flex-direction:column; }
  .drawer.on, .drawer-back.on { display:flex; }
  .drawer header { position:static; }
  .drawer .body { padding:14px 16px; overflow:auto; flex:1; }
  .drawer .body pre { min-height:100%; }
  .drawer h2 { font-size:11.5px; text-transform:uppercase; letter-spacing:.07em; color:var(--dim); margin:6px 0 8px; font-weight:600; }
  .kv { display:grid; grid-template-columns: 130px 1fr; gap:4px 10px; margin-bottom:12px; }
  .kv div:nth-child(odd) { color:var(--dim); }
  /* steps: hover highlight and file preview */
  .steps li.hov, .steps li:hover { background:rgba(79,157,251,.10); }
  .steps li[data-file] { cursor:pointer; }
  .card.hl { border-color:var(--work); box-shadow:0 0 0 1px rgba(79,157,251,.35); }
  .peek { position:fixed; z-index:25; width:520px; max-height:min(380px, 60vh); display:none; flex-direction:column;
          background:#0d0f13; border:1px solid #2c4f80; border-radius:9px; box-shadow:0 10px 28px rgba(0,0,0,.55); }
  .peek.on { display:flex; }
  .peek .ph { display:flex; gap:8px; align-items:center; padding:7px 10px; border-bottom:1px solid var(--line); font-size:12px; }
  .peek .ph b { flex:1; min-width:0; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .peek pre { border:0; border-radius:0 0 9px 9px; overflow:auto; flex:1; font-size:11.5px; }
  /* project timelapse */
  .ptiles { grid-template-columns: repeat(5, minmax(0,1fr)); margin-bottom:14px; }
  @media (max-width: 1000px) { .ptiles { grid-template-columns: repeat(2, minmax(0,1fr)); } }
  .tl { position:relative; overflow-x:auto; overflow-y:hidden; border:1px solid var(--line); border-radius:8px; background:#14171d; }
  .tl-in { position:relative; }
  .tl-row { position:absolute; left:0; right:0; border-top:1px solid #222731; }
  .tl-lab { position:sticky; left:0; z-index:3; display:inline-block; font-size:11px; color:var(--dim); background:#14171d; padding:2px 8px 2px 8px;
            border-right:1px solid var(--line); text-transform:uppercase; letter-spacing:.06em; }
  .tl-tick { position:absolute; top:0; font-size:10.5px; color:var(--dim); border-left:1px solid #262b35; height:100%; padding-left:3px; white-space:nowrap; }
  .tl-tick.month { color:var(--text); border-left-color:#3a4150; }
  .tl-today { position:absolute; top:0; bottom:0; width:0; border-left:2px solid #e3c35a; z-index:2; }
  .tl-today span { position:absolute; bottom:3px; left:4px; font-size:10.5px; color:#e3c35a; white-space:nowrap; }
  .tl-ver { position:absolute; width:calc(var(--day) - 4px); border-radius:2px; background:#9887ef; }
  .tl-ver:hover, .tl-night:hover, .tl-ph:hover { filter:brightness(1.25); }
  .tl-count { position:absolute; font-size:10px; color:var(--dim); text-align:center; }
  .tl-ph { position:absolute; height:20px; border-radius:4px; font-size:11px; line-height:20px; padding:0 6px; white-space:nowrap; overflow:hidden;
           text-overflow:ellipsis; color:#0d0f13; font-weight:600; cursor:default; }
  .tl-ph.done { background:#00a888; } .tl-ph.next { background:#338ced; }
  .tl-ph.planned, .tl-ph.later { background:transparent; border:1.5px dashed #5f6676; color:var(--dim); font-weight:500; }
  .tl-ph.fc { background-image:repeating-linear-gradient(135deg, rgba(255,255,255,.18) 0 4px, transparent 4px 9px); }
  .tl-night { position:absolute; width:10px; height:10px; border-radius:50%; background:#e76624; box-shadow:0 0 0 2px #14171d; }
  .tl-night.ok { background:#e76624; } .tl-night.no { background:transparent; border:2px solid #e76624; }
  .legend { display:flex; flex-wrap:wrap; gap:14px; font-size:11.5px; color:var(--dim); margin-top:8px; }
  .legend i { display:inline-block; width:12px; height:10px; border-radius:2px; margin-right:5px; vertical-align:-1px; }
  .pbottom { grid-template-columns: minmax(0,1.2fr) minmax(0,1fr) minmax(0,1fr); margin-top:14px; }
  @media (max-width: 1100px) { .pbottom { grid-template-columns: 1fr; } }
  .item { padding:6px 0; border-bottom:1px solid var(--line); font-size:12.5px; }
  .item .id { color:var(--dim); font-variant-numeric:tabular-nums; margin-right:6px; }
  .item small { display:block; color:var(--dim); }
  /* process */
  .ptop { grid-template-columns: repeat(4, minmax(0,1fr)); margin-bottom:14px; }
  @media (max-width: 900px) { .ptop { grid-template-columns: repeat(2, minmax(0,1fr)); } }
  .flow { display:flex; flex-direction:column; gap:0; }
  .stage { display:grid; grid-template-columns: 34px minmax(0,1fr) auto; gap:10px; align-items:start; background:var(--bg); border:1px solid var(--line);
           border-radius:9px; padding:10px 12px; }
  .stage .num { width:26px; height:26px; border-radius:50%; background:var(--panel2); border:1px solid var(--line); display:flex; align-items:center;
                justify-content:center; font-weight:600; }
  .stage .sh { font-weight:600; font-size:14px; }
  .stage .sx { color:var(--dim); margin-top:2px; }
  .stage .calls { color:var(--dim); font-variant-numeric:tabular-nums; white-space:nowrap; text-align:right; }
  .stage.fastskip .sh::after { content:"skipped in the fast lane"; margin-left:8px; font-size:10.5px; font-weight:500; padding:1px 7px; border-radius:99px;
                               border:1px solid #6b5a1f; color:#e3c35a; vertical-align:2px; }
  .who { display:flex; flex-wrap:wrap; gap:4px; margin-top:6px; }
  .who .chip.off { text-decoration:line-through; opacity:.6; }
  .loop { display:flex; flex-wrap:wrap; align-items:center; gap:6px; margin-top:8px; }
  .loop .box { max-width:240px; background:var(--panel2); border:1px solid var(--line); border-radius:7px; padding:5px 9px; font-size:12px; }
  .loop .box small { display:block; color:var(--dim); font-size:11px; }
  .loop .arr { color:var(--dim); }
  .slot { margin:0 0 0 16px; padding:8px 0 8px 22px; border-left:2px dashed #3a4150; }
  .slot .sl { font-size:11px; color:var(--dim); text-transform:uppercase; letter-spacing:.06em; margin-bottom:4px; }
  .mcard { display:flex; flex-wrap:wrap; align-items:center; gap:8px; background:#171a21; border:1px solid #33405a; border-radius:8px; padding:7px 10px; margin-bottom:6px; }
  .mcard.off { opacity:.5; border-style:dashed; }
  .mcard .mn { font-weight:600; }
  .mcard .mt { font-size:11px; color:#8cbcff; }
  .mcard .mf { font-size:11.5px; color:var(--dim); flex:1; min-width:160px; }
  .slot button.add { font-size:12px; padding:3px 9px; }
  .pgrid { grid-template-columns: minmax(0,1.6fr) minmax(0,1fr); }
  @media (max-width: 1100px) { .pgrid { grid-template-columns: 1fr; } }
  .lever { display:grid; grid-template-columns: 34px minmax(0,1fr); gap:8px; padding:7px 0; border-bottom:1px solid var(--line); }
  .lever b { display:block; font-size:12.5px; }
  .lever span { color:var(--dim); font-size:12px; }
  .mtype { padding:8px 0; border-bottom:1px solid var(--line); }
  .mtype b { font-size:13px; } .mtype small { display:block; color:var(--dim); }
  .dirty { color:var(--trouble); }
</style>
</head>
<body>
<header>
  <h1>Night Shift Studio</h1>
  <span id="statusPill" class="pill none">...</span>
  <button id="startBtn" class="primary">Start a night shift</button>
  <button id="stopBtn" title="Finish the current step, then stop">Stop after this step</button>
  <button id="killBtn" class="danger" title="Stop immediately">Force stop</button>
  <span class="spacer"></span>
  <span class="muted" id="version"></span>
  <button id="quitBtn">Quit</button>
</header>
<nav>
  <button data-tab="project" class="on">Project</button>
  <button data-tab="live">Live</button>
  <button data-tab="process">Process</button>
  <button data-tab="setup">Team setup</button>
  <button data-tab="runs">Runs</button>
  <button data-tab="reports">The boss</button>
  <button data-tab="usage">Usage</button>
</nav>
<div id="banner" class="banner"></div>

<div id="tab-project" class="tab on">
  <div class="grid ptiles" id="pTiles"></div>
  <section>
    <h2>Project timelapse <span class="muted" style="text-transform:none;letter-spacing:0">· from the roadmap, the changelog and the night shifts · hover for details</span></h2>
    <div class="row" style="margin-bottom:8px">
      <div class="seg" id="tlZoom"><button data-z="12">Months</button><button data-z="34" class="on">Weeks</button><button data-z="90">Days</button></div>
      <button id="tlToday">Go to today</button>
      <span class="spacer"></span><span class="muted" id="tlNote"></span>
    </div>
    <div class="tl" id="tl"><div class="tl-in" id="tlIn"></div></div>
    <div class="legend">
      <span><i style="background:#9887ef"></i>a released version (one block each)</span>
      <span><i style="background:#00a888"></i>phase done</span><span><i style="background:#338ced"></i>phase in progress</span>
      <span><i style="border:1.5px dashed #5f6676"></i>phase planned</span>
      <span><i style="background:#338ced;background-image:repeating-linear-gradient(135deg, rgba(255,255,255,.3) 0 3px, transparent 3px 7px)"></i>dates are a forecast</span>
      <span><i style="background:#e76624;border-radius:50%;width:10px"></i>night shift that opened a PR</span>
      <span><i style="border:2px solid #e76624;border-radius:50%;width:10px;height:10px"></i>other night shift</span>
      <span><i style="background:#e3c35a;width:3px"></i>today</span>
    </div>
  </section>
  <div class="grid pbottom">
    <section><h2>In progress now</h2><div id="pNow"></div></section>
    <section><h2>Next for the team</h2><div id="pTeam" class="scroll" style="max-height:360px"></div></section>
    <section><h2>Waiting on you</h2><div id="pYou" class="scroll" style="max-height:360px"></div></section>
  </div>
</div>

<div id="tab-process" class="tab">
  <div class="grid ptop" id="procTiles"></div>
  <div class="grid pgrid">
    <section>
      <h2>The work process, step by step</h2>
      <div class="muted" style="margin-bottom:10px">One night shift, top to bottom. Each step is one or more AI calls, one at a time. Meetings sit
        between the steps: add one with <b>Add a meeting here</b>, click a meeting to change it. Members are switched on and off in Team setup or on Live.</div>
      <div id="flow" class="flow"></div>
      <div class="row" style="margin-top:14px">
        <button id="saveProcess" class="primary">Save the process</button><span class="muted" id="processNote"></span>
      </div>
    </section>
    <div>
      <section style="margin-bottom:14px">
        <h2>Cost savers</h2>
        <div id="levers"></div>
        <h2 style="margin-top:14px">Models</h2>
        <div id="preset"></div>
      </section>
      <section>
        <h2>Meeting types</h2>
        <div class="muted" style="margin-bottom:6px">Short, written meetings instead of round tables. Each is one to a few AI calls.</div>
        <div id="mtypes"></div>
      </section>
    </div>
  </div>
</div>

<div id="tab-live" class="tab">
  <div class="grid live-top">
    <section>
      <h2>Tonight's night shift</h2>
      <div id="nowRun" class="muted"></div>
      <div id="nowTask" class="now-task"></div>
      <div class="bar blue"><span id="nowBar" style="width:0%"></span></div>
      <div id="nowStep" class="now-step muted"></div>
      <div id="nowMoney" class="now-step"></div>
    </section>
    <section>
      <h2>Orders for the team</h2>
      <textarea id="orders" placeholder="Tell the boss what to work on next. Leave empty to work the roadmap's next task."></textarea>
      <div class="row" style="margin-top:6px"><button id="ordersBtn">Save orders</button><span class="muted" id="ordersNote"></span></div>
    </section>
  </div>
  <div class="grid live-talk" style="margin-bottom:14px">
    <section>
      <h2>The boss's report to you <span class="muted" id="reportRun" style="text-transform:none;letter-spacing:0"></span></h2>
      <div id="report" class="report muted">No report yet. The boss reports at the end of every night shift.</div>
    </section>
    <section class="chat">
      <h2>Ask the boss</h2>
      <div id="chatLog" class="chat-log"></div>
      <div class="chat-input">
        <textarea id="chatText" placeholder="Ask about the team, or give the boss an instruction. Enter sends; Shift+Enter is a new line."></textarea>
        <button id="chatSend" class="primary">Send</button>
      </div>
      <div class="muted" style="font-size:11.5px;margin-top:4px">Each question is one AI call by the boss's model. What you tell it here, it remembers at the next night shift.</div>
    </section>
  </div>
  <div class="grid live-main">
    <section>
      <h2>Whole project</h2>
      <div id="macroTotal"></div>
      <div class="bar" style="margin:6px 0 10px"><span id="macroBar" style="width:0%"></span></div>
      <div id="phases" class="scroll" style="max-height:470px"></div>
    </section>
    <section>
      <h2>Every step of this run</h2>
      <div id="stepsBox" class="scroll"><ul id="steps" class="steps"></ul></div>
    </section>
    <section>
      <h2>The team</h2>
      <div id="team" class="team"></div>
    </section>
  </div>
  <div class="grid live-bottom">
    <section>
      <h2>Latest meeting minutes</h2>
      <pre id="relay" class="log"></pre>
    </section>
    <section>
      <h2>Activity</h2>
      <div class="row" style="margin-bottom:8px">
        <label class="muted" for="filter">Show</label><select id="filter"></select>
        <span class="muted" id="logInfo"></span>
        <span class="spacer"></span>
        <button class="link" id="consoleBtn">Studio console (errors)</button>
      </div>
      <pre id="activity" class="log"></pre>
    </section>
  </div>
</div>

<div id="tab-setup" class="tab">
  <div class="grid setup">
    <section>
      <h2>How the team works</h2>
      <div class="field"><label for="lead">Who picks the task</label><select id="lead"></select>
        <div class="hint">The lead writes the brief everyone works from.</div></div>
      <div class="field"><label for="reach">Hierarchy distance</label>
        <select id="reach">
          <option value="1">1 level: work goes to the direct supervisor only</option>
          <option value="2">2 levels: also to the supervisor's supervisor</option>
          <option value="3">3 levels</option>
          <option value="9">All the way up: every supervisor above sees it</option>
        </select>
        <div class="hint">How far up the hierarchy a finished piece of work travels.</div></div>
      <div class="muted" style="margin:4px 0 0">The work process (steps, the fix loop, meetings and cost savers) is set in the
        <button class="link" id="toProcess">Process</button> tab.</div>
      <h2 style="margin-top:18px">Models and reliability</h2>
      <div class="field"><label for="mAnthropic">Claude model</label><input type="text" id="mAnthropic" class="wide">
        <div class="hint">Used by every member unless it has its own. Leave empty for the default shown in grey.</div></div>
      <div class="field"><label for="mOpenai">ChatGPT model</label><input type="text" id="mOpenai" class="wide"></div>
      <div class="field"><label for="mGemini">Gemini model</label><input type="text" id="mGemini" class="wide"></div>
      <div class="field"><label for="mMistral">Mistral model</label><input type="text" id="mMistral" class="wide">
        <div class="hint">Mistral is last in every member's order. It needs "Set up Mistral.bat" once, and a Mistral key below.</div></div>
      <div class="field"><label for="retries">Tries per provider</label><select id="retries"></select>
        <div class="hint">How often a member retries a failing provider before the next one in its order takes over.</div></div>
      <div class="field"><label for="delay">Wait between tries (seconds)</label><input type="number" id="delay" min="0" max="300" style="width:90px"></div>
      <h2 style="margin-top:18px">Godot on this PC</h2>
      <div class="muted" style="margin-bottom:8px">The studio runs the project's automated Godot test suites (the same ones GitHub runs) on a
        separate copy of the project with the programmer's change applied. Nobody plays the game: playtests stay with you.</div>
      <div class="field"><label for="godotPath">Godot 4.7.2 program</label>
        <div class="row" style="flex-wrap:nowrap"><input type="text" id="godotPath" class="wide" placeholder="for example C:\Godot\Godot_v4.7.2-stable_win64_console.exe">
        <button id="godotCheck">Check</button></div>
        <div class="hint" id="godotNote">On Windows use the file ending in _console.exe, so the studio can read the test results. Empty = no local tests.</div></div>
      <div class="field"><label for="godotWhen">When to run the tests</label><select id="godotWhen"></select></div>
      <div class="field"><label for="godotSuites">Which suites</label><input type="text" id="godotSuites" class="wide" placeholder="all required suites">
        <div class="hint" id="godotSuitesHint"></div></div>
      <div class="field"><label for="godotTimeout">Time limit per suite (seconds)</label><input type="number" id="godotTimeout" min="60" max="1800" style="width:90px"></div>
      <h2 style="margin-top:18px">API keys</h2>
      <div class="muted" style="margin-bottom:8px">Saved in the .env file in your studio folder. A key is never shown again here, only whether it is set.</div>
      <table><tbody id="keys"></tbody></table>
      <h2 style="margin-top:18px">Prices (dollars per million tokens)</h2>
      <div class="muted" style="margin-bottom:8px">Used to count what a night shift spends. Pre-filled with list prices from 29 November 2026; check them on each provider's pricing page.</div>
      <table><thead><tr><th>Model</th><th>Input</th><th>Output</th></tr></thead><tbody id="prices"></tbody></table>
      <h2 style="margin-top:18px">Output and reading</h2>
      <div class="field"><label for="openPr">At the end of a night shift</label>
        <select id="openPr"><option value="1">Apply the change and open a draft pull request</option><option value="0">Keep the change in the run folder only</option></select></div>
      <div class="field"><label for="handoff">HANDOFF.md read by everyone</label><input type="number" id="handoff" min="2000" max="200000" step="1000" style="width:110px">
        <div class="hint">Characters. Only used when the slim shared brief (Process, cost savers) is off; the slim brief reads just the current HANDOFF section.</div></div>
      <div class="field"><label for="bullets">Most conclusions per member in minutes</label><input type="number" id="bullets" min="3" max="30" style="width:90px"></div>
      <div class="field"><label for="refresh">Dashboard refresh (seconds)</label><input type="number" id="refresh" min="1" max="30" style="width:90px"></div>
      <h2 style="margin-top:18px">Members</h2>
      <div class="row" style="margin-bottom:8px"><button id="addMember">Add a member</button>
        <span class="muted">Edit any member's name, job and instructions with Edit. Members you add can be deleted.</span></div>
      <div style="overflow:auto"><table>
        <thead><tr><th>Member</th><th>On</th><th>Reports to</th><th>1st choice</th><th>2nd</th><th>3rd</th><th>4th</th><th>Memory (runs)</th><th>Budget per shift ($)</th><th>Budget per shift (tokens)</th><th>Instructions and models</th></tr></thead>
        <tbody id="members"></tbody>
      </table></div>
      <div class="row" style="margin-top:14px">
        <button id="saveSetup" class="primary">Save team setup</button>
        <button id="resetSetup">Reset to defaults</button>
        <span class="muted" id="setupNote"></span>
      </div>
    </section>
    <section>
      <h2>Cost of one night shift</h2>
      <div id="cost"></div>
      <h2 style="margin-top:18px">Models</h2>
      <div id="models" class="muted" style="font-size:12.5px"></div>
    </section>
  </div>
  <section style="margin-top:14px">
    <h2>Hierarchy <span class="muted" style="text-transform:none;letter-spacing:0">· click a member to edit it · changes show here before you save</span></h2>
    <div id="tree" class="org"></div>
    <div class="row muted" style="font-size:11.5px;gap:14px">
      <span><span class="chip gold">★ picks the task</span> reports to you</span><span><span class="chip blue">meets</span> takes part in meetings</span><span>dashed = switched off</span><span>violet border = a member you added</span>
    </div>
  </section>
</div>

<div id="tab-runs" class="tab">
  <section>
    <h2>Recent night shifts</h2>
    <table><thead><tr><th>Run</th><th>State</th><th>Task</th><th>Steps</th><th>Spent</th><th>Boss verdict</th><th>Pull request</th><th></th></tr></thead>
    <tbody id="runs"></tbody></table>
  </section>
</div>

<div id="tab-reports" class="tab">
  <section style="margin-bottom:14px">
    <h2>Final versions <span class="muted" style="text-transform:none;letter-spacing:0">· what each night of work delivered</span></h2>
    <table><thead><tr><th>Night</th><th>Task</th><th>Result</th><th>Version</th><th>Files changed</th><th>Boss verdict</th><th>Spent</th><th></th></tr></thead>
    <tbody id="finals"><tr><td class="muted" colspan="8">Loading...</td></tr></tbody></table>
  </section>
  <section>
    <h2>Every report from the boss</h2>
    <table><thead><tr><th>Run</th><th>State</th><th>Task</th><th>Spent</th><th></th></tr></thead><tbody id="reports"></tbody></table>
  </section>
</div>

<div id="tab-usage" class="tab">
  <div class="row" style="margin-bottom:12px;gap:14px">
    <div class="seg" id="uRange">
      <button data-v="7" class="on">Last 7 days</button><button data-v="30">Last 30 days</button><button data-v="all">All time</button>
    </div>
    <label class="muted" for="uMeasure">Measure</label>
    <select id="uMeasure">
      <option value="usd">Dollars</option><option value="tokens">Tokens</option>
      <option value="requests">API requests</option><option value="calls">AI calls</option>
    </select>
    <span class="spacer"></span><span class="muted" id="uNote"></span>
  </div>
  <div class="grid tiles" id="uTiles"></div>
  <section style="margin:14px 0">
    <h2 id="uDayTitle">By day</h2>
    <div class="cols" id="uDays"></div>
  </section>
  <div class="grid usage3">
    <section><h2>By member</h2><div id="uMembers"></div></section>
    <section><h2>By AI and model</h2><div id="uAis"></div></section>
    <section><h2>By activity</h2><div id="uActs"></div></section>
  </div>
  <p class="muted" style="font-size:12px;margin-top:12px">Every AI call the studio made: night-shift steps that finished or failed (a failed call
    can still be billed) and chat answers. Reused steps cost nothing and are not counted; Godot test runs are not AI calls.
    Dollars come from the prices in Team setup; a count marked ~ was estimated because the provider reported nothing.</p>
</div>

<div id="tip" class="tip"></div>
<div id="peek" class="peek"><div class="ph"><b id="peekTitle"></b><button class="link" id="peekOpen">Open in full</button></div><pre id="peekText"></pre></div>

<div id="drawerBack" class="drawer-back"></div>
<div id="drawer" class="drawer">
  <header><strong id="drawerTitle"></strong><span class="spacer"></span><button id="drawerClose">Close</button></header>
  <div id="drawerBody" class="body"></div>
</div>

<script>
const $ = (id) => document.getElementById(id);
let S = null, CFG = null, failures = 0, filterValue = "all";
const drawn = {};   // section -> last signature, so polling only redraws what changed

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined && text !== null) n.textContent = text;
  return n;
}
function changed(name, value) {
  const sig = JSON.stringify(value);
  if (drawn[name] === sig) return false;
  drawn[name] = sig;
  return true;
}
function banner(msg, isError) {
  const b = $("banner");
  b.textContent = msg || "";
  b.className = "banner" + (isError ? " error" : "");
  b.style.display = msg ? "block" : "none";
}
function clock(t) { return t ? new Date(t * 1000).toLocaleTimeString([], {hour: "2-digit", minute: "2-digit", second: "2-digit"}) : ""; }
function dur(a, b) {
  if (!a) return "";
  const s = Math.max(0, Math.round((b || (S ? S.now : Date.now() / 1000)) - a));
  return s < 60 ? s + "s" : Math.floor(s / 60) + "m " + (s % 60) + "s";
}
const STATUS_WORDS = {running: "Running", starting: "Starting", finished: "Finished", stopped: "Stopped", failed: "Failed",
                      lost: "Stopped unexpectedly", none: "No runs yet", old: "Old run", budget: "Budget reached"};

async function api(path, body) {
  const opts = body === undefined ? {cache: "no-store"} : {method: "POST", headers: {"Content-Type": "application/json", "X-Night-Shift": "1"}, body: JSON.stringify(body)};
  const r = await fetch(path, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || "Something went wrong.");
  return data;
}
async function act(path, body) {
  try { const d = await api(path, body || {}); banner(d.message || ""); poll(); return d; }
  catch (e) { banner(e.message, true); }
}

/* ---------------- drawer (never touched by polling) ---------------- */
function openDrawer(title, nodes) {
  $("drawerTitle").textContent = title;
  $("drawerBody").replaceChildren(...nodes);
  $("drawer").classList.add("on"); $("drawerBack").classList.add("on");
}
function closeDrawer() { $("drawer").classList.remove("on"); $("drawerBack").classList.remove("on"); }
async function showFile(run, file, title) {
  const pre = el("pre", "", "Loading...");
  openDrawer(title || file, [pre]);
  const r = await fetch("/api/output?run=" + encodeURIComponent(run) + "&file=" + encodeURIComponent(file), {cache: "no-store"});
  pre.textContent = r.ok ? await r.text() : "This output could not be loaded.";
}
function showRole(key) {
  const r = S.roles.find((x) => x.key === key);
  if (!r) return;
  const kv = el("div", "kv");
  const add = (k, v) => kv.append(el("div", "", k), el("div", "", v));
  add("Status", r.status); add("What it does", r.does); add("Reports to", r.reports_to || "nobody (top)");
  add("Level", r.level === 0 ? "top" : r.level + " below the top"); add("Model order", r.chain.join("  →  "));
  add("Latest", r.last_line || "nothing yet");
  const list = el("ul", "steps");
  for (const s of r.steps) list.append(stepRow(Object.assign({role: key}, s), S.run));
  if (!r.steps.length) list.append(el("li", "muted", "No steps for this member in this run."));
  openDrawer(r.title, [kv, el("h2", "", "Its steps in this run"), list]);
}
async function showRun(name) {
  const d = await api("/api/run?run=" + encodeURIComponent(name));
  const list = el("ul", "steps");
  const steps = (d.state && d.state.steps) || [];
  for (const s of steps) list.append(stepRow(s, name));
  if (!steps.length) for (const f of d.files) {
    const li = el("li"); li.append(el("span", "n", ""), el("span", "dot done"), el("span", "", f));
    const b = el("button", "link", "View"); b.onclick = () => showFile(name, f); li.append(b); list.append(li);
  }
  const nodes = [list];
  if (d.state && d.state.relay) nodes.push(el("h2", "", "Last meeting relay"), el("pre", "", d.state.relay));
  openDrawer("Run " + name, nodes);
}
function stepRow(s, run) {
  const li = el("li", s.status === "running" ? "running" : "");
  const mid = el("div");
  mid.append(el("div", "", s.title));
  const approx = s.estimated ? "~" : "";
  const money = (s.tokens_in || s.tokens_out) ? (approx + (s.tokens_in + s.tokens_out).toLocaleString() + " tokens" + (s.cost != null ? " · " + approx + "$" + s.cost.toFixed(4) : "") +
    (s.requests ? " · " + s.requests + (s.requests === 1 ? " request" : " requests") : "")) : (s.detail && s.status === "running" ? s.detail : "");
  const meta = [s.status, s.provider || "", s.started ? clock(s.started) : "", s.started ? dur(s.started, s.ended) : "", money].filter(Boolean).join(" · ");
  mid.append(el("div", "meta", meta));
  li.append(el("span", "n", s.n), el("span", "dot " + s.status), mid);
  const acts = el("span");
  if (s.prompt) { const b = el("button", "link", "Instructions"); b.title = "What this member was asked"; b.onclick = () => showFile(run, s.prompt, "Instructions: " + s.title); acts.append(b); }
  if (s.file) { const b = el("button", "link", "Output"); b.onclick = () => showFile(run, s.file, s.title); acts.append(b); }
  li.append(acts);
  hoverable(li, s, run);
  return li;
}

/* ---------------- live ---------------- */
var poll = async function () {
  try {
    S = await api("/api/state");
    failures = 0;
    if ($("banner").dataset.lost) { banner(""); delete $("banner").dataset.lost; }
    render();
  } catch (e) {
    failures += 1;
    if (failures >= 3) { banner("Lost contact with the dashboard. Start it again with Night Shift Dashboard.bat.", true); $("banner").dataset.lost = "1"; }
  }
};
function render() {
  $("version").textContent = "Project " + S.version;
  const pill = $("statusPill");
  pill.textContent = STATUS_WORDS[S.status] || S.status;
  pill.className = "pill " + S.status;
  const live = S.status === "running" || S.status === "starting";
  $("startBtn").disabled = live;
  $("stopBtn").disabled = S.status !== "running";
  $("killBtn").disabled = !(live || S.status === "lost");

  // now
  const aiSteps = S.steps.filter((s) => s.ai !== false && !["skipped", "reused"].includes(s.status));
  const done = aiSteps.filter((s) => s.status !== "running").length;
  const reused = S.steps.filter((s) => s.status === "reused").length;
  const lane = [S.night ? "night " + S.night : "", S.lane ? S.lane + " lane" : "", S.door === "one-way" ? "one-way door" : ""].filter(Boolean).join(" · ");
  $("nowRun").textContent = S.run ? "Run " + S.run + (lane ? " · " + lane : "") + " · " + (STATUS_WORDS[S.status] || S.status) + (S.message ? " · " + S.message : "") : "No night shift has run yet. Press Start.";
  $("nowTask").textContent = S.task || (live ? "The boss is choosing tonight's task..." : "");
  $("nowBar").style.width = (S.planned ? Math.min(100, Math.round(100 * done / S.planned)) : 0) + "%";
  const extra = reused ? " " + reused + " steps reused from the night it continues." : "";
  if (S.current) {
    const who = S.roles.find((r) => r.key === S.current.role);
    if (S.current.ai === false) {
      $("nowStep").textContent = S.current.title + (S.current.detail ? ": " + S.current.detail : "") + " · " + dur(S.current.started) +
        ". The team waits for the test results." + extra;
    } else {
      $("nowStep").textContent = "AI call " + (done + 1) + " of up to " + S.planned + ": " + S.current.title + " · " + dur(S.current.started) +
        (who && who.status === "TROUBLE" ? " · a provider failed, trying the next one" : "") + ". Everyone else waits for this step: the team works one step at a time." + extra;
    }
  } else {
    $("nowStep").textContent = S.planned || done ? done + " AI calls made, of up to " + S.planned + " planned." + extra : "";
  }
  // money
  const cap = [];
  if (S.budget_usd) cap.push("of $" + S.budget_usd.toFixed(2));
  if (S.budget_tokens) cap.push("token limit " + S.budget_tokens.toLocaleString());
  $("nowMoney").textContent = S.run ? "Spent so far: $" + (S.spent_usd || 0).toFixed(2) + " · " + (S.spent_tokens || 0).toLocaleString() + " tokens · " +
    (S.spent_requests || 0).toLocaleString() + " API requests" +
    (S.spent_input ? " · " + Math.round(100 * (S.spent_cached || 0) / S.spent_input) + "% of input billed as cached" : "") +
    (cap.length ? " (" + cap.join(", ") + ")" : " (no budget set)") + (S.unpriced.length ? " · no price for " + S.unpriced.join(", ") : "") : "";

  // macro
  if (changed("macro", S.macro)) {
    const m = S.macro;
    const pct = m.total ? Math.round(100 * m.done / m.total) : 0;
    $("macroTotal").textContent = m.error || (m.done + " of " + m.total + " roadmap items done (" + pct + "%)");
    $("macroBar").style.width = pct + "%";
    const box = $("phases"); box.replaceChildren();
    for (const p of m.phases) {
      const w = el("div", "phase" + (p.state === "next" ? " current" : ""));
      const h = el("div", "head"); h.append(el("span", "", p.title), el("span", "muted", p.done + "/" + p.total));
      const bar = el("div", "bar"); const f = el("span"); f.style.width = (p.total ? Math.round(100 * p.done / p.total) : 0) + "%"; bar.append(f);
      w.append(h, bar, el("small", "", p.state === "next" ? "in progress" : p.state));
      if (p.open.length) w.append(el("small", "", "Next up: " + p.open.join("; ")));
      box.append(w);
    }
  }

  // steps (keeps scroll position; follows the newest step when you are at the bottom)
  const stepSig = S.steps.map((s) => [s.n, s.status, s.file, s.provider]);
  if (changed("steps", [S.run, stepSig]) || S.current) {
    const box = $("stepsBox"); const atEnd = box.scrollTop + box.clientHeight >= box.scrollHeight - 30;
    const list = $("steps"); list.replaceChildren();
    for (const s of S.steps) list.append(stepRow(s, S.run));
    if (!S.steps.length) list.append(el("li", "muted", "No steps yet."));
    if (atEnd) box.scrollTop = box.scrollHeight;
  }

  // team
  if (changed("team", S.roles.map((r) => [r.key, r.status, r.enabled, r.last_line, r.chain, r.spent]))) {
    const box = $("team"); box.replaceChildren();
    for (const r of S.roles) {
      const c = el("div", "card" + (r.enabled ? "" : " off")); c.dataset.role = r.key;
      const top = el("div", "top");
      const sw = el("label", "switch"); sw.title = r.enabled ? "Switch off" : "Switch on";
      const box2 = el("input"); box2.type = "checkbox"; box2.checked = r.enabled;
      box2.onchange = () => act("/api/toggle", {role: r.key, enabled: box2.checked}).then(() => { drawn.team = null; });
      sw.append(box2, el("span"));
      const name = el("button", "link name", r.title + (r.key === S.lead ? " (lead)" : "")); name.style.textAlign = "left"; name.style.color = "var(--text)";
      name.onclick = () => showRole(r.key);
      const spentText = r.spent.tokens ? "$" + r.spent.usd.toFixed(2) + (r.budget_usd ? "/" + r.budget_usd : "") : (r.budget_usd ? "$0/" + r.budget_usd : "");
      top.append(sw, name, el("span", "money", spentText), el("span", "pill " + r.status, r.status));
      c.append(top, el("div", "line", r.last_line ? r.last_line.replace(/^\[[^\]]*\]\s*[a-z_]+:\s*/, "") : r.chain[0]));
      box.append(c);
    }
  }

  // minutes
  if (changed("relay", S.relay)) $("relay").textContent = S.relay || "No meeting yet in this run.";
  // chat
  if (changed("chat", [S.chat.length, S.chat_pending, S.chat_error, (S.chat[S.chat.length - 1] || {}).id])) {
    const log = $("chatLog"); log.replaceChildren();
    if (!S.chat.length) log.append(el("div", "muted", "Ask the boss anything: what the team is doing, why a step failed, what is next."));
    for (const m of S.chat) {
      const b = el("div", "bubble " + (m.role === "user" ? "user" : "boss") + (m.error ? " error" : ""));
      const who = m.role === "user" ? "You · " + clock(m.time)
        : (m.who || "Boss") + " · " + clock(m.time) + (m.provider ? " · " + m.provider.split(" ")[0] : "") +
          (m.tokens ? " · " + (m.estimated ? "~" : "") + m.tokens.toLocaleString() + " tokens" : "") +
          (m.cost != null ? " · " + (m.estimated ? "~" : "") + "$" + m.cost.toFixed(4) : "");
      b.append(el("span", "who", who), document.createTextNode(m.text || ""));
      log.append(b);
    }
    if (S.chat_pending) log.append(el("div", "bubble boss thinking", "The boss is looking into it..."));
    if (S.chat_error) log.append(el("div", "bubble boss error", S.chat_error));
    log.scrollTop = log.scrollHeight;
    $("chatSend").disabled = S.chat_pending;
  }
  // the boss's report
  if (changed("report", S.report)) {
    $("report").textContent = S.report ? S.report.text : "No report yet. The boss reports at the end of every night shift.";
    $("report").className = "report" + (S.report ? "" : " muted");
    $("reportRun").textContent = S.report ? "· run " + S.report.run : "";
  }
  // (progress by AI calls is computed in the "now" block)
  // final versions (refreshed by the server at most every 20 seconds)
  if (S.finals && changed("finals", S.finals)) {
    const body = $("finals"); body.replaceChildren();
    const OUT = {published: "Pull request opened", nothing: "No code changes", off: "Kept in the run folder (publishing off)",
                 not_applied: "Not applied", failed: "Publishing failed", "": "Did not finish"};
    for (const f of S.finals) {
      const tr = el("tr");
      const res = el("td");
      if (f.pr) {
        const a = el("a", "", "PR " + f.pr.split("/").pop()); a.href = f.pr; a.target = "_blank"; a.rel = "noopener"; res.append(a);
        if (f.pr_state) res.append(" ", el("span", "pill " + ({merged: "DONE", open: "WORKING", draft: "WAITING", closed: "OFF"}[f.pr_state] || "IDLE"), f.pr_state));
      } else {
        res.append(el("span", "", OUT[f.outcome] || f.outcome));
        if (f.status !== "finished" && f.status !== "old") res.append(" ", el("span", "pill " + f.status, STATUS_WORDS[f.status] || f.status));
      }
      if (f.resumed_from) res.append(el("div", "muted", "continued from " + f.resumed_from));
      const files = el("td", "muted"); files.textContent = f.files.length ? f.files.slice(0, 4).join(", ") + (f.files.length > 4 ? " +" + (f.files.length - 4) : "") : "none";
      const acts = el("td");
      if (f.final_code) { const b = el("button", "link", "Final code"); b.onclick = () => showFile(f.run, f.final_code, "Final code, night " + f.run); acts.append(b); }
      if (f.report) { const b = el("button", "link", "Report"); b.onclick = () => showFile(f.run, "boss_report.md", "Report for night " + f.run); acts.append(b); }
      tr.append(el("td", "", f.run), el("td", "", f.task || ""), res, el("td", "", f.version || ""), files,
                el("td", "", f.verdict || "not reviewed"), el("td", "money", f.spent ? "$" + f.spent.toFixed(2) : ""), acts);
      body.append(tr);
    }
    if (!S.finals.length) body.append(el("tr", "", "No night shifts yet."));
  }
  // reports tab
  if (changed("reports", S.runs.map((r) => [r.name, r.has_report, r.status]))) {
    const body = $("reports"); body.replaceChildren();
    for (const r of S.runs.filter((x) => x.has_report)) {
      const tr = el("tr"); const open = el("td"); const b = el("button", "link", "Read"); b.onclick = () => showFile(r.name, "boss_report.md", "Report for run " + r.name); open.append(b);
      const st = el("td"); st.append(el("span", "pill " + r.status, STATUS_WORDS[r.status] || r.status));
      tr.append(el("td", "", r.name), st, el("td", "", r.task || ""), el("td", "money", r.spent ? "$" + r.spent.toFixed(2) : ""), open);
      body.append(tr);
    }
    if (!body.children.length) body.append(el("tr", "", "No reports yet."));
  }

  // filter and activity (keeps scroll unless you are at the bottom)
  const f = $("filter");
  if (!f.options.length) { f.append(new Option("Everyone", "all")); for (const r of S.roles) f.append(new Option(r.title, r.key)); f.value = filterValue; }
  const lines = S.log.filter((l) => filterValue === "all" || l.includes("] " + filterValue + ":") || (filterValue !== "all" && l.includes("meeting")));
  if (changed("activity", [filterValue, lines.length, lines[lines.length - 1]])) {
    const pre = $("activity"); const atEnd = pre.scrollTop + pre.clientHeight >= pre.scrollHeight - 30;
    pre.textContent = lines.length ? lines.join("\n") : "Nothing yet. Start a night shift to see every step here.";
    $("logInfo").textContent = lines.length + " lines";
    if (atEnd) pre.scrollTop = pre.scrollHeight;
  }

  // runs tab
  if (changed("runs", S.runs)) {
    const body = $("runs"); body.replaceChildren();
    for (const r of S.runs) {
      const tr = el("tr");
      const pr = el("td");
      if (r.pr) { const a = el("a", "", r.pr.replace("https://github.com/", "")); a.href = r.pr; a.target = "_blank"; a.rel = "noopener"; pr.append(a); }
      else pr.textContent = "none";
      const open = el("td"); const b = el("button", "link", "Open"); b.onclick = () => showRun(r.name); open.append(b);
      const st = el("td"); st.append(el("span", "pill " + r.status, STATUS_WORDS[r.status] || r.status));
      tr.append(el("td", "", r.name), st, el("td", "", r.task || ""), el("td", "", r.steps || ""), el("td", "money", r.spent ? "$" + r.spent.toFixed(2) : ""), el("td", "", r.verdict || "not reviewed"), pr, open);
      body.append(tr);
    }
    if (!S.runs.length) body.append(el("tr", "", "No runs yet."));
  }
}

/* ---------------- team setup (drawn once, never by polling) ---------------- */
function roleTitle(k) { return CFG.team[k] ? CFG.team[k].title : k; }
function options(sel, items, value) {
  sel.replaceChildren(); for (const [v, t] of items) sel.append(new Option(t, v)); sel.value = value;
}
function roleItems() { return CFG.order.map((k) => [k, roleTitle(k)]); }
async function loadSetup() {
  CFG = await api("/api/config");
  drawSetup();
}
function drawSetup() {
  CFG.order = CFG.builtin.filter((k) => CFG.team[k]).concat(Object.keys(CFG.team).filter((k) => !CFG.builtin.includes(k)));
  const t = CFG.team, s = CFG.settings, order = CFG.order;
  options($("lead"), roleItems(), s.lead);
  $("reach").value = String(s.report_reach >= 4 ? 9 : s.report_reach);
  for (const [id, p] of [["mAnthropic", "anthropic"], ["mOpenai", "openai"], ["mGemini", "gemini"], ["mMistral", "mistral"]]) {
    $(id).value = s.models[p] || ""; $(id).placeholder = CFG.team_defaults[p];
  }
  options($("retries"), [1, 2, 3, 4, 5].map((n) => [String(n), String(n)]), String(s.retries));
  $("delay").value = s.retry_delay; $("openPr").value = s.open_pr ? "1" : "0"; $("handoff").value = s.handoff_chars;
  $("bullets").value = s.relay_bullets; $("refresh").value = s.refresh_seconds;
  $("godotPath").value = s.godot_path || ""; options($("godotWhen"), Object.entries(CFG.godot_when), s.godot_when);
  $("godotSuites").value = s.godot_suites || ""; $("godotTimeout").value = s.godot_timeout;
  $("godotSuitesHint").textContent = "Empty = all " + CFG.suites.length + " required suites. Or a comma list, e.g. test_laptops, Day 1. Each round of all suites takes several minutes.";
  // members
  const body = $("members"); body.replaceChildren();
  const provItems = CFG.providers.map((p) => [p, CFG.labels[p]]);
  for (const k of order) {
    const tr = el("tr"); tr.dataset.key = k;
    const on = el("input"); on.type = "checkbox"; on.checked = t[k].enabled; on.className = "on";
    const rep = el("select", "rep"); options(rep, [["", "the user (top)"], ...roleItems().filter(([v]) => v !== k)], t[k].reports_to || "");
    const name = el("td"); name.append(el("div", "", roleTitle(k)));
    if (t[k].custom) name.append(el("div", "muted", "yours · " + (CFG.phases[t[k].phase] || "").split(":")[0]));
    const cells = [name, el("td"), el("td")];
    cells[1].append(on); cells[2].append(rep);
    tr.append(...cells);
    for (let i = 0; i < CFG.providers.length; i++) { const sel = el("select", "prov"); options(sel, provItems, t[k].providers[i]); const td = el("td"); td.append(sel); tr.append(td); }
    const mem = el("input"); mem.type = "number"; mem.min = 0; mem.max = 50; mem.value = t[k].memory_runs; mem.className = "mem"; mem.style.width = "64px";
    const tdm = el("td"); tdm.append(mem); tr.append(tdm);
    const bu = el("input"); bu.type = "number"; bu.min = 0; bu.step = "0.1"; bu.value = t[k].budget_usd || ""; bu.placeholder = "no limit"; bu.className = "bud"; bu.style.width = "86px";
    const bt = el("input"); bt.type = "number"; bt.min = 0; bt.step = "1000"; bt.value = t[k].budget_tokens || ""; bt.placeholder = "no limit"; bt.className = "tok"; bt.style.width = "100px";
    const tdb = el("td"); tdb.append(bu); const tdt = el("td"); tdt.append(bt); tr.append(tdb, tdt);
    const edit = el("td"); const eb = el("button", "link", "Edit"); eb.onclick = () => editMember(k); edit.append(eb);
    if (t[k].custom) { const db = el("button", "link", "Delete"); db.style.color = "var(--fail)"; db.onclick = () => deleteMember(k); edit.append(db); }
    if (!t[k].custom && (t[k].goal || t[k].backstory || t[k].orders || CFG.providers.some((p) => t[k].models[p]))) edit.append(el("span", "tag", "custom"));
    tr.append(edit);
    body.append(tr);
  }
  $("addMember").disabled = order.filter((k) => t[k].custom).length >= CFG.max_custom;
  // keys
  const keys = $("keys"); keys.replaceChildren();
  for (const p of CFG.providers) {
    const tr = el("tr"); const input = el("input"); input.type = "password"; input.placeholder = "paste a new " + CFG.labels[p] + " key"; input.style.width = "100%";
    const btn = el("button", "", "Save key"); const note = el("span", "muted");
    btn.onclick = async () => {
      try { const d = await api("/api/key", {provider: p, key: input.value}); input.value = ""; CFG.keys = d.keys; note.textContent = d.message; drawKeys(); }
      catch (e) { note.textContent = e.message; }
    };
    const st = el("td"); st.className = "keystate"; st.dataset.p = p;
    const ti = el("td"); ti.append(input); const tb = el("td"); tb.append(btn, note);
    tr.append(el("td", "", CFG.labels[p]), st, ti, tb); keys.append(tr);
  }
  drawKeys();
  // prices for every model in use
  const prices = $("prices"); prices.replaceChildren();
  for (const [model, pair] of Object.entries(CFG.prices)) {
    const tr = el("tr"); tr.dataset.model = model;
    const a = el("input"); a.type = "number"; a.step = "0.01"; a.min = 0; a.className = "pin"; a.style.width = "90px"; a.value = pair ? pair[0] : "";
    const b = el("input"); b.type = "number"; b.step = "0.01"; b.min = 0; b.className = "pout"; b.style.width = "90px"; b.value = pair ? pair[1] : "";
    if (!pair) { a.placeholder = "unknown"; b.placeholder = "unknown"; }
    const ta = el("td"); ta.append(a); const tb = el("td"); tb.append(b);
    tr.append(el("td", "", model), ta, tb); prices.append(tr);
  }
  const lines = order.map((k) => roleTitle(k) + ": " + t[k].providers.map((p) => CFG.labels[p] + " " + CFG.models[k][p]).join(" → "));
  $("models").replaceChildren(...lines.map((l) => el("div", "", l)));
  for (const n of document.querySelectorAll("#tab-setup select, #tab-setup input, #tab-setup textarea")) { n.removeEventListener("change", preview); n.addEventListener("change", preview); }
  preview();
}
function drawKeys() {
  for (const td of document.querySelectorAll(".keystate")) {
    const ok = CFG.keys[td.dataset.p];
    td.replaceChildren(el("span", "pill " + (ok ? "DONE" : "OFF"), ok ? "set" : "missing"));
  }
}
function collect() {
  const roles = {};
  for (const tr of document.querySelectorAll("#members tr")) {
    const provs = [...tr.querySelectorAll(".prov")].map((s) => s.value);
    const ordered = []; for (const p of provs.concat(CFG.providers)) if (!ordered.includes(p)) ordered.push(p);
    const k = tr.dataset.key, saved = CFG.team[k];
    roles[k] = Object.assign({}, saved, {enabled: tr.querySelector(".on").checked, reports_to: tr.querySelector(".rep").value || null,
                providers: ordered, memory_runs: Number(tr.querySelector(".mem").value || 0),
                budget_usd: Number(tr.querySelector(".bud").value || 0), budget_tokens: Number(tr.querySelector(".tok").value || 0)});
  }
  for (const k of Object.keys(CFG.team)) if (!roles[k]) roles[k] = CFG.team[k];
  // the work process (fix rounds, meetings, cost savers) is edited in the Process tab, straight in CFG.settings
  return {roles, settings: {lead: $("lead").value, report_reach: Number($("reach").value), fix_rounds: CFG.settings.fix_rounds,
          meetings: CFG.settings.meetings, lean: CFG.settings.lean,
          models: {anthropic: $("mAnthropic").value.trim(), openai: $("mOpenai").value.trim(), gemini: $("mGemini").value.trim(), mistral: $("mMistral").value.trim()},
          retries: Number($("retries").value), retry_delay: Number($("delay").value), open_pr: $("openPr").value === "1",
          handoff_chars: Number($("handoff").value), answer_words: CFG.settings.answer_words, relay_bullets: Number($("bullets").value),
          refresh_seconds: Number($("refresh").value),
          godot_path: $("godotPath").value.trim(), godot_when: $("godotWhen").value, godot_suites: $("godotSuites").value.trim(),
          godot_timeout: Number($("godotTimeout").value),
          run_budget_usd: CFG.settings.run_budget_usd, run_budget_tokens: CFG.settings.run_budget_tokens,
          prices: Object.fromEntries([...document.querySelectorAll("#prices tr")].map((tr) =>
            [tr.dataset.model, [Number(tr.querySelector(".pin").value || 0), Number(tr.querySelector(".pout").value || 0)]]))}};
}
function syncFromForm() { const c = collect(); CFG.team = c.roles; CFG.settings = Object.assign(CFG.settings, c.settings); }
let planTimer = null;
function preview() {
  const c = collect(), roles = c.roles, s = c.settings;
  drawOrg(roles, s);
  clearTimeout(planTimer);
  planTimer = setTimeout(async () => {
    try {
      const d = await api("/api/plan", c);
      CFG.plan = d.steps;
      const parts = Object.entries(d.parts).filter(([, n]) => n).map(([k, n]) => k + " " + n).join(" · ");
      $("cost").replaceChildren(el("div", "", "Up to " + d.steps + " AI calls per night shift (" + d.fast + " in the fast lane, +" + d.pulled +
        " if a meeting is pulled)."), el("div", "muted", parts),
        el("div", "muted", "Switched-off members, meetings they cannot hold and steps that cannot happen are not counted. A fix round " +
          "that is not needed, or a member over its budget, makes it fewer. Each call is at least one API request; a member reading files makes more. Godot tests are not AI calls."));
    } catch (e) {}
  }, 250);
}
function drawOrg(roles, s) {
  const order = CFG.order.filter((k) => roles[k]);
  const kids = (p) => order.filter((k) => (roles[k].reports_to || null) === p);
  const live = Object.fromEntries(((S && S.roles) || []).map((r) => [r.key, r.status]));
  const seen = new Set();
  const node = (k) => {
    const r = roles[k];
    const box = el("div", "node" + (k === s.lead ? " lead" : "") + (r.custom ? " custom" : "") + (r.enabled ? "" : " off"));
    box.title = "Edit " + r.title;
    box.onclick = () => editMember(k);
    box.append(el("div", "t", r.title));
    if (r.does || r.task) box.append(el("div", "d", (r.does || r.task).slice(0, 90)));
    const chips = el("div", "chips");
    if (k === s.lead) chips.append(el("span", "chip gold", "★ picks the task"));
    const meets = s.meetings.filter((m) => m.enabled && Object.values(m.members || {}).flat().includes(k));
    if (meets.length) { const c = el("span", "chip blue", "meets " + meets.length); c.title = meets.map((m) => m.name).join(", "); chips.append(c); }
    chips.append(el("span", "chip", r.providers.map((p) => CFG.labels[p]).slice(0, 2).join(" › ") + (r.providers.length > 2 ? " ›…" : "")));
    if (r.budget_usd) chips.append(el("span", "chip", "$" + r.budget_usd + "/shift"));
    if (live[k] && ["WORKING", "TROUBLE"].includes(live[k])) chips.append(el("span", "pill " + live[k], live[k]));
    box.append(chips);
    return box;
  };
  const branch = (k) => {
    if (seen.has(k)) return null;
    seen.add(k);
    const li = el("li"); li.append(node(k));
    const children = kids(k).map(branch).filter(Boolean);
    if (children.length) { const ul = el("ul"); ul.append(...children); li.append(ul); }
    return li;
  };
  const rootUl = el("ul"); const you = el("li");
  you.append(el("div", "node you", "You"));
  const tops = kids(null).map(branch).filter(Boolean);
  if (tops.length) { const ul = el("ul"); ul.append(...tops); you.append(ul); }
  rootUl.append(you);
  const box = $("tree"); box.replaceChildren(rootUl);
  const lost = order.filter((k) => !seen.has(k));
  if (lost.length) box.append(el("div", "muted", "Reporting goes in a circle: " + lost.map((k) => roles[k].title).join(", ") + ". Give one of them a supervisor outside the circle."));
}
function memberForm(m, isNew) {
  const d = CFG.prompts[m.key] || {};
  const nodes = [];
  const input = (label, value, placeholder, max) => { const i = el("input"); i.type = "text"; i.value = value || ""; i.placeholder = placeholder || ""; i.maxLength = max || 80; nodes.push(el("label", "block", label), i); return i; };
  const area = (label, value, placeholder) => { const a = el("textarea"); a.value = value || ""; a.placeholder = placeholder || ""; a.maxLength = 3000; nodes.push(el("label", "block", label), a); return a; };
  const f = {};
  f.title = input("Name", m.title, "for example: Lore Keeper", 60);
  f.does = input("What it does (one line, shown in the dashboard)", m.does, "", 300);
  if (m.custom) {
    f.task = area("Its task every night shift", m.task, "for example: Check that new dialogue matches the characters and the story so far.");
    const ph = el("select"); options(ph, Object.entries(CFG.phases), m.phase || "planning"); nodes.push(el("label", "block", "When it works"), ph); f.phase = ph;
  }
  f.role_name = input("Role name the AI is given", m.role_name, d.role || m.title, 80);
  f.goal = area("Goal", m.goal, d.goal || "Leave empty to use its task as the goal.");
  f.backstory = area("Who it is (backstory)", m.backstory, d.backstory || "Leave empty for a plain description from its name.");
  f.orders = area("Standing orders: extra instructions added to every step it does", m.orders, "For example: keep answers short; always name the files you read.");
  nodes.push(el("label", "block", "Models (empty = the default in grey)"));
  f.models = {};
  for (const p of CFG.providers) {
    const row = el("div", "field"); const box = el("input"); box.type = "text"; box.value = (m.models || {})[p] || "";
    box.placeholder = (CFG.member_defaults[m.key] || CFG.team_defaults)[p]; f.models[p] = box;
    row.append(el("label", "", CFG.labels[p]), box); nodes.push(row);
  }
  return {nodes, f};
}
function readForm(f, m) {
  Object.assign(m, {title: f.title.value.trim() || m.title, does: f.does.value.trim(), role_name: f.role_name.value.trim(),
    goal: f.goal.value.trim(), backstory: f.backstory.value.trim(), orders: f.orders.value.trim(),
    models: Object.fromEntries(CFG.providers.map((p) => [p, f.models[p].value.trim()]))});
  if (f.task) { m.task = f.task.value.trim(); m.phase = f.phase.value; }
}
async function saveAll(note, undo) {
  try { const r = await api("/api/config", collectFromCFG()); CFG = r.config; drawSetup(); closeDrawer(); $("setupNote").textContent = r.message; drawn.team = null; poll(); }
  catch (e) { if (undo) undo(); note.textContent = e.message; }
}
function collectFromCFG() { const c = collect(); c.roles = CFG.team; return c; }
function editMember(k) {
  syncFromForm();
  const m = CFG.team[k]; m.key = k;
  const before = JSON.parse(JSON.stringify(m));
  const {nodes, f} = memberForm(m, false);
  const note = el("span", "muted");
  const save = el("button", "primary", "Save member");
  save.onclick = () => { readForm(f, m); saveAll(note, () => Object.assign(m, before)); };
  const row = el("div", "row"); row.style.marginTop = "14px"; row.append(save);
  if (!m.custom) {
    const reset = el("button", "", "Back to built-in");
    reset.onclick = () => { for (const x of ["does", "role_name", "goal", "backstory", "orders"]) f[x].value = ""; f.title.value = ""; for (const p of CFG.providers) f.models[p].value = ""; };
    row.append(reset);
  }
  row.append(note); nodes.push(row);
  openDrawer(m.title, [el("p", "muted", m.custom ? "A member you created." : "A built-in member. Leave a box empty to use the built-in text shown in grey."), ...nodes]);
}
function addMember() {
  syncFromForm();
  const m = {custom: true, title: "", does: "", task: "", phase: "planning", role_name: "", goal: "", backstory: "", orders: "",
             models: {}, enabled: true, providers: CFG.providers.slice(), reports_to: "reviewer", memory_runs: 3, budget_usd: 0, budget_tokens: 0};
  const {nodes, f} = memberForm(Object.assign({key: ""}, m), true);
  const boss = el("select"); options(boss, roleItems(), "reviewer");
  nodes.splice(4, 0, el("label", "block", "Reports to"), boss);
  const note = el("span", "muted");
  const save = el("button", "primary", "Add to the team");
  save.onclick = () => {
    readForm(f, m); m.reports_to = boss.value;
    if (!m.title) { note.textContent = "Give the new member a name."; return; }
    let key = "custom_" + (m.title.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 24) || "member"), n = 2;
    const base = key; while (CFG.team[key]) key = base + "_" + (n++);
    CFG.team[key] = m;
    saveAll(note, () => { delete CFG.team[key]; });
  };
  const row = el("div", "row"); row.style.marginTop = "14px"; row.append(save, note); nodes.push(row);
  openDrawer("Add a member", [el("p", "muted", "A new AI member. It works in the phase you choose, reports up the hierarchy, and can attend meetings."), ...nodes]);
}
function deleteMember(k) {
  if (!confirm("Delete " + roleTitle(k) + " from the team?")) return;
  syncFromForm();
  const was = JSON.parse(JSON.stringify({team: CFG.team, meetings: CFG.settings.meetings, lead: CFG.settings.lead}));
  delete CFG.team[k];
  for (const x of Object.values(CFG.team)) if (x.reports_to === k) x.reports_to = "reviewer";
  for (const m of CFG.settings.meetings) {
    m.attendees = m.attendees.filter((a) => a !== k);
    if (m.host === k) m.host = "visionary";
    if (m.recorder === k) m.recorder = "archivist";
  }
  if (CFG.settings.lead === k) CFG.settings.lead = "reviewer";
  drawSetup();
  saveAll($("setupNote"), () => { CFG.team = was.team; CFG.settings.meetings = was.meetings; CFG.settings.lead = was.lead; drawSetup(); });
}
async function saveSetup() {
  try { const d = await api("/api/config", collect()); CFG = d.config; drawSetup(); $("setupNote").textContent = d.message; drawn.team = null; poll(); }
  catch (e) { $("setupNote").textContent = e.message; }
}
async function resetSetup() {
  if (!confirm("Reset the whole team setup to the defaults? Members you added are removed.")) return;
  const d = await api("/api/config/reset", {}); CFG = d.config; drawSetup(); $("setupNote").textContent = d.message; drawn.team = null; poll();
}

/* ---------------- usage (drawn when the tab is open) ---------------- */
let U = null, uRange = "7";
const MEASURES = {usd: "Dollars", tokens: "Tokens", requests: "API requests", calls: "AI calls"};
function fmt(measure, v, est) {
  const a = est ? "~" : "";
  if (measure === "usd") return a + "$" + (v < 100 ? v.toFixed(2) : v.toFixed(0));
  if (measure === "tokens") return a + (v >= 1e6 ? (v / 1e6).toFixed(2) + "M" : v >= 1e4 ? Math.round(v / 1e3) + "k" : v.toLocaleString());
  return v.toLocaleString();
}
function sumUp(rows) {
  const t = {usd: 0, tokens: 0, requests: 0, calls: 0, unpriced: 0, est: false};
  for (const r of rows) {
    t.usd += r.usd || 0; t.tokens += r.tokens; t.requests += r.requests; t.calls += 1;
    if (r.usd == null && r.tokens) t.unpriced += 1;
    if (r.estimated) t.est = true;
  }
  return t;
}
function tipShow(e, lines) {
  const tip = $("tip"); tip.replaceChildren();
  lines.forEach((l, i) => { const d = el(i === 0 ? "b" : "div", "", l); tip.append(d); });
  tip.style.display = "block";
  const x = Math.min(window.innerWidth - tip.offsetWidth - 12, e.clientX + 14), y = Math.min(window.innerHeight - tip.offsetHeight - 12, e.clientY + 14);
  tip.style.left = x + "px"; tip.style.top = y + "px";
}
function tipHide() { $("tip").style.display = "none"; }
function tipLines(title, t) {
  return [title, "$" + t.usd.toFixed(2) + (t.unpriced ? " (+" + t.unpriced + " calls without a price)" : ""),
          (t.est ? "~" : "") + t.tokens.toLocaleString() + " tokens", t.requests.toLocaleString() + " API requests", t.calls + " AI calls"];
}
async function loadUsage() {
  try { U = await api("/api/usage"); drawUsage(); } catch (e) { $("uNote").textContent = "Could not load usage."; }
}
function drawUsage() {
  if (!U) return;
  const measure = $("uMeasure").value;
  const days = [];
  if (uRange === "all") {
    const all = [...new Set(U.records.map((r) => r.day))].sort();
    if (all.length) { let d = new Date(all[0] + "T12:00:00"); const end = new Date(U.today + "T12:00:00"); while (d <= end) { days.push(d.toISOString().slice(0, 10)); d.setDate(d.getDate() + 1); } }
  } else {
    const end = new Date(U.today + "T12:00:00");
    for (let i = Number(uRange) - 1; i >= 0; i--) { const d = new Date(end); d.setDate(d.getDate() - i); days.push(d.toISOString().slice(0, 10)); }
  }
  const inRange = new Set(days);
  const rows = U.records.filter((r) => inRange.has(r.day));
  const total = sumUp(rows);
  $("uNote").textContent = rows.length ? rows.length + " AI calls in this range" : "No AI calls in this range yet.";
  // tiles: the four measures
  const tiles = $("uTiles"); tiles.replaceChildren();
  const daysWith = new Set(rows.map((r) => r.day)).size || 1;
  for (const [k, label] of Object.entries(MEASURES)) {
    const t = el("div", "tile");
    t.append(el("div", "k", label), el("div", "v", fmt(k, total[k], k === "tokens" && total.est)),
             el("div", "s", "about " + fmt(k, total[k] / daysWith, false) + " per active day"));
    tiles.append(t);
  }
  // by day: one column per day, one series (the chosen measure)
  $("uDayTitle").textContent = "By day · " + MEASURES[measure];
  const byDay = Object.fromEntries(days.map((d) => [d, []]));
  for (const r of rows) byDay[r.day].push(r);
  const vals = days.map((d) => sumUp(byDay[d]));
  const max = Math.max(...vals.map((v) => v[measure]), 0) || 1;
  const cols = $("uDays"); cols.replaceChildren();
  const labels = el("div", "daylabels");
  const every = Math.max(1, Math.ceil(days.length / 14));
  days.forEach((d, i) => {
    const v = vals[i];
    const col = el("div", "col" + (v[measure] ? "" : " empty"));
    const bar = el("div", "bar"); bar.style.height = v[measure] ? "max(2px, " + (100 * v[measure] / max) + "%)" : "0"; col.append(bar);
    const title = new Date(d + "T12:00:00").toLocaleDateString([], {weekday: "short", day: "numeric", month: "short"});
    col.onmousemove = (e) => tipShow(e, v.calls ? tipLines(title, v) : [title, "No AI calls"]);
    col.onmouseleave = tipHide;
    cols.append(col);
    labels.append(el("span", "", i % every === 0 ? d.slice(5).replace("-", "/") : ""));
  });
  cols.after(labels);
  document.querySelectorAll("#tab-usage .daylabels").forEach((n, i, all) => { if (n !== labels) n.remove(); });
  // ranked breakdowns
  const ranked = (box, keyFn) => {
    const groups = {};
    for (const r of rows) (groups[keyFn(r)] = groups[keyFn(r)] || []).push(r);
    const list = Object.entries(groups).map(([k, g]) => [k, sumUp(g)]).sort((a, b) => b[1][measure] - a[1][measure]);
    const top = (list[0] && list[0][1][measure]) || 1;
    const node = $(box); node.replaceChildren();
    if (!list.length) { node.append(el("div", "muted", "Nothing yet.")); return; }
    for (const [k, t] of list) {
      const row = el("div", "hrow");
      const track = el("div", "track"); const bar = el("div", "bar"); bar.style.width = (100 * t[measure] / top) + "%"; track.append(bar);
      row.append(el("span", "lab", k), track, el("span", "val", fmt(measure, t[measure], measure === "tokens" && t.est)));
      row.title = "";
      row.onmousemove = (e) => tipShow(e, tipLines(k, t)); row.onmouseleave = tipHide;
      node.append(row);
    }
  };
  ranked("uMembers", (r) => r.member);
  ranked("uAis", (r) => r.ai + " · " + r.model.replace(/^[a-z]+\//, ""));
  ranked("uActs", (r) => r.activity);
}
document.querySelectorAll("#uRange button").forEach((b) => b.onclick = () => {
  uRange = b.dataset.v; document.querySelectorAll("#uRange button").forEach((x) => x.classList.toggle("on", x === b)); drawUsage();
});
$("uMeasure").onchange = drawUsage;
setInterval(() => { if ($("tab-usage").classList.contains("on")) loadUsage(); }, 30000);

/* ---------------- wiring ---------------- */
for (const b of document.querySelectorAll("nav button")) b.onclick = () => {
  for (const x of document.querySelectorAll("nav button")) x.classList.toggle("on", x === b);
  for (const t of document.querySelectorAll(".tab")) t.classList.toggle("on", t.id === "tab-" + b.dataset.tab);
  if (b.dataset.tab === "setup") { if (CFG && processDirty) drawSetup(); else loadSetup(); }
  if (b.dataset.tab === "process") loadProcess();
  if (b.dataset.tab === "project") loadProject();
  if (b.dataset.tab === "usage") loadUsage();
  if (b.dataset.tab === "live" || b.dataset.tab === "setup") drawn.team = null;
};
$("startBtn").onclick = () => {
  const nb = (S && S.next_budget) || {usd: 0, tokens: 0};
  const usd = el("input"); usd.type = "number"; usd.min = 0; usd.step = "0.5"; usd.value = nb.usd || ""; usd.placeholder = "no limit";
  const tok = el("input"); tok.type = "number"; tok.min = 0; tok.step = "10000"; tok.value = nb.tokens || ""; tok.placeholder = "no limit";
  const f1 = el("div", "field"); f1.append(el("label", "", "Spend at most ($)"), usd);
  const f2 = el("div", "field"); f2.append(el("label", "", "Use at most (tokens)"), tok);
  const limited = S.roles.filter((r) => r.budget_usd || r.budget_tokens);
  const nodes0 = [];
  let cont = null;
  if (S.resumable) {
    cont = el("input"); cont.type = "checkbox"; cont.checked = true;
    const lab = el("label", "row"); lab.append(cont, el("span", "", "Continue the unfinished night shift " + S.resumable.run + " (" + S.resumable.done + " finished steps are reused at no cost)"));
    nodes0.push(lab, el("p", "muted", "Its task: " + (S.resumable.task || "not chosen yet") + ". Why it ended: " + (S.resumable.why || "unknown") + ". Untick to start fresh; the boss still reads its report."));
  }
  const go = el("button", "primary", "Start the night shift");
  go.onclick = async () => { closeDrawer(); await act("/api/start", {budget: {usd: Number(usd.value || 0), tokens: Number(tok.value || 0)},
                                                                     resume: cont && cont.checked ? S.resumable.run : ""}); };
  const row = el("div", "row"); row.append(go);
  openDrawer("Start a night shift", [...nodes0,
    el("p", "muted", "The night shift stops before its next step once it has spent this much. Leave empty for no limit. Your choice is remembered for next time."),
    f1, f2,
    el("h2", "", "Members with their own budget"),
    el("div", "muted", limited.length ? limited.map((r) => r.title + ": " + [r.budget_usd ? "$" + r.budget_usd : "", r.budget_tokens ? r.budget_tokens.toLocaleString() + " tokens" : ""].filter(Boolean).join(", ")).join(" · ") + ". A member over its budget is skipped; the team carries on."
      : "None. Set them in Team setup."),
    el("p", "muted", "Up to " + (CFG ? CFG.plan : (S.planned || "")) + " steps with the current setup. Each check happens before a step, so the last step can go slightly over."),
    row]);
};
$("stopBtn").onclick = () => act("/api/stop");
$("killBtn").onclick = () => { if (confirm("Stop the night shift immediately? The step it is on is lost.")) act("/api/kill"); };
$("quitBtn").onclick = async () => {
  if (!confirm("Close the dashboard? A running night shift keeps going.")) return;
  try { await fetch("/api/quit", {method: "POST", headers: {"X-Night-Shift": "1"}}); } catch (e) {}
  document.body.replaceChildren(el("p", "muted", "The dashboard is closed. You can close this window."));
};
$("filter").onchange = () => { filterValue = $("filter").value; drawn.activity = null; render(); };
$("consoleBtn").onclick = () => openDrawer("Studio console", [el("pre", "", (S && S.console.length) ? S.console.join("\n") : "Nothing printed yet.")]);
$("drawerClose").onclick = closeDrawer; $("drawerBack").onclick = closeDrawer;
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });
$("ordersBtn").onclick = async () => { const d = await act("/api/orders", {text: $("orders").value}); if (d) $("ordersNote").textContent = d.message; };
$("saveSetup").onclick = saveSetup; $("resetSetup").onclick = resetSetup;
$("addMember").onclick = addMember;
$("godotCheck").onclick = async () => {
  $("godotNote").textContent = "Checking...";
  try { const d = await api("/api/godot/check", {path: $("godotPath").value}); $("godotNote").textContent = d.message + " Press Save team setup to keep it."; }
  catch (e) { $("godotNote").textContent = e.message; }
};
async function sendChat() {
  const text = $("chatText").value.trim();
  if (!text) return;
  try { await api("/api/ask", {text}); $("chatText").value = ""; drawn.chat = null; poll(); }
  catch (e) { banner(e.message, true); }
}
$("chatSend").onclick = sendChat;
$("chatText").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendChat(); } });
window.addEventListener("pagehide", () => navigator.sendBeacon("/api/bye", "{}"));
api("/api/orders").then((d) => { $("orders").value = d.text || ""; }).catch(() => {});
let timer = null, every = 2;
/* ---------------- step previews: hover a step to read its output ---------------- */
const PEEK = {cache: {}, show: null, hide: null, run: "", file: "", title: ""};
function lightRole(role, on) {
  for (const c of document.querySelectorAll('#team .card[data-role="' + role + '"]')) c.classList.toggle("hl", on);
}
async function peekOpen(li, run, s) {
  const box = $("peek"), key = run + "/" + s.file;
  PEEK.run = run; PEEK.file = s.file; PEEK.title = s.title;
  $("peekTitle").textContent = s.title;
  $("peekText").textContent = PEEK.cache[key] || "Loading...";
  $("peekText").scrollTop = 0;
  box.classList.add("on");
  // just under the step (above it near the bottom of the window), so the highlighted member stays visible
  const r = li.getBoundingClientRect();
  box.style.width = Math.max(280, Math.min(560, r.width - 36)) + "px";
  box.style.left = Math.max(10, Math.min(window.innerWidth - box.offsetWidth - 10, r.left + 30)) + "px";
  const h = box.offsetHeight;
  box.style.top = (r.bottom + 4 + h > window.innerHeight - 10 ? Math.max(10, r.top - h - 4) : r.bottom + 4) + "px";
  if (!PEEK.cache[key]) {
    const resp = await fetch("/api/output?run=" + encodeURIComponent(run) + "&file=" + encodeURIComponent(s.file), {cache: "no-store"});
    const text = resp.ok ? await resp.text() : "This output could not be loaded.";
    if (resp.ok) PEEK.cache[key] = text;
    if (PEEK.file === s.file && PEEK.run === run) $("peekText").textContent = text;
  }
}
function peekClose() { $("peek").classList.remove("on"); PEEK.file = ""; }
function hoverable(li, s, run) {
  li.onmouseenter = () => {
    lightRole(s.role, true);
    clearTimeout(PEEK.hide);
    if (s.file) { clearTimeout(PEEK.show); PEEK.show = setTimeout(() => peekOpen(li, run, s), 200); }
  };
  li.onmouseleave = () => { lightRole(s.role, false); clearTimeout(PEEK.show); PEEK.hide = setTimeout(peekClose, 260); };
  if (s.file) {
    li.dataset.file = s.file;
    li.title = "Hover to preview, click to open";
    li.onclick = (e) => { if (e.target.tagName !== "BUTTON") { peekClose(); showFile(run, s.file, s.title); } };
  }
}

/* ---------------- project timelapse ---------------- */
let TL = null, tlZoom = 34, tlScrolled = false;
const DAY = 86400000;
const dayOf = (d) => Date.parse(d + "T00:00:00Z");
async function loadProject() {
  try { TL = await api("/api/timeline"); drawProject(); }
  catch (e) { $("tlNote").textContent = e.message; }
}
function tile(k, v, s) { const t = el("div", "tile"); t.append(el("div", "k", k), el("div", "v", v), el("div", "s", s || "")); return t; }
function drawProject() {
  const T = TL;
  const items = T.phases.reduce((a, p) => a + p.total, 0), done = T.phases.reduce((a, p) => a + p.done, 0);
  const phasesDone = T.phases.filter((p) => p.state === "done").length;
  const vdays = new Set(T.versions.map((v) => v.date));
  const first = T.versions.length ? T.versions[T.versions.length - 1].date : T.today;
  const prs = T.nights.filter((n) => n.outcome === "published").length;
  const spent = T.nights.reduce((a, n) => a + (n.usd || 0), 0);
  $("pTiles").replaceChildren(
    tile("Version", T.main, "on main · started " + first),
    tile("Roadmap", done + " / " + items, (items ? Math.round(100 * done / items) : 0) + "% of the items done"),
    tile("Phases done", phasesDone + " / " + T.phases.length, T.phases.filter((p) => p.state === "next").length + " in progress"),
    tile("Versions released", T.versions.length, "on " + vdays.size + " working days"),
    tile("Night shifts", T.nights.length, prs + " opened a pull request · $" + spent.toFixed(2)));
  drawTimeline();
  // now / team / you
  const now = $("pNow"); now.replaceChildren();
  for (const p of T.phases.filter((x) => x.state === "next")) {
    const w = el("div", "phase current");
    const h = el("div", "head"); h.append(el("span", "", p.title + (p.version ? " · " + p.version : "")), el("span", "muted", p.done + "/" + p.total));
    const bar = el("div", "bar"); const f = el("span"); f.style.width = (p.total ? Math.round(100 * p.done / p.total) : 0) + "%"; bar.append(f);
    w.append(h, bar);
    if (p.gate) w.append(el("small", "", "Done when: " + p.gate));
    now.append(w);
  }
  if (!now.children.length) now.append(el("div", "muted", "No phase is in progress."));
  const list = (who, box) => {
    box.replaceChildren();
    for (const p of T.phases.filter((x) => x.state === "next" || x.state === "planned")) {
      const mine = p.open.filter((i) => i.who === who);
      if (!mine.length) continue;
      box.append(el("div", "muted", p.title));
      for (const i of mine) {
        const d = el("div", "item"); d.append(el("span", "id", i.id), document.createTextNode(i.title));
        if (i.note) d.append(el("small", "", i.note));
        box.append(d);
      }
    }
    if (!box.children.length) box.append(el("div", "muted", "Nothing open."));
  };
  list("team", $("pTeam")); list("you", $("pYou"));
}
function drawTimeline() {
  const T = TL, W = tlZoom, PAD = 120;
  const dates = T.versions.map((v) => dayOf(v.date)).concat(T.nights.map((n) => dayOf(n.date)), [dayOf(T.today)]);
  for (const p of T.phases) { if (p.start) dates.push(dayOf(p.start)); if (p.end) dates.push(dayOf(p.end)); }
  const start = Math.min(...dates) - 2 * DAY, end = Math.max(...dates) + 4 * DAY;
  const x = (d) => PAD + (dayOf(d) - start) / DAY * W;
  const inner = $("tlIn"); inner.replaceChildren();
  inner.style.setProperty("--day", W + "px");
  const width = PAD + (end - start) / DAY * W;
  // rows
  const byDay = {};
  for (const v of T.versions) (byDay[v.date] = byDay[v.date] || []).push(v);
  const most = Math.max(1, ...Object.values(byDay).map((l) => l.length));
  const unit = Math.max(3, Math.min(6, Math.floor(150 / most)));
  const verH = most * unit + 22;
  const dated = T.phases.filter((p) => p.start && p.end);
  const lanes = [];
  const laneOf = dated.map((p) => {
    const a = dayOf(p.start), b = dayOf(p.end);
    let i = lanes.findIndex((endAt) => endAt < a);
    if (i < 0) { lanes.push(b); i = lanes.length - 1; } else lanes[i] = b;
    return i;
  });
  const AX = 34, rows = [["Versions", AX, verH], ["Phases", AX + verH, lanes.length * 26 + 10], ["Night shifts", 0, 34]];
  rows[2][1] = rows[1][1] + rows[1][2];
  const height = rows[2][1] + rows[2][2];
  inner.style.width = width + "px"; inner.style.height = height + "px";
  // ticks
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
  for (let t = start; t <= end; t += DAY) {
    const d = new Date(t), first = d.getUTCDate() === 1;
    if (!(first || W >= 28 || d.getUTCDay() === 1)) continue;
    const tick = el("span", "tl-tick" + (first ? " month" : ""));
    if (first) { const m = el("span", "", months[d.getUTCMonth()] + " " + d.getUTCFullYear()); m.style.cssText = "position:absolute;top:1px;left:3px"; tick.append(m); }
    const n = el("span", "", (W >= 60 ? days[d.getUTCDay()] + " " : (W < 28 ? months[d.getUTCMonth()] + " " : "")) + d.getUTCDate());
    n.style.cssText = "position:absolute;top:16px;left:3px"; tick.append(n);
    tick.style.left = (PAD + (t - start) / DAY * W) + "px";
    inner.append(tick);
  }
  for (const [name, top, h] of rows) {
    const r = el("div", "tl-row"); r.style.top = top + "px"; r.style.height = h + "px";
    r.append(el("span", "tl-lab", name)); inner.append(r);
  }
  // versions: one block per version, stacked per day
  for (const [date, list] of Object.entries(byDay)) {
    list.sort((a, b) => a.version.localeCompare(b.version, undefined, {numeric: true}));
    list.forEach((v, i) => {
      const b = el("div", "tl-ver");
      b.style.left = (x(date) + 2) + "px"; b.style.height = (unit - 1) + "px";
      b.style.top = (AX + verH - 4 - (i + 1) * unit) + "px";
      b.onmousemove = (e) => tipShow(e, [v.version + " · " + v.date, v.title, "Day " + date + ": " + list.length + " version" + (list.length === 1 ? "" : "s")]);
      b.onmouseleave = tipHide;
      inner.append(b);
    });
    if (W >= 28) {
      const c = el("div", "tl-count", String(list.length));
      c.style.left = x(date) + "px"; c.style.width = W + "px"; c.style.top = (AX + verH - 4 - list.length * unit - 14) + "px";
      inner.append(c);
    }
  }
  // phases
  dated.forEach((p, i) => {
    const b = el("div", "tl-ph " + p.state + (p.forecast ? " fc" : ""), p.title + " · " + p.done + "/" + p.total);
    b.style.left = x(p.start) + "px"; b.style.width = Math.max(W, x(p.end) - x(p.start) + W) + "px";
    b.style.top = (rows[1][1] + 6 + laneOf[i] * 26) + "px";
    const state = {done: "done", next: "in progress", planned: "planned", later: "later"}[p.state] || p.state;
    b.onmousemove = (e) => tipShow(e, [p.title, (p.version ? p.version + " · " : "") + state + (p.forecast ? " (dates are a forecast)" : ""),
      p.start + " to " + p.end, p.done + " of " + p.total + " items done", p.summary || ""].filter(Boolean));
    b.onmouseleave = tipHide;
    inner.append(b);
  });
  const undated = T.phases.filter((p) => !(p.start && p.end));
  $("tlNote").textContent = undated.length ? "Not on the timeline (no dates yet): " + undated.map((p) => p.title).join(", ") : "";
  // night shifts
  for (const n of T.nights) {
    const frac = (Number(n.run.slice(9, 11)) * 3600 + Number(n.run.slice(11, 13)) * 60) / 86400;
    const d = el("div", "tl-night " + (n.outcome === "published" ? "ok" : "no"));
    d.style.left = (x(n.date) + frac * W - 5) + "px"; d.style.top = (rows[2][1] + 12) + "px";
    d.onmousemove = (e) => tipShow(e, ["Night shift " + n.run, n.task || "(no task picked)",
      ({published: "opened a draft pull request", held: "held by the Andon Cord", nothing: "no file changes", not_applied: "not applied",
        off: "publishing switched off", failed: "publishing failed"}[n.outcome] || n.status) + (n.version ? " · " + n.version : ""),
      (n.lane ? n.lane + " lane · " : "") + "$" + (n.usd || 0).toFixed(2)]);
    d.onmouseleave = tipHide;
    d.onclick = () => showRun(n.run);
    d.style.cursor = "pointer";
    inner.append(d);
  }
  const today = el("div", "tl-today"); today.style.left = (x(T.today) + W / 2) + "px"; today.append(el("span", "", "today"));
  inner.append(today);
  if (!tlScrolled) { $("tl").scrollLeft = Math.max(0, x(T.today) - $("tl").clientWidth * 0.7); tlScrolled = true; }
}
for (const b of document.querySelectorAll("#tlZoom button")) b.onclick = () => {
  const tl = $("tl"), mid = (tl.scrollLeft + tl.clientWidth / 2 - 120) / tlZoom;
  tlZoom = Number(b.dataset.z);
  for (const x of document.querySelectorAll("#tlZoom button")) x.classList.toggle("on", x === b);
  if (TL) { drawTimeline(); tl.scrollLeft = Math.max(0, 120 + mid * tlZoom - tl.clientWidth / 2); }
};
$("tlToday").onclick = () => { tlScrolled = false; if (TL) drawTimeline(); };
setInterval(() => { if ($("tab-project").classList.contains("on")) loadProject(); }, 60000);

/* ---------------- process ---------------- */
let P = null, processDirty = false;
const SLOTS = ["start", "after_planning", "before_build", "after_build", "before_review", "end"];
function markDirty() { processDirty = true; $("processNote").textContent = "Unsaved changes"; $("processNote").className = "dirty"; replan(); }
async function loadProcess() {
  if (!CFG) await loadSetup(); else if (!processDirty) syncFromForm();
  replan();
}
let replanTimer = null;
function replan() {
  clearTimeout(replanTimer);
  replanTimer = setTimeout(async () => {
    try { P = await api("/api/plan", {roles: CFG.team, settings: CFG.settings}); } catch (e) { P = null; }
    drawProcess();
  }, 120);
}
function freqText(m) {
  const tr = CFG.meeting_types[m.type].trigger;
  if (tr) return "only " + CFG.triggers[tr];
  return m.every === 1 ? "every night" : "every " + m.every + " nights";
}
function membersText(m) {
  const slots = CFG.meeting_types[m.type].slots;
  return Object.entries(slots).map(([slot, label]) => {
    const v = (m.members || {})[slot];
    const names = (Array.isArray(v) ? v : [v]).filter(Boolean).map(roleTitle);
    return label + ": " + (names.join(", ") || "nobody");
  }).join(" · ");
}
function whoChips(keys) {
  const box = el("div", "who");
  for (const k of keys) {
    const r = CFG.team[k]; if (!r) continue;
    box.append(el("span", "chip" + (r.enabled ? "" : " off"), r.title));
  }
  return box;
}
function drawProcess() {
  if (!CFG) return;
  const t = CFG.team, s = CFG.settings, parts = (P && P.parts) || {};
  const on = (k) => t[k] && t[k].enabled;
  const lead = on(s.lead) ? s.lead : (on("reviewer") ? "reviewer" : "manager");
  const custom = (ph) => CFG.order.filter((k) => t[k].custom && t[k].phase === ph);
  const calls = (n, extra) => (n || 0) + (n === 1 ? " call" : " calls") + (extra || "");
  if (P) $("procTiles").replaceChildren(
    tile("Full lane", "up to " + P.steps, "AI calls on night " + P.night),
    s.lean.fast_lane ? tile("Fast lane", "up to " + P.fast, "when the boss writes LANE: FAST") : tile("Fast lane", "off", "switched off in the cost savers"),
    tile("Pulled meetings", "+" + P.pulled, "Andon Cord / Delphi Poll, only when needed"),
    tile("Next night", "#" + P.night, (P.due || []).filter((d, i) => d && s.meetings[i] && s.meetings[i].enabled && !CFG.meeting_types[s.meetings[i].type].trigger).length + " scheduled meetings due"));
  const flow = $("flow"); flow.replaceChildren();
  const stage = (n, title, text, who, n_calls, extra, fastskip) => {
    const st = el("div", "stage" + (fastskip ? " fastskip" : ""));
    const mid = el("div"); mid.append(el("div", "sh", title), el("div", "sx", text));
    if (who && who.length) mid.append(whoChips(who));
    if (extra) mid.append(extra);
    st.append(el("div", "num", String(n)), mid, el("div", "calls", n_calls));
    flow.append(st);
  };
  const slot = (when) => {
    const box = el("div", "slot");
    box.append(el("div", "sl", "Meetings: " + CFG.when[when]));
    s.meetings.forEach((m, i) => {
      if (m.when !== when) return;
      const type = CFG.meeting_types[m.type];
      const card = el("div", "mcard" + (m.enabled ? "" : " off"));
      const held = el("label", "switch"); held.title = m.enabled ? "Switch this meeting off" : "Switch this meeting on";
      const cb = el("input"); cb.type = "checkbox"; cb.checked = m.enabled;
      cb.onchange = () => { m.enabled = cb.checked; markDirty(); };
      held.append(cb, el("span"));
      const name = el("button", "link mn", m.name); name.style.color = "var(--text)"; name.onclick = () => editMeeting(i);
      const due = P && P.due && !type.trigger && !P.due[i] ? " · not due on night " + P.night : "";
      const warn = (m.type === "andon" && when !== "after_build") ? " · put it After the build: it is pulled only when the fix loop ends stuck" : "";
      card.append(held, name, el("span", "mt", m.name === type.name ? "" : type.name), el("span", "mf", freqText(m) + " · " + membersText(m) + due + warn),
        el("span", "money", calls(P ? P.meetings[i] : 0, type.trigger ? " when pulled" : "")));
      const ed = el("button", "link", "Edit"); ed.onclick = () => editMeeting(i);
      const rm = el("button", "link", "Remove"); rm.style.color = "var(--fail)";
      rm.onclick = () => { s.meetings.splice(i, 1); markDirty(); };
      card.append(ed, rm);
      box.append(card);
    });
    const add = el("button", "add", "+ Add a meeting here"); add.onclick = () => pickMeeting(when);
    add.disabled = s.meetings.length >= CFG.max_meetings;
    box.append(add);
    flow.append(box);
  };
  slot("start");
  stage(1, "Pick the task", "The " + roleTitle(lead) + " reads the roadmap, your orders, the chat and its last report, checks the files, and writes the " +
    "dispatch contract: the task, the lane (FAST for a small, reversible fix; FULL for the rest) and the door (ONE-WAY if it is hard to undo).",
    [lead], calls(1));
  const planners = (lead !== "manager" ? ["manager"] : []).concat(["visionary", "designer", "art_director", "art_polish"], custom("planning"));
  stage(2, "Planning", "The work plan, bold ideas, the exact values and checks, the art plan and a coherence check. Each member reads the files it needs. " +
    "In the fast lane the brief goes straight to the programmer.", planners,
    calls((parts.planning || 0) + Math.max(0, (parts["task and plan"] || 1) - 1)), null, true);
  slot("after_planning");
  slot("before_build");
  stage(3, "Build", on("programmer") ? "The " + roleTitle("programmer") + " reads every file it changes and writes complete files, a changelog entry and roadmap lines." :
    "The programmer is switched off, so no code is written tonight.", ["programmer"], calls(parts.build));
  // the fix loop, drawn as a loop
  const loop = el("div", "loop");
  const box = (head, small) => { const b = el("div", "box", head); if (small) b.append(el("small", "", small)); return b; };
  const godot = s.godot_path && s.godot_when !== "off";
  if (godot && s.godot_when === "every_round") loop.append(box("Test", "Godot on your PC, no AI call"), el("span", "arr", "→"));
  loop.append(box("Check", roleTitle("bug_checker") + (on("performance") ? "; round 0 also the " + roleTitle("performance") : "")), el("span", "arr", "→"),
    box("Bug report", roleTitle("archivist") + ": FIX NEEDED or NO FIX NEEDED" + (s.lean.skip_clean_report ? "; skipped when clean" : "")), el("span", "arr", "→"),
    box("Fix", roleTitle("programmer")), el("span", "arr", "↺"));
  const rounds = el("select"); options(rounds, [["0", "0: check once, no fixes"], ["1", "1 fix round"], ["2", "2 fix rounds"], ["3", "3 fix rounds"]], String(s.fix_rounds));
  rounds.onchange = () => { s.fix_rounds = Number(rounds.value); markDirty(); };
  const rr = el("div", "row"); rr.style.marginTop = "8px"; rr.append(el("span", "muted", "Fix rounds"), rounds);
  const ex = el("div"); ex.append(loop, rr, el("div", "sx", "Round 0 checks the first build. If the bug report says FIX NEEDED, the programmer fixes it and the next " +
    "round checks again, up to " + s.fix_rounds + " time" + (s.fix_rounds === 1 ? "" : "s") + ". The loop stops as soon as everything is clean. " +
    (godot && s.godot_when === "final" ? "Godot runs the tests once, after the last round. " : "") +
    "If problems are left at the end, the work is stuck and the Andon Cord can be pulled."));
  stage(4, "Fix loop", "Test → check → bug report → fix, repeated until clean or out of rounds.", ["bug_checker", "performance", "archivist", "programmer"].concat(custom("checks")),
    "up to " + calls((parts.checks || 0) + (parts["fix loop"] || 0)), ex);
  slot("after_build");
  slot("before_review");
  stage(5, "Review", "The boss reads the changed files, the last bug report, the Bar Raiser's findings and your review members' reports, then writes APPROVE or REVISE.",
    custom("review").concat(["reviewer"]), calls(custom("review").filter(on).length + (on("reviewer") ? 1 : 0)));
  stage(6, "Record and publish", "The " + roleTitle("archivist") + " records the night and ends with a one-line summary the team remembers. Then the studio applies the " +
    "change and opens a draft pull request" + (s.open_pr ? "" : " (switched off: the change stays in the run folder)") + ", unless the Andon Cord said STOP.",
    ["archivist"], calls(on("archivist") ? 1 : 0));
  stage(7, "Report to you", "The boss writes tonight's report: what was done, what is unfinished, what is next, what it needs from you, risks and spending.",
    [lead === "reviewer" || on("reviewer") ? "reviewer" : lead], calls(1));
  slot("end");
  // cost savers
  const lv = $("levers"); lv.replaceChildren();
  for (const [k, text] of Object.entries(CFG.lean_levers)) {
    const row = el("div", "lever");
    const sw = el("label", "switch"); const cb = el("input"); cb.type = "checkbox"; cb.checked = !!s.lean[k];
    cb.onchange = () => { s.lean[k] = cb.checked; markDirty(); };
    sw.append(cb, el("span"));
    const [head, ...rest] = text.split(": ");
    const txt = el("div"); txt.append(el("b", "", head), el("span", "", rest.join(": ")));
    row.append(sw, txt); lv.append(row);
  }
  const cs = CFG.cost_saver, active = cs.roles.every((k) => !t[k] || t[k].models.anthropic === cs.anthropic);
  const pre = $("preset"); pre.replaceChildren(el("div", "muted", "Cost-saver models: " + cs.note + "."));
  const pb = el("button", "", active ? "Back to the usual models" : "Use the cost-saver models"); pb.style.marginTop = "8px";
  pb.onclick = () => {
    for (const k of cs.roles) if (t[k]) t[k].models.anthropic = active ? (t[k].models.anthropic === cs.anthropic ? "" : t[k].models.anthropic) : cs.anthropic;
    markDirty();
  };
  pre.append(pb, el("div", "muted", active ? "On. Each member's own model is set in Team setup, Edit." : ""));
  // meeting types
  const mt = $("mtypes"); mt.replaceChildren();
  for (const [k, ty] of Object.entries(CFG.meeting_types)) {
    const d = el("div", "mtype"); d.append(el("b", "", ty.name + " "), el("span", "chip", ty.calls), el("small", "", ty.does), el("small", "", "After " + ty.after + "."));
    mt.append(d);
  }
}
function pickMeeting(when) {
  const nodes = [el("div", "muted", "Add a meeting to: " + CFG.when[when])];
  for (const [k, ty] of Object.entries(CFG.meeting_types)) {
    const d = el("div", "mtype");
    const b = el("button", "", "Add " + ty.name);
    b.onclick = () => {
      const base = JSON.parse(JSON.stringify(CFG.meeting_defaults.find((m) => m.type === k)));
      base.when = when; CFG.settings.meetings.push(base); closeDrawer(); markDirty();
    };
    d.append(b, el("small", "", ty.does), el("small", "", ty.calls));
    nodes.push(d);
  }
  openDrawer("Add a meeting", nodes);
}
function editMeeting(i) {
  const m = CFG.settings.meetings[i], ty = CFG.meeting_types[m.type];
  const f = el("div");
  const field = (label, node, hint) => { const d = el("div", "field"); d.append(el("label", "", label), node); if (hint) d.append(el("div", "hint", hint)); f.append(d); return node; };
  f.append(el("div", "muted", ty.name + ": " + ty.does), el("div", "muted", "After " + ty.after + "."), el("br"));
  const name = el("input"); name.type = "text"; name.value = m.name; name.maxLength = 60; name.style.width = "100%"; field("Name", name);
  const when = el("select"); options(when, Object.entries(CFG.when), m.when); field("When", when);
  let every = null;
  if (ty.trigger) field("How often", el("div", "", "Only " + CFG.triggers[ty.trigger] + "."));
  else {
    every = el("select");
    options(every, [[1, "every night"], [2, "every 2nd night"], [3, "every 3rd night"], [5, "every 5th night"], [7, "once a week (every 7th night)"], [14, "every 14th night"]]
      .map(([v, l]) => [String(v), l]), String(m.every));
    if (![1, 2, 3, 5, 7, 14].includes(m.every)) { const o = el("option", "", "every " + m.every + " nights"); o.value = String(m.every); every.prepend(o); every.value = String(m.every); }
    field("How often", every, "Counted by night number: night 1 always holds it.");
  }
  const picks = {};
  for (const [slot, label] of Object.entries(ty.slots)) {
    if (slot === "panel") {
      const box = el("div", "checks");
      for (const k of CFG.order) { const l = el("label"); const c = el("input"); c.type = "checkbox"; c.value = k; c.checked = (m.members.panel || []).includes(k); l.append(c, roleTitle(k)); box.append(l); }
      picks[slot] = box; field(label, box, "Each answers on its own, without seeing the others. Up to 7.");
    } else {
      const sel = el("select"); options(sel, roleItems(), m.members[slot] || ""); picks[slot] = sel;
      field(label, sel, m.type === "bar_raiser" ? "Best on a different AI than the programmer, and someone who did not work on the change." : "");
    }
  }
  const agenda = el("textarea"); agenda.value = m.agenda || ""; agenda.maxLength = 1500; agenda.style.minHeight = "60px";
  agenda.placeholder = m.type === "delphi" ? "The question for the panel. Empty = should the team do tonight's one-way-door task, and how." : "Optional: what to focus on.";
  field(m.type === "delphi" ? "The question" : "Agenda", agenda);
  const note = el("span", "muted");
  const ok = el("button", "primary", "Apply");
  ok.onclick = () => {
    const members = {};
    for (const [slot, node] of Object.entries(picks)) members[slot] = slot === "panel" ? [...node.querySelectorAll("input:checked")].map((x) => x.value) : node.value;
    if (members.panel && (!members.panel.length || members.panel.length > 7)) { note.textContent = "Pick 1 to 7 panel members."; return; }
    if (!name.value.trim()) { note.textContent = "Give the meeting a name."; return; }
    Object.assign(m, {name: name.value.trim(), when: when.value, members, agenda: agenda.value.trim()});
    if (every) m.every = Number(every.value);
    closeDrawer(); markDirty();
  };
  const cancel = el("button", "", "Cancel"); cancel.onclick = closeDrawer;
  const row = el("div", "row"); row.style.marginTop = "12px"; row.append(ok, cancel, note); f.append(row);
  openDrawer("Meeting: " + m.name, [f]);
}
$("saveProcess").onclick = async () => {
  try {
    const r = await api("/api/config", collectFromCFG());
    CFG = r.config; processDirty = false; drawSetup(); replan(); drawn.team = null; poll();
    $("processNote").textContent = "Saved. It applies from the next night shift."; $("processNote").className = "muted";
  } catch (e) { $("processNote").textContent = e.message; $("processNote").className = "dirty"; }
};

$("peek").onmouseenter = () => clearTimeout(PEEK.hide);
$("peek").onmouseleave = () => { PEEK.hide = setTimeout(peekClose, 260); };
$("peekOpen").onclick = () => { const r = PEEK.run, f = PEEK.file, t = PEEK.title; peekClose(); if (f) showFile(r, f, t); };
$("toProcess").onclick = () => document.querySelector('nav button[data-tab="process"]').click();
loadProject();

function schedule() { if (timer) clearInterval(timer); timer = setInterval(poll, every * 1000); }
const firstPoll = poll;
poll = async function () { await firstPoll(); if (S && S.refresh && S.refresh !== every) { every = S.refresh; schedule(); } };
poll();
schedule();
</script>
</body>
</html>
"""


def main():
    global SERVER
    url = f"http://127.0.0.1:{PORT}/"
    try:
        SERVER = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        say("The dashboard is already running. Opening its window.")
        open_window(url)
        return
    say(f"Night Shift dashboard running at {url}")
    open_window(url)
    threading.Thread(target=watch_page, daemon=True).start()
    try:
        SERVER.serve_forever()
    except KeyboardInterrupt:
        pass
    say("Dashboard stopped. A running night shift keeps going.")


if __name__ == "__main__":
    try:
        main()
    except BaseException as exc:
        if not isinstance(exc, (KeyboardInterrupt, SystemExit)):
            import traceback
            say("The dashboard crashed:\n" + traceback.format_exc())
        raise
