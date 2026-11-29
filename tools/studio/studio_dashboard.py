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
FILE_RE = re.compile(r"(\d\d_[a-z0-9_]+\.(md|txt)|archive\.md|00_steps\.txt)")
ALIVE_SECONDS = 60                                    # the studio writes a heartbeat every 10 seconds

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
        "name": run.name, "status": run_status(state) if state else ("finished" if (run / "10_archive.md").exists() else "old"),
        "task": (state or {}).get("task", ""), "steps": len((state or {}).get("steps", [])),
        "verdict": verdict, "pr": pr,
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
    for key in td.ROLE_ORDER:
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
            "key": key, "title": td.ROLE_INFO[key]["title"], "does": td.ROLE_INFO[key]["does"],
            "enabled": team[key]["enabled"], "status": state_word,
            "reports_to": td.ROLE_INFO[team[key]["reports_to"]]["title"] if team[key]["reports_to"] else "",
            "level": td.distance(team, key),
            "chain": [f"{td.PROVIDER_LABELS[p]} ({model_for(key, p, team, settings)})" for p in team[key]["providers"]],
            "last_line": my_lines[-1] if my_lines else "",
            "spent": (state or {}).get("spent_by_role", {}).get(key, {"usd": 0.0, "tokens": 0}),
            "budget_usd": team[key]["budget_usd"], "budget_tokens": team[key]["budget_tokens"],
            "steps": [{"n": s["n"], "title": s["title"], "status": s["status"], "file": s.get("file", "")} for s in mine],
        })

    return {
        "version": project_version(),
        "status": status,
        "run": run.name if run else None,
        "message": message,
        "task": (state or {}).get("task", ""),
        "planned": (state or {}).get("planned_steps", 0),
        "steps": [{k: s.get(k) for k in ("n", "role", "title", "status", "provider", "file", "started", "ended",
                                         "tokens_in", "tokens_out", "cost")} for s in steps],
        "spent_usd": (state or {}).get("spent_usd", 0.0), "spent_tokens": (state or {}).get("spent_tokens", 0),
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
    }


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


def start_studio(budget=None):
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
    say("Night shift started.")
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
        "team": team, "settings": settings, "order": td.ROLE_ORDER, "limits": td.LIMITS,
        "info": td.ROLE_INFO, "prompts": td.ROLE_PROMPTS, "providers": td.PROVIDERS, "labels": td.PROVIDER_LABELS,
        # what each member actually uses now, and what a blank box would mean
        "models": {k: {p: td.resolve_model(team, settings, k, p, env) for p in td.PROVIDERS} for k in td.ROLE_ORDER},
        "member_defaults": {k: {p: td.resolve_model(blank, settings, k, p, env) for p in td.PROVIDERS} for k in td.ROLE_ORDER},
        "team_defaults": {p: td.resolve_model(blank, plain, "reviewer", p, env) for p in td.PROVIDERS},
        "keys": key_status(),
        "prices": {m: td.price_of(settings, m) for m in sorted(
            {td.resolve_model(team, settings, k, p, env) for k in td.ROLE_ORDER for p in td.PROVIDERS} | set(td.DEFAULT_PRICES))},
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
        url = urlparse(self.path)
        query = parse_qs(url.query)
        if url.path == "/":
            return self._send(200, PAGE, "text/html; charset=utf-8")
        if url.path == "/api/state":
            LAST_SEEN = time.time()
            return self._json(build_state())
        if url.path == "/api/config":
            return self._json(config_payload())
        if url.path == "/api/orders":
            return self._json({"text": read_text(ORDERS)})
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

    def do_POST(self):
        global BYE_AT
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        if path == "/api/bye":
            BYE_AT = time.time()
            return self._json({"ok": True})
        if path == "/api/quit":
            self._json({"message": "Dashboard closed. A running night shift keeps going."})
            return shutdown_dashboard("Quit was pressed")
        try:
            body = json.loads(raw or b"{}")
        except ValueError:
            return self._json({"error": "The request could not be read."}, 400)
        if path == "/api/start":
            try:
                return self._json({"message": start_studio(body.get("budget"))})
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
                return self._json({"error": f"The {td.ROLE_INFO[role]['title']} picks the task and cannot be switched off. "
                                            "Choose another lead in Team setup first."}, 400)
            team[role]["enabled"] = bool(body.get("enabled", True))
            td.save_config(CONFIG_PATH, team, settings)
            return self._json({"message": f"{td.ROLE_INFO[role]['title']} switched {'on' if team[role]['enabled'] else 'off'}. "
                                          "It applies from the next step."})
        if path == "/api/config":
            try:
                team, settings = td.validate(body)
            except ValueError as exc:
                return self._json({"error": str(exc)}, 400)
            td.save_config(CONFIG_PATH, team, settings)
            return self._json({"message": "Team setup saved. On/off applies from the next step; the rest from the next night shift.",
                               "config": config_payload()})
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
  <button data-tab="live" class="on">Live</button>
  <button data-tab="setup">Team setup</button>
  <button data-tab="runs">Runs</button>
