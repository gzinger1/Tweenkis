"""
Tweenkis Tween Operations - Core unclamped tweening with smart keying
Compatible with Blender 4.0+ and 5.0+
Implements percentage-based breakdowns with intelligent channel detection
"""

import bpy
from mathutils import Vector, Quaternion
from .utils_math import unclamped_slerp, unclamped_lerp

# ---------------------------------------------------------------------------
# Blender version compatibility helpers
# ---------------------------------------------------------------------------

def set_frame_safe(scene, frame):
    """Safely set frame — scene.update() was removed in Blender 2.8x."""
    try:
        scene.frame_set(frame)
    except Exception:
        scene.frame_current = frame


def get_action_fcurves(action, animation_data=None):
    """
    Return a flat list of FCurves from an action.

    Blender 4.x: action.fcurves  (direct attribute)
    Blender 5.x: action.layers[n].strips[n].channelbag(slot).fcurves
                 (layered animation system, action.fcurves removed)
    """
    # ── Blender 4.x ──────────────────────────────────────────────────────
    if hasattr(action, 'fcurves'):
        return list(action.fcurves)

    # ── Blender 5.x ──────────────────────────────────────────────────────
    if not (hasattr(action, 'layers') and action.layers):
        return []

    # Prefer the slot that matches this object so we don't bleed into
    # multi-slot actions (rare but possible).
    slot = None
    if animation_data and hasattr(animation_data, 'action_slot'):
        slot = animation_data.action_slot

    fcurves = []
    for layer in action.layers:
        for strip in layer.strips:
            if slot is not None:
                try:
                    cb = strip.channelbag(slot)
                    if cb:
                        fcurves.extend(cb.fcurves)
                    continue
                except Exception:
                    pass
            # Fallback: all channelbags in this strip
            for cb in strip.channelbags:
                fcurves.extend(cb.fcurves)
    return fcurves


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

        action   = armature_obj.animation_data.action
        fcurves  = get_action_fcurves(action, armature_obj.animation_data)

        # Collect all keyframe times for selected bones
        keyframe_times = set()
        for fcurve in fcurves:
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

        action  = armature_obj.animation_data.action
        fcurves = get_action_fcurves(action, armature_obj.animation_data)

        for bone_name in bone_names:
            channels[bone_name] = {'location': False, 'rotation': False, 'scale': False}

            for fcurve in fcurves:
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
    Uses direct pbone.keyframe_insert() for Blender 4.x compatibility.
    """
    try:
        current_frame = bpy.context.scene.frame_current
        existing_channels = get_existing_channels(armature_obj, bone_names)

        for bone_name in bone_names:
            pbone = armature_obj.pose.bones.get(bone_name)
            if not pbone or bone_name not in existing_channels:
                continue

            channels = existing_channels[bone_name]

            if channels['location']:
                pbone.keyframe_insert(data_path='location', frame=current_frame, group=bone_name)

            if channels['rotation']:
                if pbone.rotation_mode == 'QUATERNION':
                    pbone.keyframe_insert(data_path='rotation_quaternion', frame=current_frame, group=bone_name)
                elif pbone.rotation_mode == 'AXIS_ANGLE':
                    pbone.keyframe_insert(data_path='rotation_axis_angle', frame=current_frame, group=bone_name)
                else:
                    pbone.keyframe_insert(data_path='rotation_euler', frame=current_frame, group=bone_name)

            if channels['scale']:
                pbone.keyframe_insert(data_path='scale', frame=current_frame, group=bone_name)

    except Exception as e:
        print(f"Tweenkis Error in smart key insert: {e}")


def _capture_pose_bones(armature_obj, bone_names):
    """Snapshot live pose-bone channels (location / rotation-as-quat / scale).

    Rotation is always stored as a Quaternion so callers can interpolate
    consistently; rotation_mode is kept so apply_pose_data can convert back.
    """
    pose_data = {}
    for bone_name in bone_names:
        if bone_name not in armature_obj.pose.bones:
            continue
        pbone = armature_obj.pose.bones[bone_name]

        if pbone.rotation_mode == 'QUATERNION':
            rotation = pbone.rotation_quaternion.copy()
        elif pbone.rotation_mode == 'AXIS_ANGLE':
            angle, axis = pbone.rotation_axis_angle[0], Vector(pbone.rotation_axis_angle[1:4])
            rotation = Quaternion(axis, angle)
        else:
            # Euler modes — convert to quaternion for consistent interpolation
            rotation = pbone.rotation_euler.to_quaternion()

        pose_data[bone_name] = {
            'location': pbone.location.copy(),
            'rotation': rotation,
            'scale': pbone.scale.copy(),
            'rotation_mode': pbone.rotation_mode,
        }
    return pose_data


def get_live_pose_data(armature_obj, bone_names):
    """Read the current live pose without changing the frame.

    Use this when the animator may have unkeyed edits — frame_set would
    re-evaluate F-curves and wipe those edits (see Push/Pull).
    """
    try:
        return _capture_pose_bones(armature_obj, bone_names)
    except Exception as e:
        print(f"Tweenkis Error getting live pose data: {e}")
        return {}


def get_pose_data(armature_obj, bone_names, frame):
    """Extract pose data for specified bones at a specific frame"""
    try:
        # Store current frame
        original_frame = bpy.context.scene.frame_current
        
        try:
            # Set frame and update scene with compatibility wrapper
            set_frame_safe(bpy.context.scene, frame)
            return _capture_pose_bones(armature_obj, bone_names)
            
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

                # Rotation may arrive as a Quaternion (the get_pose_data convention)
                # OR as a raw Euler (time_offset's fcurve-evaluated fallback path).
                # Handle both so callers don't have to normalise first.
                rot  = data['rotation']
                mode = data['rotation_mode']
                is_quat = hasattr(rot, 'to_axis_angle')   # True for Quaternion, False for Euler

                if mode == 'QUATERNION':
                    pbone.rotation_quaternion = rot if is_quat else rot.to_quaternion()
                elif mode == 'AXIS_ANGLE':
                    q = rot if is_quat else rot.to_quaternion()
                    axis, angle = q.to_axis_angle()
                    pbone.rotation_axis_angle = (angle, axis.x, axis.y, axis.z)
                else:
                    # Euler modes
                    pbone.rotation_euler = rot.to_euler(mode) if is_quat else rot

                pbone.scale = data['scale']
                
    except Exception as e:
        print(f"Tweenkis Error applying pose data: {e}")


def preview_tween_live(context):
    """
    Apply the tween at the current tweenkis_preview_factor AND commit it as a
    keyframe at the current frame.

    Called from the slider's property update callback. Because the slider always
    recomputes the pose from the surrounding prev/next keys (a stable reference),
    it is idempotent: re-firing during a drag overwrites the same frame, so the
    net result after the user releases the mouse — or types a value — is exactly
    one key at the final factor. This is what makes "release or type ⇒ key" work
    without a modal operator. Smart keying only touches channels that already
    have F-curves, keeping the graph clean.
    """
    try:
        scene = context.scene
        obj   = context.active_object
        if not (obj and obj.type == 'ARMATURE' and context.mode == 'POSE'):
            return
        selected_bones = [b.name for b in (context.selected_pose_bones or [])]
        if not selected_bones:
            return

        factor        = scene.tweenkis_preview_factor / 100.0
        current_frame = scene.frame_current

        prev_frame, next_frame = find_keyframes(obj, selected_bones, current_frame)
        if prev_frame is None or next_frame is None:
            return

        prev_pose = get_pose_data(obj, selected_bones, prev_frame)
        next_pose = get_pose_data(obj, selected_bones, next_frame)

        result_pose = {}
        for bone_name in selected_bones:
            if bone_name in prev_pose and bone_name in next_pose:
                p = prev_pose[bone_name]
                n = next_pose[bone_name]
                result_pose[bone_name] = {
                    'location':      unclamped_lerp(p['location'], n['location'], factor),
                    'rotation':      unclamped_slerp(p['rotation'], n['rotation'], factor),
                    'scale':         unclamped_lerp(p['scale'],    n['scale'],    factor),
                    'rotation_mode': p['rotation_mode'],
                }

        apply_pose_data(obj, result_pose)

        # Commit the previewed pose as a key on the current frame (smart keying:
        # only channels that already have F-curves).
        smart_key_insert(obj, selected_bones)

        # Nudge the viewport to redraw without triggering a depsgraph flush
        for area in context.screen.areas if context.screen else []:
            if area.type == 'VIEW_3D':
                area.tag_redraw()
                break

    except Exception as e:
        print(f"Tweenkis Preview Error: {e}")


def get_fcurve_data(armature_obj, bone_names, current_frame):
    """Get F-curve data for specified bones (compatibility function for curve tools)"""
    try:
        fcurve_data = []
        
        if not armature_obj.animation_data or not armature_obj.animation_data.action:
            return fcurve_data

        action   = armature_obj.animation_data.action
        all_fcs  = get_action_fcurves(action, armature_obj.animation_data)

        for bone_name in bone_names:
            bone_fcurves = []
            for fcurve in all_fcs:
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


class TWEENKIS_OT_PushPull(bpy.types.Operator):
    """Push/Pull pose: Exaggerate (Push > 1.0) or flatten (Pull < 1.0) pose relative to neighbor keyframes"""

    bl_idname = "tweenkis.push_pull"
    bl_label = "Push/Pull"
    bl_description = "Exaggerate or flatten pose relative to surrounding keyframes"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return (context.mode == 'POSE' and
                context.active_object and
                context.active_object.type == 'ARMATURE' and
                context.selected_pose_bones)

    def execute(self, context):
        try:
            from .utils_math import calculate_push_pull

            scene = context.scene
            armature_obj = context.active_object
            selected_bones = [bone.name for bone in context.selected_pose_bones]
            current_frame = scene.frame_current
            factor = scene.tweenkis_push_pull

            # Find surrounding keyframes
            prev_frame, next_frame = find_keyframes(armature_obj, selected_bones, current_frame)

            if prev_frame is None or next_frame is None:
                self.report({'WARNING'}, "Tweenkis: Need keyframes before and after current frame for Push/Pull")
                return {'CANCELLED'}

            # Capture the LIVE pose first. get_pose_data() uses frame_set, which
            # re-evaluates F-curves and would wipe any unkeyed animator tweak.
            current_pose = get_live_pose_data(armature_obj, selected_bones)
            prev_pose    = get_pose_data(armature_obj, selected_bones, prev_frame)
            next_pose    = get_pose_data(armature_obj, selected_bones, next_frame)

            result_pose = calculate_push_pull(current_pose, prev_pose, next_pose, factor)

            apply_pose_data(armature_obj, result_pose)
            smart_key_insert(armature_obj, selected_bones)

            direction = "push" if factor > 1.0 else "pull"
            self.report({'INFO'}, f"Tweenkis: Push/Pull {factor:.2f}x applied ({direction})")
            return {'FINISHED'}

        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis: {e}")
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
        bpy.utils.register_class(TWEENKIS_OT_PushPull)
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
        bpy.utils.unregister_class(TWEENKIS_OT_PushPull)
        bpy.utils.unregister_class(TWEENKIS_OT_ApplyTween)
    except Exception as e:
        print(f"Tweenkis Tween Operators Unregistration Error: {e}")