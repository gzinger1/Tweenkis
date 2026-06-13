# Session Logs

Status snapshots written at the end of each working session, for future context.

## Convention
- One file per session: `YYYY-MM-DD_short-topic.md`
- Record: date, session focus, commit hash at the time, what changed, and open issues / next steps.
- Newest sessions should reference prior logs when something gets fixed or revisited (e.g. "resolves bug #1 from 2026-06-13_initial-audit").

## Index
- [2026-06-13_initial-audit.md](2026-06-13_initial-audit.md) — Full codebase audit. Verdict: Alpha. Core tweening solid; secondary features (ghosts, playblast, smart offset) have bugs + spec divergences.
- [2026-06-13_phase0-phase1-fixes.md](2026-06-13_phase0-phase1-fixes.md) — Target locked: public release. Fixed bugs #1, #2 (IK ghosts), #3, #7; rewrote playblast to native stamp (no ffmpeg). **Verified headless on Blender 5.0+5.1, 14/14** (`tests/verify_headless.py`). Verification found + fixed 2 more bugs (Euler apply_pose_data; FFMPEG media_type gate on 4.4+). Committed `06c5c78`, pushed to origin/main; reinstalled into both Blender versions via symlink.
