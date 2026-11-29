# Bench performance — 0.22.1

Since 21 November 2026 performance reviews are the scheduled Code checker's (every 2 days, see
`docs/CODE_CHECKER.md`); it appends dated sections under "Scheduled performance reviews" at the end.

Codex (GPT 6.1 Sol, model id gpt-6.1-sol) in ChatGPT Work, 13 November 2026.
User-authorised performance pass based on main 0.22.0, commit
9d9be8ec868ae1f02bfdf1c5e38b292309df257e. Await Claude cross-review and human playtest.

## What changed

- A settled hose can sleep while clamped. Changing the endpoint, pin target/index, anchor, length or
  any obstacle wakes it. Tiny endpoint movements accumulate while asleep. Iterations, collision,
  untangling, spool behaviour and the drawn vacuum attachment remain intact.
- Stuck dust skips tool-distance/access work when neither brush nor vacuum is operating. Pull decay,
  loose/thrown dust, hose flow, fans and saving still run. The existing zero-transform guard already
  avoided moving stationary component dust; another duplicate guard was deliberately not added.
- Paste measures cache by revision. Clear, deposit, wipe and flow invalidate it. Returned dictionaries
  are independent copies. Texture stamps also include material, result/overflow overlays and object
  identity. Changed paste still simulates and redraws normally.
- Bin/paste controls change only when their displayed state changes. Exact empty/full states are part
  of the key even when the displayed percentage is unchanged. Stage entry invalidates paste controls.
- Background, case, board grid and tray draw on a separate CanvasItem. Their retained drawing commands
  survive the animated parent's redraw. Fans, moving parts, dirt, tools and feedback remain dynamic.

## Measured comparison

Same container, Godot 4.7.2.stable.official.ed1daf0bf, headless. Baseline and changed build ran
sequentially with no competing Godot suite. Same profiler script and gestures; fixed 60 Hz ticks,
60 warmup ticks then 240 samples per scenario. Drawing has 30 samples after two warmup frames;
safe full-PC saving has 30 samples. Percentiles use nearest rank. Values below are milliseconds.
The save p99 is the maximum in this short sample; rerun on the player's hardware before setting budgets.

| Physics scenario | Mean before | Mean after | p95 before | p95 after | p99 before | p99 after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Idle cleaning, free hose | 0.434 | 0.276 | 0.602 | 0.388 | 0.707 | 0.469 |
| Idle cleaning, clamped hose | 3.264 | 0.300 | 3.694 | 0.419 | 4.079 | 0.631 |
| Brushing | 0.825 | 0.696 | 3.963 | 3.660 | 4.301 | 3.977 |
| Moving vacuum | 4.161 | 3.480 | 5.855 | 3.769 | 6.950 | 4.792 |
| Idle paste, clamped hose | 0.521 | 0.048 | 0.736 | 0.063 | 1.603 | 0.113 |
| Paste spreading | 6.365 | 6.255 | 8.445 | 8.612 | 10.773 | 9.988 |

Idle clamped-cleaning mean work fell about 91%. This does not mean 91% higher game FPS.
Paste spreading remains broadly unchanged; the small differences include runner noise and the
simulation's changing state over the sample. The caches principally save unchanged work.

| Other CPU work | Mean before | Mean after | p95 before | p95 after |
| --- | ---: | ---: | ---: | ---: |
| Idle clean draw commands, free hose | 1.267 | 0.926 | 1.773 | 1.089 |
| Idle clean draw commands, clamped hose | 1.412 | 0.935 | 1.535 | 1.090 |
| Complete dirty-PC save | 2.239 | 2.332 | 2.649 | 2.908 |

Save p99: 4.106 ms before, 4.007 ms after. No save optimisation is claimed. This small sample does
not justify asynchronous saving; snapshot capture, JSON, readback and backup rotation remain safe and
synchronous. Larger future inventories may change that result. Autosave scheduling is unchanged.
Static initial drawing is now outside the dynamic parent's draw timer; it runs on configuration changes.
The totals above are CPU drawing-command generation, not total render/GPU cost or display latency.

## Reproduce and keep it safe

Run `godot --headless --path . --script res://tools/profile_bench.gd`, or select quick_profile on a
manual workflow. It takes about seven seconds here and prints mean, p50/p95/p99/max. The script uses
a disposable save and deletes it before restoring the original save path. It does not time importing.

`tools/test_performance.gd` checks sleep/wake and cache correctness without speed thresholds.
Existing suites still protect suction/brush first entry, removal/refit, hose replays, stock/payment,
mount lever and save recovery. Full scripted gameplay tables must match the baseline for this patch;
see CHANGELOG for the actual comparison result. No interactive visual acceptance is claimed.

Future direct writes/restores to PasteSim.h must call mark_changed(). A caller that externally replaces
a texture's pixels must remove its paste_stamp metadata or use a new texture. Configure the backdrop
again if adding a runtime case/profile/layout change. Do not treat animation positions as saved identity.

## Handoff

This branch makes narrow integration edits to bench_view.gd under the user's explicit performance
instruction; it does not edit tool_rig.gd, game_state.gd, the hand-state machine or WORK_PLAN.md.
Claude retains Phase 2 ownership. Cross-review this PR before step 7 so the view split preserves the
new cache invalidation and static-layer contracts. No gameplay design or balance decision was added.

## Scheduled performance reviews

The Code checker adds the newest review directly below this line.

### 2026-11-29: main df5c03f (0.57.8) → 6ca7278 (0.59.10)

Signed: Claude (Opus 5.5, model id claude-opus-5-5), Code checker (scheduled), performance reviewer.

Baseline: `df5c03f`, the "new" commit of the 2026-11-27 review. Runtime changed since then: 67 files
under `scripts/` and `scenes/` (+4,343/−265 lines; PRs #84–#110). The main additions are Windough
(`windough.gd`), laptops (`laptop.gd`, `pc_layout.gd`), the cable box (`cable_box.gd`,
`cable_box_view.gd`, `cable_store.gd`), the backpack (`backpack_view.gd`), morning save backups
(`save_backups.gd`), the dialogue box, the case cover and manual on the bench, and counter/room art and signs.
Hot file `bench_view.gd` changed (+55 lines) and `game_state.gd` changed (+148); `tool_rig.gd` changed 4 lines (clamp off).
Both profiler scripts and every salvage script are byte-identical at the two commits.

**Method.**
- Build: official Godot 4.7.2.stable.official.ed1daf0bf, Linux x86_64, `--headless`, one 4-vCPU cloud
  container. Each commit in its own git worktree, imported once, run back to back, no other Godot process.
- Committed `tools/profile_bench.gd` 8 times per commit (runs 1–4 old then new, 5–8 new then old);
  `tools/profile_salvage_physics.gd` 4 times per commit (alternating order); A/A control: 4 alternating
  `profile_bench` runs of `df5c03f` in two worktrees.
- **Workload check (new this review):** the committed bench run on 0.59.10 was faster in every row, in 8 of
  8 pairs (for example `vacuum_moving/physics` 3.66 → 2.15 ms, `save/full_dirty_pc` 2.98 → 1.60 ms median).
  A scratch probe showed why: since 0.59.1, `GameState.new_game()` gives Mara's **laptop** (6 zones,
  34 dust bundles, case `off_table`) instead of the **tower** (9 zones, 85 bundles, case open) whenever the
  main script is not a `tools/test_*.gd` suite, and `profile_bench.gd` is not one. Those numbers measure a
  smaller PC, not faster code. Filed as **B89**.
- **Like-for-like run:** a scratch copy of `profile_bench.gd` with one added line after `use_test_save`,
  `if "desktop_first_ticket" in gs: gs.desktop_first_ticket = true` (a no-op on the old commit, where the tower
  is already the default), 8 more paired runs per commit in the same order. Not committed. **The first table is
  this tower run.**
