"""Run the project's Godot test suites on this PC, on a scratch copy with the programmer's change applied.

Used by the studio (after each build round, or once before the review) and by the dashboard (to check the Godot path).
The suite list and the pass rule are read from .github/workflows/tests.yml, so local runs match CI:
a suite passes when its log has "<Name> checks: N, failures: 0" and no "SCRIPT ERROR" or "Parse Error".
Standard library only.
"""
import re
import shutil
import subprocess
import time
from pathlib import Path

SUITE_LINE = re.compile(r"^\s*(test_[A-Za-z0-9_]+)\|(.+?)\s*\"?\s*$")
SUMMARY = re.compile(r"checks: (\d+), failures: (\d+)")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def list_suites(project_root):
    """[(file, name)] in CI order, from the workflow's SUITES block."""
    workflow = Path(project_root) / ".github" / "workflows" / "tests.yml"
    try:
        text = workflow.read_text(encoding="utf-8")
    except OSError:
        return []
    block = text.split('SUITES="', 1)[-1].split("bad=0", 1)[0] if 'SUITES="' in text else ""
    suites = []
    for line in block.splitlines():
        match = SUITE_LINE.match(line.replace('SUITES="', ""))
        if match:
            suites.append((match.group(1), match.group(2).strip().rstrip('"')))
    return suites


def godot_version(godot):
    """The version Godot prints, or raise with a plain reason."""
    path = Path(godot or "")
    if not godot or not path.is_file():
        raise ValueError("No Godot program at that path.")
    out = subprocess.run([str(path), "--version"], capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW)
    text = (out.stdout or out.stderr or "").strip()
    if not text:
        raise ValueError("Godot printed nothing. On Windows pick the file whose name ends in _console.exe.")
    return text.splitlines()[-1]


def _git(root, *args, timeout=300):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=timeout,
                          creationflags=NO_WINDOW)


def prepare_scratch(project_root, scratch):
    """A clean copy of the project at its current commit. Uses a git worktree (fast, keeps Godot's import cache);
    falls back to a plain copy without .git."""
    project_root, scratch = Path(project_root), Path(scratch)
    head = _git(project_root, "rev-parse", "HEAD").stdout.strip()
    if head and (scratch / ".git").exists():
        if _git(scratch, "checkout", "--detach", "-f", head).returncode == 0:
            _git(scratch, "clean", "-fdx", "-e", ".godot")
            return "worktree"
    if head and shutil.which("git"):
        if scratch.exists():
            shutil.rmtree(scratch, ignore_errors=True)
        _git(project_root, "worktree", "prune")
        if _git(project_root, "worktree", "add", "--detach", str(scratch), head).returncode == 0:
            return "worktree"
    if scratch.exists():
        shutil.rmtree(scratch, ignore_errors=True)
    shutil.copytree(project_root, scratch, ignore=shutil.ignore_patterns(".git", ".godot", "__pycache__"))
    return "copy"


def apply_blocks(scratch, blocks, safe_target):
    """Write the programmer's FILE blocks into the scratch copy. Returns the paths written."""
    written = []
    for rel, body in blocks:
        target = safe_target(rel)
        if target is None:
            continue
        path = Path(scratch) / target
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body.lstrip("\n"), encoding="utf-8")
        written.append(target)
    return written


def _run(godot, scratch, args, timeout, log_path):
    started = time.time()
    try:
        out = subprocess.run([str(godot), "--headless", "--path", str(scratch), *args], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=timeout, creationflags=NO_WINDOW)
        text, timed_out = (out.stdout or "") + (out.stderr or ""), False
    except subprocess.TimeoutExpired as exc:
        text = (exc.stdout or b"").decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        timed_out = True
    Path(log_path).write_text(text, encoding="utf-8")
    return text, timed_out, time.time() - started


def run_suites(godot, project_root, scratch, blocks, safe_target, log_dir, only=None, timeout=600,
               stop_check=None, progress=None):
    """Prepare the scratch copy, apply the change, import, run the suites. Returns a result dict."""
    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    suites = list_suites(project_root)
    if only:
        wanted = {s.strip() for s in only if s.strip()}
        suites = [s for s in suites if s[0] in wanted or s[1] in wanted]
    if not suites:
        raise RuntimeError("No test suites found in .github/workflows/tests.yml.")
    how = prepare_scratch(project_root, scratch)
    written = apply_blocks(scratch, blocks, safe_target)
    if progress:
        progress(f"importing the project ({how})")
    text, timed_out, _ = _run(godot, scratch, ["--import"], max(timeout, 900), log_dir / "import.log")
    results = []
    for index, (file, name) in enumerate(suites, start=1):
        if stop_check:
            stop_check()
        if progress:
            progress(f"suite {index} of {len(suites)}: {name}")
        log, timed_out, seconds = _run(godot, scratch, ["--script", f"res://tools/{file}.gd"], timeout, log_dir / f"{file}.log")
        summaries = SUMMARY.findall(log)
        checks, failures = (int(summaries[-1][0]), int(summaries[-1][1])) if summaries else (0, 0)
        script_error = bool(re.search(r"SCRIPT ERROR|Parse Error", log))
        passed = bool(re.search(re.escape(name) + r" checks: .*failures: 0", log)) and not script_error and not timed_out
        problems = list(dict.fromkeys(line.strip() for line in log.splitlines()
                                      if re.search(r"FAIL|SCRIPT ERROR|Parse Error|ERROR:", line)))[:15]
        results.append({"file": file, "name": name, "passed": passed, "checks": checks, "failures": failures,
                        "script_error": script_error, "timed_out": timed_out, "seconds": round(seconds, 1),
                        "problems": problems})
    return {"how": how, "written": written, "results": results,
            "passed": sum(r["passed"] for r in results), "failed": sum(not r["passed"] for r in results),
            "checks": sum(r["checks"] for r in results), "failures": sum(r["failures"] for r in results)}


def summarize(result):
    """Plain text for the bug checker, the archivist, the boss and the pull request."""
    lines = [f"Godot 4.7.2 headless on the user's PC, scratch {result['how']} with the change applied "
             f"({len(result['written'])} files): {result['passed']} of {len(result['results'])} suites passed, "
             f"{result['checks']:,} checks, {result['failures']} failures."]
    for r in result["results"]:
        if r["passed"]:
            continue
        why = "timed out" if r["timed_out"] else ("script error" if r["script_error"] else
              (f"{r['failures']} failures" if r["checks"] else "printed no summary"))
        lines.append(f"- FAILED {r['name']} (tools/{r['file']}.gd): {why}")
        lines += [f"    {p.strip()[:300]}" for p in r["problems"]]
    if not result["failed"]:
        lines.append("All suites passed.")
    return "\n".join(lines)
