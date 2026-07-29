# Session Log — Live Stress Test, Onion Skin Solid Opacity, Slimmer UI

- **Date:** 2026-07-29
- **Session focus:** Live MCP stress on Storm; fix Push/Pull + Smart Offset; audit/fix onion skin for Solid mode; remove ghost auto-update; Before/After color pickers; collapse secondary tools.
- **Builds on:** [2026-06-14_feature-pass-sliders-onionskin-trail.md](2026-06-14_feature-pass-sliders-onionskin-trail.md)
- **Commits this session:**
  - `1b51c2b` — Push/Pull live pose + Smart Offset Euler; slim N-panel (More tools)
  - *(this commit)* — onion skin Solid opacity, remove auto-update, Before/After colors

---

## Live testing (Storm / Blender 5.1.1)

- Headless: 14/14 on 5.0 + 5.1
- Live MCP: tween overshoot/anticipation exact; multi-bone tween; trail; playblast; ghosts create/clear
- Opened + closed GitHub issues:
  - [#1](https://github.com/gzinger1/Tweenkis/issues/1) Push/Pull ignored live unkeyed pose → fixed via `get_live_pose_data()`
  - [#2](https://github.com/gzinger1/Tweenkis/issues/2) Smart Offset Euler `-` crash → quaternion deltas + `smart_key_insert`
  - [#3](https://github.com/gzinger1/Tweenkis/issues/3) FEATURE_GUIDE Preview docs stale → updated to Tween slider commit-on-scrub

## UI product decisions

- Secondary tools moved under collapsed **More tools**: Smooth, Blend, Push/Pull, Noise/Wave, Ease, Scale, Time Offset
- Main panel: Instant Tween, Smart Offset, Smart Trail, Onion Skin, Playblast
- Wave / Ease / Push-Pull judged low daily value for Maya-style blocking workflow; parked, not deleted

## Onion skin audit + fixes

### Findings
- Opacity “broken” in Solid: ghosts inherited Storm **color attributes**; viewport Color=Vertex painted those opaque layers. Principled Alpha is ignored in Solid/Workbench.
- `material.diffuse_color` (Viewport Display) was never set.
- Clear leaked `GhostMesh_*` + `Tweenkis_Ghost_Mat_*` datablocks.
- **Auto-Update on Frame Change** rebuilt full mesh onion skin every scrub step (~0.3s+ on Storm) and stacked timers → froze Blender.

### Fixes this commit
- Strip color attributes on bake; set `obj.color`, `show_transparent`, `material.diffuse_color` for Solid opacity
- Clear frees orphan ghost meshes/materials
- **Removed** auto-update checkbox + frame handler entirely; manual Create / Update / Clear only
- Added **Before** / **After** color pickers (defaults blue / red)

## Still open / next

- FEATURE_GUIDE still mentions Bones vs Mesh mode (stale) — docs sweep
- Optional: single-mesh / body-only onion skin picker for cleaner Storm silhouette
- Curve tools on current-frame key only; Ease/Scale/Time Offset not live sliders
- Release polish: `blender_manifest.toml`, license/attribution for extensions platform
- 4.x add-on symlinks may still point at old `personalprojects` path

## Verify locally after pull

1. Reload Tweenkis in Blender 5.1
2. Solid mode: Create Ghosts; change Opacity; Create again — should see strength change
3. Change Before/After colors; Create again
4. Confirm no Auto-Update checkbox; Update Ghosts is manual only
