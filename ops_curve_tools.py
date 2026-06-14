"""
Tweenkis - Curve Tools Module
Advanced animation curve manipulation operators inspired by AnimAide concepts
"""

import bpy
import math
from mathutils import Vector, Quaternion

from .ops_tween import (
    find_keyframes, get_pose_data, apply_pose_data,
    get_fcurve_data, get_selected_keyframes, smart_key_insert,
    get_action_fcurves
)


# ─────────────────────────────────────────────────────────────────────────────
# Live slider framework for curve tools
#
# Curve tools edit keyframe.co[1] in place, so the change is committed the moment
# it is written — there is no "phantom" to commit. The only hazard for a live,
# drag-to-scrub slider is *accumulation*: re-applying noise/smooth on every slider
# tick would pile the effect on top of itself. We avoid that exactly the way the
# Tween slider does — by always recomputing from a stable reference. Here the
# reference is a per-session *baseline* snapshot of the clean keyframe values,
# captured the first time the slider moves. Each tick recomputes
# result = f(baseline, slider_value), so dragging 0.3 → 0.5 shows 0.5 of the effect
# on the clean curve, never stacked. The session resets (re-snapshots) when the
# target changes (tool / armature / frame / bone selection).
# ─────────────────────────────────────────────────────────────────────────────

_live_signature = None   # (tool, armature_name, frame, sorted bone names)
_live_baseline  = {}     # {(data_path, array_index, key_index): clean co[1]}


def _live_targets(tool, armature_obj, bone_names, frame):
    """Collect the (fcurve, key_index) targets at the current frame and ensure a
    clean baseline is snapshotted for this session. Returns the target list."""
    global _live_signature, _live_baseline

    targets = []
    for bone_data in get_fcurve_data(armature_obj, bone_names, frame):
        for fcurve in bone_data['fcurves']:
            for key_index in get_selected_keyframes(fcurve, frame):
                targets.append((fcurve, key_index))

    sig = (tool, armature_obj.name, round(float(frame), 3), tuple(sorted(bone_names)))
    if sig != _live_signature:
        # New session → capture the clean (pre-effect) baseline values.
        _live_signature = sig
        _live_baseline = {
            (fc.data_path, fc.array_index, ki): fc.keyframe_points[ki].co[1]
            for fc, ki in targets
        }
    return targets


def _live_base(fcurve, key_index):
    return _live_baseline.get((fcurve.data_path, fcurve.array_index, key_index))


def _live_finish(context, touched_fcurves):
    """Recalculate handles and force an animation re-evaluation so the pose at the
    current frame updates live as the slider is dragged."""
    for fc in touched_fcurves:
        try:
            fc.keyframe_points.handles_recalc()
            fc.update()
        except Exception:
            pass
    scene = context.scene
    # Re-run the animation system so the viewport pose reflects the edited curve.
    scene.frame_set(scene.frame_current)
    for area in (context.screen.areas if context.screen else []):
        if area.type == 'VIEW_3D':
            area.tag_redraw()
            break


def _live_context(context):
    """Validate + return (scene, armature, bone_names) or None."""
    obj = context.active_object
    if not (obj and obj.type == 'ARMATURE' and context.mode == 'POSE'):
        return None
    bones = [b.name for b in (context.selected_pose_bones or [])]
    if not bones:
        return None
    return context.scene, obj, bones


def smooth_live(context):
    """Slider-driven smoothing: blend each current-frame key toward the midpoint
    of its neighbors by tweenkis_smooth_factor, recomputed from the baseline."""
    try:
        ctx = _live_context(context)
        if not ctx:
            return
        scene, obj, bones = ctx
        frame  = scene.frame_current
        factor = scene.tweenkis_smooth_factor

        targets = _live_targets('SMOOTH', obj, bones, frame)
        touched = set()
        for fc, ki in targets:
            base = _live_base(fc, ki)
            if base is None:
                continue
            if 0 < ki < len(fc.keyframe_points) - 1:
                prev_v = fc.keyframe_points[ki - 1].co[1]
                next_v = fc.keyframe_points[ki + 1].co[1]
                midpoint = (prev_v + next_v) / 2.0
                fc.keyframe_points[ki].co[1] = base + (midpoint - base) * factor
                touched.add(fc)
        _live_finish(context, touched)
    except Exception as e:
        print(f"Tweenkis Smooth (live): {e}")


