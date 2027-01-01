"""Headless feature checks (curve sliders, pose + timing
tools, Smart Trail buckets/refresh, Edit Trail math, ghost mesh picker).

    /Applications/Blender.app/Contents/MacOS/Blender \\
        --background --factory-startup --python tests/verify_features.py
"""

import os
import sys
import traceback

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(f"[{'PASS' if cond else 'FAIL'}] {name}  {detail}")


def close(a, b, tol=1e-4):
    return abs(a - b) < tol


import Tweenkis  # noqa: E402

Tweenkis.register()
check("addon registers", hasattr(bpy.types.Scene, "tweenkis_key_scope"))

from Tweenkis import ops_smart_trail as trail  # noqa: E402
from Tweenkis.ops_pose import set_bone_selected  # noqa: E402
from Tweenkis.ops_trail_edit import TrailEditor, location_fcurves  # noqa: E402
from Tweenkis.ops_tween import get_action_fcurves  # noqa: E402

sc = bpy.context.scene


def reset():
    if bpy.context.object and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for coll in (bpy.data.actions, bpy.data.armatures, bpy.data.meshes, bpy.data.curves):
        for d in list(coll):
            coll.remove(d)
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)
    sc.frame_start, sc.frame_end = 1, 40
    sc.tweenkis_key_scope = 'FRAME'


def build_rig():
    """root (rotating) -> ctrl.L / ctrl.R (location animated) + standalone tb."""
    data = bpy.data.armatures.new("Rig")
    arm = bpy.data.objects.new("Rig", data)
    sc.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    root = data.edit_bones.new("root")
    root.head = (0, 0, 0)
    root.tail = (0, 0, 1)
    for name, x in (("ctrl.L", 1.0), ("ctrl.R", -1.0)):
        b = data.edit_bones.new(name)
        b.head = (x, 0, 0)
        b.tail = (x, 0, 0.5)
        b.parent = root
    tb = data.edit_bones.new("tb")
    tb.head = (0, 3, 0)
    tb.tail = (0, 3, 1)
    bpy.ops.object.mode_set(mode='POSE')
    P = arm.pose.bones
    for pb in P:
        pb.rotation_mode = 'XYZ'
    # root spins around Z so the Jacobian of its children changes per frame
    for f, z in ((1, 0.0), (20, 1.2), (40, 2.0)):
        P["root"].rotation_euler = (0, 0, z)
        P["root"].keyframe_insert("rotation_euler", frame=f)
    for f, loc in ((1, (0, 0, 0)), (10, (0.5, 0.3, 0.2)), (20, (0.0, 0.8, 0.0)), (30, (0.4, 0.0, 0.1))):
        P["ctrl.L"].location = loc
        P["ctrl.L"].keyframe_insert("location", frame=f)
        P["ctrl.L"].rotation_euler = (0, f * 0.01, 0)
        P["ctrl.L"].keyframe_insert("rotation_euler", frame=f)
        P["ctrl.R"].location = (-loc[0], loc[1], loc[2])
        P["ctrl.R"].keyframe_insert("location", frame=f)
    for f, x in ((1, 0.0), (10, 5.0), (20, 0.0), (30, 2.0)):
        P["tb"].location = (x, 0, 0)
        P["tb"].keyframe_insert("location", frame=f)
    return arm


def select_only(arm, names, active=None):
    for pb in arm.pose.bones:
        set_bone_selected(arm, pb.name, pb.name in names)
    if active:
        arm.data.bones.active = arm.data.bones[active]


def fc_of(arm, bone, prop="location", index=0):
    path = f'pose.bones["{bone}"].{prop}'
    for fc in get_action_fcurves(arm.animation_data.action, arm.animation_data):
        if fc.data_path == path and fc.array_index == index:
            return fc
    return None


def key_val(fc, frame):
    for k in fc.keyframe_points:
        if abs(k.co[0] - frame) < 0.5:
            return k.co[1]
    return None


def key_frames(fc):
    return [round(k.co[0], 3) for k in fc.keyframe_points]


def world_head(arm, bone, frame):
    sc.frame_set(frame)
    return (arm.matrix_world @ arm.pose.bones[bone].matrix).translation.copy()


