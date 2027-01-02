"""
Tweenkis - Smart Trail Module
Maya-style motion trail for the active bone: a hairline path plus one dot per
frame. Dot spacing shows timing; dots are colored by speed (slow / even / fast)
and the bone's keyframes are drawn as bigger yellow dots.

Trails are plain objects in the ``_Tweenkis_Helpers`` collection. The line object
remembers which rig / bone / frame window it shows, and the dots are its
children, so a trail is always found through those links, never by its name.
See ``refresh_all_trails`` and the auto-refresh handler in ops_trail_edit.py.
"""

import bmesh
import bpy
from mathutils import Matrix

from . import core

HELPER_COLLECTION = "_Tweenkis_Helpers"
TRAIL_PREFIX = "Trail_"

# bucket -> (rgb, scale multiplier)
BUCKETS = {
    "slow": ((0.25, 0.55, 1.00), 1.0),
    "even": ((0.80, 0.95, 1.00), 1.0),
    "fast": ((1.00, 0.50, 0.15), 1.0),
    "key": ((1.00, 0.85, 0.10), 1.8),
}
LINE_COLOR = (0.2, 0.8, 1.0)
LINE_WIDTH = 0.25  # relative to the dot size; a line without any width draws black


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def trail_name_for(armature_obj, bone_name):
    return f"{TRAIL_PREFIX}{armature_obj.name}_{bone_name}"


def _material(name, rgb):
    """Emission material that also reads correctly in Solid mode."""
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        emit = nt.nodes.new('ShaderNodeEmission')
        emit.inputs['Strength'].default_value = 2.0
        out = nt.nodes.new('ShaderNodeOutputMaterial')
        nt.links.new(emit.outputs['Emission'], out.inputs['Surface'])
    for node in mat.node_tree.nodes:
        if node.type == 'EMISSION':
            node.inputs['Color'].default_value = (*rgb, 1.0)
    mat.diffuse_color = (*rgb, 1.0)  # Solid / Workbench
    return mat


def bone_key_frames(armature_obj, bone_name):
    """Sorted unique scene frames where the bone has a key on any channel."""
    curves = core.bone_curves(armature_obj, [bone_name], include_locked=True).get(bone_name, {})
    return [core.scene_frame(armature_obj, float(f)) for f in core.key_frames(curves.values())]


def trail_frames(scene, center, frame_range):
    start = max(scene.frame_start, center - frame_range)
    end = min(scene.frame_end, center + frame_range)
    return list(range(int(start), int(end) + 1))


def head_jacobian(eval_rig, pbone):
    """3x3 map from a change in pbone.location to a change of its world head.

    The head is linear in ``location`` while the parent chain is fixed, so
    Δworld = J · Δlocation. Blender's own local → pose conversion accounts for
    the bone options (Local Location, Inherit Rotation / Scale); whatever the
    constraints do on top is the remaining transform.
    """

    def to_pose(basis):
        return eval_rig.convert_space(pose_bone=pbone, matrix=basis, from_space='LOCAL', to_space='POSE')

    unconstrained = to_pose(pbone.matrix_basis)
    origin = to_pose(Matrix()).translation
    columns = [
        to_pose(Matrix.Translation(axis)).translation - origin for axis in ((1, 0, 0), (0, 1, 0), (0, 0, 1))
    ]
    constraints = pbone.matrix @ unconstrained.inverted_safe()
    return (eval_rig.matrix_world @ constraints).to_3x3() @ Matrix(columns).transposed()


def sample_bone(scene, armature_obj, bone_name, frames, with_jacobian=False):
    """World-space head position (and optional Jacobian) of a bone per frame."""
    positions, jacobians = [], []
    with core.EvalScene(scene, [armature_obj]) as ev:
        for f in frames:
            ev.goto(f)
            rig = ev.get(armature_obj)
            pbone = rig.pose.bones[bone_name]
            positions.append((rig.matrix_world @ pbone.matrix).translation.copy())
            if with_jacobian:
                jacobians.append(head_jacobian(rig, pbone))
    return positions, jacobians


