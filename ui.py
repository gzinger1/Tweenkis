"""
Tweenkis UI — 3D Viewport > Sidebar (N) > Tweenkis tab.
One tab, collapsible sub-panels, no pie menus.
"""

import bpy

from . import core
from .ops_smart_trail import find_trail


class _TweenkisPanel:
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Tweenkis"

    @classmethod
    def poll(cls, context):
        return core.pose_poll(context)


class Tweenkis_PT_Main(_TweenkisPanel, bpy.types.Panel):
    """Instant Tween + pose tools"""

    bl_label = "Tweenkis"
    bl_idname = "TWEENKIS_PT_main"

    def draw(self, context):
        layout = self.layout
        scene = context.scene

        if not core.bones_poll(context):
            layout.box().label(text="Select bones to animate", icon='BONE_DATA')

        col = layout.column()
        col.enabled = core.bones_poll(context)

        col.label(text="Instant Tween", icon='KEYTYPE_BREAKDOWN_VEC')
        flow = col.grid_flow(row_major=True, columns=5, even_columns=True, align=True)
        for label, factor in (("-10", -10), ("25", 25), ("50", 50), ("75", 75), ("120", 120)):
            flow.operator("tweenkis.apply_tween", text=label).factor = factor
        sub = col.column(align=True)
        sub.prop(scene, "tweenkis_preview_factor", text="Tween", slider=True)
        sub.prop(scene, "tweenkis_default_blend", text="To Default", slider=True)

        col.separator()
        col.label(text="Pose", icon='ARMATURE_DATA')
        row = col.row(align=True)
        row.operator("tweenkis.copy_pose", text="Copy", icon='COPYDOWN')
        row.operator("tweenkis.paste_pose", text="Paste", icon='PASTEDOWN').flipped = False
        row.operator("tweenkis.paste_pose", text="Flipped", icon='PASTEFLIPDOWN').flipped = True
        row = col.row(align=True)
        row.operator("tweenkis.select_opposite", text="Select Opposite", icon='MOD_MIRROR').extend = False
        row.operator("tweenkis.select_opposite", text="", icon='ADD').extend = True

        col.separator()
        col.label(text="Smart Offset", icon='TRACKING')
        col.prop(scene, "tweenkis_smart_offset_active", text="Enable")
        if scene.tweenkis_smart_offset_active:
            sub = col.column(align=True)
            sub.label(text="Change the pose, then Apply")
            sub.prop(scene, "tweenkis_offset_range", text="Range")
            sub.operator("tweenkis.smart_offset", text="Apply Offset", icon='TRACKING')


class Tweenkis_PT_Timing(_TweenkisPanel, bpy.types.Panel):
    bl_label = "Timing"
    bl_idname = "TWEENKIS_PT_timing"
    bl_parent_id = "TWEENKIS_PT_main"

    def draw(self, context):
        layout = self.layout
        col = layout.column(align=True)
        col.enabled = core.bones_poll(context)

        row = col.row(align=True)
        row.operator("tweenkis.nudge_keys", text="Nudge", icon='TRIA_LEFT').delta = -1
        row.operator("tweenkis.nudge_keys", text="Nudge", icon='TRIA_RIGHT').delta = 1
        row = col.row(align=True)
        row.operator("tweenkis.inbetween", text="Frame", icon='REMOVE').delta = -1
        row.operator("tweenkis.inbetween", text="Frame", icon='ADD').delta = 1
        row = col.row(align=True)
        row.operator("tweenkis.select_keys_side", text="Select Left", icon='BACK').side = 'LEFT'
        row.operator("tweenkis.select_keys_side", text="Select Right", icon='FORWARD').side = 'RIGHT'
        col.operator("tweenkis.share_key_timing", text="Share Key Timing (from active)", icon='LINKED')


class Tweenkis_PT_Curves(_TweenkisPanel, bpy.types.Panel):
    bl_label = "Curve Sliders"
    bl_idname = "TWEENKIS_PT_curves"
    bl_parent_id = "TWEENKIS_PT_main"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        col = layout.column(align=True)
        col.enabled = core.bones_poll(context)
        col.row(align=True).prop(scene, "tweenkis_key_scope", expand=True)
        col.separator()
        col.prop(scene, "tweenkis_blend_factor", text="Blend ◀ ▶", slider=True)
        col.prop(scene, "tweenkis_ease_factor", text="Ease In ◀ ▶ Out", slider=True)
        col.prop(scene, "tweenkis_scale_factor", text="Scale", slider=True)
        col.prop(scene, "tweenkis_smooth_factor", text="Smooth", slider=True)
        col.prop(scene, "tweenkis_time_shift", text="Time Offset", slider=True)
        col.separator()
        col.operator("tweenkis.reset_curve_sliders", text="Reset Sliders", icon='LOOP_BACK')


