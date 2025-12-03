"""
Tweenkis UI Panel - Professional Animation Tools
Location: 3D Viewport > Sidebar (N) > Tweenkis Tab
Compatible with Blender 4.0+ and 5.0+
"""

import bpy

# Compatibility check for UI features
def has_grid_flow():
    """Check if grid_flow is available (should be in all modern Blender versions)"""
    try:
        # Test if grid_flow method exists
        return hasattr(bpy.types.UILayout, 'grid_flow')
    except:
        return False


class Tweenkis_PT_Main(bpy.types.Panel):
    """Main Tweenkis panel in the 3D Viewport sidebar"""
    
    bl_label = "Tweenkis"
    bl_idname = "TWEENKIS_PT_main"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Tweenkis"
    
    def draw(self, context):
        layout = self.layout
        scene = context.scene
        
        # Header info
        if context.mode != 'POSE':
            box = layout.box()
            box.label(text="Switch to Pose Mode", icon='INFO')
            return
            
        # Overshoot slider (Row 1)
        row = layout.row()
        row.prop(scene, "tweenkis_overshoot", text="Overshoot")
        
        # Quick buttons grid (Row 2)
        # Use grid_flow if available (modern Blender), fallback to row layout
        if has_grid_flow():
            flow = layout.grid_flow(row_major=True, columns=5, even_columns=True, align=True)
        else:
            flow = layout.row(align=True)
        
        # Quick percentage buttons
        quick_ops = [
            ("-10", -10),
            ("25", 25), 
            ("50", 50),
            ("75", 75),
            ("120", 120)
        ]
        
        for label, value in quick_ops:
            op = flow.operator("tweenkis.quick_tween", text=label)
            op.factor = value
        
        # Main breakdown button (Row 3)
        layout.separator()
        row = layout.row()
        row.scale_y = 1.5
        row.operator("tweenkis.breakdown", text="BREAKDOWN", icon='KEYTYPE_BREAKDOWN_VEC')
        
        # Tools section separator
        layout.separator()
        layout.label(text="Tools", icon='TOOL_SETTINGS')
        
        # Push/Pull (Row 5)
        row = layout.row(align=True)
        row.prop(scene, "tweenkis_push_pull", text="Push/Pull")
        row.operator("tweenkis.push_pull", text="Apply", icon='FULLSCREEN_ENTER')
        
        # Smart Offset (Row 6)
        row = layout.row(align=True)
        row.prop(scene, "tweenkis_smart_offset_active", text="Smart Offset")
        
        if scene.tweenkis_smart_offset_active:
            sub = layout.column(align=True)
            sub.prop(scene, "tweenkis_offset_range", text="Range")
            sub.operator("tweenkis.smart_offset", text="Apply Offset", icon='TRACKING')
        
        # Additional Tools section
        layout.separator()
        layout.label(text="Curve Tools", icon='CURVE_BEZCURVE')
        
        # Smooth and Noise tools
        row = layout.row(align=True)
        row.operator("tweenkis.smooth", text="Smooth", icon='SMOOTHCURVE')
        row.operator("tweenkis.wave_noise", text="Noise", icon='FORCE_TURBULENCE')
        
        # Blend to Neighbor
        row = layout.row(align=True)
        blend_left = row.operator("tweenkis.blend_neighbor", text="← Blend")
        blend_left.direction = 'LEFT'
        blend_left.factor = 0.5
        blend_right = row.operator("tweenkis.blend_neighbor", text="Blend →")
        blend_right.direction = 'RIGHT'
        blend_right.factor = 0.5
        
        # Curve tool properties (show when non-default values)
        if (hasattr(scene, 'tweenkis_smooth_factor') and hasattr(scene, 'tweenkis_noise_strength') and 
            (scene.tweenkis_smooth_factor != 0.5 or scene.tweenkis_noise_strength != 0.1)):
            box = layout.box()
            col = box.column(align=True)
            col.prop(scene, "tweenkis_smooth_factor", text="Smooth", slider=True)
            col.prop(scene, "tweenkis_noise_strength", text="Noise", slider=True)
        
        # Status info
        if not context.selected_pose_bones:
            layout.separator()
            box = layout.box()
            box.label(text="Select bones to animate", icon='BONE_DATA')


def register():
    """Register UI classes"""
    try:
        bpy.utils.register_class(Tweenkis_PT_Main)
    except Exception as e:
        print(f"Tweenkis UI Registration Error: {e}")


def unregister():
    """Unregister UI classes"""
    try:
        bpy.utils.unregister_class(Tweenkis_PT_Main)
    except Exception as e:
        print(f"Tweenkis UI Unregistration Error: {e}")