def classify(positions, frames, key_frames, use_velocity=True):
    """Split frame indices into buckets: key / slow / even / fast."""
    keys = set(key_frames)
    n = len(positions)
    speeds = []
    for i in range(n):
        a = positions[max(i - 1, 0)]
        b = positions[min(i + 1, n - 1)]
        span = min(i + 1, n - 1) - max(i - 1, 0)
        speeds.append((b - a).length / span if span else 0.0)
    lo, hi = (min(speeds), max(speeds)) if speeds else (0.0, 0.0)
    # Near-constant speed (or no motion) → no coloring, so we don't invent
    # slow/fast where there is none. Otherwise split the speed range in thirds.
    flat = hi <= 1e-6 or (hi - lo) / hi < 0.2
    slow_max = lo + (hi - lo) / 3.0
    fast_min = lo + 2.0 * (hi - lo) / 3.0

    out = {b: [] for b in BUCKETS}
    for i, f in enumerate(frames):
        if any(abs(f - k) < 0.5 for k in keys):
            out["key"].append(i)
        elif not use_velocity or flat:
            out["even"].append(i)
        elif speeds[i] < slow_max:
            out["slow"].append(i)
        elif speeds[i] > fast_min:
            out["fast"].append(i)
        else:
            out["even"].append(i)
    return out


# ---------------------------------------------------------------------------
# Build / update
# ---------------------------------------------------------------------------


def _helper_object(name, data, col, parent=None):
    obj = bpy.data.objects.new(name, data)
    obj.parent = parent
    obj.hide_select = True
    obj.hide_render = True
    obj.show_in_front = True
    col.objects.link(obj)
    return obj


def _new_line(trail_name, col):
    cu = bpy.data.curves.new(trail_name + "_curve", type='CURVE')
    cu.dimensions = '3D'
    cu.resolution_u = 1
    cu.bevel_resolution = 0
    cu.materials.append(_material("Tweenkis_Trail_Material", LINE_COLOR))
    return _helper_object(trail_name, cu, col)


def _set_line(line, positions):
    splines = line.data.splines
    splines.clear()
    sp = splines.new('POLY')
    sp.points.add(len(positions) - 1)
    sp.points.foreach_set('co', [c for p in positions for c in (*p, 1.0)])


def _new_cloud(line, bucket, col):
    """One vertex cloud per bucket; a shared colored sphere is instanced on it."""
    rgb, mult = BUCKETS[bucket]
    name = f"{line.name}_dots_{bucket}"
    cloud = _helper_object(name, bpy.data.meshes.new(name), col, parent=line)
    cloud["tweenkis_bucket"] = bucket
    cloud.instance_type = 'VERTS'
    cloud.show_instancer_for_viewport = False
    cloud.show_instancer_for_render = False

    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
    sphere = bpy.data.meshes.new(f"{line.name}_dot_{bucket}")
    bm.to_mesh(sphere)
    bm.free()
    sphere.materials.append(_material(f"Tweenkis_Trail_{bucket}", rgb))
    dot = _helper_object(sphere.name, sphere, col, parent=cloud)
    dot["tweenkis_dot_mult"] = mult
    dot.color = (*rgb, 1.0)
    return cloud


def _set_cloud(cloud, points, dot_size):
    me = cloud.data
    me.clear_geometry()
    if points:
        me.from_pydata([tuple(p) for p in points], [], [])
    me.update()
    for dot in cloud.children:
        dot.scale = (dot_size * dot["tweenkis_dot_mult"],) * 3
        # Blender also draws the template itself, at the world origin. Hiding it
        # like this (unlike hide_viewport) keeps its instances visible.
        try:
            dot.hide_set(True)
        except RuntimeError:
            pass  # the helper collection is excluded from this view layer


