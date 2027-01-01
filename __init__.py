bl_info = {
    "name": "Tweenkis",
    "description": "Blocking toolkit for animators: tween, offset, editable motion trails, onion skin, playblast",
    "author": "Tweenkis Development Team",
    "version": (1, 7, 0),
    "blender": (4, 0, 0),
    "location": "3D Viewport > Sidebar (N) > Tweenkis",
    "doc_url": "https://github.com/gzinger1/Tweenkis",
    "category": "Animation",
}

from . import (
    curve_engine,
    ops_ghost,
    ops_playblast,
    ops_pose,
    ops_smart_offset,
    ops_smart_trail,
    ops_timing,
    ops_trail_edit,
    ops_tween,
    ui,
)

# ops_pose adds its slider to curve_engine, so it comes after it; the UI comes last.
_modules = (
    ops_tween,
    ops_smart_offset,
    curve_engine,
    ops_pose,
    ops_timing,
    ops_smart_trail,
    ops_trail_edit,
    ops_ghost,
    ops_playblast,
    ui,
)


def register():
    for module in _modules:
        module.register()


def unregister():
    for module in reversed(_modules):
        module.unregister()
