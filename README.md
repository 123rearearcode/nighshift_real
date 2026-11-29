# Nightshift - Godot Foundation Trial (v0.59.21)

0.59.2, the first day from the notebook: what customers hand over waits on the counter until you put it away or carry it (one thing in your arms); a small backpack is 8 x 6 and slides in when you rest the pointer on the right edge; the stock room is seen from the front; the laptop is drawn at a tower's scale; laptops under a pile can crack their lid; on the repair bench you lift the PC onto the mat, unscrew it and take the panel off; the thermal steps are a movable manual; customers slide in and out; buying reviews shows on the till at once (B85). The approved laptop art is in; the new art waits for approval. Stacked on PR #101.

0.59.1 adds laptops (D185): smaller in storage and stackable up to three high, case and motherboard locked, only memory and the drive change, quicker to clean but hotter when dirty. Mara brings one. The laptop art awaits approval. Stacked on PR #99.

0.59.0: the customer's PC boots on the diagnostic monitor. Switch it on: the BIOS, the shop's NightBoot USB stick (a boot menu counting down), then Windough 98, a goofy Windows. The shop's apps are desktop icons (double click to open them in a window); Begin has Programs, a readme from the last technician and Shut Down. A PC that will not start just shows NO SIGNAL.

0.58.11 records the core philosophy for meaningful, thematic interactions, retires the six-part
minigame plan and updates the reference roadmap. Claude owns the replacement monitor desktop work;
GPU artifacting remains a possible future symptom. This is a documentation update; gameplay is unchanged.

0.58.10 keeps the counter’s approved art cached between room visits (B74). This is PR #97, stacked after PR #96 (0.58.9); merge #96 first. The first visit still loads the art once. See [counter loading evidence](docs/COUNTER_LOADING.md).

0.58.9: customers talk when they come in (click or Space unrolls each line, then the ticket slip); the counter starts with the two-tone oil paint, and the other walls (cream tiles, pine and 70s wallpaper, blue plaster, the old teal tiles) are sold at the store; the vacuum switch no longer shows while you mount the cooler.

0.58.8 puts the repair bench on your desk painting: wooden boards, the teal mat under the PC (pixelated), and the controls on the dark tool tray.

0.58.7 makes the latest build more trustworthy: pausing with the magnifying glass shows the cursor (B55), the stock room no longer draws marks for things under the counter or in your backpack (B56), mornings with little cash no longer stall (B57), the collection slip stops calling a kept old part "working" (B71), and the repair bench shows your saved paste result, meters and screws after you leave and come back, with the paste amount split into on the CPU and beside it.

## Controls (current, 0.59.0)

- **Anywhere:** F10 pauses (Resume, Settings, Title screen); Esc closes the pause. **B** opens your backpack in any room.
- **Repair bench:** 1 brush, 2 vacuum, 3 move parts, 4 dust pick. **V** switches the vacuum on and off (holding it still gives a short burst). Mouse wheel or Q/E turns the tool; right-drag throws it; Shift + right-drag moves the hose.
- **At the counter:** a customer talks first: click anywhere, Space or Enter to unroll their lines, then the ticket slip shows.
- **Diagnostic monitor:** switch the PC on; click or press Enter to skip the boot; double click an icon (or select it and press Enter) to open an app; Begin for the menu.
- **Testing bay:** pick up the magnifying glass and hold it over a spot; Esc or a right-click puts it down.

Older notes below describe each version as it was; where they disagree with this list, this list is current.

0.58.6 puts the roadmap in the repo (`docs/roadmap.json`) for every AI working on the game.

0.58.5 puts the approved termopan doors, PVC shutter, radiator and linoleum floor in the counter room, and brings the name of each place back onto its wall.

0.58.4 fixes the brush flooding the PC with dust, gives the vacuum an on/off switch (V), removes the hose clamp and the pick's stray mark, puts Hudici Dan's PC (with a crypto miner) in storage for playtesting, and adds your backpack: a personal inventory you open in any room (B), with bigger backpacks at the store.

0.58.3 adds the cable box: carry it between the counter, the workshop and the van; moving it tangles the loose cables; open it and pull the cables free by their plugs (the wrong plug tightens the knot and can snap the cable); tie cables with zip ties or velcro straps from the store so they never tangle.

0.58.2 backs up the save every morning (the last three mornings of this playthrough are kept) and, if the ticket book is ever damaged, offers to restore this morning's backup instead of getting stuck (B59).

0.58.1 fixes the testing bay's magnifying glass: it now shows the clues it has already revealed (B61).

0.58.0 makes Task Manajer livelier and easy to read: Read scan clues, click an app to find out what it does, stop the trouble and its returning helper, turn off Start with PC for that helper, then Reboot & verify. Adware makes ridiculous adverts; miners garble their names and hog power. The six rows stay fixed. Settings (title or Pause) has Reduce flashing and movement: steady colours, no shake and slower text, with the same clues and rules. Costs remain ten night minutes per attempt.

