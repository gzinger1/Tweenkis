"""
Tweenkis - Curve Engine
Scope-aware live sliders that edit F-Curve keys directly.

Scope (scene.tweenkis_key_scope)
--------------------------------
* ``FRAME``    — keys on the current frame for the selected bones (default).
* ``SELECTED`` — keys selected in the Graph Editor / Dope Sheet for the
                 selected bones. Works across many frames at once.

Anchors
-------
Every target key is shaped relative to its *anchors*: the nearest NON-target
keys to its left and right on the same F-Curve. For a selected block that is the
unselected key bounding the block on each side.

No stacking
-----------
Each slider is absolute: ``result = f(baseline, slider_value)``. The baseline is
taken when a *session* starts. A new session starts when the tool, rig, scope,
frame or targeted keys change, or when something else edited the keys since our
last write. Sliders rest at 0 = no effect, and return there when the frame or
the bone selection changes, on undo, and with the Reset button.
"""

import zlib

import bpy
import numpy as np

from . import core

# Sliders that rest at 0. ops_pose adds its To Default slider on register.
SLIDER_PROPS = {
    "tweenkis_smooth_factor",
    "tweenkis_blend_factor",
    "tweenkis_ease_factor",
    "tweenkis_scale_factor",
    "tweenkis_time_shift",
    "tweenkis_noise_amplitude",
}


# ─────────────────────────────────────────────────────────────────────────────
# Live session (baseline management), shared with ops_pose
# ─────────────────────────────────────────────────────────────────────────────


def _selection(context):
    obj = context.active_object
    if not core.pose_poll(context):
        return None
    return obj.name, tuple(core.selected_bone_names(context))


def _same(a, b):
    """Equal apart from float32 rounding. Both are {id: array} with equal keys."""
    if a is None or b is None or a.keys() != b.keys():
        return False
    x = np.concatenate([np.ravel(v) for v in a.values()])
    y = np.concatenate([np.ravel(b[k]) for k in a])
    return x.shape == y.shape and np.allclose(x, y, rtol=1e-6, atol=1e-6)


class LiveSession:
    def __init__(self):
        self.writing = False  # True while we set slider values ourselves
        self.end()

    def end(self):
        self.key = self.base = self.written = self.selection = self.frame = None

    def open(self, context, prop, key, state):
        """Return the baseline to work from; ``state`` is what's there right now."""
        key = (prop, context.active_object.name, context.scene.frame_current, key)
        if key != self.key or not _same(state, self.written):
            zero_sliders(context.scene, keep=prop)
            self.key, self.base = key, state
            self.selection, self.frame = _selection(context), context.scene.frame_current
        return self.base


session = LiveSession()


def zero_sliders(scene, keep=None):
    """Put the sliders back to neutral WITHOUT touching any keys."""
    session.end()
    session.writing = True
    try:
        for prop in SLIDER_PROPS:
            if prop != keep and getattr(scene, prop, 0.0) != 0.0:
                setattr(scene, prop, 0.0)
    finally:
        session.writing = False


# ─────────────────────────────────────────────────────────────────────────────
# Targets
# ─────────────────────────────────────────────────────────────────────────────


def collect_targets(scene, armature_obj, bone_names):
    """[(fcurve, key_indices)] for the current scope."""
    selected_scope = scene.tweenkis_key_scope == 'SELECTED'
    frame = core.action_frame(armature_obj, scene.frame_current)
    out = []
    for fc in core.flat_curves(armature_obj, bone_names):
        if not len(fc.keyframe_points):
            continue
        if selected_scope:
            mask = np.empty(len(fc.keyframe_points), dtype=bool)
            fc.keyframe_points.foreach_get('select_control_point', mask)
        else:
            mask = np.abs(core.read_keys(fc)[:, 0] - frame) < 0.5
        idx = np.flatnonzero(mask)
        if len(idx):
            out.append((fc, idx))
    return out


def anchors(idx, count):
    """Per target key: index of the nearest non-target key left and right.
    Out of range (-1 / count) where there is none."""
    if idx[-1] - idx[0] == len(idx) - 1:  # one unbroken block: the usual case
        return np.full(len(idx), idx[0] - 1), np.full(len(idx), idx[-1] + 1)
    runs = np.split(idx, np.flatnonzero(np.diff(idx) != 1) + 1)
    sizes = [len(r) for r in runs]
    return (np.repeat([r[0] - 1 for r in runs], sizes), np.repeat([r[-1] + 1 for r in runs], sizes))


# ─────────────────────────────────────────────────────────────────────────────
# Tools: new values for the keys ``idx`` from baseline keys ``co`` (n, 2)
# ─────────────────────────────────────────────────────────────────────────────


def _between(co, idx):
    """(has both anchors, position 0-1 between them, left value, right value)."""
    left, right = anchors(idx, len(co))
    both = (left >= 0) & (right < len(co))
    before, after = co[np.maximum(left, 0)], co[np.minimum(right, len(co) - 1)]
    span = after[:, 0] - before[:, 0]
    t = np.divide(co[idx, 0] - before[:, 0], span, out=np.zeros(len(idx)), where=span != 0)
    return both, t, before[:, 1], after[:, 1]


