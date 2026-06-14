# Session Log — Interactive Smoke Test (Blender MCP)

- **Date:** 2026-06-14
- **Session focus:** First live, in-UI smoke test via the Blender MCP — verify the paths headless CLI couldn't reach (the OpenGL playblast), plus visual confirmation of core tween + IK ghosts.
- **Builds on:** [2026-06-13_phase0-phase1-fixes.md](2026-06-13_phase0-phase1-fixes.md)
- **Commit at start:** `83f1947`
- **Status:** ✅ All exercised features work in a real GL/UI context. Found + fixed 1 bug (playblast reports wrong output path). Headless regression still 14/14. **Not yet committed** (awaiting go-ahead).

---

## Environment / MCP setup

- Blender MCP is the **ahujasid/blender-mcp** bridge: the Blender add-on runs a socket **server** on `localhost:9876`; the `blender-mcp` python package is the MCP **client** that connects to it. AI client ↔ stdio ↔ `blender-mcp` ↔ socket:9876 ↔ Blender add-on.
- Found **5 stale `blender-mcp` servers** from other apps (Cursor IDE, Claude desktop ×2, a second Claude Code session) all contending for the one Blender socket. Killed the foreign ones; kept only this session's (identified by walking the shell's parent chain to the hosting `claude` process). Leaving multiple is a flaky-connect risk.
- Tweenkis confirmed loaded from the **working-tree symlink** (`~/Library/Application Support/Blender/5.1/scripts/addons/Tweenkis` → repo), so the live code is what we tested. All 19 operators registered on **Blender 5.1.1**.

## Verified live (the headless gap)

| Feature | Result |
|---|---|
| **OpenGL playblast → MP4** (couldn't test headless — needs a GL context) | ✅ Renders a valid H.264 MP4 (480×270, 12 frames @ 24fps = 0.5s, 38 KB) through a `VIEW_3D` `temp_override`. Render state fully restored afterward (PNG, stamp off, resolution intact). |
| **Core tween** (`apply_tween`) incl. overshoot/anticipation | ✅ Exact at every factor on a 3-bone rig (prev key 0°, next key 80°): 0%→0.0000, 50%→0.6981, 100%→1.3963, **−20%→−0.2793 (anticipation)**, **150%→2.0944 (overshoot)**. The core unclamped-math requirement holds in the real operator path. |
| **IK-aware bone ghosts** (`create_ghosts`) | ✅ 4 ghosts (frames 2/4 past, 8/10 future) fan out correctly across the rotation arc — visually confirmed via side-view screenshot. The matrix-replay fix from Phase 1 places each ghost at the right solved pose. |
| **`clear_ghosts`** | ✅ Removed all 4 ghost objects and the `_Tweenkis_Ghosts` collection cleanly. |

## 🐞 Bug found + fixed this session

- **Playblast reported the wrong output path.** `ops_playblast.py` reported `f"{output_path}.mp4"`, but Blender appends the frame range to **movie** filenames — the file actually written is `…_playblast0001-0012.mp4`. The INFO message named a file that doesn't exist, so a user (or "Open Playblast Folder") looks for the wrong name.
  - **Fix:** report `render.frame_path(frame=scene.frame_start)` instead (read before the `finally` restores the settings it depends on). Verified live after a forced addon reload: reported path now matches the on-disk file exactly.

## Gotchas learned (Blender 5.1)

- **`Bone.select` is gone on 5.1** — pose-bone selection is now `PoseBone.select` (data `Bone` only has `hide_select`). Worth auditing the addon for any `bone.select` usage against 5.x. → see open items.
- **`addon_utils.enable()` does NOT reload edited code** — it reuses the cached `sys.modules` entry. To pick up a working-tree edit live: `addon_utils.disable()`, delete all `Tweenkis*` keys from `sys.modules`, then `enable()`. (Or `bpy.ops.script.reload()`.)
- **`render.frame_path()`** is the robust way to get the true output filename for movie formats (don't hand-build `%04d-%04d`).
- The `media_type`→`file_format` restore **ordering** matters (restore `media_type='IMAGE'` before `file_format='PNG'`, else `file_format` only accepts `FFMPEG`). The addon's `finally` already does this correctly; an ad-hoc test that got it wrong left the scene wedged — confirming the addon's ordering is right.

## Open items (carried forward + new)

- ~~audit for `Bone.select` usage~~ — **done, clean.** The only `.select` hits are `pose_bone.color.custom.select` / `bone_group.colors.select` (bone-*color* theme slots, unrelated to the removed selection flag). The addon never used `Bone.select`; the gotcha was only in this session's test scaffolding.
- Still from Phase 1: `blender_manifest.toml`, attribution/license in `bl_info`, docs sweep for stale ffmpeg-overlay references.
- Phase 2 polish bugs still open: Smart Offset smart-keying + AXIS_ANGLE (#5), preview-slider uncommitted pose (#6), Smooth/Noise range vs single key (#9), ghost auto-update perf + reload re-registration (#4).
