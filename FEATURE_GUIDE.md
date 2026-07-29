# Tweenkis — Feature Guide

Everything you can do in Tweenkis, explained step by step.

---

## Table of Contents

1. [Instant Tween](#1-instant-tween)
2. [Tween Slider](#2-tween-slider)
3. [Push / Pull](#3-push--pull)
4. [Smart Offset](#4-smart-offset)
5. [Curve Tools](#5-curve-tools)
6. [Smart Trail](#6-smart-trail)
7. [Onion Skin (Ghosts)](#7-onion-skin-ghosts)
8. [Render Playblast](#8-render-playblast)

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

## 3. Push / Pull

**What it does:** Exaggerates or softens the current pose. Push moves the pose further away from the animation average (more extreme). Pull brings it closer to the middle (more subtle).

**How to use:**
1. Select your bones in Pose Mode
2. Position on a keyframe or between keyframes
3. Set the **Push/Pull** value (above 1.0 = push/exaggerate, below 1.0 = pull/soften)
4. Click **Apply**

**What the values mean:**
- **1.5** — exaggerate the pose by 50%
- **1.0** — no change
- **0.5** — bring the pose halfway back toward the average

**Tips:**
- Great for making a climax pose bigger after the fact without re-posing from scratch
- Use values slightly above 1.0 (like 1.2) for subtle polish rather than big changes

---

## 4. Smart Offset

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

## 5. Curve Tools

A set of tools that let you edit animation curves directly from the viewport, without opening the Graph Editor.

### Smooth
Averages out jittery keyframes over the selected bones. Good for cleaning up motion-captured or noisy animation.

### Noise
Adds procedural variation to the selected curves. Useful for subtle secondary motion or organic-feeling details.

### Blend to Neighbor (← Blend / Blend →)
Blends the current pose toward the previous key (← Blend) or the next key (Blend →). Similar to Instant Tween but operates on the actual curve shape rather than just the current frame value.

### Ease
Applies an ease-in or ease-out curve profile to the selected keyframes, so movement accelerates smoothly in or decelerates smoothly out.

### Scale Keys
Scales the timing of selected keyframes around the current frame. Useful for making an action faster or slower without re-posing.

### Time Offset
Shifts selected keyframes forward or backward in time by a set number of frames.

**General tips for Curve Tools:**
- All curve tools work on the bones selected in the viewport — you don't need to be in the Graph Editor
- Changes are applied as keyframe edits, not just visual preview — they can be undone with Ctrl+Z

---

## 6. Smart Trail

**What it does:** Draws a visible motion path arc for the selected bone directly in the 3D viewport. Shows you exactly where the bone travels through space over the animation range.

**How to use:**
1. In Pose Mode, select the bone whose path you want to visualize
2. Click **Smart Trail** — the arc appears immediately in the viewport
3. Click the **X** button next to Smart Trail to remove it

**Trail Style options (shown when trail is active):**
- **Beads** — the path is shown as a thick rounded tube, making it easy to see spacing between frames
- **Line** — the path is a thin flat wire, less intrusive, good for a clean viewport

**What to look for:**
- Even spacing along the beads = even, mechanical-feeling motion
- Varied spacing (smaller gaps near the extremes, larger in the middle) = natural, arced movement
- Sharp kinks in the line = sudden direction changes that may look unnatural

**Tips:**
- Use Beads style when diagnosing spacing and arcs
- Switch to Line style when you just want a reference arc visible while posing
- You can have trails on multiple bones at once — each bone gets its own trail
- Trails update when you scrub the timeline

---

## 7. Onion Skin (Ghosts)

**What it does:** Shows semi-transparent "echo" copies of your character at frames before and after the current position, so you can see where the character was and where it's going — without scrubbing the timeline. Blue = past frames, Red = future frames.

**How to use:**
1. In Pose Mode with your rig selected, go to the **Onion Skin** section
2. Set **Mode** to either **Bones** or **Mesh** (see below)
3. Set **Steps** (how many ghost frames to show on each side) and **Size** (the frame gap between ghosts)
4. Click **Create Ghosts**
5. Click the **X** button to clear them

### Bones Mode vs Mesh Mode

**Bones Mode** — shows wire-frame copies of the rig skeleton at nearby frames. Fast and lightweight. Good for checking the motion of individual controls.

**Mesh Mode** — shows semi-transparent copies of the actual deformed character mesh (skin, clothing, everything) at nearby frames. This is the real onion skin experience — you see the character's silhouette and body shape, not just the rig wires. When your rig is selected, Tweenkis automatically finds all the skinned meshes attached to it.

### Auto-Update on Frame Change

When this checkbox is enabled, the ghost copies automatically refresh every time you move to a new frame. This keeps the ghost context always current as you scrub or step through your animation.

**Tips:**
- Start with Steps=2 and Size=5 — ghosts at 5 and 10 frames on each side
- Use Mesh Mode when judging overall body movement and silhouette
- Use Bones Mode when you want a lighter display and are focused on specific controls
- Ghosts are stored in a hidden collection called `_Tweenkis_Ghosts` — they don't affect rendering or export
- Clear ghosts before rendering a playblast to avoid them appearing in the output

---

## 8. Render Playblast

**What it does:** Exports a video of the viewport animation — what you see in the 3D viewport, rendered out as a video file. Equivalent to Maya's Playblast.

**How to use:**
1. Set your frame range and viewport settings (shading, overlays) the way you want them to appear
2. In the **Playblast** section, optionally enable **Show Overlay** to burn the frame number and filename into the video
3. Click **Render Playblast**
4. Click the folder icon to open the output location

**Tips:**
- Make sure your output folder exists before rendering — Blender won't create it automatically
- Clear any ghost objects before rendering (ghosts will appear in the output if left visible)
- The viewport shading mode you're in (Solid, Material Preview, Rendered) is what gets captured

---

## General Tips

- The Tweenkis panel only shows when you're in **Pose Mode** with an **armature** selected — this is intentional, all tools operate on bones
- Every operation can be undone with **Ctrl+Z**
- Tools work on **selected bones only** — if nothing happens, check that you have bones selected
- For tween tools to work, there must be keyframes on **both sides** of the current frame for the selected bones
