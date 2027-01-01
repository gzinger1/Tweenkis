"""
Tweenkis - Timing Utilities
Nudge keys, insert/remove an inbetween frame, select keys left/right of the
playhead, and share key timing from the active bone.

All tools act on the F-Curves of the SELECTED bones only.
"""

import bpy
import numpy as np

from . import core
from .curve_engine import collect_targets


def _reorders(times, moved, delta):
    """True if shifting the ``moved`` keys would land on or pass one that stays."""
    gaps = np.diff(times)
    new_gaps = np.diff(times + np.where(moved, delta, 0))
    return bool(((new_gaps < gaps) & (new_gaps < 0.5)).any())


class TWEENKIS_OT_NudgeKeys(bpy.types.Operator):
    """Move keys one frame earlier or later (current-frame keys, or selected keys in Selected scope)"""

    bl_idname = "tweenkis.nudge_keys"
    bl_label = "Nudge Keys"
    bl_options = {'REGISTER', 'UNDO'}

    delta: bpy.props.IntProperty(name="Frames", default=1)

    @classmethod
    def poll(cls, context):
        return core.bones_poll(context)

    def execute(self, context):
        try:
            scene = context.scene
            arm = context.active_object
            targets = collect_targets(scene, arm, core.selected_bone_names(context))
            if not targets:
                self.report({'WARNING'}, "Tweenkis: No keys to nudge")
                return {'CANCELLED'}

            # Check every curve first so we never half-apply a nudge.
            for fc, idx in targets:
                times = core.read_keys(fc)[:, 0]
                moved = np.isin(np.arange(len(times)), idx)
                if _reorders(times, moved, self.delta):
                    self.report({'WARNING'}, "Tweenkis: Nudge blocked — another key is in the way")
                    return {'CANCELLED'}

            with core.edit_curves(context, arm, [fc for fc, _ in targets]):
                for fc, idx in targets:
                    core.shift_keys(fc, idx, self.delta, axis=0)
            if scene.tweenkis_key_scope == 'FRAME':
                scene.frame_set(scene.frame_current + self.delta)  # stay on the key we moved
            n = sum(len(i) for _, i in targets)
            self.report({'INFO'}, f"Tweenkis: Nudged {n} keys {self.delta:+d}")
            return {'FINISHED'}
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis: {e}")
            return {'CANCELLED'}


class TWEENKIS_OT_Inbetween(bpy.types.Operator):
    """Add or remove one frame of time after the playhead (shifts every later key)"""

    bl_idname = "tweenkis.inbetween"
    bl_label = "Add/Remove Inbetween"
    bl_options = {'REGISTER', 'UNDO'}

    delta: bpy.props.IntProperty(
        name="Frames", default=1, description="+1 adds a frame of time, −1 removes one"
    )

    @classmethod
    def poll(cls, context):
        return core.bones_poll(context)

    def execute(self, context):
        try:
            arm = context.active_object
            cur = core.action_frame(arm, context.scene.frame_current)
            curves = [
                (fc, core.read_keys(fc)[:, 0])
                for fc in core.flat_curves(arm, core.selected_bone_names(context))
            ]
            if not curves:
                self.report({'WARNING'}, "Tweenkis: Selected bones have no animation")
                return {'CANCELLED'}
            if any(_reorders(times, times > cur + core.KEY_EPS, self.delta) for _, times in curves):
                self.report({'WARNING'}, "Tweenkis: No free frame to remove right after the playhead")
                return {'CANCELLED'}

            n = 0
            with core.edit_curves(context, arm, [fc for fc, _ in curves]):
                for fc, times in curves:
                    idx = np.flatnonzero(times > cur + core.KEY_EPS)
                    if len(idx):
                        core.shift_keys(fc, idx, self.delta, axis=0)
                        n += len(idx)
            verb = "Added" if self.delta > 0 else "Removed"
            self.report({'INFO'}, f"Tweenkis: {verb} {abs(self.delta)} frame (shifted {n} keys)")
            return {'FINISHED'}
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis: {e}")
            return {'CANCELLED'}


class TWEENKIS_OT_SelectKeysSide(bpy.types.Operator):
    """Select every key left or right of the playhead and switch to Selected-keys scope"""

    bl_idname = "tweenkis.select_keys_side"
    bl_label = "Select Keys Left/Right"
    bl_options = {'REGISTER', 'UNDO'}

    side: bpy.props.EnumProperty(items=[('LEFT', "Left", ""), ('RIGHT', "Right", "")], default='RIGHT')

    @classmethod
    def poll(cls, context):
        return core.bones_poll(context)

    def execute(self, context):
        try:
            arm = context.active_object
            cur = core.action_frame(arm, context.scene.frame_current)
            n = 0
            for fc in core.flat_curves(arm, core.selected_bone_names(context)):
                times = core.read_keys(fc)[:, 0]
                sel = times < cur - core.KEY_EPS if self.side == 'LEFT' else times > cur + core.KEY_EPS
                for attr in ('select_control_point', 'select_left_handle', 'select_right_handle'):
                    fc.keyframe_points.foreach_set(attr, sel)
                n += int(sel.sum())
            context.scene.tweenkis_key_scope = 'SELECTED'
            core.tag_redraw(context)
            self.report({'INFO'}, f"Tweenkis: Selected {n} keys {self.side.lower()} of the playhead")
            return {'FINISHED'}
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis: {e}")
            return {'CANCELLED'}


class TWEENKIS_OT_ShareKeyTiming(bpy.types.Operator):
    """Key the other selected bones on every frame the active bone has a key (motion is preserved)"""

    bl_idname = "tweenkis.share_key_timing"
    bl_label = "Share Key Timing"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return (
            core.bones_poll(context)
            and context.active_pose_bone
            and len(context.selected_pose_bones_from_active_object) > 1
        )

    def execute(self, context):
        try:
            arm = context.active_object
            src = context.active_pose_bone.name
            frames = core.key_frames(core.bone_curves(arm, [src], include_locked=True).get(src, {}).values())
            if not len(frames):
                self.report({'WARNING'}, f"Tweenkis: Active bone '{src}' has no keys")
                return {'CANCELLED'}

            curves = core.flat_curves(arm, [n for n in core.selected_bone_names(context) if n != src])
            added = 0
            with core.edit_curves(context, arm, curves):
                for fc in curves:
                    added += core.insert_on_curve(fc, frames)
            self.report({'INFO'}, f"Tweenkis: Added {added} keys to match '{src}' timing")
            return {'FINISHED'}
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis: {e}")
            return {'CANCELLED'}


_classes = (
    TWEENKIS_OT_NudgeKeys,
    TWEENKIS_OT_Inbetween,
    TWEENKIS_OT_SelectKeysSide,
    TWEENKIS_OT_ShareKeyTiming,
)


def register():
    for c in _classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(_classes):
        bpy.utils.unregister_class(c)
