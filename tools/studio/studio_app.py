"""Night Shift Studio: a window for running the studio and watching it work.

Run it with the project's venv, from the repo folder:
    python tools\\studio\\studio_app.py

The window starts nightshift_studio.py as a separate process and reads its log, so the studio
itself does not change. It shows the four roles and which provider is working on each, the
current task, progress, recent runs, and the activity log.
"""
import os
import queue
import re
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
STUDIO_SCRIPT = Path(__file__).resolve().parent / "nightshift_studio.py"
RUNS_DIR = Path(os.getenv("STUDIO_RUNS_DIR", PROJECT_ROOT.parent / "studio_runs"))
ROLES = ["manager", "designer", "programmer", "reviewer"]
ROLE_LABELS = {
    "manager": "Manager (COO)",
    "designer": "Designer",
    "programmer": "Programmer",
    "reviewer": "Reviewer",
}

# Patterns for lines the studio prints (see nightshift_studio.py, function run_stage and main).
TRYING_RE = re.compile(r"\] (\w+): trying (\w+) \(")
DONE_RE = re.compile(r"\] (\w+): done via (\w+)")
FAILED_RE = re.compile(r"\] (\w+): (\w+) failed")
RUN_RE = re.compile(r"Run folder: (.+?)\s*$")
PR_RE = re.compile(r"https://github\.com/\S+/pull/\d+")
COMPLETE_TEXT = "SHIFT COMPLETE"


def parse_line(line):
    """Turn one studio log line into an event tuple, or None if it is not one we track."""
    match = TRYING_RE.search(line)
    if match:
        return ("trying", match.group(1), match.group(2))
    match = DONE_RE.search(line)
    if match:
        return ("done", match.group(1), match.group(2))
    match = FAILED_RE.search(line)
    if match:
        return ("failed", match.group(1), match.group(2))
    match = RUN_RE.search(line)
    if match:
        return ("run_dir", match.group(1))
    match = PR_RE.search(line)
    if match:
        return ("pr", match.group(0))
    if COMPLETE_TEXT in line:
        return ("complete",)
    return None


def project_version():
    try:
        text = (PROJECT_ROOT / "project.godot").read_text(encoding="utf-8")
        match = re.search(r'config/version="([^"]+)"', text)
        return match.group(1) if match else "?"
    except OSError:
        return "?"


def load_history(limit=15):
    """Return recent run folders, newest first, as dicts with the verdict and any PR link."""
    if not RUNS_DIR.exists():
        return []
    rows = []
    for folder in sorted(RUNS_DIR.iterdir(), reverse=True):
        if not folder.is_dir():
            continue
        review = folder / "04_review.md"
        brief = folder / "01_brief.md"
        verdict = "in progress or stopped"
        if review.exists():
            first = next((ln.strip() for ln in review.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()), "")
            verdict = first[:80] or "review written"
        task = ""
        if brief.exists():
            task = next((ln.strip() for ln in brief.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()), "")[:90]
        pr = ""
        result = folder / "studio_app_result.txt"
        if result.exists():
            for line in result.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.startswith("pr: "):
                    pr = line[4:].strip()
        rows.append({"folder": folder, "verdict": verdict, "task": task, "pr": pr})
        if len(rows) >= limit:
            break
    return rows


