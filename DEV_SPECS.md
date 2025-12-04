TWEENKIS - MASTER DEVELOPER SPECIFICATIONS

1. FEATURE: THE UNCLAMPED TWEEN (CORE)

Goal: A tweening operator that supports Overshoot (>100%) and Anticipation (<0%).
Constraint: Standard slerp is clamped [0,1]. We must use custom math.

Implementation Plan

File: ops_tween.py

Math Helper: Rely on utils_math.py for unclamped_slerp.

Logic:

Get Selected Bones.

Find Previous and Next Keyframes.

Interpolate Position/Scale using Linear Extrapolation.

Interpolate Rotation using Custom Slerp.

Critical: Handle AXIS_ANGLE rotation mode by converting to Quaternion -> Slerp -> Axis Angle.

Insert Keyframe at current frame.

2. FEATURE: SMART OFFSET (ANIM-AIDE STYLE)

Goal: Allow users to move a bone and blend that change into neighboring frames so the animation arc updates smoothly without snapping.

Implementation Plan

File: ops_smart_offset.py

Logic:

Store: When operator starts, store the original pose.

Delta: Calculate Diff = CurrentPose - OriginalPose.

Propagate: Iterate +/- 10 frames (user definable).

Falloff: Apply Diff * Weight to neighboring keys.

Weighting: Use a Cosine Falloff function: (cos(x * PI) + 1) / 2.

3. FEATURE: PUSH / PULL

Goal: Exaggerate a pose (Push) or flatten it (Pull) relative to neighbors.

Implementation Plan

File: ops_tween.py (or ops_curve_tools.py)

Math:

Calculate "Average Pose" between Prev and Next keys.

Result = Average + (Current - Average) * Factor.

Factor > 1.0 = Push. Factor < 1.0 = Pull.

4. FEATURE: SMART TRAIL (VISUALIZER)

Goal: A real-time, auto-updating motion path that visualizes Spacing (beads/ticks).

Implementation Plan

File: ops_smart_trail.py

Technique: Geometry Nodes Wrapper.

Setup:

Create a "Helper Object" in a hidden collection.

Constraint: COPY_TRANSFORMS to the active bone.

Modifier: Geometry Nodes.

GeoNodes Logic:

Input: Object Info (Self).

Sampling: Use Scene Time relative offsets to sample position at [Frame -5, -4... +5].

Construction: Connect points to form a Curve (Curve to Mesh).

Beads: Use Instance on Points on the curve vertices to show spacing.

Color: Use Set Material to fade the trail over time.

5. FEATURE: OPTIMIZED ONION SKIN (GHOSTS)

Goal: Show previous/future poses. Must handle High-Poly meshes without lagging.

Implementation Plan

File: ops_ghost.py

Architecture:

Mode A: "Bones Only" (Default/Fast):

Duplicate the Armature Object only.

Apply the Pose using matrix math (not operators).

Assign a colored Bone Group (Red/Blue).

Mode B: "Mesh Mode" (High Quality):

Duplicate the Mesh.

Safety: If Verts > 25k, add a Decimate Modifier (Ratio 0.1) immediately.

Material: Replace all slots with a single Transparent Material.

Update Trigger:

Do not update on frame_change.

Update only when user runs "Update" or releases mouse (if technically feasible).

6. FEATURE: PLAYBLAST PRO (METADATA)

Goal: One-click viewport render with burned-in info.
Constraint: NO EXTERNAL DEPENDENCIES (No FFmpeg CLI).

Implementation Plan

File: ops_playblast.py

Method: Use Blender's native Metadata (Stamp) system.

Workflow:

Save State: Store current render settings (filepath, format, use_stamp).

Configure Output:

Format: FFMPEG (MP4 / H.264).

Path: //playblasts/filename_date.mp4.

Configure Overlay (The "Native" Way):

scene.render.use_stamp = True

scene.render.use_stamp_time = True

scene.render.use_stamp_frame = True

scene.render.use_stamp_camera = True

scene.render.use_stamp_filename = True

Note: Set font size scene.render.stamp_font_size to 14-16px for readability.

Render: Call bpy.ops.render.opengl(animation=True).

Cleanup: Restore original render settings in a finally block.

Action: Open the folder containing the video.

7. FEATURE: CURVE TOOLS

Goal: Graph editor manipulators accessible from the 3D View.

Implementation Plan

File: ops_curve_tools.py

Tools:

Smooth: Average values of selected keys (Prev + Next) / 2.

Noise: Add random.uniform() to key values (Micro-jitter).

Time Offset: Shift keyframes +/- N frames.