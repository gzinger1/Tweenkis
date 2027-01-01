"""Interactive checks: drives a real Blender window with simulated mouse and keys.
Covers what headless runs can't: Edit Trail, undo, auto-refresh and a real playblast.
Takes about 15 seconds; don't touch the window meanwhile. Exits non-zero on failure.

    /Applications/Blender.app/Contents/MacOS/Blender --factory-startup \\
        --enable-event-simulate -p 40 40 1500 950 --python tests/verify_interactive.py

Screenshots and the playblast go to $OUT, or a new temporary folder.
"""

import math
import os
import sys
import tempfile
import traceback

import bpy

OUT = os.environ.get("OUT") or tempfile.mkdtemp(prefix="tweenkis_")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
bpy.context.preferences.view.show_splash = False
import Tweenkis

Tweenkis.register()
from bpy_extras import view3d_utils
from Tweenkis import ops_smart_trail as trail
from Tweenkis import ops_trail_edit as te
from Tweenkis.ops_pose import set_bone_selected

R = []


def check(n, c, d=""):
    R.append(bool(c))
    print(f"GUI [{'PASS' if c else 'FAIL'}] {n}  {d}", flush=True)


def area():
    return next(a for a in bpy.context.window_manager.windows[0].screen.areas if a.type == 'VIEW_3D')


def reg(t='WINDOW'):
    return next(r for r in area().regions if r.type == t)


def ctx(t='WINDOW'):
    w = bpy.context.window_manager.windows[0]
    return bpy.context.temp_override(window=w, screen=w.screen, area=area(), region=reg(t))


def px(p):
    r = reg()
    s = view3d_utils.location_3d_to_region_2d(r, r.data, p)
    return int(r.x + s.x), int(r.y + s.y)


def ev(type, value, xy, **k):
    bpy.context.window_manager.windows[0].event_simulate(type=type, value=value, x=xy[0], y=xy[1], **k)


def shot(n):
    with ctx():
        bpy.ops.screen.screenshot(filepath=f"{OUT}/{n}.png")


def fc(i=0):
    return te.location_fcurves(arm, "hand")[i]


def keys(i=0):
    return [(round(k.co[0], 2), round(k.co[1], 3)) for k in fc(i).keyframe_points]


def world(f):
    return trail.sample_bone(sc, arm, "hand", [f])[0][0]


