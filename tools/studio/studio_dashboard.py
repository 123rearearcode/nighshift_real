"""Night Shift dashboard: a local web page to watch the studio's AI team and switch roles on or off.

Run it with the launcher, or: python tools/studio/studio_dashboard.py
It serves a page at http://127.0.0.1:8765 and only listens on this PC.
Standard library only. Model names are read from .env; API keys are never read or shown.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

PROJECT_ROOT = Path(__file__).resolve().parents[2]
STUDIO_DIR = PROJECT_ROOT.parent                      # the folder that holds studio_runs and .env
RUNS_DIR = Path(os.getenv("STUDIO_RUNS_DIR", STUDIO_DIR / "studio_runs"))
CONFIG_PATH = RUNS_DIR.parent / "studio_config.json"  # same file the studio reads
ROADMAP = PROJECT_ROOT / "docs" / "roadmap.json"
STUDIO_SCRIPT = Path(__file__).resolve().parent / "nightshift_studio.py"
PORT = 8765
PR_RE = re.compile(r"https://github\.com/\S+/pull/\d+")

# key, title, output file, what it does, what it gets, provider order (same as ROLE_ROUTES in the studio)
ROLES = [
    ("manager", "Team Manager", "01_brief.md",
     "Runs how the team works: picks one roadmap task and writes a short brief.",
     "the directive and the project context, read from the repo",
     ["gemini", "anthropic", "openai"]),
    ("visionary", "Visionary", "02_visionary.md",
     "Thinks ahead: up to three bold, outside-the-box ideas for the task's art and gameplay.",
     "the Team Manager's brief",
     ["openai", "gemini", "anthropic"]),
    ("designer", "Gameplay Designer & Balancer", "03_design.md",
     "Refines the brief with timings, values and checks. Adopts ideas only where the roadmap supports them.",
     "the brief and the Visionary's ideas",
     ["openai", "gemini", "anthropic"]),
    ("art_director", "Art Bot", "04_art.md",
     "Writes the art plan: what to draw or change and the visual rules.",
     "the refined brief and the Visionary's ideas",
     ["gemini", "openai", "anthropic"]),
    ("art_polish", "Art Polish & Coherence", "05_art_polish.md",
     "Checks the art plan against the art direction and flags clashes.",
     "the art plan",
     ["gemini", "anthropic", "openai"]),
    ("programmer", "Programmer", "06_programmer_output.txt",
     "Writes the code and the full file contents for each change.",
     "the refined brief, the art notes and the file-output rules",
     ["anthropic", "openai", "gemini"]),
    ("bug_checker", "Bug Checker", "07_bugs.md",
     "Reads the changes and reports real bugs with file and line.",
     "the brief and the Programmer's output",
     ["anthropic", "openai", "gemini"]),
    ("performance", "Performance Tester", "08_performance.md",
     "Judges the runtime cost: per-frame work, allocations, scene loads.",
     "the Programmer's output",
     ["openai", "gemini", "anthropic"]),
    ("reviewer", "Boss Reviewer", "09_review.md",
     "Reviews everything against the brief, the roadmap and the rules. APPROVE or REVISE.",
     "the brief, the Programmer's output and the bug and performance findings",
     ["anthropic", "openai", "gemini"]),
    ("archivist", "Archivist & Antiquarian", "10_archive.md",
     "Writes a plain record of the run: decisions, models used, verdict, one lesson.",
     "every role's output",
     ["anthropic", "gemini", "openai"]),
]
ROLE_KEYS = [r[0] for r in ROLES]
TITLES = {r[0]: r[1] for r in ROLES}

MODEL_DEFAULTS = {
    "gemini": ("GEMINI_MODEL", "gemini/gemini-3.8-flash"),
    "openai": ("OPENAI_MODEL", "openai/gpt-5.6-terra"),
    "anthropic": ("ANTHROPIC_MODEL", "anthropic/claude-opus-5-5"),
}
# one role uses a different model for one provider (STAGE_MODELS in the studio)
STAGE_OVERRIDES = {"programmer": ("anthropic", "PROGRAMMER_ANTHROPIC_MODEL", "anthropic/claude-sonnet-5-5")}


SERVER = None
LOG_FILE = STUDIO_DIR / "dashboard_log.txt"
LAST_SEEN = None           # time of the last request from the page (it polls every 2 seconds)
PAGE_GONE_SECONDS = 45     # no page for this long, and no night shift running, means the window is closed


def say(message):
    """Print when there is a console; always append to dashboard_log.txt (the app has no console window)."""
    if sys.stdout is not None:
        print(message, flush=True)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(message + "\n")
    except OSError:
        pass


def _on_exit(reason):
    say(f"Process exiting: {reason}")


def shutdown_dashboard():
    if STUDIO.running():
        STUDIO.stop()
    if SERVER is not None:
        SERVER.shutdown()


def find_app_browser():
    """Edge or Chrome, which ship with Windows, can open a window with no tabs or address bar.

    Checks the install folders (including the version subfolders Edge and Chrome use), then the PATH.
    Returns the first match, or None."""
    roots = [os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
             os.environ.get("ProgramFiles", r"C:\Program Files"),
             os.environ.get("LOCALAPPDATA", "")]
    # Chrome first, as the preferred window; Edge is the fallback (it ships with Windows)
    installs = [r"Google\Chrome\Application", r"Microsoft\Edge\Application"]
    for install in installs:
        for root in roots:
            if not root:
                continue
            folder = Path(root, install)
            direct = folder / ("chrome.exe" if "Chrome" in install else "msedge.exe")
            if direct.exists():
                return str(direct)
            # Edge and Chrome sometimes keep the exe in a version subfolder
            for match in sorted(folder.glob("*/" + direct.name), reverse=True) if folder.exists() else []:
                return str(match)
    for name in ("chrome.exe", "msedge.exe"):
        found = shutil.which(name)
        if found:
            return found
    return None


# ---------------------------------------------------------------- data helpers
def read_env():
    values = {}
    env = STUDIO_DIR / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8", errors="replace").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                name, value = line.split("=", 1)
                values[name.strip()] = value.strip()
    return values


def model_names():
    env = read_env()
    names = {p: env.get(var) or default for p, (var, default) in MODEL_DEFAULTS.items()}
    return names


def load_config():
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    roles = data.get("roles", {})
    return {k: bool(roles.get(k, True)) for k in ROLE_KEYS}


def save_config(roles):
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_PATH.with_name(CONFIG_PATH.name + ".tmp")
    tmp.write_text(json.dumps({"roles": roles}, indent=2), encoding="utf-8")
    os.replace(tmp, CONFIG_PATH)


def read_log(run):
    path = run / "00_steps.txt"
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8", errors="replace")
    return [line.rstrip() for line in text.splitlines() if line.strip()]


def has_output(run, filename):
    path = run / filename
    return path.exists() and path.stat().st_size > 0


def newest_run():
    if not RUNS_DIR.exists():
        return None
    runs = [p for p in RUNS_DIR.iterdir() if p.is_dir()]
    return max(runs, key=lambda p: p.name) if runs else None


def project_version():
    try:
        text = (PROJECT_ROOT / "project.godot").read_text(encoding="utf-8", errors="replace")
        match = re.search(r'config/version="([^"]+)"', text)
        return match.group(1) if match else "unknown"
    except OSError:
        return "unknown"


def macro_progress():
    try:
        data = json.loads(ROADMAP.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"error": "docs/roadmap.json could not be read", "phases": [], "done": 0, "total": 0}
    phases, done_total, total = [], 0, 0
    for phase in sorted(data.get("phases", []), key=lambda p: p.get("order", 0)):
        items = phase.get("items", [])
        done = sum(1 for i in items if i.get("status") == "done")
        open_titles = [i.get("title", "") for i in items if i.get("status") != "done"]
        phases.append({
            "id": phase.get("id"),
            "title": phase.get("title", ""),
            "state": phase.get("state", ""),
            "done": done,
            "total": len(items),
            "open": open_titles[:4] if phase.get("state") == "next" else [],
        })
        done_total += done
        total += len(items)
    return {"phases": phases, "done": done_total, "total": total}


def list_runs(limit=10):
    if not RUNS_DIR.exists():
        return []
    runs = sorted((p for p in RUNS_DIR.iterdir() if p.is_dir()), key=lambda p: p.name, reverse=True)[:limit]
    out = []
    for run in runs:
        verdict = ""
        review = run / "09_review.md"
        if review.exists():
            head = review.read_text(encoding="utf-8", errors="replace")[:60].upper()
            verdict = "APPROVE" if "APPROVE" in head else ("REVISE" if "REVISE" in head else "")
        pr = ""
        for line in read_log(run):
            match = PR_RE.search(line)
            if match:
                pr = match.group(0)
        out.append({
            "name": run.name,
            "verdict": verdict,
            "pr": pr,
            "finished": has_output(run, "10_archive.md"),
        })
    return out


# ---------------------------------------------------------------- the studio process
class StudioProcess:
    def __init__(self):
        self.proc = None
        self.console = deque(maxlen=400)
        self.lock = threading.Lock()

    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def start(self):
        with self.lock:
            if self.running():
                return "The studio is already running."
            env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
            flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            self.proc = subprocess.Popen(
                [sys.executable, "-u", str(STUDIO_SCRIPT)],
                cwd=str(PROJECT_ROOT), env=env,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
                creationflags=flags,
            )
            threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()
            return "Started a night shift."

    def _read(self, proc):
        for line in proc.stdout:
            self.console.append(line.rstrip())
        self.console.append("(the studio has finished)")

    def stop(self):
        with self.lock:
            if not self.running():
                return "The studio is not running."
            self.proc.terminate()
            return "Stop requested. The run folder keeps what was finished."


STUDIO = StudioProcess()


# ---------------------------------------------------------------- state for the page
def team_state(run, log, running):
    models = model_names()
    config = load_config()
    finished = {}
    for key, _, fname, _, _, _ in ROLES:
        finished[key] = (run is not None and has_output(run, fname)) or any(
            f"] {key}: switched off" in line for line in log)
    first_open = next((k for k, *_ in ROLES if not finished[k]), None)
    team = []
    for index, (key, title, fname, what, gets, order) in enumerate(ROLES):
        enabled = config[key]
        my_lines = [line for line in log if f"] {key}:" in line]
        last_line = my_lines[-1] if my_lines else ""
        if finished[key]:
            status = "SKIPPED" if any(f"] {key}: switched off" in l for l in log) else "DONE"
        elif run is None:
            status = "WAITING"
        elif not enabled:
            status = "OFF"
        elif key == first_open:
            if not running:
                status = "STOPPED"
            elif last_line and "failed" in last_line and "done via" not in last_line:
                status = "TROUBLE"
            else:
                status = "WORKING"
        else:
            status = "WAITING"
        waiting_for = None
        if status == "WAITING" and index > 0:
            waiting_for = next((TITLES[k] for k in reversed([r[0] for r in ROLES[:index]]) if not finished[k]), None)
        step_models = dict(models)
        if key in STAGE_OVERRIDES:
            provider, var, fallback = STAGE_OVERRIDES[key]
            step_models[provider] = read_env().get(var) or fallback
        chain = [f"{p} ({step_models[p]})" for p in order]
        preview = []
        if run is not None and has_output(run, fname):
            text = (run / fname).read_text(encoding="utf-8", errors="replace")
            preview = [line for line in text.splitlines() if line.strip()][:12]
        team.append({
            "key": key, "title": title, "what": what, "gets": gets,
            "enabled": enabled, "status": status, "waiting_for": waiting_for,
            "chain": chain, "last_line": last_line, "file": fname,
            "has_output": bool(run is not None and has_output(run, fname)),
            "preview": preview, "lines": my_lines[-8:],
        })
    return team


def build_state():
    run = newest_run()
    log = read_log(run) if run else []
    running = STUDIO.running()
    return {
        "version": project_version(),
        "studio": {"running": running, "console": list(STUDIO.console)[-60:]},
        "macro": macro_progress(),
        "run": run.name if run else None,
        "roles": team_state(run, log, running),
        "log": log[-300:],
        "runs": list_runs(),
    }


def output_text(run_name, file_name):
    if not re.fullmatch(r"\d{8}-\d{6}", run_name or "") or not re.fullmatch(r"\d\d_[a-z_]+\.(md|txt)", file_name or ""):
        return None
    path = RUNS_DIR / run_name / file_name
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8", errors="replace")


def set_role(role, enabled):
    if role not in ROLE_KEYS:
        raise ValueError("unknown role")
    roles = load_config()
    roles[role] = bool(enabled)
    save_config(roles)


# ---------------------------------------------------------------- web server
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        return  # keep the console quiet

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
        url = urlparse(self.path)
        if url.path == "/":
            self._send(200, PAGE, "text/html; charset=utf-8")
        elif url.path == "/api/state":
            global LAST_SEEN
            LAST_SEEN = time.time()
            self._json(build_state())
        elif url.path == "/api/output":
            query = parse_qs(url.query)
            text = output_text(query.get("run", [""])[0], query.get("file", [""])[0])
            if text is None:
                self._json({"error": "not found"}, 404)
            else:
                self._send(200, text, "text/plain; charset=utf-8")
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self):
        if urlparse(self.path).path == "/api/quit":
            self._json({"message": "Dashboard closed."})
            threading.Thread(target=shutdown_dashboard, daemon=True).start()
            return
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            return self._json({"error": "bad request"}, 400)
        path = urlparse(self.path).path
        if path == "/api/toggle":
            try:
                set_role(str(body.get("role", "")), body.get("enabled", True))
            except ValueError:
                return self._json({"error": "unknown role"}, 400)
            return self._json({"message": "Saved. The change applies to the next role that starts."})
        if path == "/api/start":
            return self._json({"message": STUDIO.start()})
        if path == "/api/stop":
            return self._json({"message": STUDIO.stop()})
        self._json({"error": "not found"}, 404)


PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Night Shift Studio</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  :root { --bg:#14161b; --panel:#1d2028; --line:#2c313c; --text:#e8eaf0; --dim:#9aa3b2;
          --done:#3fb98a; --work:#4f9dfb; --wait:#6b7385; --trouble:#f0a03c; --off:#4a4f5c; --skip:#8b6fd6; }
  * { box-sizing:border-box; }
  body { margin:0; font:14px/1.45 system-ui,Segoe UI,Arial,sans-serif; background:var(--bg); color:var(--text); }
  header { display:flex; align-items:center; gap:12px; padding:12px 20px; background:#181b22; border-bottom:1px solid var(--line); flex-wrap:wrap; position:sticky; top:0; z-index:5; }
  header h1 { font-size:16px; margin:0; letter-spacing:.02em; display:flex; align-items:center; gap:8px; }
  header h1::before { content:""; width:10px; height:10px; border-radius:50%; background:var(--done); box-shadow:0 0 0 3px rgba(63,185,138,.18); }
  button.quiet { background:transparent; }
  header .spacer { flex:1; }
  .closed { margin:40px auto; max-width:420px; text-align:center; color:var(--dim); font-size:16px; }
  .muted { color:var(--dim); }
  button { font:inherit; color:var(--text); background:var(--panel); border:1px solid var(--line); border-radius:6px; padding:7px 14px; cursor:pointer; }
  button:hover:not(:disabled) { border-color:var(--work); }
  button:disabled { opacity:.4; cursor:default; }
  .pill { display:inline-block; padding:2px 9px; border-radius:99px; font-size:12px; font-weight:600; background:var(--wait); color:#fff; }
  .pill.DONE { background:var(--done); } .pill.WORKING { background:var(--work); } .pill.TROUBLE { background:var(--trouble); }
  .pill.OFF { background:var(--off); } .pill.SKIPPED { background:var(--skip); } .pill.WAITING { background:var(--wait); }
  .pill.STOPPED { background:var(--off); }
  .banner { margin:10px 20px 0; padding:8px 12px; border-radius:6px; background:var(--panel); border:1px solid var(--line); display:none; }
  main { display:grid; grid-template-columns: 340px 1fr; gap:16px; padding:16px 20px; }
  @media (max-width: 1000px) { main { grid-template-columns: 1fr; } }
  section { background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:14px 16px; }
  section h2 { font-size:14px; text-transform:uppercase; letter-spacing:.06em; color:var(--dim); margin:0 0 10px; }
  .bar { height:8px; background:#11131a; border-radius:99px; overflow:hidden; border:1px solid var(--line); }
  .bar > span { display:block; height:100%; background:var(--done); }
  .phase { margin:10px 0; }
  .phase .row { display:flex; justify-content:space-between; gap:8px; }
  .phase.current { color:var(--text); } .phase.current .bar > span { background:var(--work); }
  .phase small { color:var(--dim); }
  .team { display:grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap:12px; }
  .card { background:var(--bg); border:1px solid var(--line); border-radius:8px; padding:12px; display:flex; flex-direction:column; gap:6px; }
  .card.off { opacity:.55; }
  .card .head { display:flex; justify-content:space-between; align-items:center; gap:8px; }
  .card .title { font-weight:600; }
  .card p { margin:0; }
  .card .small { font-size:12px; color:var(--dim); }
  .card .now { font-size:12px; background:#11131a; border-radius:6px; padding:6px 8px; word-break:break-word; min-height:30px; }
  .switch { display:flex; align-items:center; gap:6px; font-size:12px; color:var(--dim); cursor:pointer; user-select:none; }
  .switch input { width:34px; height:18px; accent-color:var(--done); cursor:pointer; }
  details summary { cursor:pointer; color:var(--dim); font-size:12px; }
  pre { white-space:pre-wrap; word-break:break-word; font:12px/1.45 Consolas,monospace; background:#0f1115; border:1px solid var(--line); border-radius:6px; padding:8px; max-height:320px; overflow:auto; margin:6px 0 0; }
  .toolbar { display:flex; gap:10px; align-items:center; margin-bottom:8px; flex-wrap:wrap; }
  select { font:inherit; color:var(--text); background:var(--bg); border:1px solid var(--line); border-radius:6px; padding:5px 8px; }
  table { width:100%; border-collapse:collapse; font-size:13px; }
  td, th { text-align:left; padding:6px 8px; border-bottom:1px solid var(--line); }
  th { color:var(--dim); font-weight:600; }
  a { color:var(--work); }
  .span2 { grid-column: 1 / -1; }
  @media (min-width: 1001px) { .wide { grid-column: 1 / -1; } }
</style>
</head>
<body>
<header>
  <h1>Night Shift Studio</h1>
  <span id="studioPill" class="pill">...</span>
  <button id="startBtn">Start a night shift</button>
  <button id="stopBtn">Stop</button>
  <button id="quitBtn" class="quiet">Quit</button>
  <span class="spacer"></span>
  <span class="muted" id="version"></span>
  <span class="muted" id="runName"></span>
</header>
<div id="banner" class="banner"></div>

<main>
  <section>
    <h2>Whole project</h2>
    <div id="macroTotal"></div>
    <div class="bar" style="margin:8px 0 14px"><span id="macroBar" style="width:0%"></span></div>
    <div id="phases"></div>
  </section>

  <section>
    <h2>The team, in run order</h2>
    <div id="team" class="team"></div>
  </section>

  <section class="wide">
    <h2>Activity</h2>
    <div class="toolbar">
      <label class="muted" for="filter">Show</label>
      <select id="filter"></select>
      <span class="muted" id="logInfo"></span>
    </div>
    <pre id="activity"></pre>
    <details style="margin-top:10px"><summary>Raw studio console (for errors)</summary><pre id="console"></pre></details>
  </section>

  <section class="wide">
    <h2>Recent runs</h2>
    <table>
      <thead><tr><th>Run</th><th>Boss verdict</th><th>State</th><th>Pull request</th></tr></thead>
      <tbody id="runs"></tbody>
    </table>
  </section>
</main>

<script>
let state = null;
let filterValue = "all";
const $ = (id) => document.getElementById(id);

function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined && text !== null) node.textContent = text;
  return node;
}

function showBanner(message) {
  const b = $("banner");
  b.textContent = message;
  b.style.display = message ? "block" : "none";
}

async function post(path, body) {
  const r = await fetch(path, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body || {})});
  const data = await r.json();
  showBanner(data.message || data.error || "");
  poll();
}

async function poll() {
  try {
    const r = await fetch("/api/state", {cache: "no-store"});
    state = await r.json();
    render();
  } catch (e) {
    showBanner("Lost connection to the dashboard. Keep its window open.");
  }
}

function render() {
  const s = state;
  $("version").textContent = "Project version " + s.version;
  $("runName").textContent = s.run ? "Latest run " + s.run : "No runs yet";
  const pill = $("studioPill");
  pill.textContent = s.studio.running ? "Running" : "Stopped";
  pill.className = "pill " + (s.studio.running ? "WORKING" : "OFF");
  $("startBtn").disabled = s.studio.running;
  $("stopBtn").disabled = !s.studio.running;

  // macro
  const m = s.macro;
  if (m.error) {
    $("macroTotal").textContent = m.error;
  } else {
    const pct = m.total ? Math.round(100 * m.done / m.total) : 0;
    $("macroTotal").textContent = m.done + " of " + m.total + " roadmap items done (" + pct + "%)";
    $("macroBar").style.width = pct + "%";
  }
  const phases = $("phases");
  phases.replaceChildren();
  for (const p of (m.phases || [])) {
    const wrap = el("div", "phase" + (p.state === "next" ? " current" : ""));
    const row = el("div", "row");
    row.append(el("span", "", p.title), el("small", "", p.done + "/" + p.total));
    const bar = el("div", "bar");
    const fill = el("span");
    fill.style.width = (p.total ? Math.round(100 * p.done / p.total) : 0) + "%";
    bar.append(fill);
    wrap.append(row, bar, el("small", "", p.state + (p.state === "next" ? " (in progress)" : "")));
    if (p.open && p.open.length) wrap.append(el("small", "", "Next up: " + p.open.join("; ")));
    phases.append(wrap);
  }

  // team
  const team = $("team");
  team.replaceChildren();
  for (const r of s.roles) {
    const card = el("div", "card" + (r.enabled ? "" : " off"));
    const head = el("div", "head");
    const label = el("label", "switch");
    const box = el("input");
    box.type = "checkbox";
    box.checked = r.enabled;
    box.addEventListener("change", () => post("/api/toggle", {role: r.key, enabled: box.checked}));
    label.append(box, el("span", "", r.enabled ? "On" : "Off"));
    head.append(el("span", "title", r.title), el("span", "pill " + r.status, r.status));
    card.append(head, label);
    card.append(el("p", "", r.what));
    card.append(el("div", "small", "Gets from: " + r.gets));
    if (r.waiting_for) card.append(el("div", "small", "Waiting for: the " + r.waiting_for + " to finish"));
    card.append(el("div", "small", "Model order: " + r.chain.join("  →  ")));
    card.append(el("div", "now", r.last_line ? "Latest: " + r.last_line : "Nothing from this role yet."));
    if (r.has_output) {
      const d = el("details");
      const sum = el("summary", "", "Show output (" + r.file + ")");
      const pre = el("pre", "", "Loading...");
      let loaded = false;
      d.append(sum, pre);
      d.addEventListener("toggle", async () => {
        if (!d.open || loaded) return;
        loaded = true;
        const res = await fetch("/api/output?run=" + encodeURIComponent(s.run) + "&file=" + encodeURIComponent(r.file), {cache: "no-store"});
        pre.textContent = res.ok ? await res.text() : "Could not load this output.";
      });
      card.append(d);
    }
    team.append(card);
  }

  // filter and activity
  const f = $("filter");
  if (f.options.length === 0) {
    f.append(new Option("Everyone", "all"));
    for (const r of s.roles) f.append(new Option(r.title, r.key));
    f.value = filterValue;
  }
  filterValue = f.value;
  const lines = s.log.filter((line) => filterValue === "all" || line.includes("] " + filterValue + ":"));
  $("activity").textContent = lines.length ? lines.join("\n") : "Nothing yet. Start a night shift to see the steps here.";
  $("logInfo").textContent = lines.length + " lines";
  $("console").textContent = s.studio.console.join("\n");

  // runs
  const body = $("runs");
  body.replaceChildren();
  for (const run of s.runs) {
    const tr = el("tr");
    const pr = el("td");
    if (run.pr) {
      const a = el("a", "", run.pr.replace("https://github.com/", ""));
      a.href = run.pr; a.target = "_blank"; a.rel = "noopener";
      pr.append(a);
    } else {
      pr.textContent = "none";
    }
    tr.append(el("td", "", run.name), el("td", "", run.verdict || "not reviewed"), el("td", "", run.finished ? "finished" : "stopped early"), pr);
    body.append(tr);
  }
}

$("startBtn").addEventListener("click", () => post("/api/start"));
$("stopBtn").addEventListener("click", () => post("/api/stop"));
$("quitBtn").addEventListener("click", async () => {
  if (!confirm("Quit the dashboard? A night shift that is running will be stopped.")) return;
  try { await fetch("/api/quit", {method: "POST"}); } catch (e) {}
  document.body.replaceChildren(el("div", "closed", "The dashboard is closed. You can close this window."));
});
$("filter").addEventListener("change", () => { filterValue = $("filter").value; render(); });
poll();
setInterval(poll, 2000);
</script>
</body>
</html>
"""


