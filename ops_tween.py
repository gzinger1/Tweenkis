"""
Tweenkis Tween Operations - Core unclamped tweening with smart keying
Compatible with Blender 4.0+ and 5.0+
Implements percentage-based breakdowns with intelligent channel detection
"""

import bpy
from mathutils import Vector, Quaternion
from .utils_math import unclamped_slerp, unclamped_lerp

# Blender 5.0 compatibility for frame operations
def set_frame_safe(scene, frame):
    """Safely set frame with compatibility for different Blender versions"""
    try:
        scene.frame_set(frame)
    except:
        # Fallback for potential API changes
        scene.frame_current = frame
        scene.update()


def find_keyframes(armature_obj, bone_names, current_frame):
    """
    Find previous and next keyframes for the specified bones.
    
    Critical Fix: If standing ON a keyframe, find keys strictly before and after.
    Example: If on frame 10 with keys at [0, 10, 20], Prev=0, Next=20
    """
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
        
        # Find closest previous and next keyframes (strictly less than / greater than current)
        sorted_times = sorted(keyframe_times)
        
        for time in sorted_times:
            if time < current_frame:  # Strictly less than current frame
                prev_frame = time
            elif time > current_frame:  # Strictly greater than current frame
                if next_frame is None:  # Get the first one that's greater
                    next_frame = time
                    break
                
        return prev_frame, next_frame
        
    except Exception as e:
        print(f"Tweenkis Error finding keyframes: {e}")
        return None, None


def get_existing_channels(armature_obj, bone_names):
    """
    Analyze which channels (location, rotation, scale) already have F-curves.
    Returns dict: {bone_name: {'location': bool, 'rotation': bool, 'scale': bool}}
    """
    try:
        channels = {}
        
        if not armature_obj.animation_data or not armature_obj.animation_data.action:
            return channels
            
        action = armature_obj.animation_data.action
        
        for bone_name in bone_names:
            channels[bone_name] = {'location': False, 'rotation': False, 'scale': False}
            
            for fcurve in action.fcurves:
                if f'pose.bones["{bone_name}"]' in fcurve.data_path:
                    if 'location' in fcurve.data_path:
                        channels[bone_name]['location'] = True
                    elif any(rot_prop in fcurve.data_path for rot_prop in ['rotation_quaternion', 'rotation_euler', 'rotation_axis_angle']):
                        channels[bone_name]['rotation'] = True
                    elif 'scale' in fcurve.data_path:
                        channels[bone_name]['scale'] = True
        
        return channels
        
    except Exception as e:
        print(f"Tweenkis Error getting existing channels: {e}")
        return {}


def smart_key_insert(armature_obj, bone_names):
    """
    Smart keying: Only insert keys for channels that already have F-curves.
    Keeps the graph editor clean by not creating unnecessary channels.
    """
    try:
        # Get existing channels for each bone
        existing_channels = get_existing_channels(armature_obj, bone_names)
        
        # Build keyframe type string based on existing channels
        for bone_name in bone_names:
            if bone_name in existing_channels:
                pbone = armature_obj.pose.bones.get(bone_name)
                if not pbone:
                    continue
                
                # Select only this bone for targeted keyframe insertion
                for bone in armature_obj.pose.bones:
                    bone.bone.select = False
                pbone.bone.select = True
                
                channels = existing_channels[bone_name]
                keyframe_types = []
                
                if channels['location']:
                    keyframe_types.append('Location')
                if channels['rotation']:
                    keyframe_types.append('Rotation')
                if channels['scale']:
                    keyframe_types.append('Scaling')
                
                # Insert keys for existing channels only
                if keyframe_types:
                    for keyframe_type in keyframe_types:
                        bpy.ops.anim.keyframe_insert(type=keyframe_type)
        
        # Restore bone selection
        for bone_name in bone_names:
            pbone = armature_obj.pose.bones.get(bone_name)
            if pbone:
                pbone.bone.select = True
                
    except Exception as e:
        print(f"Tweenkis Error in smart key insert: {e}")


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
                    
                    # Handle different rotation modes - convert all to quaternion for consistent interpolation
                    if pbone.rotation_mode == 'QUATERNION':
                        rotation = pbone.rotation_quaternion.copy()
                    elif pbone.rotation_mode == 'AXIS_ANGLE':
                        # Convert AXIS_ANGLE to Quaternion before storing
                        rotation = pbone.rotation_axis_angle
                        angle, axis = rotation[0], Vector(rotation[1:4])
                        rotation = Quaternion(axis, angle)
                    else:
                        # Euler modes - convert to quaternion for consistent interpolation
                        rotation = pbone.rotation_euler.to_quaternion()
                    
                    pose_data[bone_name] = {
                        'location': pbone.location.copy(),
                        'rotation': rotation,
                        'scale': pbone.scale.copy(),
                        'rotation_mode': pbone.rotation_mode
                    }
            
            return pose_data
            
        finally:
            # Restore original frame - guaranteed to execute even if errors occur
            set_frame_safe(bpy.context.scene, original_frame)
        
    except Exception as e:
        print(f"Tweenkis Error getting pose data: {e}")
        return {}


def apply_pose_data(armature_obj, pose_data):
    """Apply pose data to armature with proper rotation mode conversion"""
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
    """Get F-curve data for specified bones (compatibility function for curve tools)"""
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
    """Get selected keyframes for an F-curve at or near the current frame (compatibility function)"""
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


