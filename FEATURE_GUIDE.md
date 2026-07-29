# Tweenkis — Feature Guide

Everything you can do in Tweenkis, explained step by step.

**Alpha note:** The main panel is Instant Tween, Smart Offset, Smart Trail, Onion Skin, and Playblast. Secondary tools live under **More tools** (collapsed by default). See [Known Limitations](README.md#known-limitations-alpha) in the README.

---

## Table of Contents

1. [Instant Tween](#1-instant-tween)
2. [Tween Slider](#2-tween-slider)
3. [Smart Offset](#3-smart-offset)
4. [Smart Trail](#4-smart-trail)
5. [Onion Skin (Ghosts)](#5-onion-skin-ghosts)
6. [Render Playblast](#6-render-playblast)
7. [More tools](#7-more-tools)

---

## 1. Instant Tween

**What it does:** Snaps the pose of your selected bones to any percentage blend between the previous and next keyframe. Supports overshoot (values above 100%) and anticipation (values below 0%).

**How to use:**
1. Enter Pose Mode and select the bones you want to tween
2. Position the playhead between two keyframes
3. Click one of the preset buttons: **-10**, **25**, **50**, **75**, or **120**
4. The pose updates immediately and a keyframe is inserted at the current frame

**What the percentages mean:**
- **-10** — slight anticipation (moves slightly away from the next keyframe)
- **25** — close to the previous keyframe
- **50** — exactly halfway
- **75** — close to the next keyframe
- **120** — overshoot past the next keyframe (good for snappy, exaggerated animation)

**Tips:**
- Use **120%** right before a contact pose for a more dynamic hit
- Use **-10%** one frame before a big move to add a tiny anticipation
- Works on any number of selected bones at once — you can tween a full body pose in one click

---

## 2. Tween Slider

**What it does:** Lets you scrub between surrounding keyframes live in the viewport. As you drag (or type a value), Tweenkis applies the blend **and inserts a keyframe** at the current frame using smart keying (only channels that already have F-curves).

**How to use:**
1. Select your bones in Pose Mode
2. Position the playhead between two keyframes
3. Drag the **Tween** slider in the Tweenkis panel
4. The bones update as you drag, and a key is written at the current frame
5. Release the mouse or type an exact percentage to settle on the final blend

**Tips:**
- The slider goes from 0% (previous keyframe) to 100% (next keyframe)
- Re-dragging recomputes from the neighbor keys (it does not stack), so you always converge on one key at the final factor
- For a one-click snap (including overshoot like **-10** or **120**), use the Instant Tween buttons instead

---

## 3. Smart Offset

**What it does:** Copies the current pose change and ripples it forward or backward in time with a smooth falloff. Useful for follow-through, wave effects, or making a chain of bones feel connected.

**How to use:**
1. Select your bones in Pose Mode
2. Enable the **Smart Offset** checkbox
3. Set the **Range** — how many frames the offset should spread across
4. Click **Apply Offset**

**Tips:**
- Works well on spine chains, tails, and hair for follow-through effects
- Larger range = more gradual ripple; smaller range = tighter, faster offset
- Select only the bones you want to offset, not the whole rig

---

## 4. Smart Trail

**What it does:** Draws a visible motion path for the selected bone in the 3D viewport — a thin line plus per-frame dots so you can read spacing.

**How to use:**
1. In Pose Mode, select the bone whose path you want to visualize
2. Click **Smart Trail** — the path appears in the viewport
3. Adjust **Range** (how many frames ahead/behind) and **Dot Size** while the trail is active
4. Click the **X** button next to Smart Trail to remove trails

**What to look for:**
- Even spacing between dots = even, mechanical-feeling motion
- Varied spacing (tighter near extremes, wider in the middle) = natural easing
- Sharp kinks in the line = sudden direction changes that may look unnatural

**Tips:**
- Use larger Dot Size when diagnosing spacing; smaller when you just want a quiet reference
- You can have trails on multiple bones at once — each bone gets its own trail
- Re-click Smart Trail after posing if you need a fresh snapshot of the path

---

## 5. Onion Skin (Ghosts)

**What it does:** Shows semi-transparent “echo” copies of your **deformed character mesh** at frames before and after the current position, so you can see where the character was and where it’s going — without scrubbing. Default colors: **Before** = past (blue), **After** = future (red). You can change both colors in the panel.

**How to use:**
1. In Pose Mode with your rig selected, go to the **Onion Skin** section
2. Set **Opacity**, **Before** / **After** colors, **Steps** (how many ghosts on each side), and **Size** (frame gap between ghosts)
3. Click **Create Ghosts**
4. After you move the playhead or change settings, click **Update Ghosts** to rebuild
5. Click the **X** button to clear them

**Solid mode tip:** Opacity and colors are tuned for Blender’s **Solid** viewport (Workbench). If ghosts look fully opaque, check that viewport **Color** isn’t forcing Vertex/Attribute colors on top of the ghost material — Object or Material color usually behaves best.

**Tips:**
- Start with Steps=2 and Size=5 — ghosts at 5 and 10 frames on each side
- Ghosts are mesh-based (skinned meshes parented/bound to the selected rig). There is no separate Bones mode
- Ghosts live in a hidden collection called `_Tweenkis_Ghosts` — they don’t affect final render/export unless left visible in the viewport for playblast
- Clear ghosts before rendering a playblast so they don’t appear in the video
- There is **no auto-update on frame change** (it was removed — full mesh rebuilds are too heavy on production rigs). Use **Update Ghosts** when you want a refresh

---

## 6. Render Playblast

**What it does:** Exports a video of the viewport animation — what you see in the 3D viewport, rendered out as a video file. Equivalent to Maya’s Playblast. Uses Blender’s built-in FFmpeg output and optional native render stamp (no extra FFmpeg install required).

**How to use:**
1. Set your frame range and viewport settings (shading, overlays) the way you want them to appear
2. In the **Playblast** section, optionally enable **Show Overlay** to burn frame number / time / filename into the video
3. Click **Render Playblast**
4. Click the folder icon to open the output location

**Tips:**
- Make sure your output folder exists before rendering — Blender won’t create it automatically
- Clear any ghost objects before rendering (ghosts will appear in the output if left visible)
- The viewport shading mode you’re in (Solid, Material Preview, Rendered) is what gets captured

---

## 7. More tools

Expand **More tools** in the panel for secondary curve / pose utilities. These are useful for polish; Instant Tween covers most blocking workflows.

### Smooth
Live slider that softens the current-frame key toward the neighbor midpoint. Good for cleaning jittery keys on the frame you’re on.

### Blend to Neighbor (← Blend / Blend →)
Blends the current pose toward the previous key (← Blend) or the next key (Blend →).

### Push / Pull
Exaggerates or softens the current pose relative to the average of surrounding keys.
- **1.5** — exaggerate by 50%
- **1.0** — no change
- **0.5** — pull halfway back toward the average  
Works from the **live** pose (including unkeyed posing), not only from baked curve values.

### Noise / Wave
Adds variation to current-frame keys. **Noise** = random; **Wave** = sine pattern (Amount + Frequency).  
**Caution:** Wave can fight IK / constrained controls — prefer FK channels or use carefully and undo if the pose blows up.

### Ease
Applies an ease-in / ease-out profile to keys at the current frame.

### Scale Keys
Scales timing of keys around the current frame (faster / slower without re-posing).

### Time Offset
Shifts keys forward or backward in time by a set number of frames.

**Curve-tools tip:** Smooth, Noise/Wave, Ease, Scale, and Time Offset primarily edit keys **on the current frame** for the selected bones — not a multi-frame Graph Editor selection range.

---

## General Tips

- The Tweenkis panel only shows when you’re in **Pose Mode** with an **armature** selected — this is intentional; tools operate on bones
- Every operation can be undone with **Ctrl+Z**
- Tools work on **selected bones only** — if nothing happens, check that you have bones selected
- For tween tools to work, there must be keyframes on **both sides** of the current frame for the selected bones