def watch_page():
    """Stop the dashboard once the window has been closed, but never while a night shift is running.
    Writes a heartbeat to the log every 10 seconds, so a process that is killed leaves a trace of when it died."""
    started = time.time()
    last_beat = 0.0
    while True:
        time.sleep(5)
        if time.time() - last_beat >= 10:
            last_beat = time.time()
            seen = "never" if LAST_SEEN is None else f"{int(time.time() - LAST_SEEN)}s ago"
            say(f"heartbeat: page last seen {seen}; night shift running: {STUDIO.running()}")
        if STUDIO.running():
            continue
        if LAST_SEEN is None:
            if time.time() - started > 60:
                say("The dashboard page never connected. Stopping the dashboard.")
                shutdown_dashboard()
                return
        elif time.time() - LAST_SEEN > PAGE_GONE_SECONDS:
            say("The dashboard window was closed. Stopping the dashboard.")
            shutdown_dashboard()
            return


def main():
    import atexit
    atexit.register(_on_exit, "atexit (normal interpreter exit)")
    global SERVER
    try:
        SERVER = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        say(f"Port {PORT} is already in use. Close the other Night Shift dashboard and try again.")
        return
    url = f"http://127.0.0.1:{PORT}/"
    say(f"Night Shift dashboard running at {url}")

    browser = find_app_browser()
    say(f"App window browser: {browser or 'not found'}")
    if browser:
        # a separate profile folder keeps this a new window, not a tab in an open browser
        profile = STUDIO_DIR / "dashboard_profile"
        subprocess.Popen([browser, f"--app={url}", "--window-size=1280,860",
                          f"--user-data-dir={profile}", "--no-first-run"])
    else:
        say("Chrome and Edge not found. Opening the dashboard in your default browser.")
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    threading.Thread(target=watch_page, daemon=True).start()

    try:
        SERVER.serve_forever()
        say("Server loop ended normally.")
    except KeyboardInterrupt:
        say("Stopped with Ctrl+C.")
    finally:
        if STUDIO.running():
            STUDIO.stop()
        say("Dashboard stopped.")


if __name__ == "__main__":
    try:
        main()
    except BaseException:
        # With no console (pythonw) a crash would be silent: write it to the log instead.
        import traceback
        say("The dashboard crashed:\n" + traceback.format_exc())
        raise
