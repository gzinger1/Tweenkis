"""
Tweenkis - Smart Trail Module
Real-time motion path visualizer using a simple Curve object.

Geometry Nodes approach was removed — it relied on node types that don't exist
(GeometryNodeCurveSpline) and was too fragile across Blender versions.
Replaced with a direct NURBS/Poly curve that is lightweight and always works.
"""

import bpy
import bmesh
from mathutils import Vector

HELPER_COLLECTION = "_Tweenkis_Helpers"
TRAIL_MATERIAL_NAME = "Tweenkis_Trail_Material"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ensure_helper_collection():
    """Create or return the helper collection."""
    col = bpy.data.collections.get(HELPER_COLLECTION)
    if col is None:
        col = bpy.data.collections.new(HELPER_COLLECTION)
        bpy.context.scene.collection.children.link(col)
    return col


def _get_trail_material():
    """Return (or create) the cyan emission trail material."""
    mat = bpy.data.materials.get(TRAIL_MATERIAL_NAME)
    if mat is None:
        mat = bpy.data.materials.new(TRAIL_MATERIAL_NAME)
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()
        emit = nodes.new('ShaderNodeEmission')
        emit.inputs['Color'].default_value = (0.2, 0.8, 1.0, 1.0)   # Cyan
        emit.inputs['Strength'].default_value = 2.0
        out = nodes.new('ShaderNodeOutputMaterial')
        links.new(emit.outputs['Emission'], out.inputs['Surface'])
    return mat


def _sample_bone_positions(scene, armature_obj, active_bone, frame_range):
    """
    Walk through the frame range and record the world-space head position
    of the bone at every other frame. Returns a list of Vector.
    """
    current_frame = scene.frame_current
    positions = []

    try:
        start = max(scene.frame_start, current_frame - frame_range)
        end   = min(scene.frame_end,   current_frame + frame_range)

        # Sample EVERY frame so each dot = one frame; the gap between dots then
        # encodes speed/easing (close dots = slow, far dots = fast), Maya-style.
        for f in range(int(start), int(end) + 1):
            scene.frame_set(f)
            world_pos = (armature_obj.matrix_world @ active_bone.matrix).translation
            positions.append(world_pos.copy())

    finally:
        scene.frame_set(current_frame)

    return positions


def _build_trail_line(trail_name, positions, mat):
    """Create a thin POLY-curve line through the sampled positions (the path)."""
    curve_data = bpy.data.curves.new(trail_name + "_curve", type='CURVE')
    curve_data.dimensions   = '3D'
    curve_data.resolution_u = 1
    curve_data.bevel_depth   = 0.0   # hairline — the dots carry the timing read
    curve_data.bevel_resolution = 0

    spline = curve_data.splines.new('POLY')
    spline.points.add(len(positions) - 1)    # already has 1 point
    for i, pos in enumerate(positions):
        spline.points[i].co = (*pos, 1.0)    # POLY points are (x, y, z, w)

    trail_obj = bpy.data.objects.new(trail_name, curve_data)
    trail_obj.data.materials.append(mat)
    trail_obj.display_type  = 'TEXTURED'
    trail_obj.hide_select   = True
    trail_obj.show_in_front = True

    _ensure_helper_collection().objects.link(trail_obj)
    return trail_obj


def _build_trail_dots(trail_name, positions, mat, dot_size):
    """Create one dot per frame via vertex instancing.

    A vertex-only mesh holds a point at each frame position; a single small
    icosphere is instanced on those vertices (instance_type='VERTS'). This is
    cheap — one shared sphere drawn N times — and the dot spacing visualises
    speed/easing. Dot size is the sphere's scale (live-adjustable).
    """
    col = _ensure_helper_collection()

    # Vertex cloud = one vertex per sampled frame (world space).
    cloud = bpy.data.meshes.new(trail_name + "_dotcloud")
    cloud.from_pydata([tuple(p) for p in positions], [], [])
    cloud.update()
    dots_obj = bpy.data.objects.new(trail_name + "_dots", cloud)
    dots_obj.instance_type = 'VERTS'
    dots_obj.show_instancer_for_viewport = False   # hide the raw points
    dots_obj.hide_select = True
    col.objects.link(dots_obj)

    # Shared low-poly sphere, instanced at every vertex of the cloud.
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
    sphere_mesh = bpy.data.meshes.new(trail_name + "_dotmesh")
    bm.to_mesh(sphere_mesh); bm.free()
    sphere_mesh.materials.append(mat)

    dot_obj = bpy.data.objects.new(trail_name + "_dot", sphere_mesh)
    dot_obj.scale = (dot_size, dot_size, dot_size)
    dot_obj.parent = dots_obj          # instanced on the parent's verts
    dot_obj.hide_select   = True
    dot_obj.show_in_front = True
    col.objects.link(dot_obj)

    return dots_obj


def _remove_trail(trail_name):
    """Remove the trail's line + dot objects (and their data)."""
    for obj in [o for o in bpy.data.objects
                if o.name == trail_name or o.name.startswith(trail_name + "_")]:
        data = obj.data
        bpy.data.objects.remove(obj, do_unlink=True)
        if data and data.users == 0:
            if isinstance(data, bpy.types.Curve):
                bpy.data.curves.remove(data)
            elif isinstance(data, bpy.types.Mesh):
                bpy.data.meshes.remove(data)


