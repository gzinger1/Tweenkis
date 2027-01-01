"""
Tweenkis - Render Playblast
Viewport playblast to MP4 with optional burned-in metadata, using Blender's own
FFmpeg output and render stamp. No external dependencies.
"""

import os

import bpy

_RENDER_SETTINGS = {
    'use_file_extension': True,
    'use_overwrite': True,
    'use_stamp': True,
    'use_stamp_frame': True,
    'use_stamp_time': True,
    'use_stamp_date': True,
    'use_stamp_filename': True,
    'use_stamp_camera': True,
    'use_stamp_scene': True,
    'stamp_font_size': 16,
}
_FFMPEG_SETTINGS = {
    'format': 'MPEG4',
    'codec': 'H264',
    'constant_rate_factor': 'HIGH',
    'audio_codec': 'AAC',  # keep the scene's sound, for lip sync and beats
}


def output_folder():
    """Next to the .blend, or the Desktop (home if there is none) while unsaved."""
    if bpy.data.filepath:
        return os.path.dirname(bpy.data.filepath)
    desktop = os.path.expanduser("~/Desktop")
    return desktop if os.path.isdir(desktop) else os.path.expanduser("~")


class _SavedSettings:
    """Put the scene's render settings back exactly as they were."""

    def __init__(self, render):
        self.render, self.image = render, render.image_settings
        # Order matters on restore: each setting decides which values are valid for the next.
        image = [
            a for a in ('media_type', 'file_format', 'color_mode', 'color_depth') if hasattr(self.image, a)
        ]
        self.saved = [
            (owner, a, getattr(owner, a))
            for owner, attrs in (
                (render.ffmpeg, _FFMPEG_SETTINGS),
                (self.image, image),
                (
                    render,
                    [*_RENDER_SETTINGS, 'filepath', 'resolution_x', 'resolution_y', 'resolution_percentage'],
                ),
            )
            for a in attrs
        ]

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        for owner, attr, value in self.saved:
            try:
                setattr(owner, attr, value)
            except TypeError as e:
                print(f"Tweenkis Playblast: could not restore {attr}: {e}")
        return False


class TWEENKIS_OT_RenderPlayblast(bpy.types.Operator):
    """Render what this viewport shows to an MP4 next to your .blend file"""

    bl_idname = "tweenkis.render_playblast"
    bl_label = "Render Playblast"
    bl_options = {'REGISTER'}

    @classmethod
    def poll(cls, context):
        return context.area is not None and context.area.type == 'VIEW_3D'

    def execute(self, context):
        scene, render = context.scene, context.scene.render
        name = os.path.splitext(os.path.basename(bpy.data.filepath))[0]
        try:
            with _SavedSettings(render):
                if hasattr(render.image_settings, 'media_type'):  # Blender 5.0+
                    render.image_settings.media_type = 'VIDEO'
                render.image_settings.file_format = 'FFMPEG'
                for attr, value in _FFMPEG_SETTINGS.items():
                    setattr(render.ffmpeg, attr, value)
                for attr, value in _RENDER_SETTINGS.items():
                    setattr(render, attr, value)
                render.use_stamp = scene.tweenkis_playblast_show_overlay
                render.filepath = os.path.join(
                    output_folder(), f"{name}_playblast" if name else "tweenkis_playblast"
                )
                # H.264 only takes even sizes; round down after applying the percentage.
                scale = render.resolution_percentage / 100
                render.resolution_x = max(2, int(render.resolution_x * scale) // 2 * 2)
                render.resolution_y = max(2, int(render.resolution_y * scale) // 2 * 2)
                render.resolution_percentage = 100

                bpy.ops.render.opengl(animation=True, view_context=True)
                # Movie files get the frame range appended to their name.
                path = render.frame_path(frame=scene.frame_start, preview=scene.use_preview_range)
            self.report({'INFO'}, f"Tweenkis: Playblast saved to {path}")
            return {'FINISHED'}
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis Playblast: {e}")
            return {'CANCELLED'}


class TWEENKIS_OT_OpenPlayblastLocation(bpy.types.Operator):
    """Open the folder where playblasts are saved"""

    bl_idname = "tweenkis.open_playblast_location"
    bl_label = "Open Playblast Folder"
    bl_options = {'REGISTER'}

    @classmethod
    def poll(cls, _context):
        return os.path.isdir(output_folder())

    def execute(self, _context):
        try:
            bpy.ops.wm.path_open(filepath=output_folder())
            return {'FINISHED'}
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis: Could not open folder - {e}")
            return {'CANCELLED'}


_classes = (TWEENKIS_OT_RenderPlayblast, TWEENKIS_OT_OpenPlayblastLocation)


def register():
    for c in _classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.tweenkis_playblast_show_overlay = bpy.props.BoolProperty(
        name="Show Overlay",
        default=True,
        description="Burn frame number, time and file name into the playblast",
    )


def unregister():
    del bpy.types.Scene.tweenkis_playblast_show_overlay
    for c in reversed(_classes):
        bpy.utils.unregister_class(c)