# ---------------------------------------------------------------------------
# The window
# ---------------------------------------------------------------------------
def build_window():
    import tkinter as tk
    from tkinter import ttk, scrolledtext

    BG, PANEL, TEXT, MUTED = "#1b1d23", "#262932", "#e6e6e6", "#8a8f9c"
    ACCENT, GOOD, BAD, WARN = "#5ac8fa", "#5fd38d", "#ff6b6b", "#f5c451"
    STATE_COLORS = {"waiting": MUTED, "running": ACCENT, "retrying": WARN, "done": GOOD, "failed": BAD}
    STATE_TEXT = {"waiting": "Waiting", "running": "Working", "retrying": "Switching provider", "done": "Done", "failed": "Failed"}

    class StudioApp:
        def __init__(self, root):
            self.root = root
            self.proc = None
            self.events = queue.Queue()
            self.running = False
            self.started_at = None
            self.run_dir = None
            self.pr_urls = []
            self.history_rows = []
            self.task_shown = False
            self.stage = {r: {"state": "waiting", "provider": ""} for r in ROLES}

            root.title("Night Shift Studio")
            root.configure(bg=BG)
            root.geometry("1120x740")
            root.minsize(920, 620)
            self._style(ttk)
            self._build(tk, ttk, scrolledtext)
            self._refresh_history()
            self.root.after(200, self._poll)
            self.root.after(1000, self._tick)

        # ----- layout -----
        def _style(self, ttk):
            style = ttk.Style()
            style.theme_use("clam")
            style.configure("Studio.Horizontal.TProgressbar", background=ACCENT, troughcolor=PANEL, bordercolor=PANEL, lightcolor=ACCENT, darkcolor=ACCENT)
            style.configure("Studio.TButton", background=PANEL, foreground=TEXT, padding=(12, 6), borderwidth=0)
            style.map("Studio.TButton", background=[("active", "#333745"), ("disabled", "#20222a")], foreground=[("disabled", MUTED)])

        def _build(self, tk, ttk, scrolledtext):
            # Header
            header = tk.Frame(self.root, bg=BG)
            header.pack(fill="x", padx=18, pady=(14, 6))
            tk.Label(header, text="Night Shift Studio", bg=BG, fg=TEXT, font=("Segoe UI", 18, "bold")).pack(side="left")
            tk.Label(header, text=f"Game version {project_version()}", bg=BG, fg=MUTED, font=("Segoe UI", 10)).pack(side="left", padx=12, pady=(6, 0))
            self.status_var = tk.StringVar(value="Idle")
            tk.Label(header, textvariable=self.status_var, bg=BG, fg=ACCENT, font=("Segoe UI", 10, "bold")).pack(side="right", padx=(12, 0))
            self.start_btn = ttk.Button(header, text="Start night shift", style="Studio.TButton", command=self.start)
            self.start_btn.pack(side="right", padx=4)
            self.stop_btn = ttk.Button(header, text="Stop", style="Studio.TButton", command=self.stop, state="disabled")
            self.stop_btn.pack(side="right", padx=4)
            ttk.Button(header, text="Open runs folder", style="Studio.TButton", command=self.open_runs).pack(side="right", padx=4)

            body = tk.Frame(self.root, bg=BG)
            body.pack(fill="both", expand=True, padx=18)
            body.columnconfigure(0, weight=3, uniform="col")
            body.columnconfigure(1, weight=2, uniform="col")
            body.rowconfigure(1, weight=1)

            # Current work (left, top)
            work = tk.Frame(body, bg=PANEL, padx=16, pady=14)
            work.grid(row=0, column=0, sticky="nsew", padx=(0, 9), pady=(0, 10))
            tk.Label(work, text="Current AI tasks", bg=PANEL, fg=TEXT, font=("Segoe UI", 12, "bold")).pack(anchor="w")
            self.task_var = tk.StringVar(value="No task yet. Start the night shift to begin.")
            tk.Label(work, textvariable=self.task_var, bg=PANEL, fg=MUTED, font=("Segoe UI", 10), wraplength=600, justify="left").pack(anchor="w", pady=(6, 10))
            self.progress = ttk.Progressbar(work, style="Studio.Horizontal.TProgressbar", maximum=len(ROLES), value=0)
            self.progress.pack(fill="x")
            self.progress_var = tk.StringVar(value="0 of 4 stages done")
            tk.Label(work, textvariable=self.progress_var, bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=(4, 12))

            self.role_widgets = {}
            for role in ROLES:
                row = tk.Frame(work, bg=PANEL)
                row.pack(fill="x", pady=4)
                dot = tk.Label(row, text="●", bg=PANEL, fg=MUTED, font=("Segoe UI", 14))
                dot.pack(side="left")
                tk.Label(row, text=ROLE_LABELS[role], bg=PANEL, fg=TEXT, font=("Segoe UI", 11), width=16, anchor="w").pack(side="left", padx=(6, 0))
                state_var = tk.StringVar(value="Waiting")
                tk.Label(row, textvariable=state_var, bg=PANEL, fg=MUTED, font=("Segoe UI", 10), width=18, anchor="w").pack(side="left")
                provider_var = tk.StringVar(value="")
                tk.Label(row, textvariable=provider_var, bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(side="left", padx=(6, 0))
                self.role_widgets[role] = (dot, state_var, provider_var)

            self.elapsed_var = tk.StringVar(value="")
            tk.Label(work, textvariable=self.elapsed_var, bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=(12, 0))

            # Recent accomplishments (right)
            recent = tk.Frame(body, bg=PANEL, padx=16, pady=14)
            recent.grid(row=0, column=1, rowspan=2, sticky="nsew", padx=(9, 0), pady=(0, 10))
            tk.Label(recent, text="Recent accomplishments", bg=PANEL, fg=TEXT, font=("Segoe UI", 12, "bold")).pack(anchor="w")
            tk.Label(recent, text="Double-click a run to open its pull request, or its folder.", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=(2, 8))
            self.history = tk.Listbox(recent, bg="#1f2128", fg=TEXT, selectbackground="#333745", selectforeground=TEXT,
                                      highlightthickness=0, borderwidth=0, font=("Segoe UI", 10), activestyle="none")
            self.history.pack(fill="both", expand=True)
            self.history.bind("<Double-Button-1>", self._open_history_item)

            # Activity log (left, bottom)
            log_frame = tk.Frame(body, bg=PANEL, padx=12, pady=10)
            log_frame.grid(row=1, column=0, sticky="nsew", padx=(0, 9))
            tk.Label(log_frame, text="Activity log", bg=PANEL, fg=TEXT, font=("Segoe UI", 11, "bold")).pack(anchor="w")
            self.log = scrolledtext.ScrolledText(log_frame, bg="#101216", fg="#c9d1d9", insertbackground=TEXT,
                                                 font=("Consolas", 9), wrap="word", borderwidth=0, height=12)
            self.log.pack(fill="both", expand=True, pady=(6, 0))
            self.log.configure(state="disabled")

            # Footer
            self.footer_var = tk.StringVar(value="The studio never merges. Every change arrives as a draft PR for your review.")
            tk.Label(self.root, textvariable=self.footer_var, bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", padx=18, pady=(4, 10))

        # ----- running the studio -----
        def start(self):
            if self.running:
                return
            if not STUDIO_SCRIPT.exists():
                self._log_line(f"Cannot start: {STUDIO_SCRIPT} is missing.")
                return
            for role in ROLES:
                self._set_stage(role, "waiting", "")
            self.run_dir = None
            self.pr_urls = []
            self.task_shown = False
            self.task_var.set("Starting the studio...")
            self.progress.configure(value=0)
            self.progress_var.set("0 of 4 stages done")
            self.started_at = time.time()
            self.running = True
            self.start_btn.configure(state="disabled")
            self.stop_btn.configure(state="normal")
            self.status_var.set("Running")
            self._log_line(f"Starting {STUDIO_SCRIPT.name} at {datetime.now().strftime('%H:%M:%S')}")

            env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
            self.proc = subprocess.Popen(
                [sys.executable, "-u", str(STUDIO_SCRIPT)], cwd=str(PROJECT_ROOT), env=env,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", bufsize=1,
            )
            threading.Thread(target=self._read_output, daemon=True).start()

        def _read_output(self):
            for line in self.proc.stdout:
                self.events.put(("line", line.rstrip("\n")))
            self.events.put(("end", self.proc.wait()))

        def stop(self):
            if self.proc and self.running:
                self._log_line("Stopping the studio...")
                self.proc.terminate()

        # ----- handling events from the studio -----
        def _poll(self):
            try:
                while True:
                    kind, *payload = self.events.get_nowait()
                    if kind == "line":
                        self._handle_line(payload[0])
                    elif kind == "end":
                        self._finish(payload[0])
            except queue.Empty:
                pass
            self.root.after(200, self._poll)

        def _handle_line(self, line):
            self._log_line(line)
            event = parse_line(line)
            if not event:
                return
            kind = event[0]
            if kind == "trying":
                _, role, provider = event
                self._set_stage(role, "running", provider)
            elif kind == "done":
                _, role, provider = event
                self._set_stage(role, "done", provider)
                self._update_progress()
                if role == "manager":
                    self._show_task()
            elif kind == "failed":
                _, role, provider = event
                self._set_stage(role, "retrying", provider)
            elif kind == "run_dir":
                self.run_dir = Path(event[1])
            elif kind == "pr":
                if event[1] not in self.pr_urls:
                    self.pr_urls.append(event[1])
                    self._log_line(f"Pull request: {event[1]}")
            elif kind == "complete":
                self.footer_var.set("Shift complete. Review the new draft PR on GitHub.")

        def _finish(self, code):
            self.running = False
            self.proc = None
            self.start_btn.configure(state="normal")
            self.stop_btn.configure(state="disabled")
            outcome = "Finished" if code == 0 else f"Stopped (exit code {code})"
            self.status_var.set(outcome)
            self._log_line(f"{outcome}.")
            if self.run_dir and self.run_dir.exists():
                lines = [f"status: {outcome}"] + [f"pr: {url}" for url in self.pr_urls]
                (self.run_dir / "studio_app_result.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
            self._refresh_history()

        def _set_stage(self, role, state, provider):
            self.stage[role] = {"state": state, "provider": provider}
            dot, state_var, provider_var = self.role_widgets[role]
            dot.configure(fg=STATE_COLORS[state])
            state_var.set(STATE_TEXT[state])
            provider_var.set(provider)

        def _update_progress(self):
            done = sum(1 for r in ROLES if self.stage[r]["state"] == "done")
            self.progress.configure(value=done)
            self.progress_var.set(f"{done} of {len(ROLES)} stages done")

        def _show_task(self):
            if self.task_shown or not self.run_dir:
                return
            brief = self.run_dir / "01_brief.md"
            if brief.exists():
                text = brief.read_text(encoding="utf-8", errors="replace").strip()
                first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
                self.task_var.set(first[:300] or "Brief written.")
                self.task_shown = True

        def _tick(self):
            if self.running and self.started_at:
                minutes, seconds = divmod(int(time.time() - self.started_at), 60)
                self.elapsed_var.set(f"Elapsed {minutes:02d}:{seconds:02d}")
                self._show_task()
            else:
                self.elapsed_var.set("")
            self.root.after(1000, self._tick)

        # ----- helpers -----
        def _log_line(self, text):
            stamp = datetime.now().strftime("%H:%M:%S")
            self.log.configure(state="normal")
            self.log.insert("end", f"[{stamp}] {text}\n")
            self.log.see("end")
            self.log.configure(state="disabled")

        def _refresh_history(self):
            self.history_rows = load_history()
            self.history.delete(0, "end")
            for row in self.history_rows:
                label = f"{row['folder'].name}  {row['verdict']}"
                if row["task"]:
                    label += f"\n      {row['task']}"
                self.history.insert("end", label)

        def _open_history_item(self, _event):
            selection = self.history.curselection()
            if not selection:
                return
            row = self.history_rows[selection[0]]
            if row["pr"]:
                webbrowser.open(row["pr"])
            else:
                os.startfile(row["folder"])

        def open_runs(self):
            RUNS_DIR.mkdir(parents=True, exist_ok=True)
            os.startfile(RUNS_DIR)

    return StudioApp


def main():
    import tkinter as tk
    root = tk.Tk()
    build_window()(root)
    root.mainloop()


if __name__ == "__main__":
    main()
