"""
Tweenkis - Shared core
Everything the tools have in common: finding a bone's F-Curves, reading and
writing keys, sampling the rig at other frames, and protecting unkeyed poses.

Two rules the tools rely on:

* **Never step the user's scene.** ``scene.frame_set`` re-evaluates every
  F-Curve and throws away poses that aren't keyed yet. Values at other frames
  are read from the F-Curves, and evaluated transforms come from ``EvalScene``.
* **Match data paths exactly.** ``bone_curves`` parses each path once, so a bone
  called ``location_ctrl`` or ``hand`` / ``hand_ik`` can't be mistaken for
  something else, and the cost is one pass over the action, not one per bone.
"""

import re

import bpy
import numpy as np

KEY_EPS = 0.01  # keys closer than this are the same key (Blender's own threshold)
ROTATION_PROPS = {'QUATERNION': 'rotation_quaternion', 'AXIS_ANGLE': 'rotation_axis_angle'}
PROP_SIZE = {
    'location': 3,
    'scale': 3,
    'rotation_euler': 3,
    'rotation_quaternion': 4,
    'rotation_axis_angle': 4,
}

_BONE_PATH = re.compile(r'pose\.bones\["((?:[^"\\]|\\.)*)"\]\.?(.*)$', re.S)


# ─────────────────────────────────────────────────────────────────────────────
# Context
# ─────────────────────────────────────────────────────────────────────────────


def pose_poll(context):
    obj = context.active_object
    return context.mode == 'POSE' and obj is not None and obj.type == 'ARMATURE'


def selected_bone_names(context):
    """Selected bones of the ACTIVE armature (several rigs can share pose mode)."""
    return [pb.name for pb in (context.selected_pose_bones_from_active_object or [])]


def bones_poll(context):
    return pose_poll(context) and bool(context.selected_pose_bones_from_active_object)


def tag_redraw(context, types=('VIEW_3D', 'GRAPH_EDITOR', 'DOPESHEET_EDITOR')):
    for window in context.window_manager.windows:
        for area in window.screen.areas:
            if area.type in types:
                area.tag_redraw()


def is_playing(context):
    return any(w.screen and w.screen.is_animation_playing for w in context.window_manager.windows)


# ─────────────────────────────────────────────────────────────────────────────
# F-Curve lookup
# ─────────────────────────────────────────────────────────────────────────────


def get_action_fcurves(action, animation_data=None):
    """F-Curves of ``action`` that animate this data-block.

    Blender 4.4+ has layered actions, where each slot owns its curves;
    earlier versions have a flat ``action.fcurves``.
    """
    if not hasattr(action, 'layers'):
        return list(action.fcurves)
    slot = getattr(animation_data, 'action_slot', None)
    if slot is None:
        return []
    curves = []
    for layer in action.layers:
        for strip in layer.strips:
            bag = strip.channelbag(slot)
            if bag:
                curves.extend(bag.fcurves)
    return curves


def object_fcurves(obj):
    ad = obj.animation_data
    return get_action_fcurves(ad.action, ad) if ad and ad.action else []


def bone_curves(armature_obj, bone_names, include_locked=False):
    """``{bone: {(property, index): fcurve}}`` for the given bones.

    ``property`` is the path after the bone ("location", '["ik_fk"]', …).
    Curves locked in the Graph Editor are skipped: the animator protected them.
    """
    wanted = set(bone_names)
    out = {}
    for fc in object_fcurves(armature_obj):
        m = _BONE_PATH.match(fc.data_path)
        if not m:
            continue
        name = bpy.utils.unescape_identifier(m.group(1))
        if name not in wanted or (fc.lock and not include_locked):
            continue
        out.setdefault(name, {})[(m.group(2), fc.array_index)] = fc
    return out


def flat_curves(armature_obj, bone_names):
    """Every editable F-Curve of the given bones, as a list."""
    return [fc for chans in bone_curves(armature_obj, bone_names).values() for fc in chans.values()]


def rotation_prop(pbone):
    return ROTATION_PROPS.get(pbone.rotation_mode, 'rotation_euler')


