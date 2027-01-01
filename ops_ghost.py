"""
Tweenkis - Onion Skin (Ghosts)
One semi-transparent copy of the deformed character per neighbouring frame.

All of the character's meshes are merged into a single mesh per frame, so a
100-part rig gives one ghost object per frame instead of 100. Sampling happens in
a temporary scene (see ``core.EvalScene``): the playhead doesn't move and unkeyed
poses survive.
"""

import bpy
import numpy as np

from . import core


class GhostManager:
    COLLECTION_NAME = "_Tweenkis_Ghosts"
    MATERIAL_PREFIX = "Tweenkis_Ghost_Mat"

    @classmethod
    def ensure_ghost_collection(cls, scene=None):
        col = core.helper_collection(scene or bpy.context.scene, cls.COLLECTION_NAME)
        col.hide_select = True
        return col

    @classmethod
    def ghosts(cls):
        col = bpy.data.collections.get(cls.COLLECTION_NAME)
        return list(col.objects) if col else []

    @classmethod
    def clear_ghosts(cls):
        core.remove_objects(cls.ghosts())
        for mat in [m for m in bpy.data.materials if m.name.startswith(cls.MATERIAL_PREFIX) and not m.users]:
            bpy.data.materials.remove(mat)

    @classmethod
    def create_onion_skin(cls, mesh_objs, specs):
        """Build one ghost per spec: (frame, side, step, fade).

        side is -1 (before) or 1 (after), step counts away from the playhead and
        fade (0-1) multiplies the Opacity setting. Returns the number created.
        """
        scene = bpy.context.scene
        specs = [s for s in specs if scene.frame_start <= s[0] <= scene.frame_end]
        # Sample everything first and only then add objects to the user's scene:
        # changing it between evaluations has crashed Blender 5.x.
        baked = []
        with core.EvalScene(scene, mesh_objs) as ev:
            for frame, side, step, fade in specs:
                ev.goto(frame)
                baked.append((cls._bake(ev, mesh_objs, f"GhostMesh_f{frame}"), frame, side, step, fade))

        col = cls.ensure_ghost_collection(scene)
        for mesh, frame, side, step, fade in baked:
            mesh.materials.append(cls._material(side, step))
            ghost = bpy.data.objects.new(f"Ghost_f{frame}", mesh)
            ghost["tweenkis_side"], ghost["tweenkis_fade"] = side, fade
            ghost.show_transparent = True
            ghost.hide_select = True
            ghost.hide_render = True
            col.objects.link(ghost)
        cls.restyle(scene)
        return len(baked)

    @staticmethod
    def _bake(ev, mesh_objs, name):
        """Merge the evaluated meshes into one new mesh in world space.

        Only positions and faces are copied. Color attributes in particular must
        stay behind: Solid mode would draw those instead of the ghost's color.
        """
        points, corners, starts, smooth = [], [], [], []
        n_points = n_corners = 0
        for obj in mesh_objs:
            eval_obj = ev.get(obj)
            me = eval_obj.to_mesh()
            co = np.empty(len(me.vertices) * 3, dtype=np.float32)
            me.vertices.foreach_get('co', co)
            matrix = np.array(eval_obj.matrix_world, dtype=np.float32)
            points.append(co.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3])
            corner = np.empty(len(me.loops), dtype=np.int32)
            me.loops.foreach_get('vertex_index', corner)
            start = np.empty(len(me.polygons), dtype=np.int32)
            me.polygons.foreach_get('loop_start', start)
            flag = np.empty(len(me.polygons), dtype=bool)
            me.polygons.foreach_get('use_smooth', flag)
            corners.append(corner + n_points)
            starts.append(start + n_corners)
            smooth.append(flag)
            n_points += len(me.vertices)
            n_corners += len(me.loops)
            eval_obj.to_mesh_clear()

        mesh = bpy.data.meshes.new(name)
        mesh.vertices.add(n_points)
        mesh.vertices.foreach_set('co', np.concatenate(points).ravel())
        if n_corners:
            starts = np.concatenate(starts)
            mesh.loops.add(n_corners)
            mesh.loops.foreach_set('vertex_index', np.concatenate(corners))
            mesh.polygons.add(len(starts))
            mesh.polygons.foreach_set('loop_start', starts)
            mesh.polygons.foreach_set('use_smooth', np.concatenate(smooth))
        mesh.update(calc_edges=True)
        return mesh

    @classmethod
    def _material(cls, side, step):
        name = f"{cls.MATERIAL_PREFIX}_{'after' if side > 0 else 'before'}_{step}"
        mat = bpy.data.materials.get(name)
        if mat is None:
            mat = bpy.data.materials.new(name)
            mat.use_nodes = True
            nodes = mat.node_tree.nodes
            nodes.clear()
            shader = nodes.new('ShaderNodeBsdfPrincipled')
            shader.inputs['Roughness'].default_value = 0.8
            output = nodes.new('ShaderNodeOutputMaterial')
            mat.node_tree.links.new(shader.outputs['BSDF'], output.inputs['Surface'])
            if hasattr(mat, 'surface_render_method'):  # Blender 4.2+
                mat.surface_render_method = 'BLENDED'
            else:
                mat.blend_method = 'BLEND'
            if hasattr(mat, 'use_transparency_overlap'):
                mat.use_transparency_overlap = False
            else:
                mat.show_transparent_back = False
        return mat

    @classmethod
    def restyle(cls, scene):
        """Apply the panel's colors and opacity to the existing ghosts."""
        for ghost in cls.ghosts():
            if "tweenkis_side" not in ghost:
                continue
            rgb = (
                scene.tweenkis_ghost_color_after
                if ghost["tweenkis_side"] > 0
                else scene.tweenkis_ghost_color_before
            )
            rgba = (*rgb, scene.tweenkis_ghost_opacity * ghost["tweenkis_fade"])
            ghost.color = rgba  # Solid mode, Color: Object
            for mat in ghost.data.materials:
                mat.diffuse_color = rgba  # Solid mode, Color: Material
                for node in mat.node_tree.nodes:  # Material Preview / Rendered
                    if node.type == 'BSDF_PRINCIPLED':
                        node.inputs['Base Color'].default_value = (*rgb, 1.0)
                        node.inputs['Alpha'].default_value = rgba[3]


