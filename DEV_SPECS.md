# TWEENKIS - DEVELOPER SPECIFICATIONS

## 1. FEATURE: THE UNCLAMPED TWEEN (CORE)
The standard Blender `slerp` cannot handle overshoot. We must build our own.

### A. Location/Scale Math
* **Formula:** `Result = Start + (End - Start) * Factor`
* **Note:** This works naturally for any Float Factor (negative or positive).

### B. Rotation Math (The "Unclamped Slerp")
Implement this exact algorithm in `utils_math.py`:
1.  **Dot Product:** Get dot product of `q1` (start) and `q2` (end).
2.  **Shortest Path:** If `dot < 0.0`, negate `q2` and `dot` (prevents flipping 180°).
3.  **Safety:** If `dot > 0.9995`, use Linear Interpolation (Nlerp) to avoid divide-by-zero.
4.  **The Magic Formula (Unclamped):**
    ```python
    theta = acos(dot)
    sin_theta = sin(theta)
    w1 = sin((1 - factor) * theta) / sin_theta
    w2 = sin(factor * theta) / sin_theta
    Result = (q1 * w1) + (q2 * w2)
    ```

## 2. FEATURE: SMART OFFSET ("The AnimAide Feature")
* **Goal:** Allow the user to "nudge" a pose and have that change ripple out to neighboring frames so it blends smoothly.
* **Workflow:**
    1.  User selects bones and clicks "Smart Offset".
    2.  Calculates `Delta = CurrentPose - StoredOriginalPose`.
    3.  Applies this Delta to frames `Current +/- Range` (default 10 frames).
* **Falloff Math:**
    * Use a **Cosine Falloff** for smoothness: `weight = (cos(distance_ratio * PI) + 1) / 2`.
    * Frame 0 (Current) has weight 1.0. Frame 10 (Edge) has weight 0.0.

## 3. FEATURE: PUSH / PULL
* **Goal:** Exaggerate pose (Push) or flatten pose (Pull).
* **Formula:**
    1.  `Center = (PrevKey + NextKey) / 2`
    2.  `NewPose = Center + (CurrentPose - Center) * Factor`
* **UI:** Slider where `>1.0` is Push, `<1.0` is Pull.

## 4. UI LAYOUT (TWEENKIS PANEL)
**Panel Class:** `Tweenkis_PT_Main`
* **Row 1:** Overshoot Slider (Float, Soft Min/Max -50% to 150%).
* **Row 2 (Grid):** Quick Buttons: `[-10]` `[25]` `[50]` `[75]` `[120]`
* **Row 3:** Large "BREAKDOWN" button (Apply Tween).
* **Section Separator**
* **Row 4:** Label "Tools"
* **Row 5:** "Push/Pull" Slider & Apply.
* **Row 6:** "Smart Offset" Toggle.

## 5. FILE STRUCTURE
* `__init__.py` (Registration)
* `ui.py` (Panel classes)
* `ops_tween.py` (The main Tween and Push/Pull logic)
* `ops_smart_offset.py` (The offset logic)
* `utils_math.py` (The custom math formulas)

## 6. FEATURE: SMART TRAIL (THE "MAYA" VISUALIZER)
**Goal:** A real-time motion path that shows clear "Spacing" (ticks/beads) and updates instantly.

**Technical Approach (Geometry Nodes Wrapper):**
1.  **The "Ghost" Object:** * Create a hidden collection `_Tweenkis_Helpers`.
    * Spawn a Mesh Object ("Trail_Viz") containing a single vertex.
    * Add a **Geometry Nodes Modifier** to this object.

2.  **The Node Logic (Procedural Trail):**
    * **Input:** Object Info Node (Target Object/Bone).
    * **Simulation Zone (Blender 4.x):** * Store the position of the target every frame into a `Spline`.
        * *Alternative (Simpler):* Sample the animation F-Curve directly using `Object Info` at different time offsets (Frame -1, Frame -2, etc.) to build a curve.
    * **Visualization:** * **Instance on Points:** Instance a small "Cone" or "Sphere" on the curve points.
        * **Spacing check:** The distance between points *naturally* visualizes spacing.
        * **Color Coding:** Map point index to Color Ramp (fade out older frames).

3.  **UI Controls:**
    * **Toggle:** "Show Smart Trail" (Main Button).
    * **Range:** "Past/Future" frames (e.g., Show -10 to +10 frames).
    * **Style:** Toggle between "Line" (Path) and "Beads" (Spacing).

    ## 7. FEATURE: OPTIMIZED ONION SKIN (SMART GHOSTS)
**Goal:** Create static, transparent references of previous/future poses without crashing Blender.

### A. Performance Modes (Enum Property)
Create a UI Enum in `scene.tweenkis_ghost_settings`:
* `mode`: `['BONES', 'MESH']` (Default: `BONES`).
* `steps`: Int (Default 3, Max 10).
* `step_size`: Int (Default 1).

### B. "Bones Only" Logic (The Fast Lane)
* **Target:** The active Armature Object.
* **Mechanism:**
    1.  Create a linked duplicate of the Armature.
    2.  **Unlink Data:** Make `obj.data` a single-user copy so we don't mess up the original rig.
    3.  **Bake Pose:**
        * Switch to POSE mode.
        * `bpy.ops.pose.select_all(action='SELECT')`
        * `bpy.ops.pose.visual_transform_apply()` (Bakes constraints/IK into raw transforms).
        * `bpy.ops.pose.constraints_clear()` (Removes IK so it doesn't snap back).
    4.  **Freeze:** Remove any Actions/Animation Data (`obj.animation_data_clear()`).
    5.  **Visuals:** Change the `pose.bone_groups` active color set to the Ghost Color (custom logic).

### C. "Mesh Mode" Logic (The Heavy Lane)
* **Target:** The selected Mesh Object.
* **Safety Check:** If `len(mesh.vertices) > 25,000`, force Auto-Decimate.
* **Mechanism:**
    1.  Use `depsgraph.evaluated_get(object)` to get the deformed mesh at the target frame.
    2.  Create a new Mesh from this data (`to_mesh()`).
    3.  **Optimization:** Add a **Decimate Modifier**.
        * If verts > 25k: Set Ratio = 0.1 (10%).
        * If verts < 25k: Set Ratio = 0.5 (50%).
        * Apply the modifier immediately.
    4.  **Material Override:** Remove **ALL** material slots on the ghost. Add **ONE** slot with the `Tweenkis_Ghost_Mat`.

### D. The Material System (Alpha Fade)
* **Shader:** Use `Principled BSDF`.
* **Settings:** `blend_method = 'BLEND'` (Essential for Eevee/Viewport).
* **Colors:**
    * **Future:** Red (RGB 1.0, 0.2, 0.2).
    * **Past:** Blue (RGB 0.2, 0.2, 1.0).
* **Alpha Calculation:**
    * `Opacity = 1.0 - (current_step_index / total_steps)`.
    * Example: Step 1 is 80% opaque, Step 5 is 20% opaque.