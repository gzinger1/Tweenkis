"""
Tweenkis - Editable Smart Trail
Drag the yellow key dots of a bone's motion trail directly in the 3D Viewport.

How it works
------------
On start we sample the active bone over the trail window once, recording for
every frame its world-space head position P(f) and the Jacobian J(f) that maps
a change of ``pose_bone.location`` to a change of that head position (exact
while the parent chain is untouched, which it is: we only edit this bone's own
location keys). The trail shown while dragging is

    P'(f) = P(f) + J(f) · (loc'(f) − loc(f))

where loc'(f) is read straight from the edited F-Curves, so the trail never has
to be re-sampled during the edit.

Controls (shown in the header while active)
    LMB drag key dot ........ move the key in space
    LMB on a frame dot ...... add a location key there and drag it
    Alt + LMB drag key dot .. retime: slide the key along the trail in time
    Alt + any other drag .... passes through (Maya-style viewport navigation)
    Enter / Space ........... confirm
    Esc / RMB ............... cancel (restores every key)
    MMB / wheel / trackpad .. navigate as usual

Scope: bones whose location is animated (IK hand/foot controls, root, COG,
props). Rotation-only FK bones are reported and skipped.

This module also owns the debounced trail auto-refresh.
"""

import math
import time

import blf
import bpy
import gpu
import numpy as np
from bpy_extras import view3d_utils
from gpu_extras.batch import batch_for_shader
from mathutils import Vector

from . import core
from . import ops_smart_trail as trail

PICK_RADIUS = 14  # px
KEY_RADIUS = 6.0
DOT_RADIUS = 2.5
DEBOUNCE = 0.3  # seconds of quiet before trails are re-sampled

_state = {"editing": False, "refreshing": False, "dirty_at": 0.0, "abort": False}


# ─────────────────────────────────────────────────────────────────────────────
# F-Curve helpers
# ─────────────────────────────────────────────────────────────────────────────


def location_fcurves(armature_obj, bone_name, include_locked=False):
    """{axis: fcurve} for the bone's location channels that exist."""
    curves = core.bone_curves(armature_obj, [bone_name], include_locked).get(bone_name, {})
    return {i: fc for (prop, i), fc in curves.items() if prop == 'location'}


def _snapshot(fcurves):
    return {
        (fc.data_path, fc.array_index): [
            (
                tuple(k.co),
                tuple(k.handle_left),
                tuple(k.handle_right),
                k.handle_left_type,
                k.handle_right_type,
                k.interpolation,
                k.easing,
                k.type,
                k.select_control_point,
            )
            for k in fc.keyframe_points
        ]
        for fc in fcurves
    }


def _restore(fcurves, snap):
    for fc in fcurves:
        data = snap[(fc.data_path, fc.array_index)]
        kps = fc.keyframe_points
        if len(kps) != len(data):
            kps.clear()
            kps.add(len(data))
        for k, (co, left, right, left_type, right_type, interp, easing, ktype, select) in zip(kps, data):
            k.co = co
            k.handle_left_type, k.handle_right_type = left_type, right_type
            k.handle_left, k.handle_right = left, right
            k.interpolation, k.easing, k.type = interp, easing, ktype
            k.select_control_point = select
        fc.update()


def solve_delta_location(J, d_world, axes):
    """Least-squares location delta using only the given axes."""
    axes = sorted(axes)
    solution, *_ = np.linalg.lstsq(np.array(J)[:, axes], np.array(d_world), rcond=None)
    out = Vector((0.0, 0.0, 0.0))
    for a, v in zip(axes, solution):
        out[a] = float(v)
    return out


# ─────────────────────────────────────────────────────────────────────────────
# Editor
# ─────────────────────────────────────────────────────────────────────────────