</nav>
<div id="banner" class="banner"></div>

<div id="tab-live" class="tab on">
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
      <h2>Latest meeting relay</h2>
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
      <div class="field"><label for="fix">Bug-fix rounds</label>
        <select id="fix"><option value="0">0: no fix round</option><option value="1">1</option><option value="2">2</option><option value="3">3</option></select>
        <div class="hint">After the first build, how many times the archivist can send bugs back to the programmer.</div></div>
      <div class="field"><label for="host">Meeting host</label><select id="host"></select></div>
      <div class="field"><label for="style">Meeting style</label>
        <select id="style">
          <option value="round_table">Round table: the host asks each member a question, they answer, the host relays</option>
          <option value="check_in">Quick check-in: the host reads the work and relays (one call)</option>
        </select></div>
      <div class="field"><label>When to meet</label>
        <div class="checks"><label><input type="checkbox" id="mPlan"> After planning</label><label><input type="checkbox" id="mBuild"> After the build</label></div></div>
      <div class="field"><label>Who attends</label><div class="checks" id="attendees"></div>
        <div class="hint">Tick nobody to invite everyone who is switched on.</div></div>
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
        <div class="hint">Characters. More gives the team more history and costs more per call.</div></div>
      <div class="field"><label for="words">Longest meeting answer (words)</label><input type="number" id="words" min="30" max="500" style="width:90px"></div>
      <div class="field"><label for="bullets">Most bullets in a relay</label><input type="number" id="bullets" min="3" max="30" style="width:90px"></div>
      <div class="field"><label for="refresh">Dashboard refresh (seconds)</label><input type="number" id="refresh" min="1" max="30" style="width:90px"></div>
      <h2 style="margin-top:18px">Members</h2>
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
      <h2>Hierarchy</h2>
      <div id="tree" class="tree"></div>
      <h2 style="margin-top:18px">Cost of one night shift</h2>
      <div id="cost"></div>
      <h2 style="margin-top:18px">Models</h2>
      <div id="models" class="muted" style="font-size:12.5px"></div>
    </section>
  </div>
</div>

<div id="tab-runs" class="tab">
  <section>
    <h2>Recent night shifts</h2>
    <table><thead><tr><th>Run</th><th>State</th><th>Task</th><th>Steps</th><th>Spent</th><th>Boss verdict</th><th>Pull request</th><th></th></tr></thead>
    <tbody id="runs"></tbody></table>
  </section>
