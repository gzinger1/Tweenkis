# Session Log — Phase 0 + Phase 1 Fixes

- **Date:** 2026-06-13
- **Session focus:** Begin the road to a public release. Stabilization sprint + first correctness fixes.
- **Decision locked this session:** Target = **public release** (extensions.blender.org). Playblast → **native stamp**. IK ghosts → **fix properly**.
- **Builds on:** [2026-06-13_initial-audit.md](2026-06-13_initial-audit.md)
- **Status:** ✅ Verified headless (Blender 5.0 + 5.1, 14/14), **committed `06c5c78`** and **pushed to `origin/main`** (github.com/gzinger1/Tweenkis). Reinstalled into both Blender versions via symlink.

---

## Phase 0 — Stabilization (done)

| Item | Change |
|---|---|
| Bug #1 (5.x crash) | `ops_curve_tools.py` Time Offset now uses `get_action_fcurves()` instead of raw `action.fcurves`; added the import. |
| Bug #7 (dead prop) | Removed `tweenkis_overshoot` from `__init__.py` register + unregister. |
| Repo hygiene | Added `.gitignore`; untracked 15 stale `.pyc` files from `__pycache__` (incl. an orphan `ops_tween_test.cpython-314.pyc` — a test that no longer has source). Cleared a stale Apr-2 `.git/index.lock`. |
| Docs honesty | README "Fully tested on Blender 5.1" → accurate "compatibility paths for the 5.x layered-action system." |

## Phase 1 — Correctness (done this session)

| Item | Change |
|---|---|
| Bug #2 (IK ghosts) | Rewrote `create_bone_ghost`: snapshots the **solved** `pose_bone.matrix` (post IK/constraints, armature space) instead of raw FK channel values, then replays parent-before-child with a `view_layer.update()` per hierarchy depth level. Fixes wrong ghost poses on IK/constrained rigs. |
| Bug #3 (mesh ghost context) | `apply_decimation` no longer calls `bpy.ops.object.modifier_apply` (fails from Pose Mode). Leaves the Decimate modifier live on the throwaway ghost — correct + cheaper. |
| Playblast spec | Rewrote `ops_playblast.py`: native Blender render-stamp overlay (`use_stamp_*`), no ffmpeg/ffprobe/subprocess. Full save/restore of render state in `finally`. Matches DEV_SPECS "NO EXTERNAL DEPENDENCIES." |
| Open-folder | `open_playblast_location` now uses `bpy.ops.wm.path_open` instead of `subprocess` + `platform` branching — sandbox-safe for the extensions platform. |

**Net effect:** all `subprocess` / `ffmpeg` CLI / `import platform` usage removed from the codebase (only `render.ffmpeg.*`, the native output API, remains).

---

## ✅ Verified headless in Blender 5.0 + 5.1 (14/14 checks pass)

Discovered Blender is installed locally (`/Applications/Blender.app` = 5.1.1,
`/Applications/Blender-5.0.app` = 5.0.0) — no Blender MCP was configured, so
verification uses headless CLI instead, which is more reproducible anyway.
Regression harness committed at **`tests/verify_headless.py`** (run with
`--background --factory-startup`; factory-startup is REQUIRED — otherwise Blender
auto-loads a stale *installed* copy of the add-on and you test the wrong code).

| Fix | Verified |
|---|---|
| #2 IK ghost matrix replay | ✅ ghost matches IK-solved pose, **max matrix diff 0.00000** on a 3-bone IK chain (old code: diff 0.96). |
| #3 mesh ghost from Pose Mode | ✅ 8281-vert mesh ghosts from POSE mode; Decimate modifier present (not applied). |
| #1 Time Offset 5.x | ✅ runs, returns FINISHED, no `action.fcurves` crash. |
| Playblast state restore | ✅ render settings + media_type fully restored. |

## 🐞 Two MORE bugs found *by* the verification (and fixed this session)

- **Bug A — `apply_pose_data` choked on raw Euler.** `time_offset`'s fallback path
  stores rotation as a raw `Euler`, but `apply_pose_data` assumed a `Quaternion`
  (called `.to_euler()` on it → `'Euler' object has no attribute 'to_euler'`,
  silently swallowed). Made `apply_pose_data` accept both. (`ops_tween.py`)
- **Bug B — Playblast video broken on ALL Blender 4.4+/5.x.** `image_settings.file_format = 'FFMPEG'`
  is rejected until `image_settings.media_type = 'VIDEO'` is set first (new in 4.4).
  Affected the original code too. Added the guarded `media_type` switch + restore.
  (`ops_playblast.py`)

Both confirmed gone: re-run shows 0 occurrences of either error signature.

## Still can't verify headless

- **OpenGL playblast render itself** (`bpy.ops.render.opengl`) needs a GL context,
  unavailable in `--background`. We verified the config/restore logic around it,
  not the actual MP4 file. Needs one interactive smoke test (good first use of the
  Blender MCP once enabled).

---

## Environment notes

- **Blender MCP installed** (`uvx blender-mcp`, user scope in `~/.claude.json`).
  Blender-side add-on saved to `~/Desktop/blender_mcp_addon.py` — must be installed
  + enabled in Blender and "Connect to MCP server" clicked, then **Claude Code
  restarted**, before the MCP tools are usable in a session.
- **Stale installed copy exists** at `~/Library/Application Support/Blender/5.1/scripts/addons/Tweenkis`
  (separate Apr-15 copy, not a symlink). It does NOT have these fixes. To use the
  fixes interactively, reinstall from the working tree (or symlink it). This is also
  why tests MUST use `--factory-startup`.

## Closeout (commit + push + reinstall)

- **Committed:** `06c5c78` — "fix: IK-aware ghosts, 5.x playblast/Time Offset, + headless test harness". On `main` (the repo's solo-dev workflow; all history is direct-to-main).
- **Pushed:** `9e31319..06c5c78  main -> main` to `origin` (https://github.com/gzinger1/Tweenkis.git).
- **Reinstalled into Blender** via symlink so edits stay live (no more stale copies):
  - `~/Library/Application Support/Blender/5.1/scripts/addons/Tweenkis` → working tree (replaced the stale Apr-15 copy).
  - `~/Library/Application Support/Blender/5.0/scripts/addons/Tweenkis` → working tree (replaced a broken link to a nonexistent `personalprojects/Tweenkis`).
  - Confirmed in a normal (non-factory-startup) launch: all 6 operators register.
- **Gotcha for future sessions:** `hasattr(bpy.types, 'TWEENKIS_OT_*')` is an unreliable registration probe on Blender 5.x — use `'<op>' in dir(bpy.ops.tweenkis)` instead. Also cleared two stale Apr-2 `.git/*.lock` files (leftover from a crashed git process).

## Still open for release (next sessions)

- **`blender_manifest.toml`** — required for extensions.blender.org (4.2+ platform). Not yet created.
- **Attribution / license** — `bl_info` author still "Tweenkis Development Team"; add real author + SPDX license id.
- **Docs sweep** — check FEATURE_GUIDE / README for any remaining ffmpeg-overlay references now that it's native stamp.
- **Phase 2 polish:** Smart Offset smart-keying consistency (#5) + AXIS_ANGLE handling; preview-slider uncommitted-pose UX (#6); Smooth/Noise range vs single-key (#9); Ghost auto-update perf (#4).
- **Tests:** no harness yet. Consider headless `blender --background --python` smoke tests per operator (note the orphan `ops_tween_test` — there was one once).