class TrailEditor:
    """All trail-editing state and math, independent of the modal UI (testable headless)."""

    def setup(self, scene, armature_obj, bone_name):
        """Sample the trail + Jacobians. Returns an error string or None."""
        self.arm = armature_obj
        self.bone = bone_name
        pb = self.arm.pose.bones[self.bone]

        self.read_fcs = location_fcurves(self.arm, self.bone, include_locked=True)
        self.loc_fcs = location_fcurves(self.arm, self.bone)
        if not self.read_fcs:
            return "This bone has no location keys (FK/rotation-only). Edit Trail works on IK, root and prop controls."
        if pb.bone.use_connect:
            return "Connected bones can't move — edit the parent instead."
        self.axes = {a for a in self.loc_fcs if not pb.lock_location[a]}
        if not self.axes:
            return "All location axes (or their F-Curves) are locked on this bone."

        self.center, self.range = scene.frame_current, scene.tweenkis_trail_range
        self.frames = trail.trail_frames(scene, self.center, self.range)
        if len(self.frames) < 2:
            return "Not enough frames in the scene range."

        self.all_fcs = core.flat_curves(self.arm, [self.bone])
        self.snapshot = _snapshot(self.all_fcs)
        self.static_loc = Vector(pb.location)
        self.base_pos, self.jac = trail.sample_bone(
            scene, self.arm, self.bone, self.frames, with_jacobian=True
        )
        self.base_loc = [self.loc_at(f) for f in self.frames]
        self.display = list(self.base_pos)
        self.hover_index = None
        self.changed = False
        self.end_drag()
        self.refresh_keys()
        return None

    def loc_at(self, frame):
        v = Vector(self.static_loc)
        t = core.action_frame(self.arm, frame)
        for a, fc in self.read_fcs.items():
            v[a] = fc.evaluate(t)
        return v

    def key_at(self, fc, frame):
        return core.key_index_at(fc, core.action_frame(self.arm, frame))

    def refresh_keys(self):
        self.key_indices = [
            i
            for i, f in enumerate(self.frames)
            if any(self.key_at(fc, f) is not None for fc in self.loc_fcs.values())
        ]

    def recompute_display(self):
        self.display = [
            p + J @ (self.loc_at(f) - l0)
            for p, J, f, l0 in zip(self.base_pos, self.jac, self.frames, self.base_loc)
        ]

    # ── edits (callable from tests) ─────────────────────────────────────────
    def begin_drag(self, index, mode='MOVE'):
        self.drag_index = index
        self.drag_mode = mode
        self.drag_start_world = self.display[index].copy()
        self.drag_start_loc = self.loc_at(self.frames[index])

    def end_drag(self):
        self.drag_index = self.drag_mode = None

    def move_key_to(self, index, world_target):
        """Move the location key at self.frames[index] so the head lands on world_target."""
        if self.drag_index != index:
            self.begin_drag(index)
        # Keys may exist on some axes only; the head can't reach the target
        # unless every animated axis has one here.
        self.add_key_at(index)
        frame = self.frames[index]
        d_loc = solve_delta_location(self.jac[index], world_target - self.drag_start_world, self.axes)
        for a in self.axes:
            fc = self.loc_fcs[a]
            i = self.key_at(fc, frame)
            value = self.drag_start_loc[a] + d_loc[a]
            core.shift_keys(fc, [i], value - fc.keyframe_points[i].co[1], axis=1)
            fc.update()
        self.changed = True
        self.recompute_display()

    def add_key_at(self, index):
        """Insert location keys at this trail frame without changing the motion."""
        t = core.action_frame(self.arm, self.frames[index])
        added = [
            fc
            for fc in self.loc_fcs.values()
            if core.key_index_at(fc, t) is None and core.insert_on_curve(fc, [t])
        ]
        for fc in added:
            fc.update()
        if added:
            self.changed = True
            self.refresh_keys()

    def retime_key(self, index, new_frame):
        """Slide every channel's key at frames[index] to new_frame (between its neighbors)."""
        old = self.frames[index]
        moving = [fc for fc in self.all_fcs if self.key_at(fc, old) is not None]
        before, after = core.neighbour_frames(moving, core.action_frame(self.arm, old))
        # Stay at least one frame clear of the keys on either side.
        lo, hi = self.frames[0], self.frames[-1]
        if before is not None:
            lo = max(lo, math.floor(core.scene_frame(self.arm, before)) + 1)
        if after is not None:
            hi = min(hi, math.ceil(core.scene_frame(self.arm, after)) - 1)
        new_frame = int(max(lo, min(hi, new_frame)))
        if new_frame == old:
            return index
        delta = core.action_frame(self.arm, new_frame) - core.action_frame(self.arm, old)
        for fc in moving:
            core.shift_keys(fc, [self.key_at(fc, old)], delta, axis=0)
            fc.update()
        self.changed = True
        self.refresh_keys()
        self.recompute_display()
        return self.frames.index(new_frame)

    def restore(self):
        _restore(self.all_fcs, self.snapshot)
        self.refresh_keys()
        self.recompute_display()