# ── Curve sliders: FRAME scope ───────────────────────────────────────────────
try:
    reset()
    arm = build_rig()
    select_only(arm, {"tb"}, "tb")
    fx = fc_of(arm, "tb")
    sc.frame_set(10)
    sc.tweenkis_blend_factor = 1.0
    check("blend +1 -> right neighbor value", close(key_val(fx, 10), 0.0), f"{key_val(fx, 10)}")
    sc.tweenkis_blend_factor = -0.5
    check("blend is absolute (no stacking)", close(key_val(fx, 10), 2.5), f"{key_val(fx, 10)}")
    sc.tweenkis_blend_factor = 0.0
    check("blend 0 restores baseline", close(key_val(fx, 10), 5.0), f"{key_val(fx, 10)}")

    sc.tweenkis_scale_factor = -1.0
    check("scale -1 flattens onto neighbor line", close(key_val(fx, 10), 0.0))
    sc.tweenkis_scale_factor = 0.0
    sc.frame_set(20)  # key 0.0 between 10 (5.0) and 30 (2.0)
    sc.tweenkis_ease_factor = -1.0
    check(
        "ease -1 = ease-in curve value",
        close(key_val(fx, 20), 5.0 + (2.0 - 5.0) * 0.5**3),
        f"{key_val(fx, 20)}",
    )
    sc.tweenkis_ease_factor = 1.0
    check(
        "ease +1 = ease-out curve value",
        close(key_val(fx, 20), 5.0 + (2.0 - 5.0) * (1 - 0.5**3)),
        f"{key_val(fx, 20)}",
    )
    sc.tweenkis_ease_factor = 0.0
    check("ease 0 restores", close(key_val(fx, 20), 0.0))
    sc.frame_set(10)
    sc.tweenkis_smooth_factor = 1.0
    check("smooth 1 -> neighbor midpoint", close(key_val(fx, 10), 0.0))
    sc.tweenkis_smooth_factor = 0.0

    # external edit -> new baseline (we never stomp manual edits)
    for k in fx.keyframe_points:
        if abs(k.co[0] - 10) < 0.5:
            k.co[1] = 4.0
    sc.tweenkis_blend_factor = 0.5
    check("manual edit re-baselines session", close(key_val(fx, 10), 2.0), f"{key_val(fx, 10)}")

    # frame change zeroes sliders
    sc.frame_set(12)
    check("frame change zeroes sliders", sc.tweenkis_blend_factor == 0.0)
    check("zeroing does not change keys", close(key_val(fx, 10), 2.0))
except Exception as e:
    check("curve sliders FRAME", False, str(e))
    traceback.print_exc()

# ── Curve sliders: time offset + SELECTED scope ──────────────────────────────
try:
    reset()
    arm = build_rig()
    select_only(arm, {"tb"}, "tb")
    fx = fc_of(arm, "tb")
    sc.frame_set(10)
    expected = fx.evaluate(8.0)
    sc.tweenkis_time_shift = 2.0
    check(
        "time offset samples curve at f-shift",
        close(key_val(fx, 10), expected, 1e-3),
        f"{key_val(fx, 10):.4f} vs {expected:.4f}",
    )
    sc.tweenkis_time_shift = 0.0

    # select keys 10 and 20 -> anchors are 1 (0.0) and 30 (2.0)
    sc.tweenkis_key_scope = 'SELECTED'
    for k in fx.keyframe_points:
        k.select_control_point = round(k.co[0]) in (10, 20)
    sc.frame_set(25)
    sc.tweenkis_scale_factor = -1.0

    def lin(f):
        return 2.0 * (f - 1) / (30 - 1)

    check(
        "SELECTED scope: block flattens to anchor line",
        close(key_val(fx, 10), lin(10)) and close(key_val(fx, 20), lin(20)),
        f"{key_val(fx, 10):.3f},{key_val(fx, 20):.3f}",
    )
    check(
        "SELECTED scope: unselected keys untouched",
        close(key_val(fx, 1), 0.0) and close(key_val(fx, 30), 2.0),
    )
    sc.tweenkis_scale_factor = 0.0
except Exception as e:
    check("curve sliders SELECTED", False, str(e))
    traceback.print_exc()

# ── Pose tools ───────────────────────────────────────────────────────────────
try:
    reset()
    arm = build_rig()
    sc.frame_set(5)
    P = arm.pose.bones
    P["ctrl.L"].location = (0.3, 0.2, 0.1)
    P["ctrl.L"].rotation_euler = (0.1, 0.2, 0.3)
    select_only(arm, {"ctrl.L"}, "ctrl.L")
    check("copy_pose", 'FINISHED' in bpy.ops.tweenkis.copy_pose())
    check("paste flipped", 'FINISHED' in bpy.ops.tweenkis.paste_pose(flipped=True))
    r = P["ctrl.R"]
    check(
        "flipped location mirrors X",
        (r.location - Vector((-0.3, 0.2, 0.1))).length < 1e-5,
        f"{tuple(r.location)}",
    )
    check(
        "flipped euler mirrors Y/Z",
        (Vector(r.rotation_euler) - Vector((0.1, -0.2, -0.3))).length < 1e-5,
        f"{tuple(r.rotation_euler)}",
    )
    check("paste keys the result", key_val(fc_of(arm, "ctrl.R"), 5) is not None)

    select_only(arm, {"ctrl.L"}, "ctrl.L")
    bpy.ops.tweenkis.select_opposite(extend=False)
    from Tweenkis.ops_pose import is_bone_selected

    check(
        "select opposite",
        is_bone_selected(arm, "ctrl.R")
        and not is_bone_selected(arm, "ctrl.L")
        and arm.data.bones.active.name == "ctrl.R",
    )

    select_only(arm, {"tb"}, "tb")
    sc.frame_set(10)
    sc.tweenkis_default_blend = 1.0
    check("blend to default -> rest", P["tb"].location.length < 1e-6)
    check("blend to default keys it", close(key_val(fc_of(arm, "tb"), 10), 0.0))
    sc.tweenkis_default_blend = 0.5
    check("blend to default is absolute", close(P["tb"].location.x, 2.5), f"{P['tb'].location.x}")