Claude's PRs #87/#88 were reviewed before this feature; B63 is a reproduced save-recovery issue in unmerged #88. See [review](docs/PR_87_88_REVIEW.md). This branch is based on main 0.57.9 and does not include those unmerged fixes.

0.57.9 lays the counter room out the way the user drew it: the front wall faces you flat, with the glass door and shop window on the left under one shutter box and the workshop door on the right, all from the art already in the game.

0.57.8 puts Batch C in the game: the PC lies open on the repair bench with the approved case, board, parts, fans, dust, pixel-art tools and paste socket; the hardware board uses the same pictures; the testing bay shows the inspection close-ups with a real magnifying glass; the monitor and phone have frames. Every scene takes item pictures from one place. Storage under the counter now pulls up from the bottom edge (no button), and items there can be clicked up and turned. The workshop door fits its frame and the shop window shows the street at eye level.

0.57.7 reconciled the code-checker and performance reviews against current main (B59 stays open; no gameplay change).

0.57.6 added the Batch C art (open case and board, close-up hardware, pixel-art tools, dust/paste/fan/damage layers, screen frames) as approved drafts; the pixel tools await approval and nothing is in the game yet.

0.57.5 integrated the user-approved Batch A revision-02 counter environment on top of Claude's
merged Batch B PR #79: morning/dusk street, separate door/sign/shutter layers, counter occlusion,
aligned customers/PC/clipboard and wood storage interior/rim around the existing 20×10 grid.
Cash, shift and phone remain visible UI controls; the clipboard is the only initial loose tabletop prop.
Start New game to see Mara and Relu at the counter. Exact source hashes and approval:
[Batch A manifest](art/rooms/counter_batch_a/manifest.json); [shared anchors](art/rooms/counter_batch_a/layout.json).
The source artwork is unchanged; native pixel cleanup and a human in-game playtest remain separate.

Art contributors start with [ART_PRODUCTION_PROGRESS](docs/ART_PRODUCTION_PROGRESS.md). Human approval of exact artwork revisions is required before in-game installation; the first-day list will be retired after migration.

0.57.6 adds the Batch C art (open case and board, close-up hardware, pixel-art tools, dust/paste/fan/damage layers, screen frames) as approved drafts; the pixel tools await approval and nothing is in the game yet. 0.57.3 put the first approved art in the game: Mara and Relu at the counter window, the ticket clipboard and its close-up, the customer PC on the counter, and pictures for everything in the under-counter storage (comic-style parts, pixel-art PCs and tools). 0.57.2 added permanent art-progress routing and the human-approval rule.

0.57.0 starts New game with untimed customer intake at the counter, then night one. Acceptance progress survives Continue; existing saves skip the opening. Art creation credits/checklists remain required.

0.56.3 adds [asset credits/status](docs/ART_ASSET_LOG.md) and checkable creation tasks to the first-day checklist. Customer-first opening is authorized for a separate gameplay PR.

0.56.2 documents the first-day art slice: [art direction](docs/ART_DIRECTION.md), [asset checklist](docs/FIRST_DAY_ART_CHECKLIST.md) and existing references. No new art or runtime changes.

0.56.1 integrates the checker reports B55/B56 after the store/storage and magnifying-glass releases. Both reports remain Open and unverified; runtime is unchanged from 0.56.0.

0.56.0: the testing bay has a **magnifying glass**. Pick it up and hold it over a spot on the part for a
close look (placeholder drawing until the parts have art).

0.55.0: the tool catalogue left the counter; tool upgrades are sold at **the store** down the street
(outside, next to the parts supplier, which is a different place still to come). Under the counter window
there is now **storage**: a 20 × 10 grid where you can keep parts, tools and PCs close at hand.

0.54.2 integrates the dedicated Code checker documentation from PR #68. Game code remains identical to 0.54.0; see docs/CODE_CHECKER.md and HANDOFF.md.

0.54.1 integrates all pending PRs and archives the old PC-model proposals as historical reference. Runtime is identical to 0.54.0; see HANDOFF.md for the current Claude resume prompt.

0.54.0 fixes delivered component identity/condition loss: individual shop-part records transfer with
the PC before stock is consumed. Dead/degraded parts keep their real behaviour after collection and
reload; removed/refitted parts retain uid/defect; comeback receipts and the customer's loose-parts bag
retain the same records. Marked labels remain player knowledge, not physical repairs.

This is stacked after PR #66 (Rooms), preserving #64 builds and #65 reviews. L1 legacy original-part
migration and L2 orphan recovery remain open; the clock and drawer-overflow tasks are now separate
L4/L5 entries. Next structural review remains 0.60.0. See HANDOFF.md for Claude's resume instructions.

0.53.0 removes the menus. You start at the **shop counter**: the front door on the left takes you
outside (your van drives to the salvage dump), the back door takes you into the workshop (repair bench,
hardware board, diagnostic monitor, testing bay, and the stock room with your PCs). On the counter: the
till, the ticket clipboard, your phone and the tool catalogue. Pull the shutter to end the night; in the
morning the shutter goes up and every customer walks in to the counter, one at a time. The rooms use
placeholder boxes until real art is added: see `docs/ROOM_ART_GUIDE.md` (press F3 in a room to see every
clickable spot).