def find_trail(armature_obj, bone_name):
    """The line object of this bone's trail, or None."""
    for line, arm, bone in iter_trails():
        if arm == armature_obj and bone == bone_name:
            return line
    return None


def apply_trail_geometry(scene, armature_obj, bone_name, frames, positions, center, frame_range):
    """Create or update (in place) the trail objects for one bone."""
    col = core.helper_collection(scene, HELPER_COLLECTION)
    line = find_trail(armature_obj, bone_name) or _new_line(trail_name_for(armature_obj, bone_name), col)
    line["tweenkis_rig"] = armature_obj
    line["tweenkis_bone"] = bone_name
    line["tweenkis_center"] = int(center)
    line["tweenkis_range"] = int(frame_range)
    line.data.bevel_depth = scene.tweenkis_trail_dot_size * LINE_WIDTH
    _set_line(line, positions)
    buckets = classify(
        positions, frames, bone_key_frames(armature_obj, bone_name), scene.tweenkis_trail_velocity
    )
    clouds = {c.get("tweenkis_bucket"): c for c in line.children}
    for bucket, idx in buckets.items():
        cloud = clouds.get(bucket) or _new_cloud(line, bucket, col)
        _set_cloud(cloud, [positions[i] for i in idx], scene.tweenkis_trail_dot_size)
    return line


def build_trail(scene, armature_obj, bone_name, center=None, frame_range=None):
    center = scene.frame_current if center is None else center
    frame_range = scene.tweenkis_trail_range if frame_range is None else frame_range
    frames = trail_frames(scene, center, frame_range)
    if len(frames) < 2:
        return None
    positions, _ = sample_bone(scene, armature_obj, bone_name, frames)
    return apply_trail_geometry(scene, armature_obj, bone_name, frames, positions, center, frame_range)


def iter_trails():
    """Yield (line_obj, armature_obj, bone_name) for every live trail."""
    col = bpy.data.collections.get(HELPER_COLLECTION)
    for obj in list(col.objects) if col else ():
        arm = obj.get("tweenkis_rig")
        if arm is not None and arm.type == 'ARMATURE' and obj.get("tweenkis_bone") in arm.pose.bones:
            yield obj, arm, obj["tweenkis_bone"]


def refresh_all_trails(scene, recenter=False):
    """Re-sample every trail in place. ``recenter`` moves the window to the playhead."""
    n = 0
    for line, arm, bone in list(iter_trails()):
        if arm.name not in scene.objects:
            continue
        center = scene.frame_current if recenter else line["tweenkis_center"]
        build_trail(scene, arm, bone, center, line["tweenkis_range"])
        n += 1
    return n


def remove_trail(line):
    core.remove_objects([*line.children_recursive, line])


def set_trails_hidden(hidden):
    for line, _, _ in iter_trails():
        for obj in (line, *line.children_recursive):
            obj.hide_viewport = hidden


def _dot_size_update(self, _context):
    """Live slider: rescale the dots of every trail."""
    for line, _, _ in iter_trails():
        line.data.bevel_depth = self.tweenkis_trail_dot_size * LINE_WIDTH
        for cloud in line.children:
            for dot in cloud.children:
                dot.scale = (self.tweenkis_trail_dot_size * dot["tweenkis_dot_mult"],) * 3


def _range_update(self, _context):
    for line, _, _ in iter_trails():
        line["tweenkis_range"] = self.tweenkis_trail_range
    _request_refresh(self, _context)


def _request_refresh(_self, _context):
    from . import ops_trail_edit

    ops_trail_edit.request_refresh()


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------


