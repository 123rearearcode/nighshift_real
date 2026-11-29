"""Night Shift team: roles, defaults, and the setup saved by the dashboard (studio_config.json).

Shared by the studio (nightshift_studio.py) and the dashboard (studio_dashboard.py). Standard library only.
Nothing here reads or stores API keys.
"""
import copy
import json
import os
import re
from pathlib import Path

PROVIDERS = ["anthropic", "openai", "gemini", "mistral"]
PROVIDER_LABELS = {"anthropic": "Claude", "openai": "ChatGPT", "gemini": "Gemini", "mistral": "Mistral"}
KEY_VARS = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY", "gemini": "GEMINI_API_KEY", "mistral": "MISTRAL_API_KEY"}

# Dollars per million tokens (input, output), list prices checked 29 November 2026. Editable in the dashboard.
# The Gemini output price is an estimate (only the input price was confirmed); check it on Google's pricing page.
DEFAULT_PRICES = {
    "anthropic/claude-opus-5-5": [4.0, 20.0],
    "anthropic/claude-sonnet-5-5": [2.0, 10.0],
    "openai/gpt-5.6-terra": [2.0, 12.0],
    "gemini/gemini-3.8-flash": [0.75, 3.75],
    "mistral/mistral-large-latest": [0.7, 2.1],
}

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

# Built-in instructions for each member. The dashboard can replace the goal and backstory, and add standing orders.
ROLE_PROMPTS = {
    "reviewer": {"role": "Boss",
                 "goal": "Pick the one task the team works on tonight, and at the end review everything against the brief, the roadmap and AGENTS.md.",
                 "backstory": "You are the strict boss of the studio. You follow AGENTS.md and the roadmap, never start work reserved for another agent, and judge by what is really in the files."},
    "manager": {"role": "Team Manager",
                "goal": "Turn the boss's brief into a work plan: what each team member must do and hand over, and who reports to whom.",
                "backstory": "You run how the team works as a whole. You keep everyone on the one task and make the hand-overs clear."},
    "visionary": {"role": "Visionary",
                  "goal": "Think ahead with bold, outside-the-box ideas for art and gameplay, host the team meetings, and relay what matters.",
                  "backstory": "You are the most general thinker and have the longest memory of the team. You offer ideas as options and never decide them for the team."},
    "designer": {"role": "Gameplay Designer & Balancer",
                 "goal": "Add the timings, values and checks the chosen roadmap task needs, without inventing new mechanics.",
                 "backstory": "You are a careful designer. Design choices the roadmap or the user has not decided become questions, not decisions."},
    "art_director": {"role": "Art Bot",
                     "goal": "Write the art plan for the chosen task: what to draw or change and the visual rules each piece follows.",
                     "backstory": "You are a pixel-art director who follows the project's art direction and never edits the art folder."},
    "art_polish": {"role": "Art Polish & Coherence Manager",
                   "goal": "Check the art plan against the art direction and fix any clash in style, palette or naming.",
                   "backstory": "You keep the whole game looking like one game. You judge by reading the files, not by memory."},
    "programmer": {"role": "Programmer",
                   "goal": "Implement the refined brief in Godot 4.7.2 GDScript, following the output format exactly, and fix the bugs the archivist reports.",
                   "backstory": "You are an elite engineer working in an existing project. You read the files you touch first, keep changes small, and never claim code was run."},
    "bug_checker": {"role": "Bug Checker",
                    "goal": "Find real bugs in the programmer's output and report each with its file and line.",
                    "backstory": "You are a sharp tester. You report only bugs you can point to in the code."},
    "performance": {"role": "Performance Tester",
                    "goal": "Judge the runtime cost of the programmer's output and rank the risks.",
                    "backstory": "You know Godot costs: per-frame work, allocations, node counts and scene loads. You name only costs you can see in the code."},
    "archivist": {"role": "Archivist & Antiquarian",
                  "goal": "Collect every bug finding, old and new, into a clear report for the programmer, and keep a plain record of each run.",
                  "backstory": "You keep the team's records and its bug list. You write plainly and never repeat the full code."},
}