def transform_channels(pbone, curves):
    """``[(property, {index: fcurve})]`` for the bone's animated transforms.

    Only the rotation property of the bone's current mode counts; leftover
    curves from another rotation mode don't drive the bone.
    """
    out = []
    for prop in ('location', rotation_prop(pbone), 'scale'):
        comps = {i: curves[(prop, i)] for i in range(PROP_SIZE[prop]) if (prop, i) in curves}
        if comps:
            out.append((prop, comps))
    return out


# ─────────────────────────────────────────────────────────────────────────────
# Keys
# ─────────────────────────────────────────────────────────────────────────────


def read_keys(fc, attr='co'):
    """(n, 2) array of ``co`` / ``handle_left`` / ``handle_right``."""
    buf = np.empty(len(fc.keyframe_points) * 2, dtype=np.float32)
    fc.keyframe_points.foreach_get(attr, buf)
    return buf.reshape(-1, 2)


def shift_keys(fc, indices, delta, axis):
    """Move keys and their handles together. axis 0 = time, 1 = value.
    ``delta`` is a number or one per index. Call ``finish_edit`` afterwards."""
    for attr in ('co', 'handle_left', 'handle_right'):
        pts = read_keys(fc, attr)
        pts[indices, axis] += delta
        fc.keyframe_points.foreach_set(attr, pts.ravel())


def key_index_at(fc, frame, tolerance=0.5):
    """Index of the key nearest to ``frame`` within the tolerance, or None."""
    if not len(fc.keyframe_points):
        return None
    dist = np.abs(read_keys(fc)[:, 0] - frame)
    i = int(dist.argmin())
    return i if dist[i] < tolerance else None


def key_frames(fcurves):
    """Sorted unique key times over several curves."""
    times = [read_keys(fc)[:, 0] for fc in fcurves if len(fc.keyframe_points)]
    return np.unique(np.concatenate(times)) if times else np.empty(0, dtype=np.float32)


def neighbour_frames(fcurves, frame):
    """Key times strictly before and after ``frame`` (None where there is none)."""
    times = key_frames(fcurves)
    before, after = times[times < frame - KEY_EPS], times[times > frame + KEY_EPS]
    return (float(before[-1]) if len(before) else None, float(after[0]) if len(after) else None)


def insert_on_curve(fc, frames):
    """Add keys that sit on the curve at ``frames``. Returns how many were new."""
    times = read_keys(fc)[:, 0]
    todo = [(float(f), fc.evaluate(f)) for f in frames if not len(times) or np.abs(times - f).min() > KEY_EPS]
    for f, value in todo:
        fc.keyframe_points.insert(f, value, options={'FAST'})
    return len(todo)


def key_pose(armature_obj, bone_names, frame, channels=None):
    """Key the live pose on channels that are already animated (smart keying).

    ``channels`` optionally limits it to a set of (bone, property).
    Never creates new F-Curves, so the Graph Editor stays clean.
    """
    for name, curves in bone_curves(armature_obj, bone_names).items():
        pbone = armature_obj.pose.bones.get(name)
        if pbone is None:
            continue
        for prop, comps in transform_channels(pbone, curves):
            if channels is not None and (name, prop) not in channels:
                continue
            if len(comps) == PROP_SIZE[prop]:
                pbone.keyframe_insert(prop, frame=frame, group=name)
            else:
                for i in comps:
                    pbone.keyframe_insert(prop, index=i, frame=frame, group=name)


# ─────────────────────────────────────────────────────────────────────────────
# NLA
# ─────────────────────────────────────────────────────────────────────────────


def uses_nla(obj):
    """True when NLA strips contribute, so raw curve values aren't the final pose."""
    ad = obj.animation_data
    return bool(
        ad
        and (ad.use_tweak_mode or (ad.use_nla and any(not t.mute and len(t.strips) for t in ad.nla_tracks)))
    )


def action_frame(obj, scene_frame):
    """Scene frame → the time used by the action's keys (differs inside an NLA strip)."""
    ad = obj.animation_data
    if ad and ad.use_tweak_mode:
        return ad.nla_tweak_strip_time_to_scene(scene_frame, invert=True)
    return float(scene_frame)


def scene_frame(obj, key_frame):
    ad = obj.animation_data
    if ad and ad.use_tweak_mode:
        return ad.nla_tweak_strip_time_to_scene(key_frame)
    return float(key_frame)


