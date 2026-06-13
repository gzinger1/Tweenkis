# Session Log — Initial Audit

- **Date:** 2026-06-13
- **Session focus:** Full codebase audit / status assessment
- **Commit at time of audit:** `9e31319` (feat: Preview slider, Trail Style, Ghost Auto-Update + crash-safe mesh onion skin)
- **Scope reviewed:** All 8 Python modules (~3,046 lines) + docs (README, DEV_SPECS, AI_INSTRUCTIONS, FEATURE_GUIDE)

---

## Overall verdict: Alpha (correctly labeled)

Architecture is sound; code is clean, defensive, and compiles without errors. The **core tweening feature is solid**. Several secondary features have real bugs, two contradict their own spec, and there are no tests. Capable personal tool — **not yet production/release-ready** for other users.

---

## Architecture (good)

- Clean module split: one file per feature, each with own `register()`/`unregister()`, orchestrated by `__init__.py`.
- Genuinely defensive: every operator has `poll()`, every `execute()` wrapped in try/except → info bar. Follows its own `AI_INSTRUCTIONS.md` "never crash Blender" rule.
- Real Blender 4.x **and** 5.x compat work: layered-action F-curve access (`get_action_fcurves`), per-bone color API vs legacy bone groups, `surface_render_method` vs `blend_method`, operator-free ghost creation to dodge mode-switch crashes. Most impressive part of the codebase.
- Custom unclamped slerp/lerp in `utils_math.py` is correct and properly supports overshoot/anticipation (the stated core requirement).

---

## Bugs & risks

### High severity
1. **Blender 5.x crash in Time Offset** — `ops_curve_tools.py:618` uses `action.fcurves` directly instead of the `get_action_fcurves()` compat helper used everywhere else. On Blender 5.x `action.fcurves` was removed → the "no keyframe on current frame" branch throws. Contradicts README's "Fully tested on Blender 5.1." **One-line fix.**
2. **Bone ghosts wrong for IK rigs** — `create_bone_ghost` (`ops_ghost.py:60-105`) reads evaluated `pb.location`/`pb.rotation_*` (raw FK channel values) and clears all constraints. IK-solved result lives in `pb.matrix`, not those channels. Comment claims it captures "the solved pose" — it doesn't. Most production rigs (IK/constrained) will show wrong ghost poses.
3. **Mesh-ghost decimation likely fails from Pose Mode** — `apply_decimation` calls `bpy.ops.object.modifier_apply`, which requires Object Mode. Ghosts are normally triggered from Pose Mode → high-poly mesh ghosts (>5k verts) hit a poll failure.

### Medium severity
4. **Ghost Auto-Update is a performance trap** — "Auto-Update on Frame Change" re-runs `create_ghosts()` every frame change, duplicating (and in Mesh mode copying + decimating) the rig each frame during scrub/playback. Also handler isn't re-registered on file reload → saved checkbox state silently does nothing after reopening.
5. **Smart Offset violates the "clean graph" principle** — `_apply_offset_to_frames` calls `bpy.ops.anim.keyframe_insert_menu(type='LocRotScale')`, keying ALL channels instead of respecting the smart-keying filter. Also doesn't handle `AXIS_ANGLE` rotation mode (stores as euler → wrong).
6. **Preview slider leaves uncommitted pose changes** — `preview_tween_live` mutates the live pose with no keyframe and no reset on release. Without Auto-Key the user is left with a "phantom" pose that vanishes on next depsgraph eval. Confusing UX.

### Low severity
7. Dead property: `tweenkis_overshoot` registered + deleted but never used (UI uses per-button `op.factor` + `tweenkis_preview_factor`).
8. `find_keyframes` casts keyframe times to `int`, collapsing sub-frame keys.
9. Smooth/Noise only operate on the single key at current frame (fallback in `get_selected_keyframes`), not a range — weaker than docs imply.
10. Smart Offset relies on class-level mutable state (`_stored_poses`) + a two-click "store then apply" workflow that the single "Apply Offset" button doesn't make obvious.

---

## Spec divergences

- **Playblast contradicts its own spec.** `DEV_SPECS.md` mandates "NO EXTERNAL DEPENDENCIES (No FFmpeg CLI)" and native stamp/metadata. Implementation does the opposite: shells out to `ffmpeg`/`ffprobe` via `subprocess` for the text overlay, no native stamping. Overlays silently fail without ffmpeg on PATH.
- **Smart Trail dropped Geometry Nodes** (per file docstring) for a plain POLY curve — pragmatic, honest downgrade, but the "auto-updating" trail is now a static snapshot you must toggle to refresh.

---

## Docs & repo hygiene

- Docs abundant but drifting: README claims "Fully tested on Blender 5.1" (contradicted by bug #1); "Production Ready"→"Alpha" badge flip-flop in git history. `README_backup.md` exists; README is `chmod 600`.
- `__pycache__` committed and dirty (mixed 3.11/3.13 bytecode) — should be gitignored.
- No tests, no CI, no `blender_manifest.toml` (still legacy `bl_info`, not the Blender 4.2+ extensions platform).

---

## Recommended next steps (priority order)

1. Fix 5.x Time Offset crash (#1) — one-line, use `get_action_fcurves()`.
2. Fix or clearly disclaim IK-ghost behavior (#2).
3. Fix mesh-ghost mode context (#3).
4. Implement native-stamp playblast as specced, OR update spec/README to admit the ffmpeg dependency.
5. Quick wins: remove dead `tweenkis_overshoot` (#7), add `.gitignore` for `__pycache__`.

**Core (Instant Tween, Push/Pull, Blend, Ease) is in good shape** — the work is in hardening the secondary features.