</div>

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
  const opts = body === undefined ? {cache: "no-store"} : {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)};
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
  const money = (s.tokens_in || s.tokens_out) ? ((s.tokens_in + s.tokens_out).toLocaleString() + " tokens" + (s.cost != null ? " · $" + s.cost.toFixed(4) : "")) : "";
  const meta = [s.status, s.provider || "", s.started ? clock(s.started) : "", s.started ? dur(s.started, s.ended) : "", money].filter(Boolean).join(" · ");
  mid.append(el("div", "meta", meta));
  li.append(el("span", "n", s.n), el("span", "dot " + s.status), mid);
  if (s.file) { const b = el("button", "link", "View"); b.onclick = () => showFile(run, s.file, s.title); li.append(b); }
  else li.append(el("span"));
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
  const done = S.steps.filter((s) => s.status !== "running").length;
  $("nowRun").textContent = S.run ? "Run " + S.run + " · " + (STATUS_WORDS[S.status] || S.status) + (S.message ? " · " + S.message : "") : "No night shift has run yet. Press Start.";
  $("nowTask").textContent = S.task || (live ? "The boss is choosing tonight's task..." : "");
  $("nowBar").style.width = (S.planned ? Math.min(100, Math.round(100 * done / S.planned)) : 0) + "%";
  if (S.current) {
    const who = S.roles.find((r) => r.key === S.current.role);
    $("nowStep").textContent = "Step " + S.current.n + " of up to " + S.planned + ": " + S.current.title + " · " + dur(S.current.started) +
      (who && who.status === "TROUBLE" ? " · a provider failed, trying the next one" : "") + ". Everyone else waits for this step: the team works one step at a time.";
  } else {
    $("nowStep").textContent = S.planned ? done + " of up to " + S.planned + " steps done." : "";
  }

  // money
  const cap = [];
  if (S.budget_usd) cap.push("of $" + S.budget_usd.toFixed(2));
  if (S.budget_tokens) cap.push("token limit " + S.budget_tokens.toLocaleString());
  $("nowMoney").textContent = S.run ? "Spent so far: $" + (S.spent_usd || 0).toFixed(2) + " · " + (S.spent_tokens || 0).toLocaleString() + " tokens" +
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
      const c = el("div", "card" + (r.enabled ? "" : " off"));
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

  // relay
  if (changed("relay", S.relay)) $("relay").textContent = S.relay || "No meeting yet in this run.";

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
function roleTitle(k) { return CFG.info[k].title; }
function options(sel, items, value) {
  sel.replaceChildren(); for (const [v, t] of items) sel.append(new Option(t, v)); sel.value = value;
}
async function loadSetup() {
  CFG = await api("/api/config");
  drawSetup();
}
function drawSetup() {
  const t = CFG.team, s = CFG.settings, order = CFG.order;
  const roleItems = order.map((k) => [k, roleTitle(k)]);
  options($("lead"), roleItems, s.lead);
  $("reach").value = String(s.report_reach >= 4 ? 9 : s.report_reach);
  $("fix").value = String(s.fix_rounds);
  options($("host"), roleItems, s.meetings.host);
  $("style").value = s.meetings.style;
  $("mPlan").checked = s.meetings.after_planning; $("mBuild").checked = s.meetings.after_build;
  for (const [id, p] of [["mAnthropic", "anthropic"], ["mOpenai", "openai"], ["mGemini", "gemini"], ["mMistral", "mistral"]]) {
    $(id).value = s.models[p] || ""; $(id).placeholder = CFG.team_defaults[p];
  }
  options($("retries"), [1, 2, 3, 4, 5].map((n) => [String(n), String(n)]), String(s.retries));
  $("delay").value = s.retry_delay; $("openPr").value = s.open_pr ? "1" : "0"; $("handoff").value = s.handoff_chars;
  $("words").value = s.answer_words; $("bullets").value = s.relay_bullets; $("refresh").value = s.refresh_seconds;
  const att = $("attendees"); att.replaceChildren();
  for (const k of order) { const l = el("label"); const c = el("input"); c.type = "checkbox"; c.value = k; c.checked = s.meetings.attendees.includes(k); c.onchange = preview; l.append(c, roleTitle(k)); att.append(l); }
  const body = $("members"); body.replaceChildren();
  const provItems = CFG.providers.map((p) => [p, CFG.labels[p]]);
  for (const k of order) {
    const tr = el("tr"); tr.dataset.key = k;
    const on = el("input"); on.type = "checkbox"; on.checked = t[k].enabled; on.className = "on";
    const rep = el("select", "rep"); options(rep, [["", "nobody (top)"], ...roleItems.filter(([v]) => v !== k)], t[k].reports_to || "");
    const cells = [el("td", "", roleTitle(k)), el("td"), el("td")];
    cells[1].append(on); cells[2].append(rep);
    tr.append(...cells);
    for (let i = 0; i < CFG.providers.length; i++) { const sel = el("select", "prov"); options(sel, provItems, t[k].providers[i]); const td = el("td"); td.append(sel); tr.append(td); }
    const mem = el("input"); mem.type = "number"; mem.min = 0; mem.max = 50; mem.value = t[k].memory_runs; mem.className = "mem"; mem.style.width = "64px";
    const td = el("td"); td.append(mem); tr.append(td);
    const bu = el("input"); bu.type = "number"; bu.min = 0; bu.step = "0.1"; bu.value = t[k].budget_usd || ""; bu.placeholder = "no limit"; bu.className = "bud"; bu.style.width = "86px";
    const bt = el("input"); bt.type = "number"; bt.min = 0; bt.step = "1000"; bt.value = t[k].budget_tokens || ""; bt.placeholder = "no limit"; bt.className = "tok"; bt.style.width = "100px";
    const tdb = el("td"); tdb.append(bu); const tdt = el("td"); tdt.append(bt); tr.append(tdb, tdt);
    const edit = el("td"); const eb = el("button", "link", "Edit"); eb.onclick = () => editMember(k); edit.append(eb);
    const custom = t[k].goal || t[k].backstory || t[k].orders || CFG.providers.some((p) => t[k].models[p]);
    if (custom) edit.append(el("span", "tag", "custom"));
    tr.append(edit);
    body.append(tr);
  }
  // API keys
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
  const lines = CFG.order.map((k) => roleTitle(k) + ": " + t[k].providers.map((p) => CFG.labels[p] + " " + CFG.models[k][p]).join(" → "));
  $("models").replaceChildren(...lines.map((l) => el("div", "", l)));
  for (const n of document.querySelectorAll("#tab-setup select, #tab-setup input")) n.addEventListener("change", preview);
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
    roles[k] = {enabled: tr.querySelector(".on").checked, reports_to: tr.querySelector(".rep").value || null,
                providers: ordered, memory_runs: Number(tr.querySelector(".mem").value || 0),
                models: saved.models, goal: saved.goal, backstory: saved.backstory, orders: saved.orders,
                budget_usd: Number(tr.querySelector(".bud").value || 0), budget_tokens: Number(tr.querySelector(".tok").value || 0)};
  }
  const attendees = [...document.querySelectorAll("#attendees input:checked")].map((c) => c.value);
  return {roles, settings: {lead: $("lead").value, report_reach: Number($("reach").value), fix_rounds: Number($("fix").value),
          meetings: {host: $("host").value, style: $("style").value, after_planning: $("mPlan").checked, after_build: $("mBuild").checked, attendees},
          models: {anthropic: $("mAnthropic").value.trim(), openai: $("mOpenai").value.trim(), gemini: $("mGemini").value.trim(), mistral: $("mMistral").value.trim()},
          retries: Number($("retries").value), retry_delay: Number($("delay").value), open_pr: $("openPr").value === "1",
          handoff_chars: Number($("handoff").value), answer_words: Number($("words").value), relay_bullets: Number($("bullets").value),
          refresh_seconds: Number($("refresh").value),
          run_budget_usd: CFG.settings.run_budget_usd, run_budget_tokens: CFG.settings.run_budget_tokens,
          prices: Object.fromEntries([...document.querySelectorAll("#prices tr")].map((tr) =>
            [tr.dataset.model, [Number(tr.querySelector(".pin").value || 0), Number(tr.querySelector(".pout").value || 0)]]))}};
}
function preview() {
  const c = collect(), roles = c.roles, s = c.settings;
  const kids = (p) => CFG.order.filter((k) => (roles[k].reports_to || null) === p);
  const box = $("tree"); box.replaceChildren();
  const seen = new Set();
  const walk = (k, depth) => {
    if (seen.has(k)) return; seen.add(k);
    const line = el("div", "", "  ".repeat(depth * 2) + (depth ? "└ " : "") + roleTitle(k) +
      (k === s.lead ? "  ★ picks the task" : "") + (k === s.meetings.host ? "  ● hosts meetings" : "") + (roles[k].enabled ? "" : "  (off)"));
    if (!roles[k].enabled) line.className = "muted";
    box.append(line);
    for (const kid of kids(k)) walk(kid, depth + 1);
  };
  for (const top of kids(null)) walk(top, 0);
  const lost = CFG.order.filter((k) => !seen.has(k));
  if (lost.length) box.append(el("div", "", "Reporting goes in a circle: " + lost.map(roleTitle).join(", ") + ". Give one of them a supervisor outside the circle, or nobody."));
  // cost: same count as the studio's plan_count
  const on = (k) => roles[k].enabled;
  const att = (s.meetings.attendees.length ? s.meetings.attendees : CFG.order).filter((k) => k !== s.meetings.host && on(k));
  const per = s.meetings.style === "round_table" ? 2 + att.length : 1;
  const meetings = (s.meetings.after_planning ? 1 : 0) + (s.meetings.after_build ? 1 : 0);
  const total = 1 + (s.lead === "manager" ? 0 : 1) + 4 + per * meetings + 4 + 3 * s.fix_rounds + 2;
  $("cost").replaceChildren(
    el("div", "", "Up to " + total + " AI calls per night shift (switched-off members are skipped)."),
    el("div", "muted", "Meetings: " + per * meetings + " calls. Each fix round: 3 calls. Each call may also read project files."));
}
function editMember(k) {
  const m = CFG.team[k], d = CFG.prompts[k];
  const nodes = [el("p", "muted", CFG.info[k].does + " Leave a box empty to use the built-in text shown in grey.")];
  const area = (label, value, placeholder) => {
    const a = el("textarea"); a.value = value || ""; a.placeholder = placeholder; a.maxLength = 3000;
    nodes.push(el("label", "block", label), a); return a;
  };
  const goal = area("Goal", m.goal, d.goal);
  const story = area("Who it is (backstory)", m.backstory, d.backstory);
  const orders = area("Standing orders: extra instructions added to every step it does", m.orders, "For example: keep answers short; always name the files you read.");
  nodes.push(el("label", "block", "Models (empty = the default in grey)"));
  const boxes = {};
  for (const p of CFG.providers) {
    const row = el("div", "field"); const input = el("input"); input.type = "text"; input.value = m.models[p] || "";
    input.placeholder = CFG.member_defaults[k][p]; boxes[p] = input;
    row.append(el("label", "", CFG.labels[p]), input); nodes.push(row);
  }
  const note = el("span", "muted");
  const save = el("button", "primary", "Save member");
  save.onclick = async () => {
    const before = JSON.parse(JSON.stringify(m));
    Object.assign(m, {goal: goal.value.trim(), backstory: story.value.trim(), orders: orders.value.trim(),
                      models: Object.fromEntries(CFG.providers.map((p) => [p, boxes[p].value.trim()]))});
    try { const r = await api("/api/config", collect()); CFG = r.config; drawSetup(); closeDrawer(); $("setupNote").textContent = r.message; drawn.team = null; poll(); }
    catch (e) { Object.assign(m, before); note.textContent = e.message; }
  };
  const reset = el("button", "", "Back to built-in");
  reset.onclick = () => { goal.value = ""; story.value = ""; orders.value = ""; for (const p of CFG.providers) boxes[p].value = ""; };
  const row = el("div", "row"); row.style.marginTop = "14px"; row.append(save, reset, note); nodes.push(row);
  openDrawer(roleTitle(k), nodes);
}
async function saveSetup() {
  try { const d = await api("/api/config", collect()); CFG = d.config; drawSetup(); $("setupNote").textContent = d.message; drawn.team = null; poll(); }
  catch (e) { $("setupNote").textContent = e.message; }
}
async function resetSetup() {
  if (!confirm("Reset the whole team setup to the defaults?")) return;
  const d = await api("/api/config/reset", {}); CFG = d.config; drawSetup(); $("setupNote").textContent = d.message; drawn.team = null; poll();
}