# ─────────────────────────────────────────────────────────────────────────────
# Sampling other frames
# ─────────────────────────────────────────────────────────────────────────────


class EvalScene:
    """Evaluate a few objects at any frame without touching the user's scene.

    Links the objects into a temporary scene and steps that one. Blender pulls
    in what they depend on (constraint targets, drivers) and nothing else, so a
    rig is sampled without re-deforming its meshes, the playhead never moves,
    and poses that aren't keyed yet survive.

        with EvalScene(scene, [rig]) as ev:
            ev.goto(12)
            ev.get(rig).pose.bones["hand"].matrix
    """

    _COPY = ('fps', 'fps_base', 'frame_map_old', 'frame_map_new', 'use_simplify', 'simplify_subdivision')

    def __init__(self, scene, objects):
        self.source, self.objects = scene, objects

    def __enter__(self):
        self.scene = bpy.data.scenes.new("Tweenkis_Eval")
        try:
            for attr in self._COPY:
                setattr(self.scene.render, attr, getattr(self.source.render, attr))
            for obj in self.objects:
                self.scene.collection.objects.link(obj)
        except Exception:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_exc):
        bpy.data.scenes.remove(self.scene)
        return False

    def goto(self, frame):
        whole = int(frame // 1)
        self.scene.frame_set(whole, subframe=frame - whole)
        self.depsgraph = self.scene.view_layers[0].depsgraph

    def get(self, obj):
        return obj.evaluated_get(self.depsgraph)


# ─────────────────────────────────────────────────────────────────────────────
# Editing curves without losing unkeyed poses
# ─────────────────────────────────────────────────────────────────────────────


def _unkeyed_channels(armature_obj, frame):
    """[(bone, property, value)] where the live pose differs from its curves."""
    out = []
    names = armature_obj.pose.bones.keys()
    for name, curves in bone_curves(armature_obj, names, include_locked=True).items():
        pbone = armature_obj.pose.bones.get(name)
        if pbone is None:
            continue
        for prop, comps in transform_channels(pbone, curves):
            live = getattr(pbone, prop)
            if any(
                abs(fc.evaluate(frame) - live[i]) > 1e-5 * max(1.0, abs(live[i])) for i, fc in comps.items()
            ):
                out.append((name, prop, tuple(live)))
    return out


class edit_curves:
    """Edit ``fcurves`` directly, then refresh the pose.

    Blender re-evaluates the whole rig after a curve edit, which would drop any
    pose the animator hasn't keyed yet; those are put back afterwards, except
    on the channels being edited.
    """

    def __init__(self, context, armature_obj, fcurves):
        self.context, self.arm, self.fcurves = context, armature_obj, fcurves

    def __enter__(self):
        frame = action_frame(self.arm, self.context.scene.frame_current_final)
        self.unkeyed = [] if uses_nla(self.arm) else _unkeyed_channels(self.arm, frame)
        return self

    def __exit__(self, exc_type, *_exc):
        edited = set()
        for fc in self.fcurves:
            fc.update()  # re-sorts keys, recalculates handles, tags the rig
            m = _BONE_PATH.match(fc.data_path)
            if m:
                edited.add((bpy.utils.unescape_identifier(m.group(1)), m.group(2)))
        self.context.view_layer.update()
        for name, prop, value in self.unkeyed:
            if (name, prop) not in edited:
                setattr(self.arm.pose.bones[name], prop, value)
        tag_redraw(self.context)
        return False


# ─────────────────────────────────────────────────────────────────────────────
# Helper collections (trails, ghosts)
# ─────────────────────────────────────────────────────────────────────────────


def helper_collection(scene, name):
    """The named collection, created if needed and linked into THIS scene."""
    col = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if col not in scene.collection.children_recursive:
        scene.collection.children.link(col)
    return col


def remove_objects(objects):
    """Delete objects together with the meshes / curves only they used."""
    for obj in list(objects):
        data = obj.data
        bpy.data.objects.remove(obj, do_unlink=True)
        if data is not None and data.users == 0:
            pool = bpy.data.curves if isinstance(data, bpy.types.Curve) else bpy.data.meshes
            pool.remove(data)
