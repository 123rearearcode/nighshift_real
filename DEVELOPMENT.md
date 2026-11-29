# Nightshift Godot Project - Development Guide

For any AI or human contributor. Read this, then the newest entry in `CHANGELOG.md`, then
`README.md`, then the scripts you will touch. Design rules live in the five core documents under docs/
(PROJECT_BRIEF.md, DESIGN.md, DECISIONS.md, CURRENT_STATE.md, ROADMAP.md); this project is the small
Godot foundation trial authorised under them. It is not an approved engine migration and it preserves D01–D32 and records later workflow/design updates in docs/DECISIONS.md. Numbers in this project are demo values, not approved balance.

## Approved menu-path contract

Before changing menu paths/layout, read `docs/MENU_NAVIGATION.md` (D142–D144). New night screens
reuse the shared header/guarded navigation. No service chooser between room and workbench; no
routine Save/Refresh furniture controls or activity-body Title link. Menu changes require native
route/pause/Continue/mode regressions and updated path docs. Canonical PC state stays in existing
GameState/NightSession; the UI sidecar cannot become another hardware/ownership model.

## 1. Version numbering

Format: `MAJOR.MINOR.PATCH`, for example `0.5.1`.

- **Source of truth:** `config/version` in `project.godot`. The shop screen shows it. The newest
  `CHANGELOG.md` entry, the first line of `README.md` and the ZIP file name must agree with it.
  `tools/check_project.py` verifies the first three.


- **MAJOR** stays `0` while this is a trial. `1.0.0` is reserved for when the user declares a real
  production build.
- **MINOR** goes up for a new player-visible feature, a new screen or system, or a change to a data,
  rules or save contract that other code depends on. Resets PATCH to 0.
- **PATCH** goes up for bug fixes, number tuning, visual clarity tweaks, refactors with no behaviour
  change, documentation and tooling.
- **Every delivered change gets a new number**, even documentation only. Never ship a different build
  under a number that was already delivered.
- **Save format** is a separate integer, `GameState.SAVE_FORMAT`. Bump it only when saved data
  changes shape incompatibly, and describe the migration in the changelog.
- **ZIP names** include the version: `nightshift_godot_trial_v0.5.1.zip`. The folder inside is always
  `nightshift_godot_trial`. Keep the previous ZIP as the known working baseline.
- **Not related to the browser prototype.** CURRENT_STATE.md calls the old browser game "prototype
  0.9". That is a different codebase with its own numbering.
- **Several contributors:** each works on a branch (`feature/<short-name>`) and records notes under
  `Unreleased` in the changelog. The integrating contributor assigns the number at merge, commits as
  `v0.6.0: short summary`, and tags the commit `v0.6.0`.

## 2. Logging every change

Every change, however small, goes in `CHANGELOG.md` using the template at the top of that file.

- **AI contributors sign with their model** (user rule, 2026-11-13): every edit an AI makes names the
  model that made it, with the exact model id, in the changelog **Author** line, in the `HANDOFF.md`
  signature when it updates the handoff, and in its git commit trailer
  (`Co-Authored-By: <Name> <Model> <noreply@...>`). If the model changes mid-task, sign with each model
  that made edits. `tools/check_project.py` fails a newest entry whose AI author has no `model id`.
- Record author, base version, type, execution status, what changed, **every file touched** (added,
  modified, deleted, renamed), checks actually run, proposals, known issues, next action.
- Say plainly whether Godot was run, by whom and on which version. Never describe code that has not
  been run in Godot as tested. List a check only if it was performed, with its result.
- Do not rewrite old entries. To fix a mistake, add a dated "Correction" note inside that entry.
- Mark anything the user has not approved as a proposal. New numbers are proposals.
- Keep this file's file map and data contracts (sections 5 and 6) current when files, formats or
  function signatures change, in the same version.

## 3. Release checklist

1. Decide the bump (section 1).
2. Update `config/version` in `project.godot`.
3. Update the first line of `README.md` and any instructions that changed.
4. Write the changelog entry (move notes out of `Unreleased`).
5. Update sections 5 and 6 of this file if files or contracts changed.
6. Run `python3 -I tools/check_project.py` from the project folder. Fix every FAIL.
7. Build `nightshift_godot_trial_vX.Y.Z.zip`.
8. Tell the user what was run and what was not.

## 4. Architecture rules

Layers, from the bottom up. A layer may only use layers listed before it.

| Layer | Folder | Job | Must not |
| --- | --- | --- | --- |
| data | `scripts/data/` | What things are (parts, boards) as plain dictionaries | draw, read input, hold rules |
| rules | `scripts/rules/` | Pure functions: is this allowed, and why not; text for hover cards | draw, read input, hold state |
| sim | `scripts/bench/` | Physics and scoring for cleaning and paste | draw, read input |
| state | `scripts/state/` | The `GameState` autoload: cash, ticket, save/load | draw, know about views |
| view | `scripts/view/item_art.gd` | view | 0.57.8: the ONE picture lookup for items (storage, board, inspect, side views), tools frames and bench layers |
| `scripts/view/` | Drawing, mouse and keyboard input, labels and buttons | decide compatibility or physics |

Screens are built in code on a bare `Node2D`; the `.tscn` files only attach a script. Simulation
runs in `_physics_process` (fixed 60 Hz), drawing happens in `_draw` after `queue_redraw()`.

## 5. File map

Update this table whenever files change. The checker fails if a file is missing from it.

