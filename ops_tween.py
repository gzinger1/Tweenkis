"""
Tweenkis Tween Operations - Core unclamped tweening and push/pull functionality
Compatible with Blender 4.0+ and 5.0+
"""

import bpy
import bmesh
from mathutils import Vector, Quaternion
from .utils_math import unclamped_slerp, unclamped_lerp
from . import utils_math

# Blender 5.0 compatibility for frame operations
def set_frame_safe(scene, frame):
    """Safely set frame with compatibility for different Blender versions"""
    try:
        scene.frame_set(frame)
    except:
        # Fallback for potential API changes
        scene.frame_current = frame
        scene.update()


def get_pose_data(armature_obj, bone_names, frame):
    """Extract pose data for specified bones at a specific frame"""
    try:
        # Store current frame
        original_frame = bpy.context.scene.frame_current
        
        try:
            # Set frame and update scene with compatibility wrapper
            set_frame_safe(bpy.context.scene, frame)
            
            pose_data = {}
            for bone_name in bone_names:
                if bone_name in armature_obj.pose.bones:
                    pbone = armature_obj.pose.bones[bone_name]
                    
                    # Handle different rotation modes
                    if pbone.rotation_mode == 'QUATERNION':
                        rotation = pbone.rotation_quaternion.copy()
                    elif pbone.rotation_mode == 'AXIS_ANGLE':
                        # Convert AXIS_ANGLE to Quaternion before storing
                        rotation = pbone.rotation_axis_angle
                        # rotation_axis_angle returns (angle, axis), convert to quaternion
                        angle, axis = rotation[0], Vector(rotation[1:4])
                        rotation = Quaternion(axis, angle)
                    else:
                        # Euler modes - convert to quaternion for consistent interpolation
                        rotation = pbone.rotation_euler.to_quaternion()
                    
                    pose_data[bone_name] = {
                        'location': pbone.location.copy(),
                        'rotation': rotation,
                        'scale': pbone.scale.copy(),
                        'rotation_mode': pbone.rotation_mode,
                        'original_rotation': pbone.rotation_quaternion.copy() if pbone.rotation_mode == 'QUATERNION' else 
                                           pbone.rotation_axis_angle[:] if pbone.rotation_mode == 'AXIS_ANGLE' else 
                                           pbone.rotation_euler.copy()
                    }
            
            return pose_data
            
        finally:
            # Restore original frame - guaranteed to execute even if errors occur
            set_frame_safe(bpy.context.scene, original_frame)
        
    except Exception as e:
        print(f"Tweenkis Error getting pose data: {e}")
        return {}


def apply_pose_data(armature_obj, pose_data):
    """Apply pose data to armature"""
    try:
        for bone_name, data in pose_data.items():
            if bone_name in armature_obj.pose.bones:
                pbone = armature_obj.pose.bones[bone_name]
                pbone.location = data['location']
                
                # Handle rotation based on original rotation mode
                if data['rotation_mode'] == 'QUATERNION':
                    pbone.rotation_quaternion = data['rotation']
                elif data['rotation_mode'] == 'AXIS_ANGLE':
                    # Convert quaternion back to axis-angle
                    axis, angle = data['rotation'].to_axis_angle()
                    pbone.rotation_axis_angle = (angle, axis.x, axis.y, axis.z)
                else:
                    # Convert quaternion back to euler
                    pbone.rotation_euler = data['rotation'].to_euler(data['rotation_mode'])
                    
                pbone.scale = data['scale']
                
    except Exception as e:
        print(f"Tweenkis Error applying pose data: {e}")


def get_fcurve_data(armature_obj, bone_names, current_frame):
    """Get F-curve data for specified bones"""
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
        print(f"Tweenkis Error getting F-curve data: {e}")
        return []


def get_selected_keyframes(fcurve, current_frame):
    """Get selected keyframes for an F-curve at or near the current frame"""
    try:
        selected_keys = []
        
        # Find keyframes at the current frame
        for i, keyframe in enumerate(fcurve.keyframe_points):
            if abs(keyframe.co[0] - current_frame) < 0.5:  # Within half frame tolerance
                if keyframe.select_control_point:  # If keyframe is selected
                    selected_keys.append(i)
        
        # If no selected keyframes at current frame, return all keyframes at current frame
        if not selected_keys:
            for i, keyframe in enumerate(fcurve.keyframe_points):
                if abs(keyframe.co[0] - current_frame) < 0.5:
                    selected_keys.append(i)
        
        return selected_keys
        
    except Exception as e:
        print(f"Tweenkis Error getting selected keyframes: {e}")
        return []


def find_keyframes(armature_obj, bone_names, current_frame):
    """Find previous and next keyframes for the specified bones"""
    try:
        prev_frame = None
        next_frame = None
        
        if not armature_obj.animation_data or not armature_obj.animation_data.action:
            return prev_frame, next_frame
            
        action = armature_obj.animation_data.action
        
        # Collect all keyframe times for selected bones
        keyframe_times = set()
        for fcurve in action.fcurves:
            # Check if this fcurve belongs to one of our bones
            for bone_name in bone_names:
                if f'pose.bones["{bone_name}"]' in fcurve.data_path:
                    for keyframe in fcurve.keyframe_points:
                        keyframe_times.add(int(keyframe.co[0]))
                    break
        
        # Find closest previous and next keyframes
        sorted_times = sorted(keyframe_times)
        
        for time in sorted_times:
            if time < current_frame:
                prev_frame = time
            elif time > current_frame:
                next_frame = time
                break
                
        return prev_frame, next_frame
        
    except Exception as e:
        print(f"Tweenkis Error finding keyframes: {e}")
        return None, None


