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
        """Clear all ghost objects from the collection"""
        collection = bpy.data.collections.get(cls.COLLECTION_NAME)
        
        if collection:
            # Remove all objects from collection
            for obj in list(collection.objects):
                bpy.data.objects.remove(obj, do_unlink=True)
    
    @classmethod
    def create_bone_ghost(cls, armature_obj, target_frame, ghost_color, alpha):
        """Create a ghost of an armature at a specific frame.

        Uses zero Blender operators — reads the evaluated SOLVED pose directly
        from the depsgraph and replays it on a constraint-free copy via pure
        Python.  This avoids all mode-switching crashes that plagued the older
        operator-based approach (visual_transform_apply / object.mode_set called
        while in Pose mode would crash Blender 5.x).

        Correctness note: we snapshot ``pose_bone.matrix`` (the final transform
        AFTER constraints/IK are solved, in armature object space) — NOT the raw
        ``location``/``rotation`` channel values.  For FK bones the two agree, but
        for IK / constrained bones only ``matrix`` reflects the visible pose.  The
        matrices are replayed parent-before-child with a depsgraph update per
        hierarchy level so each child reads its parent's already-posed transform.
        """
        scene = bpy.context.scene
        original_frame = scene.frame_current

        try:
            # ── 1. Evaluate the rig at the target frame; snapshot solved pose ─
            scene.frame_set(target_frame)

            depsgraph = bpy.context.evaluated_depsgraph_get()
            eval_obj  = armature_obj.evaluated_get(depsgraph)

            # Final, constraint/IK-solved transform in armature space per bone.
            solved = {pb.name: pb.matrix.copy() for pb in eval_obj.pose.bones}

            # ── 2. Build the ghost object (no mode changes needed) ───────────
            ghost_obj      = armature_obj.copy()
            ghost_obj.data = armature_obj.data.copy()   # make single-user
            ghost_obj.name = f"Ghost_{armature_obj.name}_f{target_frame}"

            collection = cls.ensure_ghost_collection()
            collection.objects.link(ghost_obj)

            # ── 3. Freeze: drop animation + constraints so the pose stays put ─
            if ghost_obj.animation_data:
                ghost_obj.animation_data_clear()
            for pb in ghost_obj.pose.bones:
                for constraint in list(pb.constraints):
                    pb.constraints.remove(constraint)

            # ── 4. Replay the solved pose via matrices, parent-before-child ───
            # Setting pose_bone.matrix computes matrix_basis from the bone's
            # CURRENT parent matrix, so parents must be posed first.  Group bones
            # by hierarchy depth and update the depsgraph once per level (cheap:
            # a handful of levels) so each child sees its updated parent.
            view_layer = bpy.context.view_layer

            def _depth(pb):
                d, p = 0, pb.parent
                while p is not None:
                    d, p = d + 1, p.parent
                return d

            bones_by_depth = {}
            for pb in ghost_obj.pose.bones:
                bones_by_depth.setdefault(_depth(pb), []).append(pb)

            for depth in sorted(bones_by_depth):
                for pb in bones_by_depth[depth]:
                    m = solved.get(pb.name)
                    if m is not None:
                        pb.matrix = m
                view_layer.update()   # propagate this level before posing children

            # ── 5. Visual styling ─────────────────────────────────────────────
            cls.apply_bone_ghost_material(ghost_obj, ghost_color, alpha)
            ghost_obj.display_type = 'WIRE'
            ghost_obj.show_in_front = True
            ghost_obj.hide_select   = True

            return ghost_obj

        except Exception as e:
            print(f"Tweenkis Ghost: Error creating bone ghost at frame {target_frame} - {e}")
            import traceback; traceback.print_exc()
            return None
        finally:
            # Always restore the original frame
            scene.frame_set(original_frame)
    
    @classmethod
    def create_mesh_ghost(cls, mesh_obj, target_frame, ghost_color, alpha):
        """Create a ghost of a mesh object with optimization for high poly"""
        # Store current frame
        scene = bpy.context.scene
        original_frame = scene.frame_current
        
        try:
            # Set to target frame
            scene.frame_set(target_frame)
            
            # Get evaluated (deformed) mesh.
            # In Blender 5.x, evaluated data-blocks cannot be used directly to
            # create objects in the main database — copy() makes a standalone block.
            depsgraph = bpy.context.evaluated_depsgraph_get()
            eval_obj  = mesh_obj.evaluated_get(depsgraph)
            eval_mesh = eval_obj.to_mesh()
            mesh_data = eval_mesh.copy()   # promote evaluated → main-database mesh
            eval_obj.to_mesh_clear()       # release the temporary evaluated mesh

            # Check vertex count for optimization
            vertex_count = len(mesh_data.vertices)
            needs_decimation = vertex_count > 25000

            # Create new object from the copied mesh data
            ghost_name = f"Ghost_{mesh_obj.name}_f{target_frame}"
            ghost_obj = bpy.data.objects.new(ghost_name, mesh_data)
            
            # Link to ghost collection
            collection = cls.ensure_ghost_collection()
            collection.objects.link(ghost_obj)
            
            # Apply decimation if needed
            if needs_decimation or vertex_count > 5000:
                decimate_ratio = 0.1 if needs_decimation else 0.5
                cls.apply_decimation(ghost_obj, decimate_ratio)
            
            # Apply ghost material
            cls.apply_mesh_ghost_material(ghost_obj, ghost_color, alpha)
            
            # Set object properties
            ghost_obj.display_type = 'SOLID'
            ghost_obj.show_in_front = True
            ghost_obj.hide_select = True
            
            # Copy transform from original
            ghost_obj.matrix_world = mesh_obj.matrix_world.copy()
            
            return ghost_obj
            
        except Exception as e:
            print(f"Tweenkis Ghost: Error creating mesh ghost - {e}")
            return None
        finally:
            # Restore original frame
            scene.frame_set(original_frame)
    
    @classmethod
    def apply_decimation(cls, obj, ratio):
        """Add a decimate modifier to reduce displayed polygon count.

        We deliberately do NOT call bpy.ops.object.modifier_apply: that operator
        requires Object Mode and a valid active-object context, and ghosts are
        normally created while the animator is in Pose Mode — applying would fail
        its poll there.  Ghosts are throwaway display objects, so leaving the
        modifier live is both correct and cheaper (no mesh rebuild).
        """
        decimate_mod = obj.modifiers.new("Ghost_Decimate", 'DECIMATE')
        decimate_mod.ratio = ratio
    
    @classmethod
    def apply_bone_ghost_material(cls, armature_obj, color, alpha):
        """Apply ghost visualization to armature bones.

        Blender 4.0 removed bone_groups entirely — bones now have individual .color properties.
        We use a version check to stay compatible with both 3.x and 4.x.
        """
        # Set armature display properties
        armature_obj.display_type = 'WIRE'
        armature_obj.data.display_type = 'WIRE'

        if not armature_obj.data.bones:
            return

        # Blender 4.0+ — per-bone color API (bone_groups removed)
        if hasattr(armature_obj.pose.bones[0], 'color'):
            for pose_bone in armature_obj.pose.bones:
                pose_bone.color.palette = 'CUSTOM'
                pose_bone.color.custom.normal  = color[:3]
                pose_bone.color.custom.select  = color[:3]
                pose_bone.color.custom.active  = color[:3]
        else:
            # Blender 3.x fallback — bone group color system
            if not armature_obj.pose.bone_groups:
                bone_group = armature_obj.pose.bone_groups.new(name="Ghost_Group")
            else:
                bone_group = armature_obj.pose.bone_groups[0]
            bone_group.color_set = 'CUSTOM'
            bone_group.colors.normal = color[:3]
            bone_group.colors.select = color[:3]
            bone_group.colors.active = color[:3]
            for pose_bone in armature_obj.pose.bones:
                pose_bone.bone_group = bone_group
    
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
        """Get or create a ghost material with specified color and alpha"""
        material_name = f"{cls.MATERIAL_PREFIX}_{color[0]:.1f}_{color[1]:.1f}_{color[2]:.1f}_{alpha:.2f}"
        material = bpy.data.materials.get(material_name)
        
        if material is None:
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
            
            # Get ghost settings
            ghost_mode = scene.tweenkis_ghost_mode
            steps     = scene.tweenkis_ghost_steps
            step_size = scene.tweenkis_ghost_step_size

            # In MESH mode, if an armature is active (animator's normal workflow),
            # automatically find the skinned mesh children instead of requiring
            # the user to manually select the mesh object.
            mesh_targets = []
            if ghost_mode == 'MESH':
                if active_obj.type == 'MESH':
                    mesh_targets = [active_obj]
                elif active_obj.type == 'ARMATURE':
                    # Find all mesh objects that use this armature via an Armature modifier
                    for obj in scene.objects:
                        if obj.type == 'MESH':
                            for mod in obj.modifiers:
                                if mod.type == 'ARMATURE' and mod.object == active_obj:
                                    mesh_targets.append(obj)
                                    break
                    if not mesh_targets:
                        self.report({'WARNING'}, "Tweenkis: No skinned mesh found attached to this armature")
                        return {'CANCELLED'}
                else:
                    self.report({'WARNING'}, "Tweenkis: Please select an Armature or Mesh for Mesh Mode")
                    return {'CANCELLED'}

            if ghost_mode == 'BONES' and active_obj.type != 'ARMATURE':
                self.report({'WARNING'}, "Tweenkis: Please select an Armature for Bones Mode")
                return {'CANCELLED'}

            # Clear existing ghosts to prevent duplicates
            GhostManager.clear_ghosts()

            future_color = (1.0, 0.2, 0.2)  # Red — future frames
            past_color   = (0.2, 0.2, 1.0)  # Blue — past frames

            for color, sign in [(future_color, 1), (past_color, -1)]:
                for i in range(1, steps + 1):
                    target_frame = current_frame + sign * (i * step_size)
                    if target_frame > scene.frame_end or target_frame < scene.frame_start:
                        break
                    alpha = 1.0 - (i / (steps + 1))
                    if ghost_mode == 'BONES':
                        GhostManager.create_bone_ghost(active_obj, target_frame, color, alpha)
                    else:
                        for mesh_obj in mesh_targets:
                            GhostManager.create_mesh_ghost(mesh_obj, target_frame, color, alpha)

            ghost_count = len(GhostManager.ensure_ghost_collection().objects)
            mode_name   = "Bones" if ghost_mode == 'BONES' else "Mesh"
            self.report({'INFO'}, f"Tweenkis: Created {ghost_count} {mode_name} ghosts")
            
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