def noise_live(context):
    """Slider-driven wave/noise: add a wave or deterministic noise offset to each
    current-frame key, scaled by amplitude (and frequency for WAVE), recomputed
    from the baseline so dragging the slider never stacks."""
    try:
        ctx = _live_context(context)
        if not ctx:
            return
        scene, obj, bones = ctx
        frame     = scene.frame_current
        amplitude = scene.tweenkis_noise_amplitude
        frequency = scene.tweenkis_noise_frequency
        mode      = scene.tweenkis_noise_mode

        import random
        targets = _live_targets('NOISE', obj, bones, frame)
        touched = set()
        for fc, ki in targets:
            base = _live_base(fc, ki)
            if base is None:
                continue
            if mode == 'WAVE':
                offset = math.sin(frame * frequency) * amplitude
            else:  # NOISE — deterministic per (frame, curve, key) so it is stable
                random.seed(int(frame) + ki + (hash(fc.data_path) & 0xFFFF) + fc.array_index)
                offset = (random.random() - 0.5) * 2.0 * amplitude
            fc.keyframe_points[ki].co[1] = base + offset
            touched.add(fc)
        _live_finish(context, touched)
    except Exception as e:
        print(f"Tweenkis Noise (live): {e}")


class TWEENKIS_OT_Smooth(bpy.types.Operator):
    """Smooth animation curves by averaging keyframe values"""
    
    bl_idname = "tweenkis.smooth"
    bl_label = "Smooth"
    bl_description = "Smooth keyframes by averaging with neighbors"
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
                        if key_index > 0 and key_index < len(fcurve.keyframe_points) - 1:
                            # Get neighboring keyframes
                            prev_key = fcurve.keyframe_points[key_index - 1]
                            current_key = fcurve.keyframe_points[key_index]
                            next_key = fcurve.keyframe_points[key_index + 1]
                            
                            # Calculate smooth value (average of neighbors)
                            smooth_value = (prev_key.co[1] + next_key.co[1]) / 2.0
                            
                            # Apply smoothing with factor
                            original_value = current_key.co[1]
                            delta = smooth_value - original_value
                            new_value = original_value + (delta * smooth_factor)
                            
                            current_key.co[1] = new_value
                            smoothed_count += 1
            
            # Update keyframe handles
            for bone_data in fcurve_data:
                for fcurve in bone_data['fcurves']:
                    fcurve.keyframe_points.handles_recalc()
            
            if smoothed_count > 0:
                self.report({'INFO'}, f"Tweenkis: Smoothed {smoothed_count} keyframes")
            else:
                self.report({'WARNING'}, "Tweenkis: No keyframes to smooth on current frame")
                
            return {'FINISHED'}
            
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis: {e}")
            return {'CANCELLED'}


