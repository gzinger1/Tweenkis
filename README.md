# Tweenkis
**The Swiss Army Knife for Animators**

![Blender](https://img.shields.io/badge/Blender-4.0%2B%20%7C%205.0%2B-blue.svg)
![Version](https://img.shields.io/badge/Version-1.5.0--alpha-brightgreen.svg)
![License](https://img.shields.io/badge/License-MIT-green.svg)
![Status](https://img.shields.io/badge/Status-Alpha-orange.svg)

Professional animation tools for Blender, built for animators coming from Maya (TweenMachine, AnimBot). Everything lives in one N-Panel tab so you never have to leave the viewport.

**Status: Alpha** — core blocking tools are live-tested on Blender 5.0 / 5.1. Expect rough edges in secondary tools; please report issues on GitHub.

---

## Features at a Glance

| Feature | What it does |
|---|---|
| **Instant Tween** | Snap the current pose to any % between surrounding keyframes — including overshoot and anticipation |
| **Tween Slider** | Drag to scrub between keyframes live — commits a key as you settle on a blend |
| **Smart Offset** | Ripple a pose change forward or backward in time with a smooth falloff |
| **Smart Trail** | Draw a motion path (line + dots) for any bone; live Dot Size |
| **Onion Skin (Ghosts)** | Semi-transparent deformed-mesh copies at surrounding frames (Before/After colors) |
| **Render Playblast** | Export a viewport preview video with optional native stamp overlay |
| **More tools** | Smooth, Blend, Push/Pull, Noise/Wave, Ease, Scale, Time Offset (collapsed by default) |

---

## Installation

### Recommended (clean add-on ZIP)

1. Download **`Tweenkis.zip`** from the [latest GitHub Release](https://github.com/gzinger1/Tweenkis/releases)  
   — or build one locally: `python3 scripts/build_addon_zip.py`
2. In Blender: **Edit → Preferences → Add-ons → Install…** (Blender 4.2+: **Get Extensions → Install from Disk…** also works for legacy zips in many builds)
3. Select `Tweenkis.zip` and install
4. Enable **Tweenkis** in the add-ons list
5. In the 3D Viewport press **N**, open the **Tweenkis** tab (Pose Mode + armature selected)

### From GitHub “Download ZIP” (source archive)

GitHub’s source ZIP is named like `Tweenkis-main.zip`. Blender can install it, but the folder name may stay `Tweenkis-main`. Prefer the release / built `Tweenkis.zip` above when sharing with others.

*Requires Blender 4.0 or later. Includes compatibility paths for the Blender 5.x layered-action system.*

---

## Quick Start

1. Select your character’s rig and enter **Pose Mode**
2. Select the bones you want to affect
3. Position the playhead between two keyframes
4. Hit one of the instant tween buttons (**25**, **50**, **75**, **120**…) to snap to that blend
5. Or drag the **Tween** slider to scrub a blend (it keys as you go)

---

## Full Feature Guide

See **[FEATURE_GUIDE.md](FEATURE_GUIDE.md)** for detailed instructions and workflow tips for every feature.

---

## Known Limitations (Alpha)

Please read these before filing bugs — they are intentional or known gaps for this release:

| Area | Limitation |
|---|---|
| **Onion Skin** | Mesh ghosts only (no Bones mode). **Update Ghosts** is manual — there is no auto-refresh on frame change (full rebuilds are too slow on production rigs). |
| **Onion Skin / Solid** | Opacity & colors target **Solid** viewport display. Very dense character meshes (many parts) can look busy; a body-only filter is not in yet. |
| **Curve tools** | Smooth / Noise / Wave / Ease / Scale / Time Offset mainly edit keys on the **current frame**, not a multi-frame Graph Editor selection. |
| **Noise / Wave** | **Wave** can destabilize IK or heavily constrained controls — undo if needed. Prefer FK channels for experiments. |
| **Smart Trail** | Snapshot-style path; re-toggle or adjust settings after big pose changes if the trail looks stale. |
| **Playblast** | Needs a writable output path and Blender’s FFmpeg video support enabled in Preferences (standard for MP4 playblasts). |
| **Extensions store** | Not yet packaged with `blender_manifest.toml` for the official Extensions platform — install via ZIP for now. |

---

## Requirements

- Blender 4.0+ (including 5.0 / 5.1)
- Any rigged character — FK, IK, or mixed rigs all work
- Bones must be keyframed on surrounding frames for tween tools to work

---

## Troubleshooting

**Panel not visible?** → You must be in Pose Mode with an armature selected  
**Buttons grayed out?** → Select at least one bone  
**Tween does nothing?** → Make sure there are keyframes on frames before and after the current frame  
**Smart Offset not working?** → Toggle the Smart Offset checkbox on, then click Apply  
**Ghosts look fully opaque in Solid?** → Recreate ghosts after changing Opacity; check viewport Color isn’t locked to Vertex attributes  
**Playblast not rendering?** → Check that your output folder exists and is writable  

---

## License

MIT — use freely, modify, distribute. See `LICENSE` for details.

## Credits

Inspired by Maya’s TweenMachine and AnimBot. Built for the Blender animation community.