class Tweenkis_PT_Trail(_TweenkisPanel, bpy.types.Panel):
    bl_label = "Smart Trail"
    bl_idname = "TWEENKIS_PT_trail"
    bl_parent_id = "TWEENKIS_PT_main"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        col = layout.column(align=True)

        row = col.row(align=True)
        bone = context.active_pose_bone
        shown = bone is not None and find_trail(context.active_object, bone.name) is not None
        row.operator(
            "tweenkis.smart_trail", text="Smart Trail", icon='HIDE_OFF' if shown else 'HIDE_ON', depress=shown
        )
        row.operator("tweenkis.refresh_trails", text="", icon='FILE_REFRESH')
        row.operator("tweenkis.clear_all_trails", text="", icon='X')
        col.operator("tweenkis.edit_trail", text="Edit Trail", icon='CURVE_PATH')

        col.separator()
        col.prop(scene, "tweenkis_trail_range", text="Range")
        col.prop(scene, "tweenkis_trail_dot_size", text="Dot Size", slider=True)
        row = col.row(align=True)
        row.prop(scene, "tweenkis_trail_velocity", text="Speed Colors", toggle=True)
        row.prop(scene, "tweenkis_trail_auto_refresh", text="Auto Refresh", toggle=True)


class Tweenkis_PT_Onion(_TweenkisPanel, bpy.types.Panel):
    bl_label = "Onion Skin"
    bl_idname = "TWEENKIS_PT_onion"
    bl_parent_id = "TWEENKIS_PT_main"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        row = layout.row(align=True)
        row.operator("tweenkis.create_ghosts", text="Create Ghosts", icon='GHOST_ENABLED')
        row.operator("tweenkis.update_ghosts", text="", icon='FILE_REFRESH')
        row.operator("tweenkis.clear_ghosts", text="", icon='X')
        col = layout.column(align=True)
        col.prop(scene, "tweenkis_ghost_mesh", text="Mesh")
        col.prop(scene, "tweenkis_ghost_opacity", text="Opacity", slider=True)
        row = col.row(align=True)
        row.prop(scene, "tweenkis_ghost_color_before", text="Before")
        row.prop(scene, "tweenkis_ghost_color_after", text="After")
        row = col.row(align=True)
        row.prop(scene, "tweenkis_ghost_steps", text="Steps")
        row.prop(scene, "tweenkis_ghost_step_size", text="Size")


class Tweenkis_PT_Playblast(_TweenkisPanel, bpy.types.Panel):
    bl_label = "Playblast"
    bl_idname = "TWEENKIS_PT_playblast"
    bl_parent_id = "TWEENKIS_PT_main"
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        col = self.layout.column(align=True)
        col.prop(context.scene, "tweenkis_playblast_show_overlay", text="Show Overlay")
        row = col.row(align=True)
        row.operator("tweenkis.render_playblast", text="Render Playblast", icon='RENDER_ANIMATION')
        row.operator("tweenkis.open_playblast_location", text="", icon='FILE_FOLDER')


class Tweenkis_PT_More(_TweenkisPanel, bpy.types.Panel):
    bl_label = "More Tools"
    bl_idname = "TWEENKIS_PT_more"
    bl_parent_id = "TWEENKIS_PT_main"
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        scene = context.scene
        col = self.layout.column(align=True)
        col.enabled = core.bones_poll(context)
        row = col.row(align=True)
        row.prop(scene, "tweenkis_push_pull", text="Push/Pull")
        row.operator("tweenkis.push_pull", text="Apply", icon='FULLSCREEN_ENTER')
        col.separator()
        box = col.box()
        ncol = box.column(align=True)
        ncol.label(text="Noise / Wave (rough on IK controls)")
        ncol.prop(scene, "tweenkis_noise_mode", expand=True)
        ncol.prop(scene, "tweenkis_noise_amplitude", text="Amount", slider=True)
        if scene.tweenkis_noise_mode == 'WAVE':
            ncol.prop(scene, "tweenkis_noise_frequency", text="Frequency", slider=True)


_classes = (
    Tweenkis_PT_Main,
    Tweenkis_PT_Timing,
    Tweenkis_PT_Curves,
    Tweenkis_PT_Trail,
    Tweenkis_PT_Onion,
    Tweenkis_PT_Playblast,
    Tweenkis_PT_More,
)


def register():
    for c in _classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(_classes):
        bpy.utils.unregister_class(c)