class TWEENKIS_OT_WaveNoise(bpy.types.Operator):
    """Add wave or noise variations to animation curves"""
    
    bl_idname = "tweenkis.wave_noise"
    bl_label = "Wave/Noise"
    bl_description = "Add wave patterns or noise to animation curves"
    bl_options = {'REGISTER', 'UNDO'}
    
    mode: bpy.props.EnumProperty(
        items=[
            ('WAVE', 'Wave', 'Add sine wave pattern'),
            ('NOISE', 'Noise', 'Add random noise variations')
        ],
        default='NOISE'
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
            
            amplitude = scene.tweenkis_noise_amplitude
            frequency = scene.tweenkis_noise_frequency

            # Get F-curve data for selected bones
            fcurve_data = get_fcurve_data(armature_obj, selected_bones, current_frame)

            if not fcurve_data:
                self.report({'WARNING'}, "Tweenkis: No animation data found")
                return {'CANCELLED'}

            modified_count = 0

            for bone_data in fcurve_data:
                for fcurve in bone_data['fcurves']:
                    selected_keys = get_selected_keyframes(fcurve, current_frame)

                    if not selected_keys:
                        continue

                    # Apply noise/wave to each selected keyframe
                    for key_index in selected_keys:
                        keyframe = fcurve.keyframe_points[key_index]
                        original_value = keyframe.co[1]

                        if self.mode == 'WAVE':
                            # Add sine wave (frequency controls wavelength)
                            wave_offset = math.sin(current_frame * frequency) * amplitude
                        else:  # NOISE
                            # Add deterministic random noise
                            import random
                            random.seed(current_frame + key_index)  # Deterministic based on frame
                            wave_offset = (random.random() - 0.5) * 2 * amplitude

                        keyframe.co[1] = original_value + wave_offset
                        modified_count += 1
            
            # Update keyframe handles
            for bone_data in fcurve_data:
                for fcurve in bone_data['fcurves']:
                    fcurve.keyframe_points.handles_recalc()
            
            mode_name = "Wave" if self.mode == 'WAVE' else "Noise"
            self.report({'INFO'}, f"Tweenkis: Applied {mode_name} to {modified_count} keyframes")
            return {'FINISHED'}
            
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis: {e}")
            return {'CANCELLED'}
    
    def draw(self, context):
        layout = self.layout
        layout.prop(self, "mode", expand=True)


class TWEENKIS_OT_BlendNeighbor(bpy.types.Operator):
    """Blend current pose toward neighboring keyframes"""
    
    bl_idname = "tweenkis.blend_neighbor"
    bl_label = "Blend to Neighbor"
    bl_description = "Blend current pose toward left or right neighboring keyframes"
    bl_options = {'REGISTER', 'UNDO'}
    
    direction: bpy.props.EnumProperty(
        items=[
            ('LEFT', 'Left', 'Blend toward left keyframe'),
            ('RIGHT', 'Right', 'Blend toward right keyframe')
        ],
        default='RIGHT'
    )
    
    factor: bpy.props.FloatProperty(
        name="Blend Factor",
        description="How much to blend toward neighbor",
        default=0.5,
        min=0.0,
        max=1.0
    )
    
    @classmethod
    def poll(cls, context):
        return (context.mode == 'POSE' and 
                context.active_object and 
                context.active_object.type == 'ARMATURE' and
                context.selected_pose_bones)
    
    def execute(self, context):
        try:
            from . import utils_math
            scene = context.scene
            armature_obj = context.active_object
            selected_bones = [bone.name for bone in context.selected_pose_bones]
            current_frame = scene.frame_current
            
            # Find surrounding keyframes
            prev_frame, next_frame = find_keyframes(armature_obj, selected_bones, current_frame)
            
            if prev_frame is None and next_frame is None:
                self.report({'WARNING'}, "Tweenkis: No neighboring keyframes found")
                return {'CANCELLED'}
            
            # Determine target frame based on direction
            if self.direction == 'LEFT' and prev_frame is not None:
                target_frame = prev_frame
            elif self.direction == 'RIGHT' and next_frame is not None:
                target_frame = next_frame
            else:
                # Fallback to available frame
                target_frame = next_frame if next_frame is not None else prev_frame
            
            if target_frame is None:
                self.report({'WARNING'}, f"Tweenkis: No {self.direction.lower()} keyframe found")
                return {'CANCELLED'}
            
            # Get current and target poses
            current_pose = get_pose_data(armature_obj, selected_bones, current_frame)
            target_pose = get_pose_data(armature_obj, selected_bones, target_frame)
            
            # Calculate blended pose
            blended_pose = {}
            for bone_name in selected_bones:
                if bone_name in current_pose and bone_name in target_pose:
                    current_data = current_pose[bone_name]
                    target_data = target_pose[bone_name]
                    
                    # Blend location and scale
                    blended_location = utils_math.unclamped_lerp(current_data['location'], target_data['location'], self.factor)
                    blended_scale = utils_math.unclamped_lerp(current_data['scale'], target_data['scale'], self.factor)
                    
                    # Blend rotation.
                    # Rotations are always stored as Quaternions by get_pose_data(),
                    # so we can use unclamped_slerp directly regardless of rotation_mode.
                    # apply_pose_data() handles the final Euler conversion when needed.
                    blended_rotation = utils_math.unclamped_slerp(current_data['rotation'], target_data['rotation'], self.factor)
                    
                    blended_pose[bone_name] = {
                        'location': blended_location,
                        'rotation': blended_rotation,
                        'scale': blended_scale,
                        'rotation_mode': current_data['rotation_mode']
                    }
            
            # Apply the blended pose
            apply_pose_data(armature_obj, blended_pose)

            # Smart key: only key channels that already exist
            smart_key_insert(armature_obj, selected_bones)

            direction_name = "left" if self.direction == 'LEFT' else "right"
            self.report({'INFO'}, f"Tweenkis: Blended {self.factor:.1%} toward {direction_name} neighbor")
            return {'FINISHED'}
            
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis: {e}")
            return {'CANCELLED'}
    
    def draw(self, context):
        layout = self.layout
        layout.prop(self, "direction", expand=True)
        layout.prop(self, "factor", slider=True)


class TWEENKIS_OT_EaseInOut(bpy.types.Operator):
    """Apply ease-in, ease-out, or S-curve transitions between keyframes"""
    
    bl_idname = "tweenkis.ease_in_out"
    bl_label = "Ease In/Out"
    bl_description = "Apply smooth ease transitions with customizable curves"
    bl_options = {'REGISTER', 'UNDO'}
    
    ease_type: bpy.props.EnumProperty(
        items=[
            ('EASE_IN', 'Ease In', 'C-curve: Slow start, fast finish'),
            ('EASE_OUT', 'Ease Out', 'C-curve: Fast start, slow finish'), 
            ('EASE_IN_OUT', 'Ease In-Out', 'S-curve: Slow start and finish')
        ],
        default='EASE_IN_OUT'
    )
    
    strength: bpy.props.FloatProperty(
        name="Strength",
        description="Strength of the ease curve",
        default=2.0,
        min=0.1,
        max=10.0
    )
    
    @classmethod
    def poll(cls, context):
        return (context.mode == 'POSE' and 
                context.active_object and 
                context.active_object.type == 'ARMATURE' and
                context.selected_pose_bones)
    
    def execute(self, context):
        try:
            from . import utils_math
            scene = context.scene
            armature_obj = context.active_object
            selected_bones = [bone.name for bone in context.selected_pose_bones]
            current_frame = scene.frame_current
            
            # Find surrounding keyframes
            prev_frame, next_frame = find_keyframes(armature_obj, selected_bones, current_frame)
            
            if prev_frame is None or next_frame is None:
                self.report({'WARNING'}, "Tweenkis: Need keyframes before and after current frame")
                return {'CANCELLED'}
            
            # Get poses from keyframes
            prev_pose = get_pose_data(armature_obj, selected_bones, prev_frame)
            next_pose = get_pose_data(armature_obj, selected_bones, next_frame)
            
            # Calculate frame ratio
            frame_range = next_frame - prev_frame
            if frame_range == 0:
                self.report({'WARNING'}, "Tweenkis: Keyframes are on the same frame")
                return {'CANCELLED'}
                
            frame_ratio = (current_frame - prev_frame) / frame_range
            
            # Apply ease curve to ratio
            if self.ease_type == 'EASE_IN':
                # C-curve: slow start
                eased_ratio = frame_ratio ** self.strength
            elif self.ease_type == 'EASE_OUT':
                # C-curve: slow finish  
                eased_ratio = 1.0 - ((1.0 - frame_ratio) ** self.strength)
            else:  # EASE_IN_OUT
                # S-curve: slow start and finish
                if frame_ratio < 0.5:
                    eased_ratio = 0.5 * ((2.0 * frame_ratio) ** self.strength)
                else:
                    eased_ratio = 1.0 - 0.5 * ((2.0 * (1.0 - frame_ratio)) ** self.strength)
            
            # Calculate eased pose
            eased_pose = {}
            for bone_name in selected_bones:
                if bone_name in prev_pose and bone_name in next_pose:
                    prev_data = prev_pose[bone_name]
                    next_data = next_pose[bone_name]
                    
                    # Interpolate with eased ratio
                    eased_location = utils_math.unclamped_lerp(prev_data['location'], next_data['location'], eased_ratio)
                    eased_scale = utils_math.unclamped_lerp(prev_data['scale'], next_data['scale'], eased_ratio)
                    
                    # Interpolate rotation.
                    # Rotations are always Quaternions from get_pose_data(); use slerp directly.
                    eased_rotation = utils_math.unclamped_slerp(prev_data['rotation'], next_data['rotation'], eased_ratio)
                    
                    eased_pose[bone_name] = {
                        'location': eased_location,
                        'rotation': eased_rotation,
                        'scale': eased_scale,
                        'rotation_mode': prev_data['rotation_mode']
                    }
            
            # Apply the eased pose
            apply_pose_data(armature_obj, eased_pose)

            # Smart key: only key channels that already exist
            smart_key_insert(armature_obj, selected_bones)

            ease_name = self.ease_type.replace('_', ' ').title()
            self.report({'INFO'}, f"Tweenkis: Applied {ease_name} transition")
            return {'FINISHED'}
            
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis: {e}")
            return {'CANCELLED'}
    
    def draw(self, context):
        layout = self.layout
        layout.prop(self, "ease_type", expand=True)
        layout.prop(self, "strength", slider=True)


class TWEENKIS_OT_ScaleKeys(bpy.types.Operator):
    """Scale keyframe values relative to average or neighboring keys"""
    
    bl_idname = "tweenkis.scale_keys" 
    bl_label = "Scale Keys"
    bl_description = "Scale animation values relative to average or neighbors"
    bl_options = {'REGISTER', 'UNDO'}
    
    scale_mode: bpy.props.EnumProperty(
        items=[
            ('AVERAGE', 'Average', 'Scale relative to average of selected keys'),
            ('NEIGHBORS', 'Neighbors', 'Scale relative to neighboring keyframes'),
            ('CENTER', 'Center', 'Scale relative to center between neighbors')
        ],
        default='CENTER'
    )
    
    scale_factor: bpy.props.FloatProperty(
        name="Scale Factor",
        description="Scale factor for animation values",
        default=1.5,
        min=0.0,
        max=5.0
    )
    
    @classmethod
    def poll(cls, context):
        return (context.mode == 'POSE' and 
                context.active_object and 
                context.active_object.type == 'ARMATURE' and
                context.selected_pose_bones)
    
    def execute(self, context):
        try:
            from . import utils_math
            from mathutils import Vector, Quaternion
            
            scene = context.scene
            armature_obj = context.active_object
            selected_bones = [bone.name for bone in context.selected_pose_bones]
            current_frame = scene.frame_current
            
            # Get current pose
            current_pose = get_pose_data(armature_obj, selected_bones, current_frame)
            
            if self.scale_mode == 'NEIGHBORS' or self.scale_mode == 'CENTER':
                # Find surrounding keyframes
                prev_frame, next_frame = find_keyframes(armature_obj, selected_bones, current_frame)
                
                if prev_frame is None or next_frame is None:
                    self.report({'WARNING'}, "Tweenkis: Need neighboring keyframes for this scale mode")
                    return {'CANCELLED'}
                
                prev_pose = get_pose_data(armature_obj, selected_bones, prev_frame)
                next_pose = get_pose_data(armature_obj, selected_bones, next_frame)
            
            # Calculate scaled pose
            scaled_pose = {}
            for bone_name in selected_bones:
                if bone_name in current_pose:
                    current_data = current_pose[bone_name]
                    
                    if self.scale_mode == 'AVERAGE':
                        # Scale from rest pose (simplified - could be enhanced)
                        scale_center_loc = Vector((0, 0, 0))
                        scale_center_rot = Quaternion()
                        scale_center_scale = Vector((1, 1, 1))
                        
                    elif self.scale_mode == 'CENTER':
                        # Scale from center between neighbors
                        if bone_name in prev_pose and bone_name in next_pose:
                            prev_data = prev_pose[bone_name]
                            next_data = next_pose[bone_name]
                            
                            scale_center_loc = (prev_data['location'] + next_data['location']) * 0.5
                            scale_center_scale = (prev_data['scale'] + next_data['scale']) * 0.5
                            
                            # Rotations are always Quaternions from get_pose_data().
                            scale_center_rot = utils_math.unclamped_slerp(prev_data['rotation'], next_data['rotation'], 0.5)
                        else:
                            continue

                    else:  # NEIGHBORS
                        # Use linear interpolation point as center
                        if bone_name in prev_pose and bone_name in next_pose:
                            prev_data = prev_pose[bone_name]
                            next_data = next_pose[bone_name]
                            frame_ratio = (current_frame - prev_frame) / (next_frame - prev_frame)

                            scale_center_loc = utils_math.unclamped_lerp(prev_data['location'], next_data['location'], frame_ratio)
                            scale_center_scale = utils_math.unclamped_lerp(prev_data['scale'], next_data['scale'], frame_ratio)

                            # Rotations are always Quaternions from get_pose_data().
                            scale_center_rot = utils_math.unclamped_slerp(prev_data['rotation'], next_data['rotation'], frame_ratio)
                        else:
                            continue
                    
                    # Apply scaling
                    delta_loc = current_data['location'] - scale_center_loc
                    delta_scale = current_data['scale'] - scale_center_scale
                    
                    scaled_location = scale_center_loc + delta_loc * self.scale_factor
                    scaled_scale = scale_center_scale + delta_scale * self.scale_factor
                    
                    # For rotation, scale using slerp in quaternion space.
                    # Rotations are always Quaternions from get_pose_data(), so this works
                    # uniformly for both QUATERNION and Euler rotation modes.
                    scaled_rotation = utils_math.unclamped_slerp(scale_center_rot, current_data['rotation'], self.scale_factor)
                    
                    scaled_pose[bone_name] = {
                        'location': scaled_location,
                        'rotation': scaled_rotation,
                        'scale': scaled_scale,
                        'rotation_mode': current_data['rotation_mode']
                    }
            
            # Apply the scaled pose
            apply_pose_data(armature_obj, scaled_pose)

            # Smart key: only key channels that already exist
            smart_key_insert(armature_obj, selected_bones)

            mode_name = self.scale_mode.title()
            self.report({'INFO'}, f"Tweenkis: Scaled keys {self.scale_factor:.2f}x relative to {mode_name}")
            return {'FINISHED'}
            
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis: {e}")
            return {'CANCELLED'}
    
    def draw(self, context):
        layout = self.layout
        layout.prop(self, "scale_mode", expand=True)
        layout.prop(self, "scale_factor", slider=True)


class TWEENKIS_OT_TimeOffset(bpy.types.Operator):
    """Shift animation in time without affecting frame values"""
    
    bl_idname = "tweenkis.time_offset"
    bl_label = "Time Offset"
    bl_description = "Shift animation values in time while preserving frame positions"
    bl_options = {'REGISTER', 'UNDO'}
    
    offset_frames: bpy.props.FloatProperty(
        name="Time Offset",
        description="Number of frames to shift animation values",
        default=1.0,
        min=-50.0,
        max=50.0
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
            
            # Calculate source frame (offset back in time)
            source_frame = current_frame - self.offset_frames
            
            # Get F-curve data for selected bones
            fcurve_data = get_fcurve_data(armature_obj, selected_bones, current_frame)
            
            if not fcurve_data:
                self.report({'WARNING'}, "Tweenkis: No animation data found")
                return {'CANCELLED'}
            
            modified_count = 0
            
            # Apply time offset to current frame keyframes
            for bone_data in fcurve_data:
                for fcurve in bone_data['fcurves']:
                    # Check if there's a keyframe on current frame
                    current_key_index = None
                    for i, keyframe in enumerate(fcurve.keyframe_points):
                        if abs(keyframe.co[0] - current_frame) < 0.1:
                            current_key_index = i
                            break
                    
                    if current_key_index is not None:
                        # Evaluate the fcurve at the source frame
                        offset_value = fcurve.evaluate(source_frame)
                        
                        # Set the current keyframe to this offset value
                        fcurve.keyframe_points[current_key_index].co[1] = offset_value
                        modified_count += 1
            
            # Update keyframe handles
            for bone_data in fcurve_data:
                for fcurve in bone_data['fcurves']:
                    fcurve.keyframe_points.handles_recalc()
            
            if modified_count > 0:
                self.report({'INFO'}, f"Tweenkis: Time offset applied to {modified_count} keyframes")
            else:
                # If no keyframes on current frame, create new ones with offset values
                offset_pose = {}
                for bone_name in selected_bones:
                    if bone_name in armature_obj.pose.bones:
                        pbone = armature_obj.pose.bones[bone_name]
                        
                        # Store current values
                        current_values = {
                            'location': pbone.location.copy(),
                            'rotation': pbone.rotation_quaternion.copy() if pbone.rotation_mode == 'QUATERNION' else pbone.rotation_euler.copy(),
                            'scale': pbone.scale.copy(),
                            'rotation_mode': pbone.rotation_mode
                        }
                        
                        # Evaluate at source frame for each transform component
                        if armature_obj.animation_data and armature_obj.animation_data.action:
                            action = armature_obj.animation_data.action
                            for fcurve in get_action_fcurves(action, armature_obj.animation_data):
                                if f'pose.bones["{bone_name}"]' in fcurve.data_path:
                                    offset_value = fcurve.evaluate(source_frame)
                                    
                                    # Apply offset value to appropriate component
                                    if 'location' in fcurve.data_path:
                                        current_values['location'][fcurve.array_index] = offset_value
                                    elif 'rotation_quaternion' in fcurve.data_path:
                                        if pbone.rotation_mode == 'QUATERNION':
                                            current_values['rotation'][fcurve.array_index] = offset_value
                                    elif 'rotation_euler' in fcurve.data_path:
                                        if pbone.rotation_mode != 'QUATERNION':
                                            current_values['rotation'][fcurve.array_index] = offset_value
                                    elif 'scale' in fcurve.data_path:
                                        current_values['scale'][fcurve.array_index] = offset_value
                        
                        offset_pose[bone_name] = current_values
                
                # Apply the offset pose
                apply_pose_data(armature_obj, offset_pose)

                # Smart key: only key channels that already exist
                smart_key_insert(armature_obj, selected_bones)

                self.report({'INFO'}, f"Tweenkis: Created new keyframes with {self.offset_frames:.1f} frame time offset")
            
            return {'FINISHED'}
            
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis: {e}")
            return {'CANCELLED'}
    
    def draw(self, context):
        layout = self.layout
        layout.prop(self, "offset_frames", slider=True)


def register():
    """Register curve tool operators"""
    try:
        bpy.utils.register_class(TWEENKIS_OT_Smooth)
        bpy.utils.register_class(TWEENKIS_OT_WaveNoise)
        bpy.utils.register_class(TWEENKIS_OT_BlendNeighbor)
        bpy.utils.register_class(TWEENKIS_OT_EaseInOut)
        bpy.utils.register_class(TWEENKIS_OT_ScaleKeys)
        bpy.utils.register_class(TWEENKIS_OT_TimeOffset)
    except Exception as e:
        print(f"Tweenkis Curve Tools Registration Error: {e}")


def unregister():
    """Unregister curve tool operators"""
    try:
        bpy.utils.unregister_class(TWEENKIS_OT_TimeOffset)
        bpy.utils.unregister_class(TWEENKIS_OT_ScaleKeys)
        bpy.utils.unregister_class(TWEENKIS_OT_EaseInOut)
        bpy.utils.unregister_class(TWEENKIS_OT_BlendNeighbor)
        bpy.utils.unregister_class(TWEENKIS_OT_WaveNoise)
        bpy.utils.unregister_class(TWEENKIS_OT_Smooth)
    except Exception as e:
        print(f"Tweenkis Curve Tools Unregistration Error: {e}")