def find_ghost_meshes(context):
    """The picked mesh, the active mesh, or every visible mesh that follows the rig."""
    scene, active = context.scene, context.active_object
    picked = scene.tweenkis_ghost_mesh
    if picked is not None and picked.name in context.view_layer.objects:
        return [picked]
    if active.type == 'MESH':
        return [active]

    def follows(obj):
        if any(m.type == 'ARMATURE' and m.object == active for m in obj.modifiers):
            return True
        parent = obj.parent  # eyes, buttons, props parented to a bone or a body part
        while parent is not None:
            if parent == active:
                return True
            parent = parent.parent
        return False

    return [o for o in context.view_layer.objects if o.type == 'MESH' and o.visible_get() and follows(o)]


def _ghost_poll(context):
    return context.active_object is not None and context.active_object.type in {'ARMATURE', 'MESH'}


class _BuildGhosts:
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        try:
            scene = context.scene
            meshes = find_ghost_meshes(context)
            if not meshes:
                self.report({'WARNING'}, "Tweenkis: No visible mesh follows this rig")
                return {'CANCELLED'}
            steps = scene.tweenkis_ghost_steps
            specs = [
                (
                    scene.frame_current + side * i * scene.tweenkis_ghost_step_size,
                    side,
                    i,
                    1.0 - i / (steps + 1),
                )
                for side in (1, -1)
                for i in range(1, steps + 1)
            ]
            GhostManager.clear_ghosts()
            created = GhostManager.create_onion_skin(meshes, specs)
            if not created:
                self.report({'WARNING'}, "Tweenkis: No frames to ghost inside the scene's frame range")
                return {'CANCELLED'}
            self.report({'INFO'}, f"Tweenkis: Created {created} onion-skin ghosts")
            return {'FINISHED'}
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis Ghost: {e}")
            return {'CANCELLED'}