0.52.0 is session 3.8, **trust and reviews** (no elegance score). Every customer who collects writes a
review on your shop's page, stars plus a comment, and some are petty about it. Good work raises your
shop's **trustworthiness** and with it the **shop level** (upgrades come later). It only drops when a
customer **finds out** something a few mornings later: toothpaste under the cooler, a "new" part that was
second-hand, a build worth half its price, a loose GPU, and they say so online. Open your **Phone** on the
Activities screen to read every review, and to buy five-star ones from ReviewBoost. The review site
checks each morning, and if it catches them, it removes them all and flags your shop.

0.51.0 is session 3.7, **build requests**. From night 4 some customers ask the shop to build them a new
PC: a use (office work, a kid's PC, gaming, video editing, mining, …), a few wishes (quiet, room to grow,
a favourite brand, extra storage) and a budget. They pay half up front and the rest when they collect;
whatever the parts did not cost is your profit. The build starts as an empty basic case with a cheap
motherboard; swap the case or board while it is empty, order parts and fit them at the hardware bench.
Every part you fit costs night time. The pickup checks the needs (hard) and the wishes (soft).

0.50.0 is session 3.6, the **testing bay** (Activities > Testing bay). Salvage finds and customers'
replaced parts now land in your stock as **untested**: nobody knows if they work. At the bay you look
closely at each part's spots for burn marks, bulging capacitors and smells, then run a quick or a long
test on the rig (night minutes). Some faults only show in the long test. Then make your own call: mark it
working, degraded or dead, or sell it for scrap. An untested spare used as a test part behaves as it
really is, so a bad spare can mislead a diagnosis. This release also holds the 0.50.0 structural review.

0.49.0 adds the approved calmer **Task Manajer** anti-virus minigame. On a booted infected PC, run
Anti-virus scan, then Remove threat. Stop the source and its Zombie watchdog, disable auto-start and
Reboot & verify. Rows stay fixed, only a miner changes its alias slowly, and adware shows one occasional
advert. Protected miners ask for a silly override word: typing is automatically UPPERCASE and either
SEND or Enter submits it. The action pauses while typing, with no countdown. A cleanup attempt spends
10 night minutes on entry (trial tuning); failures, stopping and power-off retain the infection.

This is a detour after session 3.5, not the testing bay. Claude resumes **3.6 Testing bay** next, with
its design conversation first. The remaining release slots shift to 0.50.0 (bay + structural review),
0.51.0 (build requests), 0.52.0 (elegance/reviews). The diagnosis manual stays deferred. See HANDOFF.md.
This branch is stacked on PR #61 (0.48.1); review/merge #61 first, then this feature. No automatic merge.

0.48.1 adds the **motherboard** as one of the PC's parts: it shows on the hardware bench under its model
name and can come out of the case only after every other part is out (fit it back before anything goes
in). The GPU's bracket screws now sit on the card's rear bracket instead of on the second PCIe slot. The
vacuum keeps its bin and hose contents across screens and reloads, and paste pressed before leaving the
repair bench (or closing the game) stays as pressed.

0.48.0 is session 3.5, **generated tickets**. After the first night (Mara and Relu), new customers walk
in every morning: how many depends on the shop's **online rating** (stars from recent pickups) and its
**reputation** (how much customers trust it). Some are regulars coming back, most are new people
(regulars, gamers and clueless customers who ask for the wrong thing), each with their own PC and a
problem drawn for that night. Later nights bring harder problems. Every case can be solved, sometimes
only by buying a known-good part to test with, and can end with a happy customer.