class TWEENKIS_OT_ApplyTween(bpy.types.Operator):
    """Apply percentage-based tween with smart keying"""
    
    bl_idname = "tweenkis.apply_tween"
    bl_label = "Apply Tween"
    bl_description = "Apply unclamped tween with smart keying"
    bl_options = {'REGISTER', 'UNDO'}
    
    factor: bpy.props.FloatProperty(
        name="Tween Factor",
        description="Tween percentage (-100% to 200%)",
        default=50.0,
        min=-100.0,
        max=200.0
    )
    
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
            
            # Convert percentage to interpolation factor
            tween_factor = self.factor / 100.0
            
            # Find surrounding keyframes
            prev_frame, next_frame = find_keyframes(armature_obj, selected_bones, current_frame)
            
            # Handle edge cases according to spec
            current_pose = get_pose_data(armature_obj, selected_bones, current_frame)
            
            if prev_frame is None and next_frame is None:
                self.report({'WARNING'}, "Tweenkis: No keyframes found for tween")
                return {'CANCELLED'}
            elif prev_frame is None:
                # No previous keyframe, use current pose as prev
                prev_pose = current_pose
                next_pose = get_pose_data(armature_obj, selected_bones, next_frame)
            elif next_frame is None:
                # No next keyframe, use current pose as next
                prev_pose = get_pose_data(armature_obj, selected_bones, prev_frame)
                next_pose = current_pose
            else:
                # Normal case: both keyframes exist
                prev_pose = get_pose_data(armature_obj, selected_bones, prev_frame)
                next_pose = get_pose_data(armature_obj, selected_bones, next_frame)
            
            # Calculate tween using unclamped interpolation
            tweened_pose = {}
            for bone_name in selected_bones:
                if bone_name in prev_pose and bone_name in next_pose:
                    prev_data = prev_pose[bone_name]
                    next_data = next_pose[bone_name]
                    
                    # Interpolate using unclamped math (supports overshoot and anticipation)
                    tweened_location = unclamped_lerp(prev_data['location'], next_data['location'], tween_factor)
                    tweened_scale = unclamped_lerp(prev_data['scale'], next_data['scale'], tween_factor)
                    tweened_rotation = unclamped_slerp(prev_data['rotation'], next_data['rotation'], tween_factor)
                    
                    tweened_pose[bone_name] = {
                        'location': tweened_location,
                        'rotation': tweened_rotation,
                        'scale': tweened_scale,
                        'rotation_mode': prev_data['rotation_mode']
                    }
            
            # Apply the tweened pose
            apply_pose_data(armature_obj, tweened_pose)
            
            # Smart keying: Only key channels that already have F-curves
            smart_key_insert(armature_obj, selected_bones)
            
            # Success message
            self.report({'INFO'}, f"Tween Applied: {self.factor:.0f}%")
            return {'FINISHED'}
            
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis Error: {e}")
            return {'CANCELLED'}


# Quick access operators for common percentages
class TWEENKIS_OT_Tween25(bpy.types.Operator):
    """Apply 25% tween"""
    bl_idname = "tweenkis.tween_25"
    bl_label = "25%"
    bl_description = "Apply 25% tween"
    bl_options = {'REGISTER', 'UNDO'}
    
    @classmethod
    def poll(cls, context):
        return TWEENKIS_OT_ApplyTween.poll(context)
    
    def execute(self, context):
        return bpy.ops.tweenkis.apply_tween(factor=25.0)


class TWEENKIS_OT_Tween50(bpy.types.Operator):
    """Apply 50% tween"""
    bl_idname = "tweenkis.tween_50"
    bl_label = "50%"
    bl_description = "Apply 50% tween"
    bl_options = {'REGISTER', 'UNDO'}
    
    @classmethod
    def poll(cls, context):
        return TWEENKIS_OT_ApplyTween.poll(context)
    
    def execute(self, context):
        return bpy.ops.tweenkis.apply_tween(factor=50.0)


class TWEENKIS_OT_Tween75(bpy.types.Operator):
    """Apply 75% tween"""
    bl_idname = "tweenkis.tween_75"
    bl_label = "75%"
    bl_description = "Apply 75% tween"
    bl_options = {'REGISTER', 'UNDO'}
    
    @classmethod
    def poll(cls, context):
        return TWEENKIS_OT_ApplyTween.poll(context)
    
    def execute(self, context):
        return bpy.ops.tweenkis.apply_tween(factor=75.0)


def register():
    """Register tween operators"""
    try:
        bpy.utils.register_class(TWEENKIS_OT_ApplyTween)
        bpy.utils.register_class(TWEENKIS_OT_Tween25)
        bpy.utils.register_class(TWEENKIS_OT_Tween50)
        bpy.utils.register_class(TWEENKIS_OT_Tween75)
    except Exception as e:
        print(f"Tweenkis Tween Operators Registration Error: {e}")


def unregister():
    """Unregister tween operators"""
    try:
        bpy.utils.unregister_class(TWEENKIS_OT_Tween75)
        bpy.utils.unregister_class(TWEENKIS_OT_Tween50)
        bpy.utils.unregister_class(TWEENKIS_OT_Tween25)
        bpy.utils.unregister_class(TWEENKIS_OT_ApplyTween)
    except Exception as e:
        print(f"Tweenkis Tween Operators Unregistration Error: {e}")