| File | Layer | Purpose |
| --- | --- | --- |
| `scripts/rooms/counter_art.gd` | view | Approved counter art and bounded cross-room texture reuse (B74); background/foreground layers, endpoint crops and decorative storage mapping |
| `tools/test_item_art.gd` | tooling | 0.57.8: the one item picture lookup and the approved Batch C files (sizes, turns, lens spots, clue overlays, tool frames) |
| `tools/test_save_safety.gd` | test | 0.57.11 (B59): wrong-run ticket book falls back to its backup; morning backups (last 3); the counter's restore from a damaged ticket book |
| `tools/test_cable_box.gd` | test | 0.58.3 (D173): cable box rules, file, physics, rooms and store supplies |
| `tools/test_backpack.gd` | test | 0.58.4: backpack sizes, the storage unit, the store's backpacks, the room button and view |
| `tools/test_counter_art.gd` | tooling | Exact source approvals, native door/shutter state, occlusion/anchors, full 20×10 storage contract and B74 reuse/fallback regressions |
| `tools/measure_counter_loading.gd` | tooling | Disposable-save targeted art-construction/counter-return timing and texture-identity samples; no speed threshold |
| `docs/COUNTER_LOADING.md` | documentation | B73 cause, bounded cache contract, targeted before/after measurements, limits and reproduction |
| `art/rooms/counter_batch_a/README.md`, `manifest.json`, `layout.json`, `capacity-proof.svg`, `capacity-proof.json` | art docs | Per-file source credits/human approval, current coordinates and exact capacity handoff |
| `docs/ART_PRODUCTION_PROGRESS.md` | docs | Permanent art work router, continuing queue, first-day retirement and mandatory human approval |
| `tools/test_first_customer.gd` | tooling | Native first-day intake, cold Continue, duplicate/identity/payment safeguards and legacy saves |
| `docs/ART_ASSET_LOG.md` | docs | Per-asset creator credits, creation status, file manifests and preserved edit history |
| `docs/ART_DIRECTION.md` | docs | Mandatory art creation reference, latest user directions, layer contract and storage geometry |
| `docs/FIRST_DAY_ART_CHECKLIST.md` | docs | Bounded ART tasks for the first counter/day slice, suggested contributor packets and acceptance |
| `art/references/README.md` | docs | Existing copied image provenance and reference-only status |
| `art/references/counter_flat_layout/README.md` | docs | 0.57.9: the user's counter-room sketch, Claude's reading and mockups, and a static preview of the flat front-wall layout (reference only, not loaded) |
| `art/rooms/counter_termopan/README.md` | docs | 0.58.5 (D174): the approved termopan counter set (doors, PVC shutter, radiator, linoleum) and its approval |
| `art/bench/background/README.md` | docs | 0.58.8 (D179): the repair bench background made from the user's desk painting, and its approval |
| `tools/art_batch_d/bench_mat.py` | tool | 0.58.8: rebuilds the user's desk painting for the bench layout (Python/PIL); drafts, options and the approved file |
| `art/rooms/counter_walls/README.md` | docs | 0.58.9 (D180): the four approved counter wall finishes and their approval |
| `scripts/data/wall_finishes.gd` | data | 0.58.9 (D180): the counter's wall finishes (starting paint, store prices, pictures) |
| `scripts/ui/dialogue_box.gd` | ui | 0.58.9 (D181): spoken lines that unroll; click, Space or Enter goes on |
| `tools/test_wall_finishes.gd` | test | 0.58.9: wall finishes (approved files, buying, switching, saving, the counter) |
| `tools/test_dialogue.gd` | test | 0.58.9: the dialogue box and customers talking first at the counter |
| `tools/test_laptops.gd` | test | 0.59.1 (D185): laptops: shape, dusty spots and heat, locked parts, Mara's laptop on the counter and both benches, generated laptops, storage piles up to three high |
| `tools/test_day1.gd` | test | 0.59.2 (D186): the first day: B85 till badge, counter top and arms, 8 x 6 backpack, pile damage, the bench's lift/unscrew/panel steps, the thermal manual, the customer slide, the backpack's edge slide, the approved laptop art hashes |
| `tools/studio/nightshift_studio.py` | tool | Night Shift studio runner (Python, CrewAI). 0.59.12: ten-member team; the boss picks the task, the team manager plans, the visionary hosts meetings and relays, the archivist sends bug reports back to the programmer for fix rounds; hierarchy, meetings and fix rounds come from studio_config.json. Writes run_state.json per run. Opens a draft PR; never merges; does not run Godot |
| `tools/studio/studio_dashboard.py` | tool | Local dashboard (app window): live steps, team, roadmap progress, meeting relay, orders box, Team setup (hierarchy, meetings, fix rounds, providers, memory) and runs. Starts the studio as its own process. Standard library only |
| `tools/studio/team_defaults.py` | tool | 0.59.12: the team's roles, defaults and saved setup (studio_config.json), shared by the studio and the dashboard |
| `tools/studio/godot_tests.py` | tool | 0.59.18: runs CI's required Godot suites on the user's PC on a scratch copy with the studio's change applied; suite list and pass rule read from .github/workflows/tests.yml |
| `tools/studio/studio_app.py` | tool | 0.59.5: Night Shift Studio window (Tkinter): starts the studio, shows each role's status and provider, the current task, progress, recent runs and the activity log. Reads the studio's log; does not change it |
| `scripts/view/bench_case.gd` | view | 0.59.2 (D186): the repair bench before work: lift the PC onto the mat, click its screws out, lift the side panel / bottom cover off; saves `case_state` |
| `scripts/ui/bench_manual.gd` | ui | 0.59.2 (D186): the thermal paste manual: a movable booklet, one page per step, follows the step you are on |
| `tools/art_batch_f/day1.py` | tool | 0.59.2 (D186): day-1 art drafts (linoleum floor, stock room wall and rack, front-view PCs, side panels, laptop cover) and review mocks; `--runtime` writes the files only after approval |
| `art/drafts/day1/README.md` | art | 0.59.2 (D186): the day-1 drafts, revision 1, not loaded; approval pending |
| `art/laptop/README.md` | art | 0.59.2 (D186): laptop art revision 1 in the game, its approval quote and hashes |
| `tools/art_batch_d/walls.py` | tool | 0.58.5/0.58.9: draws the four wall finishes over the counter shell and the review pictures |
| `tools/art_batch_d/walls_export.py` | tool | 0.58.9: exports the approved walls as runtime layers and proves they rebuild the drafts |
| `tools/art_batch_d/flat.py` | tool | helper for walls.py: the flat counter front from the approved Batch A pictures |
| `scripts/night/windough.gd` | ui | 0.59.0 (D187): the customer PC's screen on the monitor: BIOS, NightBoot USB, Windough 98 desktop, windows, Begin menu |
| `art/ui/windough/README.md` | docs | 0.59.0 (D187): the approved Windough 98 / NightBoot USB pieces and their approval |
| `tools/test_windough.gd` | test | 0.59.0: booting, NO SIGNAL, the desktop, windows running the apps, the Begin menu, Shut Down |
| `tools/art_batch_e/windough.py` | tool | 0.59.0 drafts: Windough 98 / NightBoot USB pieces and review mockups (Python/PIL) |
| `tools/art_batch_e/font5x7.py` | tool | 0.59.0: the 5 x 7 pixel font data for the Windough 98 screens |
| `tools/art_batch_d/termopan.py` | tool | 0.58.5: draws the termopan counter layers (Python/PIL); regenerates the approved files byte for byte |
| `docs/PC_MODEL_PROPOSAL.md` | docs | Historical 0.19.3 record/save/migration proposal from PR #19; current lifecycle docs supersede it |
| `docs/PC_OWNED_PART_MODEL_PROPOSAL.md` | docs | Historical 0.19.3 player-facing PC/part proposal from PR #19; not a current implementation assignment |
| `scripts/rules/part_instances.gd` | rules | Canonical physical records for delivered shop parts; shared record/receipt sanitizers and ownership transfer helpers |
| `tools/test_delivered_parts.gd` | tooling | Same-model identity/health, collection, comeback receipts, undo/refit, return to stock, all six kinds and reload |
| `project.godot` | config | Settings, `config/version`, main scene `start.tscn`, autoloads `GameState` and `AudioFeedback` |
| `.gitignore` | config | Ignores `.godot/` cache and export files |
| `README.md` | docs | How to import and run; what each screen does |
| `HANDOFF.md` | docs | Signed handoff: state, rules for every bot, how to update the changelog, open tasks |
| `AGENTS.md` | docs | Short pointer for any AI agent to the files above |
| `docs/DESIGN_PROPOSALS.md` | docs | Agreed and proposed designs (hub, night time, grid inventory, catalogue fields); not built |
| `docs/DESIGN_AGENT_PROMPT.md` | docs | Ready-to-paste prompt for Codex: design pass on the scam direction and the dust minigame purpose |
| `docs/ANTIVIRUS_MINIGAME_DESIGN.md` | docs | D157 approved standard Task Manajer, implemented controls/clock/interruptions; original unapproved D156 ideas are historical |
| `scripts/rules/antivirus_round.gd` | rules | Session-local standard cleanup: actual strain + watchdog, stable rows, aliases/adverts, uppercase word verification, outcomes; no PC/save writes |
| `scripts/night/antivirus_panel.gd` | view | Native stable Task Manajer controls inside the monitor, SEND/Enter/uppercase, typing/focus/shared pause, bounded advert |
| `scripts/view/antivirus_effects.gd` | view | 0.58.0: row-local garble, colour, italic text and CPU animation; stable clues and reduced-effects samples |
| `tools/test_antivirus.gd` | tooling | Standard cleanup, native button/key submission, real monitor/time/save/cancel/PC isolation journey |
| `docs/PR_87_88_REVIEW.md` | docs | Bounded review of lens/save-recovery PRs, exact B63 reproduction and independent 0.58.0 baseline |
| `docs/ANTIVIRUS_0580_VALIDATION.md` | docs | Target-engine checks and exact graphical UI-fixture observations for 0.58.0, with limits |
| `tools/reproduce_b63.gd` | tooling | Optional disposable cross-new-game recovery observation on a checkout with PR #88; not a required suite |
| `docs/SCAM_DESIGN_PROPOSAL.md` | docs | Seven accepted scam concepts, excluded C, proposed consequences and phased implementation |
| `docs/MINIGAME_RULES.md` | docs | D182 purpose/theme gate, intended dust/paste rules, visible customer promises and completion gates; not current code contract |
| `docs/HANDOFF_FOR_CODEX.md` | docs | What changed since Codex's 0.11.0, how the project is run now, what the user will ask |
| `docs/PERFORMANCE.md` | docs | Measured 0.22.0/0.22.1 comparison, cache/wake contracts and profiling limits |
| `docs/REVIEW_CONSOLIDATION.md` | docs | 0.57.7 critical consolidation of checker #77/#78 against 0.57.6: B59 matrix, corrected performance claims and proposal dispositions |
| `docs/WORK_PLAN.md` | docs | Approved code-health plan (17 steps, 5 phases) and the Codex/Claude split with hot-file ownership rules |
| `docs/HAND_STATES.md` | docs | The bench's eight hand states, their derivation and the allowed moves (enforced by `scripts/bench/hand_state.gd`) |
| `docs/CODEX_PROMPT_WORK_PLAN.md` | docs | Ready-to-paste prompt telling Codex about the work plan and split |
| `docs/SALVAGE_DESIGN_PROPOSAL.md` | docs | Approved salvage direction, implemented standalone slice, future shared-state interfaces and open questions |
| `scenes/salvage.tscn` | view | Separate session-only salvage scene; start-screen entry, not a campaign hub |
| `scripts/salvage/salvage_data.gd` | data | Sample car/site/footprint/power/colour definitions and local layout/timing values |
| `scripts/salvage/cargo_grid.gd` | rules | Identity-aware footprint rotation, bounds/overlap and committed cargo placements |
| `scripts/salvage/salvage_body.gd` | sim | Native RigidBody2D primitive/hollow shapes and bounded force/torque grip integrator |
| `scripts/salvage/salvage_physics.gd` | controller | Scene-owned bodies/rim/floor, physical picking, pose sync, pause and grip/record handoff |
| `tools/test_salvage_physics.gd` | tooling | Real engine-frame gravity/collision/support/opening/grip/cargo/scene isolation checks |
| `tools/profile_salvage_physics.gd` | tooling | Optional 20/50/100-body native physics-phase fall/settle/pulling stress profile |
| `scripts/salvage/salvage_pile.gd` | sim | Deterministic side-view item/contents records and opening transitions; native world owns movement |
| `scripts/salvage/salvage_session.gd` | controller | In-memory outing, effort/time/return reserve, cargo and nested-PC custody; no GameState/save writes |
| `scripts/salvage/salvage_view.gd` | view | Map/site controls, pile/trunk input/drawing, hints, pause and silent handling events |
| `tools/test_salvage.gd` | tooling | Pure isolated time, grid, custody and cycle regressions |
| `docs/CODEX_PROMPT_SALVAGE.md` | docs | Ready-to-paste prompt for Codex: street/dumpster salvage minigame, design first, no hot files |
| `docs/CUSTOMER_MODEL_MAP.md` | docs | The approved customer/software system map (D92–D97) with the wave-1 scope and the user's answers |
| `docs/CODE_CHECKER.md` | docs | The scheduled Code checker: 6-hourly change review, structural bug review, performance review every 2 days; what it may and may not do |
| `docs/BUGS.md` | docs | The bug register: every bug found, its root cause, and the every-10-versions structural review |
| `docs/PART_LIFECYCLE.md` | docs | Component identity/custody invariants, staged migration acceptance and cross-AI integration boundaries |
| `tools/art_batch_b/px.py` | art source | 0.57.3: pixel-art helpers (aliased drawing, outline, fixed top-left light) for the Batch B art |
| `tools/art_batch_b/storage_items.py` | art source | 0.57.3: draws the pixel storage pictures (PCs, tools) in four turns: `python3 -I storage_items.py <out>` |
| `tools/art_batch_b/parts_comic.py` | art source | 0.57.3: draws the comic-style part pictures in four turns: `python3 -I parts_comic.py <out>` |
| `tools/art_batch_b/props.py` | art source | 0.57.3: draws the clipboard (lying, picked up), the ticket close-up skin and the customer PC |
| `tools/art_batch_b/people.py` | art source | 0.57.3: draws Mara and Relu (neutral sprites) |
| `tools/art_batch_b/sheets.py` | art source | 0.57.3: rebuilds the review sheets shown to the user (not game art) |
| `tools/art_batch_c/board_parts.py` | art source | 0.57.6: ART-15 board-scale parts (the approved ART-10 designs, larger) plus the bare CPU, four turns |
| `tools/art_batch_c/case_board.py` | art source | 0.57.6: ART-14 tower case interior and demo L board with every connector on its cells |
| `tools/art_batch_c/inspection.py` | art source | 0.57.6: ART-15 testing-bay inspection pictures and their lens spot positions |
| `tools/art_batch_c/tools_comic.py` | art source | 0.57.6: ART-16 tool skins in the tool frame (tip at Rig.TIP), cloth/hose textures, clamp, bin, effects |
| `tools/art_batch_c/layers.py` | art source | 0.57.6: ART-17 dust films and bunnies, paste stage/ramp/old paste, fan rotor/frame/blur, damage overlays |
| `tools/art_batch_c/tools_pixel.py` | art source | 0.57.6: ART-16 rev 2, pixel-art tools with 24 RotSprite turns, pixel hose/clamp/bin/cloth |
| `tools/art_batch_c/cables_case.py` | art source | 0.57.8: drafts for review: 24-pin and 8-pin cables (textures, plugs, combs) and the case's inner walls |
| `tools/art_batch_c/outside.py` | art source | 0.57.8: draft for review: the Outside room at street level (pixel art) and its hotspot layout |
| `tools/art_batch_c/mock_case.py` | art source | 0.57.8: review mock of the open case with cables (not game art) |
| `tools/art_batch_c/ui_skins.py` | art source | 0.57.6: ART-18 monitor and phone frames (pixel art) |
| `tools/art_batch_c/sheets_c1.py` | art source | 0.57.6: Batch C round-1 review sheets (not game art) |
| `tools/art_batch_c/sheets_c2.py` | art source | 0.57.6: Batch C round-2 review sheets (not game art) |
| `tools/art_batch_f/laptop.py` | tool | 0.59.1 (D185): laptop art drafts (storage, counter prop, open laptop on the benches) and review mocks; `--runtime` writes the files only after approval |
| `tools/check_bug_register.py` | tooling | Validate one bug index, statuses, detail/evidence links and the next review marker |
| `tools/test_bug_register.py` | tooling | Malformed register fixtures protecting the ledger checker |
| `tools/test_part_lifecycle.gd` | tooling | Cross-PC same-model spare identity, damage, custody, collection, reload and malformed external data journeys |
| `CHANGELOG.md` | docs | Full change history and the entry template |
| `STABILISATION.md` | docs | Current checks, persistence risks and proposed bench refactor |
| `docs/PROJECT_BRIEF.md` | docs | Reconciled core project document version 1.13 |
| `docs/DESIGN.md` | docs | Reconciled core project document version 1.13 |
| `docs/ROADMAP.md` | docs | Reconciled core project document version 1.13; points to `docs/roadmap.json` (0.58.6), the machine-readable roadmap every agent reads (AGENTS.md rule 12) |
| `docs/DECISIONS.md` | docs | Reconciled core project document version 1.13 |
| `docs/CURRENT_STATE.md` | docs | Reconciled core project document version 1.13 |
| `DEVELOPMENT.md` | docs | This guide |
| `docs/TESTING.md` | docs | Required vs diagnostic checks, retained coverage and temporary known-defect lane |
| `tools/ci_scope.py` | tooling | Conservative Git-diff selection of runtime and full diagnostics |
| `tools/test_ci_scope.py` | tooling | Temporary-repository tests for documentation, metadata, runtime, rename and manual-run boundaries |
| `tools/test_pending_contracts.gd` | tooling | Visible non-blocking reproduction of lever bypass and refused-selection highlight defects |
| `default_bus_layout.tres` | config | Six native mixer buses; currently silent |
| `scripts/data/audio_cues.gd` | data | Cue identifiers, routing and loop/cooldown metadata |
| `scripts/audio/audio_feedback.gd` | feedback | Silent owner-scoped events and loop lifecycle |
| `docs/AUDIO_DESIGN.md` | docs | Implemented audio contract and proposed sonic direction |
| `tools/test_audio_and_vacuum.gd` | test | Audio lifecycle, bin/control flow and hose crossing regressions |
| `tools/check_project.py` | tooling | Consistency checker (does not run Godot) |
| `tools/.gdignore` | tooling | Keeps Godot from scanning `tools/` |
| `scenes/start.tscn` | scene | Initial menu scene, attaches start_view.gd |
| `scripts/view/start_view.gd` | view | New/Load/Achievements menu, existing-save confirmation, current-demo navigation |
| `tools/test_start_screen.gd` | tooling | Isolated save/menu transitions, overwrite guard and recovery integration checks |
| `scenes/shop.tscn` | scene | Main scene, uses `shop_view.gd` |
| `scenes/bench.tscn` | scene | Repair bench (clean + paste), uses `bench_view.gd` |
| `scenes/main.tscn` | scene | Hardware sandbox (free drawer packing, multi-piece slot installation). Legacy name from 0.1.0; renaming is deferred |
| `scripts/state/game_state.gd` | state | Autoload `GameState`: cash, upgrades, one ticket, dust progress, final check, save/load |
| `scripts/rules/layout_rules.gd` | rules | Case/board containment and non-overlap validation |
| `scripts/data/pc_layout.gd` | data | Shared cell-based case/board model profiles and uniform display fitting |
| `scripts/view/pc_renderer.gd` | view | Shared PC/component drawing extracted from bench view |
| `tools/test_regressions.gd` | tooling | Real GDScript regression suite with isolated save path |
| `tools/playtest_bench.gd` | tooling | Scripted playtest: drives the real bench with a scripted pointer (brush strokes, vacuum holds, hose reach at several angles) and prints a table; never fails the build; also a frame-time table (physics tick and redraw, average and worst) |
| `tools/test_performance.gd` | tooling | Cache invalidation, clamped hose wake/sleep, static redraw and UI correctness; no timing gates |
| `tools/profile_bench.gd` | tooling | Short isolated CPU physics/draw/save profile with nearest-rank p50/p95/p99 |
| `tools/reproduce_b59.gd` | tooling | Opt-in diagnostic using unique disposable saves for manifest/intake protection and fallback cases; reports observations, not a fixed-bug CI regression |
| `scripts/view/bench_backdrop.gd` | view | Static background, case grid and tray on a separately redrawn CanvasItem |
| `tools/test_support.gd` | tooling | Shared base for the test suites: check(), disposable save path, click(), finish() summary line; each suite extends it |
| `scripts/bench/dust_snapshot.gd` | sim/state | Atomic validated physical dust snapshot capture/restore; old fractional saves remain compatible |
| `tools/test_bench_feedback.gd` | tooling | Real trapped-tail extraction, clamp gestures/UI exclusion, corner hose reach and mount put-down checks |
| `tools/test_bench_interactions.gd` | tooling | Recording-led put-down/pickup/use regression, rack pickup and remove/clean/refit with tool overlap |
| `tools/test_dust_flow.gd` | tooling | Actual first-entry/reopen/reset input, transport/traps/mass/snapshot and movable-clamp regressions |
| `scripts/bench/hose_sim.gd` | sim | Verlet-rope vacuum hose: fixed-length links, bending limit, per-housing corners and link clearance, bin/nozzle ends and optional held/clamped point |
| `scripts/bench/hose_flow.gd` | sim/state | Dust travelling inside the hose from the nozzle to the bin (fills the bin on arrival) |
| `scripts/bench/hand_state.gd` | rules | The hand-state machine: derives the state from flags and says which state changes are allowed (docs/HAND_STATES.md) |
| `scripts/bench/bench_items.gd` | state/rules | Loose items on the bench (coin, screw): pick up with empty hands, carry, drop; the trash can destroys them; session-local, not saved |
| `scripts/bench/piece_collision.gd` | sim | Rotated-box collisions between tools and loose parts (pure function on dictionaries; the caller copies results back) |
| `scripts/bench/dust_bin.gd` | rules/state | The vacuum's dust bin: capacity, fill, full, empty; also where the bin sits on the bench |
| `scripts/bench/dust_motes.gd` | sim (cosmetic) | Floating dust specks; never counted in progress, bin or saves |
| `tools/test_data_schemas.gd` | tooling | Checks every data dictionary has the right keys and types, and that parts, boards and cases agree with each other |
| `scripts/data/component_data.gd` | data | RAM/GPU sandbox samples and demo L-shaped board |
| `scripts/rules/placement_rules.gd` | rules | Placement checks, facings, board validation |
| `scripts/rules/hover_info.gd` | rules | Text for hover cards |
| `scripts/data/dust_zones.gd` | data | The six dusty parts of the PC: rectangles, bundle counts, temperature penalties |
| `scripts/bench/table_body.gd` | sim | Shared edge/floor bounce, spin, drag friction and rest |
| `scripts/bench/brush_shape.gd` | sim | Spring bristle tips/compression; no drawing |
| `scripts/bench/tool_rig.gd` | controller | Five-tool equip/follow/toss/contact rig |
| `scripts/view/tool_renderer.gd` | view | Tool bodies, flexible bristles and shadows |
| `scripts/bench/grid_inventory.gd` | controller | Free drawer footprint packing, multi-piece install/cancel/snapshot |
| `scripts/view/part_motion.gd` | view | Critically damped follow/lift/sway/smooth turns, presentation only |
| `scripts/bench/dust_pick.gd` | sim/controller | Pick stroke timing and per-attempt random risk; injectable rolls for checks |
| `scripts/data/service_parts.gd` | data | Two generic replacement tiers for cooler/GPU; trial only |
| `scripts/data/paste_materials.gd` | data | What can go under the cooler: thermal paste ($3) or toothpaste (free, stiffer, +14 C, a scam) |
| `scripts/data/customers.gd` | data | The customers behind the tickets: identity, profession, persona, habits (scam-relevant), trust start, budget, payout and NEEDS; earned trust/history live in the save (`customer_state`) |
| `scripts/data/generated_people.gd` | data | Name, persona, background, use and habit pools for generated customers by profession; the clueless customer's decoy need (0.48.0) |
| `scripts/data/games.gd` | data | Video games the shop can buy to test with (Counter Stroke 2): price and gpu/cpu/ram demands for the fps simulation |
| `scripts/rules/fps_sim.gd` | rules | Simulated frame rate of a PC in a game: slowest part sets the pace, heat throttles the GPU, low RAM stutters |
| `scripts/rules/customer_pc.gd` | rules | Pure projection of a ticket's PC (CPU, RAM, GPU, cooler) into hardware-bench components and placements (D131) |
| `scripts/data/upgrades.gd` | data | The tool upgrades the Shop sells (D131) |
| `scripts/night/shop_activity_view.gd` | view | Activities > Shop: all tool upgrades (D131) |
| `scenes/night_shop.tscn` | scene | Shop activity scene |
| `tools/test_hardware_ticket_pc.gd` | tooling | Hardware bench shows the ticket's PC, GPU screws, shop data (D131) |
| `scripts/data/hardware_catalog.gd` | data | The hardware catalogue: CPUs, GPUs, RAM, storage, PSUs, coolers with parody names, stats and prices (D148) |
| `scripts/rules/pc_build.gd` | rules | A PC's six stats from its parts; PSU and cooler support; several GPUs; replacements and broken parts applied (D148) |
| `scripts/rules/laptop.gd` | rules | 0.59.1 (D185): laptops: what fits (memory, an SSD/NVMe drive), making a job a laptop, lid colours, storage size and pile height, the messages |
| `tools/test_real_hardware.gd` | tooling | Catalogue, stats, support rules, multi-GPU, names, unchanged demo performance, saves (D148) |
| `tools/test_hardware_parts.gd` | tooling | Parts in and out at the hardware bench, second PCIe slot, buying and fitting catalogue parts, upgrades and swaps (D149) |
| `tools/test_diagnosis.gd` | tooling | Findings notebook, Stress lab app, 06:00 limit for timed tests, hidden health kept out of notes, story-case solvability and difficulty (0.47.0) |
| `tools/test_generated_tickets.gd` | tooling | Rating/reputation/arrivals, deterministic generation, difficulty by night, solvable and repairable cases, buying counts, generated customers saved and loaded, mornings with generated tickets (0.48.0) |
| `tools/test_board_and_bench_state.gd` | tooling | Motherboard as a part and its remove-everything-first journey on the real bench, GPU bracket screw placement, vacuum contents across reloads, paste after closing mid-press (0.48.1) |
| `tools/test_trust_and_reviews.gd` | tooling | Star reviews with comments and pettiness, the rating, trust points and levels, finding out (scams and honest mistakes), fake reviews and the site's check, save/load, the phone (real input), the morning standing (0.52.0) |
| `tools/test_build_requests.gd` | tooling | Cases, the uses table, wants and budgets, cheapest-build solvability for every use, the empty build, assembly minutes and 06:00, case/board swaps, save/load, collection pay and scoring, scam-hook records, morning arrivals from night 5, the bench with a build (0.51.0) |
| `tools/test_testing_bay.gd` | tooling | Condition vs knowledge, salvage and customer parts into stock, inspection/tests/clock/mark/scrap, untested test parts behaving as they really are, reload rebuild, the bay screen (0.50.0) |
| `docs/HARDWARE_CATALOG.md` | docs | The part list and stat rules for review (D148) |
| `scripts/rules/morning.gd` | rules | The morning: hidden faults felt now vs later, pay, reactions, comeback countdown (D136) |
| `scripts/night/morning_text.gd` | view helper | The morning's words: card text and PC detail text, shown by customers at the counter (D136; 0.53.0) |
| `scenes/morning.tscn` | scene | Retired morning report: redirects to the counter (0.53.0) |
| `tools/test_morning.gd` | tooling | Ending the night, collection, comebacks, waiting PCs, new tickets, report screen, 06:00 limit (D136) |
| `scripts/rules/ticket.gd` | rules | A ticket as one derived record (request, customer, machine, symptoms, requirements, terms, status) and its pickup flags: ready sticker, called (D134/D135) |
| `scripts/night/ticket_menu.gd` | view | The pickup menu and ticket window shared by the room (right-click a PC) and the workbench header ticket (D134) |
| `tools/test_tickets_pickup.gd` | tooling | Ticket rule, pickup flags on active and stored PCs, saves, native right-clicks in the room and on the ticket (D134) |
| `scripts/rules/work_report.gd` | rules | Hardware check, work-done lines and the measured match to the customer's request (D133) |
| `scripts/rules/night_clock.gd` | rules | Night clock label, how many night minutes timed tests take (D133) and whether a test still ends by 06:00 (0.47.0) |
| `scripts/rules/findings.gd` | rules | The Findings notebook (D150, 0.47.0): seen / measured / done entries on the night clock, outdated marking, bench inspection texts, part labels with owner |
| `scripts/rules/stress_lab.gd` | rules | The Stress lab, the monitor's standalone long load test (D150, 0.47.0): temperature readings, loud fans, crash minute; observations only |
| `scripts/rules/diagnosis.gd` | rules | Diagnosis solvability and difficulty levels from the hidden truth (D150 5.7, 0.47.0); tests and the future generator only, never the player's UI |
| `scripts/rules/ticket_generator.gd` | rules | Generated tickets (session 3.5, D153/D154): new or returning customer, their PC, problems by night, complaint, pay; offered only when solvable, within the night's difficulty and repairable to a happy pickup |
| `scripts/rules/shop_rating.gd` | rules | Online rating (stars from the latest pickup scores), reputation (average trust) and how many new customers arrive each morning (0.48.0) |
| `scripts/rules/part_condition.gd` | rules | What the shop KNOWS about its parts (label, notes, tests done) apart from their hidden condition; inspection spots and tells; quick/long rig test results; scrap values; the delayed 'crashing part' fault (0.50.0, D158) |
| `scripts/rules/reviews.gd` | rules | Reviews (D160): pickup and found-out reviews with comments, the star rating, trust points and the shop level, hidden deceptions customers find out, fake reviews and the review site's check (0.52.0) |
| `scripts/night/phone_panel.gd` | view | The phone (Activities > Phone): FixFindr reviews, trustworthiness and shop level, the ReviewBoost button (0.52.0) |
| `scripts/rules/build_request.gd` | rules | Build requests (D159): uses table, needs and wants, cheapest catalogue build (solvability and budget), the empty build job, assembly minutes, pickup review, ticket texts, scam-hook delivery record (0.51.0) |
| `scripts/rules/salvage_stock.gd` | rules | A salvage find becomes one untested stock part (older model, hidden real condition) or scrap (0.50.0) |
| `scripts/night/testing_bay_view.gd` | view | Activities > Testing bay: stock list, part drawing with inspection spots, quick/long rig tests, the player's mark, scrap; shows known state only (0.50.0) |
| `scenes/night_bay.tscn` | scene | Testing bay scene (0.50.0) |
| `scripts/bench/vacuum_state.gd` | state | The vacuum's saved bin fill and hose clumps: sanitize, capture, restore (0.48.1; kept across screens and reloads) |
| `scripts/rules/malware.gd` | rules | Infection strains, the anti-virus scan and their hidden pickup faults (D132) |
| `scripts/rules/overclock.gd` | rules | CPU overclock settings, heat, stability, stress tests and hidden pickup faults (D132) |
| `tools/test_malware_overclock.gd` | tooling | Anti-virus and overclocker: pure rules, state, save, monitor buttons (D132) |
| `scripts/rules/install_faults.gd` | rules | Hidden cooler-install mistakes (film, screw pattern), their heat and complaint, screw geometry (D130) |
| `scripts/rules/part_states.gd` | rules | The binary fitted/working state of a customer PC's serviceable parts and the "GPU: BROKEN - ..." repair-path lines every surface shares (D115) |
| `scripts/rules/pickup_score.gd` | rules | Customer happiness at pickup (0-100) against their REAL needs, and how soon an unhappy one comes back |
| `scripts/data/layout.gd` | data | Screen positions in one place: bench table, PC area, tray, bin, clamp, socket, lever, panel, shop/workshop/start cards |
| `scripts/data/ids.gd` | data | Tool, stage and serviceable-part ids in one place (use these instead of typing "vacuum" or 0) |
| `scripts/bench/service_access.gd` | sim/controller | Service mount/tray geometry and drag state; no drawing/input |
| `scripts/bench/dust_sim.gd` | sim | Dust bundle physics: vacuum suction, brush loosening, per-part progress |
| `scripts/bench/paste_sim.gd` | sim | Paste spreading physics and grading |
| `scripts/view/shop_view.gd` | view | Shop screen: ticket checklist, cash, buttons, version label |
| `scripts/view/bench_view.gd` | view | Repair bench coordinator: all bench state, setup, stage and tool selection, hand state, the frame loop and drawing calls; behaviour is delegated to the five `bench_*.gd` helpers below through one-line wrappers that keep the old method names (0.41.2) |
| `scripts/view/bench_thermal.gd` | view | Bench helper: paste material, syringe and cloth, the timed mount and the cooler install ritual (0.41.2) |
| `scripts/view/bench_cleaning.gd` | view | Bench helper: dust steps, pick, vacuum bin, tool and part collisions, fan speeds, dust saving (0.41.2) |
| `scripts/view/bench_parts.gd` | view | Bench helper: movable cooler/GPU geometry, unscrewing, dragging, saved positions, Replacement stock panel (0.41.2) |
| `scripts/view/bench_ui.gd` | view | Bench helper: builds the bench's buttons, labels and panels (0.41.2) |
| `scripts/view/bench_input.gd` | view | Bench helper: mouse and keyboard input through the hand state (0.41.2) |
| `scripts/view/ui_style.gd` | view | Shared colours, text and progress-bar drawing helpers |
| `scripts/view/paste_renderer.gd` | view | Draws the paste stage, paste picture and paste side panel (presentation only) |
| `scripts/view/cleaning_renderer.gd` | view | Draws dust bundles and the cleaning side panel (presentation only) |
| `scripts/bench/mount_session.gd` | sim/controller | Timed cooler-mounting pressure session; takes a pressing flag, reads no input, draws nothing |
| `scripts/state/save_store.gd` | state | Safe JSON save writing (temp file, read-back, `.bak`) and reading with fallback (0.57.11: an optional accept check skips a wrong candidate, B59); GameState decides contents and validation |
| `scripts/state/save_backups.gd` | state | 0.57.11 (B59): morning backups of a save (main save, ticket manifest, room memory), newest 3 kept; restore sets the current files aside, never deletes |
| `scripts/state/cable_store.gd` | state | 0.58.3 (D173): the cable box's file next to the save (`.cables.json`), per playthrough |
| `scripts/rules/cable_box.gd` | rules | 0.58.3 (D173): the cable box: moving tangles loose cables, knots with one open end, ties and supplies, breaking |
| `scripts/rules/backpack.gd` | rules | 0.58.4: the personal inventory: pockets 4x2, bought backpacks 6x3 and 8x4; tools and parts only |
| `scripts/view/cable_box_view.gd` | view | 0.58.3 (D173): the open cable box: verlet-rope cables, pulling plugs frees or tightens knots; placeholder drawings |
| `scripts/view/backpack_view.gd` | view | 0.58.4: your backpack (from any room): pack from the stock room or under the counter, rearrange, unpack |
| `scripts/view/workshop_view.gd` | view | Hardware sandbox: free arrangement, pickup animation, rotation, fit previews, persisted profiles |
| `scripts/view/hover_card.gd` | view | Draws the fading hover card |

