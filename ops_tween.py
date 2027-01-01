"""
Tweenkis - Tween and Push/Pull
Each transform channel (location / rotation / scale) of each selected bone is
blended between its OWN neighbour keys, like TweenMachine, so bones with offset
or overlapping keys tween correctly together.
"""

import bpy

from . import core
from .core import get_action_fcurves  # noqa: F401  (public helper, used by tests)
from .utils_math import blend_channel


class PoseReader:
    """Channel values of an armature at any frame.

    Plain actions are read straight from the F-Curves. With NLA strips in play
    the curves aren't the final pose, so those frames are evaluated instead.
    """

    def __init__(self, scene, armature_obj):
        self.arm = armature_obj
        self.eval = core.EvalScene(scene, [armature_obj]) if core.uses_nla(armature_obj) else None
        self.cache = {}

    def __enter__(self):
        if self.eval:
            self.eval.__enter__()
        return self

    def __exit__(self, *exc):
        return self.eval.__exit__(*exc) if self.eval else False

    def read(self, pbone, prop, comps, key_frame):
        live = tuple(getattr(pbone, prop))
        if not self.eval:
            return tuple(comps[i].evaluate(key_frame) if i in comps else v for i, v in enumerate(live))
        if key_frame not in self.cache:
            self.eval.goto(core.scene_frame(self.arm, key_frame))
            self.cache[key_frame] = {
                pb.name: {p: tuple(getattr(pb, p)) for p in core.PROP_SIZE}
                for pb in self.eval.get(self.arm).pose.bones
            }
        return self.cache[key_frame][pbone.name][prop]


def blend_neighbours(context, blend, need_both):
    """Run ``blend(prop, previous, live, next)`` on every channel and key the result.

    With ``need_both`` False a missing neighbour is replaced by the live pose.
    Returns the number of channels changed.
    """
    scene, arm = context.scene, context.active_object
    frame = core.action_frame(arm, scene.frame_current)
    results = []
    with PoseReader(scene, arm) as reader:
        for name, curves in core.bone_curves(arm, core.selected_bone_names(context)).items():
            pbone = arm.pose.bones.get(name)
            if pbone is None:
                continue
            for prop, comps in core.transform_channels(pbone, curves):
                before, after = core.neighbour_frames(comps.values(), frame)
                if (before is None and after is None) or (need_both and None in (before, after)):
                    continue
                live = tuple(getattr(pbone, prop))
                a = live if before is None else reader.read(pbone, prop, comps, before)
                b = live if after is None else reader.read(pbone, prop, comps, after)
                results.append((pbone, prop, blend(prop, a, live, b)))
    for pbone, prop, value in results:
        setattr(pbone, prop, value)
    if results:
        core.key_pose(
            arm,
            {pb.name for pb, _, _ in results},
            scene.frame_current,
            channels={(pb.name, prop) for pb, prop, _ in results},
        )
        core.tag_redraw(context)
    return len(results)


def tween(context, factor, need_both=False):
    return blend_neighbours(context, lambda prop, a, live, b: blend_channel(prop, a, b, factor), need_both)


def push_pull(context, factor):
    """Scale the live pose away from (> 1) or toward (< 1) the neighbours' midpoint."""

    def blend(prop, a, live, b):
        return blend_channel(prop, blend_channel(prop, a, b, 0.5), live, factor)

    return blend_neighbours(context, blend, need_both=True)


def _tween_slider_update(self, context):
    # The result only depends on the neighbour keys, so re-running it while the
    # slider is dragged converges on one key at the final factor.
    try:
        if core.bones_poll(context):
            tween(context, self.tweenkis_preview_factor / 100.0, need_both=True)
    except Exception as e:
        print(f"Tweenkis Tween slider: {e}")


class TWEENKIS_OT_ApplyTween(bpy.types.Operator):
    """Blend the selected bones between their previous (0%) and next (100%) keys, and key the result"""

    bl_idname = "tweenkis.apply_tween"
    bl_label = "Apply Tween"
    bl_options = {'REGISTER', 'UNDO'}

    factor: bpy.props.FloatProperty(
        name="Tween",
        description="Below 0% anticipates, above 100% overshoots",
        default=50.0,
        min=-100.0,
        max=200.0,
        subtype='PERCENTAGE',
    )

    @classmethod
    def poll(cls, context):
        return core.bones_poll(context)

    def execute(self, context):
        try:
            if not tween(context, self.factor / 100.0):
                self.report({'WARNING'}, "Tweenkis: No keys around this frame to tween between")
                return {'CANCELLED'}
            self.report({'INFO'}, f"Tweenkis: Applied {self.factor:.0f}% tween")
            return {'FINISHED'}
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis: {e}")
            return {'CANCELLED'}


class TWEENKIS_OT_PushPull(bpy.types.Operator):
    """Exaggerate (> 1) or flatten (< 1) the current pose relative to its neighbour keys"""

    bl_idname = "tweenkis.push_pull"
    bl_label = "Push/Pull"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return core.bones_poll(context)

    def execute(self, context):
        try:
            factor = context.scene.tweenkis_push_pull
            if not push_pull(context, factor):
                self.report({'WARNING'}, "Tweenkis: Push/Pull needs keys before and after this frame")
                return {'CANCELLED'}
            self.report({'INFO'}, f"Tweenkis: Push/Pull {factor:.2f}x")
            return {'FINISHED'}
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis: {e}")
            return {'CANCELLED'}


_classes = (TWEENKIS_OT_ApplyTween, TWEENKIS_OT_PushPull)


def register():
    for c in _classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.tweenkis_preview_factor = bpy.props.FloatProperty(
        name="Tween",
        description=(
            "Drag to blend between the previous (0%) and next (100%) keys; the result is keyed. "
            "Type a value below 0 or above 100 to anticipate or overshoot"
        ),
        default=50.0,
        min=-100.0,
        max=200.0,
        soft_min=0.0,
        soft_max=100.0,
        subtype='PERCENTAGE',
        update=_tween_slider_update,
    )
    bpy.types.Scene.tweenkis_push_pull = bpy.props.FloatProperty(
        name="Push/Pull",
        description="Above 1 exaggerates the pose, below 1 flattens it",
        default=1.2,
        min=0.0,
        max=3.0,
        soft_min=0.1,
        soft_max=2.0,
    )


def unregister():
    del bpy.types.Scene.tweenkis_push_pull
    del bpy.types.Scene.tweenkis_preview_factor
    for c in reversed(_classes):
        bpy.utils.unregister_class(c)