class TWEENKIS_OT_CreateGhosts(_BuildGhosts, bpy.types.Operator):
    """Show see-through copies of the character on the frames around the playhead"""

    bl_idname = "tweenkis.create_ghosts"
    bl_label = "Create Ghosts"

    @classmethod
    def poll(cls, context):
        return _ghost_poll(context)


class TWEENKIS_OT_UpdateGhosts(_BuildGhosts, bpy.types.Operator):
    """Rebuild the ghosts around the current frame"""

    bl_idname = "tweenkis.update_ghosts"
    bl_label = "Update Ghosts"

    @classmethod
    def poll(cls, context):
        return _ghost_poll(context) and bool(GhostManager.ghosts())


class TWEENKIS_OT_ClearGhosts(bpy.types.Operator):
    """Remove all ghosts"""

    bl_idname = "tweenkis.clear_ghosts"
    bl_label = "Clear Ghosts"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, _context):
        return bpy.data.collections.get(GhostManager.COLLECTION_NAME) is not None

    def execute(self, _context):
        try:
            GhostManager.clear_ghosts()
            bpy.data.collections.remove(bpy.data.collections[GhostManager.COLLECTION_NAME])
            self.report({'INFO'}, "Tweenkis: Cleared all ghosts")
            return {'FINISHED'}
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis Ghost: {e}")
            return {'CANCELLED'}


_classes = (TWEENKIS_OT_CreateGhosts, TWEENKIS_OT_UpdateGhosts, TWEENKIS_OT_ClearGhosts)


def _restyle_update(self, _context):
    GhostManager.restyle(self)


def _is_mesh(_self, obj):
    return obj.type == 'MESH'


def register():
    for c in _classes:
        bpy.utils.register_class(c)
    S = bpy.types.Scene
    S.tweenkis_ghost_opacity = bpy.props.FloatProperty(
        name="Opacity",
        default=0.5,
        min=0.05,
        max=1.0,
        update=_restyle_update,
        description="Opacity of the closest ghost; ghosts further away fade out. Updates live",
    )
    S.tweenkis_ghost_color_before = bpy.props.FloatVectorProperty(
        name="Before",
        subtype='COLOR',
        size=3,
        min=0.0,
        max=1.0,
        default=(0.2, 0.2, 1.0),
        description="Color of ghosts on past frames",
        update=_restyle_update,
    )
    S.tweenkis_ghost_color_after = bpy.props.FloatVectorProperty(
        name="After",
        subtype='COLOR',
        size=3,
        min=0.0,
        max=1.0,
        default=(1.0, 0.2, 0.2),
        description="Color of ghosts on future frames",
        update=_restyle_update,
    )
    S.tweenkis_ghost_steps = bpy.props.IntProperty(
        name="Ghost Steps", default=3, min=1, max=10, description="Number of ghosts to show in each direction"
    )
    S.tweenkis_ghost_step_size = bpy.props.IntProperty(
        name="Step Size", default=1, min=1, max=10, description="Frames between ghosts"
    )
    S.tweenkis_ghost_mesh = bpy.props.PointerProperty(
        name="Ghost Mesh",
        type=bpy.types.Object,
        poll=_is_mesh,
        description="Only ghost this mesh (e.g. the body). Leave empty to ghost every visible mesh that follows the rig",
    )


def unregister():
    for p in (
        "tweenkis_ghost_opacity",
        "tweenkis_ghost_color_before",
        "tweenkis_ghost_color_after",
        "tweenkis_ghost_steps",
        "tweenkis_ghost_step_size",
        "tweenkis_ghost_mesh",
    ):
        delattr(bpy.types.Scene, p)
    for c in reversed(_classes):
        bpy.utils.unregister_class(c)
