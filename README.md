# 🎭 Tweenkis
**The Swiss Army Knife for Animators**

![Blender](https://img.shields.io/badge/Blender-4.0%2B%20%7C%205.0%2B-blue.svg)
![Version](https://img.shields.io/badge/Version-1.5.0-brightgreen.svg)
![License](https://img.shields.io/badge/License-MIT-green.svg)
![Status](https://img.shields.io/badge/Status-Alpha-orange.svg)

Professional animation tools for Blender, built for animators coming from Maya (TweenMachine, AnimBot). Everything lives in one clean N-Panel tab so you never have to leave the viewport.

---

## 🚀 Features at a Glance

| Feature | What it does |
|---|---|
| **Instant Tween** | Snap the current pose to any % between surrounding keyframes — including overshoot and anticipation |
| **Tween Slider** | Drag to scrub between keyframes live — commits a key as you settle on a blend |
| **Push / Pull** | Exaggerate or soften the current pose away from or toward the animation average |
| **Smart Offset** | Ripple a pose change forward or backward in time with a smooth falloff |
| **Curve Tools** | Smooth, add noise, ease in/out, blend to neighbor, scale keys, time-offset — all without opening the Graph Editor |
| **Smart Trail** | Draw a live motion path arc for any bone, in Beads or Line style |
| **Onion Skin (Ghosts)** | Semi-transparent copies of the rig or the actual deformed mesh at surrounding frames |
| **Render Playblast** | Export a viewport preview video with optional frame/filename overlays |

---

## 📥 Installation

1. Download the repository as a ZIP from GitHub
2. In Blender: `Edit → Preferences → Add-ons → Install...`
3. Select the ZIP and install
4. Enable **"Tweenkis"** in the add-ons list
5. Open the sidebar in the 3D Viewport with **N**, then click the **Tweenkis** tab

*Requires Blender 4.0 or later. Includes compatibility paths for the Blender 5.x layered-action system.*

---

## ⚡ Quick Start

1. Select your character's rig and enter **Pose Mode**
2. Select the bones you want to affect
3. Position the playhead between two keyframes
4. Hit one of the instant tween buttons (**25**, **50**, **75**, **120**…) to snap to that blend
5. Or drag the **Tween** slider to scrub a blend (it keys as you go)

---

## 📖 Full Feature Guide

See **[FEATURE_GUIDE.md](FEATURE_GUIDE.md)** for detailed instructions and workflow tips for every feature.

---

## ⚙️ Requirements

- Blender 4.0+ (including 5.0 / 5.1)
- Any rigged character — FK, IK, or mixed rigs all work
- Bones must be keyframed on surrounding frames for tween tools to work

---

## 🐛 Troubleshooting

**Panel not visible?** → You must be in Pose Mode with an armature selected
**Buttons grayed out?** → Select at least one bone
**Tween does nothing?** → Make sure there are keyframes on frames before and after the current frame
**Smart Offset not working?** → Toggle the Smart Offset checkbox on, then click Apply
**Playblast not rendering?** → Check that your output folder exists and is writable

---

## 📄 License

MIT — use freely, modify, distribute. See `LICENSE` for details.

## 🙏 Credits

Inspired by Maya's TweenMachine and AnimBot. Built for the Blender animation community.

---

*Made with ❤️ for animators, by animators*
