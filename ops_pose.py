"""
Tweenkis - Pose Utilities
Copy / Paste / Paste Flipped pose, Select Opposite, and a live Blend-to-Default slider.

Mirroring follows Blender's own "Paste X-Flipped Pose" convention for rigs built
symmetrically along X (Rigify, Auto-Rig Pro, most hand-made rigs):
    location  (x, y, z)      -> (-x, y, z)
    quaternion (w, x, y, z)  -> (w, x, -y, -z)
    euler     (x, y, z)      -> (x, -y, -z)
    axis-angle (a, x, y, z)  -> (a, x, -y, -z)
Left/right names are paired with bpy.utils.flip_name (.L/.R, _l/_r, Left/Right…).
"""

import bpy
import numpy as np
from mathutils import Euler, Quaternion, Vector

from . import core, curve_engine
from .utils_math import axis_angle_to_quat, blend_channel, quat_to_axis_angle

_clipboard = {}  # bone name -> channel dict


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────


def read_channels(pbone):
    return {
        'location': pbone.location.copy(),
        'rotation_mode': pbone.rotation_mode,
        'rotation_quaternion': pbone.rotation_quaternion.copy(),
        'rotation_euler': pbone.rotation_euler.copy(),
        'rotation_axis_angle': tuple(pbone.rotation_axis_angle),
        'scale': pbone.scale.copy(),
    }


def _as_quat(ch):
    mode = ch['rotation_mode']
    if mode == 'QUATERNION':
        return Quaternion(ch['rotation_quaternion'])
    if mode == 'AXIS_ANGLE':
        return axis_angle_to_quat(ch['rotation_axis_angle'])
    return Euler(ch['rotation_euler'], mode).to_quaternion()


def write_channels(pbone, ch):
    """Write channels onto a bone, converting rotation if the modes differ."""
    pbone.location = ch['location']
    pbone.scale = ch['scale']
    mode = pbone.rotation_mode
    if mode == ch['rotation_mode']:
        if mode == 'QUATERNION':
            pbone.rotation_quaternion = ch['rotation_quaternion']
        elif mode == 'AXIS_ANGLE':
            pbone.rotation_axis_angle = ch['rotation_axis_angle']
        else:
            pbone.rotation_euler = ch['rotation_euler']
        return
    q = _as_quat(ch)
    if mode == 'QUATERNION':
        pbone.rotation_quaternion = q
    elif mode == 'AXIS_ANGLE':
        pbone.rotation_axis_angle = quat_to_axis_angle(q)
    else:
        pbone.rotation_euler = q.to_euler(mode, pbone.rotation_euler)


def flip_channels(ch):
    """Mirror channel values across the armature's X axis."""
    loc = ch['location']
    q = ch['rotation_quaternion']
    e = ch['rotation_euler']
    a, x, y, z = ch['rotation_axis_angle']
    return {
        'location': Vector((-loc.x, loc.y, loc.z)),
        'rotation_mode': ch['rotation_mode'],
        'rotation_quaternion': Quaternion((q.w, q.x, -q.y, -q.z)),
        'rotation_euler': Euler((e.x, -e.y, -e.z), e.order),
        'rotation_axis_angle': (a, x, -y, -z),
        'scale': ch['scale'].copy(),
    }


def set_bone_selected(armature_obj, name, state):
    pb = armature_obj.pose.bones.get(name)
    if pb is None:
        return
    if 'select' in pb.bl_rna.properties:  # Blender 5.0+
        pb.select = state
    else:  # Blender 4.x
        pb.bone.select = state


def is_bone_selected(armature_obj, name):
    pb = armature_obj.pose.bones.get(name)
    if pb is None:
        return False
    if 'select' in pb.bl_rna.properties:
        return pb.select
    return pb.bone.select


# ─────────────────────────────────────────────────────────────────────────────
# Copy / Paste
# ─────────────────────────────────────────────────────────────────────────────


class TWEENKIS_OT_CopyPose(bpy.types.Operator):
    """Copy the pose of the selected bones"""

    bl_idname = "tweenkis.copy_pose"
    bl_label = "Copy Pose"
    bl_options = {'REGISTER'}

    @classmethod
    def poll(cls, context):
        return core.bones_poll(context)

    def execute(self, context):
        try:
            _clipboard.clear()
            for pb in context.selected_pose_bones_from_active_object:
                _clipboard[pb.name] = read_channels(pb)
            self.report({'INFO'}, f"Tweenkis: Copied pose of {len(_clipboard)} bones")
            return {'FINISHED'}
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis: {e}")
            return {'CANCELLED'}


