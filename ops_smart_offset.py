"""
Tweenkis Smart Offset Operation - AnimAide-style pose offset propagation
Compatible with Blender 4.0+ and 5.0+
"""

import bpy
from mathutils import Vector, Quaternion
from . import utils_math
from .ops_tween import get_action_fcurves, smart_key_insert

# Compatibility wrapper for frame setting
def set_frame_safe(scene, frame):
    """Safely set frame with compatibility for different Blender versions"""
    try:
        scene.frame_set(frame)
    except Exception:
        # Fallback: set frame directly (scene.update() removed in Blender 2.8x)
        scene.frame_current = frame


class TWEENKIS_OT_SmartOffset(bpy.types.Operator):
    """Smart offset - propagate pose changes to surrounding frames with falloff"""
    
    bl_idname = "tweenkis.smart_offset"
    bl_label = "Smart Offset"
    bl_description = "Apply pose changes to surrounding frames with smooth falloff"
    bl_options = {'REGISTER', 'UNDO'}
    
    # Store original pose when entering smart offset mode
    _stored_poses = {}
    _stored_frame = None
    _is_active = False
    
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
            
            if not scene.tweenkis_smart_offset_active:
                self.report({'WARNING'}, "Tweenkis: Smart Offset mode is not active")
                return {'CANCELLED'}
            
            # Check if we have stored pose data
            if not hasattr(self.__class__, '_stored_poses') or not self.__class__._stored_poses:
                # Store current pose as original
                self._store_original_pose(armature_obj, selected_bones, current_frame)
                self.report({'INFO'}, "Tweenkis: Original pose stored. Modify pose and run again.")
                return {'FINISHED'}
            
            # Calculate delta from stored pose
            current_pose = self._get_current_pose(armature_obj, selected_bones)
            delta = self._calculate_delta(current_pose, self.__class__._stored_poses)
            
            if not delta:
                self.report({'WARNING'}, "Tweenkis: No pose changes detected")
                return {'CANCELLED'}
            
            # Apply delta to surrounding frames
            frame_range = scene.tweenkis_offset_range
            self._apply_offset_to_frames(armature_obj, selected_bones, current_frame, delta, frame_range)
            
            # Update stored pose to new pose
            self.__class__._stored_poses = current_pose
            
            self.report({'INFO'}, f"Tweenkis: Applied smart offset to ±{frame_range} frames")
            return {'FINISHED'}
            
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis: {e}")
            return {'CANCELLED'}
    
    @staticmethod
    def _bone_rotation_as_quat(pbone):
        """Normalize any rotation mode to a Quaternion (Euler has no reliable `-`)."""
        if pbone.rotation_mode == 'QUATERNION':
            return pbone.rotation_quaternion.copy()
        if pbone.rotation_mode == 'AXIS_ANGLE':
            angle, axis = pbone.rotation_axis_angle[0], Vector(pbone.rotation_axis_angle[1:4])
            return Quaternion(axis, angle)
        return pbone.rotation_euler.to_quaternion()

    def _store_original_pose(self, armature_obj, bone_names, frame):
        """Store the original pose for delta calculation"""
        try:
            pose_data = {}
            for bone_name in bone_names:
                if bone_name in armature_obj.pose.bones:
                    pbone = armature_obj.pose.bones[bone_name]
                    pose_data[bone_name] = {
                        'location': pbone.location.copy(),
                        # Always Quaternion — mathutils.Euler does not support subtraction
                        'rotation': self._bone_rotation_as_quat(pbone),
                        'scale': pbone.scale.copy(),
                        'rotation_mode': pbone.rotation_mode
                    }
            
            self.__class__._stored_poses = pose_data
            self.__class__._stored_frame = frame
            self.__class__._is_active = True
            
        except Exception as e:
            print(f"Tweenkis Error storing pose: {e}")
    
    def _get_current_pose(self, armature_obj, bone_names):
        """Get current pose data"""
        try:
            pose_data = {}
            for bone_name in bone_names:
                if bone_name in armature_obj.pose.bones:
                    pbone = armature_obj.pose.bones[bone_name]
                    pose_data[bone_name] = {
                        'location': pbone.location.copy(),
                        'rotation': self._bone_rotation_as_quat(pbone),
                        'scale': pbone.scale.copy(),
                        'rotation_mode': pbone.rotation_mode
                    }
            return pose_data
            
        except Exception as e:
            print(f"Tweenkis Error getting current pose: {e}")
            return {}
    
    def _calculate_delta(self, current_pose, stored_pose):
        """Calculate the difference between current and stored poses"""
        delta = {}

        for bone_name in current_pose:
            if bone_name not in stored_pose:
                continue
            try:
                current = current_pose[bone_name]
                stored = stored_pose[bone_name]

                delta_loc = current['location'] - stored['location']
                delta_scale = current['scale'] - stored['scale']

                # Relative rotation in quaternion space (works for all modes)
                stored_inv = stored['rotation'].inverted()
                delta_rot = current['rotation'] @ stored_inv

                delta[bone_name] = {
                    'location': delta_loc,
                    'rotation': delta_rot,
                    'scale': delta_scale,
                    'rotation_mode': current['rotation_mode']
                }
            except Exception as e:
                # Don't abort the whole batch if one bone's rotation math fails —
                # location/scale deltas on other bones should still apply.
                print(f"Tweenkis Error calculating delta for {bone_name}: {e}")

        return delta
    
    def _apply_offset_to_frames(self, armature_obj, bone_names, center_frame, delta, frame_range):
        """Apply offset with cosine falloff to surrounding frames"""
        try:
            original_frame = bpy.context.scene.frame_current
            
            # Apply to frames in both directions
            for frame_offset in range(-frame_range, frame_range + 1):
                target_frame = center_frame + frame_offset
                
                if target_frame <= 0:  # Skip invalid frames
                    continue
                
                # Calculate falloff weight
                distance_ratio = abs(frame_offset) / frame_range
                weight = utils_math.cosine_falloff(distance_ratio)
                
                if weight <= 0.001:  # Skip frames with negligible influence
                    continue
                
                # Set frame and get current pose
                set_frame_safe(bpy.context.scene, target_frame)
                
                # Apply weighted delta to each bone
                for bone_name in bone_names:
                    if bone_name in armature_obj.pose.bones and bone_name in delta:
                        pbone = armature_obj.pose.bones[bone_name]
                        bone_delta = delta[bone_name]
                        
                        # Apply weighted location delta
                        pbone.location += bone_delta['location'] * weight
                        
                        # Apply weighted scale delta
                        pbone.scale += bone_delta['scale'] * weight
                        
                        # Apply weighted rotation delta in quaternion space, then
                        # write back in the bone's native rotation mode.
                        identity = Quaternion()
                        weighted_delta_rot = utils_math.unclamped_slerp(
                            identity, bone_delta['rotation'], weight
                        )
                        mode = bone_delta['rotation_mode']
                        if mode == 'QUATERNION':
                            pbone.rotation_quaternion = pbone.rotation_quaternion @ weighted_delta_rot
                        elif mode == 'AXIS_ANGLE':
                            q = self._bone_rotation_as_quat(pbone) @ weighted_delta_rot
                            axis, angle = q.to_axis_angle()
                            pbone.rotation_axis_angle = (angle, axis.x, axis.y, axis.z)
                        else:
                            q = pbone.rotation_euler.to_quaternion() @ weighted_delta_rot
                            pbone.rotation_euler = q.to_euler(mode)
                
                # Key directly on pose bones (menu op needs a VIEW_3D UI context
                # and fails under scripts/MCP). Always key the center frame so the
                # user's live edit sticks; for neighbors, only key frames that
                # already had keys.
                if frame_offset == 0 or self._frame_has_keyframes(armature_obj, bone_names, target_frame):
                    smart_key_insert(armature_obj, bone_names)
            
            # Restore original frame
            set_frame_safe(bpy.context.scene, original_frame)
            
        except Exception as e:
            print(f"Tweenkis Error applying offset: {e}")
    
    def _frame_has_keyframes(self, armature_obj, bone_names, frame):
        """Check if the frame has keyframes for any of the specified bones"""
        try:
            if not armature_obj.animation_data or not armature_obj.animation_data.action:
                return False
                
            action  = armature_obj.animation_data.action
            fcurves = get_action_fcurves(action, armature_obj.animation_data)

            for fcurve in fcurves:
                for bone_name in bone_names:
                    if f'pose.bones["{bone_name}"]' in fcurve.data_path:
                        for keyframe in fcurve.keyframe_points:
                            if abs(keyframe.co[0] - frame) < 0.1:  # Close enough to frame
                                return True
            
            return False
            
        except Exception as e:
            print(f"Tweenkis Error checking keyframes: {e}")
            return False
    
    @classmethod
    def clear_stored_pose(cls):
        """Clear stored pose data"""
        cls._stored_poses = {}
        cls._stored_frame = None
        cls._is_active = False


