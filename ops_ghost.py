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
        """Create a ghost of an armature by duplicating and baking pose"""
        # Store current frame
        scene = bpy.context.scene
        original_frame = scene.frame_current
        
        try:
            # Set to target frame
            scene.frame_set(target_frame)
            
            # Duplicate armature
            ghost_obj = armature_obj.copy()
            ghost_obj.data = armature_obj.data.copy()  # Make single-user
            ghost_obj.name = f"Ghost_{armature_obj.name}_f{target_frame}"
            
            # Link to ghost collection
            collection = cls.ensure_ghost_collection()
            collection.objects.link(ghost_obj)
            
            # Make sure object is selected and active for pose operations
            bpy.context.view_layer.objects.active = ghost_obj
            ghost_obj.select_set(True)
            
            # Switch to pose mode and bake transforms
            if bpy.context.mode != 'POSE':
                bpy.ops.object.mode_set(mode='POSE')
            
            # Select all pose bones
            bpy.ops.pose.select_all(action='SELECT')
            
            # Apply visual transforms (bakes IK/constraints into raw transforms)
            bpy.ops.pose.visual_transform_apply()
            
            # Clear all constraints to prevent snapping back
            bpy.ops.pose.constraints_clear()
            
            # Switch back to object mode
            bpy.ops.object.mode_set(mode='OBJECT')
            
            # Clear animation data to freeze the pose
            if ghost_obj.animation_data:
                ghost_obj.animation_data_clear()
            
            # Apply ghost material to bones
            cls.apply_bone_ghost_material(ghost_obj, ghost_color, alpha)
            
            # Set object properties
            ghost_obj.display_type = 'WIRE'
            ghost_obj.show_in_front = True
            ghost_obj.hide_select = True
            
            return ghost_obj
            
        except Exception as e:
            print(f"Tweenkis Ghost: Error creating bone ghost - {e}")
            return None
        finally:
            # Restore original frame and selection
            scene.frame_set(original_frame)
            bpy.context.view_layer.objects.active = armature_obj
            armature_obj.select_set(True)
    
    @classmethod
    def create_mesh_ghost(cls, mesh_obj, target_frame, ghost_color, alpha):
        """Create a ghost of a mesh object with optimization for high poly"""
        # Store current frame
        scene = bpy.context.scene
        original_frame = scene.frame_current
        
        try:
            # Set to target frame
            scene.frame_set(target_frame)
            
            # Get evaluated (deformed) mesh
            depsgraph = bpy.context.evaluated_depsgraph_get()
            eval_obj = mesh_obj.evaluated_get(depsgraph)
            mesh_data = eval_obj.to_mesh()
            
            # Check vertex count for optimization
            vertex_count = len(mesh_data.vertices)
            needs_decimation = vertex_count > 25000
            
            # Create new object from mesh data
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
        """Apply decimate modifier to reduce polygon count"""
        decimate_mod = obj.modifiers.new("Ghost_Decimate", 'DECIMATE')
        decimate_mod.ratio = ratio
        
        # Apply the modifier
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_apply(modifier=decimate_mod.name)
    
    @classmethod
    def apply_bone_ghost_material(cls, armature_obj, color, alpha):
        """Apply ghost visualization to armature bones"""
        # Set armature display properties
        armature_obj.display_type = 'WIRE'
        armature_obj.data.display_type = 'WIRE'
        
        # Set color through armature properties
        if armature_obj.data.bones:
            # Create a custom bone group if needed
            if not armature_obj.pose.bone_groups:
                bone_group = armature_obj.pose.bone_groups.new(name="Ghost_Group")
            else:
                bone_group = armature_obj.pose.bone_groups[0]
            
            # Set bone group color
            bone_group.color_set = 'CUSTOM'
            bone_group.colors.normal = (*color[:3], alpha)
            bone_group.colors.select = (*color[:3], alpha)
            bone_group.colors.active = (*color[:3], alpha)
            
            # Assign all pose bones to this group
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
            
            # Set blend mode for transparency
            material.blend_method = 'BLEND'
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
            steps = scene.tweenkis_ghost_steps
            step_size = scene.tweenkis_ghost_step_size
            
            # Validate mode and object type
            if ghost_mode == 'BONES' and active_obj.type != 'ARMATURE':
                self.report({'WARNING'}, "Tweenkis: Please select an Armature for Bones Mode, or switch to Mesh Mode")
                return {'CANCELLED'}
            
            if ghost_mode == 'MESH' and active_obj.type != 'MESH':
                self.report({'WARNING'}, "Tweenkis: Please select a Mesh for Mesh Mode, or switch to Bones Mode")
                return {'CANCELLED'}
            
            # Clear existing ghosts to prevent duplicates
            GhostManager.clear_ghosts()
            
            # Create future ghosts (red)
            future_color = (1.0, 0.2, 0.2)  # Red
            for i in range(1, steps + 1):
                target_frame = current_frame + (i * step_size)
                if target_frame > scene.frame_end:
                    break
                
                alpha = 1.0 - (i / (steps + 1))  # Fade with distance
                
                if ghost_mode == 'BONES':
                    GhostManager.create_bone_ghost(active_obj, target_frame, future_color, alpha)
                else:
                    GhostManager.create_mesh_ghost(active_obj, target_frame, future_color, alpha)
            
            # Create past ghosts (blue)
            past_color = (0.2, 0.2, 1.0)  # Blue
            for i in range(1, steps + 1):
                target_frame = current_frame - (i * step_size)
                if target_frame < scene.frame_start:
                    break
                
                alpha = 1.0 - (i / (steps + 1))  # Fade with distance
                
                if ghost_mode == 'BONES':
                    GhostManager.create_bone_ghost(active_obj, target_frame, past_color, alpha)
                else:
                    GhostManager.create_mesh_ghost(active_obj, target_frame, past_color, alpha)
            
            ghost_count = len(GhostManager.ensure_ghost_collection().objects)
            mode_name = "Bones" if ghost_mode == 'BONES' else "Mesh"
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
            name="Update Only on Release",
            description="Only update ghosts when playback stops (performance mode)",
            default=False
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
        del bpy.types.Scene.tweenkis_ghost_mode
        del bpy.types.Scene.tweenkis_ghost_steps
        del bpy.types.Scene.tweenkis_ghost_step_size
        del bpy.types.Scene.tweenkis_ghost_update_on_release
        
    except Exception as e:
        print(f"Tweenkis Ghost Unregistration Error: {e}")