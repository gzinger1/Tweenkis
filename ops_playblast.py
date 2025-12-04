"""
Tweenkis - Render Playblast Module
High-quality viewport rendering with optional overlays
"""

import bpy
import os
from mathutils import Vector


class TWEENKIS_OT_RenderPlayblast(bpy.types.Operator):
    """Render viewport playblast with optional frame/filename overlay"""
    
    bl_idname = "tweenkis.render_playblast"
    bl_label = "Render Playblast"
    bl_description = "Render viewport animation with optional overlays"
    bl_options = {'REGISTER'}
    
    def execute(self, context):
        try:
            scene = context.scene
            
            # Store original settings
            original_file_format = scene.render.image_settings.file_format
            original_filepath = scene.render.filepath
            original_use_file_extension = scene.render.use_file_extension
            
            # Get output path
            blend_filepath = bpy.data.filepath
            if not blend_filepath:
                output_dir = os.path.expanduser("~/Desktop/")
                filename = "tweenkis_playblast"
            else:
                output_dir = os.path.dirname(blend_filepath)
                filename = os.path.splitext(os.path.basename(blend_filepath))[0] + "_playblast"
            
            output_path = os.path.join(output_dir, filename)
            temp_output_path = output_path + "_temp"
            
            # Set render settings for playblast
            scene.render.image_settings.file_format = 'FFMPEG'
            scene.render.ffmpeg.format = 'MPEG4'
            scene.render.ffmpeg.codec = 'H264'
            scene.render.ffmpeg.constant_rate_factor = 'HIGH'
            scene.render.filepath = temp_output_path if scene.tweenkis_playblast_show_overlay else output_path
            scene.render.use_file_extension = True
            
            try:
                # Render the animation (no 3D overlay objects)
                bpy.ops.render.opengl(animation=True, view_context=True)
                
                # Add 2D text overlay if enabled
                if scene.tweenkis_playblast_show_overlay:
                    final_output = output_path + ".mp4"
                    temp_video = temp_output_path + ".mp4"
                    
                    if self.add_2d_text_overlay(temp_video, final_output, filename, scene):
                        # Clean up temp file
                        if os.path.exists(temp_video):
                            os.remove(temp_video)
                        self.report({'INFO'}, f"Tweenkis: Playblast with overlay rendered to {final_output}")
                    else:
                        # Fallback: rename temp file if overlay failed
                        if os.path.exists(temp_video):
                            os.rename(temp_video, final_output)
                        self.report({'WARNING'}, f"Tweenkis: Overlay failed, saved without overlay to {final_output}")
                else:
                    self.report({'INFO'}, f"Tweenkis: Playblast rendered to {output_path}.mp4")
                
            finally:
                # Restore original settings
                scene.render.image_settings.file_format = original_file_format
                scene.render.filepath = original_filepath
                scene.render.use_file_extension = original_use_file_extension
            
            return {'FINISHED'}
            
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis Playblast: {e}")
            return {'CANCELLED'}
    
    def add_2d_text_overlay(self, input_video, output_video, filename, scene):
        """Add 2D text overlay to video using FFmpeg"""
        try:
            import subprocess
            
            # Check if FFmpeg is available
            try:
                subprocess.run(['ffmpeg', '-version'], capture_output=True, check=True)
            except (subprocess.CalledProcessError, FileNotFoundError):
                print("Tweenkis: FFmpeg not found. Please install FFmpeg for text overlays.")
                return False
            
            # Get video info for positioning
            probe_cmd = [
                'ffprobe', '-v', 'quiet', '-print_format', 'json', 
                '-show_streams', input_video
            ]
            
            try:
                probe_result = subprocess.run(probe_cmd, capture_output=True, text=True, check=True)
                import json
                video_info = json.loads(probe_result.stdout)
                
                # Get video dimensions
                video_stream = next(s for s in video_info['streams'] if s['codec_type'] == 'video')
                width = int(video_stream['width'])
                height = int(video_stream['height'])
                
                # Calculate font size based on video resolution
                font_size = max(12, width // 80)  # Adaptive font size
                small_font_size = max(10, width // 100)
                
                # Position calculations
                margin = width // 100  # 1% margin
                bottom_margin = height // 50  # 2% from bottom
                
            except (subprocess.CalledProcessError, json.JSONDecodeError, StopIteration):
                # Fallback values if probe fails
                width, height = 1920, 1080
                font_size = 24
                small_font_size = 18
                margin = 20
                bottom_margin = 40
            
            # Create overlay filter with semi-transparent background and text
            overlay_filter = (
                f"[0:v]"
                # Draw semi-transparent background bar
                f"drawbox=x=0:y=h-{bottom_margin + font_size + 10}:w=w:h={font_size + 20}:"
                f"color=black@0.7:thickness=fill,"
                # Add frame number on the left
                f"drawtext=text='Frame\\: %{{frame_num}}':fontsize={font_size}:"
                f"fontcolor=white:x={margin}:y=h-{bottom_margin + font_size},"
                # Add filename on the right
                f"drawtext=text='{filename}':fontsize={small_font_size}:"
                f"fontcolor=white:x=w-text_w-{margin}:y=h-{bottom_margin + font_size//2}[v]"
            )
            
            # FFmpeg command
            ffmpeg_cmd = [
                'ffmpeg', '-y',  # Overwrite output
                '-i', input_video,
                '-vf', overlay_filter,
                '-map', '[v]',
                '-map', '0:a?',  # Copy audio if present
                '-c:a', 'copy',  # Copy audio codec
                '-c:v', 'libx264',
                '-crf', '18',  # High quality
                output_video
            ]
            
            # Run FFmpeg
            result = subprocess.run(ffmpeg_cmd, capture_output=True, text=True)
            
            if result.returncode == 0:
                return True
            else:
                print(f"Tweenkis: FFmpeg error - {result.stderr}")
                return False
                
        except Exception as e:
            print(f"Tweenkis: Error adding 2D overlay - {e}")
            return False


class TWEENKIS_OT_OpenPlayblastLocation(bpy.types.Operator):
    """Open the folder containing rendered playblasts"""
    
    bl_idname = "tweenkis.open_playblast_location"
    bl_label = "Open Playblast Folder"
    bl_description = "Open the folder where playblasts are saved"
    bl_options = {'REGISTER'}
    
    def execute(self, context):
        try:
            # Get output directory
            blend_filepath = bpy.data.filepath
            if not blend_filepath:
                output_dir = os.path.expanduser("~/Desktop/")
            else:
                output_dir = os.path.dirname(blend_filepath)
            
            # Open folder in file explorer
            import subprocess
            import platform
            
            system = platform.system()
            if system == "Darwin":  # macOS
                subprocess.run(["open", output_dir])
            elif system == "Windows":
                subprocess.run(["explorer", output_dir])
            else:  # Linux
                subprocess.run(["xdg-open", output_dir])
            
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
        
        # Add scene properties
        bpy.types.Scene.tweenkis_playblast_show_overlay = bpy.props.BoolProperty(
            name="Show Frame/Filename Overlay",
            description="Add frame number and filename overlay to playblast",
            default=True
        )
        
    except Exception as e:
        print(f"Tweenkis Playblast Registration Error: {e}")


def unregister():
    """Unregister playblast operators and properties"""
    try:
        bpy.utils.unregister_class(TWEENKIS_OT_OpenPlayblastLocation)
        bpy.utils.unregister_class(TWEENKIS_OT_RenderPlayblast)
        
        # Remove scene properties
        del bpy.types.Scene.tweenkis_playblast_show_overlay
        
    except Exception as e:
        print(f"Tweenkis Playblast Unregistration Error: {e}")