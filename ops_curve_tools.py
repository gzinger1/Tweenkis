"""
Tweenkis Curve Tools - Additional animation operators inspired by AnimAide
Features: Smooth, Wave/Noise, Blend to Neighbors, Scale operations
"""

import bpy
import bmesh
import math
from mathutils import Vector, Quaternion
from . import utils_math
from .ops_tween import get_pose_data, apply_pose_data, find_keyframes, set_frame_safe


def get_fcurve_data(armature_obj, bone_names, current_frame):
    """Get F-curve data for selected bones at current frame"""
    try:
        fcurve_data = []
        
        if not armature_obj.animation_data or not armature_obj.animation_data.action:
            return fcurve_data
            
        action = armature_obj.animation_data.action
        
        for bone_name in bone_names:
            bone_fcurves = []
            for fcurve in action.fcurves:
                if f'pose.bones["{bone_name}"]' in fcurve.data_path:
                    bone_fcurves.append(fcurve)
            
            if bone_fcurves:
                fcurve_data.append({
                    'bone_name': bone_name,
                    'fcurves': bone_fcurves
                })
        
        return fcurve_data
        
    except Exception as e:
        print(f"Tweenkis Error getting fcurve data: {e}")
        return []


def get_selected_keyframes(fcurve, current_frame):
    """Get selected keyframe indices on current frame"""
    try:
        selected_keys = []
        for i, keyframe in enumerate(fcurve.keyframe_points):
            if abs(keyframe.co[0] - current_frame) < 0.1:  # Close to current frame
                selected_keys.append(i)
        return selected_keys
    except Exception as e:
        print(f"Tweenkis Error getting selected keyframes: {e}")
        return []