# Model used for each provider when nothing else is set: the .env variable, then the built-in id.
PROVIDER_MODEL_DEFAULTS = {
    "anthropic": ("ANTHROPIC_MODEL", "anthropic/claude-opus-5-5"),
    "openai": ("OPENAI_MODEL", "openai/gpt-5.6-terra"),
    "gemini": ("GEMINI_MODEL", "gemini/gemini-3.8-flash"),
    "mistral": ("MISTRAL_MODEL", "mistral/mistral-large-latest"),
}
# Built-in per-member models: the programmer writes code with Sonnet, so the boss (Opus) reviews a stronger model's way.
BUILTIN_ROLE_MODELS = {"programmer": {"anthropic": ("PROGRAMMER_ANTHROPIC_MODEL", "anthropic/claude-sonnet-5-5")}}
MODEL_RE = re.compile(r"^[A-Za-z0-9._:/-]{3,100}$")
TEXT_LIMIT = 3000

DEFAULT_TEAM = {
    "reviewer":     {"providers": ["anthropic", "openai", "gemini", "mistral"], "reports_to": None,           "memory_runs": 5},
    "manager":      {"providers": ["gemini", "anthropic", "openai", "mistral"], "reports_to": "reviewer",     "memory_runs": 3},
    "visionary":    {"providers": ["openai", "gemini", "anthropic", "mistral"], "reports_to": "reviewer",     "memory_runs": 20},
    "designer":     {"providers": ["openai", "gemini", "anthropic", "mistral"], "reports_to": "manager",      "memory_runs": 3},
    "art_director": {"providers": ["gemini", "openai", "anthropic", "mistral"], "reports_to": "manager",      "memory_runs": 3},
    "art_polish":   {"providers": ["gemini", "anthropic", "openai", "mistral"], "reports_to": "art_director", "memory_runs": 3},
    "programmer":   {"providers": ["anthropic", "openai", "gemini", "mistral"], "reports_to": "manager",      "memory_runs": 3},
    "bug_checker":  {"providers": ["anthropic", "openai", "gemini", "mistral"], "reports_to": "archivist",    "memory_runs": 3},
    "performance":  {"providers": ["openai", "gemini", "anthropic", "mistral"], "reports_to": "archivist",    "memory_runs": 3},
    "archivist":    {"providers": ["anthropic", "gemini", "openai", "mistral"], "reports_to": "reviewer",     "memory_runs": 10},
}

# Where a member you create works in the night shift.
PHASES = {
    "planning": "Planning: after the art polish, before the planning meetings",
    "checks": "Checks: beside the bug checker; its findings go into the archivist's bug report",
    "review": "Review: just before the boss reviews; the boss reads its report",
}
# When a meeting can be held.
MEETING_WHEN = {
    "start": "After the boss picks the task",
    "after_planning": "After planning",
    "after_build": "After the build and fix rounds",
    "before_review": "Just before the boss reviews",
    "end": "At the end, after the boss's report",
}
MEETING_STYLES = {
    "round_table": "Round table: the host asks each attendee, they answer, the recorder writes minutes, then they reconvene",
    "check_in": "Quick check-in: the recorder (or host) reads the work so far and writes the minutes (one call)",
}
CUSTOM_RE = re.compile(r"^custom_[a-z0-9_]{1,30}$")
MAX_CUSTOM, MAX_MEETINGS = 12, 8

DEFAULT_MEETINGS = [
    {"name": "Planning meeting", "when": "after_planning", "host": "visionary", "recorder": "archivist",
     "attendees": [], "style": "round_table", "reconvene": 1, "agenda": "", "enabled": True},
    {"name": "Build review", "when": "after_build", "host": "visionary", "recorder": "archivist",
     "attendees": [], "style": "round_table", "reconvene": 1, "agenda": "", "enabled": True},
]

DEFAULT_SETTINGS = {
    "lead": "reviewer",      # who picks the task
    "report_reach": 1,       # how many levels up a finished report travels: 1 = direct supervisor only, 9 = everyone above
    "fix_rounds": 1,         # archivist -> programmer bug-fix rounds after the first build (0 to 3)
    "meetings": DEFAULT_MEETINGS,
    "models": {"anthropic": "", "openai": "", "gemini": "", "mistral": ""},  # blank = the .env setting, then the built-in id
    "prices": {},             # model id -> [input $, output $] per million tokens; missing = DEFAULT_PRICES
    "run_budget_usd": 0.0,    # stop a night shift once it has spent this much (0 = no limit)
    "run_budget_tokens": 0,   # stop a night shift after this many tokens (0 = no limit)
    "retries": 2,             # tries per provider before the next provider takes over
    "retry_delay": 20,        # seconds between tries
    "open_pr": True,          # apply the change and open a draft PR; off = keep the change in the run folder only
    "handoff_chars": 40000,   # how much of HANDOFF.md every member reads
    "answer_words": 120,      # longest meeting answer
    "relay_bullets": 10,      # most conclusions per member in the minutes
    "refresh_seconds": 2,     # how often the dashboard refreshes
    "godot_path": "",         # Godot 4.7.2 on this PC (on Windows the *_console.exe); empty = no local tests
    "godot_when": "every_round",  # every_round: after each build and fix round; final: once before the review; off
    "godot_suites": "",       # comma-separated suite files or names to run; empty = all of CI's required suites
    "godot_timeout": 600,     # seconds per suite before it counts as failed (CI uses 600)
}
GODOT_WHEN = {
    "every_round": "After every build and fix round (failures go into the archivist's bug report)",
    "final": "Once, on the final code, before the boss reviews",
    "off": "Off",
}