/* ---------------- wiring ---------------- */
for (const b of document.querySelectorAll("nav button")) b.onclick = () => {
  for (const x of document.querySelectorAll("nav button")) x.classList.toggle("on", x === b);
  for (const t of document.querySelectorAll(".tab")) t.classList.toggle("on", t.id === "tab-" + b.dataset.tab);
  if (b.dataset.tab === "setup") loadSetup();
};
$("startBtn").onclick = () => {
  const nb = (S && S.next_budget) || {usd: 0, tokens: 0};
  const usd = el("input"); usd.type = "number"; usd.min = 0; usd.step = "0.5"; usd.value = nb.usd || ""; usd.placeholder = "no limit";
  const tok = el("input"); tok.type = "number"; tok.min = 0; tok.step = "10000"; tok.value = nb.tokens || ""; tok.placeholder = "no limit";
  const f1 = el("div", "field"); f1.append(el("label", "", "Spend at most ($)"), usd);
  const f2 = el("div", "field"); f2.append(el("label", "", "Use at most (tokens)"), tok);
  const limited = S.roles.filter((r) => r.budget_usd || r.budget_tokens);
  const go = el("button", "primary", "Start the night shift");
  go.onclick = async () => { closeDrawer(); await act("/api/start", {budget: {usd: Number(usd.value || 0), tokens: Number(tok.value || 0)}}); };
  const row = el("div", "row"); row.append(go);
  openDrawer("Start a night shift", [
    el("p", "muted", "The night shift stops before its next step once it has spent this much. Leave empty for no limit. Your choice is remembered for next time."),
    f1, f2,
    el("h2", "", "Members with their own budget"),
    el("div", "muted", limited.length ? limited.map((r) => r.title + ": " + [r.budget_usd ? "$" + r.budget_usd : "", r.budget_tokens ? r.budget_tokens.toLocaleString() + " tokens" : ""].filter(Boolean).join(", ")).join(" · ") + ". A member over its budget is skipped; the team carries on."
      : "None. Set them in Team setup."),
    el("p", "muted", "Up to " + (S.planned || "about 37") + " steps with the current setup. Each check happens before a step, so the last step can go slightly over."),
    row]);
};
$("stopBtn").onclick = () => act("/api/stop");
$("killBtn").onclick = () => { if (confirm("Stop the night shift immediately? The step it is on is lost.")) act("/api/kill"); };
$("quitBtn").onclick = async () => {
  if (!confirm("Close the dashboard? A running night shift keeps going.")) return;
  try { await fetch("/api/quit", {method: "POST"}); } catch (e) {}
  document.body.replaceChildren(el("p", "muted", "The dashboard is closed. You can close this window."));
};
$("filter").onchange = () => { filterValue = $("filter").value; drawn.activity = null; render(); };
$("consoleBtn").onclick = () => openDrawer("Studio console", [el("pre", "", (S && S.console.length) ? S.console.join("\n") : "Nothing printed yet.")]);
$("drawerClose").onclick = closeDrawer; $("drawerBack").onclick = closeDrawer;
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });
$("ordersBtn").onclick = async () => { const d = await act("/api/orders", {text: $("orders").value}); if (d) $("ordersNote").textContent = d.message; };
$("saveSetup").onclick = saveSetup; $("resetSetup").onclick = resetSetup;
window.addEventListener("pagehide", () => navigator.sendBeacon("/api/bye", "{}"));
api("/api/orders").then((d) => { $("orders").value = d.text || ""; }).catch(() => {});
let timer = null, every = 2;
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