def _smooth(co, idx, amount):
    v = co[idx, 1]
    inner = (idx > 0) & (idx < len(co) - 1)
    mid = (co[np.maximum(idx - 1, 0), 1] + co[np.minimum(idx + 1, len(co) - 1), 1]) * 0.5
    return np.where(inner, v + (mid - v) * amount, v)


def _blend(co, idx, amount):
    v = co[idx, 1]
    left, right = anchors(idx, len(co))
    anchor = left if amount < 0 else right
    valid = (anchor >= 0) & (anchor < len(co))
    return np.where(valid, v + (co[np.clip(anchor, 0, len(co) - 1), 1] - v) * abs(amount), v)


def _ease(co, idx, amount):
    v = co[idx, 1]
    both, t, before, after = _between(co, idx)
    eased = t**3 if amount < 0 else 1.0 - (1.0 - t) ** 3
    return np.where(both, v + (before + (after - before) * eased - v) * abs(amount), v)


def _scale(co, idx, amount):
    v = co[idx, 1]
    both, t, before, after = _between(co, idx)
    linear = before + (after - before) * t
    return np.where(both, linear + (v - linear) * (1.0 + amount), v)


_VALUE_TOOLS = {
    "tweenkis_smooth_factor": _smooth,
    "tweenkis_blend_factor": _blend,
    "tweenkis_ease_factor": _ease,
    "tweenkis_scale_factor": _scale,
}


def _noise(scene, fc, co, idx):
    frames = co[idx, 0]
    if scene.tweenkis_noise_mode == 'WAVE':
        offset = np.sin(frames * scene.tweenkis_noise_frequency)
    else:  # repeatable: the same key always gets the same random offset
        offset = np.array(
            [zlib.crc32(f"{fc.data_path}{fc.array_index}@{f:.2f}".encode()) / 2**31 - 1.0 for f in frames]
        )
    return co[idx, 1] + offset * scene.tweenkis_noise_amplitude


def _write(fc, base, idx, values):
    """Write ``values`` at ``idx``, everything else from the baseline."""
    co, left, right = (a.copy() for a in base)
    delta = np.asarray(values, dtype=np.float32) - co[idx, 1]
    for attr, pts in (('co', co), ('handle_left', left), ('handle_right', right)):
        pts[idx, 1] += delta
        fc.keyframe_points.foreach_set(attr, pts.ravel())
    return co


def run_slider(context, prop):
    """Apply one slider to its target keys, from the session baseline."""
    scene = context.scene
    arm = context.active_object
    targets = (
        collect_targets(scene, arm, core.selected_bone_names(context)) if core.bones_poll(context) else []
    )
    if not targets:
        zero_sliders(scene)  # nothing to edit: the slider visibly stays at 0
        return 0

    ids = [(fc.data_path, fc.array_index) for fc, _ in targets]
    keys = {
        i: [core.read_keys(fc, a) for a in ('co', 'handle_left', 'handle_right')]
        for i, (fc, _) in zip(ids, targets)
    }
    signature = (
        scene.tweenkis_key_scope,
        tuple((i, len(fc.keyframe_points), idx.tobytes()) for i, (fc, idx) in zip(ids, targets)),
    )
    # Only the keys themselves identify an outside edit (handles are recalculated),
    # so compare those and keep the handles alongside.
    base = session.open(context, prop, signature, _KeyState(keys))
    amount = getattr(scene, prop)

    written = {}
    with core.edit_curves(context, arm, [fc for fc, _ in targets]):
        for i, (fc, idx) in zip(ids, targets):
            clean = base.keys_of(i)
            co = clean[0]
            if prop == "tweenkis_time_shift":
                # Sample the untouched curve, so put it back first.
                _write(fc, clean, idx, co[idx, 1])
                fc.keyframe_points.handles_recalc()
                values = [fc.evaluate(f - amount) for f in co[idx, 0]]
            elif prop == "tweenkis_noise_amplitude":
                values = _noise(scene, fc, co, idx)
            else:
                values = _VALUE_TOOLS[prop](co, idx, amount)
            written[i] = [_write(fc, clean, idx, values)]
    session.written = _KeyState(written)
    return sum(len(idx) for _, idx in targets)


class _KeyState(dict):
    """{curve id: key positions}, carrying the full key arrays for the baseline."""

    def __init__(self, arrays):
        super().__init__((i, a[0]) for i, a in arrays.items())
        self._arrays = arrays

    def keys_of(self, curve_id):
        return self._arrays[curve_id]


# ─────────────────────────────────────────────────────────────────────────────
# Callbacks
# ─────────────────────────────────────────────────────────────────────────────


def slider_update(run):
    """Property update callback that ignores our own resets and never raises."""

    def update(_self, context):
        if session.writing:
            return
        try:
            run(context)
        except Exception as e:
            print(f"Tweenkis slider: {e}")

    return update


