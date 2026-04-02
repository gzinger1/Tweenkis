"""
Mathematical utilities for Tweenkis Animation Tools
Implements custom unclamped interpolation algorithms
"""

import mathutils
from math import acos, sin, pi, cos


def unclamped_slerp(q1, q2, factor):
    """
    Custom spherical linear interpolation that supports overshoot and anticipation.
    
    Args:
        q1 (mathutils.Quaternion): Start quaternion
        q2 (mathutils.Quaternion): End quaternion  
        factor (float): Interpolation factor (can be < 0 or > 1)
        
    Returns:
        mathutils.Quaternion: Interpolated quaternion
    """
    try:
        # Ensure quaternions are normalized
        q1 = q1.normalized()
        q2 = q2.normalized()
        
        # Calculate dot product
        dot = q1.dot(q2)
        
        # Choose shortest path (prevent 180° flipping)
        if dot < 0.0:
            q2 = -q2
            dot = -dot
            
        # Clamp dot product to avoid numerical errors
        dot = max(-1.0, min(1.0, dot))
        
        # If quaternions are very close, use linear interpolation (Nlerp)
        if dot > 0.9995:
            result = q1 * (1.0 - factor) + q2 * factor
            return result.normalized()
            
        # The magic formula for unclamped slerp
        theta = acos(dot)
        sin_theta = sin(theta)
        
        # Avoid division by zero
        if abs(sin_theta) < 1e-6:
            result = q1 * (1.0 - factor) + q2 * factor
            return result.normalized()
            
        w1 = sin((1.0 - factor) * theta) / sin_theta
        w2 = sin(factor * theta) / sin_theta
        
        result = q1 * w1 + q2 * w2
        return result.normalized()
        
    except Exception as e:
        print(f"Tweenkis Math Error in unclamped_slerp: {e}")
        # Fallback to linear interpolation
        result = q1 * (1.0 - factor) + q2 * factor
        return result.normalized()


def unclamped_lerp(start, end, factor):
    """
    Linear interpolation for location and scale (naturally supports overshoot).
    
    Args:
        start (mathutils.Vector): Start vector
        end (mathutils.Vector): End vector
        factor (float): Interpolation factor (can be < 0 or > 1)
        
    Returns:
        mathutils.Vector: Interpolated vector
    """
    try:
        return start + (end - start) * factor
    except Exception as e:
        print(f"Tweenkis Math Error in unclamped_lerp: {e}")
        return start.copy()


def cosine_falloff(distance_ratio):
    """
    Calculate smooth cosine falloff weight.
    
    Args:
        distance_ratio (float): Distance ratio from 0.0 to 1.0
        
    Returns:
        float: Weight from 1.0 to 0.0
    """
    try:
        if distance_ratio <= 0.0:
            return 1.0
        elif distance_ratio >= 1.0:
            return 0.0
        else:
            return (cos(distance_ratio * pi) + 1.0) / 2.0
    except Exception as e:
        print(f"Tweenkis Math Error in cosine_falloff: {e}")
        return 0.0


def calculate_push_pull(current_pose, prev_pose, next_pose, factor):
    """
    Calculate push/pull transformation.
    
    Args:
        current_pose: Current pose data
        prev_pose: Previous keyframe pose data
        next_pose: Next keyframe pose data
        factor (float): Push/pull factor (>1.0 = push, <1.0 = pull)
        
    Returns:
        dict: Transformed pose data
    """
    try:
        result = {}
        
        # For each bone in the pose
        for bone_name in current_pose:
            if bone_name in prev_pose and bone_name in next_pose:
                current = current_pose[bone_name]
                prev = prev_pose[bone_name]
                next_key = next_pose[bone_name]
                
                # Calculate center point between prev and next keyframes
                center_loc = (prev['location'] + next_key['location']) * 0.5
                center_scale = (prev['scale'] + next_key['scale']) * 0.5
                
                # Handle rotation based on rotation mode.
                # NOTE: get_pose_data() always stores rotations as Quaternion objects
                # (Euler modes are pre-converted via .to_quaternion()), so we never
                # need to call .to_quaternion() here.
                if current['rotation_mode'] == 'QUATERNION':
                    center_rot = unclamped_slerp(prev['rotation'], next_key['rotation'], 0.5)
                    result_rot = unclamped_slerp(center_rot, current['rotation'], factor)
                else:
                    # Rotations are already Quaternions (converted by get_pose_data).
                    # Interpolate in quaternion space and keep as Quaternion.
                    # apply_pose_data() will convert back to euler via .to_euler().
                    center_rot = unclamped_slerp(prev['rotation'], next_key['rotation'], 0.5)
                    result_rot = unclamped_slerp(center_rot, current['rotation'], factor)
                
                # Apply push/pull formula: NewPose = Center + (CurrentPose - Center) * Factor
                result[bone_name] = {
                    'location': center_loc + (current['location'] - center_loc) * factor,
                    'rotation': result_rot,
                    'scale': center_scale + (current['scale'] - center_scale) * factor,
                    'rotation_mode': current['rotation_mode']
                }
            else:
                # If no prev/next keyframes, keep current pose
                result[bone_name] = current_pose[bone_name].copy()
                
        return result
        
    except Exception as e:
        print(f"Tweenkis Math Error in calculate_push_pull: {e}")
        return current_pose