class TWEENKIS_OT_SmartTrail(bpy.types.Operator):
    """Toggle Smart Trail motion path for the active bone"""

    bl_idname = "tweenkis.smart_trail"
    bl_label = "Smart Trail"
    bl_description = "Show or hide a motion trail for the active bone"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return core.pose_poll(context) and context.active_pose_bone is not None

    def execute(self, context):
        try:
            scene = context.scene
            arm = context.active_object
            bone = context.active_pose_bone
            line = find_trail(arm, bone.name)
            if line:
                remove_trail(line)
                self.report({'INFO'}, "Tweenkis: Smart Trail removed")
                return {'FINISHED'}

            line = build_trail(scene, arm, bone.name)
            if line is None:
                self.report({'WARNING'}, "Tweenkis: Not enough frames to build a trail")
                return {'CANCELLED'}
            self.report(
                {'INFO'}, f"Tweenkis: Smart Trail created ({len(line.data.splines[0].points)} frames)"
            )
            return {'FINISHED'}
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis Smart Trail: {e}")
            return {'CANCELLED'}


class TWEENKIS_OT_RefreshTrails(bpy.types.Operator):
    """Re-sample every Smart Trail around the current frame"""

    bl_idname = "tweenkis.refresh_trails"
    bl_label = "Refresh Trails"
    bl_options = {'REGISTER'}

    def execute(self, context):
        try:
            n = refresh_all_trails(context.scene, recenter=True)
            self.report({'INFO'}, f"Tweenkis: Refreshed {n} trail(s)")
            return {'FINISHED'}
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis: {e}")
            return {'CANCELLED'}


class TWEENKIS_OT_ClearAllTrails(bpy.types.Operator):
    """Remove all Smart Trail objects from the scene"""

    bl_idname = "tweenkis.clear_all_trails"
    bl_label = "Clear All Trails"
    bl_description = "Remove all Smart Trail visualizations"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        try:
            col = bpy.data.collections.get(HELPER_COLLECTION)
            count = len(list(iter_trails()))
            if col:
                # Includes leftovers of trails whose rig or bone is gone
                core.remove_objects(o for o in col.objects if o.name.startswith(TRAIL_PREFIX))
                if not col.objects:
                    bpy.data.collections.remove(col)
            msg = f"Tweenkis: Cleared {count} Smart Trails" if count else "Tweenkis: No Smart Trails to clear"
            self.report({'INFO'}, msg)
            return {'FINISHED'}
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis: {e}")
            return {'CANCELLED'}


# ---------------------------------------------------------------------------
# Register / Unregister
# ---------------------------------------------------------------------------

_classes = (TWEENKIS_OT_SmartTrail, TWEENKIS_OT_RefreshTrails, TWEENKIS_OT_ClearAllTrails)


def register():
    for c in _classes:
        bpy.utils.register_class(c)
    S = bpy.types.Scene
    S.tweenkis_trail_range = bpy.props.IntProperty(
        name="Trail Range",
        default=20,
        min=5,
        max=100,
        description="Frames to show on each side of the playhead",
        update=_range_update,
    )
    S.tweenkis_trail_dot_size = bpy.props.FloatProperty(
        name="Dot Size",
        default=0.03,
        min=0.002,
        max=0.3,
        soft_max=0.1,
        description="Size of the per-frame dots — drag to adjust live",
        update=_dot_size_update,
    )
    S.tweenkis_trail_velocity = bpy.props.BoolProperty(
        name="Speed Colors",
        default=True,
        description="Color dots by speed: blue = slow, white = even, orange = fast. Keys are yellow",
        update=_request_refresh,
    )
    S.tweenkis_trail_auto_refresh = bpy.props.BoolProperty(
        name="Auto Refresh",
        default=True,
        description="Re-sample trails shortly after the animation changes (skipped during playback)",
    )


def unregister():
    for c in reversed(_classes):
        bpy.utils.unregister_class(c)
    for p in (
        "tweenkis_trail_range",
        "tweenkis_trail_dot_size",
        "tweenkis_trail_velocity",
        "tweenkis_trail_auto_refresh",
    ):
        if hasattr(bpy.types.Scene, p):
            delattr(bpy.types.Scene, p)