LIMITS = {"report_reach": (1, 9), "fix_rounds": (0, 3), "memory_runs": (0, 50), "retries": (1, 5),
          "retry_delay": (0, 300), "handoff_chars": (2000, 200000), "answer_words": (30, 500),
          "relay_bullets": (3, 30), "refresh_seconds": (1, 30), "reconvene": (0, 2), "godot_timeout": (60, 1800)}
NUMBER_SETTINGS = ("retries", "retry_delay", "handoff_chars", "answer_words", "relay_bullets", "refresh_seconds",
                   "godot_timeout")


def clean_model(value, provider):
    """A model id for this provider, or "" for 'use the default'. Raises ValueError for a wrong one."""
    value = (value or "").strip()
    if not value:
        return ""
    if not MODEL_RE.match(value) or not value.startswith(provider + "/"):
        raise ValueError(f"'{value}' is not a {PROVIDER_LABELS[provider]} model id. It must start with '{provider}/', "
                         f"for example {PROVIDER_MODEL_DEFAULTS[provider][1]}.")
    return value


def resolve_model(team, settings, role, provider, env):
    """The model a member uses for a provider: its own setting, its built-in one, the team setting, .env, built-in."""
    own = team[role].get("models", {}).get(provider, "")
    if own:
        return own
    if provider in BUILTIN_ROLE_MODELS.get(role, {}):
        var, default = BUILTIN_ROLE_MODELS[role][provider]
        return env.get(var) or default
    if settings["models"].get(provider):
        return settings["models"][provider]
    var, default = PROVIDER_MODEL_DEFAULTS[provider]
    return env.get(var) or default


def role_prompt(team, role):
    """The member's role name, goal and backstory, with the dashboard's edits and standing orders."""
    base = ROLE_PROMPTS.get(role, {"role": team[role]["title"],
                                   "goal": team[role].get("task") or "Do your part of tonight's task.",
                                   "backstory": f"You are the team's {team[role]['title']}. {team[role].get('does', '')}".strip()})
    goal = team[role].get("goal") or base["goal"]
    backstory = team[role].get("backstory") or base["backstory"]
    if team[role].get("orders"):
        backstory += "\n\nStanding orders from the user: " + team[role]["orders"]
    return {"role": team[role].get("role_name") or base["role"], "goal": goal, "backstory": backstory}


def _clamp(value, low, high, fallback):
    try:
        return max(low, min(high, int(value)))
    except (TypeError, ValueError):
        return fallback


def _money(value):
    try:
        return round(max(0.0, min(100000.0, float(value))), 4)
    except (TypeError, ValueError):
        return 0.0


def price_of(settings, model):
    """[input, output] dollars per million tokens for a model, or None if unknown."""
    if model in settings.get("prices", {}):
        return settings["prices"][model]
    return DEFAULT_PRICES.get(model)


def cost_of(settings, model, tokens_in, tokens_out):
    price = price_of(settings, model)
    if not price:
        return None
    return (tokens_in * price[0] + tokens_out * price[1]) / 1_000_000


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


def order(team):
    """Built-in members in run order, then the members the user created."""
    return [k for k in ROLE_ORDER if k in team] + [k for k in team if k not in ROLE_ORDER]


def title(team, key):
    return team[key]["title"] if key in team else key


def meeting_attendees(team, meeting):
    """Who answers in a meeting: the chosen attendees (or everyone switched on), minus the host and the recorder."""
    chosen = meeting["attendees"] or order(team)
    return [a for a in chosen if a in team and team[a]["enabled"] and a not in (meeting["host"], meeting["recorder"])]


def _on(team, key):
    return key in team and team[key]["enabled"]


