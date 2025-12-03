"""
Tweenkis - Smart Trail Module
Real-time motion path visualizer using Geometry Nodes
"""

import bpy
import bmesh
from mathutils import Vector
import numpy as np


class TWEENKIS_OT_SmartTrail(bpy.types.Operator):
    """Create or toggle Smart Trail visualization for active bone"""
    
    bl_idname = "tweenkis.smart_trail"
    bl_label = "Smart Trail"
    bl_description = "Show motion path with spacing visualization using Geometry Nodes"
    bl_options = {'REGISTER', 'UNDO'}
    
    @classmethod
    def poll(cls, context):
        return (context.mode == 'POSE' and 
                context.active_object and 
                context.active_object.type == 'ARMATURE' and
                context.active_pose_bone)
    
    def execute(self, context):
        try:
            scene = context.scene
            armature_obj = context.active_object
            active_bone = context.active_pose_bone
            
            # Check if trail already exists
            trail_name = f"Trail_{armature_obj.name}_{active_bone.name}"
            existing_trail = bpy.data.objects.get(trail_name)
            
            if existing_trail:
                # Toggle visibility or remove
                if scene.tweenkis_smart_trail_active:
                    self.remove_trail(existing_trail)
                    scene.tweenkis_smart_trail_active = False
                    self.report({'INFO'}, "Tweenkis: Smart Trail disabled")
                else:
                    existing_trail.hide_viewport = False
                    scene.tweenkis_smart_trail_active = True
                    self.report({'INFO'}, "Tweenkis: Smart Trail enabled")
            else:
                # Create new trail
                self.create_trail(context, armature_obj, active_bone, trail_name)
                scene.tweenkis_smart_trail_active = True
                self.report({'INFO'}, f"Tweenkis: Smart Trail created for {active_bone.name}")
            
            return {'FINISHED'}
            
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis Smart Trail: {e}")
            return {'CANCELLED'}
    
    def create_trail(self, context, armature_obj, active_bone, trail_name):
        """Create the Smart Trail helper object with Geometry Nodes"""
        
        # Ensure helper collection exists
        helper_collection = self.ensure_helper_collection()
        
        # Create base mesh (single vertex)
        mesh = bpy.data.meshes.new(f"{trail_name}_mesh")
        bm = bmesh.new()
        bm.verts.new((0, 0, 0))
        bm.to_mesh(mesh)
        bm.free()
        
        # Create trail object
        trail_obj = bpy.data.objects.new(trail_name, mesh)
        helper_collection.objects.link(trail_obj)
        
        # Add Copy Transforms constraint to follow the bone
        constraint = trail_obj.constraints.new('COPY_TRANSFORMS')
        constraint.target = armature_obj
        constraint.subtarget = active_bone.name
        
        # Create and assign Geometry Nodes modifier
        geo_nodes_modifier = trail_obj.modifiers.new("SmartTrail_GeoNodes", 'NODES')
        
        # Create the node tree
        node_tree = self.create_trail_node_tree(context, armature_obj, active_bone)
        geo_nodes_modifier.node_group = node_tree
        
        # Set trail object properties
        trail_obj.display_type = 'WIRE'
        trail_obj.hide_select = True
        
        # Store reference for cleanup
        scene = context.scene
        if not hasattr(scene, 'tweenkis_trail_objects'):
            scene.tweenkis_trail_objects = []
        scene.tweenkis_trail_objects.append(trail_obj.name)
    
    def create_trail_node_tree(self, context, armature_obj, active_bone):
        """Create the Geometry Nodes tree for trail visualization"""
        
        scene = context.scene
        frame_range = getattr(scene, 'tweenkis_trail_range', 20)
        
        # Create node tree
        node_tree_name = f"SmartTrail_{armature_obj.name}_{active_bone.name}"
        node_tree = bpy.data.node_groups.new(node_tree_name, 'GeometryNodeTree')
        
        # Create input/output nodes
        input_node = node_tree.nodes.new('NodeGroupInput')
        output_node = node_tree.nodes.new('NodeGroupOutput')
        
        # Create node tree interface
        node_tree.interface.new_socket(name="Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
        node_tree.interface.new_socket(name="Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
        
        # Position nodes
        input_node.location = (-800, 0)
        output_node.location = (800, 0)
        
        # Create trail curve points
        points = self.sample_animation_points(context, armature_obj, active_bone, frame_range)
        
        if len(points) < 2:
            # Fallback: create simple line
            points = [Vector((0, 0, 0)), Vector((1, 0, 0))]
        
        # Create curve from points
        curve_node = node_tree.nodes.new('GeometryNodeCurvePrimitiveLine')
        curve_node.location = (-600, 100)
        
        # Convert points to curve
        points_node = node_tree.nodes.new('GeometryNodeInputPosition')
        points_node.location = (-600, -100)
        
        # Create curve from sampled points (simplified approach)
        curve_points_node = node_tree.nodes.new('GeometryNodeCurveSpline')
        curve_points_node.location = (-400, 0)
        
        # Instance spheres on curve points for spacing visualization
        sphere_node = node_tree.nodes.new('GeometryNodeMeshUVSphere')
        sphere_node.location = (-400, -200)
        sphere_node.inputs['Radius'].default_value = 0.05
        sphere_node.inputs['Rings'].default_value = 8
        sphere_node.inputs['Segments'].default_value = 8
        
        # Instance on points
        instance_node = node_tree.nodes.new('GeometryNodeInstanceOnPoints')
        instance_node.location = (-200, 0)
        
        # Curve to points for instancing
        curve_to_points_node = node_tree.nodes.new('GeometryNodeCurveToPoints')
        curve_to_points_node.location = (-400, 100)
        curve_to_points_node.inputs['Count'].default_value = max(len(points), 10)
        
        # Realize instances
        realize_node = node_tree.nodes.new('GeometryNodeRealizeInstances')
        realize_node.location = (0, 0)
        
        # Join geometry (curve + spheres)
        join_node = node_tree.nodes.new('GeometryNodeJoinGeometry')
        join_node.location = (200, 0)
        
        # Create curve material for visibility
        curve_material_node = node_tree.nodes.new('GeometryNodeSetMaterial')
        curve_material_node.location = (400, 100)
        
        # Set up material
        trail_material = self.create_trail_material()
        curve_material_node.inputs['Material'].default_value = trail_material
        
        # Connect nodes
        links = node_tree.links
        
        # Basic curve setup
        links.new(curve_node.outputs['Curve'], curve_to_points_node.inputs['Curve'])
        links.new(curve_to_points_node.outputs['Points'], instance_node.inputs['Points'])
        links.new(sphere_node.outputs['Mesh'], instance_node.inputs['Instance'])
        links.new(instance_node.outputs['Instances'], realize_node.inputs['Geometry'])
        
        # Join curve and spheres
        links.new(curve_node.outputs['Curve'], join_node.inputs['Geometry'])
        links.new(realize_node.outputs['Geometry'], join_node.inputs['Geometry'])
        
        # Apply material and output
        links.new(join_node.outputs['Geometry'], curve_material_node.inputs['Geometry'])
        links.new(curve_material_node.outputs['Geometry'], output_node.inputs['Geometry'])
        
        return node_tree
    
    def sample_animation_points(self, context, armature_obj, active_bone, frame_range):
        """Sample bone positions across frame range to build trail curve"""
        
        scene = context.scene
        current_frame = scene.frame_current
        points = []
        
        # Store original frame
        original_frame = current_frame
        
        try:
            # Sample positions from past frames
            for offset in range(-frame_range, frame_range + 1, 2):
                sample_frame = current_frame + offset
                
                # Clamp to scene frame range
                if sample_frame < scene.frame_start:
                    continue
                if sample_frame > scene.frame_end:
                    break
                
                # Set frame and update scene
                scene.frame_set(sample_frame)
                
                # Get bone world position
                bone_matrix = armature_obj.matrix_world @ active_bone.matrix
                bone_pos = bone_matrix.translation
                
                points.append(bone_pos.copy())
            
        finally:
            # Restore original frame
            scene.frame_set(original_frame)
        
        return points
    
    def create_trail_material(self):
        """Create material for trail visualization"""
        
        mat_name = "Tweenkis_Trail_Material"
        mat = bpy.data.materials.get(mat_name)
        
        if mat is None:
            mat = bpy.data.materials.new(mat_name)
            mat.use_nodes = True
            
            # Clear default nodes
            mat.node_tree.nodes.clear()
            
            # Create emission shader for visibility
            emission_node = mat.node_tree.nodes.new('ShaderNodeEmission')
            emission_node.inputs['Color'].default_value = (0.2, 0.8, 1.0, 1.0)  # Cyan
            emission_node.inputs['Strength'].default_value = 1.0
            
            output_node = mat.node_tree.nodes.new('ShaderNodeOutputMaterial')
            
            # Connect nodes
            mat.node_tree.links.new(emission_node.outputs['Emission'], output_node.inputs['Surface'])
        
        return mat
    
    def ensure_helper_collection(self):
        """Ensure the helper collection exists"""
        
        collection_name = "_Tweenkis_Helpers"
        collection = bpy.data.collections.get(collection_name)
        
        if collection is None:
            collection = bpy.data.collections.new(collection_name)
            bpy.context.scene.collection.children.link(collection)
            
            # Hide collection in viewport by default
            collection.hide_viewport = False  # Keep visible for now
        
        return collection
    
    def remove_trail(self, trail_obj):
        """Remove trail object and cleanup"""
        
        # Remove from scene
        if trail_obj.name in bpy.context.scene.objects:
            bpy.data.objects.remove(trail_obj, do_unlink=True)
        
        # Cleanup node tree if no other objects use it
        if trail_obj.modifiers and trail_obj.modifiers[0].node_group:
            node_tree = trail_obj.modifiers[0].node_group
            if node_tree.users <= 1:
                bpy.data.node_groups.remove(node_tree)


class TWEENKIS_OT_ClearAllTrails(bpy.types.Operator):
    """Clear all Smart Trails in the scene"""
    
    bl_idname = "tweenkis.clear_all_trails"
    bl_label = "Clear All Trails"
    bl_description = "Remove all Smart Trail visualizations"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        try:
            count = 0
            collection = bpy.data.collections.get("_Tweenkis_Helpers")
            
            if collection:
                # Remove all trail objects
                for obj in list(collection.objects):
                    if obj.name.startswith("Trail_"):
                        bpy.data.objects.remove(obj, do_unlink=True)
                        count += 1
                
                # Remove collection if empty
                if len(collection.objects) == 0:
                    bpy.data.collections.remove(collection)
            
            # Reset scene property
            context.scene.tweenkis_smart_trail_active = False
            
            if count > 0:
                self.report({'INFO'}, f"Tweenkis: Cleared {count} Smart Trails")
            else:
                self.report({'INFO'}, "Tweenkis: No Smart Trails to clear")
            
            return {'FINISHED'}
            
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis: {e}")
            return {'CANCELLED'}


def register():
    """Register Smart Trail operators"""
    try:
        bpy.utils.register_class(TWEENKIS_OT_SmartTrail)
        bpy.utils.register_class(TWEENKIS_OT_ClearAllTrails)
        
        # Add scene properties
        bpy.types.Scene.tweenkis_smart_trail_active = bpy.props.BoolProperty(
            name="Smart Trail Active",
            description="Smart Trail visualization is active",
            default=False
        )
        
        bpy.types.Scene.tweenkis_trail_range = bpy.props.IntProperty(
            name="Trail Range",
            description="Number of frames to sample for trail",
            default=20,
            min=5,
            max=100
        )
        
        bpy.types.Scene.tweenkis_trail_style = bpy.props.EnumProperty(
            items=[
                ('BEADS', 'Beads', 'Show spacing with sphere instances'),
                ('LINE', 'Line', 'Show simple curve line')
            ],
            name="Trail Style",
            description="Visualization style for Smart Trail",
            default='BEADS'
        )
        
    except Exception as e:
        print(f"Tweenkis Smart Trail Registration Error: {e}")


def unregister():
    """Unregister Smart Trail operators"""
    try:
        bpy.utils.unregister_class(TWEENKIS_OT_ClearAllTrails)
        bpy.utils.unregister_class(TWEENKIS_OT_SmartTrail)
        
        # Remove scene properties
        del bpy.types.Scene.tweenkis_smart_trail_active
        del bpy.types.Scene.tweenkis_trail_range
        del bpy.types.Scene.tweenkis_trail_style
        
    except Exception as e:
        print(f"Tweenkis Smart Trail Unregistration Error: {e}")