"""
Tweenkis - Ghost (Optimized Onion Skin) Module
Smart ghost visualization for animation previewing
"""

import bpy
import bmesh
from mathutils import Vector
from bpy_extras.object_utils import object_data_add


class GhostManager:
    """Manages ghost object creation, deletion, and collection handling"""
    
    COLLECTION_NAME = "_Tweenkis_Ghosts"
    MATERIAL_PREFIX = "Tweenkis_Ghost_Mat"
    
    @classmethod
    def ensure_ghost_collection(cls):
        """Ensure the ghost collection exists and is visible"""
        collection = bpy.data.collections.get(cls.COLLECTION_NAME)
        
        if collection is None:
            collection = bpy.data.collections.new(cls.COLLECTION_NAME)
            bpy.context.scene.collection.children.link(collection)
            
            # Keep collection visible but make objects non-selectable
            collection.hide_viewport = False
            collection.hide_select = True
        
        return collection
    
    @classmethod
    def clear_ghosts(cls):
        """Clear all ghost objects from the collection and free their datablocks."""
        collection = bpy.data.collections.get(cls.COLLECTION_NAME)

        if collection:
            for obj in list(collection.objects):
                mesh = obj.data if obj.type == 'MESH' else None
                bpy.data.objects.remove(obj, do_unlink=True)
                # Free orphaned mesh datablocks (Clear used to leak GhostMesh_*)
                if mesh is not None and mesh.users == 0:
                    bpy.data.meshes.remove(mesh)

        # Sweep leftovers from older sessions / failed clears
        for mesh in list(bpy.data.meshes):
            if mesh.name.startswith("GhostMesh_") and mesh.users == 0:
                bpy.data.meshes.remove(mesh)
        for mat in list(bpy.data.materials):
            if mat.name.startswith(cls.MATERIAL_PREFIX) and mat.users == 0:
                bpy.data.materials.remove(mat)
    
    @classmethod
    def create_onion_skin(cls, mesh_objs, specs, decimate_threshold=40000):
        """Build transparent onion-skin ghosts — one combined mesh per frame.

        ``mesh_objs``  : the deformed meshes to snapshot (e.g. all meshes skinned
                         to the active armature).
        ``specs``      : list of (target_frame, rgb_color, alpha) to create.

        Crash-safety: the frame-stepping + evaluation (BAKE phase) is kept strictly
        separate from scene mutation (BUILD phase). The old code linked new objects
        into the scene *inside* the per-frame loop while re-reading the depsgraph —
        on Blender 5.x that races the depsgraph rebuild and crashes. Here we bake
        every frame's geometry into standalone mesh datablocks first, restore the
        frame, and only then create + link objects.

        All skinned meshes for a frame are merged into a single mesh (in world
        space) so a 100-mesh character produces one ghost per frame, not 100.
        """
        scene = bpy.context.scene
        original_frame = scene.frame_current
        baked = []   # list of (mesh_data, name, color, alpha)

        try:
            # ── BAKE PHASE — frame stepping + evaluation only, no scene mutation
            for target_frame, color, alpha in specs:
                if target_frame > scene.frame_end or target_frame < scene.frame_start:
                    continue
                scene.frame_set(target_frame)
                depsgraph = bpy.context.evaluated_depsgraph_get()

                bm = bmesh.new()
                for mesh_obj in mesh_objs:
                    eval_obj = mesh_obj.evaluated_get(depsgraph)
                    # new_from_object bakes the armature-deformed result into a
                    # standalone main-database mesh (safe to keep across frames).
                    tmp = bpy.data.meshes.new_from_object(
                        eval_obj, preserve_all_data_layers=False, depsgraph=depsgraph)
                    tmp.transform(mesh_obj.matrix_world)   # local → world space
                    bm.from_mesh(tmp)                      # append into the merge
                    bpy.data.meshes.remove(tmp)            # free the temp datablock

                combined = bpy.data.meshes.new(f"GhostMesh_f{target_frame}")
                bm.to_mesh(combined)
                bm.free()
                # Solid/Workbench ignores Principled Alpha. It uses Viewport Display
                # colors — and if Color Attributes exist, Solid+Attribute/Vertex
                # mode paints THOSE instead of object/material color (opaque).
                # Strip color layers so opacity via obj.color / diffuse_color works
                # in the Solid mode animators actually use.
                cls._prepare_ghost_mesh_for_solid(combined)
                baked.append((combined, f"Ghost_f{target_frame}", color, alpha))
        finally:
            # Always restore the original frame before we touch the scene further
            scene.frame_set(original_frame)

        # ── BUILD PHASE — scene mutation only (frame stepping is done) ─────────
        collection = cls.ensure_ghost_collection()
        created = 0
        for mesh_data, name, color, alpha in baked:
            ghost_obj = bpy.data.objects.new(name, mesh_data)
            # Verts are already in world space → identity transform.
            cls.apply_mesh_ghost_material(ghost_obj, color, alpha)
            # Workbench / Solid mode reads Object Viewport Display color+alpha
            # when shading Color is Object, or when Attribute/Vertex has no
            # color layers (we strip those on bake).
            ghost_obj.color = (color[0], color[1], color[2], alpha)
            ghost_obj.show_transparent = True
            if len(mesh_data.vertices) > decimate_threshold:
                cls.apply_decimation(ghost_obj, 0.25)
            ghost_obj.display_type = 'SOLID'
            ghost_obj.show_in_front = False   # onion skin reads with real depth
            ghost_obj.hide_select   = True
            ghost_obj.hide_render   = True
            collection.objects.link(ghost_obj)
            created += 1
        return created

    @classmethod
    def _prepare_ghost_mesh_for_solid(cls, mesh):
        """Remove color attributes so Solid-mode opacity can use object color.

        Storm (and most production characters) ship many color attributes. When
        the viewport is Solid + Color=Attribute/Vertex, Workbench draws those
        layers and ignores Object/Material Viewport Display alpha — so the
        Opacity slider appears broken. Ghosts only need positions + faces.
        """
        try:
            if hasattr(mesh, "color_attributes"):
                for attr in list(mesh.color_attributes):
                    mesh.color_attributes.remove(attr)
        except Exception as e:
            print(f"Tweenkis Ghost: could not strip color attributes: {e}")

    @classmethod
    def apply_decimation(cls, obj, ratio):
        """Add a (live, not applied) decimate modifier to reduce displayed polys.

        We deliberately do NOT call bpy.ops.object.modifier_apply: that operator
        requires Object Mode and a valid active-object context, and ghosts are
        normally created while the animator is in Pose Mode — applying would fail
        its poll there.  Ghosts are throwaway display objects, so leaving the
        modifier live is both correct and cheaper (no mesh rebuild).
        """
        decimate_mod = obj.modifiers.new("Ghost_Decimate", 'DECIMATE')
        decimate_mod.ratio = ratio

    @classmethod
    def apply_mesh_ghost_material(cls, obj, color, alpha):
        """Apply ghost material to mesh object"""
        # Clear all existing materials
        obj.data.materials.clear()
        
        # Get or create ghost material
        material = cls.get_or_create_ghost_material(color, alpha)
        
        # Add material to object
        obj.data.materials.append(material)
    
    @classmethod
    def get_or_create_ghost_material(cls, color, alpha):
        """Get or create a ghost material with specified color and alpha.

        Solid/Workbench does NOT use Principled BSDF Alpha. It uses
        Material.Viewport Display → Color (diffuse_color), including alpha.
        We set both so Material Preview/Rendered still look right too.
        """
        material_name = f"{cls.MATERIAL_PREFIX}_{color[0]:.1f}_{color[1]:.1f}_{color[2]:.1f}_{alpha:.2f}"
        material = bpy.data.materials.get(material_name)
        created = material is None

        if created:
            material = bpy.data.materials.new(material_name)
            material.use_nodes = True
            
            # Clear default nodes
            material.node_tree.nodes.clear()
            
            # Create Principled BSDF
            principled = material.node_tree.nodes.new('ShaderNodeBsdfPrincipled')
            principled.inputs['Base Color'].default_value = (*color, 1.0)
            principled.inputs['Alpha'].default_value = alpha
            principled.inputs['Roughness'].default_value = 0.8
            principled.inputs['Metallic'].default_value = 0.0
            
            # Create output node
            output = material.node_tree.nodes.new('ShaderNodeOutputMaterial')
            
            # Connect nodes
            material.node_tree.links.new(principled.outputs['BSDF'], output.inputs['Surface'])
            
            # Set blend mode for transparency (API changed in Blender 4.2)
            if hasattr(material, 'surface_render_method'):
                # Blender 4.2+ — blend_method was removed
                material.surface_render_method = 'BLENDED'
            elif hasattr(material, 'blend_method'):
                # Blender 4.0-4.1
                material.blend_method = 'BLEND'
            if hasattr(material, 'show_transparent_back'):
                material.show_transparent_back = False
        else:
            # Refresh cached material — orphan mats from earlier sessions can
            # share a rounded name but carry a stale Alpha / diffuse_color.
            if material.use_nodes and material.node_tree:
                for node in material.node_tree.nodes:
                    if node.type == 'BSDF_PRINCIPLED':
                        node.inputs['Base Color'].default_value = (*color, 1.0)
                        node.inputs['Alpha'].default_value = alpha
                        break

        # Workbench / Solid mode color + opacity (this is what animators see)
        material.diffuse_color = (color[0], color[1], color[2], alpha)

        return material


