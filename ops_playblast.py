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
            
            # Set render settings for playblast
            scene.render.image_settings.file_format = 'FFMPEG'
            scene.render.ffmpeg.format = 'MPEG4'
            scene.render.ffmpeg.codec = 'H264'
            scene.render.ffmpeg.constant_rate_factor = 'HIGH'
            scene.render.filepath = output_path
            scene.render.use_file_extension = True
            
            # Set resolution from viewport if needed
            for area in context.screen.areas:
                if area.type == 'VIEW_3D':
                    for region in area.regions:
                        if region.type == 'WINDOW':
                            # Use current viewport resolution
                            break
            
            # Add text overlay if enabled
            overlay_objects = []
            if scene.tweenkis_playblast_show_overlay:
                overlay_objects = self.create_overlay_objects(context, filename)
            
            try:
                # Render the animation
                bpy.ops.render.opengl(animation=True, view_context=True)
                
                self.report({'INFO'}, f"Tweenkis: Playblast rendered to {output_path}")
                
            finally:
                # Clean up overlay objects
                for obj in overlay_objects:
                    if obj and obj.name in bpy.data.objects:
                        bpy.data.objects.remove(obj, do_unlink=True)
                
                # Restore original settings
                scene.render.image_settings.file_format = original_file_format
                scene.render.filepath = original_filepath
                scene.render.use_file_extension = original_use_file_extension
            
            return {'FINISHED'}
            
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis Playblast: {e}")
            return {'CANCELLED'}
    
    def create_overlay_objects(self, context, filename):
        """Create text objects for frame number and filename overlay"""
        overlay_objects = []
        scene = context.scene
        
        try:
            # Create collection for overlays
            overlay_collection_name = "_Tweenkis_Playblast_Overlay"
            overlay_collection = bpy.data.collections.get(overlay_collection_name)
            
            if overlay_collection is None:
                overlay_collection = bpy.data.collections.new(overlay_collection_name)
                context.scene.collection.children.link(overlay_collection)
            
            # Clear existing overlay objects
            for obj in list(overlay_collection.objects):
                bpy.data.objects.remove(obj, do_unlink=True)
            
            # Get camera or viewport info for positioning
            camera = scene.camera
            if not camera:
                # No camera, create text in world space
                text_location = Vector((10, 10, 5))
            else:
                # Position relative to camera view
                text_location = camera.location + Vector((5, 5, 2))
            
            # Create frame number text
            frame_text_data = bpy.data.curves.new(name="Tweenkis_Frame_Text", type='FONT')
            frame_text_data.body = f"Frame: {scene.frame_current}"
            frame_text_data.size = 2.0
            frame_text_data.align_x = 'RIGHT'
            frame_text_data.align_y = 'TOP'
            
            frame_text_obj = bpy.data.objects.new("Tweenkis_Frame_Text", frame_text_data)
            frame_text_obj.location = text_location + Vector((0, 0, 1))
            overlay_collection.objects.link(frame_text_obj)
            overlay_objects.append(frame_text_obj)
            
            # Create filename text
            filename_text_data = bpy.data.curves.new(name="Tweenkis_Filename_Text", type='FONT')
            filename_text_data.body = filename
            filename_text_data.size = 1.5
            filename_text_data.align_x = 'RIGHT'
            filename_text_data.align_y = 'TOP'
            
            filename_text_obj = bpy.data.objects.new("Tweenkis_Filename_Text", filename_text_data)
            filename_text_obj.location = text_location
            overlay_collection.objects.link(filename_text_obj)
            overlay_objects.append(filename_text_obj)
            
            # Make overlay objects visible but non-selectable
            for obj in overlay_objects:
                obj.hide_select = True
                
                # Create overlay material
                if not obj.data.materials:
                    overlay_material = self.create_overlay_material()
                    obj.data.materials.append(overlay_material)
            
            # Add driver to update frame number during animation
            if scene.frame_current != scene.frame_start:
                self.add_frame_driver(frame_text_data)
            
        except Exception as e:
            print(f"Tweenkis: Error creating overlay objects - {e}")
        
        return overlay_objects
    
    def create_overlay_material(self):
        """Create material for text overlay"""
        material_name = "Tweenkis_Overlay_Material"
        material = bpy.data.materials.get(material_name)
        
        if material is None:
            material = bpy.data.materials.new(material_name)
            material.use_nodes = True
            
            # Clear default nodes
            material.node_tree.nodes.clear()
            
            # Create emission shader for visibility
            emission = material.node_tree.nodes.new('ShaderNodeEmission')
            emission.inputs['Color'].default_value = (1.0, 1.0, 1.0, 1.0)  # White
            emission.inputs['Strength'].default_value = 2.0
            
            output = material.node_tree.nodes.new('ShaderNodeOutputMaterial')
            material.node_tree.links.new(emission.outputs['Emission'], output.inputs['Surface'])
            
            # Set for overlay rendering
            material.blend_method = 'BLEND'
        
        return material
    
    def add_frame_driver(self, text_data):
        """Add driver to update frame number text during animation"""
        try:
            # Clear existing drivers
            text_data.driver_remove("body")
            
            # Add new driver
            driver = text_data.driver_add("body")
            driver.driver.expression = f'"Frame: " + str(frame)'
            
            # Add frame variable
            var = driver.driver.variables.new()
            var.name = "frame"
            var.targets[0].id_type = 'SCENE'
            var.targets[0].id = bpy.context.scene
            var.targets[0].data_path = "frame_current"
            
        except Exception as e:
            print(f"Tweenkis: Could not add frame driver - {e}")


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