except Exception as e:
    check("pose tools", False, str(e))
    traceback.print_exc()

# ── Timing tools ─────────────────────────────────────────────────────────────
try:
    reset()
    arm = build_rig()
    select_only(arm, {"tb"}, "tb")
    fx = fc_of(arm, "tb")
    sc.frame_set(10)
    bpy.ops.tweenkis.nudge_keys(delta=1)
    check("nudge moves current-frame key", key_frames(fx) == [1, 11, 20, 30], str(key_frames(fx)))
    check("nudge follows with playhead", sc.frame_current == 11)
    sc.frame_set(20)
    for _ in range(10):
        bpy.ops.tweenkis.nudge_keys(delta=1)
    check("nudge blocked by next key", key_frames(fx) == [1, 11, 29, 30], str(key_frames(fx)))

    sc.frame_set(11)
    bpy.ops.tweenkis.inbetween(delta=1)
    check("add inbetween shifts later keys", key_frames(fx) == [1, 11, 30, 31], str(key_frames(fx)))
    bpy.ops.tweenkis.inbetween(delta=-1)
    check("remove inbetween", key_frames(fx) == [1, 11, 29, 30], str(key_frames(fx)))
    sc.frame_set(29)
    res = bpy.ops.tweenkis.inbetween(delta=-1)
    check("remove inbetween blocked on collision", 'CANCELLED' in res and key_frames(fx) == [1, 11, 29, 30])

    sc.frame_set(11)
    bpy.ops.tweenkis.select_keys_side(side='RIGHT')
    sel = [round(k.co[0]) for k in fx.keyframe_points if k.select_control_point]
    check("select keys right", sel == [29, 30] and sc.tweenkis_key_scope == 'SELECTED', str(sel))

    reset()
    arm = build_rig()
    # tb keys: 1,10,20,30 ; give root an extra key at 5 and share root timing -> tb
    P = arm.pose.bones
    sc.frame_set(5)
    P["root"].keyframe_insert("rotation_euler", frame=5)
    before = fc_of(arm, "tb").evaluate(5)
    select_only(arm, {"tb", "root"}, "root")
    bpy.ops.tweenkis.share_key_timing()
    fx = fc_of(arm, "tb")
    check("share key timing adds keys", 5 in key_frames(fx) and 40 in key_frames(fx), str(key_frames(fx)))
    check("share key timing preserves motion", close(key_val(fx, 5), before))
except Exception as e:
    check("timing tools", False, str(e))
    traceback.print_exc()

# ── Smart Trail: buckets, metadata, refresh, unkeyed pose safety ─────────────
try:
    reset()
    arm = build_rig()
    select_only(arm, {"ctrl.L"}, "ctrl.L")
    sc.frame_set(15)
    sc.tweenkis_trail_range = 20
    line = trail.build_trail(sc, arm, "ctrl.L")
    check("trail built", line is not None and line.get("tweenkis_bone") == "ctrl.L")
    key_cloud = bpy.data.objects.get(trail.trail_name_for(arm, "ctrl.L") + "_dots_key")
    check(
        "key dots = keys in window",
        key_cloud and len(key_cloud.data.vertices) == 4,
        f"{len(key_cloud.data.vertices) if key_cloud else None}",
    )
    total = sum(
        len(bpy.data.objects[trail.trail_name_for(arm, 'ctrl.L') + f'_dots_{b}'].data.vertices)
        for b in trail.BUCKETS
    )
    check("every frame has exactly one dot", total == len(trail.trail_frames(sc, 15, 20)), f"{total}")

    # unkeyed edit on another bone must survive trail sampling
    arm.pose.bones["tb"].location = (9, 9, 9)
    trail.refresh_all_trails(sc)
    check(
        "trail sampling keeps unkeyed pose edits",
        (arm.pose.bones["tb"].location - Vector((9, 9, 9))).length < 1e-6,
    )
    check("frame restored after sampling", sc.frame_current == 15)