class TWEENKIS_OT_CreateGhosts(bpy.types.Operator):
    """Create ghost visualizations for animation onion skinning"""
    
    bl_idname = "tweenkis.create_ghosts"
    bl_label = "Create Ghosts"
    bl_description = "Generate onion skin ghost visualization"
    bl_options = {'REGISTER', 'UNDO'}
    
    @classmethod
    def poll(cls, context):
        return (context.active_object and 
                context.active_object.type in ['ARMATURE', 'MESH'])
    
    def execute(self, context):
        try:
            scene = context.scene
            active_obj = context.active_object
            current_frame = scene.frame_current

            steps     = scene.tweenkis_ghost_steps
            step_size = scene.tweenkis_ghost_step_size
            opacity   = scene.tweenkis_ghost_opacity

            # Resolve the deformed meshes to snapshot. If an armature is active
            # (the animator's normal workflow) auto-find the meshes skinned to it
            # via an Armature modifier; otherwise use the active mesh directly.
            mesh_targets = []
            if active_obj.type == 'MESH':
                mesh_targets = [active_obj]
            elif active_obj.type == 'ARMATURE':
                for obj in scene.objects:
                    if obj.type == 'MESH':
                        if any(m.type == 'ARMATURE' and m.object == active_obj
                               for m in obj.modifiers):
                            mesh_targets.append(obj)
                if not mesh_targets:
                    self.report({'WARNING'}, "Tweenkis: No skinned mesh found attached to this armature")
                    return {'CANCELLED'}
            else:
                self.report({'WARNING'}, "Tweenkis: Select an Armature or Mesh")
                return {'CANCELLED'}

            # Clear existing ghosts to prevent duplicates
            GhostManager.clear_ghosts()

            # Colors come from the Onion Skin UI pickers (defaults: blue past / red future)
            past_color = tuple(scene.tweenkis_ghost_color_before)
            future_color = tuple(scene.tweenkis_ghost_color_after)

            # Build the (frame, color, alpha) plan; alpha fades with distance and
            # is scaled by the global opacity slider.
            specs = []
            for color, sign in [(future_color, 1), (past_color, -1)]:
                for i in range(1, steps + 1):
                    target_frame = current_frame + sign * (i * step_size)
                    alpha = opacity * (1.0 - (i / (steps + 1)))
                    specs.append((target_frame, color, alpha))

            created = GhostManager.create_onion_skin(mesh_targets, specs)

            self.report({'INFO'}, f"Tweenkis: Created {created} onion-skin ghosts")
            return {'FINISHED'}

        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis Ghost: {e}")
            return {'CANCELLED'}