class TWEENKIS_OT_Smooth(bpy.types.Operator):
    """Smooth animation curves by averaging neighboring keyframes"""
    
    bl_idname = "tweenkis.smooth"
    bl_label = "Smooth"
    bl_description = "Smooth animation curves using neighboring keyframe values"
    bl_options = {'REGISTER', 'UNDO'}
    
    @classmethod
    def poll(cls, context):
        return (context.mode == 'POSE' and 
                context.active_object and 
                context.active_object.type == 'ARMATURE' and
                context.selected_pose_bones)
    
    def execute(self, context):
        try:
            scene = context.scene
            armature_obj = context.active_object
            selected_bones = [bone.name for bone in context.selected_pose_bones]
            current_frame = scene.frame_current
            
            smooth_factor = scene.tweenkis_smooth_factor
            
            # Get F-curve data for selected bones
            fcurve_data = get_fcurve_data(armature_obj, selected_bones, current_frame)
            
            if not fcurve_data:
                self.report({'WARNING'}, "Tweenkis: No animation data found")
                return {'CANCELLED'}
            
            smoothed_count = 0
            
            for bone_data in fcurve_data:
                for fcurve in bone_data['fcurves']:
                    selected_keys = get_selected_keyframes(fcurve, current_frame)
                    
                    if not selected_keys:
                        continue
                        
                    # Apply smoothing to each selected keyframe
                    for key_index in selected_keys:
                        if key_index > 0 and key_index < len(fcurve.keyframe_points) - 1:\n                            # Get neighboring keyframes\n                            prev_key = fcurve.keyframe_points[key_index - 1]\n                            current_key = fcurve.keyframe_points[key_index]\n                            next_key = fcurve.keyframe_points[key_index + 1]\n                            \n                            # Calculate smooth value (average of neighbors)\n                            smooth_value = (prev_key.co[1] + next_key.co[1]) / 2.0\n                            \n                            # Apply smoothing with factor\n                            original_value = current_key.co[1]\n                            delta = smooth_value - original_value\n                            new_value = original_value + (delta * smooth_factor)\n                            \n                            current_key.co[1] = new_value\n                            smoothed_count += 1\n            \n            # Update keyframe handles\n            for bone_data in fcurve_data:\n                for fcurve in bone_data['fcurves']:\n                    fcurve.keyframe_points.handles_recalc()\n            \n            if smoothed_count > 0:\n                self.report({'INFO'}, f\"Tweenkis: Smoothed {smoothed_count} keyframes\")\n            else:\n                self.report({'WARNING'}, \"Tweenkis: No keyframes to smooth on current frame\")\n                \n            return {'FINISHED'}\n            \n        except Exception as e:\n            self.report({'ERROR'}, f\"Tweenkis: {e}\")\n            return {'CANCELLED'}\n\n\nclass TWEENKIS_OT_WaveNoise(bpy.types.Operator):\n    \"\"\"Add wave or noise variations to animation curves\"\"\"\n    \n    bl_idname = \"tweenkis.wave_noise\"\n    bl_label = \"Wave/Noise\"\n    bl_description = \"Add wave patterns or noise to animation curves\"\n    bl_options = {'REGISTER', 'UNDO'}\n    \n    mode: bpy.props.EnumProperty(\n        items=[\n            ('WAVE', 'Wave', 'Add sine wave pattern'),\n            ('NOISE', 'Noise', 'Add random noise variations')\n        ],\n        default='NOISE'\n    )\n    \n    @classmethod\n    def poll(cls, context):\n        return (context.mode == 'POSE' and \n                context.active_object and \n                context.active_object.type == 'ARMATURE' and\n                context.selected_pose_bones)\n    \n    def execute(self, context):\n        try:\n            scene = context.scene\n            armature_obj = context.active_object\n            selected_bones = [bone.name for bone in context.selected_pose_bones]\n            current_frame = scene.frame_current\n            \n            noise_strength = scene.tweenkis_noise_strength\n            \n            # Get F-curve data for selected bones\n            fcurve_data = get_fcurve_data(armature_obj, selected_bones, current_frame)\n            \n            if not fcurve_data:\n                self.report({'WARNING'}, \"Tweenkis: No animation data found\")\n                return {'CANCELLED'}\n            \n            modified_count = 0\n            \n            for bone_data in fcurve_data:\n                for fcurve in bone_data['fcurves']:\n                    selected_keys = get_selected_keyframes(fcurve, current_frame)\n                    \n                    if not selected_keys:\n                        continue\n                        \n                    # Apply noise/wave to each selected keyframe\n                    for key_index in selected_keys:\n                        keyframe = fcurve.keyframe_points[key_index]\n                        original_value = keyframe.co[1]\n                        \n                        if self.mode == 'WAVE':\n                            # Add sine wave based on frame number\n                            wave_offset = math.sin(current_frame * 0.1) * noise_strength\n                        else:  # NOISE\n                            # Add random noise\n                            import random\n                            random.seed(current_frame + key_index)  # Deterministic based on frame\n                            wave_offset = (random.random() - 0.5) * 2 * noise_strength\n                        \n                        keyframe.co[1] = original_value + wave_offset\n                        modified_count += 1\n            \n            # Update keyframe handles\n            for bone_data in fcurve_data:\n                for fcurve in bone_data['fcurves']:\n                    fcurve.keyframe_points.handles_recalc()\n            \n            mode_name = \"Wave\" if self.mode == 'WAVE' else \"Noise\"\n            self.report({'INFO'}, f\"Tweenkis: Applied {mode_name} to {modified_count} keyframes\")\n            return {'FINISHED'}\n            \n        except Exception as e:\n            self.report({'ERROR'}, f\"Tweenkis: {e}\")\n            return {'CANCELLED'}\n    \n    def draw(self, context):\n        layout = self.layout\n        layout.prop(self, \"mode\", expand=True)\n\n\nclass TWEENKIS_OT_BlendNeighbor(bpy.types.Operator):\n    \"\"\"Blend current pose toward neighboring keyframes\"\"\"\n    \n    bl_idname = \"tweenkis.blend_neighbor\"\n    bl_label = \"Blend to Neighbor\"\n    bl_description = \"Blend current pose toward left or right neighboring keyframes\"\n    bl_options = {'REGISTER', 'UNDO'}\n    \n    direction: bpy.props.EnumProperty(\n        items=[\n            ('LEFT', 'Left', 'Blend toward left keyframe'),\n            ('RIGHT', 'Right', 'Blend toward right keyframe')\n        ],\n        default='RIGHT'\n    )\n    \n    factor: bpy.props.FloatProperty(\n        name=\"Blend Factor\",\n        description=\"How much to blend toward neighbor\",\n        default=0.5,\n        min=0.0,\n        max=1.0\n    )\n    \n    @classmethod\n    def poll(cls, context):\n        return (context.mode == 'POSE' and \n                context.active_object and \n                context.active_object.type == 'ARMATURE' and\n                context.selected_pose_bones)\n    \n    def execute(self, context):\n        try:\n            scene = context.scene\n            armature_obj = context.active_object\n            selected_bones = [bone.name for bone in context.selected_pose_bones]\n            current_frame = scene.frame_current\n            \n            # Find surrounding keyframes\n            prev_frame, next_frame = find_keyframes(armature_obj, selected_bones, current_frame)\n            \n            if prev_frame is None and next_frame is None:\n                self.report({'WARNING'}, \"Tweenkis: No neighboring keyframes found\")\n                return {'CANCELLED'}\n            \n            # Determine target frame based on direction\n            if self.direction == 'LEFT' and prev_frame is not None:\n                target_frame = prev_frame\n            elif self.direction == 'RIGHT' and next_frame is not None:\n                target_frame = next_frame\n            else:\n                # Fallback to available frame\n                target_frame = next_frame if next_frame is not None else prev_frame\n            \n            if target_frame is None:\n                self.report({'WARNING'}, f\"Tweenkis: No {self.direction.lower()} keyframe found\")\n                return {'CANCELLED'}\n            \n            # Get current and target poses\n            current_pose = get_pose_data(armature_obj, selected_bones, current_frame)\n            target_pose = get_pose_data(armature_obj, selected_bones, target_frame)\n            \n            # Calculate blended pose\n            blended_pose = {}\n            for bone_name in selected_bones:\n                if bone_name in current_pose and bone_name in target_pose:\n                    current_data = current_pose[bone_name]\n                    target_data = target_pose[bone_name]\n                    \n                    # Blend location and scale\n                    blended_location = utils_math.unclamped_lerp(current_data['location'], target_data['location'], self.factor)\n                    blended_scale = utils_math.unclamped_lerp(current_data['scale'], target_data['scale'], self.factor)\n                    \n                    # Blend rotation\n                    if current_data['rotation_mode'] == 'QUATERNION':\n                        blended_rotation = utils_math.unclamped_slerp(current_data['rotation'], target_data['rotation'], self.factor)\n                    else:\n                        # For euler rotations\n                        current_quat = current_data['rotation'].to_quaternion()\n                        target_quat = target_data['rotation'].to_quaternion()\n                        blended_quat = utils_math.unclamped_slerp(current_quat, target_quat, self.factor)\n                        blended_rotation = blended_quat.to_euler(current_data['rotation'].order)\n                    \n                    blended_pose[bone_name] = {\n                        'location': blended_location,\n                        'rotation': blended_rotation,\n                        'scale': blended_scale,\n                        'rotation_mode': current_data['rotation_mode']\n                    }\n            \n            # Apply the blended pose\n            apply_pose_data(armature_obj, blended_pose)\n            \n            # Insert keyframes\n            bpy.ops.anim.keyframe_insert_menu(type='LocRotScale')\n            \n            direction_name = \"left\" if self.direction == 'LEFT' else \"right\"\n            self.report({'INFO'}, f\"Tweenkis: Blended {self.factor:.1%} toward {direction_name} neighbor\")\n            return {'FINISHED'}\n            \n        except Exception as e:\n            self.report({'ERROR'}, f\"Tweenkis: {e}\")\n            return {'CANCELLED'}\n    \n    def draw(self, context):\n        layout = self.layout\n        layout.prop(self, \"direction\", expand=True)\n        layout.prop(self, \"factor\", slider=True)\n\n\ndef register():\n    \"\"\"Register curve tool operators\"\"\"\n    try:\n        bpy.utils.register_class(TWEENKIS_OT_Smooth)\n        bpy.utils.register_class(TWEENKIS_OT_WaveNoise)\n        bpy.utils.register_class(TWEENKIS_OT_BlendNeighbor)\n    except Exception as e:\n        print(f\"Tweenkis Curve Tools Registration Error: {e}\")\n\n\ndef unregister():\n    \"\"\"Unregister curve tool operators\"\"\"\n    try:\n        bpy.utils.unregister_class(TWEENKIS_OT_BlendNeighbor)\n        bpy.utils.unregister_class(TWEENKIS_OT_WaveNoise)\n        bpy.utils.unregister_class(TWEENKIS_OT_Smooth)\n    except Exception as e:\n        print(f\"Tweenkis Curve Tools Unregistration Error: {e}\")