except Exception as e:
    check("smart trail", False, str(e))
    traceback.print_exc()

# ── Edit Trail math (no UI) ──────────────────────────────────────────────────
try:
    reset()
    arm = build_rig()
    select_only(arm, {"ctrl.L"}, "ctrl.L")
    sc.frame_set(15)
    ed = TrailEditor()
    err = ed.setup(sc, arm, "ctrl.L")
    check("editor setup", err is None, str(err))
    i10 = ed.frames.index(10)
    target = ed.display[i10] + Vector((0.3, -0.2, 0.25))
    ed.begin_drag(i10)
    ed.move_key_to(i10, target)
    ed.drag_index = None
    got = world_head(arm, "ctrl.L", 10)
    check(
        "drag puts the key exactly under the cursor",
        (got - target).length < 1e-4,
        f"err={(got - target).length:.2e}",
    )
    i6 = ed.frames.index(6)
    real6 = world_head(arm, "ctrl.L", 6)
    check(
        "live trail prediction matches evaluation",
        (ed.display[i6] - real6).length < 1e-4,
        f"err={(ed.display[i6] - real6).length:.2e}",
    )

    # add a key on an in-between dot without changing motion
    before = world_head(arm, "ctrl.L", 14)
    ed.add_key_at(ed.frames.index(14))
    after = world_head(arm, "ctrl.L", 14)
    check("add key on trail keeps motion", (before - after).length < 1e-4)
    check("added key shows as key dot", ed.frames.index(14) in ed.key_indices)

    # retime the frame-20 key to 23 -> all channels move, trail stays exact
    j = ed.retime_key(ed.frames.index(20), 23)
    lf = location_fcurves(arm, "ctrl.L")
    rot = fc_of(arm, "ctrl.L", "rotation_euler", 1)
    check(
        "retime moves location + rotation keys",
        23 in key_frames(lf[0]) and 23 in key_frames(rot) and 20 not in key_frames(lf[0]),
        str(key_frames(lf[0])),
    )
    real22 = world_head(arm, "ctrl.L", 22)
    check("trail exact after retime", (ed.display[ed.frames.index(22)] - real22).length < 1e-4)
    j2 = ed.retime_key(j, 40)
    check("retime clamps before next key", ed.frames[j2] == 29, f"{ed.frames[j2]}")

    ed.restore()
    check(
        "cancel restores keys",
        key_frames(lf[0]) == [1, 10, 20, 30]
        and close(key_val(lf[0], 10), 0.5)
        and close(key_val(lf[1], 10), 0.3),
    )

    # FK-only bone is refused politely
    err = TrailEditor().setup(sc, arm, "root")
    check("rotation-only bone refused", err is not None and "location" in err)
except Exception as e:
    check("edit trail", False, str(e))
    traceback.print_exc()

# ── Ghost mesh picker ────────────────────────────────────────────────────────
try:
    reset()
    arm = build_rig()
    bpy.ops.object.mode_set(mode='OBJECT')
    meshes = []
    for n, subdiv in (("Body", 10), ("Hair", 3)):
        bpy.ops.mesh.primitive_grid_add(x_subdivisions=subdiv, y_subdivisions=subdiv)
        m = bpy.context.active_object
        m.name = n
        md = m.modifiers.new("Armature", 'ARMATURE')
        md.object = arm
        meshes.append(m)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='POSE')
    sc.frame_set(10)
    sc.tweenkis_ghost_steps, sc.tweenkis_ghost_step_size = 1, 1
    sc.tweenkis_ghost_mesh = meshes[0]
    bpy.ops.tweenkis.create_ghosts()
    from Tweenkis.ops_ghost import GhostManager

    g = list(bpy.data.collections[GhostManager.COLLECTION_NAME].objects)
    check(
        "ghost mesh picker limits to picked mesh",
        g and all(len(o.data.vertices) == len(meshes[0].data.vertices) for o in g),
        f"{[len(o.data.vertices) for o in g]} vs {len(meshes[0].data.vertices)}",
    )
except Exception as e:
    check("ghost mesh picker", False, str(e))
    traceback.print_exc()

try:
    Tweenkis.unregister()
    check("addon unregisters cleanly", not hasattr(bpy.types.Scene, "tweenkis_key_scope"))
except Exception as e:
    check("addon unregisters cleanly", False, str(e))

print("\n==== TWEENKIS FEATURES SUMMARY ====")
passed = sum(1 for _, ok, _ in RESULTS if ok)
for n, ok, d in RESULTS:
    print(f"  {'PASS' if ok else 'FAIL'}  {n}  {'' if ok else d}")
print(f"==== {passed}/{len(RESULTS)} passed ====")
if passed != len(RESULTS):
    sys.exit(1)