class TWEENKIS_OT_ClearGhosts(bpy.types.Operator):
    """Clear all ghost visualizations"""
    
    bl_idname = "tweenkis.clear_ghosts"
    bl_label = "Clear Ghosts"
    bl_description = "Remove all ghost visualizations"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        try:
            GhostManager.clear_ghosts()
            
            # Clean up empty collection
            collection = bpy.data.collections.get(GhostManager.COLLECTION_NAME)
            if collection and len(collection.objects) == 0:
                bpy.data.collections.remove(collection)
            
            self.report({'INFO'}, "Tweenkis: Cleared all ghosts")
            return {'FINISHED'}
            
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis Ghost: {e}")
            return {'CANCELLED'}


class TWEENKIS_OT_UpdateGhosts(bpy.types.Operator):
    """Update ghosts for current frame (used with 'Update Only on Release')"""
    
    bl_idname = "tweenkis.update_ghosts"
    bl_label = "Update Ghosts"
    bl_description = "Refresh ghost visualization for current frame"
    bl_options = {'REGISTER', 'UNDO'}
    
    @classmethod
    def poll(cls, context):
        return (context.active_object and 
                context.active_object.type in ['ARMATURE', 'MESH'] and
                bpy.data.collections.get(GhostManager.COLLECTION_NAME) is not None)
    
    def execute(self, context):
        # Re-create ghosts (clears old ones automatically)
        return bpy.ops.tweenkis.create_ghosts()


