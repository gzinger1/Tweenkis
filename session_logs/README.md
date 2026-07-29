# Session Logs

Status snapshots written at the end of each working session, for future context.

## Convention
- One file per session: `YYYY-MM-DD_short-topic.md`
- Record: date, session focus, commit hash at the time, what changed, and open issues / next steps.
- Newest sessions should reference prior logs when something gets fixed or revisited (e.g. "resolves bug #1 from 2026-06-13_initial-audit").

## Index
- [2026-07-29_live-stress-onion-skin-ui.md](2026-07-29_live-stress-onion-skin-ui.md) — Live Storm stress; closed #1–#3; Solid-mode ghost opacity; removed auto-update; Before/After colors; More tools collapse.
- [2026-06-13_initial-audit.md](2026-06-13_initial-audit.md) — Full codebase audit. Verdict: Alpha. Core tweening solid; secondary features (ghosts, playblast, smart offset) have bugs + spec divergences.
- [2026-06-13_phase0-phase1-fixes.md](2026-06-13_phase0-phase1-fixes.md) — Target locked: public release. Fixed bugs #1, #2 (IK ghosts), #3, #7; rewrote playblast to native stamp (no ffmpeg). **Verified headless on Blender 5.0+5.1, 14/14** (`tests/verify_headless.py`). Verification found + fixed 2 more bugs (Euler apply_pose_data; FFMPEG media_type gate on 4.4+). Committed `06c5c78`, pushed to origin/main; reinstalled into both Blender versions via symlink.
- [2026-06-14_interactive-smoke-test.md](2026-06-14_interactive-smoke-test.md) — First live Blender-MCP smoke test (5.1.1). Verified the headless gap: **OpenGL playblast renders a valid MP4**; core tween exact incl. overshoot/anticipation; IK ghosts fan out correctly (screenshot); clear_ghosts clean. Found + fixed 1 bug (playblast reported wrong path — Blender appends frame range to movie files; now uses `frame_path()`). Headless still 14/14. Audited `Bone.select` (removed in 5.1) — addon is clean. **Not yet committed.**
- [2026-06-14_feature-pass-sliders-onionskin-trail.md](2026-06-14_feature-pass-sliders-onionskin-trail.md) — Big feature/UX pass from live Storm-rig testing. **B:** Tween slider commits keys. **C:** curve tools → live drag-sliders w/ baseline (no stacking); Noise gets Amount+Frequency. **A:** mesh-only onion skin + **fixed the mesh-mode crash** (bake-then-build; combined mesh/frame; dropped controller ghosts) — verified live on Storm (32 meshes, 0.58s, no crash). **D:** Maya-style motion trail = per-frame dots (vertex-instanced) + thin line + live dot-size. Headless 14/14; A+D screenshotted live. Ease/Scale/Time-Offset live-slider conversion still TODO. **All uncommitted.**
