"""Night Shift team: roles, defaults, and the setup saved by the dashboard (studio_config.json).

Shared by the studio (nightshift_studio.py) and the dashboard (studio_dashboard.py). Standard library only.
Nothing here reads or stores API keys.
"""
import copy
import json
import os
from pathlib import Path

PROVIDERS = ["anthropic", "openai", "gemini"]
PROVIDER_LABELS = {"anthropic": "Claude", "openai": "ChatGPT", "gemini": "Gemini"}

# Run order of the work. The boss picks the task first and reviews last; meetings and fix rounds slot in between.
ROLE_ORDER = ["reviewer", "manager", "visionary", "designer", "art_director", "art_polish",
              "programmer", "bug_checker", "performance", "archivist"]

ROLE_INFO = {
    "reviewer": {"title": "Boss",
                 "does": "Picks the night's task, and at the end reviews everything the team made. APPROVE or REVISE."},
    "manager": {"title": "Team Manager",
                "does": "Turns the boss's brief into a work plan: who does what, what each must hand over."},
    "visionary": {"title": "Visionary",
                  "does": "Thinks ahead with bold art and gameplay ideas, hosts the team meetings, relays what matters. Longest memory."},
    "designer": {"title": "Gameplay Designer & Balancer",
                 "does": "Refines the brief with timings, values and checks. Undecided points become questions."},
    "art_director": {"title": "Art Bot",
                     "does": "Writes the art plan: what to draw or change and the visual rules."},
    "art_polish": {"title": "Art Polish & Coherence",
                   "does": "Checks the art plan against the art direction and fixes clashes."},
    "programmer": {"title": "Programmer",
                   "does": "Writes the code. Gets the archivist's bug report and fixes it in fix rounds."},
    "bug_checker": {"title": "Bug Checker",
                    "does": "Finds real bugs in the programmer's output, with file and line."},
    "performance": {"title": "Performance Tester",
                    "does": "Judges the runtime cost of the changes."},
    "archivist": {"title": "Archivist & Antiquarian",
                  "does": "Collects the bug findings (and old open bugs) into a report for the programmer, then records the run."},
}

DEFAULT_TEAM = {
    "reviewer":     {"providers": ["anthropic", "openai", "gemini"], "reports_to": None,           "memory_runs": 5},
    "manager":      {"providers": ["gemini", "anthropic", "openai"], "reports_to": "reviewer",     "memory_runs": 3},
    "visionary":    {"providers": ["openai", "gemini", "anthropic"], "reports_to": "reviewer",     "memory_runs": 20},
    "designer":     {"providers": ["openai", "gemini", "anthropic"], "reports_to": "manager",      "memory_runs": 3},
    "art_director": {"providers": ["gemini", "openai", "anthropic"], "reports_to": "manager",      "memory_runs": 3},
    "art_polish":   {"providers": ["gemini", "anthropic", "openai"], "reports_to": "art_director", "memory_runs": 3},
    "programmer":   {"providers": ["anthropic", "openai", "gemini"], "reports_to": "manager",      "memory_runs": 3},
    "bug_checker":  {"providers": ["anthropic", "openai", "gemini"], "reports_to": "archivist",    "memory_runs": 3},
    "performance":  {"providers": ["openai", "gemini", "anthropic"], "reports_to": "archivist",    "memory_runs": 3},
    "archivist":    {"providers": ["anthropic", "gemini", "openai"], "reports_to": "reviewer",     "memory_runs": 10},
}

DEFAULT_SETTINGS = {
    "lead": "reviewer",      # who picks the task
    "report_reach": 1,       # how many levels up a finished report travels: 1 = direct supervisor only, 9 = everyone above
    "fix_rounds": 1,         # archivist -> programmer bug-fix rounds after the first build (0 to 3)
    "meetings": {
        "host": "visionary",
        "style": "round_table",   # round_table: host asks each attendee a question, they answer, host relays
                                  # check_in: host reads the work so far and relays (one call, cheaper)
        "after_planning": True,
        "after_build": True,
        "attendees": [],          # empty = every switched-on role except the host
    },
}

LIMITS = {"report_reach": (1, 9), "fix_rounds": (0, 3), "memory_runs": (0, 50)}


def _clamp(value, low, high, fallback):
    try:
        return max(low, min(high, int(value)))
    except (TypeError, ValueError):
        return fallback


def chain_up(team, key):
    """The supervisors above a role, nearest first. Stops at a loop."""
    out, current = [], team[key]["reports_to"]
    while current and current in team and current not in out and current != key:
        out.append(current)
        current = team[current]["reports_to"]
    return out