def _noise_option_update(_self, context):
    if not session.writing and context.scene.tweenkis_noise_amplitude:
        slider_update(lambda c: run_slider(c, "tweenkis_noise_amplitude"))(_self, context)


@bpy.app.handlers.persistent
def _on_frame_change(scene, *_args):
    if scene == bpy.context.scene and scene.frame_current != session.frame:
        zero_sliders(scene)


@bpy.app.handlers.persistent
def _on_depsgraph_update(scene, *_args):
    # Costs nothing unless a slider is in use.
    if (
        session.key is not None
        and scene == bpy.context.scene
        and _selection(bpy.context) != session.selection
    ):
        zero_sliders(scene)


@bpy.app.handlers.persistent
def _on_history(*_args):
    scene = bpy.context.scene
    if scene:
        zero_sliders(scene)


class TWEENKIS_OT_ResetCurveSliders(bpy.types.Operator):
    """Zero all sliders (keeps your edits) so the next drag starts fresh"""

    bl_idname = "tweenkis.reset_curve_sliders"
    bl_label = "Reset Sliders"
    bl_options = {'REGISTER'}

    @classmethod
    def poll(cls, context):
        return context.scene is not None

    def execute(self, context):
        zero_sliders(context.scene)
        return {'FINISHED'}


_HANDLERS = (
    (bpy.app.handlers.frame_change_post, _on_frame_change),
    (bpy.app.handlers.depsgraph_update_post, _on_depsgraph_update),
    (bpy.app.handlers.undo_post, _on_history),
    (bpy.app.handlers.redo_post, _on_history),
    (bpy.app.handlers.load_post, _on_history),
)


def _slider(prop, **kwargs):
    setattr(
        bpy.types.Scene,
        prop,
        bpy.props.FloatProperty(default=0.0, update=slider_update(lambda c: run_slider(c, prop)), **kwargs),
    )


def register():
    bpy.utils.register_class(TWEENKIS_OT_ResetCurveSliders)
    S = bpy.types.Scene
    S.tweenkis_key_scope = bpy.props.EnumProperty(
        name="Key Scope",
        description="Which keys the curve sliders and Nudge affect",
        items=[
            ('FRAME', "Current Frame", "Keys on the current frame of the selected bones"),
            (
                'SELECTED',
                "Selected Keys",
                "Keys selected in the Graph Editor / Dope Sheet (selected bones only)",
            ),
        ],
        default='FRAME',
    )
    _slider(
        "tweenkis_smooth_factor",
        name="Smooth",
        min=0.0,
        max=1.0,
        description="Pull keys toward the average of their neighbors",
    )
    _slider(
        "tweenkis_blend_factor",
        name="Blend",
        min=-1.0,
        max=1.0,
        description="Blend keys toward the left (−) or right (+) neighbor key",
    )
    _slider(
        "tweenkis_ease_factor",
        name="Ease",
        min=-1.0,
        max=1.0,
        description="Ease in (−) or ease out (+) between the neighbor keys",
    )
    _slider(
        "tweenkis_scale_factor",
        name="Scale",
        min=-1.0,
        max=2.0,
        soft_max=1.0,
        description="Flatten (−) or exaggerate (+) keys relative to the line between neighbors",
    )
    _slider(
        "tweenkis_time_shift",
        name="Time Offset",
        min=-20.0,
        max=20.0,
        soft_min=-5.0,
        soft_max=5.0,
        description="Slide key values earlier (−) or later (+) along their own curve, in frames",
    )
    _slider(
        "tweenkis_noise_amplitude",
        name="Amplitude",
        min=0.0,
        max=2.0,
        soft_max=1.0,
        description="Noise/wave amount",
    )
    S.tweenkis_noise_mode = bpy.props.EnumProperty(
        name="Noise Mode",
        description="Wave (sine) or random Noise",
        items=[('NOISE', 'Noise', 'Repeatable random offsets'), ('WAVE', 'Wave', 'Sine wave pattern')],
        default='NOISE',
        update=_noise_option_update,
    )
    S.tweenkis_noise_frequency = bpy.props.FloatProperty(
        name="Frequency",
        description="Wave frequency (Wave mode); higher = shorter wavelength",
        default=0.5,
        min=0.01,
        max=5.0,
        update=_noise_option_update,
    )
    for handlers, fn in _HANDLERS:
        handlers.append(fn)


def unregister():
    for handlers, fn in _HANDLERS:
        if fn in handlers:
            handlers.remove(fn)
    for p in (
        "tweenkis_key_scope",
        "tweenkis_smooth_factor",
        "tweenkis_blend_factor",
        "tweenkis_ease_factor",
        "tweenkis_scale_factor",
        "tweenkis_time_shift",
        "tweenkis_noise_amplitude",
        "tweenkis_noise_mode",
        "tweenkis_noise_frequency",
    ):
        delattr(bpy.types.Scene, p)
    bpy.utils.unregister_class(TWEENKIS_OT_ResetCurveSliders)
    session.end()