def register():
    """Register ghost operators and properties"""
    try:
        bpy.utils.register_class(TWEENKIS_OT_CreateGhosts)
        bpy.utils.register_class(TWEENKIS_OT_ClearGhosts)
        bpy.utils.register_class(TWEENKIS_OT_UpdateGhosts)
        
        # Add scene properties
        bpy.types.Scene.tweenkis_ghost_opacity = bpy.props.FloatProperty(
            name="Opacity",
            description="Transparency of the onion-skin ghosts (closest frame); further frames fade out",
            default=0.5,
            min=0.05,
            max=1.0,
        )

        bpy.types.Scene.tweenkis_ghost_color_before = bpy.props.FloatVectorProperty(
            name="Before",
            description="Color for past-frame onion-skin ghosts",
            subtype='COLOR',
            size=3,
            min=0.0,
            max=1.0,
            default=(0.2, 0.2, 1.0),
        )

        bpy.types.Scene.tweenkis_ghost_color_after = bpy.props.FloatVectorProperty(
            name="After",
            description="Color for future-frame onion-skin ghosts",
            subtype='COLOR',
            size=3,
            min=0.0,
            max=1.0,
            default=(1.0, 0.2, 0.2),
        )

        bpy.types.Scene.tweenkis_ghost_steps = bpy.props.IntProperty(
            name="Ghost Steps",
            description="Number of ghost frames to show in each direction",
            default=3,
            min=1,
            max=10
        )
        
        bpy.types.Scene.tweenkis_ghost_step_size = bpy.props.IntProperty(
            name="Step Size", 
            description="Frame interval between ghosts",
            default=1,
            min=1,
            max=10
        )

    except Exception as e:
        print(f"Tweenkis Ghost Registration Error: {e}")


def unregister():
    """Unregister ghost operators and properties"""
    try:
        bpy.utils.unregister_class(TWEENKIS_OT_UpdateGhosts)
        bpy.utils.unregister_class(TWEENKIS_OT_ClearGhosts)
        bpy.utils.unregister_class(TWEENKIS_OT_CreateGhosts)

        # Remove scene properties
        del bpy.types.Scene.tweenkis_ghost_opacity
        del bpy.types.Scene.tweenkis_ghost_color_before
        del bpy.types.Scene.tweenkis_ghost_color_after
        del bpy.types.Scene.tweenkis_ghost_steps
        del bpy.types.Scene.tweenkis_ghost_step_size
        
    except Exception as e:
        print(f"Tweenkis Ghost Unregistration Error: {e}")