class TWEENKIS_OT_PastePose(bpy.types.Operator):
    """Paste the copied pose (optionally mirrored left↔right) and key it"""

    bl_idname = "tweenkis.paste_pose"
    bl_label = "Paste Pose"
    bl_options = {'REGISTER', 'UNDO'}

    flipped: bpy.props.BoolProperty(
        name="Flipped", default=False, description="Mirror the pose onto the opposite side"
    )

    @classmethod
    def poll(cls, context):
        return core.pose_poll(context) and bool(_clipboard)

    def execute(self, context):
        try:
            arm = context.active_object
            done = []
            for name, ch in _clipboard.items():
                target = bpy.utils.flip_name(name) if self.flipped else name
                pb = arm.pose.bones.get(target)
                if pb is None:
                    continue
                write_channels(pb, flip_channels(ch) if self.flipped else ch)
                done.append(target)
            if not done:
                self.report({'WARNING'}, "Tweenkis: No matching bones on this armature")
                return {'CANCELLED'}
            core.key_pose(arm, done, context.scene.frame_current)
            kind = "flipped " if self.flipped else ""
            self.report({'INFO'}, f"Tweenkis: Pasted {kind}pose on {len(done)} bones")
            return {'FINISHED'}
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis: {e}")
            return {'CANCELLED'}


class TWEENKIS_OT_SelectOpposite(bpy.types.Operator):
    """Select the mirrored (left↔right) bones of the current selection"""

    bl_idname = "tweenkis.select_opposite"
    bl_label = "Select Opposite"
    bl_options = {'REGISTER', 'UNDO'}

    extend: bpy.props.BoolProperty(
        name="Extend", default=False, description="Keep the current selection and add the opposite bones"
    )

    @classmethod
    def poll(cls, context):
        return core.bones_poll(context)

    def execute(self, context):
        try:
            arm = context.active_object
            current = core.selected_bone_names(context)
            active = context.active_pose_bone.name if context.active_pose_bone else None
            opposite = [bpy.utils.flip_name(n) for n in current]
            opposite = [n for n in opposite if n in arm.pose.bones]
            if not opposite:
                self.report(
                    {'WARNING'}, "Tweenkis: No opposite bones found (names need .L/.R, _l/_r, Left/Right…)"
                )
                return {'CANCELLED'}
            if not self.extend:
                for n in current:
                    set_bone_selected(arm, n, False)
            for n in opposite:
                set_bone_selected(arm, n, True)
            if active:
                flipped_active = bpy.utils.flip_name(active)
                if flipped_active in arm.data.bones:
                    arm.data.bones.active = arm.data.bones[flipped_active]
            self.report({'INFO'}, f"Tweenkis: Selected {len(opposite)} opposite bones")
            return {'FINISHED'}
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis: {e}")
            return {'CANCELLED'}


# ─────────────────────────────────────────────────────────────────────────────
# Blend to Default (live slider)
# ─────────────────────────────────────────────────────────────────────────────

_REST = {
    'location': (0, 0, 0),
    'scale': (1, 1, 1),
    'rotation_euler': (0, 0, 0),
    'rotation_quaternion': (1, 0, 0, 0),
}


def _read_pose(arm, names):
    return {
        (n, prop): np.array(getattr(arm.pose.bones[n], prop), dtype=np.float32)
        for n in names
        for prop in ('location', core.rotation_prop(arm.pose.bones[n]), 'scale')
    }


def blend_to_default_live(context):
    scene, arm = context.scene, context.active_object
    if not core.bones_poll(context):
        curve_engine.zero_sliders(scene)
        return
    names = core.selected_bone_names(context)
    base = curve_engine.session.open(context, "tweenkis_default_blend", tuple(names), _read_pose(arm, names))
    for (name, prop), value in base.items():
        value = tuple(float(v) for v in value)
        # Axis-angle rests at angle 0 around whatever axis it already uses.
        rest = _REST.get(prop) or (0.0, *value[1:])
        setattr(arm.pose.bones[name], prop, blend_channel(prop, value, rest, scene.tweenkis_default_blend))
    core.key_pose(arm, names, scene.frame_current)
    curve_engine.session.written = _read_pose(arm, names)
    core.tag_redraw(context)


_classes = (TWEENKIS_OT_CopyPose, TWEENKIS_OT_PastePose, TWEENKIS_OT_SelectOpposite)


def register():
    for c in _classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.tweenkis_default_blend = bpy.props.FloatProperty(
        name="To Default",
        description="Blend the selected bones toward their rest pose (keys the result)",
        default=0.0,
        min=0.0,
        max=1.0,
        update=curve_engine.slider_update(blend_to_default_live),
    )
    curve_engine.SLIDER_PROPS.add("tweenkis_default_blend")


def unregister():
    for c in reversed(_classes):
        bpy.utils.unregister_class(c)
    curve_engine.SLIDER_PROPS.discard("tweenkis_default_blend")
    del bpy.types.Scene.tweenkis_default_blend
    _clipboard.clear()