# Property update function to clear stored pose when smart offset is disabled
def smart_offset_update(self, context):
    """Update function for smart offset property"""
    if not self.tweenkis_smart_offset_active:
        TWEENKIS_OT_SmartOffset.clear_stored_pose()


def register():
    """Register smart offset operator.

    The scene property tweenkis_smart_offset_active is registered here (with the
    update callback). __init__.py must NOT re-register it — the version defined
    here (with update=smart_offset_update) takes precedence.
    """
    try:
        bpy.utils.register_class(TWEENKIS_OT_SmartOffset)

        # Register the property with its update callback right here so the
        # callback is always wired correctly, regardless of import order.
        bpy.types.Scene.tweenkis_smart_offset_active = bpy.props.BoolProperty(
            name="Smart Offset Mode",
            description="Enable smart offset mode for pose propagation",
            default=False,
            update=smart_offset_update,
        )

    except Exception as e:
        print(f"Tweenkis Smart Offset Registration Error: {e}")


def unregister():
    """Unregister smart offset operator"""
    try:
        # Clear any stored data
        TWEENKIS_OT_SmartOffset.clear_stored_pose()
        bpy.utils.unregister_class(TWEENKIS_OT_SmartOffset)
    except Exception as e:
        print(f"Tweenkis Smart Offset Unregistration Error: {e}")