- `clean_idle_clamped` and `paste_idle_clamped` print `clamp_engaged=false` on 0.59.10 (true on 0.57.8):
  0.58.4 removed the hose clamp (`ToolRig.CLAMP_ENABLED = false`), so on new main these rows are an
  unclamped idle bench under their old names. Part of B89.
- Tables: milliseconds, "run 1 / run 2", the scripts' nearest-rank percentiles. Bench draw and save rows
  have 30 samples, so p99 is the sample maximum. Headless `draw_cpu` is CPU command generation only, no GPU work.

Tower job (scratch probe; old = 0.57.8 default, new = fixture flag set), runs 1 and 2, plus salvage runs 1 and 2:

| Scenario | Mean old | Mean new | p95 old | p95 new | p99 old | p99 new |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| clean_idle_free/physics | 0.273 / 0.332 | 0.305 / 0.486 | 0.293 / 0.381 | 0.335 / 0.662 | 0.303 / 0.485 | 0.371 / 0.741 |
| clean_idle_free/draw_cpu | 1.022 / 1.150 | 0.952 / 1.179 | 1.214 / 1.512 | 1.151 / 1.509 | 1.344 / 1.524 | 1.168 / 1.617 |
| save/full_dirty_pc | 2.382 / 3.267 | 2.570 / 3.569 | 3.075 / 4.245 | 3.035 / 3.846 | 3.256 / 4.343 | 3.698 / 3.957 |
| clean_idle_clamped/physics | 0.322 / 0.364 | 0.328 / 0.387 | 0.341 / 0.589 | 0.442 / 0.544 | 0.766 / 0.641 | 0.547 / 0.674 |
| clean_idle_clamped/draw_cpu | 1.075 / 1.115 | 1.103 / 1.053 | 1.383 / 1.574 | 1.445 / 1.251 | 2.271 / 1.641 | 1.565 / 1.322 |
| brush/physics | 0.397 / 0.667 | 0.436 / 0.551 | 0.440 / 0.839 | 0.465 / 0.875 | 0.484 / 1.573 | 0.592 / 0.951 |
| brush/draw_cpu | 1.770 / 1.115 | 1.098 / 1.091 | 2.162 / 1.358 | 1.396 / 1.587 | 2.200 / 1.364 | 1.441 / 1.661 |
| vacuum_moving/physics | 3.310 / 3.189 | 3.450 / 3.682 | 3.866 / 3.598 | 4.189 / 5.961 | 4.648 / 4.167 | 6.948 / 8.433 |
| vacuum_moving/draw_cpu | 1.147 / 1.158 | 1.105 / 1.082 | 1.477 / 1.540 | 1.437 / 1.497 | 1.716 / 1.606 | 1.721 / 1.615 |
| paste_idle_clamped/physics | 0.069 / 0.087 | 0.089 / 0.066 | 0.085 / 0.115 | 0.114 / 0.084 | 0.093 / 0.177 | 0.146 / 0.091 |
| paste_idle_clamped/draw_cpu | 0.293 / 0.292 | 0.213 / 0.217 | 0.369 / 0.377 | 0.284 / 0.487 | 0.449 / 0.398 | 0.455 / 0.520 |
| paste_flow/physics | 4.317 / 6.041 | 4.435 / 6.173 | 5.638 / 8.809 | 6.149 / 11.157 | 5.857 / 10.012 | 6.801 / 11.473 |
| paste_flow/draw_cpu | 0.361 / 0.337 | 0.327 / 0.277 | 0.434 / 0.459 | 0.443 / 0.370 | 0.449 / 0.516 | 2.002 / 0.424 |

Tower job, means over all 8 paired runs (ms):

| Salvage 20 bodies / pulling | 0.643 / 0.680 | 0.649 / 0.867 | 0.880 / 0.817 | 0.850 / 1.055 | 2.408 / 2.230 | 1.008 / 1.264 |
| Salvage 50 bodies / fall-and-settle | 1.000 / 1.097 | 1.085 / 1.286 | 1.255 / 1.395 | 1.555 / 1.696 | 1.956 / 1.809 | 1.986 / 3.088 |
| Salvage 50 bodies / late-settle | 1.072 / 1.143 | 1.433 / 1.329 | 1.608 / 1.368 | 1.703 / 1.711 | 2.705 / 1.549 | 9.327 / 1.815 |
| Salvage 50 bodies / pulling | 0.978 / 1.181 | 1.347 / 1.309 | 1.148 / 1.480 | 1.671 / 1.534 | 2.276 / 2.165 | 2.238 / 1.755 |
| Salvage 100 bodies / fall-and-settle | 1.750 / 1.865 | 2.113 / 1.971 | 2.307 / 2.502 | 2.874 / 2.637 | 2.528 / 3.572 | 4.295 / 3.135 |
| Salvage 100 bodies / late-settle | 1.809 / 1.829 | 2.251 / 2.184 | 2.199 / 2.159 | 2.698 / 3.056 | 3.193 / 3.427 | 3.560 / 3.343 |
| Salvage 100 bodies / pulling | 1.858 / 1.904 | 2.416 / 2.195 | 2.244 / 2.410 | 3.255 / 3.348 | 2.958 / 2.548 | 3.747 / 3.973 |

| Row (mean, ms) | Old min – max (median) | New min – max (median) | Paired new−old (median) | New higher in |
| --- | ---: | ---: | ---: | ---: |
| clean_idle_free/physics | 0.273 – 0.433 (0.331) | 0.294 – 0.540 (0.312) | +0.007 | 4/8 |
| clean_idle_free/draw_cpu | 1.022 – 1.540 (1.105) | 0.952 – 1.377 (1.128) | -0.035 | 3/8 |
| save/full_dirty_pc | 2.382 – 3.779 (3.073) | 2.435 – 4.369 (3.202) | +0.156 | 7/8 |
| clean_idle_clamped/physics | 0.298 – 0.416 (0.332) | 0.280 – 0.816 (0.381) | +0.026 | 7/8 |
| clean_idle_clamped/draw_cpu | 1.075 – 1.306 (1.117) | 1.047 – 1.992 (1.118) | +0.016 | 5/8 |

Committed `profile_bench.gd` as it runs on each commit (old = tower, **new = laptop**: not comparable, shown so
the drop is not misread as a speed-up):

| Salvage 20 bodies / pulling | 0.643 / 0.680 | 0.649 / 0.867 | 0.880 / 0.817 | 0.850 / 1.055 | 2.408 / 2.230 | 1.008 / 1.264 |
| Salvage 50 bodies / fall-and-settle | 1.000 / 1.097 | 1.085 / 1.286 | 1.255 / 1.395 | 1.555 / 1.696 | 1.956 / 1.809 | 1.986 / 3.088 |
| Salvage 50 bodies / late-settle | 1.072 / 1.143 | 1.433 / 1.329 | 1.608 / 1.368 | 1.703 / 1.711 | 2.705 / 1.549 | 9.327 / 1.815 |
| Salvage 50 bodies / pulling | 0.978 / 1.181 | 1.347 / 1.309 | 1.148 / 1.480 | 1.671 / 1.534 | 2.276 / 2.165 | 2.238 / 1.755 |
| Salvage 100 bodies / fall-and-settle | 1.750 / 1.865 | 2.113 / 1.971 | 2.307 / 2.502 | 2.874 / 2.637 | 2.528 / 3.572 | 4.295 / 3.135 |
| Salvage 100 bodies / late-settle | 1.809 / 1.829 | 2.251 / 2.184 | 2.199 / 2.159 | 2.698 / 3.056 | 3.193 / 3.427 | 3.560 / 3.343 |
| Salvage 100 bodies / pulling | 1.858 / 1.904 | 2.416 / 2.195 | 2.244 / 2.410 | 3.255 / 3.348 | 2.958 / 2.548 | 3.747 / 3.973 |

