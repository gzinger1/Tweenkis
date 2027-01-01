"""
Tweenkis - Smart Offset
Pose a bone, click Apply, and the change ripples to the keys around the current
frame with a smooth falloff. Only existing keys are touched, plus one key on the
current frame for the channels that changed.

What counts as "the change"?
----------------------------
The live pose minus the *reference*: the curves as they were when the playhead
arrived on this frame. That works with Auto Keying on, where the edit is already
in the curves by the time Apply is clicked. Without a matching reference (other
rig, other frame, file just opened) the current curves are used, which still
catches every pose that isn't keyed yet.

References are stored under a serial number kept in the scene, so undoing an
Apply also brings back the reference that belongs to it.
"""

import bpy
import numpy as np
from mathutils import Quaternion

from . import core
from .utils_math import axis_angle_to_quat, cosine_falloff, quat_to_axis_angle, unclamped_slerp

_references = {}  # serial -> {"rig", "frame", "values": {(bone, prop, index): value}}
_KEEP = 32


def capture_reference(context):
    """Remember the active rig's curve values at the current frame."""
    scene, arm = context.scene, context.active_object
    if not core.pose_poll(context):
        return
    frame = core.action_frame(arm, scene.frame_current)
    _references[scene.tweenkis_offset_serial] = {
        "rig": arm.name,
        "frame": scene.frame_current,
        "values": {
            (bone, prop, i): fc.evaluate(frame)
            for bone, curves in core.bone_curves(arm, arm.pose.bones.keys()).items()
            for (prop, i), fc in curves.items()
        },
    }
    for old in sorted(_references)[:-_KEEP]:
        del _references[old]


def _reference_values(scene, arm):
    ref = _references.get(scene.tweenkis_offset_serial)
    if ref and ref["rig"] == arm.name and ref["frame"] == scene.frame_current:
        return ref["values"]
    return {}


def _as_quat(prop, value):
    return axis_angle_to_quat(value) if prop == 'rotation_axis_angle' else Quaternion(value).normalized()


def _ripple_rotation(prop, comps, before, live, frame, reach):
    """Quaternion channels: turn each key by the same local rotation, weighted."""
    change = _as_quat(prop, before).inverted() @ _as_quat(prop, live)
    times = core.key_frames(comps.values())
    edits = []
    for f in times[np.abs(times - frame) < reach]:
        if abs(f - frame) < core.KEY_EPS:
            continue
        value = [comps[i].evaluate(f) if i in comps else live[i] for i in range(4)]
        q = _as_quat(prop, value) @ unclamped_slerp(
            Quaternion(), change, cosine_falloff(abs(f - frame) / reach)
        )
        edits.append((f, q if prop == 'rotation_quaternion' else quat_to_axis_angle(q)))
    for f, value in edits:  # write only after every key was read
        for i, fc in comps.items():
            k = core.key_index_at(fc, f, core.KEY_EPS)
            if k is not None:
                core.shift_keys(fc, [k], value[i] - core.read_keys(fc)[k, 1], axis=1)


def _ripple_values(comps, before, live, frame, reach):
    """Location, scale and Euler channels: add the weighted difference per axis."""
    for i, fc in comps.items():
        times = core.read_keys(fc)[:, 0]
        dist = np.abs(times - frame)
        idx = np.flatnonzero((dist < reach) & (dist > core.KEY_EPS))
        if len(idx) and live[i] != before[i]:
            weights = np.array([cosine_falloff(d / reach) for d in dist[idx]])
            core.shift_keys(fc, idx, (live[i] - before[i]) * weights, axis=1)


def apply_offset(context):
    """Ripple the pose change. Returns the number of channels that changed."""
    scene, arm = context.scene, context.active_object
    frame = core.action_frame(arm, scene.frame_current)
    reach = scene.tweenkis_offset_range
    reference = _reference_values(scene, arm)

    changed = []
    for bone, curves in core.bone_curves(arm, core.selected_bone_names(context)).items():
        pbone = arm.pose.bones.get(bone)
        if pbone is None:
            continue
        for prop, comps in core.transform_channels(pbone, curves):
            live = tuple(getattr(pbone, prop))
            before = list(live)
            for i, fc in comps.items():
                before[i] = reference.get((bone, prop, i), fc.evaluate(frame))
            if max(abs(a - b) for a, b in zip(live, before)) > 1e-5:
                changed.append((prop, comps, before, live))
    if not changed:
        return 0

    with core.edit_curves(context, arm, [fc for _, comps, _, _ in changed for fc in comps.values()]):
        for prop, comps, before, live in changed:
            if prop in {'rotation_quaternion', 'rotation_axis_angle'}:
                _ripple_rotation(prop, comps, before, live, frame, reach)
            else:
                _ripple_values(comps, before, live, frame, reach)
            for i, fc in comps.items():
                fc.keyframe_points.insert(frame, live[i])
    scene.tweenkis_offset_serial += 1
    capture_reference(context)
    return len(changed)


class TWEENKIS_OT_SmartOffset(bpy.types.Operator):
    """Spread the pose change you just made to the keys around the current frame, with a smooth falloff"""

    bl_idname = "tweenkis.smart_offset"
    bl_label = "Smart Offset"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return core.bones_poll(context) and context.scene.tweenkis_smart_offset_active

    def execute(self, context):
        try:
            n = apply_offset(context)
            if not n:
                self.report({'INFO'}, "Tweenkis: Pose the selected bones on this frame first, then Apply")
                return {'CANCELLED'}
            self.report(
                {'INFO'},
                f"Tweenkis: Offset {n} channels within ±{context.scene.tweenkis_offset_range} frames",
            )
            return {'FINISHED'}
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis: {e}")
            return {'CANCELLED'}


def _active_update(self, context):
    _references.clear()
    if self.tweenkis_smart_offset_active:
        capture_reference(context)


@bpy.app.handlers.persistent
def _on_frame_settled(scene, *_args):
    """The playhead arrived on a frame: that's the new reference."""
    context = bpy.context
    if scene == context.scene and scene.tweenkis_smart_offset_active and not core.is_playing(context):
        capture_reference(context)


@bpy.app.handlers.persistent
def _on_load(*_args):
    _references.clear()


_HANDLERS = (
    (bpy.app.handlers.frame_change_post, _on_frame_settled),
    (bpy.app.handlers.animation_playback_post, _on_frame_settled),
    (bpy.app.handlers.load_post, _on_load),
)


def register():
    bpy.utils.register_class(TWEENKIS_OT_SmartOffset)
    S = bpy.types.Scene
    S.tweenkis_smart_offset_active = bpy.props.BoolProperty(
        name="Smart Offset",
        default=False,
        update=_active_update,
        description="Track pose changes on the current frame so they can be spread to the keys around it",
    )
    S.tweenkis_offset_range = bpy.props.IntProperty(
        name="Offset Range",
        default=10,
        min=1,
        max=50,
        description="How many frames before and after the current one the change fades out over",
    )
    S.tweenkis_offset_serial = bpy.props.IntProperty(options={'HIDDEN'})
    for handlers, fn in _HANDLERS:
        handlers.append(fn)


def unregister():
    for handlers, fn in _HANDLERS:
        if fn in handlers:
            handlers.remove(fn)
    for p in ("tweenkis_offset_serial", "tweenkis_offset_range", "tweenkis_smart_offset_active"):
        delattr(bpy.types.Scene, p)
    bpy.utils.unregister_class(TWEENKIS_OT_SmartOffset)
    _references.clear()