def trail_dot_size_update(self, context):
    """Live slider callback: rescale all existing trail dot spheres."""
    size = self.tweenkis_trail_dot_size
    for obj in bpy.data.objects:
        if obj.name.startswith("Trail_") and obj.name.endswith("_dot"):
            obj.scale = (size, size, size)


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------

class TWEENKIS_OT_SmartTrail(bpy.types.Operator):
    """Toggle Smart Trail motion path for the active bone"""

    bl_idname = "tweenkis.smart_trail"
    bl_label  = "Smart Trail"
    bl_description = "Show or hide a motion path trail for the active bone"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return (context.mode == 'POSE' and
                context.active_object and
                context.active_object.type == 'ARMATURE' and
                context.active_pose_bone)

    def execute(self, context):
        try:
            scene        = context.scene
            armature_obj = context.active_object
            active_bone  = context.active_pose_bone
            trail_name   = f"Trail_{armature_obj.name}_{active_bone.name}"

            existing = bpy.data.objects.get(trail_name)

            if existing:
                # Trail already exists — remove it (toggle off)
                _remove_trail(trail_name)
                scene.tweenkis_smart_trail_active = False
                self.report({'INFO'}, "Tweenkis: Smart Trail removed")
            else:
                # Build new trail
                frame_range = getattr(scene, 'tweenkis_trail_range', 20)
                positions   = _sample_bone_positions(scene, armature_obj, active_bone, frame_range)

                if len(positions) < 2:
                    self.report({'WARNING'}, "Tweenkis: Not enough animation data to build trail")
                    return {'CANCELLED'}

                mat      = _get_trail_material()
                dot_size = getattr(scene, 'tweenkis_trail_dot_size', 0.03)
                _build_trail_line(trail_name, positions, mat)
                _build_trail_dots(trail_name, positions, mat, dot_size)
                scene.tweenkis_smart_trail_active = True
                self.report({'INFO'}, f"Tweenkis: Smart Trail created ({len(positions)} frames)")

            return {'FINISHED'}

        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis Smart Trail: {e}")
            return {'CANCELLED'}


class TWEENKIS_OT_ClearAllTrails(bpy.types.Operator):
    """Remove all Smart Trail objects from the scene"""

    bl_idname = "tweenkis.clear_all_trails"
    bl_label  = "Clear All Trails"
    bl_description = "Remove all Smart Trail visualizations"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        try:
            count = 0
            col   = bpy.data.collections.get(HELPER_COLLECTION)

            if col:
                for obj in list(col.objects):
                    name = obj.name
                    if name.startswith("Trail_"):
                        data = obj.data
                        # count one per trail (the line curve, not the _dots/_dot helpers)
                        if not name.endswith(("_dots", "_dot")):
                            count += 1
                        bpy.data.objects.remove(obj, do_unlink=True)
                        if data and data.users == 0:
                            if isinstance(data, bpy.types.Curve):
                                bpy.data.curves.remove(data)
                            elif isinstance(data, bpy.types.Mesh):
                                bpy.data.meshes.remove(data)

                # Remove collection if it is now empty
                if len(col.objects) == 0:
                    bpy.data.collections.remove(col)

            context.scene.tweenkis_smart_trail_active = False

            msg = f"Tweenkis: Cleared {count} Smart Trails" if count else "Tweenkis: No Smart Trails to clear"
            self.report({'INFO'}, msg)
            return {'FINISHED'}

        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis: {e}")
            return {'CANCELLED'}


# ---------------------------------------------------------------------------
# Register / Unregister
# ---------------------------------------------------------------------------

def register():
    """Register Smart Trail operators and scene properties."""
    try:
        bpy.utils.register_class(TWEENKIS_OT_SmartTrail)
        bpy.utils.register_class(TWEENKIS_OT_ClearAllTrails)

        bpy.types.Scene.tweenkis_smart_trail_active = bpy.props.BoolProperty(
            name="Smart Trail Active",
            description="Smart Trail visualization is currently active",
            default=False,
        )

        bpy.types.Scene.tweenkis_trail_range = bpy.props.IntProperty(
            name="Trail Range",
            description="Number of frames to sample in each direction for the trail",
            default=20,
            min=5,
            max=100,
        )

        bpy.types.Scene.tweenkis_trail_dot_size = bpy.props.FloatProperty(
            name="Dot Size",
            description="Size of the per-frame dots — drag to adjust live",
            default=0.03,
            min=0.002,
            max=0.3,
            soft_max=0.1,
            update=trail_dot_size_update,
        )

    except Exception as e:
        print(f"Tweenkis Smart Trail Registration Error: {e}")


def unregister():
    """Unregister Smart Trail operators and scene properties."""
    try:
        bpy.utils.unregister_class(TWEENKIS_OT_ClearAllTrails)
        bpy.utils.unregister_class(TWEENKIS_OT_SmartTrail)

        del bpy.types.Scene.tweenkis_smart_trail_active
        del bpy.types.Scene.tweenkis_trail_range
        del bpy.types.Scene.tweenkis_trail_dot_size

    except Exception as e:
        print(f"Tweenkis Smart Trail Unregistration Error: {e}")
