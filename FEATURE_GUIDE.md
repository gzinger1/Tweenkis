# Tweenkis Feature Guide

How to use each tool, step by step.

The **Tweenkis** tab is in the 3D Viewport sidebar (press **N**). Instant Tween, Pose and Smart Offset are in the main panel. **Timing**, **Curve Sliders**, **Smart Trail**, **Onion Skin**, **Playblast** and **More Tools** are in collapsible panels below it. Current limits are listed under [Good to know](README.md#good-to-know) in the README.

---

## Table of Contents

1. [Instant Tween](#1-instant-tween)
2. [Tween Slider & To Default](#2-tween-slider--to-default)
3. [Pose tools](#3-pose-tools)
4. [Smart Offset](#4-smart-offset)
5. [Timing](#5-timing)
6. [Curve Sliders](#6-curve-sliders)
7. [Smart Trail & Edit Trail](#7-smart-trail--edit-trail)
8. [Onion Skin (Ghosts)](#8-onion-skin-ghosts)
9. [Render Playblast](#9-render-playblast)
10. [More Tools](#10-more-tools)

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
- Every bone tweens between its **own** neighbor keys, so offset and overlapping keys work
- Full Euler turns are kept: 50% of a 360° spin is 180°
- Works on any number of selected bones at once — you can tween a full body pose in one click

---

## 2. Tween Slider & To Default

**What it does:** Lets you scrub between the surrounding keyframes live in the viewport. As you drag or type a value, Tweenkis applies the blend **and adds a keyframe** on the current frame. Only channels that are already animated are keyed.

**How to use:**
1. Select your bones in Pose Mode
2. Position the playhead between two keyframes
3. Drag the **Tween** slider in the Tweenkis panel
4. The bones update as you drag, and a key is written at the current frame
5. Release the mouse or type an exact percentage to settle on the final blend

**Tips:**
- The slider drags from 0% (previous keyframe) to 100% (next keyframe); double-click it to type anything from -100 to 200 for anticipation or overshoot
- Re-dragging recomputes from the neighbor keys (it does not stack), so you always converge on one key at the final factor
- For a one-click snap (including overshoot like **-10** or **120**), use the Instant Tween buttons instead

**To Default** (right under Tween) blends the selected bones toward their rest pose — 0 = no change, 1 = rest pose — and keys the result. Handy for zeroing out a control gradually.

---

## 3. Pose tools

**Copy / Paste / Flipped** — copy the pose of the selected bones, then paste it on another frame. **Flipped** pastes it mirrored onto the opposite side (`hand.L` → `hand.R`, `_l` → `_r`, `Left` → `Right`…), using the same mirroring convention as Blender's own *Paste X-Flipped Pose*. Pasted bones are keyed on the channels that are already animated.

**Select Opposite** — swaps your selection to the mirrored bones. The **+** button adds them to the selection instead.

**Tips:**
- Copy a contact pose, go to the next step, **Flipped** — instant opposite-foot contact for walk cycles
- Center bones (spine, head) mirror onto themselves

---

## 4. Smart Offset

**What it does:** Takes the pose change you just made on this frame and ripples it to the keys before and after, fading out smoothly. Great for fixing a pose without popping against its neighbors.

**How to use:**
1. Enable **Smart Offset** and go to the frame you want to change
2. Change the pose of your bones (with or without Auto Keying)
3. Set the **Range**: how many frames the change fades out over on each side
4. Click **Apply Offset**

**Tips:**
- Only keys that already exist are changed, plus one key on the current frame, so timing stays clean
- The change is measured from when you arrived on the frame. Repeat pose → Apply as often as you like
- Larger range = more gradual; smaller range = tighter
- Only the selected bones are offset

---

## 5. Timing

All timing tools act on the **selected bones' keys**.

| Button | What it does |
|---|---|
| **◀ Nudge / Nudge ▶** | Move keys one frame earlier / later. In *Current Frame* scope it moves the key under the playhead (and the playhead follows); in *Selected Keys* scope it moves the keys you selected in the Graph Editor / Dope Sheet. Blocked if another key is in the way. |
| **− Frame / + Frame** | Remove / add one frame of time right after the playhead — every later key shifts. Great for opening up or tightening a hold. |
| **Select Left / Select Right** | Select every key before / after the playhead and switch the Curve Sliders to *Selected Keys* scope. |
| **Share Key Timing** | Keys the other selected bones on every frame the **active** bone has a key. The motion doesn't change — it just lines up your blocking keys. |

---

## 6. Curve Sliders

Live sliders that edit keys directly. Drag to see the result; each slider is **absolute** (0 = no change), so dragging back and forth never stacks. Sliders return to zero when you change frame, select other bones, undo, or move a different slider; **Reset Sliders** zeros them without touching keys.

**Scope** (top of the panel):
- **Current Frame** — keys on the current frame for the selected bones
- **Selected Keys** — keys you selected in the Graph Editor / Dope Sheet (works across many frames)

Each key is shaped relative to its **neighbors**: the nearest unselected key on each side.

| Slider | − | + |
|---|---|---|
| **Blend** | toward the left neighbor | toward the right neighbor |
| **Ease In ◀ ▶ Out** | ease in (stay near the left key longer) | ease out (arrive at the right key early) |
| **Scale** | flatten toward the line between neighbors (−1 = straight line) | exaggerate away from it |
| **Smooth** | — | pull each key toward the average of its neighbors |
| **Time Offset** | slide values earlier along their own curve | slide values later |

**Tips:**
- Use **Select Right** then **Scale** to exaggerate or calm the whole rest of a shot in one drag
- If you edit keys by hand between drags, the slider takes your edit as its new starting point — it never overwrites your manual work

---

## 7. Smart Trail & Edit Trail

**Smart Trail** draws a motion trail for the active bone: a hairline path plus one dot per frame. Dot spacing shows timing.

- **Yellow** (bigger) dots = keyframes
- **Speed Colors**: **blue** = slow, **white** = even, **orange** = fast (relative to this trail)
- **Auto Refresh** re-samples trails shortly after any key change (Tweenkis tools, Graph Editor, auto-key). It waits until you stop editing and skips playback, so it never fights you. The ⟳ button refreshes manually.
- **Range** = frames on each side of the playhead; **Dot Size** is live
- ⟳ also re-centers the trails on the current frame

### Edit Trail

Click **Edit Trail** to edit the active bone's motion directly in the viewport:

| Action | Result |
|---|---|
| **Drag a yellow key** | Moves that key in space — the trail updates live |
| **Click a white dot** | Adds a key on that frame (motion unchanged) and starts dragging it |
| **Alt + drag a key** | Retimes it: slide the key along the trail to another frame (all of the bone's channels move together; it can't pass its neighbors) |
| **Enter / Space** or click empty space | Confirm (one undo step) |
| **Esc / Right-click** | Cancel — every key goes back exactly as it was |
| Middle mouse / wheel / trackpad / numpad / arrow keys, or **Alt + drag** off a key | Navigate and change frame as usual |

**Works on:** bones with **location** animation — IK hand/foot controls, root, COG, props. Bones animated only with rotation can't be edited on the trail yet.

**How it works:** Edit Trail samples the rig once when you start, then works out the trail mathematically while you drag, so it never has to step through the frames again. The result is exact for the bone's own location keys.

**Tips:**
- Locked location axes stay locked
- Dragging a key that exists on only some of the animated axes adds the missing ones on that frame
- Curves locked in the Graph Editor are never changed

---

## 8. Onion Skin (Ghosts)

**What it does:** Shows semi-transparent “echo” copies of your **deformed character mesh** at frames before and after the current position, so you can see where the character was and where it’s going — without scrubbing. Default colors: **Before** = past (blue), **After** = future (red). You can change both colors in the panel.

**How to use:**
1. In Pose Mode with your rig selected, go to the **Onion Skin** section
2. Optional: pick a single **Mesh** (e.g. the body) for a cleaner silhouette — leave it empty to ghost every visible mesh that is skinned or parented to the rig
3. Set **Opacity**, **Before** / **After** colors, **Steps** (how many ghosts on each side), and **Size** (frame gap between ghosts)
4. Click **Create Ghosts**
5. **Opacity** and colors update live. After you move the playhead or change Steps / Size, click ⟳ to rebuild
6. Click the **X** button to clear them

**Solid mode tip:** Opacity and colors are tuned for Blender’s **Solid** viewport (Workbench). If ghosts look fully opaque, check that viewport **Color** isn’t forcing Vertex/Attribute colors on top of the ghost material — Object or Material color usually behaves best.

**Tips:**
- Start with Steps=2 and Size=5 — ghosts at 5 and 10 frames on each side
- Hidden meshes are skipped
- Ghosts live in a collection called `_Tweenkis_Ghosts` and are left out of final renders
- Clear ghosts before rendering a playblast so they don’t appear in the video
- Ghosts don't follow the playhead, because rebuilding the meshes on every frame would be too slow on heavy rigs. Click ⟳ when you want a refresh

---

## 9. Render Playblast

**What it does:** Exports a video of the viewport animation — what you see in the 3D viewport, rendered out as a video file. Equivalent to Maya’s Playblast. Uses Blender’s built-in FFmpeg output and optional native render stamp (no extra FFmpeg install required).

**How to use:**
1. Set your frame range and viewport settings (shading, overlays) the way you want them to appear
2. In the **Playblast** section, optionally enable **Show Overlay** to burn frame number / time / filename into the video
3. Click **Render Playblast**
4. Click the folder icon to open the output location

**Tips:**
- The video is saved next to your .blend file, or on the Desktop while the file is unsaved
- Scene sound is included, and your own render settings are left as they were
- With a preview range set, only that range is rendered
- Clear any ghost objects before rendering (ghosts will appear in the output if left visible)
- The viewport shading mode you’re in (Solid, Material Preview, Rendered) is what gets captured

---

## 10. More Tools

### Push / Pull
Exaggerates or softens the current pose relative to the average of surrounding keys.
- **1.5** — exaggerate by 50%
- **1.0** — no change
- **0.5** — pull halfway back toward the average  
Works from the **live** pose (including unkeyed posing).

### Noise / Wave
Adds variation to the targeted keys (follows the Curve Sliders scope). **Noise** = random; **Wave** = sine pattern (Amount + Frequency).  
**Caution:** Wave can give unstable results on IK or heavily constrained controls. Undo if the pose breaks.

---

## General Tips

- The Tweenkis panel only shows when you’re in **Pose Mode** with an **armature** selected
- Every operation can be undone with **Ctrl+Z**
- Tools work on **selected bones only** — if nothing happens, check that you have bones selected
- For tween tools to work, the selected bones need keyframes around the current frame
- Poses you haven't keyed yet on other bones are kept when you use the tween, slider, offset, trail and ghost tools