# ─────────────────────────────────────────────────────────────────────────────
# Drawing and picking
# ─────────────────────────────────────────────────────────────────────────────


def ui_scale():
    """Pixel scale for overlay sizes (HiDPI / Retina + user UI scale)."""
    return bpy.context.preferences.system.ui_scale


def _circle_fan(center, radius, segments):
    ring = [
        (
            center.x + radius * math.cos(2 * math.pi * i / segments),
            center.y + radius * math.sin(2 * math.pi * i / segments),
        )
        for i in range(segments)
    ]
    return [tuple(center), *ring], [(0, i + 1, (i + 1) % segments + 1) for i in range(segments)]


def _draw_dots(centers, radius, color, segments=16):
    verts, tris = [], []
    for c in centers:
        v, t = _circle_fan(c, radius, segments)
        tris.extend(tuple(i + len(verts) for i in tri) for tri in t)
        verts.extend(v)
    if verts:
        shader = gpu.shader.from_builtin('UNIFORM_COLOR')
        shader.uniform_float("color", color)
        batch_for_shader(shader, 'TRIS', {"pos": verts}, indices=tris).draw(shader)


def _draw_path(points, width, color):
    shader = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
    shader.uniform_float("viewportSize", gpu.state.viewport_get()[2:])
    shader.uniform_float("lineWidth", width)
    shader.uniform_float("color", color)
    batch_for_shader(shader, 'LINE_STRIP', {"pos": [(*p, 0.0) for p in points]}).draw(shader)


def _draw_callback(ed):
    try:
        region, rv3d = bpy.context.region, bpy.context.region_data
        if rv3d is None:
            return
        k = ui_scale()
        pts = [view3d_utils.location_3d_to_region_2d(region, rv3d, p) for p in ed.display]
        gpu.state.blend_set('ALPHA')

        line = [p for p in pts if p is not None]
        if len(line) >= 2:
            _draw_path(line, 1.5 * k, (0.2, 0.8, 1.0, 0.9))

        keys = set(ed.key_indices)
        _draw_dots(
            [p for i, p in enumerate(pts) if p is not None and i not in keys],
            DOT_RADIUS * k,
            (0.85, 0.95, 1.0, 0.85),
            segments=8,
        )
        highlight = ed.drag_index if ed.drag_index is not None else ed.hover_index
        _draw_dots(
            [pts[i] for i in keys if pts[i] is not None and i != highlight],
            KEY_RADIUS * k,
            (1.0, 0.85, 0.1, 1.0),
        )
        if highlight is not None and pts[highlight] is not None:
            p = pts[highlight]
            color = (1.0, 0.45, 0.1, 1.0) if ed.drag_index is not None else (1.0, 1.0, 1.0, 1.0)
            _draw_dots([p], (KEY_RADIUS + 2) * k, color)
            blf.size(0, 13 * k)
            blf.color(0, 1, 1, 1, 1)
            blf.position(0, p.x + 10 * k, p.y + 8 * k, 0)
            blf.draw(0, f"{ed.frames[highlight]}")
    except Exception as e:
        print(f"Tweenkis trail draw: {e}")
    finally:
        gpu.state.blend_set('NONE')


# ─────────────────────────────────────────────────────────────────────────────
# Modal operator
# ─────────────────────────────────────────────────────────────────────────────

HEADER = (
    "Edit Trail — drag yellow keys · click a dot to add a key · "
    "Alt-drag: retime · Enter/Space: confirm · Esc/RMB: cancel"
)

