"""
Tweenkis - Render Playblast Module
Viewport playblast with optional burned-in metadata, using Blender's native
render stamp system. No external dependencies (no FFmpeg CLI) — per DEV_SPECS.
"""

import bpy
import os


# Render-state keys we save and restore around a playblast so the user's scene
# settings are never left mutated.
_SAVED_RENDER_ATTRS = (
    'use_stamp', 'use_stamp_frame', 'use_stamp_time', 'use_stamp_date',
    'use_stamp_filename', 'use_stamp_camera', 'use_stamp_scene',
    'stamp_font_size', 'use_file_extension', 'filepath',
)
_SAVED_FFMPEG_ATTRS = ('format', 'codec', 'constant_rate_factor')


class TWEENKIS_OT_RenderPlayblast(bpy.types.Operator):
    """Render viewport playblast with optional frame/filename overlay"""

    bl_idname = "tweenkis.render_playblast"
    bl_label = "Render Playblast"
    bl_description = "Render viewport animation with optional native metadata overlay"
    bl_options = {'REGISTER'}

    def execute(self, context):
        scene = context.scene
        render = scene.render

        # ── Save state (restored in finally) ─────────────────────────────────
        image_settings = render.image_settings
        saved = {a: getattr(render, a) for a in _SAVED_RENDER_ATTRS}
        saved_format = image_settings.file_format
        # media_type was added in Blender 4.4 — FFMPEG output is only selectable
        # once media_type == 'VIDEO'. Guard so we stay compatible with 4.0–4.3.
        has_media_type = hasattr(image_settings, 'media_type')
        saved_media_type = image_settings.media_type if has_media_type else None
        saved_ffmpeg = {a: getattr(render.ffmpeg, a) for a in _SAVED_FFMPEG_ATTRS}

        try:
            # ── Resolve output path ──────────────────────────────────────────
            blend_filepath = bpy.data.filepath
            if not blend_filepath:
                output_dir = os.path.expanduser("~/Desktop")
                base_name = "tweenkis_playblast"
            else:
                output_dir = os.path.dirname(blend_filepath)
                base_name = os.path.splitext(os.path.basename(blend_filepath))[0] + "_playblast"

            output_path = os.path.join(output_dir, base_name)

            # ── Configure FFMPEG / H.264 MP4 output ──────────────────────────
            # On Blender 4.4+ FFMPEG is only valid after switching to video media.
            if has_media_type:
                image_settings.media_type = 'VIDEO'
            image_settings.file_format = 'FFMPEG'
            render.ffmpeg.format = 'MPEG4'
            render.ffmpeg.codec = 'H264'
            render.ffmpeg.constant_rate_factor = 'HIGH'
            render.filepath = output_path
            render.use_file_extension = True

            # ── Native burned-in overlay (Blender's stamp system) ────────────
            if scene.tweenkis_playblast_show_overlay:
                render.use_stamp = True
                render.use_stamp_frame = True
                render.use_stamp_time = True
                render.use_stamp_date = True
                render.use_stamp_filename = True
                render.use_stamp_camera = True
                render.use_stamp_scene = True
                render.stamp_font_size = 16

            # ── Render the viewport animation ─────────────────────────────────
            bpy.ops.render.opengl(animation=True, view_context=True)

            # Blender appends the frame range to movie filenames (e.g.
            # name0001-0012.mp4), so report the real path via frame_path()
            # rather than the bare base path. Must be read before the finally
            # block restores the render settings frame_path() depends on.
            actual_path = render.frame_path(frame=scene.frame_start)
            self.report({'INFO'}, f"Tweenkis: Playblast rendered to {actual_path}")
            return {'FINISHED'}

        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis Playblast: {e}")
            return {'CANCELLED'}

        finally:
            # ── Restore original render settings ─────────────────────────────
            # Restore media_type before file_format (file_format validity depends
            # on it), then the rest.
            if has_media_type:
                image_settings.media_type = saved_media_type
            image_settings.file_format = saved_format
            for a, v in saved.items():
                setattr(render, a, v)
            for a, v in saved_ffmpeg.items():
                setattr(render.ffmpeg, a, v)


class TWEENKIS_OT_OpenPlayblastLocation(bpy.types.Operator):
    """Open the folder containing rendered playblasts"""

    bl_idname = "tweenkis.open_playblast_location"
    bl_label = "Open Playblast Folder"
    bl_description = "Open the folder where playblasts are saved"
    bl_options = {'REGISTER'}

    def execute(self, context):
        try:
            blend_filepath = bpy.data.filepath
            output_dir = (os.path.dirname(blend_filepath)
                          if blend_filepath else os.path.expanduser("~/Desktop"))

            # bpy.ops.wm.path_open is the native, cross-platform, sandbox-safe
            # way to reveal a folder — no subprocess / platform branching needed.
            bpy.ops.wm.path_open(filepath=output_dir)

            self.report({'INFO'}, f"Tweenkis: Opened {output_dir}")
            return {'FINISHED'}

        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis: Could not open folder - {e}")
            return {'CANCELLED'}


def register():
    """Register playblast operators and properties"""
    try:
        bpy.utils.register_class(TWEENKIS_OT_RenderPlayblast)
        bpy.utils.register_class(TWEENKIS_OT_OpenPlayblastLocation)

        bpy.types.Scene.tweenkis_playblast_show_overlay = bpy.props.BoolProperty(
            name="Show Frame/Filename Overlay",
            description="Burn frame number, time and filename into the playblast using Blender's native render stamp",
            default=True
        )

    except Exception as e:
        print(f"Tweenkis Playblast Registration Error: {e}")


def unregister():
    """Unregister playblast operators and properties"""
    try:
        bpy.utils.unregister_class(TWEENKIS_OT_OpenPlayblastLocation)
        bpy.utils.unregister_class(TWEENKIS_OT_RenderPlayblast)

        del bpy.types.Scene.tweenkis_playblast_show_overlay

    except Exception as e:
        print(f"Tweenkis Playblast Unregistration Error: {e}")