| Row (mean, ms) | Old min – max (median) | New min – max (median) | Paired new−old (median) | New higher in |
| --- | ---: | ---: | ---: | ---: |
| clean_idle_free/physics | 0.301 – 0.347 (0.342) | 0.205 – 0.277 (0.216) | -0.109 | 0/8 |
| clean_idle_free/draw_cpu | 1.009 – 1.327 (1.092) | 0.648 – 0.855 (0.765) | -0.320 | 0/8 |
| save/full_dirty_pc | 2.662 – 4.086 (2.983) | 1.317 – 2.459 (1.603) | -1.286 | 0/8 |
| clean_idle_clamped/physics | 0.328 – 0.388 (0.342) | 0.188 – 0.248 (0.208) | -0.144 | 0/8 |
| clean_idle_clamped/draw_cpu | 1.033 – 1.360 (1.144) | 0.680 – 0.929 (0.752) | -0.408 | 0/8 |

Salvage physics, 4 runs per commit, mean range (median) and the worst p95/p99 (ms):

| Row | Old mean | New mean | p95 old | p95 new | p99 old | p99 new |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 20 bodies / fall-and-settle | 0.549 – 0.687 (0.653) | 0.559 – 0.782 (0.623) | 0.868 | 1.086 | 1.726 | 1.399 |
| 20 bodies / late-settle | 0.560 – 0.691 (0.603) | 0.353 – 0.761 (0.591) | 0.897 | 0.930 | 5.485 | 2.839 |
| 20 bodies / pulling | 0.641 – 0.699 (0.661) | 0.538 – 0.867 (0.655) | 0.880 | 1.055 | 2.408 | 1.264 |
| 50 bodies / fall-and-settle | 1.000 – 1.138 (1.106) | 1.032 – 1.286 (1.103) | 1.459 | 1.696 | 1.956 | 3.088 |
| 50 bodies / late-settle | 1.072 – 1.159 (1.148) | 1.011 – 1.433 (1.260) | 1.608 | 1.711 | 3.291 | 9.327 |
| 50 bodies / pulling | 0.978 – 1.207 (1.186) | 1.101 – 1.347 (1.300) | 1.480 | 1.671 | 3.380 | 2.238 |
| 100 bodies / fall-and-settle | 1.750 – 2.059 (1.940) | 1.849 – 2.113 (2.032) | 2.620 | 2.874 | 4.219 | 4.295 |
| 100 bodies / late-settle | 1.809 – 2.056 (1.881) | 1.819 – 2.251 (2.147) | 2.568 | 3.056 | 3.427 | 4.667 |
| 100 bodies / pulling | 1.858 – 2.084 (1.957) | 2.027 – 2.416 (2.167) | 2.647 | 3.348 | 3.021 | 4.430 |

A/A control, same commit `df5c03f` in two worktrees, 4 alternating runs, means (ms):

| Row | Worktree A | Worktree B |
| --- | ---: | ---: |
| save/full_dirty_pc | 3.126, 3.864, 3.585, 4.122 | 2.789, 4.111, 2.560, 3.074 |
| clean_idle_free/draw_cpu | 1.091, 1.454, 1.082, 1.115 | 1.077, 1.447, 0.992, 1.252 |
| vacuum_moving/physics | 3.350, 4.326, 2.750, 3.070 | 3.580, 4.888, 3.476, 3.024 |
| paste_flow/physics | 5.597, 7.142, 5.407, 6.005 | 6.213, 5.816, 4.747, 5.532 |

New code, scratch probe (`CableBoxView.step(1/60)` after a fresh box was carried to the counter, 5 cables and 4
knots, 600 steps idle and 339 while pulling one plug; 3 runs on 0.59.10, µs):

| Case | Mean | p95 | p99 | max |
| --- | ---: | ---: | ---: | ---: |
| idle, nothing held | 339 / 351 / 374 | 365 / 437 / 483 | 382 / 489 / 970 | 392 / 1,664 / 1,564 |
| pulling a plug | 334 / 440 / 470 | 364 / 507 / 706 | 391 / 658 / 2,576 | 411 / 1,045 / 3,648 |

**Result.**
- **No reproducible runtime regression on the tower bench.** Every row's old and new ranges overlap and
  paired medians split both ways. `paste_idle_clamped/draw_cpu` and `paste_flow/draw_cpu` are a little
  lower on new (−0.04 to −0.06 ms; 0.59.2 moved the thermal guide out of the bench redraw into `bench_manual.gd`).
- **Watch item: `paste_flow/physics`** was higher on new in 7/8 pairs (median +0.55 ms, about 10%), but the
  ranges overlap (4.3–6.0 vs 4.4–6.6 ms) and the A/A spread on identical code is 4.7–7.1 ms. Nothing on the paste
  physics path changed in this range (`paste_sim.gd` and `mount_session.gd` untouched; `bench_thermal.gd` changed one
  argument at the lever). Noise until it repeats. No bug filed.
- **Watch item: salvage at 50/100 bodies** reads 5–14% higher on new by median over 4 runs, but the ranges overlap,
  and no salvage script, autoload `_process` or project physics setting changed. Treated as container noise.
- **Save: noise** (+0.16 ms paired median; A/A spread 2.56–4.12 ms on identical code).
- **Measurement defect B89 (Low, tooling):** the committed bench measures a laptop on new main and an unclamped
  bench under "clamped" names. Until it is fixed, compare only with the fixture flag set, or the numbers mislead.
- **Cable box:** about 0.34–0.47 ms per frame while the box is open, idle or pulling, with one-off spikes up to 3.6 ms.
  Under a quarter of a 16.7 ms frame; not a bug.

**Code observations (runtime changed since df5c03f).**
1. `scripts/view/cable_box_view.gd` `_process` → `step()` runs the full rope solve every frame while the box is
   open, including when nothing is held and the ropes are at rest: 12 iterations over 5 ropes of 18–24 points, plus
   the knot pass, then `queue_redraw()`. Each pass reads a `PackedVector2Array` out of the `ropes` dictionary,
   writes to it and stores it back. While the dictionary still holds the array, the first write copies it
   (copy-on-write), so a step makes roughly 2 × ropes + 12 × (ropes + 2 × knots) array copies. `_draw` then
   strokes each rope 3–4 times with `draw_polyline` and every coil with 6 `draw_arc`s. Measured above: about 0.35 ms per step.
2. `scripts/night/windough.gd` `_process` redraws every frame during the boot (BIOS 1.6 s + countdown 3 s + splash 2.4 s)
   and while the monitor is busy. Each redraw draws 258 one-pixel scanline rects over the whole screen, one textured
   rect per glyph (twice for shadowed text), and about 176 one-pixel rects for the splash bar. Not measured: no
   profiler covers Windough. Probably well under 1 ms; it is bounded and only redraws while something moves.
3. `scripts/view/paste_renderer.gd` `amount_text()` calls `paste.measure()` on every bench redraw. It is cached by
   revision, so it is cheap at rest; during flow it means one 51 × 51 grid scan and one dictionary copy per changed
   revision. The measured paste draw rows did not rise.
4. `scripts/view/bench_view.gd` `_process` calls `manual.follow(thermal.guide_step(), thermal.guide_text())` every
   frame in the paste stage. `guide_text()` formats a string in two cases; `follow` only redraws on change. Negligible.
5. `scripts/rooms/room_view.gd` `_process` (every room, every frame) only reads the mouse position for the backpack
   edge. Cheap. `_show_cable_box()` reads and sanitises the cable box file from disk on each room entry and each
   time the box closes; these are click events, not per frame.