_NAVIGATION = {
    'MIDDLEMOUSE',
    'WHEELUPMOUSE',
    'WHEELDOWNMOUSE',
    'TRACKPADPAN',
    'TRACKPADZOOM',
    'NDOF_MOTION',
    'LEFT_ARROW',
    'RIGHT_ARROW',
    'UP_ARROW',
    'DOWN_ARROW',
    'NUMPAD_PERIOD',
    *(f'NUMPAD_{i}' for i in range(10)),
}


class TWEENKIS_OT_EditTrail(bpy.types.Operator):
    """Edit the active bone's motion trail in the viewport: drag key dots to change the motion"""

    bl_idname = "tweenkis.edit_trail"
    bl_label = "Edit Trail"
    bl_options = {'REGISTER', 'UNDO', 'BLOCKING'}

    _handle = None

    @classmethod
    def poll(cls, context):
        return (
            core.pose_poll(context)
            and context.active_pose_bone is not None
            and context.area is not None
            and context.area.type == 'VIEW_3D'
            and not _state["editing"]
        )

    def invoke(self, context, _event):
        self.ed = TrailEditor()
        try:
            err = self.ed.setup(context.scene, context.active_object, context.active_pose_bone.name)
            if err:
                self.report({'WARNING'}, f"Tweenkis: {err}")
                return {'CANCELLED'}
            _state["editing"], _state["abort"] = True, False
            trail.set_trails_hidden(True)
            self._handle = bpy.types.SpaceView3D.draw_handler_add(
                _draw_callback, (self.ed,), 'WINDOW', 'POST_PIXEL'
            )
            context.area.header_text_set(HEADER)
            context.window_manager.modal_handler_add(self)
            context.area.tag_redraw()
            return {'RUNNING_MODAL'}
        except Exception as e:
            self._cleanup(context)
            self.report({'ERROR'}, f"Tweenkis Edit Trail: {e}")
            return {'CANCELLED'}

    @staticmethod
    def _viewport(context, event):
        """(region, rv3d, mouse) of the 3D view under the mouse; handles quad view."""
        for region in context.area.regions:
            x, y = event.mouse_x - region.x, event.mouse_y - region.y
            if region.type == 'WINDOW' and 0 <= x < region.width and 0 <= y < region.height:
                return region, region.data, Vector((x, y))
        return context.region, context.region_data, Vector((event.mouse_region_x, event.mouse_region_y))

    def _pick(self, view, limit=PICK_RADIUS):
        """(index, is_key) of the dot under the mouse. Keys have a slightly larger hit area."""
        region, rv3d, mouse = view
        k = ui_scale()
        keys = set(self.ed.key_indices)
        best, best_d = None, limit * k
        for i, p in enumerate(self.ed.display):
            s = view3d_utils.location_3d_to_region_2d(region, rv3d, p)
            if s is None:
                continue
            d = (s - mouse).length - (4 * k if i in keys else 0)
            if d < best_d:
                best, best_d = i, d
        return best, best in keys

    def modal(self, context, event):
        try:
            if _state["abort"] or context.area is None:
                return self.finish(context, cancel=True)
            context.area.tag_redraw()
            ed = self.ed
            press = event.value == 'PRESS'

            if event.type in _NAVIGATION:
                return {'PASS_THROUGH'}
            if event.type == 'MOUSEMOVE':
                view = self._viewport(context, event)
                if ed.drag_mode == 'MOVE':
                    ed.move_key_to(
                        ed.drag_index, view3d_utils.region_2d_to_location_3d(*view, ed.drag_start_world)
                    )
                elif ed.drag_mode == 'RETIME':
                    i, _ = self._pick(view, limit=math.inf)
                    if i is not None:
                        ed.drag_index = ed.retime_key(ed.drag_index, ed.frames[i])
                else:
                    i, is_key = self._pick(view)
                    ed.hover_index = i if is_key else None
                return {'RUNNING_MODAL'}

            if event.type == 'LEFTMOUSE' and press:
                i, is_key = self._pick(self._viewport(context, event))
                if event.alt and not is_key:
                    return {'PASS_THROUGH'}  # Maya-style orbit
                if i is None:
                    return self.finish(context, cancel=False)  # click empty space = done
                if not is_key:
                    ed.add_key_at(i)
                ed.begin_drag(i, 'RETIME' if event.alt else 'MOVE')
            elif event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
                ed.end_drag()
            elif event.type == 'RIGHTMOUSE' and press and event.alt:
                return {'PASS_THROUGH'}  # Maya-style zoom
            elif event.type in {'ESC', 'RIGHTMOUSE'} and press:
                return self.finish(context, cancel=True)
            elif event.type in {'RET', 'NUMPAD_ENTER', 'SPACE'} and press:
                return self.finish(context, cancel=False)
            return {'RUNNING_MODAL'}
        except Exception as e:
            self.report({'ERROR'}, f"Tweenkis Edit Trail: {e}")
            return self.finish(context, cancel=True)

    def _cleanup(self, context):
        if self._handle:
            bpy.types.SpaceView3D.draw_handler_remove(self._handle, 'WINDOW')
            self._handle = None
        if context.area:
            context.area.header_text_set(None)
            context.area.tag_redraw()
        _state["editing"] = False
        trail.set_trails_hidden(False)

    def cancel(self, context):
        """Blender itself is ending the operator (file load, window closed)."""
        self._cleanup(context)

    def finish(self, context, cancel):
        if cancel and self.ed.changed:
            self.ed.restore()
        self._cleanup(context)
        try:
            if self.ed.changed and trail.find_trail(self.ed.arm, self.ed.bone):
                trail.build_trail(context.scene, self.ed.arm, self.ed.bone, self.ed.center, self.ed.range)
        except Exception as e:
            print(f"Tweenkis trail rebuild: {e}")
        self.report({'INFO'}, "Tweenkis: Trail edit cancelled" if cancel else "Tweenkis: Trail edit applied")
        return {'CANCELLED'} if cancel else {'FINISHED'}