Screen flow: shop (`shop.tscn`) opens the cooler bench (`bench.tscn`) and the hardware bench
(`main.tscn`); both have a button back to the shop. Scene changes use
`get_tree().change_scene_to_file(...)`.

### Storage rack files (0.29.0)

| File | Layer | Purpose |
| --- | --- | --- |
| `scenes/storage.tscn` | scene | General inventory entry |
| `scripts/storage/storage_data.gd` | data | Furniture specs and storage footprints |
| `scripts/storage/storage_sources.gd` | adapter | Read-only projection of canonical owned stock, included tools and current customer PC |
| `scripts/storage/storage_model.gd` | rules | Shelf packing, rotation, transactional moves, overflow and layout snapshot |
| `scripts/storage/storage_store.gd` | state | Auxiliary layout save via SafeStore; future-version guard |
| `scripts/storage/storage_view.gd` | view | Rack/drawers/tool board, hover, drag and expansion |
| `tools/test_storage.gd` | tooling | Source/ownership, packing/save and real scene-input contracts |
| `docs/STORAGE.md` | docs | Controls, capacity boundaries and Claude handoff |

These files form an isolated feature module: model knows only data, sources only read state,
store handles layout I/O, view orchestrates them. No dependency from GameState into storage.

### Night workshop files (0.30.0)