6. `scripts/state/save_backups.gd` `take()` copies the save and its sidecars synchronously once per morning, then
   prunes. It is on the morning step, not a per-frame path; acceptable.
7. `scripts/view/backpack_view.gd` `_draw` redraws on mouse motion only while an item is held, and its textures are
   cached per art and rotation. `scripts/ui/dialogue_box.gd` `_process` is idle unless text is typing. Fine.
8. Still open from 2026-11-27: `testing_bay_view.gd` still takes a fresh `_record()` deep copy per helper call
   (10 call sites), and `item_art.gd` lookups still build strings per call.

**Ranked optimisation proposals (not implemented by the checker).**
1. **B89, `tools/profile_bench.gd` (Claude, engineering):** set `gs.desktop_first_ticket = true` before `new_game`
   (or add laptop scenarios beside the tower ones and label them), and rename or replace the two "clamped" scenarios
   now that the clamp is gone. Optionally make `GameState._running_a_test_suite()` also treat `tools/profile_*.gd`
   as a fixture run (hot file; coordinate first). Without this, every later review compares different PCs.
2. **`scripts/view/cable_box_view.gd` (owner of the cable box, 0.58.3):** skip `step()` and the redraw while nothing
   is held and the ropes have settled (a max-movement threshold), and in the solve read each rope's arrays once per
   step, work on local copies and store them back once at the end. Expected to take the idle cost to near zero;
   measure with a scratch probe like the one above before and after.
3. `scripts/night/testing_bay_view.gd` (testing-bay owner): unchanged from the last review. Read the record and its
   `known()` once per `_draw`/`_process` and pass them down.
4. `scripts/night/windough.gd` (Windough owner, 0.59.0): draw the scanlines from one small tiled texture or a
   `ColorRect` with a shader instead of 258 rects per redraw. Low priority; measure first.
5. Profiler coverage (Claude, `tools/`): add a cable-box-open case, a Windough boot case and the laptop bench, plus
   the testing-bay and counter-entry cases proposed on 2026-11-27.
6. `scripts/view/item_art.gd`: cache by name (from the last review). Low priority.

### 2026-11-27: main 1897eda (0.57.2) → df5c03f (0.57.8)

Signed: Claude (Opus 5.5, model id claude-opus-5-5), Code checker (scheduled), performance reviewer.