def meeting_calls(team, meeting):
    """AI calls one meeting makes at most, exactly as the studio runs it: the host's questions and the answers only if
    the host is on; the minutes and every reconvene round only if the recorder (or the host, if there is none) is on."""
    if not meeting["enabled"] or meeting["host"] not in team:
        return 0
    recorder = meeting["recorder"] if meeting["recorder"] in team else meeting["host"]
    attendees = len(meeting_attendees(team, meeting))
    if meeting["style"] == "check_in" or not attendees:
        return 1 if _on(team, recorder) else 0
    calls = (1 + attendees) if _on(team, meeting["host"]) else 0
    if _on(team, recorder):
        calls += 1 + meeting["reconvene"] * (attendees + 1)
    return calls


def custom_in(team, phase):
    return [k for k in order(team) if team[k]["custom"] and team[k]["phase"] == phase]


def plan_breakdown(team, settings):
    """The most AI calls a night shift can make with this setup, by part. Switched-off members, meetings they cannot
    hold and steps that cannot happen are not counted. A member over its budget, a fix round that is not needed, or a
    host who asks fewer questions make it fewer. Each call is one task for one member; reading files adds API requests."""
    on = lambda k: _on(team, k)
    meet = lambda when: sum(meeting_calls(team, m) for m in settings["meetings"] if m["when"] == when)
    lead = settings["lead"] if on(settings["lead"]) else next((k for k in ("reviewer", "manager") if on(k)), settings["lead"])
    parts = {"task and plan": 1 + (1 if lead != "manager" and on("manager") else 0)}
    parts["planning"] = sum(on(k) for k in ("visionary", "designer", "art_director", "art_polish")) + \
        sum(on(k) for k in custom_in(team, "planning"))
    parts["meetings"] = meet("start") + meet("after_planning") + meet("before_review") + meet("end")
    build = checks = fixes = 0
    if on("programmer"):
        build = 1
        checks = (on("bug_checker") + on("performance") + on("archivist") + sum(on(k) for k in custom_in(team, "checks")))
        fixes = settings["fix_rounds"] * (1 + on("bug_checker") + on("archivist"))
        parts["meetings"] += meet("after_build")
    parts["build"], parts["checks"], parts["fix rounds"] = build, checks, fixes
    parts["review and report"] = sum(on(k) for k in custom_in(team, "review")) + on("reviewer") + on("archivist") + 1
    return parts


def plan_count(team, settings):
    """The most AI calls a night shift can make with this setup. Shared by the studio and the dashboard."""
    return sum(plan_breakdown(team, settings).values())


def _base_role(key):
    if key in DEFAULT_TEAM:
        role = copy.deepcopy(DEFAULT_TEAM[key])
        info = dict(title=ROLE_INFO[key]["title"], does=ROLE_INFO[key]["does"], role_name=ROLE_PROMPTS[key]["role"],
                    custom=False, phase="", task="")
    else:
        role = {"providers": list(PROVIDERS), "reports_to": "reviewer", "memory_runs": 3}
        info = dict(title="New member", does="", role_name="", custom=True, phase="planning", task="")
    role.update(info, enabled=True, models={p: "" for p in PROVIDERS}, goal="", backstory="", orders="",
                budget_usd=0.0, budget_tokens=0)
    return role


def _apply(role, raw, key):
    if isinstance(raw, bool):  # older dashboards stored only on/off
        raw = {"enabled": raw}
    if not isinstance(raw, dict):
        return None
    if "enabled" in raw:
        role["enabled"] = bool(raw["enabled"])
    chosen = [p for p in raw.get("providers", []) if p in PROVIDERS] if isinstance(raw.get("providers"), list) else []
    if chosen:
        ordered = []
        for p in chosen + role["providers"]:
            if p not in ordered:
                ordered.append(p)
        role["providers"] = ordered
    role["memory_runs"] = _clamp(raw.get("memory_runs", role["memory_runs"]), *LIMITS["memory_runs"], role["memory_runs"])
    models = raw.get("models", {}) if isinstance(raw.get("models"), dict) else {}
    for provider in PROVIDERS:
        try:
            role["models"][provider] = clean_model(models.get(provider, ""), provider)
        except ValueError:
            role["models"][provider] = ""
    role["budget_usd"] = _money(raw.get("budget_usd", 0))
    role["budget_tokens"] = _clamp(raw.get("budget_tokens", 0), 0, 100_000_000, 0)
    for field, limit in (("goal", TEXT_LIMIT), ("backstory", TEXT_LIMIT), ("orders", TEXT_LIMIT), ("task", TEXT_LIMIT),
                         ("does", 300), ("title", 60), ("role_name", 80)):
        if isinstance(raw.get(field), str) and raw[field].strip():
            role[field] = raw[field].strip()[:limit]
        elif isinstance(raw.get(field), str) and field in ("goal", "backstory", "orders", "task"):
            role[field] = ""
    if role["custom"] and raw.get("phase") in PHASES:
        role["phase"] = raw["phase"]
    return raw.get("reports_to", role["reports_to"]) if "reports_to" in raw else role["reports_to"]