# ---------------------------------------------------------------------------
# Ghost auto-update handler (frame_change_post)
# ---------------------------------------------------------------------------

def _ghost_frame_change_handler(scene, depsgraph=None):
    """
    Schedule a ghost re-creation whenever the frame changes.

    IMPORTANT: bpy.ops must NOT be called directly inside a frame_change_post
    handler — Blender's operator context is invalid at that point and calling
    operators from a handler crashes Blender.  Instead we register a
    zero-delay timer so the actual work runs back in the main event loop
    where operators have a proper context.
    """
    try:
        if not getattr(scene, 'tweenkis_ghost_update_on_release', False):
            return

        # Only act when there is already a ghost collection to update
        if not bpy.data.collections.get(GhostManager.COLLECTION_NAME):
            return

        ctx = bpy.context
        # Must be in Pose Mode with an active armature
        if not (ctx.active_object and
                ctx.active_object.type == 'ARMATURE' and
                ctx.mode == 'POSE'):
            return

        # Defer to a timer — runs in the main loop with a valid operator context
        def _do_ghost_update():
            try:
                if (bpy.context.active_object and
                        bpy.context.active_object.type == 'ARMATURE' and
                        bpy.context.mode == 'POSE'):
                    bpy.ops.tweenkis.create_ghosts()
            except Exception as e:
                print(f"Tweenkis Ghost Auto-Update (timer): {e}")
            return None  # returning None cancels the timer (don't repeat)

        # Only register if not already pending
        if not bpy.app.timers.is_registered(_do_ghost_update):
            bpy.app.timers.register(_do_ghost_update, first_interval=0.0)

    except Exception as e:
        print(f"Tweenkis Ghost Auto-Update Error: {e}")