def main():
    global arm, sc
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    sc.frame_start, sc.frame_end = 1, 40
    d = bpy.data.armatures.new("Rig")
    arm = bpy.data.objects.new("Rig", d)
    sc.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    with ctx():
        bpy.ops.object.mode_set(mode='EDIT')
        for n, x in (("hand", 0), ("hand_ik", 2)):
            b = d.edit_bones.new(n)
            b.head = (x, 0, 0)
            b.tail = (x, 0, 0.6)
        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.mesh.primitive_monkey_add(size=1.2)
        m = bpy.context.object
        m.parent = arm
        m.parent_type = 'BONE'
        m.parent_bone = "hand"
        bpy.ops.object.select_all(action='DESELECT')
        bpy.context.view_layer.objects.active = arm
        arm.select_set(True)
        bpy.ops.object.mode_set(mode='POSE')
    P = arm.pose.bones
    for b in ("hand", "hand_ik"):
        for f, loc in ((1, (-2.5, 0, 0)), (12, (-0.8, 1.6, 0)), (24, (1.0, 0.2, 0)), (36, (2.6, 1.8, 0))):
            P[b].location = loc
            P[b].keyframe_insert("location", frame=f)
    for n in P.keys():
        set_bone_selected(arm, n, n == "hand")
    d.bones.active = d.bones["hand"]
    sc.frame_set(20)
    r3 = reg().data
    r3.view_perspective = 'ORTHO'
    r3.view_rotation = (math.sqrt(0.5), math.sqrt(0.5), 0, 0)
    r3.view_location = (0, 0, 1)
    r3.view_distance = 9
    area().spaces.active.show_region_ui = True
    bpy.ops.wm.save_as_mainfile(filepath=f"{OUT}/gui_test.blend")
    yield 0.5
    with ctx():
        bpy.ops.tweenkis.smart_trail()
    yield 0.5
    # ── drag a key with the real mouse
    with ctx():
        bpy.ops.ed.undo_push(message="before")
        res = bpy.ops.tweenkis.edit_trail('INVOKE_DEFAULT')
    check("Edit Trail starts", res == {'RUNNING_MODAL'}, res)
    yield 0.3
    k0 = keys(), keys(1)
    start = world(12)
    a = px(start)
    tgt = (a[0] + 70, a[1] - 90)
    ev('MOUSEMOVE', 'NOTHING', a)
    yield 0.1
    ev('LEFTMOUSE', 'PRESS', a)
    yield 0.1
    for i in range(1, 11):
        ev('MOUSEMOVE', 'NOTHING', (a[0] + 7 * i, a[1] - 9 * i))
        yield 0.03
    yield 0.2
    shot("edit_trail_drag")
    yield 0.2
    ev('LEFTMOUSE', 'RELEASE', tgt)
    yield 0.2
    got = px(world(12))
    check(
        "dragged key lands under the cursor",
        abs(got[0] - tgt[0]) <= 2 and abs(got[1] - tgt[1]) <= 2,
        (got, tgt),
    )
    # ── Alt+LMB on empty space must not end the edit
    empty = (reg().x + 60, reg().y + 60)
    ev('LEFTMOUSE', 'PRESS', empty, alt=True)
    yield 0.1
    ev('LEFTMOUSE', 'RELEASE', empty, alt=True)
    yield 0.2
    check("Alt+drag on empty space keeps editing", te._state["editing"])
    # ── click a dot adds a key
    p = px(world(18))
    ev('MOUSEMOVE', 'NOTHING', p)
    yield 0.1
    ev('LEFTMOUSE', 'PRESS', p)
    yield 0.1
    ev('LEFTMOUSE', 'RELEASE', p)
    yield 0.2
    check("clicking a dot adds a key", any(f == 18 for f, _ in keys()), keys())
    # ── retime
    p = px(world(24))
    q = px(world(28))
    ev('MOUSEMOVE', 'NOTHING', p, alt=True)
    yield 0.1
    ev('LEFTMOUSE', 'PRESS', p, alt=True)
    yield 0.1
    ev('MOUSEMOVE', 'NOTHING', q, alt=True)
    yield 0.1
    ev('LEFTMOUSE', 'RELEASE', q, alt=True)
    yield 0.2
    check(
        "Alt-drag retimes the key",
        24 not in [f for f, _ in keys()] and any(25 <= f <= 31 for f, _ in keys()),
        keys(),
    )
    ev('RET', 'PRESS', p)
    yield 0.1
    ev('RET', 'RELEASE', p)
    yield 0.4
    check("Enter confirms", not te._state["editing"])
    check("trail is visible again after the edit", not trail.find_trail(arm, "hand").hide_viewport)
    with ctx():
        bpy.ops.ed.undo()
    yield 0.4
    rebind()
    check("one undo reverts the whole edit", (keys(), keys(1)) == k0, keys())
    # ── Esc
    with ctx():
        bpy.ops.tweenkis.edit_trail('INVOKE_DEFAULT')
    yield 0.2
    a = px(world(12))
    ev('MOUSEMOVE', 'NOTHING', a)
    yield 0.1
    ev('LEFTMOUSE', 'PRESS', a)
    yield 0.1
    ev('MOUSEMOVE', 'NOTHING', (a[0] + 60, a[1] + 60))
    yield 0.1
    check("drag changed the key before Esc", (keys(), keys(1)) != k0)
    ev('ESC', 'PRESS', a)
    yield 0.1
    ev('ESC', 'RELEASE', a)
    yield 0.1
    ev('LEFTMOUSE', 'RELEASE', a)
    yield 0.3
    check("Esc restores every key", (keys(), keys(1)) == k0 and not te._state["editing"], keys())
    # ── invoked from the sidebar button
    with ctx('UI'):
        res = bpy.ops.tweenkis.edit_trail('INVOKE_REGION_WIN')
    yield 0.2
    a = px(world(12))
    ev('MOUSEMOVE', 'NOTHING', a)
    yield 0.2
    check("starting from the sidebar works", te._state["editing"])
    ev('ESC', 'PRESS', a)
    yield 0.1
    ev('ESC', 'RELEASE', a)
    yield 0.2
    # ── auto refresh
    line = trail.find_trail(arm, "hand")
    before = [tuple(p.co) for p in line.data.splines[0].points]
    k = fc(1).keyframe_points[1]
    k.co = (k.co[0], k.co[1] + 1)
    yield 1.2
    line = trail.find_trail(arm, "hand")
    check(
        "trail auto-refreshes after a key edit", [tuple(p.co) for p in line.data.splines[0].points] != before
    )
    # ── sliders reset on a real selection change / undo
    sc.frame_set(12)
    sc.tweenkis_blend_factor = 0.5
    yield 0.2
    with ctx():
        bpy.ops.pose.select_all(action='SELECT')
    yield 0.3
    check(
        "selecting other bones returns sliders to 0",
        sc.tweenkis_blend_factor == 0.0,
        sc.tweenkis_blend_factor,
    )
    with ctx():
        bpy.ops.pose.select_all(action='DESELECT')
    set_bone_selected(arm, "hand", True)
    yield 0.2
    # ── smart offset: apply, undo, apply again
    sc.frame_set(12)
    sc.tweenkis_offset_range = 20
    sc.tweenkis_smart_offset_active = True
    yield 0.2
    with ctx():
        arm.pose.bones["hand"].location.z = 1.0
        arm.pose.bones["hand"].keyframe_insert("location")
        bpy.ops.ed.undo_push(message="pose")
        bpy.ops.tweenkis.smart_offset()
        bpy.ops.ed.undo_push(message="offset")
        first = keys(2)
        bpy.ops.ed.undo()
    yield 0.2
    rebind()
    with ctx():
        mid = keys(2)
        bpy.ops.tweenkis.smart_offset()
    check("Smart Offset gives the same result after undo", keys(2) == first and mid != first, (mid, first))
    # ── ghosts + live opacity
    sc.frame_set(20)
    sc.tweenkis_ghost_steps, sc.tweenkis_ghost_step_size = 3, 4
    with ctx():
        bpy.ops.tweenkis.create_ghosts()
    sc.tweenkis_ghost_opacity = 0.8
    yield 0.6
    shot("ghosts_panel")
    yield 0.3
    g = bpy.data.collections["_Tweenkis_Ghosts"].objects
    check(
        "ghost opacity updates live",
        abs(max(o.color[3] for o in g) - 0.6) < 1e-4,
        [round(o.color[3], 2) for o in g],
    )
    # ── playblast for real: odd size, RGBA PNG settings must come back
    with ctx():
        bpy.ops.tweenkis.clear_ghosts()
    r = sc.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = 641, 361, 100
    im = r.image_settings
    im.file_format = 'PNG'
    im.color_mode = 'RGBA'
    im.color_depth = '16'
    r.use_stamp = False

    def state():
        return (
            im.file_format,
            im.color_mode,
            im.color_depth,
            r.resolution_x,
            r.resolution_y,
            r.resolution_percentage,
            r.filepath,
            r.use_stamp,
            r.ffmpeg.audio_codec,
            r.ffmpeg.codec,
        )

    s0 = state()
    sc.use_preview_range = True
    sc.frame_preview_start, sc.frame_preview_end = 5, 16
    with ctx():
        res = bpy.ops.tweenkis.render_playblast()
    check("playblast renders", res == {'FINISHED'}, res)
    check("playblast restores render settings", state() == s0, (s0, state()))
    check(
        "playblast file exists",
        any(f.endswith(".mp4") for f in os.listdir(OUT)),
        [f for f in os.listdir(OUT) if f.endswith("mp4")],
    )
    yield 0.3


def rebind():
    global arm, sc
    sc = bpy.context.scene
    arm = bpy.data.objects["Rig"]


gen = main()


def step():
    try:
        return next(gen)
    except StopIteration:
        pass
    except Exception:
        traceback.print_exc()
        R.append(False)
    print(f"GUI ==== {sum(R)}/{len(R)} ====", flush=True)
    os._exit(0 if all(R) else 1)


bpy.app.timers.register(step, first_interval=1.5)