| File | Layer | Purpose |
| --- | --- | --- |
| `scripts/night/night_session.gd` | state bridge | Inactive job manifest, active GameState.job, PC identity, safe switching/recovery |
| `scripts/night/night_diagnostics.gd` | rules | Pure non-completing temperature/boot/parts/fps report |
| `scripts/night/paste_snapshot.gd` | sim adapter | Exact float32 paste-field JSON persistence and validation |
| `scripts/night/night_screen.gd` | view helper | Shared label/button/navigate helpers for the testing bay, the tool shop and the monitor (was the Activities hub until 0.52.0) |
| `scripts/rooms/room_view.gd` | view | A room: art + hotspots; placeholders without art; F3 outlines; dawn closing; go/open/later actions (0.53.0, D161) |
| `scripts/rooms/hotspot.gd` | view | A clickable spot the artist drags over the art (action, label, art hint; @tool so it shows in the editor) |
| `scripts/rooms/room_art.gd` | view helper | Finds room pictures (art/rooms/) and customer portraits (art/customers/) |
| `scripts/rooms/counter_room.gd` | view | The counter, the main screen: doors, till, ticket clipboard, phone, catalogue, shutter (end night), the morning's customers one by one |
| `scripts/rooms/workshop_room.gd` | view | The workshop: repair bench, hardware board, monitor, testing bay, stock room door |
| `scripts/rooms/outside_room.gd` | view | Outside: the shop door, the van (salvage), later spots |
| `scripts/rooms/under_counter_view.gd` | view | Under the counter: a 20 × 10 grid for parts, tools and PCs, shared with the stock room's layout (0.55.0, D162) |
| `scenes/under_counter.tscn` | scene | Under the counter |
| `scripts/rooms/legacy_redirect.gd` | view | Retired screens (Activities hub, morning report) continue at the counter |
| `scenes/rooms/counter.tscn` | scene | The counter: Background + hotspots (edit in the Godot editor; docs/ROOM_ART_GUIDE.md) |
| `scenes/rooms/workshop.tscn` | scene | The workshop: Background + hotspots |
| `scenes/rooms/outside.tscn` | scene | Outside: Background + hotspots |
| `art/rooms/README.md` | art | Where room pictures go (counter.png, workshop.png, outside.png) |
| `art/customers/README.md` | art | Where customer portraits go (by person id or profession); 0.57.3: Mara and Relu's approved sprites, shown at 2x |
| `art/props/README.md` | art | 0.57.3: loose objects drawn over a room (the clipboard, the customer PC), pixel art at 2x, user-approved |
| `art/storage/README.md` | art | 0.57.3: storage pictures per item and quarter turn (comic-style parts 1:1, pixel PCs/tools at 2x) |
| `art/drafts/README.md` | art | 0.57.6: review-only drafts, never loaded (`.gdignore`); Batch C (ART-14 to ART-18): approved 25 Nov 2026 except the ART-16 pixel tools (rev 2, pending) |
| `art/hardware/README.md` | art | 0.57.8: approved close-up hardware (case, board, parts, inspection pictures, clue overlays) |
| `art/bench/README.md` | art | 0.57.8: approved repair-bench layers (dust, paste stage, fan) |
| `art/tools/README.md` | art | 0.57.8: approved pixel-art bench tools with 24 pre-turned frames, hose, clamp, bin, cloth |
| `art/ui/README.md` | art | 0.57.3: close-up skins (the ticket clipboard), pixel art at 2x |
| `art/drafts/laptop/README.md` | art | 0.59.1/0.59.2: the laptop drafts; revision 1 approved and installed, revision 2 (tower scale) pending |
| `docs/CABLE_BOX_DESIGN.md` | docs | The cable box (D173): a movable, openable box whose loose cables tangle when moved; physics untangling; shop helpers; "you lost my cable" customers. Not built |
| `docs/PART_TESTS_DESIGN.md` | docs | Brief for the per-part goofy tests that replace the quick/long tests (D162, Codex, 0.58.0) |
| `docs/ROOM_ART_GUIDE.md` | docs | For the artist: replacing room art and moving hotspots in the Godot editor (0.53.0) |
| `tools/test_rooms.gd` | tooling | Rooms: every hotspot's action and art hint, placeholders vs art, native walking between rooms, counter objects, 06:00, the morning's customers, retired-screen redirects (0.53.0) |
| `scripts/night/workshop_hub.gd` | view | PC picker, collection request and diagnosis report |
| `scripts/night/repair_view.gd` | view adapter | Existing bench with workshop return and lever-driven paste commit |
| `scripts/night/hardware_view.gd` | view adapter | Existing shop-stock sandbox, return to workshop |
| `scripts/night/salvage_view.gd` | view adapter | Existing dump physics, return to Activities |
| `scenes/activities.tscn` | scene | Retired Activities hub: redirects to the counter (0.53.0) |
| `scenes/night_workshop.tscn` | scene | PC selection and diagnostics |
| `scenes/night_bench.tscn` | scene | Night repair route |
| `scenes/night_hardware.tscn` | scene | Night stock sandbox route |
| `scenes/night_salvage.tscn` | scene | Dump accessed from Activities |
| `tools/test_night_workshop.gd` | tooling | Multi-PC progress, save/recovery/ownership and scene contracts |
| `docs/NIGHT_WORKSHOP.md` | docs | Controls, manifests, coordination and limitations |

## 6. Data contracts

**Component** (`ComponentData.ram_stick()`): `id` String, `category` String, `display_name` String,
`short_label` String, `connector_type` String (e.g. `DDR4_DIMM`), `footprint` Vector2i in cells,
`details` Array of `[label, value]` pairs for hover cards.

**Board** (`ComponentData.demo_board()`): `id`, `display_name`, `size` Vector2i, `rows` Array of
Strings (`#` = board cell, `.` = cutout; one string per row, `size.x` characters each), `connectors`
Array of connector dictionaries. `PlacementRules.validate_board()` returns a list of problems.