def distance(team, key):
    return len(chain_up(team, key))


def _has_loop(team, key):
    seen, current = {key}, team[key]["reports_to"]
    while current:
        if current in seen:
            return True
        seen.add(current)
        current = team.get(current, {}).get("reports_to")
    return False


def normalise(data):
    """Merge saved data over the defaults. Never raises; bad values fall back to defaults."""
    data = data if isinstance(data, dict) else {}
    saved_roles = data.get("roles", {}) if isinstance(data.get("roles"), dict) else {}
    team = {}
    for key in ROLE_ORDER:
        role = copy.deepcopy(DEFAULT_TEAM[key])
        role["enabled"] = True
        raw = saved_roles.get(key, {})
        if isinstance(raw, bool):  # older dashboards stored only on/off
            raw = {"enabled": raw}
        if isinstance(raw, dict):
            if "enabled" in raw:
                role["enabled"] = bool(raw["enabled"])
            chosen = [p for p in raw.get("providers", []) if p in PROVIDERS] if isinstance(raw.get("providers"), list) else []
            if chosen:
                ordered = []
                for p in chosen + role["providers"]:
                    if p not in ordered:
                        ordered.append(p)
                role["providers"] = ordered
            if "reports_to" in raw and (raw["reports_to"] is None or raw["reports_to"] in ROLE_ORDER) and raw["reports_to"] != key:
                role["reports_to"] = raw["reports_to"]
            role["memory_runs"] = _clamp(raw.get("memory_runs", role["memory_runs"]), *LIMITS["memory_runs"], role["memory_runs"])
        team[key] = role
    for key in ROLE_ORDER:  # break any reporting loop
        if _has_loop(team, key):
            team[key]["reports_to"] = None

    saved = data.get("settings", {}) if isinstance(data.get("settings"), dict) else {}
    settings = copy.deepcopy(DEFAULT_SETTINGS)
    if saved.get("lead") in ROLE_ORDER:
        settings["lead"] = saved["lead"]
    settings["report_reach"] = _clamp(saved.get("report_reach", 1), *LIMITS["report_reach"], 1)
    settings["fix_rounds"] = _clamp(saved.get("fix_rounds", 1), *LIMITS["fix_rounds"], 1)
    meetings = saved.get("meetings", {}) if isinstance(saved.get("meetings"), dict) else {}
    if meetings.get("host") in ROLE_ORDER:
        settings["meetings"]["host"] = meetings["host"]
    if meetings.get("style") in ("round_table", "check_in"):
        settings["meetings"]["style"] = meetings["style"]
    for flag in ("after_planning", "after_build"):
        if flag in meetings:
            settings["meetings"][flag] = bool(meetings[flag])
    if isinstance(meetings.get("attendees"), list):
        settings["meetings"]["attendees"] = [a for a in meetings["attendees"] if a in ROLE_ORDER]
    return team, settings


def validate(payload):
    """Check a setup sent by the dashboard. Returns (team, settings) or raises ValueError with a plain message."""
    if not isinstance(payload, dict):
        raise ValueError("The setup could not be read.")
    roles = payload.get("roles", {})
    for key, raw in (roles.items() if isinstance(roles, dict) else []):
        if key not in ROLE_ORDER:
            raise ValueError(f"Unknown role: {key}")
        if isinstance(raw, dict) and raw.get("reports_to") == key:
            raise ValueError(f"The {ROLE_INFO[key]['title']} cannot report to itself.")
    team = {k: {"reports_to": (roles.get(k, {}) or {}).get("reports_to", DEFAULT_TEAM[k]["reports_to"])} for k in ROLE_ORDER}
    for key in ROLE_ORDER:
        if team[key]["reports_to"] not in (None, *ROLE_ORDER):
            raise ValueError(f"The {ROLE_INFO[key]['title']} reports to an unknown role.")
        if _has_loop(team, key):
            raise ValueError(f"Reporting goes in a circle around the {ROLE_INFO[key]['title']}. Someone has to be at the top.")
    team, settings = normalise(payload)
    if not team[settings["lead"]]["enabled"]:
        raise ValueError(f"The {ROLE_INFO[settings['lead']]['title']} picks the task, so it cannot be switched off.")
    return team, settings


def load_config(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    return normalise(data)


def save_config(path, team, settings):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps({"roles": team, "settings": settings}, indent=2), encoding="utf-8")
    os.replace(tmp, path)