Baseline: `1897eda`, the "new" commit of the 2026-11-25 scheduled review (the 0.57.7 section above is
an integration note, not a scheduled run). Runtime changed since then: 15 scripts and `counter.tscn`
(+954/−125 lines; runtime parts of PRs #79, #80 and #83): approved art drawn by `item_art.gd`, `pc_renderer.gd`,
`tool_renderer.gd`, `cleaning_renderer.gd`, `paste_renderer.gd`, `workshop_view.gd`, the testing-bay
inspection pictures and clue overlays, counter art/props, and the storage drawer embedded in the counter.
No hot file (`bench_view.gd`, `tool_rig.gd`, `game_state.gd`) changed. Both profiler scripts are identical
at the two commits.

**Method.**
- Build: official Godot 4.7.2.stable.official.ed1daf0bf, Linux x86_64, `--headless`, one 4-vCPU cloud
  container. Each commit in its own git worktree, imported once, then run back to back with no other Godot
  process running.
- `tools/profile_bench.gd` 8 times per commit (runs 1–4 old then new, runs 5–8 new then old);
  `tools/profile_salvage_physics.gd` twice per commit (old/new, then new/old).
- **A/A control (new this review):** a second worktree of the *same* old commit, `profile_bench` 4 times
  alternating with the first, to see how much two worktrees of identical code differ.
- Tables: milliseconds, "run 1 / run 2", the scripts' nearest-rank percentiles. Bench draw and save rows
  have 30 samples, so p99 is the sample maximum. The headless renderer records draw commands but does no
  GPU work, so `draw_cpu` is CPU command-generation time only.

| Scenario | Mean old | Mean new | p95 old | p95 new | p99 old | p99 new |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| clean_idle_free/physics | 0.342 / 0.343 | 0.601 / 0.341 | 0.381 / 0.392 | 1.157 / 0.383 | 0.415 / 0.564 | 1.888 / 0.410 |
| clean_idle_free/draw_cpu | 1.040 / 1.395 | 1.144 / 1.135 | 1.157 / 2.020 | 1.306 / 1.329 | 1.180 / 2.836 | 1.375 / 1.342 |
| save/full_dirty_pc | 2.718 / 2.977 | 3.120 / 3.125 | 2.954 / 3.687 | 4.079 / 3.910 | 3.664 / 3.850 | 4.190 / 7.398 |
| clean_idle_clamped/physics | 0.347 / 0.502 | 0.350 / 0.368 | 0.391 / 0.593 | 0.388 / 0.436 | 0.413 / 0.627 | 0.464 / 0.658 |
| clean_idle_clamped/draw_cpu | 1.115 / 1.108 | 1.180 / 1.225 | 1.202 / 1.306 | 1.322 / 1.631 | 1.781 / 1.358 | 1.396 / 1.784 |
| brush/physics | 0.469 / 0.520 | 0.552 / 0.500 | 0.521 / 0.761 | 0.811 / 0.589 | 0.614 / 0.883 | 0.879 / 0.739 |
| brush/draw_cpu | 1.086 / 1.042 | 1.228 / 1.151 | 1.173 / 1.155 | 1.575 / 1.292 | 1.179 / 1.161 | 1.724 / 1.299 |
| vacuum_moving/physics | 3.613 / 4.355 | 3.665 / 3.768 | 4.049 / 5.942 | 4.073 / 4.650 | 4.359 / 6.115 | 4.527 / 5.553 |
| vacuum_moving/draw_cpu | 1.115 / 1.064 | 1.210 / 1.297 | 1.385 / 1.154 | 1.535 / 1.390 | 1.525 / 1.221 | 1.689 / 1.396 |
| paste_idle_clamped/physics | 0.092 / 0.086 | 0.090 / 0.091 | 0.128 / 0.111 | 0.124 / 0.112 | 0.270 / 0.138 | 0.145 / 0.172 |
| paste_idle_clamped/draw_cpu | 0.296 / 0.250 | 0.352 / 0.316 | 0.400 / 0.364 | 0.474 / 0.382 | 0.774 / 0.381 | 0.536 / 0.409 |
| paste_flow/physics | 5.830 / 5.631 | 6.526 / 5.806 | 7.331 / 7.459 | 10.624 / 7.965 | 7.396 / 10.168 | 13.401 / 9.078 |
| paste_flow/draw_cpu | 0.323 / 0.325 | 0.404 / 0.361 | 0.406 / 0.385 | 0.487 / 0.448 | 0.441 / 0.399 | 0.581 / 0.458 |
| Salvage 20 bodies / fall-and-settle | 0.671 / 0.702 | 0.728 / 0.778 | 0.959 / 0.895 | 1.022 / 1.162 | 1.213 / 1.027 | 1.299 / 2.622 |
| Salvage 20 bodies / late-settle | 0.807 / 0.766 | 0.688 / 0.764 | 1.240 / 0.916 | 0.905 / 0.944 | 1.923 / 1.754 | 1.362 / 2.802 |
| Salvage 20 bodies / pulling | 0.789 / 0.726 | 0.765 / 0.723 | 1.251 / 0.939 | 1.194 / 0.886 | 1.423 / 1.121 | 1.389 / 1.696 |
| Salvage 50 bodies / fall-and-settle | 1.281 / 1.285 | 1.302 / 1.318 | 1.840 / 1.853 | 1.759 / 1.969 | 2.299 / 2.370 | 2.320 / 2.616 |
| Salvage 50 bodies / late-settle | 1.148 / 1.247 | 1.463 / 1.166 | 1.555 / 1.332 | 2.433 / 1.398 | 1.725 / 4.892 | 2.601 / 1.493 |
| Salvage 50 bodies / pulling | 1.132 / 1.199 | 1.231 / 1.204 | 1.310 / 1.460 | 1.513 / 1.394 | 1.470 / 1.849 | 1.558 / 2.358 |
| Salvage 100 bodies / fall-and-settle | 2.137 / 2.087 | 1.952 / 2.176 | 2.933 / 2.565 | 2.458 / 2.760 | 4.043 / 3.574 | 2.678 / 3.135 |
| Salvage 100 bodies / late-settle | 2.123 / 2.088 | 2.103 / 2.040 | 2.911 / 2.753 | 3.153 / 2.278 | 4.580 / 3.055 | 3.923 / 2.507 |
| Salvage 100 bodies / pulling | 2.099 / 2.101 | 1.990 / 2.218 | 2.574 / 2.575 | 2.176 / 2.831 | 2.676 / 3.226 | 2.233 / 3.201 |

Means over all 8 bench runs, paired by run number (ms). "New higher in" counts the 8 pairs.

| Row (mean, ms) | Old min – max (median) | New min – max (median) | Paired new−old (median) | New higher in |
| --- | ---: | ---: | ---: | ---: |
| clean_idle_free/physics | 0.335 – 0.348 (0.342) | 0.334 – 0.601 (0.352) | +0.010 | 6/8 |
| clean_idle_free/draw_cpu | 1.040 – 1.395 (1.071) | 1.105 – 1.501 (1.221) | +0.131 | 7/8 |
| save/full_dirty_pc | 2.718 – 3.275 (2.843) | 2.938 – 3.923 (3.122) | +0.275 | 7/8 |
| clean_idle_clamped/physics | 0.342 – 0.541 (0.350) | 0.330 – 0.400 (0.354) | +0.001 | 4/8 |
| clean_idle_clamped/draw_cpu | 1.070 – 1.233 (1.111) | 1.157 – 1.340 (1.177) | +0.094 | 7/8 |
| brush/physics | 0.469 – 0.523 (0.501) | 0.493 – 0.854 (0.531) | +0.055 | 6/8 |
| brush/draw_cpu | 1.042 – 1.306 (1.094) | 1.138 – 1.267 (1.186) | +0.099 | 7/8 |
| vacuum_moving/physics | 3.378 – 4.355 (3.728) | 3.540 – 4.302 (3.809) | -0.042 | 3/8 |
| vacuum_moving/draw_cpu | 1.062 – 1.403 (1.119) | 1.087 – 1.427 (1.194) | +0.067 | 5/8 |
| paste_idle_clamped/physics | 0.085 – 0.100 (0.088) | 0.086 – 0.147 (0.091) | +0.004 | 5/8 |
| paste_idle_clamped/draw_cpu | 0.234 – 0.317 (0.251) | 0.273 – 0.366 (0.320) | +0.057 | 8/8 |
| paste_flow/physics | 5.457 – 6.010 (5.742) | 5.613 – 6.526 (5.840) | +0.176 | 6/8 |
| paste_flow/draw_cpu | 0.304 – 0.348 (0.331) | 0.351 – 0.540 (0.367) | +0.034 | 8/8 |

A/A control, same commit `1897eda` in two worktrees, 4 alternating runs, means (ms):

| Row | Worktree A | Worktree B |
| --- | ---: | ---: |
| save/full_dirty_pc | 3.525, 3.068, 2.850, 4.477 | 2.810, 2.854, 2.865, 3.026 |
| clean_idle_free/draw_cpu | 1.073, 1.133, 1.109, 1.221 | 1.079, 1.124, 1.249, 1.157 |
| paste_idle_clamped/draw_cpu | 0.274, 0.235, 0.259, 0.243 | 0.253, 0.292, 0.271, 0.259 |

**Result.**
- **Bench draw CPU is slightly higher on 0.57.8, consistently.** Every `draw_cpu` row is higher on new in
  5–8 of 8 pairs; the paired median rises by 0.03–0.13 ms (about 6–27%). The largest relative change is
  `paste_idle_clamped/draw_cpu` (0.251 → 0.320 ms, 8/8); the largest absolute one is
  `clean_idle_free/draw_cpu` (1.071 → 1.221 ms, 7/8). The A/A gap on these rows is about 0.01–0.04 ms, smaller
  than the old→new gap. This matches what 0.57.8 added to the bench redraw (textured rectangles for the
  case, board, parts, fan rotor/frame, tool sprites, clamp, dust bin, paste stage and one dust film per
  dusty zone) and is an expected cost of drawing the art, not a defect. It stays far under a 16.7 ms frame
  (≤ 1.5 ms in every run). **No bug filed.** No GPU/display frame time is claimed.
- **Bench physics: no change.** Rows overlap; paired medians are within ±0.2 ms and split both ways.
  `paste_flow/physics` p95/p99 had one high new run (10.6/13.4 ms in run 1) that did not repeat.
- **Save: noise.** `save/full_dirty_pc` was higher on new in 7/8 pairs (median +0.28 ms), but nothing on
  the save path changed, and the A/A control on identical code spread 2.85–4.48 ms. The same commit
  `1897eda` measured a 3.27 ms median as "new" on 2026-11-25 and 2.84 ms as "old" today. This closes the
  2026-11-25 watch item: the save-row shifts are within container/worktree noise.
- **Salvage physics: no change** (rows overlap at 20/50/100 bodies; that code did not change).

**Code observations (runtime changed since 1897eda).**
1. `scripts/view/item_art.gd`: every lookup builds strings on each redraw. `tool()` concatenates the path,
   then `pixel()` formats a second key with `get_instance_id()`; `board()`/`bench()`/`clue()` format
   paths per call. One bench redraw makes roughly 10–20 such lookups (tool sprite, clamp, bin, fan rotor and
   frame twice, CPU/cooler/GPU/RAM/PSU zones, dust film + `tiled()` key). Each is small; together they are
   a plausible part of the measured draw increase. Textures themselves are cached (misses are cached too).
2. `scripts/view/cleaning_renderer.gd` `draw_dust_films`: one textured rect with a transform per dusty
   zone per redraw; it skips hidden, weightless and ≥98%-clean zones. Bounded by the zone count.
3. `scripts/night/testing_bay_view.gd`: `_process` calls `queue_redraw()` every frame while the lens
   dwells on a spot. Each redraw now runs `clue_texture(i)` per spot, which calls `_record()` (that is
   `GameState.stock_record()`, a `duplicate(true)` deep copy) and `looked(i)` (another deep copy plus
   `PartCondition.known()`/`sanitize_known()`). `_draw_spots` and `_draw_lens` repeat `looked()` and
   `spot_under_lens()`. With 5 GPU spots that is about 15 deep copies and 10 sanitisations per frame while
   the lens is held. Not measured (no profiler covers the testing bay); likely well under 1 ms for one
   record, but it is repeated work.
4. `scripts/rooms/counter_room.gd` `_build_storage_drawer`: the under-counter view is instantiated on
   every counter-room entry, even if the drawer is never opened. One-off room-entry cost, not per frame;
   not measured (the profilers do not cover room entry).
5. `scripts/rooms/under_counter_view.gd`: `_save()` writes synchronously on each drop/bring/send. These are
   click events, not per frame; acceptable. `_draw` reuses its per-view texture cache (`_art`), and redraws
   on mouse motion only while an item is held.
6. `scripts/view/tool_renderer.gd` cloth: two small `PackedVector2Array`s per redraw; negligible.
   `scripts/rooms/room_art.gd` `texture()` itself does not cache, but every caller added in this range
   caches its result (counter art at init, hotspot `_prop_cache`, `ItemArt._load`, under-counter `_art`).

**Ranked optimisation proposals (not implemented by the checker).**
1. *(Unchanged, still first)* B57, morning build-request stall: `scripts/rules/ticket_generator.gd` /
   `build_request.gd`. Still Open; it is the only measured user-visible stall.
2. `scripts/night/testing_bay_view.gd` (owner: whoever holds the testing bay; Codex added 0.57.8): read
   the record and its `known()` once per `_draw`/`_process` and pass them to `clue_texture`, `looked`,
   `_draw_spots` and `spot_under_lens`, instead of a fresh deep copy per call. Keep reading through
   `GameState.stock_record()` (no change to the hot file `game_state.gd` is needed). Measure first with a
   scratch probe; do it only if it shows up.
3. `scripts/view/item_art.gd`: cache by *name* (for example `_tool_cache[name]`), so a repeated
   `tool("hose_clamp")` or `bench("fan/fan_rotor")` is one dictionary lookup with no string building. Low
   priority: the whole measured draw increase is ≤ 0.15 ms.
4. Profiler coverage (Claude, `tools/`): add a testing-bay lens-held redraw case and a counter-room entry
   case, so proposal 2 and observation 4 can be measured rather than estimated. Earlier
   morning/checkpoint/asset-load coverage proposals still stand.
5. Method (checker): keep the A/A control in future reviews; it showed that the save row's run-to-run
   spread is larger than the shifts seen in the last two reviews.

### 2026-11-25 integration: 0.57.7 review of current main 0.57.6 / 842d0c2

Signed: Codex (GPT-6; exact deployment model id not exposed by this session), ChatGPT Work.
User-requested critical consolidation of checker PRs #77/#78, not a new scheduled performance audit.

[REVIEW_CONSOLIDATION.md](REVIEW_CONSOLIDATION.md) records the current source comparison,
B59 reproduction matrix and disposition of every #78 observation/proposal. In particular:

- The original benchmark compares 0.56.1 → 0.57.2. Later Batch A/B runtime art and counter paths
  are outside its coverage; Batch C 0.57.6 remains ignored draft art. No current GPU/FPS claim.
- Ordinary pre-dawn counter refresh copies the ticket list **twice**, not four times. The board's
  two-copy text action is separate. A refresh cache is a low-priority 2 → 1 candidate, not measured.
- Save p50 output already exists in profile_bench.gd; do not implement the duplicate median proposal.
  The historical median of run means is a different statistic, and its shift remains inconclusive.
- Acceptance cost needs complete-path measurement. Warm ensure checks an in-memory marker;
  both safe-write transactions read back their temporary files in addition to _main_saved's read.
  Button-driven work is not automatically free of perceptible latency.
- Preserve validation of **all** pending IDs. The proposed front-only check can accept a customer
  when a later pending job is absent; the disposable probe demonstrates the existing refusal.
  A private lookup needs a safety-preserving design, not weaker validation or removal of save guards.
- B57's affordability/cheapest-build work and better morning/checkpoint/asset-load profiling remain
  proposals. Generator/profiler source is unchanged; the old timings were not rerun on current main.

### 2026-11-25: main 960b847 (0.56.1) → 1897eda (0.57.2)

Signed: Claude (Opus 5.5, model id claude-opus-5-5), Code checker (scheduled), performance reviewer.

Baseline: `960b847`, the "new" commit of the 2026-11-23 review. Runtime changed since then: 6 files under
`scripts/` (PR #75, 0.57.0 first-day customer intake: `morning_text.gd`, `navigation_state.gd`,
`night_session.gd`, `counter_room.gd`, `game_state.gd`, `start_view.gd`; +107/−11 lines). No scene changed.
0.57.1 and 0.57.2 were documentation only.

**Historical evidence imported from PR #78.** Claude's method and timing tables below are retained
unchanged. Codex (GPT-6; exact deployment model id not exposed by this session), ChatGPT Work,
critically revised the conclusions/proposals for 0.57.7; original narrative remains in
[#78](https://github.com/123rearearcode/nighshift_real/pull/78). See the current assessment above.

**Method (recorded by Claude; not rerun by the integrator).**
- Build: official Godot 4.7.2.stable.official.ed1daf0bf, Linux x86_64, run with `--headless` in one
  4-vCPU cloud container.
- Both commits were checked out in git worktrees, imported once each, then run back to back with no other
  Godot process running.
- `tools/profile_bench.gd` ran 8 times per commit: runs 1–4 alternated old then new, and runs 5–8 alternated
  new then old to rule out order effects. `tools/profile_salvage_physics.gd` ran twice per commit. Both
  profiler scripts are identical at the two commits.
- The table gives milliseconds as "run 1 / run 2", using the scripts' own nearest-rank percentiles. The
  bench draw and save rows have 30 samples, so their p99 is the sample maximum.

| Scenario | Mean old | Mean new | p95 old | p95 new | p99 old | p99 new |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| clean_idle_free/physics | 0.293 / 0.342 | 0.335 / 0.276 | 0.329 / 0.381 | 0.361 / 0.298 | 0.377 / 0.491 | 0.412 / 0.368 |
| clean_idle_free/draw_cpu | 0.963 / 1.192 | 0.896 / 1.042 | 1.103 / 1.266 | 1.042 / 1.175 | 1.131 / 7.439 | 1.072 / 1.342 |
| save/full_dirty_pc | 2.833 / 2.587 | 2.413 / 3.356 | 3.008 / 2.865 | 3.063 / 4.338 | 4.057 / 3.247 | 3.307 / 4.958 |
| clean_idle_clamped/physics | 0.346 / 0.284 | 0.276 / 0.338 | 0.398 / 0.317 | 0.301 / 0.385 | 0.423 / 0.345 | 0.318 / 0.584 |
| clean_idle_clamped/draw_cpu | 0.985 / 1.053 | 1.057 / 1.251 | 1.114 / 1.260 | 1.195 / 1.755 | 1.207 / 1.433 | 1.321 / 2.097 |
| brush/physics | 0.507 / 0.447 | 0.499 / 0.532 | 0.629 / 0.513 | 0.659 / 0.809 | 0.799 / 0.747 | 0.743 / 0.951 |
| brush/draw_cpu | 0.997 / 1.068 | 1.264 / 1.041 | 1.127 / 1.296 | 1.710 / 1.129 | 1.172 / 1.530 | 1.744 / 1.430 |
| vacuum_moving/physics | 3.420 / 3.897 | 3.559 / 3.467 | 3.764 / 6.188 | 5.427 / 3.919 | 4.021 / 6.561 | 6.092 / 5.642 |
| vacuum_moving/draw_cpu | 1.030 / 0.997 | 0.960 / 1.032 | 1.214 / 1.129 | 1.067 / 1.250 | 1.347 / 1.178 | 1.152 / 1.377 |
| paste_idle_clamped/physics | 0.085 / 0.090 | 0.075 / 0.086 | 0.110 / 0.121 | 0.098 / 0.105 | 0.132 / 0.194 | 0.102 / 0.207 |
| paste_idle_clamped/draw_cpu | 0.232 / 0.243 | 0.247 / 0.242 | 0.293 / 0.354 | 0.315 / 0.309 | 0.300 / 0.368 | 0.348 / 0.408 |
| paste_flow/physics | 5.488 / 5.376 | 5.320 / 5.751 | 7.327 / 7.179 | 7.037 / 7.450 | 8.012 / 7.497 | 7.515 / 10.641 |
| paste_flow/draw_cpu | 0.321 / 0.309 | 0.299 / 0.311 | 0.380 / 0.384 | 0.371 / 0.397 | 0.619 / 0.396 | 0.389 / 0.428 |
| Salvage 20 bodies / fall-and-settle | 0.688 / 0.711 | 0.659 / 0.633 | 0.962 / 1.000 | 0.940 / 0.838 | 1.451 / 1.515 | 1.183 / 1.167 |
| Salvage 20 bodies / late-settle | 0.745 / 0.636 | 0.713 / 0.632 | 1.313 / 0.753 | 0.935 / 0.823 | 2.879 / 0.931 | 1.443 / 1.093 |
| Salvage 20 bodies / pulling | 0.684 / 0.720 | 0.663 / 0.727 | 0.841 / 0.958 | 0.831 / 0.878 | 0.887 / 1.218 | 0.879 / 1.437 |
| Salvage 50 bodies / fall-and-settle | 1.213 / 1.441 | 1.161 / 1.238 | 1.470 / 2.012 | 1.676 / 1.669 | 2.325 / 2.526 | 2.138 / 2.545 |
| Salvage 50 bodies / late-settle | 1.351 / 1.265 | 1.252 / 1.271 | 1.432 / 1.861 | 1.748 / 1.510 | 13.514 / 2.314 | 3.028 / 4.066 |
| Salvage 50 bodies / pulling | 1.152 / 1.176 | 1.306 / 1.184 | 1.406 / 1.387 | 1.883 / 1.387 | 1.507 / 1.415 | 1.974 / 2.278 |
| Salvage 100 bodies / fall-and-settle | 2.147 / 2.064 | 2.029 / 1.942 | 3.002 / 2.808 | 2.656 / 2.340 | 3.716 / 4.250 | 3.703 / 2.853 |
| Salvage 100 bodies / late-settle | 2.306 / 2.634 | 1.988 / 2.039 | 2.997 / 3.722 | 2.659 / 2.374 | 3.188 / 4.746 | 3.095 / 2.663 |
| Salvage 100 bodies / pulling | 1.990 / 1.967 | 2.171 / 1.960 | 2.446 / 2.333 | 2.979 / 2.276 | 2.733 / 2.744 | 3.209 / 2.808 |

The save row looked higher on new in runs 2–4, so runs 5–8 rechecked it. Means over all 8 bench runs (ms):

| Row (mean, ms) | Old: min – max (median) | New: min – max (median) |
| --- | ---: | ---: |
| save/full_dirty_pc | 2.548 – 3.586 (2.79) | 2.413 – 3.890 (3.27) |
| paste_flow/physics | 4.920 – 6.298 (5.50) | 5.168 – 7.286 (5.74) |

**Integration assessment — 0.57.7, Codex.** The 2.79 → 3.27 ms median of run means differs by
about 0.48 ms (~17%). Overlapping ranges do not establish that this is noise or rule out a shift;
the report does not retain all eight paired run results or an uncertainty analysis. No reliable causal
attribution or current-build regression conclusion follows. Keep these measurements as historical
960b847 → 1897eda evidence, not a performance clearance for 0.57.6's installed art.

The profilers cover bench CPU physics/draw-command generation, bench dust autosave (snapshot and
GameState save) and salvage physics. They do not measure end-to-end acceptance/checkpoint, counter/room entry, texture
loading, GPU/display frame time, the testing lens or under-counter rendering. Proposed follow-ups and
the corrected two-copy refresh count, existing p50 output and full-queue validation requirement are in
[the consolidation](REVIEW_CONSOLIDATION.md#78-retain-historical-data-revise-conclusions-and-proposals).
B57 remains Open; no optimization or recovery policy is implemented by this report.

### 2026-11-23: main c04a278 (0.50.0) → 960b847 (0.56.1)

Signed: Claude (Opus 5.5, model id claude-opus-5-5), Code checker (scheduled), performance reviewer.

Baseline: no earlier scheduled review existed, so the baseline is the main commit from 2 days before
(`c04a278`, main at 21 Nov 00:41 UTC). Runtime changed since then: 51 files under `scripts/` and
`scenes/` (PRs #64–#70: build requests, reviews, rooms, under-counter storage, the testing-bay lens and
the PC-owned part model).

**Method.**
- Build: official Godot 4.7.2.stable.official.ed1daf0bf, Linux x86_64, run with `--headless` in one
  4-vCPU cloud container.
- Both commits were checked out in git worktrees, imported once each, then run back to back with no other
  Godot process running.
- `tools/profile_bench.gd` ran 4 times per commit (alternating old/new). `tools/profile_salvage_physics.gd`
  ran twice per commit. Both profiler scripts are identical at the two commits.
- The table gives milliseconds as "run 1 / run 2", using the scripts' own nearest-rank percentiles. The
  bench draw and save rows have 30 samples, so their p99 is the sample maximum.

| Scenario | Mean old | Mean new | p95 old | p95 new | p99 old | p99 new |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| clean_idle_free/physics | 0.404 / 0.377 | 0.368 / 0.372 | 0.531 / 0.412 | 0.398 / 0.413 | 1.211 / 0.608 | 0.424 / 0.468 |
| clean_idle_free/draw_cpu | 1.054 / 1.013 | 1.018 / 0.966 | 1.666 / 1.386 | 1.457 / 1.050 | 1.686 / 1.446 | 2.189 / 1.142 |
| save/full_dirty_pc | 3.073 / 2.825 | 3.035 / 2.963 | 3.783 / 2.963 | 3.853 / 4.939 | 4.041 / 3.818 | 3.863 / 5.440 |
| clean_idle_clamped/physics | 0.380 / 0.411 | 0.387 / 0.395 | 0.420 / 0.595 | 0.443 / 0.477 | 0.454 / 1.177 | 0.558 / 0.662 |
| clean_idle_clamped/draw_cpu | 1.020 / 0.932 | 1.112 / 1.500 | 1.207 / 1.070 | 1.556 / 1.618 | 1.253 / 1.169 | 1.605 / 1.705 |
| brush/physics | 0.562 / 0.516 | 0.538 / 0.556 | 0.878 / 0.543 | 0.608 / 0.804 | 0.963 / 0.573 | 0.706 / 1.075 |
| brush/draw_cpu | 1.446 / 1.022 | 0.939 / 0.936 | 1.617 / 1.398 | 1.038 / 1.037 | 1.621 / 1.508 | 1.092 / 1.213 |
| vacuum_moving/physics | 4.478 / 4.091 | 3.851 / 3.853 | 7.027 / 6.584 | 4.537 / 4.408 | 7.326 / 11.458 | 7.356 / 6.236 |
| vacuum_moving/draw_cpu | 1.102 / 1.044 | 1.131 / 0.982 | 1.663 / 1.510 | 1.490 / 1.266 | 1.677 / 1.520 | 1.521 / 1.296 |
| paste_idle_clamped/physics | 0.104 / 0.094 | 0.109 / 0.095 | 0.147 / 0.114 | 0.147 / 0.119 | 0.186 / 0.122 | 0.594 / 0.126 |
| paste_idle_clamped/draw_cpu | 0.434 / 0.161 | 0.230 / 0.158 | 0.342 / 0.313 | 0.293 / 0.213 | 6.625 / 0.371 | 1.358 / 0.248 |
| paste_flow/physics | 6.035 / 6.631 | 6.260 / 6.444 | 7.730 / 11.660 | 8.185 / 10.097 | 8.315 / 12.070 | 11.991 / 12.869 |
| paste_flow/draw_cpu | 0.267 / 0.249 | 0.237 / 0.350 | 0.581 / 0.364 | 0.305 / 0.440 | 0.737 / 0.431 | 0.316 / 0.552 |
| Salvage 20 bodies / fall-and-settle | 0.610 / 0.520 | 0.584 / 0.440 | 0.780 / 0.725 | 0.782 / 0.598 | 1.353 / 0.951 | 1.389 / 1.635 |
| Salvage 20 bodies / late-settle | 0.614 / 0.549 | 0.494 / 0.410 | 0.756 / 0.736 | 0.601 / 0.598 | 1.157 / 1.077 | 0.795 / 0.652 |
| Salvage 20 bodies / pulling | 0.592 / 0.595 | 0.590 / 0.469 | 0.764 / 0.749 | 0.785 / 0.610 | 0.848 / 1.106 | 0.887 / 0.756 |
| Salvage 50 bodies / fall-and-settle | 1.027 / 0.891 | 0.986 / 0.923 | 1.467 / 1.196 | 1.330 / 1.279 | 1.843 / 1.378 | 1.572 / 1.573 |
| Salvage 50 bodies / late-settle | 1.278 / 0.810 | 0.931 / 0.949 | 1.561 / 1.068 | 1.293 / 1.251 | 1.809 / 1.232 | 1.444 / 1.302 |
| Salvage 50 bodies / pulling | 1.024 / 0.900 | 1.138 / 0.966 | 1.392 / 1.179 | 1.544 / 1.254 | 1.571 / 1.209 | 1.695 / 1.556 |
| Salvage 100 bodies / fall-and-settle | 2.073 / 1.818 | 2.180 / 1.725 | 2.822 / 2.385 | 2.783 / 2.319 | 3.500 / 2.698 | 3.022 / 2.385 |
| Salvage 100 bodies / late-settle | 2.109 / 1.821 | 2.491 / 1.792 | 2.703 / 2.233 | 2.752 / 2.293 | 3.474 / 2.325 | 3.184 / 2.484 |
| Salvage 100 bodies / pulling | 2.062 / 1.701 | 2.058 / 1.775 | 2.672 / 2.221 | 2.739 / 2.315 | 2.802 / 2.264 | 3.035 / 2.426 |

Two rows looked higher on new in runs 1–2, so bench runs 3 and 4 (old / new) rechecked them:

| Row (mean, ms) | Old run 3 / run 4 | New run 3 / run 4 |
| --- | ---: | ---: |
| save/full_dirty_pc | 3.172 / 2.809 | 2.964 / 3.324 |
| clean_idle_clamped/draw_cpu | 1.362 / 0.904 | 1.345 / 0.964 |

Across all four runs, the old and new ranges overlap.

**Result: no reproducible regression in the profiled scenarios.** Every row is within run-to-run noise in
this container. The changes since 0.50.0 do not touch the bench, the tool rig or salvage physics, which is
all these profilers measure. The new rooms, the lens and the storage views are not covered by any profiler.

**Extra measurement: build-request search (scratch script, not committed).** `BuildRequest.cheapest`
(added in 0.51.0) runs on the night→morning step, which no profiler covers. I timed it at `960b847` with a
throwaway SceneTree script, two runs each:

| Measurement | Mean (ms) | p50 (ms) | p95 (ms) | Max (ms) |
| --- | ---: | ---: | ---: | ---: |
| `BuildRequest.cheapest`, 108 need/form/want combinations | 15.4 / 14.2 | 9.4 / 9.1 | 47.7 / 40.1 | 59.9 / 58.6 |
| `TicketGenerator.draw_build`, 24 slots, money 500 | 18.3 / 18.8 | 15.3 / 13.9 | 39.6 / 42.5 | 47.2 / 45.1 |
| `TicketGenerator.draw_build`, 24 slots, **money 0** | **165 / 166** | 175 / 183 | 282 / 262 | 306 / 317 |

The 24 slots are nights 4, 6, 8 and 12 × 6 slots, seed 12345. At money 0, 17 of the 24 slots found no
affordable request, so they ran all 12 attempts.

**Code observations (changed runtime code)**
1. **Brute-force search, nothing cached.** `scripts/rules/build_request.gd` `cheapest()` tries every CPU ×
   every GPU set (tower: all pairs) × cases × quiet options. Each combination calls `_cheapest()` twice (a
   Callable per catalogue part) and `PcBuild.stats()`. `_cheapest_sum()` rebuilds every RAM/storage
   combination on each call. The result depends only on (needs, form, wants) and a fixed catalogue, yet
   nothing is cached.
2. **Late affordability check (filed as B57).** `scripts/rules/ticket_generator.gd` `draw_build()` calls
   `cheapest()` twice per attempt (base and with wants), for up to `DRAWS` = 12 attempts. It checks
   `base.cost > money + deposit` only after the second call. When the shop is short of money, every
   attempt does both searches and then fails. `night_session.gd` `_arrivals()` runs this synchronously for
   each build-request slot (up to 3 arrivals), so a poor shop can stall the morning step for roughly
   0.5–1 s. This estimate comes from the per-slot timings above; the full morning step was not timed.
   *Follow-up, 0.58.7 (Claude):* B57 fixed by remembering `cheapest()` answers and pruning combinations
   that cannot beat the best. The earlier affordability check was not used: the deposit depends on the
   full (with-wants) cost, so checking first would change which requests appear.
3. **Lens re-reads the record every frame.** `scripts/night/testing_bay_view.gd`: while the lens is held,
   `_process` and `_draw` call `_record()` several times per frame (`spot_under_lens`, `looked`,
   `_draw_spots`, `_draw_lens`). Each call is `GameState.stock_record()`, which deep-copies the record, and
   `looked()` also rebuilds `PartCondition.known()`. The dictionaries are small, so the cost is minor, but
   it runs every frame while the lens dwells. Every mouse-motion event also calls `Input.set_mouse_mode`,
   even when the mode has not changed.
4. **Repeated placement filter.** `scripts/rooms/under_counter_view.gd`: `here()` filters every placement
   through a lambda, and the view calls it several times per redraw and per `_refresh` (twice in one format
   string). During a drag, every mouse-motion event queues a redraw. This is cheap at today's item counts
   and grows linearly with them. Saves (`store.write`) run on drop, bring and send, never per frame, which
   is acceptable.
5. **Bounded state, no issue.** In `scripts/state/game_state.gd`, `reviews` is capped at 40 and
   `fake_orders` at 10, so neither grows without bound. `scripts/rooms/room_view.gd` runs `find_children`
   only on setup. Hotspots redraw only on hover or state change.

**Optimisation proposals (ranked; not implemented by the checker)**
1. `scripts/rules/ticket_generator.gd` (gameplay owner): in `draw_build`, check affordability right after
   computing `base`, before computing `full`. The deposit depends on the budget, so either bound it with
   the largest margin or derive the budget from `base` first. This keeps results identical and should
   roughly halve the cost of each failing attempt.
2. `scripts/rules/build_request.gd`: memoise `cheapest()` on (needs, form, sorted want ids) for the session.
   Also memoise `_cheapest_sum()` on (type, need, most) and `_gpu_sets(form)`. The catalogue is constant,
   so repeat attempts and later mornings reuse the results. Add a test that memoised and fresh results
   match.
3. `scripts/rules/build_request.gd`: prune the search. Sort CPUs by price and stop once the CPU alone costs
   more than the best total. Pick the cooler and PSU once per (CPU watts, load) instead of once per case.
4. `scripts/night/testing_bay_view.gd` (0.56.0 owner): read the record once per frame, or cache it until
   `_after`/`_refresh`. Call `set_mouse_mode` only when the wanted mode changes. Turn `set_process` off
   while the lens is down.
5. `tools/` (Claude, engineering): add a morning-step case to a profiler that times `_arrivals` at low and
   normal cash, so later reviews measure it directly instead of with a scratch script.