0.48.0 also includes 0.47.1 (Codex, PR #60): the bug register is reconciled and checked automatically,
with complete part-lifecycle regressions across two PCs. The staged customer-part identity work remains
explicit in docs/PART_LIFECYCLE.md and the handoff.

0.47.0 is session 3.4, Diagnosis (D150). Every PC has a **Findings** notebook (a tab beside the monitor)
that keeps what you saw at the benches, what each test measured and what you changed, stamped with the
night clock; old readings stay but are marked outdated once the PC changes. The long load test is now its
own monitor app, the **Stress lab**: temperature readings over the run, loud fans, and when it crashes.
Timed tests no longer start if they would run past 06:00. The diagnosis manual is a separate later item.

0.46.3 fixes the PR #57 cross-review findings: collection keeps the actual fitted build; damage to a
shop test part stays with it rather than the customer's original; hardware changes invalidate old
measurements; starter RAM/CPU work as test parts. A handed-over starter CPU is not recreated on load.
The compatibility PR remains separate from the later diagnosis/manual feature work.

0.46.2 is a compatibility patch (D150): no screen reveals a part's hidden health any more, and parts
you fit stay yours until the customer collects. 0.46.1 was a documentation-only handoff correction.

New in 0.46.2: **the game no longer tells you which part is faulty.** A part that does not work looks
like any other; a boot shows only what you would see ("fans spin, but no image"). Parts that are OUT of
the PC are still named, and damage you cause yourself (snapping a part with the pick) is still marked
DAMAGED. Anything you own and that fits may go into an empty slot, whatever the customer's part's
health. A part you fit stays **your stock** until the customer collects: take it out and it goes back
to the drawer. At collection it goes home with the PC; if it replaced the customer's WORKING part, that
original comes back to your stock (you paid for the new one). The morning report says what you kept.

New in 0.46.0: **every part comes out at the hardware bench.** CPU, RAM, drives and the PSU can be
dragged into the drawer and back (the cooler comes off before the CPU, as in a real PC). The board has a
second PCIe slot for a second graphics card, two drive slots and a PSU connector. **Order parts** (bottom
right) buys any part from the catalogue into the drawer; drag it into an empty slot to fit it. A bought
card or cooler can also upgrade a working one you took out: the customer's old part stays in the drawer
as theirs, and you can swap it back. A PC with no CPU, RAM, drive or PSU will not start. Parts you fit are
a gift for now (charging the customer is for later).

New in 0.45.0: **real hardware.** Every PC is now made of named parts (close parodies: Intol, AMB,
Nvidya, Corsare...) with six stats: processing, graphics, RAM, storage, PSU and cooler. Too small a PSU
and the PC will not start; too small a cooler and it runs hot. 100 is a soft ceiling (the best single
GPU is 98); several GPUs add up. The ticket, the monitor's Work tab and the hardware bench show every
part by name. Today's two customers run exactly as before. The full list is in docs/HARDWARE_CATALOG.md.

New in 0.44.1 (your playtest of the thermal service): a **guide** under the paste panel always shows
the steps (Film > Paste > Press + screws > Lever > Wipe extra > Done) and one line saying what to do NOW.
You can now **screw while holding Space**: right-click the screwdriver during the press and tighten the
corner screws while Space keeps the cooler down. After the lever the **cooler stays visible** (locked
frame with its tight screws, the paste seen through it) and a verdict shows the grade. Wiping the
squeezed-out paste now updates the figure live and says **"Clean"** when it is done, then
**"Thermal service DONE"** and what comes next.

New in 0.44.0: **the night ends and the morning comes.** On Activities, **End the night** (at 06:00
it is the only choice left; the monitor's timed tests stop). Every customer you called collects their
PC exactly as it is: they pay if it starts, react to what they notice (film left on, pop-ups, loud fans),
and trust moves. Loose GPU screws and an unstable overclock are not noticed at pickup: they bring the
customer back two mornings later. The **morning report** has one card per PC (collected, came back,
still waiting, new ticket); hover a card to see the PC's state. Each collected PC makes room for a new
customer. Then start the next night.

New in 0.43.0: **tickets and pickup.** Right-click a customer PC in the workshop room, or right-click
the ticket (the customer and ticket name at the top of the workbench), to **Mark ready for pickup** (a
yellow READY sticker: your own note, it changes nothing) or **Call the customer** (a green CALLED tag:
they collect the PC next morning, exactly as you leave it). Both can be undone. Click the ticket to read
it in full: customer, what they say, what they want, pay and the machine. The morning itself (collection,
pay, the report) comes in the next release.

New in 0.42.0: **Activities → Workshop room → PC slot → workbench**, with no extra service menu.
Use Repair / Hardware / Diagnostic monitor tabs for the SAME customer's PC. ← Room returns directly
to storage; Activities stays top-right. Arrange room reveals furniture editing; normal mode stays
focused on parts and PCs. Layouts autosave; Retry appears only after a failed write.
Continue resumes your last activity/PC/view. Pause offers Resume, sound Settings and Title screen;
F10 toggles Pause, Escape closes it. Finish/cancel running monitor tests before changing views.
All 0.38–0.41 hardware, installation, malware, overclock, Shop and monitor features are retained.
Rules for future menu work: docs/MENU_NAVIGATION.md. Use a fresh v0.42.0 source folder to playtest.

New in 0.41.2: nothing to see. The repair bench's code was split into smaller pieces so the next
releases (tickets, pickup, the morning report) can be built safely. The bench should behave exactly as before.

New in 0.41.0: **the monitor measures, and measuring takes time.** Running a game now takes 30 minutes of
the night (a few real seconds, with a progress bar); the long stress test takes 20. A night clock shows
the time (there is no end-of-night rule yet). "Final / thermal check" is now **Hardware check**: it only
says whether every part is in place, working and the cooler locked. Beside the monitor there are two tabs:
**Work + match** (the main one: what you have done to this PC, and how what you have MEASURED matches the
customer's request) and **Client**. Temperatures now come from game and stress tests.

New in 0.40.0: **the diagnostic monitor's last two apps work.** Anti-virus: some PCs arrive infected
(the customer only hints: pop-ups, fans spinning up). Scan, then Remove threat; if you never scan, the
customer finds it at pickup. Overclocker: raise the CPU multiplier for more FPS; voltage keeps it stable
but heats it. The heat shows in every check; instability does not: a quick stress test only catches a
crashing setting, the long test ($2) catches a marginal one, and a marginal one left on crashes at the
customer's home. All numbers are trial proposals.

New in 0.39.0: **the hardware bench now shows the PC of the ticket you are working on** (its CPU, RAM, GPU
and cooler; anything you removed or broke at the repair bench is in the drawer, and what you move there
is what the repair bench sees). A new **screwdriver** is needed for every screw: at the repair bench
the four cooler screws come AFTER the press has finished and BEFORE the lever; at the hardware bench the
GPU's two bracket screws are tightened with the screwdriver from the tray. Skipped GPU screws are a hidden
pickup fault. The third Activities button is now the **Shop**, where all tool upgrades are sold.

New in 0.38.0: **installing the cooler now has technique.** On the Thermal service tab the "Cooler base"
button peels the clear plastic film off the cooler's contact plate (people forget it). While the
cooler is pressed down, click the four corner screws: tighten opposite corners in turn, two passes
each, then click the lever. The bench never tells you if you did it right. Mistakes are invisible to
your own final check and only show when the customer uses the PC (their pickup score and complaint).
See docs/INSTALL_TECHNIQUE.md. This is stacked on Codex's unmerged PR #41 (0.37.0).

New in 0.37.0: Cleaning is teal and Thermal service purple. Pick up the syringe/cloth physically;
the redundant tool-toggle button is gone. Choose Normal thermal paste, Super-paste or Toothpaste
from the Paste menu (wipe/reset before changing a layer). Super-paste has a subtle blue-purple hue
and improves cooling; trial cost $6 / benefit −4°C at equal contact, versus normal $3.
Mount cooler appears below the socket only when there is paste and the cooler is not already
being mounted/graded. The vacuum bin now has a RETRACT push-button; the separate spool is gone.
Extract/import the fresh v0.37.0 folder and confirm that title version. See docs/THERMAL_SERVICE.md.

New in 0.36.0: **New Game → Activities → Workshop room → drag a customer PC into the right-hand
workshop slot.** The selected PC opens its workshop. To change PCs, return to the room and drag
another in. A marked rack reservation remains for the PC on the bench; it is the same PC.
All six night work screens have Activities in the same top-right position. No rack-list buttons,
PC dropdown or duplicate Storage shortcut on the title/activity menus.

**Use the new build:** close the old demo, extract the v0.37.0 ZIP into a fresh folder, then in
Godot Project Manager choose Import and select that folder's project.godot. Confirm **v0.37.0**
on the title/room screen before testing. The attached 02:05 recording shows v0.32.0 and its old
self-freeing rack-selector implementation; the direct room fix was introduced in v0.33.0.
Do not delete your saves or overwrite an old project folder to install this source package.
See docs/ROOM_WORKSHOP.md for controls and persistence limits.

New in 0.35.0: New Game → Workshop → Diagnostic monitor. PCs start OFF: use Switch PC ON,
then Boot check, thermal/final report, or Vapor → buy/run Counter Stroke 2. Tests do not complete
or pay night jobs. Anti-virus/overclocker are marked upcoming. Cloth pickup/wipe edge tightened.
See docs/SOFTWARE_WAVE_2.md. Existing explicit saved power state is retained.

**0.34.0 bench feel:** Brush starts equipped (1); Vacuum is 2. The spool really shortens deployed
hose and keeps it short until the nozzle/hose is pulled out. Heavy salvage can be nudged while
remaining too heavy to lift casually. Room update 0.33.0 was approved and merged as PR #40.
See docs/BENCH_FEEL_0_34.md for details and limits.


**Local 0.33.0 room update:** F5 → Storage rack. Furniture is shown together in a 4×2 floor grid;
there are no per-rack selector buttons. Add furniture, drag its title bar to an empty bay, and use
wheel zoom / middle-drag pan or Fit furniture / Entire room. Storage v1 layouts migrate automatically.
Based on integrated main 0.32.0. Code remains local under the user's no-push instruction; use the
0.33.0 ZIP to playtest. See docs/STORAGE_ROOM.md and docs/REVIEW_0_32.md.


**Salvage variety (0.31.0):** each Salvage arrival is a fresh random pile with fourteen collectible kinds,
varied containers and heavy obstacles; cargo stays yours. See docs/SALVAGE_VARIETY.md.

**Night workshop (0.30.0):** F5 → New game → Activities. Workshop lets you switch between two
customer repair PCs, clean/repaste them and run a diagnosis without ending the job. Salvage is now
under Activities. Storage has three-shelf racks. Good cooler mounts commit with the lever.
Both this branch and the previous rack PR are intentionally unmerged. See
[night-workshop controls and limits](docs/NIGHT_WORKSHOP.md). Existing saves retain their real ticket;
start a New Game to try the two-PC setup.


**Previous rack feature:** F5 → **Storage rack** (right side of the menu). Arrange real PCs, kit tools
and stock on shelves; rotate with R/E or Q, expand with racks/cabinets/tool boards. Layout autosaves.
Furniture is free in this prototype. Capacity integration with buying/intake remains a follow-up;
see [storage controls and boundaries](docs/STORAGE.md). Branch is intentionally unmerged.



**Try salvage:** F5 → **Salvage demo**. Pick a car/site; hold left to lift, drag cover into the sorting
area, E to open/strip, Q/E or wheel to turn carried finds. Lift the whole object over the dumpster rim,
then release over free trunk cells to pack. This trial uses real 2D gravity, collisions and a force-based mouse grip.
Drive home, unload to the demo shelf, or advance the demo night to see site refreshes. P pauses;
Esc cancels. This isolated demo lasts only until app exit/Reset; it does not replace your repair save,
advance the campaign day or grant repair stock. Cars, timings, loot and refresh rates are prototype tuning.

**0.18.0 adds trapped-dust threads and clearer bench controls.** Short tails protrude from under parts: precise vacuuming pulls them free slowly; removing the part is easier. Drag the clamp with either mouse button; a stationary left click unclips. The standard hose now only just reaches the far-left corner with careful rotation. Tools can be put down throughout cooler mounting, including after the pressing timer expires. Cooler visual redesign is proposed in `docs/DESIGN_PROPOSALS.md` section 6.


A small playable foundation for the PC repair/shop game. Placeholder shapes and text, one overheating repair ticket, shared player parts storage, tabletop handling and thermal-paste activity. This is not the complete game.

## Open this build
1. Close any running older copy of the game/editor.
2. Unzip `nightshift_godot_trial_v0.24.0.zip` into a new folder. Keep the previous version as a fallback.
3. In Godot Project Manager choose **Import**, select `nightshift_godot_trial/project.godot`, then **Import & Edit**.
4. Press **F5** for the start screen. Choose **New game** to open the demo, or **Load game** to resume. Starting over asks before replacing an existing save. The shop has a **Main menu** button that saves before returning.

Engine: **Godot 4.7.2** is the user's real version (confirmed by the user on 2026-11-12; a brief 4.6.3 claim in 0.11.1 and 0.11.2 was a mistake). Codex's automated checks ran in Godot 4.6.3, so they are close but are not a run on 4.7.2. **Since 0.12.3 the automated checks also run on Godot 4.7.2 itself** (GitHub Actions, headless): 172 data schema checks and 344 regression checks, 0 failures on version 0.12.2. That does not cover looks, feel or mouse and keyboard play. See CHANGELOG.md for exact checks.

## Repair bench: tools and dust
Open **Repair bench** from the shop.

- **1 Brush**, **2 Vacuum**, **3 Move parts**, **4 Dust pick** (since 0.34.0; this line said vacuum first until 0.58.7). The buttons are colour-coded.
- Left-hold uses a selected tool. The nozzle/bristles follow with gentle lag; their actual contact point acts on dust.
- Right-drag/release tosses a tool. It hops, spins, rebounds off the worktable edges and settles. Click a resting tool or press its hotkey to equip again.
- The brush has bending bristles. Moving it loosens dust and, once loose enough, tosses it: the dust slides and spins across the case, catches under installed GPU/cooler or in the filter, and settles on another surface. The case walls contain it. Extracted-part surface dirt stays on its service tray. Light contact loosens gradually; fast strokes flick dirt. A new Case interior progress row tracks scattered dirt; affected areas can become dirty again. Long chains also chip off small specks. The brush never removes dust; only the vacuum does. With a tool in hand, a left click always uses it; to swap, press 1/2/4, use the buttons, or click a resting tool with empty hands. Turn the held tool with the middle mouse (spin the wheel, or hold the middle button and drag sideways) or Q/E. The dust filter is clogged: its dust grips 1.5 times harder, so it takes longer to clear (intended). The hose also lies around parts still fitted in the PC.
- A held tool follows the cursor but can never leave the bench, even when the cursor does. Dragged parts are kept on the bench too, and held drawer parts stay inside the window.
- Tools and loose parts on the bench are solid rotated boxes: a held tool or dragged part shoves the others aside, thrown pieces bounce off each other, and heavier pieces (the vacuum, the GPU) push lighter ones (the cloth) more than the other way round. Pieces hopping through the air pass over others.
- The vacuum has a physics hose that runs to the dust bin (bottom right of the bench). It lies around component housings, and tools pass above it. It is only 560 px long: when it is taut it tugs the vacuum back (it can stretch at most 4% past its length). The "longer vacuum hose" upgrade in the shop makes it 760 px. The base hose is calibrated to reach the far-left case corner when turned and routed carefully; an owned longer-hose upgrade still increases reach. The hose is see-through: swallowed dust rides it to the bin and fills the bin when it arrives (with the suction off, it waits in the hose). Shift + right-drag the hose to move it (the held tool is put down); with empty hands, right-drag also works. (0.58.4: the hose clamp described in the next sentences was removed.) Drop the carried section in HOSE CLAMP to park it; left-click the clamp with empty hands or grab the hose again to release it. Left- or right-drag the clamp to move it around the desk; a stationary left click releases the hose. Its whole footprint stays outside the PC and clear of the bin; a parked section must remain within reach. Blocked placement turns the clamp red. A too-short bin-side section cannot reach it. The hose follows complete rectangular component housings and slides beneath tools; a right-drag of a held tool cannot accidentally grab the hose underneath. The clamp and hose arrangement are session-local, like tool positions. The clamp can be turned while carried (wheel or Q/E). Dropping the hose on the clamp always clips a section that can stay stretched there. A spool sits beside the bin: click it and it reels the hose in, dragging the vacuum back to it (pick the vacuum up to stop the reel). The hose end is always attached to the vacuum; a hose clipped in the clamp near its nozzle keeps the vacuum on a short leash. The PC case has a power button (top-right): while off, the fans wind down; the state is saved. A trash can sits on the tray: with empty hands, left-press a loose item (nothing spawns them yet; they are coming) to carry it, and drop it on the can to throw it away. Everything that reaches the bin fills it (it holds 140 units, about half a dirty PC); when it is full the vacuum stops pulling until you click the bin to empty it. The bin is not saved yet. Faint floating dust drifts over dusty parts and bursts up when the brush kicks dust (cosmetic only).
- In Move parts mode, HOLD on a fitted cooler/GPU to unscrew it (1.2 s, a progress ring at the cursor; letting go or slipping off cancels), then drag it to the service tray to expose protected dust underneath, then refit. A part lying in the tray lifts instantly. A fast release away from its mount throws the component over the worktable; pick it up at its physical position to recover it.
- The pick inspects trapped dust beneath installed cooler/GPU on hover. Hold for a provisional 0.8-second extraction attempt with 12% damage risk. Hovering alone is safe. Safe removal avoids this risk.
- Removing the cooler clears its paste result. Refit all parts, apply fresh paste and pass the shop's final check. Dust is not a blocker: it only adds temperature, so the PC passes while it stays under the limit with every part working. The shop's lower card has a **Customer** tab with what you know about the customer.

**Dust on entry:** fresh tickets explicitly begin dirty. The bottom line shows ticket id and visible dust-group count. Partially cleaned work resumes; a fully cleaned saved PC deliberately has no dust. Continue to paste, or choose **New dirty PC** to replace the current practice ticket/work while keeping cash, upgrades and owned stock. This is not a full customer queue. The user's original missing-dust issue was not reproduced on a fresh ticket; fresh, partial-reload and new-ticket transitions are checked. A stale departing scene cannot overwrite a newly created ticket's dust.

## Thermal paste
Click **2. Apply thermal paste** to select the syringe. Left-hold on the CPU to squeeze a blob or draw a line. Watch the amount gauge.

**Wipe with cloth** toggles the physical cloth. Press the paste tab again to return to syringe. The cloth and syringe also use right-drag toss/recovery. **Clear all paste** is a practice reset.

**Mount cooler** starts the existing 10-second pressure activity. Hold mouse over the socket or Space to press; release to ease off. Watch coverage and overflow. After locking, light cloth touch-ups are safe anywhere: the result is only cleared when wiping takes the CPU below 95% of the paste it was graded with. Switching stage mid-mount lifts the cooler off again WITHOUT grading; only the lever secures it. The final check also reports graphics output: a dead GPU outputs 0 and fails the PC, a replacement outputs its tier power (budget 65), and this PC needs 60. To lock the cooler down, click the **lever** beside the socket (it glows while it can be pulled). Nothing secures it for you: when the 10 seconds of pressing are up, the paste has set and the lever is waiting. Aim for about a pea (the green zone on the gauge, 100-160 units) and a press of roughly 2.5-4 seconds. Starting a new deposit or effective wipe clears the previous grade. The paste picture itself is not saved, only its result.

**Complete repaste** appears after mounting. It only works on a PERFECT or GOOD ENOUGH result; otherwise wipe the paste off and try again. Completing with thermal paste costs $3. The final check only counts the paste once the repaste is completed.

**Toothpaste (a scam):** while the CPU is bare, the **Paste:** button switches the syringe to toothpaste. It is free and looks the part, but it is stiffer (press harder) and runs 14 C hotter. The PC still passes today's check and the customer still pays; the job records the scam. What happens later (it dries out, the customer finds out) is not built yet.

## Shared player inventory / hardware bench
The hardware drawer and repair replacement window now use **one shared stock list**.

- Drag pieces into any free footprint in the 12 x 8 drawer. R/right-click/wheel rotates a held piece; Shift+R reverses. R also rotates a hovered stored part if room allows.
- Fast release flicks it around the drawer. **Shift-release** places precisely. Thrown items reserve a safe committed position, then snap to a nearby free grid spot on settling. Esc cancels ordinary carrying. Closing/changing the scene settles flights safely.
- Green highlights compatible empty motherboard sockets; storage does not require a socket. Bounds, overlap, size, facing and compatibility are checked. Unsupported drops return safely with a calm hint.
- Both case previews share owned stock/positions. **Reset sandbox** only rearranges existing stock; it never replenishes consumed items.
- Initial trial allowance: two RAM sticks, equivalent/budget GPU and equivalent/budget cooler. These are generic samples, not the final catalogue.

## Damaged parts / replacement stock
Open **Replacements** on the repair bench. Remove the damaged cooler/GPU first.

**Buy +1** charges the shown price and adds one uniquely identified part to the shared hardware drawer, only if there is money and grid space. **Fit** consumes one available owned part with **no second charge**. A part installed on the hardware board must be returned to the drawer before it is available for fitting. The window also links directly to player inventory.

Equivalent/budget GPU cost $40/$18; cooler $16/$7. Budget specification is 65% of original. Budget cooler adds 8 C to the final thermal estimate; GPU downgrade is recorded/reported but has no performance benchmark yet. Broken original parts remain customer-owned in a separate per-ticket record. Customer discovery, disclosure and reputation consequences are not simulated yet.

## Shop, saves and payment
Final check combines dust, paste, missing/damaged part gates and cooler quality. A functional downgraded repair can pass and reports its lower specification. Passing pays $60 exactly once per ticket. Square cloth upgrade costs $40 and is bought once. All balance values are provisional.

Progress, cash, upgrades, stock, committed inventory placements and service-part resting positions save automatically to `user://nightshift_save.json`. Old saves migrate without duplicating stock; empty stock stays empty. **New game** resets everything. **New dirty PC** preserves the economy but replaces the current practice work. Free tools return to their rack on scene re-entry; in-flight velocity is not saved.

## Scope and verification
Tabletop motion is a bounded custom 2.5D model with edge/floor bounce and friction. It does not yet include inter-object collisions, throw damage, material-specific mass or sound. The brush uses spring bristles, not a full deformable-body solver. These numbers/shapes need playtesting.

Automated checks: `python3 -I tools/check_project.py` (hygiene only), then `godot --headless --path . --script res://tools/test_data_schemas.gd`, then `godot --headless --path . --script res://tools/test_regressions.gd`. On GitHub the same checks run automatically (see `.github/workflows/tests.yml`). The suite uses a dedicated test save. See CHANGELOG.md for actual results and limitations. Full target-editor human repair/payment playthrough remains pending.

For another AI: read AGENTS.md, HANDOFF.md, DEVELOPMENT.md, latest CHANGELOG entry and the five core documents in docs/. They are PROJECT_BRIEF.md, DESIGN.md, ROADMAP.md, DECISIONS.md and CURRENT_STATE.md (document version 1.6). Keep every future ZIP versioned and include all five. No GitHub push was made.


### Physical cleaning saves (0.17.0)
Dust snapshots preserve real particle locations, areas, hidden traps and looseness, not just completion percentages. Old saves without a snapshot restore their old percentages and begin saving full physical state on the next save. Invalid snapshots fall back to percentages without silently discarding dirt. Relocating dirt does not count as removal; the brush cannot delete dust, and a vacuum switched off cannot erase loose dust on a timeout. No automatic 95% shake-off deletes the final particles. The existing 95% acceptance threshold remains trial tuning. Clamp placement is still session-local.


### Trapped dirt and cooler hands (0.18.0)
Hidden clumps show up to three representative chains at a housing edge, with a trapped-count label. Hold the nozzle close to a protruding thread, outside the housing, to pull slowly. The brush cannot erase pinned dirt; removing the part or using the risky pick remains available. These tails represent existing dirt, not extra decorative mass or a full reveal through the part. Small specks show shorter tails after chains are removed.

Starting cooler mounting puts down the held tool. Right-drag put-down also works while mounting or waiting for the lever; it does not lock the cooler or complete a repaste. Replacement stock is below the desk, clear of the clamp. The proposed cooler art/animation changes are not part of this implementation.

## Bench feedback in 0.19.0
The vacuum stops collecting when its bin reaches 100%. A permanent status line now explains this, and **Empty bin** stays beside the tool controls with the current fill percentage. Switching tools does not dismiss the full-bin warning. Cleaning tools, maintenance, thermal materials and completion have separate rows. Hose self-crossings are untangled, including clamp transitions; occupied clamps correctly consume hose length.

The game is still silent: audio cue hooks and six mixer buses are ready for future sound work, but there are no sound clips or playback. See docs/AUDIO_DESIGN.md for the detailed plan. Cooler artwork is deferred. Leaving an unfinished cooler mount cancels it; navigation cannot replace physically locking the lever.

## Test cleanup in 0.20.1
Gameplay is unchanged. See docs/TESTING.md for required suites, short/full diagnostics and the visible non-blocking report of the existing lever/highlight defects. Documentation-only changes skip the game run; bench/physics changes retain the full matrix.

## The overnight AI studio

The AI team that works on this repo overnight and opens draft PRs is **Moonlighter**, its own repo since
29 November 2026: [123rearearcode/moonlighter](https://github.com/123rearearcode/moonlighter) (private). It used to
live here in `tools/studio` as "Night Shift".