def _meeting(raw, team):
    base = copy.deepcopy(DEFAULT_MEETINGS[0])
    if not isinstance(raw, dict):
        return base
    if isinstance(raw.get("name"), str) and raw["name"].strip():
        base["name"] = raw["name"].strip()[:60]
    if raw.get("when") in MEETING_WHEN:
        base["when"] = raw["when"]
    if raw.get("host") in team:
        base["host"] = raw["host"]
    if raw.get("recorder") in team or raw.get("recorder") in ("", None):
        base["recorder"] = raw.get("recorder") or ""
    if isinstance(raw.get("attendees"), list):
        base["attendees"] = [a for a in raw["attendees"] if a in team]
    if raw.get("style") in MEETING_STYLES:
        base["style"] = raw["style"]
    base["reconvene"] = _clamp(raw.get("reconvene", base["reconvene"]), *LIMITS["reconvene"], base["reconvene"])
    if isinstance(raw.get("agenda"), str):
        base["agenda"] = raw["agenda"].strip()[:1500]
    if "enabled" in raw:
        base["enabled"] = bool(raw["enabled"])
    return base


def normalise(data):
    """Merge saved data over the defaults. Never raises; bad values fall back to defaults."""
    data = data if isinstance(data, dict) else {}
    saved_roles = data.get("roles", {}) if isinstance(data.get("roles"), dict) else {}
    team, wanted_boss = {}, {}
    for key in ROLE_ORDER:
        team[key] = _base_role(key)
        wanted_boss[key] = _apply(team[key], saved_roles.get(key, {}), key) or team[key]["reports_to"]
    for key, raw in saved_roles.items():
        if CUSTOM_RE.match(str(key)) and isinstance(raw, dict) and raw.get("custom") and \
                sum(1 for k in team if team[k]["custom"]) < MAX_CUSTOM:
            team[key] = _base_role(key)
            wanted_boss[key] = _apply(team[key], raw, key)
    for key in team:
        boss = wanted_boss.get(key)
        team[key]["reports_to"] = boss if (boss in team and boss != key) else (None if boss is None else team[key]["reports_to"])
        if team[key]["reports_to"] not in team:
            team[key]["reports_to"] = None if key == "reviewer" else ("reviewer" if team[key]["custom"] else team[key]["reports_to"])
    for key in team:  # break any reporting loop
        if _has_loop(team, key):
            team[key]["reports_to"] = None

    saved = data.get("settings", {}) if isinstance(data.get("settings"), dict) else {}
    settings = copy.deepcopy(DEFAULT_SETTINGS)
    if saved.get("lead") in team:
        settings["lead"] = saved["lead"]
    settings["report_reach"] = _clamp(saved.get("report_reach", 1), *LIMITS["report_reach"], 1)
    settings["fix_rounds"] = _clamp(saved.get("fix_rounds", 1), *LIMITS["fix_rounds"], 1)
    meetings = saved.get("meetings")
    if isinstance(meetings, list):
        settings["meetings"] = [_meeting(m, team) for m in meetings[:MAX_MEETINGS]]
    elif isinstance(meetings, dict):  # 0.59.12-0.59.14 kept one meeting setup: keep its host, style and attendees
        settings["meetings"] = []
        for default in DEFAULT_MEETINGS:
            if meetings.get(default["when"], True):
                settings["meetings"].append(_meeting(dict(default, host=meetings.get("host", default["host"]),
                                                          style=meetings.get("style", default["style"]),
                                                          attendees=meetings.get("attendees", [])), team))
    models = saved.get("models", {}) if isinstance(saved.get("models"), dict) else {}
    for provider in PROVIDERS:
        try:
            settings["models"][provider] = clean_model(models.get(provider, ""), provider)
        except ValueError:
            settings["models"][provider] = ""
    for name in NUMBER_SETTINGS:
        settings[name] = _clamp(saved.get(name, settings[name]), *LIMITS[name], settings[name])
    if "open_pr" in saved:
        settings["open_pr"] = bool(saved["open_pr"])
    if isinstance(saved.get("godot_path"), str):
        settings["godot_path"] = saved["godot_path"].strip().strip('"')[:400]
    if saved.get("godot_when") in GODOT_WHEN:
        settings["godot_when"] = saved["godot_when"]
    if isinstance(saved.get("godot_suites"), str):
        settings["godot_suites"] = saved["godot_suites"].strip()[:1000]
    settings["run_budget_usd"] = _money(saved.get("run_budget_usd", 0))
    settings["run_budget_tokens"] = _clamp(saved.get("run_budget_tokens", 0), 0, 1_000_000_000, 0)
    prices = saved.get("prices", {}) if isinstance(saved.get("prices"), dict) else {}
    for model, pair in prices.items():
        if isinstance(model, str) and MODEL_RE.match(model) and isinstance(pair, (list, tuple)) and len(pair) == 2:
            settings["prices"][model] = [_money(pair[0]), _money(pair[1])]
    return team, settings


