bl_info = {
    "name": "Tweenkis",
    "description": "Professional animation tools for Blender - Swiss Army Knife for animators",
    "author": "Tweenkis Development Team",
    "version": (1, 5, 0),
    "blender": (4, 0, 0),
    "location": "3D Viewport > Sidebar (N) > Tweenkis",
    "warning": "Alpha — core tools tested; secondary tools under More tools may change",
    "doc_url": "https://github.com/gzinger1/Tweenkis",
    "category": "Animation",
    "support": "COMMUNITY",
}

import bpy
from . import ui, ops_tween, ops_smart_offset, ops_curve_tools, ops_smart_trail, ops_ghost, ops_playblast, utils_math


def _preview_tween_update(self, context):
    """Property update callback: apply the live tween and commit it as a key."""
    from .ops_tween import preview_tween_live
    preview_tween_live(context)


def _smooth_live_update(self, context):
    """Slider callback: live-smooth current-frame keys from a clean baseline."""
    from .ops_curve_tools import smooth_live
    smooth_live(context)


def _noise_live_update(self, context):
    """Slider callback: live wave/noise on current-frame keys from a baseline."""
    from .ops_curve_tools import noise_live
    noise_live(context)

# Blender version compatibility check
def check_blender_version():
    """Check if current Blender version is supported"""
    version = bpy.app.version
    major, minor = version[0], version[1]
    
    # Support Blender 4.0+ and 5.0+
    if major >= 4:
        return True
    else:
        print(f"Tweenkis Warning: Blender {major}.{minor} may not be fully supported. Recommended: 4.0+")
        return True  # Allow loading but warn user


def register():
    """Register all classes and properties"""
    try:
        # Check Blender version compatibility
        if not check_blender_version():
            print("Tweenkis: Version compatibility check failed")
            return
        
        # Register operators
        ops_tween.register()
        ops_smart_offset.register()
        ops_curve_tools.register()
        ops_smart_trail.register()
        ops_ghost.register()
        ops_playblast.register()
        
        # Register UI
        ui.register()
        
        # Register scene properties with future-proof property definitions
        bpy.types.Scene.tweenkis_preview_factor = bpy.props.FloatProperty(
            name="Tween",
            description="Tween factor (0-100%) — drag to scrub between the neighbor keys; release or type a value to commit it as a keyframe",
            default=50.0,
            min=0.0,
            max=100.0,
            subtype='PERCENTAGE',
            update=_preview_tween_update,
        )
        
        bpy.types.Scene.tweenkis_push_pull = bpy.props.FloatProperty(
            name="Push/Pull",
            description="Push (>1.0) exaggerates pose, Pull (<1.0) flattens pose",
            default=1.0,
            min=0.0,
            max=3.0,
            soft_min=0.1,
            soft_max=2.0
        )
        
        # tweenkis_smart_offset_active is registered in ops_smart_offset.register()
        # (with its update callback) — do NOT re-register it here.

        bpy.types.Scene.tweenkis_offset_range = bpy.props.IntProperty(
            name="Offset Range",
            description="Frame range for smart offset propagation",
            default=10,
            min=1,
            max=50
        )
        
        # Curve-tool live sliders — drag to apply on the current-frame key(s);
        # they rest at a neutral value (no effect) and recompute from a clean
        # baseline so dragging never stacks the effect on itself.
        bpy.types.Scene.tweenkis_smooth_factor = bpy.props.FloatProperty(
            name="Smooth",
            description="Smoothing strength — drag to blend the current key toward the midpoint of its neighbors",
            default=0.0,
            min=0.0,
            max=1.0,
            update=_smooth_live_update,
        )

        bpy.types.Scene.tweenkis_noise_mode = bpy.props.EnumProperty(
            name="Noise Mode",
            description="Wave (sine) or random Noise",
            items=[
                ('NOISE', 'Noise', 'Random deterministic noise'),
                ('WAVE',  'Wave',  'Sine wave pattern'),
            ],
            default='NOISE',
            update=_noise_live_update,
        )

        bpy.types.Scene.tweenkis_noise_amplitude = bpy.props.FloatProperty(
            name="Amplitude",
            description="Noise/wave amount — drag to control the strength of the variation",
            default=0.0,
            min=0.0,
            max=2.0,
            soft_max=1.0,
            update=_noise_live_update,
        )

        bpy.types.Scene.tweenkis_noise_frequency = bpy.props.FloatProperty(
            name="Frequency",
            description="Wave frequency (WAVE mode) — higher = shorter wavelength",
            default=0.5,
            min=0.01,
            max=5.0,
            update=_noise_live_update,
        )

        # Collapsible "More tools" section in the N-panel (starts closed)
        bpy.types.Scene.tweenkis_show_more_tools = bpy.props.BoolProperty(
            name="More Tools",
            description="Show secondary Tweenkis tools (Smooth, Blend, Push/Pull, Noise/Wave, Ease, Scale, Time Offset)",
            default=False,
        )
        
    except Exception as e:
        print(f"Tweenkis Registration Error: {e}")


def unregister():
    """Unregister all classes and properties"""
    try:
        # Unregister UI
        ui.unregister()
        
        # Unregister operators
        ops_playblast.unregister()
        ops_ghost.unregister()
        ops_smart_trail.unregister()
        ops_curve_tools.unregister()
        ops_smart_offset.unregister()
        ops_tween.unregister()
        
        # Remove scene properties
        del bpy.types.Scene.tweenkis_preview_factor
        del bpy.types.Scene.tweenkis_push_pull
        # tweenkis_smart_offset_active is deleted in ops_smart_offset.unregister()
        del bpy.types.Scene.tweenkis_offset_range
        del bpy.types.Scene.tweenkis_smooth_factor
        del bpy.types.Scene.tweenkis_noise_mode
        del bpy.types.Scene.tweenkis_noise_amplitude
        del bpy.types.Scene.tweenkis_noise_frequency

        if hasattr(bpy.types.Scene, 'tweenkis_show_more_tools'):
            del bpy.types.Scene.tweenkis_show_more_tools
        
        # Remove Smart Trail properties if they exist
        if hasattr(bpy.types.Scene, 'tweenkis_smart_trail_active'):
            del bpy.types.Scene.tweenkis_smart_trail_active
        if hasattr(bpy.types.Scene, 'tweenkis_trail_range'):
            del bpy.types.Scene.tweenkis_trail_range
        if hasattr(bpy.types.Scene, 'tweenkis_trail_dot_size'):
            del bpy.types.Scene.tweenkis_trail_dot_size
        
        # Remove Ghost properties if they exist
        if hasattr(bpy.types.Scene, 'tweenkis_ghost_opacity'):
            del bpy.types.Scene.tweenkis_ghost_opacity
        if hasattr(bpy.types.Scene, 'tweenkis_ghost_color_before'):
            del bpy.types.Scene.tweenkis_ghost_color_before
        if hasattr(bpy.types.Scene, 'tweenkis_ghost_color_after'):
            del bpy.types.Scene.tweenkis_ghost_color_after
        if hasattr(bpy.types.Scene, 'tweenkis_ghost_steps'):
            del bpy.types.Scene.tweenkis_ghost_steps
        if hasattr(bpy.types.Scene, 'tweenkis_ghost_step_size'):
            del bpy.types.Scene.tweenkis_ghost_step_size
        # Remove Playblast properties if they exist
        if hasattr(bpy.types.Scene, 'tweenkis_playblast_show_overlay'):
            del bpy.types.Scene.tweenkis_playblast_show_overlay
        
    except Exception as e:
        print(f"Tweenkis Unregistration Error: {e}")


if __name__ == "__main__":
    register()