class TWEENKIS_OT_Breakdown(bpy.types.Operator):
    """Apply unclamped tween breakdown between keyframes"""
    
    bl_idname = "tweenkis.breakdown"
    bl_label = "Breakdown"
    bl_description = "Apply unclamped tween with overshoot and anticipation support"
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
            
            # Get overshoot factor from scene property (convert percentage to factor)
            factor = scene.tweenkis_overshoot / 100.0
            
            # Find surrounding keyframes
            prev_frame, next_frame = find_keyframes(armature_obj, selected_bones, current_frame)
            
            if prev_frame is None or next_frame is None:
                self.report({'WARNING'}, "Tweenkis: Need keyframes before and after current frame")
                return {'CANCELLED'}
            
            # Get pose data from keyframes
            prev_pose = get_pose_data(armature_obj, selected_bones, prev_frame)
            next_pose = get_pose_data(armature_obj, selected_bones, next_frame)
            
            # Calculate tween
            tweened_pose = {}
            for bone_name in selected_bones:
                if bone_name in prev_pose and bone_name in next_pose:
                    prev_data = prev_pose[bone_name]
                    next_data = next_pose[bone_name]
                    
                    # Interpolate location and scale using imported functions
                    tweened_location = unclamped_lerp(prev_data['location'], next_data['location'], factor)
                    tweened_scale = unclamped_lerp(prev_data['scale'], next_data['scale'], factor)
                    
                    # Interpolate rotation - all rotations are now stored as quaternions
                    tweened_rotation = unclamped_slerp(prev_data['rotation'], next_data['rotation'], factor)
                    
                    tweened_pose[bone_name] = {
                        'location': tweened_location,
                        'rotation': tweened_rotation,
                        'scale': tweened_scale,
                        'rotation_mode': prev_data['rotation_mode']
                    }
            
            # Apply the tweened pose
            apply_pose_data(armature_obj, tweened_pose)
            
            # Insert keyframes
            bpy.ops.anim.keyframe_insert_menu(type='LocRotScale')
            
            # Success message
            self.report({'INFO'}, f"Tweenkis: Applied {scene.tweenkis_overshoot:.0f}% tween")
            return {'FINISHED'}
            
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis: {e}")
            return {'CANCELLED'}


class TWEENKIS_OT_QuickTween(bpy.types.Operator):
    """Quick tween with preset factor"""
    
    bl_idname = "tweenkis.quick_tween"
    bl_label = "Quick Tween"
    bl_description = "Apply quick tween with preset factor"
    bl_options = {'REGISTER', 'UNDO'}
    
    factor: bpy.props.FloatProperty(name="Factor", default=50.0)
    
    @classmethod
    def poll(cls, context):
        return (context.mode == 'POSE' and 
                context.active_object and 
                context.active_object.type == 'ARMATURE' and
                context.selected_pose_bones)
    
    def execute(self, context):
        try:
            # Set the scene property to our factor
            context.scene.tweenkis_overshoot = self.factor
            
            # Call the main breakdown operator
            return bpy.ops.tweenkis.breakdown()
            
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis: {e}")
            return {'CANCELLED'}


class TWEENKIS_OT_PushPull(bpy.types.Operator):
    """Push or pull pose relative to surrounding keyframes"""
    
    bl_idname = "tweenkis.push_pull"
    bl_label = "Push/Pull"
    bl_description = "Exaggerate (push) or flatten (pull) the current pose"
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
            
            # Get push/pull factor
            factor = scene.tweenkis_push_pull
            
            # Find surrounding keyframes
            prev_frame, next_frame = find_keyframes(armature_obj, selected_bones, current_frame)
            
            if prev_frame is None or next_frame is None:
                self.report({'WARNING'}, "Tweenkis: Need keyframes before and after current frame")
                return {'CANCELLED'}
            
            # Get pose data
            current_pose = get_pose_data(armature_obj, selected_bones, current_frame)
            prev_pose = get_pose_data(armature_obj, selected_bones, prev_frame)
            next_pose = get_pose_data(armature_obj, selected_bones, next_frame)
            
            # Calculate push/pull
            pushed_pose = utils_math.calculate_push_pull(current_pose, prev_pose, next_pose, factor)
            
            # Apply the result
            apply_pose_data(armature_obj, pushed_pose)
            
            # Insert keyframes
            bpy.ops.anim.keyframe_insert_menu(type='LocRotScale')
            
            # Success message
            action = "Pushed" if factor > 1.0 else "Pulled" if factor < 1.0 else "Centered"
            self.report({'INFO'}, f"Tweenkis: {action} pose by {factor:.2f}x")
            return {'FINISHED'}
            
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis: {e}")
            return {'CANCELLED'}


def register():
    """Register tween operators"""
    try:
        bpy.utils.register_class(TWEENKIS_OT_Breakdown)
        bpy.utils.register_class(TWEENKIS_OT_QuickTween)
        bpy.utils.register_class(TWEENKIS_OT_PushPull)
    except Exception as e:
        print(f"Tweenkis Tween Operators Registration Error: {e}")


def unregister():
    """Unregister tween operators"""
    try:
        bpy.utils.unregister_class(TWEENKIS_OT_PushPull)
        bpy.utils.unregister_class(TWEENKIS_OT_QuickTween)
        bpy.utils.unregister_class(TWEENKIS_OT_Breakdown)
    except Exception as e:
        print(f"Tweenkis Tween Operators Unregistration Error: {e}")