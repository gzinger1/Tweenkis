"""
Tweenkis UI Panel - Professional Animation Tools with Instant Tween Interface
Location: 3D Viewport > Sidebar (N) > Tweenkis Tab
Compatible with Blender 4.0+ and 5.0+
"""

import bpy

# Compatibility check for UI features
def has_grid_flow():
    """Check if grid_flow is available (should be in all modern Blender versions)"""
    try:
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
    
    @classmethod
    def poll(cls, context):
        """Only show panel when armature is selected and in Pose Mode"""
        return (context.mode == 'POSE' and 
                context.active_object and 
                context.active_object.type == 'ARMATURE')
    
    def draw(self, context):
        layout = self.layout
        scene = context.scene
        
        # Status check - show info if no bones selected
        if not context.selected_pose_bones:
            box = layout.box()
            box.label(text="Select bones to animate", icon='BONE_DATA')
            return
        
        # === INSTANT TWEEN SECTION ===
        layout.label(text="Instant Tween", icon='KEYTYPE_BREAKDOWN_VEC')
        
        # Percentage buttons grid
        if has_grid_flow():
            flow = layout.grid_flow(row_major=True, columns=5, even_columns=True, align=True)
        else:
            flow = layout.row(align=True)
        
        # Instant tween buttons: [-10], [25], [50], [75], [120]
        tween_values = [
            ("-10", -10),
            ("25", 25),
            ("50", 50),
            ("75", 75),
            ("120", 120)
        ]
        
        for label, factor in tween_values:
            op = flow.operator("tweenkis.apply_tween", text=label)
            op.factor = factor
        
        # Tween slider — drag to scrub between neighbor keys; release or type a
        # value to commit it as a key (smart keying).
        layout.separator()
        row = layout.row()
        row.prop(scene, "tweenkis_preview_factor", text="Tween", slider=True)
        
        # === SMART OFFSET ===
        layout.separator()
        layout.label(text="Smart Offset", icon='TRACKING')
        
        row = layout.row(align=True)
        row.prop(scene, "tweenkis_smart_offset_active", text="Enable")
        
        if scene.tweenkis_smart_offset_active:
            sub = layout.column(align=True)
            sub.prop(scene, "tweenkis_offset_range", text="Range")
            sub.operator("tweenkis.smart_offset", text="Apply Offset", icon='TRACKING')
        
        # === VISUALIZATION SECTION ===
        layout.separator()
        layout.label(text="Visualization", icon='ANIM_DATA')
        
        # Smart Trail toggle and controls
        row = layout.row(align=True)
        trail_icon = 'HIDE_OFF' if scene.tweenkis_smart_trail_active else 'HIDE_ON'
        row.operator("tweenkis.smart_trail", text="Smart Trail", icon=trail_icon)
        row.operator("tweenkis.clear_all_trails", text="", icon='X')
        
        # Trail settings when active
        if scene.tweenkis_smart_trail_active:
            box = layout.box()
            col = box.column(align=True)
            col.prop(scene, "tweenkis_trail_range", text="Range")
            col.prop(scene, "tweenkis_trail_dot_size", text="Dot Size", slider=True)
        
        # === ONION SKIN SECTION ===
        layout.separator()
        layout.label(text="Onion Skin", icon='GHOST_ENABLED')
        
        # Onion-skin controls — transparent deformed-mesh ghosts (blue = past,
        # red = future). Works on the active mesh, or auto-finds the meshes
        # skinned to the active armature.
        row = layout.row(align=True)
        row.operator("tweenkis.create_ghosts", text="Create Ghosts", icon='GHOST_ENABLED')
        row.operator("tweenkis.clear_ghosts", text="", icon='X')

        # Ghost settings
        box = layout.box()
        col = box.column(align=True)
        col.prop(scene, "tweenkis_ghost_opacity", text="Opacity", slider=True)

        row = col.row(align=True)
        row.prop(scene, "tweenkis_ghost_steps", text="Steps")
        row.prop(scene, "tweenkis_ghost_step_size", text="Size")

        col.prop(scene, "tweenkis_ghost_update_on_release", text="Auto-Update on Frame Change")
        
        # Update button when in release mode
        if scene.tweenkis_ghost_update_on_release:
            col.operator("tweenkis.update_ghosts", text="Update Ghosts", icon='FILE_REFRESH')
        
        # === PLAYBLAST SECTION ===
        layout.separator()
        layout.label(text="Playblast", icon='RENDER_ANIMATION')
        
        # Playblast controls
        box = layout.box()
        col = box.column(align=True)
        col.prop(scene, "tweenkis_playblast_show_overlay", text="Show Overlay")
        
        row = col.row(align=True)
        row.operator("tweenkis.render_playblast", text="Render Playblast", icon='RENDER_ANIMATION')
        row.operator("tweenkis.open_playblast_location", text="", icon='FILE_FOLDER')

        # === MORE TOOLS (collapsed by default) ===
        # Secondary / experimental tools kept out of the main workflow.
        layout.separator()
        more = layout.box()
        header = more.row()
        header.prop(
            scene,
            "tweenkis_show_more_tools",
            text="More tools",
            icon='TRIA_DOWN' if scene.tweenkis_show_more_tools else 'TRIA_RIGHT',
            emboss=False,
        )

        if scene.tweenkis_show_more_tools:
            col = more.column(align=True)

            # Smooth — soften current key toward neighbor midpoint
            row = col.row(align=True)
            row.prop(scene, "tweenkis_smooth_factor", text="Smooth", slider=True)

            # Blend to Neighbor
            row = col.row(align=True)
            blend_left = row.operator("tweenkis.blend_neighbor", text="← Blend")
            blend_left.direction = 'LEFT'
            blend_left.factor = 0.5
            blend_right = row.operator("tweenkis.blend_neighbor", text="Blend →")
            blend_right.direction = 'RIGHT'
            blend_right.factor = 0.5

            col.separator()

            # Push/Pull — exaggerate or soften an existing pose
            row = col.row(align=True)
            row.prop(scene, "tweenkis_push_pull", text="Push/Pull")
            row.operator("tweenkis.push_pull", text="Apply", icon='FULLSCREEN_ENTER')

            col.separator()

            # Noise / Wave — use carefully; Wave is rough on IK controls
            noise_box = col.box()
            ncol = noise_box.column(align=True)
            ncol.label(text="Noise / Wave")
            ncol.prop(scene, "tweenkis_noise_mode", expand=True)
            ncol.prop(scene, "tweenkis_noise_amplitude", text="Amount", slider=True)
            if scene.tweenkis_noise_mode == 'WAVE':
                ncol.prop(scene, "tweenkis_noise_frequency", text="Frequency", slider=True)

            col.separator()

            row = col.row(align=True)
            row.operator("tweenkis.ease_in_out", text="Ease", icon='SMOOTHCURVE')
            row.operator("tweenkis.scale_keys", text="Scale", icon='FULLSCREEN_ENTER')

            row = col.row()
            row.operator("tweenkis.time_offset", text="Time Offset", icon='TIME')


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