# ─────────────────────────────────────────────────────────────────────────────
# Debounced auto-refresh of trails after animation edits
# ─────────────────────────────────────────────────────────────────────────────


def _any_modal_running():
    """Wait only for interactive edits (grab, box select …). Long-lived modals
    from other add-ons must not block refreshes forever."""
    return any(
        op.bl_idname.startswith(("TRANSFORM_OT", "GRAPH_OT", "ACTION_OT", "TWEENKIS_OT"))
        for win in bpy.context.window_manager.windows
        for op in getattr(win, "modal_operators", ())
    )


def _refresh_timer():
    try:
        wait = DEBOUNCE - (time.time() - _state["dirty_at"])
        if wait > 0:
            return wait
        if _state["editing"] or core.is_playing(bpy.context) or _any_modal_running():
            return 0.4
        _state["refreshing"] = True
        try:
            trail.refresh_all_trails(bpy.context.scene)
        finally:
            _state["refreshing"] = False
    except Exception as e:
        print(f"Tweenkis trail auto-refresh: {e}")
    return None


def request_refresh():
    """Re-sample the trails once things have been quiet for a moment."""
    _state["dirty_at"] = time.time()
    # Ask Blender rather than remembering: loading a file drops pending timers.
    if not bpy.app.timers.is_registered(_refresh_timer):
        bpy.app.timers.register(_refresh_timer, first_interval=DEBOUNCE)


@bpy.app.handlers.persistent
def _on_depsgraph_update(scene, depsgraph):
    if (
        _state["refreshing"]
        or _state["editing"]
        or scene != bpy.context.scene
        or not scene.tweenkis_trail_auto_refresh
        or next(trail.iter_trails(), None) is None
    ):
        return
    if any(isinstance(u.id, bpy.types.Action) for u in depsgraph.updates):
        request_refresh()


def register():
    _state.update(editing=False, refreshing=False, abort=False)
    bpy.utils.register_class(TWEENKIS_OT_EditTrail)
    bpy.app.handlers.depsgraph_update_post.append(_on_depsgraph_update)


def unregister():
    _state["abort"] = True  # a running Edit Trail cancels on its next event
    if _on_depsgraph_update in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_depsgraph_update)
    if bpy.app.timers.is_registered(_refresh_timer):
        bpy.app.timers.unregister(_refresh_timer)
    bpy.utils.unregister_class(TWEENKIS_OT_EditTrail)