def _ghost_update_on_release_changed(self, context):
    """
    Property update callback: register or unregister the frame-change handler
    whenever the 'Update on Release' checkbox is toggled.
    """
    if self.tweenkis_ghost_update_on_release:
        if _ghost_frame_change_handler not in bpy.app.handlers.frame_change_post:
            bpy.app.handlers.frame_change_post.append(_ghost_frame_change_handler)
    else:
        if _ghost_frame_change_handler in bpy.app.handlers.frame_change_post:
            bpy.app.handlers.frame_change_post.remove(_ghost_frame_change_handler)


def register():
    """Register ghost operators and properties"""
    try:
        bpy.utils.register_class(TWEENKIS_OT_CreateGhosts)
        bpy.utils.register_class(TWEENKIS_OT_ClearGhosts)
        bpy.utils.register_class(TWEENKIS_OT_UpdateGhosts)
        
        # Add scene properties
        bpy.types.Scene.tweenkis_ghost_mode = bpy.props.EnumProperty(
            items=[
                ('BONES', 'Bones Only', 'Fast ghost mode for armatures'),
                ('MESH', 'Mesh Mode', 'Full mesh ghost with decimation')
            ],
            name="Ghost Mode",
            description="Performance mode for ghost visualization",
            default='BONES'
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
        
        bpy.types.Scene.tweenkis_ghost_update_on_release = bpy.props.BoolProperty(
            name="Auto-Update Ghosts",
            description="Automatically recreate ghosts on every frame change (scrubbing, playback)",
            default=False,
            update=_ghost_update_on_release_changed,
        )
        
    except Exception as e:
        print(f"Tweenkis Ghost Registration Error: {e}")


def unregister():
    """Unregister ghost operators and properties"""
    try:
        # Always remove the frame-change handler on unregister
        if _ghost_frame_change_handler in bpy.app.handlers.frame_change_post:
            bpy.app.handlers.frame_change_post.remove(_ghost_frame_change_handler)

        bpy.utils.unregister_class(TWEENKIS_OT_UpdateGhosts)
        bpy.utils.unregister_class(TWEENKIS_OT_ClearGhosts)
        bpy.utils.unregister_class(TWEENKIS_OT_CreateGhosts)

        # Remove scene properties
        del bpy.types.Scene.tweenkis_ghost_mode
        del bpy.types.Scene.tweenkis_ghost_steps
        del bpy.types.Scene.tweenkis_ghost_step_size
        del bpy.types.Scene.tweenkis_ghost_update_on_release
        
    except Exception as e:
        print(f"Tweenkis Ghost Unregistration Error: {e}")