def validate(payload):
    """Check a setup sent by the dashboard. Returns (team, settings) or raises ValueError with a plain message."""
    if not isinstance(payload, dict):
        raise ValueError("The setup could not be read.")
    roles = payload.get("roles", {}) if isinstance(payload.get("roles"), dict) else {}
    customs = [k for k in roles if k not in ROLE_ORDER]
    for key in customs:
        if not CUSTOM_RE.match(str(key)) or not (roles[key] or {}).get("custom"):
            raise ValueError(f"Unknown member: {key}")
    if len(customs) > MAX_CUSTOM:
        raise ValueError(f"At most {MAX_CUSTOM} members of your own.")
    names = lambda k: (roles.get(k) or {}).get("title") or (ROLE_INFO[k]["title"] if k in ROLE_INFO else k)
    for key in customs:
        raw = roles[key]
        if not str(raw.get("title", "")).strip():
            raise ValueError("Every new member needs a name.")
        if not str(raw.get("task", "")).strip():
            raise ValueError(f"{names(key)} needs a task: what it should do every night shift.")
        if raw.get("phase") not in PHASES:
            raise ValueError(f"{names(key)} needs a phase: when it works.")
    keys = list(ROLE_ORDER) + customs
    boss = {k: (roles.get(k) or {}).get("reports_to", DEFAULT_TEAM.get(k, {}).get("reports_to", "reviewer")) for k in keys}
    for key in keys:
        if boss[key] == key:
            raise ValueError(f"The {names(key)} cannot report to itself.")
        if boss[key] not in (None, *keys):
            raise ValueError(f"The {names(key)} reports to a member that does not exist.")
    shape = {k: {"reports_to": boss[k]} for k in keys}
    for key in keys:
        if _has_loop(shape, key):
            raise ValueError(f"Reporting goes in a circle around the {names(key)}. Someone has to be at the top.")
    saved_settings = payload.get("settings", {}) if isinstance(payload.get("settings"), dict) else {}
    for provider, value in (saved_settings.get("models") or {}).items():
        if provider in PROVIDERS:
            clean_model(value, provider)
    for key, raw in roles.items():
        for provider, value in ((raw or {}).get("models") or {}).items() if isinstance(raw, dict) else []:
            if provider in PROVIDERS:
                try:
                    clean_model(value, provider)
                except ValueError as exc:
                    raise ValueError(f"{names(key)}: {exc}")
    meetings = saved_settings.get("meetings", [])
    if isinstance(meetings, list):
        if len(meetings) > MAX_MEETINGS:
            raise ValueError(f"At most {MAX_MEETINGS} meetings.")
        for m in meetings:
            if not isinstance(m, dict) or not str(m.get("name", "")).strip():
                raise ValueError("Every meeting needs a name.")
            if m.get("host") not in keys:
                raise ValueError(f"The meeting '{m['name']}' needs a host from the team.")
            if m.get("recorder") not in ("", None, *keys):
                raise ValueError(f"The meeting '{m['name']}' has a recorder who is not on the team.")
    team, settings = normalise(payload)
    if not team[settings["lead"]]["enabled"]:
        raise ValueError(f"The {title(team, settings['lead'])} picks the task, so it cannot be switched off.")
    return team, settings


def new_custom_key(team, name):
    base = "custom_" + (re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:24] or "member")
    key, n = base, 2
    while key in team:
        key, n = f"{base}_{n}", n + 1
    return key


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
