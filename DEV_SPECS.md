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