**Connector:** `id`, `label`, `short_label`, `type` (must equal the component's `connector_type`),
`origin` Vector2i, `footprint` Vector2i, optional `allowed_rotations` Array of ints. Connectors must lie
entirely on board cells and must not overlap.

**Facing:** int 0 = Up, 1 = Right, 2 = Down, 3 = Left. Odd facings swap a footprint's width and height
(`PlacementRules.rotated_footprint`). A connector without `allowed_rotations` accepts all four.

**Placement result** (`PlacementRules.check_placement(board, component, rot, cell, occupied)`):
`{ok: bool, connector_id: String, label: String, message: String}`. Checks run in this order: off grid,
cutout, no connector, wrong type, wrong size or orientation, wrong facing, occupied.

**Job** (`GameState.job`): `id`, `customer`, `complaint`, `state` ("open" or "done"), `cleaned` bool,
`dust` Dictionary (zone id -> share removed, 0..1; `cleaned` is true only when every zone is at least `DustZones.CLEAN_AT`, and is recomputed, never set by hand),
`paste_grade` String ("" = none, else PERFECT, GOOD ENOUGH, MESSY, BALD SPOTS or TOO LITTLE),
`paste_coverage` float, `paste_overflow` float, `temp` float (0 = not checked), `payout` int.
0.15.0 adds `paste_done` bool (Complete repaste was pressed on a PERFECT or GOOD ENOUGH result; the final
check counts the paste only then), `paste_material` String (`thermal` or `toothpaste`) and `scams` Array of
Strings (currently only `toothpaste`; recorded, consequences not simulated). A save without `paste_done`
counts a stored grade as a completed thermal repaste. `GameState.can_complete_repaste()`,
`GameState.complete_repaste(material) -> {ok, cost, message}`; `set_paste` and `clear_paste` reset `paste_done`.

**Paste material** (`PasteMaterials.material(id)`): `id`, `label`, `cost` int, `heat_penalty` float (C added
by the final check once completed), `yield_scale` and `mobility_scale` floats (how the paste flows under
pressure in `PasteSim.step`), `scam` bool. `PasteSim.material` holds the id in the syringe.

**Save file** (`user://nightshift_save.json`): `save_format` int, `game_version` String, `money` int,
`upgrades` Dictionary (id -> true; currently only `square_cloth`), `job` Dictionary. Before 0.5.1 the format was stored as `"version": 1`; the loader still accepts that.
Unknown job keys are ignored and missing keys take defaults. Saves from before 0.7.0 with `cleaned: true`
and no `dust` key load as only the `cooler` zone clean. `upgrades` is additive, so SAVE_FORMAT stays 1.

**Dust zone** (`DustZones.zones()` returns an Array of these): `id` String, `label` String, `rect` Rect2 (local to
a `DustZones.AREA_SIZE` drawing area; the bench screen places that area), `bundles` int, `temp_penalty` float (C
added to the final-check temperature if the part is left fully dusty). `DustZones.CLEAN_AT` = 0.95. Zone ids:
case_fan, cooler, motherboard, gpu, psu, front_filter.

**DustSim API:** `setup(zones, origin, seed)`, `reset()`, `step(delta, tool_id, tool_pos, tool_vel, active)`,
`removed_fraction(zone_index)`, `remaining_fraction()`, `shake_off_zone(zone_index)`,
`apply_progress(zone_index, fraction)`, `clear_all()`, `zone_count()`. A bundle is a chain of 3 to 14 nodes
with a grip; states `STUCK`, `LOOSE`, `GONE`; tools `TOOL_VACUUM`, `TOOL_BRUSH`. Per-bundle arrays are named
`b_*`; `shown` holds node positions to draw. The vacuum only pulls; the brush only lowers grip (to 20%).

**PasteSim API:** `clear()`, `deposit(cx, cy, volume)`, `wipe(cx, cy, radius, strength, square = false) -> float`
(amount removed; `square` uses the larger of the x and y distances), `step(yield_h = YIELD_H) -> float`,
`yield_for_pressure(p)` (static; 0.25 at p 0 down to 0.01 at p 1), `measure() -> {coverage, overflow}`,
`evaluate() -> {coverage, overflow, volume, grade, message, tone}`, `gauge_text()`, `gauge_tone()`.
Grid is 51 x 51; the CPU covers cells 8 to 42 on both axes.

**GameState additions (0.7.0):** `dust_fraction(zone_id)`, `set_dust(fractions)`, `parts_clean_count()`,
`has_upgrade(id)`, `buy_upgrade(id) -> bool`, `UPGRADE_PRICES`. `mark_cleaned()` was removed.

**Mount minigame** (state in `mount_session.gd`, input in `bench_view.gd`, drawing in `paste_renderer.gd`): hold left mouse over the socket or Space to raise pressure
(+0.45 per second), release to lower it (-0.9 per second); each 60 Hz tick runs 3 paste steps at
`yield_for_pressure(pressure)`; 10 s limit (`MountSession.MOUNT_TIME`); Enter or "Secure cooler" finishes early; the grade comes from `evaluate()`.

**Where the numbers live:** physics constants at the top of `dust_sim.gd` and `paste_sim.gd`; per-part dust counts and penalties in `dust_zones.gd`; fan RPM and wipe-cloth constants at the top of `bench_view.gd`; mount-minigame constants at the top of `mount_session.gd`; economy
and final-check constants at the top of `game_state.gd`. All are demo values.

## 7. GDScript conventions (Godot 4.7.2)

- Indent with 4 spaces, never tabs. Godot's own editor inserts tabs by default, so if you edit these
  files inside Godot, use its Edit menu to convert indentation to spaces before saving.
- Type every variable and function signature. Preload other scripts into `const Name = preload(...)`.
- Pure logic is `static func` where possible so it can be checked without a scene.
- Connect signals with `.pressed.connect(callable)`. Build UI in code; keep layout numbers as constants.
- Avoid variable names that shadow engine classes or built-ins.
- Keep one responsibility per file (section 4). Do not put rules or physics in a view.

## 8. Verification rules

- Claude's original sandbox had no Godot; Codex review used Godot 4.6.3, not the user's real version 4.7.2. `tools/check_project.py` is a hygiene check, not a test. (Since 0.12.3: the Actions workflow runs the real tests on 4.7.2; first green run on 0.12.2.)
- On any machine with Godot 4.7.2: open the project, press F5, read the Output and Debugger panels,
  and click through every screen you changed. Report the exact red error text with file and line.
- A contributor who cannot run Godot must say so in the changelog entry.
- Never mark a task complete on the strength of reading code alone.

## 9. Handoff template

Copy into the changelog's Unreleased section, or send with a finished branch.

```
Outcome:
Files changed (A/M/D/R):
Decisions proposed (not approved):
Checks actually performed and results:
Godot run? (who, which version, result):
Known failures and assumptions:
Exact next action:
```


## 0.8.0 contracts and checks
GameState job gains additive layout (tower default). save_path defaults to SAVE_PATH; test suite temporarily uses a separate path. Save format remains 1; old dust fractions migrate without resetting money or completed state. DustSim adds b_remaining (per-bundle residual weight); apply_progress restores fractional weight, eliminating upward rounding on repeated reload. Weight is not a new saved array; per-zone fractions remain the contract.
PCLayout.profile(id) returns case size/depth, board data/origin and fan/PSU/filter logical rectangles. display(model, area) returns uniform cell size/origin/case_rect; cell_rect/board_rect/connector_rect project cells to view coordinates. LayoutRules.validate checks board geometry/case containment and case-part versus board overlap. Data does not depend on the rules layer. This prototype locates display helpers in the data module as pure transforms, without input/drawing; a future geometry layer can separate them if needed.
PlacementRules.check_placement now optionally takes case_depth (-1 skips height gate); component height defaults to 0. Malformed row arrays fail validation before cell indexing. Hardware retains one RAM and view-local installed state. Drawer uses independent DRAWER_CELL; installed parts use shared board/case cell scale.
PCRenderer draws cell layout/components from shared geometry and existing dust-zone rectangles. Bench still coordinates cleaning/paste/mounting; further extraction is not done. Case-profile buttons are preview-only and reset RAM trial state, not saved part purchases.
Run python3 -I tools/check_project.py, then godot --headless --path . --script res://tools/test_regressions.gd . Actual review engine: 4.6.3; test target remains 4.7.2. Test suite bypasses human tool work to verify payment state paths and writes only its dedicated regression_test_only.json; no claim of a full human repair session.


## 0.9.0 contracts
DustZones.zones adds specks counts and two covered_by zones (under_cooler/under_gpu); AREA_SIZE is now620x400 to make room for the service tray. DustSim represents a speck as b_n=1 and a bundle as b_n>=3, with the same exact fractional progress accounting. Drawing must not call draw_polyline on one node. set_blockers(Array of id/rect) caches corners and protected zones; is_hidden and has_access enforce access for rendering/tools. translate_zone moves surface positions when parts move. This is not rigid-body collision or free-air dust simulation.
ServiceAccess.setup(zones,origin,saved_ids), begin(point), move(point), finish(point), current_rect(id), set_removed(id,bool), removed_ids(), blockers(). Only GPU/cooler are supported; tray and original mounts are fixed snap destinations. Controller does not read input/draw/save. Bench supplies mouse-event positions, projects part offsets into dust, and persists removal on committed drops. Preview dragging is not persisted. Surface dust translates only when offset changes; blocker cache refreshes only when installed-state changes.
PCRenderer.draw_pc gains optional part_rects dictionary, skipping covered_by zones as physical pieces; renderer receives actual tray/drag positions. GameState job adds dust_schema=2 and removed_parts array; SAVE_FORMAT remains1 for additive fields. Loader validates part ids and migrates old fully clean saves' hidden zones to clean. Refit gate added to final check without changing PAYOUT/START_MONEY/UPGRADE_PRICES. Refitting cooler through mounting saves its new state/result together. General full-PC installation still absent.
Regression suite96 checks in Godot4.6.3, target4.7.2 still unverified. Scripted20.45s clear excludes access restrictions/disassembly and human pointer travel. Changelog records actual final checks. No broad physics redesign was made.


## 0.10.0 contracts
DustPick.step(delta,part_id,active,forced_roll=-1) returns{} until a stroke completes, then{part,damaged}. reset() cancels elapsed hold. Target changes/releases reset progress; one roll per completed stroke, max one action per tick. Seedable RNG and forced rolls are for tests, never player UI. View only supplies an eligible installed/unbroken part with trapped dust on an open ticket. DustSim.trapped_count(id) includes remaining one-node specks; pick_extract(id) removes one protected clump via existing exact-weight accounting. It is an explicit risky-tool exception; vacuum/brush access rules are unchanged.
ServiceParts.option(id,tier) returns label,cost,performance,heat_penalty or{} for unsupported input. Only cooler/gpu and similar/budget are accepted. Job adds broken_parts:Array[String] and service_replacements:Dictionary[id->tier]. Loader defaults missing fields and filters malformed containers/unsupported values; save format remains1, additive compatible fields. GameState.damage_service_part(id) and replace_service_part(id,tier) return bool; damage requires open job, replacement requires damaged/removed supported part and sufficient cash. Purchase deducts once, clears broken/removal flags, records tier and clears cooler paste. Final check rejects broken parts and adds the known cooler penalty; functional lower-spec parts can pass and are reported. Paid tickets cannot gain service damage or purchases. Full PC identity, inventory ownership/history and customer consequences are future work.
Bench coordinates tool eligibility, saved transactions, panel input gating and visual access geometry. Panel overlays use an opaque style to avoid text merging with drawn progress bars. Shop shows downgrade notes on successful checks too. Prices/quality/risk are demo tuning. Do not treat GPU specification as a measured benchmark.


## 0.10.0 free storage contracts (same unreleased delivery)
ComponentData.drawer_stock() returns two uniquely identified instances of existing demo RAM plus a generic8x1GPU, not a release catalogue. GridInventory.setup(board,depth,saved={}) restores known items with validated location/cell/rotation and safe default packing for malformed data. items hold part,location(drawer or connector ID),cell(Vector2i),rotation. begin(index),rotate(step),store(cell)->bool,install(cell)->placement result,cancel(),occupied(exclude=-1),footprint(index),can_store(index,cell),snapshot()->JSON-safe dictionary. Occupancy excludes held item; failed stores retain it until view cancels. Snapshot during dragging uses the pre-pick committed record. Installed cells serialise canonically to[0,0] because connector ID sets actual position. Logical rule state must not depend on animation position.
PartMotion.snap(point,rotation),step(delta,target,rotation,held) stores center,velocity,angle,lift. Critically damped closed-form follow with capped visual delta; no physical collision or throw. View draws pieces last when held; previews storage bounds/occupied footprints and valid socket hints. Storage uses its own30px cells; case and board still share fitted cell size. job.hardware_trial maps profile ID->snapshot; GameState validates the outer dictionary, controller validates inner records. Scene/profile exit commits only last valid arrangements. No repair job parts or cash are changed. Current file map descriptions of single-RAM view-local storage are historical and superseded by this contract.


##0.11.0 contracts (supersede prior sandbox-only storage)
TableBody.launch(point,speed,half_size,angle=0),step(delta,bounds),extent() model 2D plane plus vertical height/velocity. Substeps<=1/120, elapsed budget capped0.25; bounds reflect outward velocity, rebound angular motion if rotated extent cannot fit. Impacts are counted. Tiny velocity/height settles inactive. Edge side is captured before float-vector clamping; never compare rounded clamped position against double boundary to detect an impact. No body-pair collisions/damage.
BrushShape.step(delta,velocity,contact),roots(),tips() generate13 bending spring bristles; ToolRig.IDS vacuum/brush/pick/cloth/syringe use PartMotion plus TableBody. select(),park(),begin_throw(),release_throw(),step(),hit(),contact(). Physics never reads input/draws. View uses actual tool tip/velocity and transformed bristle tips. DustSim.brush_contacts restricts loosening to within8px of tips after broad-phase/access checks; empty contact arrays retain previous API behaviour for direct sim checks. visible_count() reports remaining unhidden groups. transform_zone(index,old_center,new_center,angle_delta) carries surface nodes with service part pose. ToolRenderer draws shared geometry; PCRenderer.draw_pc adds optional poses(center,angle,shadow) for movable part geometry. Bench tracks pose/motion separately from logical mount/tray state and can pick a thrown part at its actual position. Modal panels suppress use.
GameState adds top-level player_inventory:Array[uid,kind,tier,owner,condition],inventory_layout:Dictionary[uid->placement],inventory_sequence,ticket_sequence. inventory_components() returns current known parts; stock_available(uid)/stock_count(kind,tier) exclude installed hardware stock. buy_service_stock(kind,tier) checks money AND physical capacity, creates unique UID, normalises grid and charges once. fit_inventory_part(kind,uid) consumes exactly one available matching working player item, assigns uid to customer job, clears broken/removal and preserves broken original as customer-owned record. replace_service_part(kind,tier) finds first eligible UID and delegates; it no longer buys/charges. Stock seed is once in new_game or missing-field legacy migration, never on an empty saved array. Valid records are filtered/deduplicated on load. SAVE_FORMAT1 remains additive. Existing payout/cloth prices unchanged.
GridInventory.setup(board,depth,saved={},stock=null) uses demo samples only when stock==null; explicit[] means genuinely empty. Hardware view passes current player stock and shared inventory_layout, not per-profile duplicated stock; old snapshots migrate once from active repair layout when shared field absent. Flight reserves old committed record; re-grab/settle/cancel preserves identity. Settlement tries nearest valid cell with selected rotation, or restores prior valid orientation if needed; exit settles before save. Resets arrange owned stock without restocking. Customer PC general storage/assembly remains future work.
Job adds service_table_positions(id->{center:[x,y],angle}),removed_component_records and service_replacement_ids. start_repair_ticket increments ticket id, creates explicit fresh dust0 per zone and preserves global stock/money/upgrades. It replaces trial work, not a full intake queue. Bench caches loaded_job_id and skips stale _save_dust when job id changes; saved service positions are reconstructed only for removed parts. Never overwrite legitimate clean progress on every scene entry. Free tools/flight velocities are intentionally not persisted. Future atomic-save/full-type-validation work remains.

## 0.11.1 structure (behaviour-preserving split)
`MountSession`: `start()`, `finish()`, `step(delta, pressing, paste) -> bool` (true when time ran out), fields `active`, `pressure`, `time_left`.
`PasteRenderer`: static `refresh_image`, `draw_stage`, `draw_panel`. `CleaningRenderer`: static `draw_dust`, `draw_panel`.
`UiStyle`: `label`, `bar`, `COLOR_TEXT`, `TONE_COLORS`. `SaveStore`: `write(path, data) -> bool`, `read(path) -> Variant` (null if missing).
`bench_view.gd` keeps the member names the regression suite uses (`dust`, `access`, `tools`, `holding`, `wiping`, `PASTE_ORIGIN`, `PASTE_CELL`, ...). Do not rename them without updating `tools/test_regressions.gd`.
Renderers are static and take the canvas as an argument, like `pc_renderer.gd`; they must not read input or change state.
Since 0.41.2 the replacement panel, service-part drag, input handling, interface building, cleaning and thermal behaviour live in the `bench_*.gd` helpers. Their state still lives on the bench, so the suite reaches the same members. **How the helpers work:** each holds `bv`, the bench node, and reaches every bench member through it (`bv.paste`, `bv._set_status(...)`). The bench keeps a one-line wrapper per moved method with the old name, so tests, signal connections and the night `repair_view.gd` overrides (`_finish_mount`, `_step_paste`, `_save_dust`, `_new_ticket`, `_material_charge_note`) still work; inside a helper, calls to those overridable methods go through `bv.` so the override is honoured.

## 0.11.2 save safety
`SaveStore.write(path, data)` writes `<path>.tmp`, reads it back, keeps the previous save as `<path>.bak`, then moves the new file into place. `SaveStore.read(path)` returns the first of `path`, `path.bak`, `path.tmp` that parses to a Dictionary, else null. Save format is unchanged. Field-by-field validation of what is inside a save is still `GameState.load_game()`'s job and is not complete.


## Automated tests (0.12.1)
`.github/workflows/tests.yml` runs on every push to GitHub: the hygiene checker, then `tools/test_data_schemas.gd`, then `tools/test_regressions.gd`, on Godot 4.7.2 downloaded from the official `godot-builds` releases. The Actions tab shows green (all passed) or red (open the failed step, read the log). It was written without being run; the first run may need a fix to the workflow itself.

When you add a new kind of data, or a new key to existing data, add it to the schema tables at the top of `tools/test_data_schemas.gd` in the same change. An unexpected key is reported as a problem on purpose: it catches typos.

Done in 0.41.2: the split into five helpers (bench_view.gd 1482 -> about 610 lines). Still queued: one controller script per tool, and moving bench state into the helpers that own it.


## 0.16.0 contracts — start menu and hose

`GameState.new_game(persist: bool = true)` resets in-memory state and normally saves; `_ready` uses `false` only when there is no readable save. `has_saved_game() -> bool` uses the existing SaveStore primary/backup/temp recovery. `load_game()` still restores validated data. Starting the app/title never manufactures a save. New/Load enter the existing shop; the shop's Main menu saves and returns. Achievements has no unlock/progress system yet. SAVE_FORMAT remains 1.

`ToolRig.set_hose_obstacles(pieces, fitted)` keeps resting/low component housings and excludes tools/held parts; housings pass `corner_radius: 0.0`. `HoseSim` checks link interiors as well as points; drawing uses those collision-tested links rather than a spline cutting through corners. `nearest_point` tests along links. `hose_clamp` stores a session-local pinned point; `release_hose(drop_point = Vector2.INF)` optionally parks it if the carried section reaches CLAMP_POINT, `unclamp_hose()` releases, and any re-grab releases the previous clamp. The clamp never changes inventory or ownership. Tool selection releases a live hand grip while preserving an already parked clamp.

Controls: Shift + right-drag hose (or right-drag with empty hands); drop into CLAMP_RECT; empty-hand click releases. Held-tool right-drag takes priority over the hose. Keyboard/menu buttons retain their existing role. CI now also runs `tools/test_start_screen.gd`.


## 0.17.0 contracts — travelling dust and movable fixture

`DustSim` adds a zero-spawn `case_interior` zone (ninth progress row). `b_zone` is the current physical area, `b_launch_zone` identifies the surface at the start of a flick. `_move_zone` transfers remaining mass and area membership while preserving total dust and removed mass. Empty areas are clean; moved dirt can re-dirty an area. Attached component dirt moves with parts; TOSSED dirt does not. Case bounds come from PCLayout via the case_interior region; extracted component surfaces retain tray confinement. Installed GPU/cooler catch crossing dust into their covered zones; filter catches it with its grip scale. These rules do not implement fan-driven airflow.

`DustSnapshot.capture(dust)` stores version 1, full records, zone weights and removed mass. `restore(dust, saved) -> bool` validates every record/finite coordinate, area membership, count, geometry range and conservation before modifying the sim. JSON integer-valued numbers are accepted. Invalid/absent snapshots leave fractional recovery available. `GameState.set_dust(fractions, physics = {})` stores additive job.dust_state; callers using only percentages intentionally clear the snapshot. SAVE_FORMAT remains 1, with new default case_interior=1.0 for old saves. Initial/reopened/reset benches share `_initialize_dust`; geometry is established before physical-state restoration.

`zone_done` is recalculated as dust moves, and saving uses actual fractions rather than overwriting them with 100% for a cached flag. No automatic shake-off deletes particles at the quality threshold. Dislodged dirt is saved while moving even without continued tool input. Vacuum may collect tossed dust immediately; stopping suction makes loose dust settle rather than vanish. Only vacuum/pick extraction removes real dirt (pick remains the approved controlled access exception).

`ToolRig.clamp_position`, `clamp_rect()`, `begin_clamp_drag(point)`, `move_clamp(point)` and `end_clamp_drag()` own session-local clamp placement. Whole fixture stays in TABLE, outside clamp_pc and DustBin.RECT, with reach checked when occupied. Right-drag moves it; empty-hand left-click unclips the hose. Selecting a tool ends a fixture drag. Rendering consumes current pose/blocked flag. CI runs test_dust_flow.gd in addition to existing suites.


## 0.17.1 input correction

`bench_view._input` keeps the left press alive (`holding`) after a physical tool pickup, including cloth/syringe picked up outside the CPU area. The same press can pick up a tool and begin its stroke; ordinary release stops use. Explicit Move parts mode routes left press/release to component dragging before resting-tool hit tests, so a parked tool over a GPU/cooler cannot change the mode instead of selecting the component. No dust constants/save fields changed.

The recording-led regression first failed 7 of 11 checks on unchanged 0.17.0. Expanded tests cover both cleaning tools, cloth/syringe rack pickup, and each removable component's remove/under-dust cleaning/refit sequence. CI runs test_bench_interactions.gd. This supersedes the earlier inability to reproduce an undifferentiated first-entry report: the concrete drop/pickup gesture now reproduces it.


## 0.18.0 contracts — tails, clamp gestures and mounting hands

`DustSim.tail_nodes(b)` derives a partial protruding chain from existing hidden dirt and its blocker bounds. At most three chains per installed part are represented, prioritising multi-node bundles, then small specks when only specks remain. No new mass/save field is created. `_step_tail` allows precision vacuum extraction only outside housings and within TAIL_REACH; TAIL_PULL/TAIL_GRIP make it slower than exposed dirt. Removal credits actual hidden mass once and feeds the existing hose/bin path. Normal hidden-center access remains blocked; brush cannot erase tails. Drawing consumes these nodes/stress and shows a trapped count.

BASE_LENGTH=560 and LONG_LENGTH=760 are provisional retuning, with existing stretch limit retained. Tests use actual tower/compact case geometry, obstacles, bounds and nozzle rotation to verify the far-left corner is just reachable. Upgrade ownership/cost is preserved; an owned longer hose still increases reach.

View-level clamp_button/clamp_press distinguish a stationary left click (unclip on release) from a drag (move) for either mouse button. The sim still enforces full-footprint case/bin exclusion and occupied reach. Quick releases apply the final pointer position; selecting tools/stages cancels captured fixture input. Replacement-stock button is below the worktable to avoid clamp overlap. This is session-local arrangement, not a save migration.

Mount start parks tools. Right-drag put-down is permitted throughout mounting, including zero time_left while mount.active awaits the lever, and in paste after entering from parts mode. It does not finish/reset the mount or produce a grade. D52 completion and D57 physical lever remain intact. Cooler presentation redesign remains a proposal in DESIGN_PROPOSALS section 6.

## 0.19.0 contracts — silent feedback and hose recovery

AudioFeedback is a presentation service depending only on AudioCues data. Views call request(owner, cue_id, context) for one-shots and set_loop(owner, cue_id, enabled, context) for continuous activity; stop_owner on stage/tree exit. Signals carry deep-copied contexts. Weak owner references clean orphan loops; cooldown/history storage is bounded. Six buses exist, but no AudioStreamPlayer, sample loader or playback adapter exists. Sim/rules/state must never call this service. Exact cue catalogue/context semantics and future plan: docs/AUDIO_DESIGN.md.

DustSim.last_brush_contacts resets each step and counts actual contacts, enabling truthful brushing feedback. Bench loop activity is rebuilt per physics step; vacuum motor requires active tool and bin capacity, particle layer carries load, paste/cloth require CPU contact, fans carry RPM. View button and physical handling hooks cover other screens. Persistent vacuum_status derives from actual DustBin.fill independently of transient tool status; empty action is disabled only for an empty bin.

HoseSim._untangle reverses intersecting link subsequences with reset history, preserving endpoints and restoring pin identity. A rare pinned fold is reseeded into outward arcs around the fixed pin, projected outside obstacles and untangled again. ToolRig reserves segment*pin length for the bin side of a pinned hose. self_crossings() supports deterministic rapid-movement regression. This is a pragmatic tabletop recovery, not a 3D knot solver. Human judgement of sudden recovery movement remains needed.

## 0.20.1 test policy

See docs/TESTING.md. Pure Markdown plus version-only metadata runs hygiene and scope tests; other changes retain all seven required Godot suites. Bench/data/geometry or playtest-driver edits retain the full matrix; other runtime edits use --smoke. The pending-contract report is deliberately non-blocking while the existing D57/highlight bugs await Claude; promote it after fixes. No production contract or save format changes.


## 0.22.1 performance contracts

User-authorised scoped performance pass; Claude retains Phase 2 hot-file ownership. Only bench_view
integration changes, for cross-review before step 7. See docs/PERFORMANCE.md for measurements/limits.
HoseSim sleeps with an unchanged pin too; endpoint displacement accumulates while asleep. Pin target,
anchor, length, reset and individual obstacle geometry changes wake before solving. No solver iteration,
tug, collision or untangling formula changes. sleeping/solver_steps are diagnostic, not saved.
PasteSim.revision invalidates measure() caching; deposit/wipe/flow/clear call mark_changed(). Any future
bulk restore/direct h write MUST call mark_changed(). measure() returns a separate dictionary.
PasteRenderer texture-local stamp includes sim/image identity, revision, material and both overlay flags;
external modification/reuse of a texture must remove its paste_stamp metadata or call refresh on a new
texture. No global growing cache. Diagnostics count scans/uploads; they are not save data.
BenchBackdrop.configure must be called on stage/profile/area/background changes. Dynamic draw_pc can
retain its static drawing by default for other consumers; bench passes false. Bin UI key includes rounded
percent, full state and exact empty state; paste UI key includes mount/wiping/done/completion eligibility
and resets on stage entry. Keep external control changes in sync with these keys.
Eight required suites; new performance tests check correctness rather than host-dependent speed limits.
Quick profiler uses disposable saves; it measures full snapshot+safe write, without altering save safety.


## 0.26.0 standalone salvage contracts

Codex (GPT 6.1 Sol, model id gpt-6.1-sol), ChatGPT Work, 14 November 2026. D98–D102 and the
salvage specification reconcile unmerged design PR #31 with Claude's customer D92–D97. The new scene
is reachable through start_view._on_salvage(); New/Load behaviour is unchanged. No hot files edited.

SalvageSession.shared_demo() retains only in-memory demo state through menu navigation; Reset replaces
it and app exit loses it. No autoload, JSON write, campaign clock/day/stock/customer integration exists.
Session fields: day/remaining/car/site/reserve, per-site piles/cycles, per-car grids/cargo, demo shelf,
effort/held/original/rotation and pause. depart() reserves and charges travel; next_night() only on map.
start_effort(uid,grab/open),step(),cancel_effort() charge partial effort once, with no idle wall-clock
charge. Moving uses sampled motion plus final-drop distance so instant release cannot teleport for free.
Unfinished/cancelled moves restore the committed record; pause/focus loss is safe. Return charges its
reserve once. Overtime policy remains open; the demo refuses new effort that cannot preserve return.

CargoGrid keeps committed placements while held; failed/cancelled drops restore rotation/position.
A successful claim removes the same UID from the site's map/order; a PC moves its hidden child records
into packed_children with it. Unpacking moves them into the current site, never resurrecting an old-site
copy. Opening clears installed child references, reveals those records and marks a stripped PC incomplete
with zero rated output. Separate cars cannot claim one another's cargo by UID. unload() moves records
once to the isolated shelf, never into player_inventory. Source UID carries site/cycle identity.

Site piles generate from site/cycle seed; opening containers does not roll loot. Same-session re-entry
keeps reveal/positions/removals; a due cycle replaces that site's abandoned objects while cargo/shelf
remain separate. No refresh runs mid-visit in the current demo. Objects use layer occlusion, weighted
follow, restrained neighbour nudges/edge bounce, visual sway and sleep; no full 3D/soft-body simulation.
True working/broken condition stays hidden/untested on collection. Existing budget/similar GPU sample
power ratings are reused; no independent FPS, sales value or catalogue system is introduced.

View rewrites controls only when its state stamp changes; drawing stays dynamic. It emits existing
AudioFeedback handling/UI events but adds no sounds/playback. Nine required suites; salvage suite prints
an idle CPU observation without a host timing gate. Claude owns future clock/save/stock/PC adapters.


## 0.27.0 native salvage physics (supersedes 0.26.0 motion)

Codex (GPT 6.1 Sol, model id gpt-6.1-sol), ChatGPT Work, 14 November 2026. D103 authorises this trial.
SalvageBody is a native RigidBody2D; _integrate_forces applies capped grip forces/soft rotation without
setting body transforms every drag frame. Primitive shapes, low bounce, friction/damping, sleep and
selective CCD keep the pile bounded. Open boxes/PCs replace their solid collider with three walls;
opened bags become flat light bodies. Hidden pre-generated contents become separate bodies once.

SalvagePhysics is scene-owned (physics layer/mask 128), contains static matching rim/floor/bounds and
UID->body mapping. sync creates/removes/configures bodies from current visible item records/held cargo;
capture copies pose/velocity/nearest grid orientation back to records. No Node reference is saved in
Session. Physics queries select actual shapes, not drawing rectangles. Grip of committed cargo uses a
transient body at the sorting transfer point; failed/cancelled cargo edits remove it before capture can
corrupt the committed placement. World cancellation releases at the physical pose, never restores an
old now-occupied pose. Rim clearance uses actual rotated bounds before a trunk claim.

Session.physics_mode means the engine owns motion; pure logical tests still exercise direct placement
commits without a world. step only advances effort; native gripped distance charges charge_motion once.
No manual pile stepping/nudges or percentage occlusion remain. No-space/exhausted-work handling does not
award items or consume the reserved return. Pause freezes native bodies and preserves velocities for
resume. View departure/return/menu/focus changes coordinate sync/capture and native-node cleanup.

Ten required suites: pure salvage rules plus native-frame tests. Optional stress profiler times the
physics_frame→process_frame wall phase, not just view callbacks or the coarse Performance time counter.
No GPU/whole-frame claim. Same session-only/save/stock/Claude hot-file boundaries as 0.26.0 remain.


### Storage save contract (0.29.0)

See docs/STORAGE.md for version-1 furniture/placement-only JSON. No change to SAVE_FORMAT.
StorageModel.setup(sources,snapshot) reconciles ownership references; begin/rotate/cancel never
edit committed allocations; drop commits only if can_place succeeds. StorageStore protects
future-version files. No purchase/intake capacity hook yet; never silently discard overflow.
The required workflow now also runs test_storage.gd (summary name Storage).


### Night queue contract (0.30.0)
NightSession autoload follows GameState. Marker namespace hardware_trial.night_session binds run,
ticket and optional physical PC; hardware_trial.night_paste stores the physical field. Inactive tickets
live in a version-1 `<save_path>.night.json` manifest; main save owns the selected active job.
Checkpoint/readback precedes a switch; unknown/damaged manifests lock switching and preserve files.
Shop stock/money remain only in GameState. Read-only sources never seed queue items. New Game seeds
two existing-customer tickets; legacy migration retains only actual work. No root SAVE_FORMAT change.
Full recovery/order contract and ownership limitation: docs/NIGHT_WORKSHOP.md. The workflow adds
required suite test_night_workshop.gd (Night workshop); existing diagnostic rules still serve legacy
payout tests, while the new pure report never mutates customer history or completes a ticket.
## Salvage generation/weight contract — 0.31.0

`SalvagePile.generate(site, visit, seed_override = -1, identity_prefix = "")` rolls a fresh RNG
by default; an explicit seed reproduces a report. Unique session nonce/visit/seed IDs avoid collisions
with cargo/shelf records. `spawn_seed` is available for debug reports. Root hull placement accounts
for tilt, skips unsafe overflow and caps root+hidden records at Data.MAX_OBJECTS (64). Opening reveals
pre-generated IDs, bounds children inside their side of the bin/rim, and never rerolls them.
`SalvageSession.depart` now generates on EVERY successful arrival; `visit_sequence/visit_counts`
track entries. `cycles/cycle_for` remain legacy/debug period metadata only, not a refresh gate.
`SalvageData` owns fourteen collectible shapes/colours, site-specific weighted loot, labels and masses.
Heavy obstacles are excluded from SHAPES and cargo. Native heavy bodies have high friction/mass and
bounded weaker grip/torque; no static pins or artificial position locks. Existing scenario tests add
seed-matrix/layout/identity/packing and real heavy/generated-pile physics cases.

| File | Layer | Update |
| --- | --- | --- |
| `docs/SALVAGE_VARIETY.md` | docs | Current controls, new arrival rule, catalogue, weight/generation limits and review handoff |

Existing salvage module file map entries remain valid; no new runtime scripts or suite files.
No changes to GameState, bench/tool hot files, saves or campaign stock. Independent main-based PR;
leave pending inventory/night PRs and their local patches unchanged.


## Room storage module — local 0.33.0

| File | Layer | Purpose |
| --- | --- | --- |
| `scripts/storage/room_canvas.gd` | view | Draw-only Node2D under a clipped Control; no ownership/input logic |
| `docs/STORAGE_ROOM.md` | docs | Current controls, schema-2 migration, UI lifecycle boundaries |
| `docs/REVIEW_0_32.md` | docs | Claude PR #39 review, measured findings and follow-ups |

StorageModel adds can_place_furniture(id,cell), free_room_cell(), move_unit(id,cell), and optional
cell argument to add_unit. Four-by-two room bays and one-bay furniture limit capacity to eight.
Schema 2 adds room_cell arrays to units; first reserves valid positions then rehomes invalid/missing
cells, preserving shelf allocations. Store protects versions above 2. No GameState SAVE_FORMAT change.
StorageView creates all controls once; a clipped room canvas owns drawing, stable toolbar/popup
controls handle GUI dispatch. No rack selector Buttons, furniture pages or synchronous frees.
Tests dispatch native viewport mouse input through toolbar/popup, with embedded popup coordinates,
and validate choice rectangles, direct room dragging, migration and repeated interaction lifecycles.
Earlier version-1 storage contract is historical; see STORAGE_ROOM.md for the current format.


## Tool/hose feel contract — 0.34.0
ToolRig.hose_capacity is total available hose; hose.length() is deployed length. start_spool_retract
releases hose/clamp pins, parks a held vacuum and reduces deployed length while returning it. The
remaining chain stays short; _pay_out_hose feeds to capacity only under nozzle/rope/active clamp pulling. Passive/throw motion is constrained to the currently deployed length; it cannot feed the reel itself. Upgrading capacity preserves a coiled chain. Existing spool cancellation,
rope solver, clamp and hand-state rules remain. Bench instance only; no save-format change.
Brush key 1 / vacuum key 2 are input mappings, NOT renamed physics indices. Tool-buttons array stays
indexed by DustSim ids; all highlights are synchronized on accepted switch. Heavy tuning changes only
salvage data/material/force values. User directly requested these narrow feel edits; no concurrent hot PR.

| File | Layer | Purpose |
| --- | --- | --- |
| `docs/BENCH_FEEL_0_34.md` | docs | Requested behavior, tests and review handoff |


## Wave 2 first slice / 0.35.0

| File | Layer | Purpose |
| --- | --- | --- |
| `scripts/rules/software_checks.gd` | rules | Shared powered boot gate and ownership/boot-aware FPS report, no side effects |
| `scripts/night/software_view.gd` | view | Customer monitor, per-PC switch, boot/thermal/Vapor actions, bounded ticket/report panels |
| `scenes/software.tscn` | scene | Workshop diagnostic desktop |
| `tools/test_software.gd` | tooling | Native power click, per-PC save state, diagnostic/payment isolation, store/FPS and cloth fringe |
| `docs/SOFTWARE_WAVE_2.md` | docs | Implemented first slice, controls, coordination and future apps |

PC power missing/default is false; explicit saved values are retained. SoftwareChecks.boot is the
shared live startup gate for night diagnostics and legacy final check. New screen only reads
reports; GameState.buy_game is the existing purchase transaction. No new save shape or licence
scope. Scene reports are ephemeral and cleared on power-down. Future app buttons do not run tests.
Cloth pickup and drawing share ToolRig.cloth_outline, inset 1px only for pickup; wiping reach is
35 world px / 8px grid. Existing square-cloth upgrade scoring stays unchanged. CI adds test_software.


## Room/workshop route / 0.36.0

| File | Layer | Purpose |
| --- | --- | --- |
| `scripts/night/night_navigation.gd` | view | Shared named Activities Button at one top-right rectangle; owner handles save/cleanup |
| `tools/test_room_workshop.gd` | tooling | Native PC-slot drag, furniture sequence, six common exit routes, state/save preservation |
| `docs/ROOM_WORKSHOP.md` | docs | Current room-to-workshop behavior, reservations, version evidence and installation |

Storage selection resolves a fresh Sources.collect PC id to its ticket, asks NightSession to switch
and checkpoint, then defers scene entry until input is released. Invalid drops cancel the transient
hand without changing shelf allocation. The shelf footprint of the currently worked PC is only a
reservation, not another PC. No new save field/schema or change to NightSession's authority.
Navigation.attach uses ActivitiesButton/RECT on six work screens; scene cleanup runs through the
existing owners (repair dust/paste, hardware settling/stock save, salvage capture/cancel). Generic
night navigation blocks on failed checkpoints. Existing scene-specific return-to-workshop actions
remain. No hot files or WORK_PLAN.md modified by 0.36.0.


## Thermal/paste/bin contract / 0.37.0

| File | Layer | Purpose |
| --- | --- | --- |
| `tools/test_install_technique.gd` | tooling | Film and screw faults: pure rule, pickup score, hidden from the final check, save, real clicks |
| `tools/test_thermal_service.gd` | tooling | Native tab/menu/mount/retract input, obsolete UI absence, premium cooling/charge/persistence |
| `docs/REPAIR_LOOP_DESIGN.md` | docs | Design, not built: pickup, tickets, morning report, diagnosis, events (D134 to D139) |
| `docs/INSTALL_TECHNIQUE.md` | docs | Cooler install technique: the film, the screws, hidden faults and where they surface (D130) |
| `docs/THERMAL_SERVICE.md` | docs | Current controls, trial material tuning and bin-reel behavior |

PasteMaterials.IDS is canonical for menus, main-save validation and physical PasteSnapshot loading.
`super` is a new compatible string value, not a new save shape. Signed heat_penalty values apply
in both night/legacy thermal reports. Renderer color uses material ID, including the legend/cache.
Tool selection has no wipe_button; cloth/syringe are physical tools. Shared paste UI sync includes
stage and mount readiness, so mass/result changes cannot leave a stale Mount action. Menu state
refreshes only on open/selection, never per physics tick. Material edits refuse deposited layers.
BENCH_RETRACT lies inside BENCH_BIN; no BENCH_SPOOL or draw_spool remains. Raw bench input delegates
that rectangle to the native button so it cannot also vacuum, pick an item, or empty dust. Button
minimum size/theme margins are explicitly bounded to the physical bin. Internal reel state/method
names remain for compatibility; no separate spool entity. Same PR owns all hot-file changes.


## Menu navigation / 0.42.0

| File | Layer | Purpose |
| --- | --- | --- |
| `docs/MENU_NAVIGATION.md` | docs | Approved mandatory screen roles, header, modes, safe routes, Pause/Continue and future workflow |
| `scripts/night/navigation_state.gd` | UI state | Run-bound UI preferences only: whitelisted scene, per-ticket view/subview; future-version protection |
| `scripts/night/pause_menu.gd` | view | Real pause/Resume, existing sound Settings, guarded Title exit; F10/Escape layer handling |
| `tools/test_menu_navigation.gd` | tooling | Native mode/route/tab/pause/Continue and preference/save safety regressions |

`night_navigation.gd` owns header controls/rectangles. Views implement `_navigate(path)->bool`;
only a successful scene-specific cancel/save/checkpoint enters the destination. Commit redirects
legacy night_workshop links to Repair; the old service chooser is no longer a playable menu.
Hardware/repair wrappers save their own work, monitor refuses busy exit, salvage captures/cancels
custody and preserves its local pause state. No hot-file/source model/clock modifications here.

`<GameState.save_path>.navigation.json`: version 1, run id matching job.hardware_trial.night_session,
whitelisted `scene`, bounded `workbench_views` and `repair_stages` dictionaries keyed by ticket.
Unknown/corrupt/missing files fall back; newer numeric versions cannot be overwritten. Entering a
real night scene records its UI path; returning to Title retains the last activity. No per-frame
preference writes. Existing game save/manifest remain authoritative. A failed UI preference write
warns in Pause that Continue may fall back. A failed actual layout/game checkpoint blocks exit.


## Compatibility contracts — 0.46.3

Compatibility update 0.46.3 (PR #57): settlement materializes temporary fitted hardware into job.parts
before consuming stock and clearing custody. return_replacement restores the original's own flags
and retains damage on the shop record; condition="broken" stock survives load and is shown as known
damage, not a hidden fault revealed for free. PcBuild.stock_model maps legacy starter records to
existing models without changing uid. WorkReport.signature includes parts, shop_fitted and dead_slots.
The optional root save flag starter_cpu_seeded marks completed one-time CPU migration; old saves
without it retain the historical migration, while new saves never respawn a collected starter CPU.
SAVE_FORMAT remains 1 (additive optional flag, not an incompatible schema change). No new runtime files.

Recorded by Codex (GPT-6; exact deployment model id not exposed by this session), ChatGPT Work,
18 November 2026, Europe/Bucharest.


## Diagnosis contracts — 0.47.0 (session 3.4)

`job.findings` is the Findings notebook (`scripts/rules/findings.gd`): an Array of
`{kind, text, night, minute, until, sig, source, incomplete}`, kind `observation`/`measurement`/`work`,
rebuilt by `Findings.sanitize` on load (unknown kinds, empty texts and malformed stamps are dropped;
newest 150 kept). Old saves and manifests without the key simply start an empty notebook; SAVE_FORMAT
stays 1. Write entries only through `GameState.note()` (no save) or `GameState.record_finding()` (saves);
both stamp `night_number`, `night_minutes` and `WorkReport.signature(job)`. Hardware changes are logged
inside GameState's own mutators (`_note_build` diffs `Findings.configuration` before/after), so views
never write work history themselves. **Never put hidden health into a Findings text**: only what the
player was shown. `scripts/rules/diagnosis.gd` reads hidden truth and must never be called from a view,
the notebook or a future manual; it exists for tests and the 3.5 generator. Timed monitor tests check
`NightClock.fits` before charging anything. The diagnosis manual is not built (deferred by the user).

Recorded by Claude (Opus 5.5, model id claude-opus-5-5), 18 November 2026.


## Generated tickets contracts — 0.48.0 (session 3.5)

Save gains `people` (generated customers by id `pNNNN`, rebuilt by `GameState._person_from`: known
fields only, profession in regular/gamer/clueless, needs and PC sanitized; story ids are refused),
`person_sequence`, `reviews` (pickup scores, newest 20) and `world_seed` (non-zero; created when
missing). SAVE_FORMAT stays 1. Look customers up with `GameState.person(id)` or `customer_view(id)`,
never `Customers.customer()` directly, wherever a ticket's customer may be generated (load, manifest
validation, ticket window, pickup, comebacks). Mornings: `NightSession._arrivals` draws with
`TicketGenerator.rng_for(world_seed, night, slot)` only, so the same save repeats; never call
`randi()`/`randf()` in generation. `ticket_generator.gd` preloads `game_state.gd`, so GameState must
never preload the generator (rating maths live in `shop_rating.gd` for that reason). Every case passes
`TicketGenerator.check()` before it is offered; the proof reads hidden truth and is never shown.

Recorded by Claude (Opus 5.5, model id claude-opus-5-5), 18 November 2026.


## Motherboard and saved-tool contracts — 0.48.1

`job.parts.board` is a board id from `HardwareCatalog.BOARDS` or "" (= the case's default board; old
saves). Read it through `PcBuild.board_model(job)`, never directly. `job.board_out` (bool) is true only
after `GameState.take_out_board()`, which requires `board_blocker() == ""` (every part out, no shop test
parts fitted). While it is true, `fit_inventory_part`, `fit_catalog_stock`, `set_service_part_fitted(...,
true)` and `apply_bench` with anything on a slot all refuse, and `PcBuild.missing()` lists the board
first. Code that rebuilds a parts dictionary must carry `board` (see `CustomerPC.apply`). Boards are not
in `HardwareCatalog.PARTS`/`TYPES` on purpose: they are not bench drag pieces or order-panel stock.
Save gains `vacuum_state` ({bin, hose: [[t, amount]]}, `VacuumState.sanitize`); the bench restores it in
`_ready` and stores it on every dust save and when the bin is emptied. Recorded by Claude (Opus 5.5).

## Standard anti-virus contract — 0.49.0 (D157)

The monitor owns a session-local AntivirusRound and a native AntivirusPanel. The existing single
`job.infection` remains the sole infection truth; round source/watchdog rows are its UI simulation,
not another writable PC record. No saved field or SAVE_FORMAT change. A powered boot, deliberate scan,
writable checkpoint and `NightClock.fits` gate entry. Spend ten night minutes once before play;
record start/outcome on the actual clock. `Round.COST_MINUTES` is trial tuning. Interrupted attempts
retain infection and cost, discard UI-only progress, and never generate a success measurement.

Only a won round on the same scanned ticket and strain calls `GameState.clean_infection()`. Ordinary
monitor/pickup ownership, cash and parts are untouched. Completion is resolved once. Power-off aborts;
header navigation rejects while the panel exists, including completed results until Back to monitor.
Application exit aborts without curing. Shared Pause stops the child process; focus loss pauses it
unless a word prompt already freezes simulation. Native controls are built once; SEND and Enter
share submission; text_changed normalizes uppercase with caret preservation. Never rebuild the input
from a refresh tick. Tests use actual viewport events for both confirmations.

Signed: Codex (GPT-6; exact deployment model id not exposed by this session), ChatGPT Work,
19 November 2026, Europe/Bucharest.



## Part condition and testing bay contracts — 0.50.0

Stock records may carry `condition` (working | degraded | broken), `defect` (only when degraded; one per
kind, `PcBuild.DEFECTS`) and `known` ({label, notes, tests, source}, `PartCondition.sanitize_known`).
Created and reloaded records must have the same shape (B51). Never show `condition`/`defect`: views use
`PartCondition.label_text`/`describe`; `stock_available` uses `PartCondition.usable` (the player's
knowledge). `GameState.diagnosis_capabilities` counts only `known_good` spares. A fitted shop part's
condition is copied into `job.shop_condition` by `_carry_condition` at fit time and rebuilt by
`refresh_shop_condition()` on load and PC switch; the stock record is the authority. A dead first-slot
GPU/cooler is also mirrored into `broken_parts` so the existing symptoms and return path apply. Bay
actions (`inspect_part`, `test_part`, `label_part`, `scrap_part`) spend night minutes through
`advance_night` after a `NightClock.fits` check; `receive_salvage` takes `[{uid, kind, condition}]`.
Recorded by Claude (Opus 5.5).

## Build request contracts — 0.51.0

A build is a job whose `ticket.request == "build"` (`PcBuild.is_build`) with a sanitized `job.build`
record (`BuildRequest.sanitize`: use, needs {processing, graphics, ram_gb, storage_gb, game}, wants,
budget, deposit, and after collection `delivered`). The empty build keeps the existing PC shape: empty
CPU/RAM/drive/PSU, the first GPU and cooler listed in `removed_parts` with placeholder ids in `parts`
that are never shown or counted (`CustomerPC.first_parts` skips them; `part_lines` says "none fitted
yet"); every part in it is shop stock fitted through `fit_catalog_stock` / `fit_inventory_part` and
settled by `settle_custody` like any test part. Builds charge `BuildRequest.MINUTES` per fit (after a
`NightClock.fits` check; `assembly_blocker` explains a refusal); repairs charge nothing. A build cooler
sets the pre-applied paste grade; the Repair tab is disabled and every route to the repair bench turns
into the hardware bench (`navigation_state`, `workshop_hub`, `repair_view`). `parts.case` ("" = the
layout's default case, which has no effect) is read through `PcBuild.case_model` / `case_heat` by BOTH
temperature checks. Case and board swaps (`choose_build_case`, `choose_build_board`) need the board out
and refund the old model. Arrival: `take_build_deposit` adds the deposit minus `BuildRequest.starter_cost`;
collection pays `job.payout` (= budget − deposit) and `BuildRequest.adjust` applies the review. History
entries may carry `build {budget, value}` (kept by the loader). Recorded by Claude (Opus 5.5).

## Trust and review contracts — 0.52.0

`GameState.reviews` holds review records `{stars 1..5, text, kind (pickup | found_out | fake | notice),
night, ticket, author}`, newest last, at most 40 (`Reviews.sanitize` turns a 0.48.0 plain score into a
pickup review). `Reviews.rating` is the one rating rule (ShopRating delegates); notices never count.
`trust_points` (never below 0) sets `shop_level()`; only `_record_pickup` adds (good work) and only
`advance_comebacks` (found out: `Reviews.found_points`) and `check_fake_reviews` (caught) subtract.
Collection lists the hidden deceptions (`_hidden_deceptions`: toothpaste, non-new shop parts handed
over, an overpriced build; plus a working original kept) and queues `Reviews.discoveries` as comebacks
with `found:<kind>` faults, which `Morning.sanitize_pending` keeps. `fake_orders` holds purchase nights;
the review site's check runs in `end_night` before arrivals. Every roll is seeded from `world_seed`.
Recorded by Claude (Opus 5.5).

## Delivered physical records — 0.54.0

`job.part_instances`: optional slot -> {uid, model, kind, owner, condition, defect?, known}; keys are
GPU/cooler service kinds or canonical hardware slots (cpu, psu_bay, pcie_2, ram_1..3, m2_1..2).
The models/placement projection remains `job.parts`. `PcBuild.shop_condition` reads the stock-derived
cache only while that slot has actual temporary custody; otherwise it reads the matching permanent
record. Hidden effects, effective stats and boot observations continue after ownership transfer.
Never display actual condition directly. The shared PartCondition sanitizers own condition/knowledge.

Collection copies physical records before consuming stock and is idempotent. New loose entries may
include `instance`; CustomerPC.apply moves it with the physical part and compacts record positions
alongside model arrays. A retained migrated original returns to stock with its existing uid/condition,
marked untested under D158. The same uid is not minted again or inferred from a matching model.

`comebacks[].pc_snapshot` optionally stores immutable physical delivery receipts; the pending-comeback
sanitizer and due report preserve them. They do not introduce a new editable PC store or automatic
repair ticket. Old saves lack these optional fields; SAVE_FORMAT stays 1. Already-lost condition is
not guessed. The new delivered-parts suite is required in CI alongside all prior suites.

Signed: Codex (GPT-6; exact deployment model id not exposed by this session), ChatGPT Work.


## First-day save/entry contract — 0.57.0

Optional main-save `opening_customers: Array[String]` contains still-pending initial ticket IDs in visit
order. Actual GameState field is an Array sanitized to unique nonempty Strings (max 64). Missing or
wrong container defaults `[]`, so legacy saves do not replay a new opening. IDs must resolve against
the existing night manifest; no customer/PC is generated to repair a missing reference. SAVE_FORMAT 1.
`NightSession.start(gs, introduce_customers=false)` keeps its existing demo/test API; the title's
New game passes true. `opening_cards` reads existing jobs, `accept_opening_customer` validates the
front ID and checkpoints the shortened queue. Continue prefers Counter while pending; work/PC-switch/
end-night routes remain gated. No payment, night increment or repair/condition mutation on acceptance.
Required First customer suite covers native title/pause/acceptance/Continue, actual cold reload,
identity/stock/cash conservation, rejected repetition, legacy and malformed optional data. The art
checkbox/credit contract is independent of this feature's implementation status.


## Art production lifecycle — 0.57.2

Art agents start from ART_PRODUCTION_PROGRESS, which routes to the current active creation list;
ART_DIRECTION owns visual constraints and ART_ASSET_LOG owns file-level creator/approval history.
First-day checklist is temporary: after its creation tasks complete, migrate remaining work and live
pointers to the permanent queue, notify the user and retire/delete the obsolete file under the stated
conditions. Human approval of exact revisions/use precedes any live asset/scene binding; Created or
AI review/CI does not confer it. No automatic CI approval gate or new runtime support is implemented.


## Antivirus update contract — 0.58.0 (D163)

Round accepts an optional stable case_key (run and ticket); only initial names/order vary, never mid-round identities. Scan exposes behavioural leads rather than bad-row flags. Inspection remains stable while view-only AntivirusEffects samples garbled names, CPU readings, colour and one-pixel text jitter from the frozen round clock. Reduced effects use integral seconds, a steady accent and no jitter. Controls retain their rectangles.

GameState.reduce_flashing and set_reduce_flashing(enabled, persist=true) share the existing app settings file with sound_volume. Every setting write retains both values. Missing or non-boolean optional effects values default false; no campaign save/schema changes. Title and pause use CheckButton controls. Shared Pause and word prompts freeze effects. The monitor still owns one-time charging and same-ticket, same-strain reboot-only cure. Keep all existing Antivirus journeys; its new fixtures cover plain clues, stable variation/geometry, effects, settings round-trip and old optional-field compatibility. Popup control-signal checks are not claims of native OS-window mouse routing; the graphical pass checks that separately.

Codex (GPT-6; model id not exposed by this session), ChatGPT Work.

## 0.58.10 counter-art lifetime (B74)

CounterArt alone retains its bounded successful texture loads across room disposal. Cache values hold
immutable Texture2D resources and source modification timestamps, never nodes, scene/UI state or game
records. A missing source is not a negative cache entry. Changed source timestamps route through the
existing RoomArt loader; imported resources follow Godot reimport. This deliberately keeps the counter
art resident while visiting another room, without accumulating copies per visit. Approved source bytes,
art placement, first-entry loading and gameplay/navigation/save behavior are otherwise unchanged. The
Counter art suite proves disposal/re-entry reuse with weak references (no strong test holder masking
the original bug); the optional targeted measurement has no host-speed assertion.
