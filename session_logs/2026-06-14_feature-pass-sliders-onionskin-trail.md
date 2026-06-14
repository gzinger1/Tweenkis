# Session Log — Feature Pass: Live Sliders, Mesh Onion-Skin, Motion Trail

- **Date:** 2026-06-14
- **Session focus:** First feature/UX pass driven by the user testing on a real
  production rig ("Storm"). Brainstormed → planned → implemented 4 workstreams.
- **Builds on:** [2026-06-14_interactive-smoke-test.md](2026-06-14_interactive-smoke-test.md)
- **Plan file:** `~/.claude/plans/peppy-skipping-lampson.md`
- **Commit at start:** `83f1947` — **all work below is UNCOMMITTED** (awaiting go-ahead).
- **Status:** ✅ 4/4 workstreams implemented; headless 14/14; A + D also verified live on the Storm rig via MCP.

---

## Driving feedback (from live testing)

User (Maya-background animator) tested every feature and asked for: preview slider
that keys; **volume control on the curve tools** (esp. Noise) with the *same
live-slider interaction* as the tween slider; Maya-style **motion-trail dots** (not
the "beads" tube); and an onion skin that is **transparent meshes, one per frame,
no controller clutter** — mesh mode had **crashed Blender**.

## Workstream B — Tween slider commits keys ✅
`ops_tween.py` `preview_tween_live`, `ui.py`, `__init__.py`.
- Slider (now labelled **"Tween"**) applies the tween *and* `smart_key_insert`s at
  the current frame. Idempotent (recomputes from prev/next keys) so re-firing during
  a drag converges to one key on release / type. Fixes the phantom-pose bug (#6).
- Headless: 25% tween commits a key = 0.3491. ✓

## Workstream C — Live sliders on curve tools ✅
`ops_curve_tools.py`, `__init__.py`, `ui.py`.
- **Per the user's correction**, curve tools are now **drag-to-scrub sliders** like
  the tween slider, not one-shot buttons. Built a **baseline-snapshot framework**
  (`_live_targets` / `_live_base` / `_live_finish`) so live re-application never
  *stacks* the effect (the hazard for additive tools). Curve tools edit `keyframe.co[1]`
  in place, so the value is committed automatically.
- **Smooth** = live slider. **Noise** now has the requested **volume control**:
  Mode (Noise/Wave) + **Amount** (amplitude) + **Frequency** (Wave). Replaced
  `tweenkis_noise_strength` with `tweenkis_noise_amplitude` + `tweenkis_noise_frequency`.
- Headless: Smooth idempotent (0.5→0.6981, 1.0→0.0, 0→restores baseline); Noise
  offset ratio 0.5/0.3 = 1.667 exactly → proves no stacking. ✓
- **Still TODO** (same pattern): Ease / Scale / Time Offset, and audit #9 (curve tools
  act on the current-frame key only, not a selected range).

## Workstream A — Mesh-only onion skin + crash fix ✅ (the big one)
`ops_ghost.py` (rewrite), `ui.py`, `__init__.py`, `tests/verify_headless.py`.
- **Crash root cause + fix:** old `create_mesh_ghost` interleaved `frame_set` +
  `evaluated_depsgraph_get` + `to_mesh` *with linking new objects into the scene*
  inside the per-frame loop — races the 5.x depsgraph rebuild → crash. New
  `GhostManager.create_onion_skin` splits **BAKE** (frame-step + `bpy.data.meshes.new_from_object`,
  no scene mutation) from **BUILD** (create/link objects after the frame loop).
- **Dropped the bone/controller ghosts entirely** (user: clutter). Removed
  `create_bone_ghost` + `apply_bone_ghost_material` + the `tweenkis_ghost_mode` enum.
  Mesh is the only mode now.
- All skinned meshes for a frame are **merged into one combined mesh** (world space,
  via bmesh) → one ghost object per frame, not 100. Transparent colour-coded material
  (blue=past, red=future, alpha fades with distance × new `tweenkis_ghost_opacity`
  slider). Also sets `obj.color` for SOLID-mode colour-coding.
- **Verified LIVE on the Storm rig (32 skinned meshes): no crash**, 4 ghosts (34k-vert
  combined mesh each) in 0.58s, frame restored, clean transparent onion skin confirmed
  in Material-Preview screenshot. Headless 14/14 (bone-ghost tests replaced with
  onion-skin tests).
- **Note:** material transparency/colour only shows in **Material-Preview/Rendered**
  shading (Solid ignores material alpha — Blender limitation); `obj.color` gives Solid
  colour-coding if viewport Color→Object.

## Workstream D — Motion trail: dots + line ✅
`ops_smart_trail.py`, `ui.py`, `__init__.py`.
- Samples **every frame** (was subsampled) so each dot = one frame; spacing encodes
  speed/easing (Maya-style). Thin POLY-curve line + **per-frame dots via vertex
  instancing** (one shared icosphere instanced on a vertex-cloud — cheap). Replaced
  the `BEADS/LINE` style enum with a **live `tweenkis_trail_dot_size` slider**.
- Verified headless (21 line pts + 21 dot verts, VERTS instancing, live size 0.05→0.1,
  clean clear) **and live on Storm** — screenshot shows dots bunching at the arc apex
  (slow) and spreading on fast descents.

## Gotchas reaffirmed
- **`Bone.select` is gone on 5.1** — use `PoseBone.select`. Bit the test scaffolding twice.
- **`addon_utils.enable()` doesn't reload edited code** — purge `Tweenkis*` from
  `sys.modules` between disable/enable.

## Next steps
- Decide on commit (all uncommitted).
- Extend the live-slider treatment to Ease / Scale / Time Offset (Workstream C remainder).
- Optional: onion-skin perf for very heavy multi-mesh rigs (decimate threshold tuning);
  trail colour-by-time; release blockers from prior log (`blender_manifest.toml`, license).

### Future option — single-mesh onion-skin scope (logged 2026-06-14, not built)
Idea: let the user onion-skin **one mesh** instead of all skinned meshes (Storm = 32
meshes). Rationale captured for when we revisit:
- **Cleaner (main win):** a single readable silhouette vs 32 overlapping transparent
  shells — better for reading arcs/spacing, less overdraw mush.
- **Perf (partial win):** saves memory + mesh extraction + some draw cost, BUT does
  **not** save the per-frame cost — `frame_set` re-evaluates the whole scene depsgraph
  (rig solve + all mesh deforms) regardless of which mesh we extract. So it helps most
  on **high-poly** characters, barely on **heavy-rig/light-mesh** ones. Note the current
  baker already merges to **one object per frame**, so this is incremental.
- **Design snag:** in Pose Mode no mesh is selected (rig is active), so it needs a way to
  pick the mesh — proposed a `[All ▾ | specific mesh]` picker (default All), or an
  auto-"largest mesh = body" toggle.
- **Caveat:** characters whose silhouette is split across objects (body + separate
  clothes) would look incomplete with only one mesh.
Implementation sketch: add `mesh_targets` filtering in `TWEENKIS_OT_CreateGhosts.execute`
driven by a new scene PointerProperty/Enum; `create_onion_skin` already takes a
`mesh_objs` list, so only the target resolution + a UI control are needed (~20 lines).
