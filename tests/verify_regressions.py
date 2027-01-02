"""Regression checks: each one reproduces a bug that has since been fixed.

    /Applications/Blender.app/Contents/MacOS/Blender \\
        --background --factory-startup --python tests/verify_regressions.py

Every check drives the add-on through its public surface (operators and scene
properties), so it stays valid when the internals change. Exits non-zero on failure.
"""

import math
import os
import sys
import traceback

import bpy
from mathutils import Quaternion, Vector

sys.path.insert(
    0,
    os.environ.get("TWEENKIS_PARENT")
    or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
)

import Tweenkis  # noqa: E402

Tweenkis.register()

from Tweenkis import ops_smart_trail as trail  # noqa: E402
from Tweenkis import ops_trail_edit as tedit  # noqa: E402
from Tweenkis.ops_ghost import GhostManager  # noqa: E402
from Tweenkis.ops_pose import set_bone_selected  # noqa: E402
from Tweenkis.ops_tween import get_action_fcurves  # noqa: E402

RESULTS = []
TESTS = []
sc = bpy.context.scene


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), str(detail)))
    print(f"[{'PASS' if cond else 'FAIL'}] {name}  {detail}")


def case(fn):
    TESTS.append(fn)
    return fn


# ── Scene helpers ────────────────────────────────────────────────────────────


def reset():
    if bpy.context.object and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for coll in (
        bpy.data.objects,
        bpy.data.actions,
        bpy.data.armatures,
        bpy.data.meshes,
        bpy.data.curves,
        bpy.data.collections,
    ):
        for d in list(coll):
            coll.remove(d)
    sc.frame_start, sc.frame_end = 1, 60
    sc.tweenkis_key_scope = 'FRAME'
    sc.tweenkis_smart_offset_active = False
    sc.tweenkis_ghost_mesh = None
    sc.frame_set(1)
    bpy.ops.tweenkis.reset_curve_sliders()


def rig(name="Rig", bones=("a", "b"), mode='XYZ', parent=False):
    data = bpy.data.armatures.new(name)
    arm = bpy.data.objects.new(name, data)
    sc.collection.objects.link(arm)
    bpy.ops.object.select_all(action='DESELECT') if bpy.context.mode == 'OBJECT' else None
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    prev = None
    for i, n in enumerate(bones):
        eb = data.edit_bones.new(n)
        eb.head, eb.tail = (i, 0, 0), (i, 0, 1)
        if parent and prev:
            eb.parent = prev
        prev = eb
    bpy.ops.object.mode_set(mode='POSE')
    for pb in arm.pose.bones:
        pb.rotation_mode = mode
    return arm


def select(arm, *names):
    for pb in arm.pose.bones:
        set_bone_selected(arm, pb.name, pb.name in names)
    arm.data.bones.active = arm.data.bones[names[0]]


def key(arm, bone, prop, frames, index=-1):
    pb = arm.pose.bones[bone]
    for f, v in frames.items():
        if index >= 0:
            getattr(pb, prop)[index] = v
        else:
            setattr(pb, prop, v)
        pb.keyframe_insert(prop, index=index, frame=f)


def fcs(arm, bone):
    tag = f'pose.bones["{bone}"].'
    return {
        (fc.data_path.rsplit('.', 1)[1], fc.array_index): fc
        for fc in get_action_fcurves(arm.animation_data.action, arm.animation_data)
        if fc.data_path.startswith(tag)
    }


def val(arm, bone, prop, index, frame):
    return fcs(arm, bone)[(prop, index)].evaluate(frame)


def frames_of(fc):
    return [round(k.co[0], 2) for k in fc.keyframe_points]


def near(a, b, tol=1e-3):
    return abs(a - b) < tol


# ── Tween ────────────────────────────────────────────────────────────────────


@case
def bone_name_containing_a_channel_name():
    arm = rig(bones=("location_scale_ctrl",))
    key(arm, "location_scale_ctrl", "rotation_euler", {1: (0, 0, 0), 20: (1, 0, 0)})
    select(arm, "location_scale_ctrl")
    sc.frame_set(10)
    bpy.ops.tweenkis.apply_tween(factor=50)
    props = {p for p, _ in fcs(arm, "location_scale_ctrl")}
    check("bone named 'location…' keys only its animated channels", props == {"rotation_euler"}, props)


@case
def tween_only_keys_existing_axes():
    arm = rig()
    key(arm, "a", "location", {1: 0.0, 20: 4.0}, index=0)
    select(arm, "a")
    sc.frame_set(10)
    bpy.ops.tweenkis.apply_tween(factor=50)
    check(
        "tween does not create curves for un-animated axes",
        set(fcs(arm, "a")) == {("location", 0)},
        set(fcs(arm, "a")),
    )
    check("…and still keys the animated one", near(val(arm, "a", "location", 0, 10), 2.0))


@case
def tween_subframe_neighbour():
    arm = rig()
    key(arm, "a", "location", {1: (0, 0, 0), 10.6: (3, 0, 0), 30: (9, 0, 0)})
    select(arm, "a")
    sc.frame_set(10)
    bpy.ops.tweenkis.apply_tween(factor=100)
    got = val(arm, "a", "location", 0, 10)
    check("tween sees a neighbour key on a subframe", near(got, 3.0), got)


@case
def tween_euler_keeps_full_turns():
    arm = rig()
    key(arm, "a", "rotation_euler", {1: (0, 0, 0), 20: (0, 0, math.radians(360))})
    select(arm, "a")
    sc.frame_set(10)
    bpy.ops.tweenkis.apply_tween(factor=50)
    got = math.degrees(val(arm, "a", "rotation_euler", 2, 10))
    check("50% of a 360° Euler spin is 180°", near(got, 180, 0.1), got)
    sc.tweenkis_preview_factor = 25
    got = math.degrees(val(arm, "a", "rotation_euler", 2, 10))
    check("Tween slider keeps full turns too", near(got, 90, 0.1), got)


@case
def push_pull_euler_keeps_full_turns():
    arm = rig()
    key(
        arm,
        "a",
        "rotation_euler",
        {1: (0, 0, 0), 10: (0, 0, math.radians(300)), 20: (0, 0, math.radians(400))},
    )
    select(arm, "a")
    sc.frame_set(10)
    sc.tweenkis_push_pull = 1.5
    bpy.ops.tweenkis.push_pull()
    got = math.degrees(val(arm, "a", "rotation_euler", 2, 10))
    check("push/pull exaggerates from the Euler midpoint", near(got, 200 + 100 * 1.5, 0.1), got)


@case
def tween_uses_each_bones_own_neighbours():
    arm = rig()
    key(arm, "a", "location", {1: (0, 0, 0), 20: (8, 0, 0)})
    key(arm, "b", "location", {1: (0, 0, 0), 9: (1, 0, 0), 20: (3, 0, 0)})
    select(arm, "a", "b")
    sc.frame_set(10)
    bpy.ops.tweenkis.apply_tween(factor=50)
    got = (val(arm, "a", "location", 0, 10), val(arm, "b", "location", 0, 10))
    check("bones with offset keys tween between their OWN keys", near(got[0], 4) and near(got[1], 2), got)


@case
def tween_keeps_other_unkeyed_poses():
    arm = rig()
    for b in ("a", "b"):
        key(arm, b, "location", {1: (0, 0, 0), 20: (4, 0, 0)})
    select(arm, "a")
    sc.frame_set(10)
    for label, run in (
        ("tween button", lambda: bpy.ops.tweenkis.apply_tween(factor=50)),
        ("tween slider", lambda: setattr(sc, "tweenkis_preview_factor", 30)),
        ("push/pull", lambda: bpy.ops.tweenkis.push_pull()),
    ):
        arm.pose.bones["b"].location = (7, 7, 7)
        run()
        bpy.context.view_layer.update()
        got = arm.pose.bones["b"].location.copy()
        check(
            f"{label} keeps unkeyed poses on other bones", (got - Vector((7, 7, 7))).length < 1e-5, tuple(got)
        )


@case
def multi_armature_pose_mode():
    (one,) = (rig("One", ("ctrl", "other")),)
    bpy.ops.object.mode_set(mode='OBJECT')
    two = rig("Two", ("ctrl", "other"))
    bpy.ops.object.mode_set(mode='OBJECT')
    for o in (one, two):
        o.select_set(True)
    bpy.context.view_layer.objects.active = one
    bpy.ops.object.mode_set(mode='POSE')
    for o in (one, two):
        for b in ("ctrl", "other"):
            key(o, b, "location", {1: (0, 0, 0), 20: (4, 0, 0)})
    select(two, "ctrl")
    select(one, "other")
    sc.frame_set(10)
    bpy.ops.tweenkis.apply_tween(factor=50)
    check(
        "bones selected on another rig don't leak onto the active one",
        10 not in frames_of(fcs(one, "ctrl")[("location", 0)]),
        frames_of(fcs(one, "ctrl")[("location", 0)]),
    )


@case
def tween_on_top_of_an_nla_strip():
    arm = rig()
    key(arm, "a", "location", {1: (5, 0, 0), 40: (5, 0, 0)})
    ad = arm.animation_data
    ad.nla_tracks.new().strips.new("base", 1, ad.action)
    ad.action = None
    key(arm, "a", "location", {1: (5, 0, 0), 20: (9, 0, 0)})
    ad.action_blend_type = 'ADD'
    for fc in fcs(arm, "a").values():  # raw additive keys: 0 -> 4 on top of 5
        if fc.array_index == 0:
            for k, v in zip(fc.keyframe_points, (0.0, 4.0)):
                k.co = (k.co[0], v)
            fc.update()
    select(arm, "a")
    sc.frame_set(10)
    bpy.ops.tweenkis.apply_tween(factor=50)
    sc.frame_set(10)
    got = arm.pose.bones["a"].location.x
    check("tween is right on an additive layer over an NLA strip", near(got, 7.0), got)


@case
def tools_inside_an_offset_nla_strip():
    arm = rig()
    key(arm, "a", "location", {1: (0, 0, 0), 20: (4, 0, 0)})
    ad = arm.animation_data
    track = ad.nla_tracks.new()
    strip = track.strips.new("shot", 31, ad.action)  # key frame 1 plays at scene frame 31
    ad.action = None
    track.select = strip.select = True
    ad.nla_tracks.active = track
    ad.use_tweak_mode = True
    select(arm, "a")
    sc.frame_set(40)  # = key frame 10
    bpy.ops.tweenkis.apply_tween(factor=50)
    f = fcs(arm, "a")[("location", 0)]
    check(
        "tween keys the right frame in NLA tweak mode",
        frames_of(f) == [1, 10, 20] and near(f.evaluate(10), 2.0),
        (frames_of(f), f.evaluate(10)),
    )
    sc.tweenkis_blend_factor = 1.0
    check("sliders find the key in NLA tweak mode", near(f.evaluate(10), 4.0), f.evaluate(10))
    ad.use_tweak_mode = False


# ── Smart Offset ─────────────────────────────────────────────────────────────


def _offset_rig(mode='XYZ'):
    arm = rig(mode=mode)
    key(arm, "a", "location", {f: (f / 10, 0, 0) for f in (1, 15, 20, 25, 40)})
    select(arm, "a")
    sc.tweenkis_offset_range = 10
    return arm


@case
def offset_applies_unkeyed_edit_first_click():
    arm = _offset_rig()
    sc.frame_set(20)
    sc.tweenkis_smart_offset_active = True
    arm.pose.bones["a"].location.y = 2.0
    bpy.ops.tweenkis.smart_offset()
    got = [round(val(arm, "a", "location", 1, f), 3) for f in (1, 15, 20, 25, 40)]
    check("Smart Offset ripples the edit on the first Apply", got == [0, 1, 2, 1, 0], got)


@case
def offset_ignores_baseline_from_another_frame():
    arm = _offset_rig()
    sc.frame_set(1)
    sc.tweenkis_smart_offset_active = True
    bpy.ops.tweenkis.smart_offset()
    sc.frame_set(25)
    try:
        bpy.ops.tweenkis.smart_offset()
    except RuntimeError:
        pass
    got = [round(val(arm, "a", "location", 0, f), 3) for f in (15, 20, 25, 40)]
    check("changing frame without posing changes nothing", got == [1.5, 2, 2.5, 4], got)


@case
def offset_with_autokeyed_edit():
    arm = _offset_rig()
    sc.frame_set(20)
    sc.tweenkis_smart_offset_active = True
    bpy.ops.tweenkis.smart_offset()
    arm.pose.bones["a"].location.y = 2.0
    arm.pose.bones["a"].keyframe_insert("location")  # what Auto Keying does
    bpy.ops.tweenkis.smart_offset()
    got = [round(val(arm, "a", "location", 1, f), 3) for f in (15, 20, 25)]
    check("an auto-keyed edit is not applied twice", got == [1, 2, 1], got)


@case
def offset_quaternion_multi_axis():
    arm = rig(mode='QUATERNION')
    q0 = Quaternion((1, 0, 0), 0.9)
    key(arm, "a", "rotation_quaternion", {1: q0, 20: q0, 40: q0})
    select(arm, "a")
    sc.frame_set(20)
    sc.tweenkis_offset_range = 10
    sc.tweenkis_smart_offset_active = True
    bpy.ops.tweenkis.smart_offset()
    want = Quaternion((0, 0, 1), 0.8) @ q0
    arm.pose.bones["a"].rotation_quaternion = want
    bpy.ops.tweenkis.smart_offset()
    sc.frame_set(20)
    got = arm.pose.bones["a"].rotation_quaternion
    check(
        "quaternion offset lands exactly on the posed rotation",
        abs(got.normalized().dot(want)) > 1 - 1e-5,
        math.degrees(got.rotation_difference(want).angle),
    )


@case
def offset_reaches_negative_frames():
    arm = rig()
    key(arm, "a", "location", {-5: (0, 0, 0), 0: (0, 0, 0), 5: (0, 0, 0)})
    select(arm, "a")
    sc.frame_start = -10
    sc.frame_set(0)
    sc.tweenkis_offset_range = 10
    sc.tweenkis_smart_offset_active = True
    bpy.ops.tweenkis.smart_offset()
    arm.pose.bones["a"].location.y = 2.0
    bpy.ops.tweenkis.smart_offset()
    got = [round(val(arm, "a", "location", 1, f), 3) for f in (-5, 0, 5)]
    check("Smart Offset works at frame 0 and below", got == [1, 2, 1], got)


@case
def offset_adds_no_keys_on_neighbours():
    arm = rig()
    key(arm, "a", "location", {1: (0, 0, 0), 20: (0, 0, 0), 40: (0, 0, 0)})
    key(arm, "b", "location", {1: (0, 0, 0), 23: (0, 0, 0), 40: (0, 0, 0)})
    select(arm, "a", "b")
    sc.frame_set(20)
    sc.tweenkis_offset_range = 10
    sc.tweenkis_smart_offset_active = True
    bpy.ops.tweenkis.smart_offset()
    arm.pose.bones["a"].location.y = 1.0
    bpy.ops.tweenkis.smart_offset()
    got = frames_of(fcs(arm, "a")[("location", 1)])
    check("Smart Offset adds no keys on neighbouring frames", got == [1, 20, 40], got)


# ── Curve sliders ────────────────────────────────────────────────────────────


@case
def sliders_do_not_stack_on_large_values():
    arm = rig()
    key(arm, "a", "location", {1: (0, 0, 0), 10: (812.3457, 0, 0), 20: (0, 0, 0)})
    select(arm, "a")
    sc.frame_set(10)
    for v in (0.1, 0.2, 0.3, 0.4, 0.5):
        sc.tweenkis_blend_factor = v
    got = val(arm, "a", "location", 0, 10)
    check("dragging Blend never stacks on cm-scale values", near(got, 812.3457 / 2, 0.01), got)


@case
def to_default_restarts_after_frame_change():
    arm = rig()
    key(arm, "a", "location", {1: (0, 0, 0), 10: (4, 0, 0), 20: (0, 0, 0)})
    select(arm, "a")
    sc.frame_set(10)
    sc.tweenkis_default_blend = 0.5
    sc.frame_set(12)
    sc.frame_set(10)
    sc.tweenkis_default_blend = 0.5
    got = val(arm, "a", "location", 0, 10)
    check("To Default takes a fresh baseline after a frame change", near(got, 1.0), got)


@case
def switching_sliders_does_not_reapply():
    arm = rig()
    key(arm, "a", "location", {1: (0, 0, 0), 10: (8, 0, 0), 20: (0, 0, 0)})
    select(arm, "a")
    sc.frame_set(10)
    sc.tweenkis_blend_factor = 0.5
    sc.tweenkis_scale_factor = 0.5
    check(
        "using a second slider neutralises the first",
        sc.tweenkis_blend_factor == 0.0,
        sc.tweenkis_blend_factor,
    )


@case
def sliders_reset_when_selection_changes():
    arm = rig()
    for b in ("a", "b"):
        key(arm, b, "location", {1: (0, 0, 0), 10: (8, 0, 0), 20: (0, 0, 0)})
    select(arm, "a")
    sc.frame_set(10)
    sc.tweenkis_blend_factor = 0.5
    select(arm, "b")
    bpy.context.view_layer.update()
    check(
        "sliders return to 0 when other bones are selected",
        sc.tweenkis_blend_factor == 0.0,
        sc.tweenkis_blend_factor,
    )


# ── Timing ───────────────────────────────────────────────────────────────────


@case
def nudge_never_jumps_over_a_key():
    arm = rig()
    key(arm, "a", "location", {1: (0, 0, 0), 10: (1, 0, 0), 12: (2, 0, 0), 30: (3, 0, 0)})
    select(arm, "a")
    sc.frame_set(10)
    bpy.ops.tweenkis.nudge_keys(delta=5)
    f = fcs(arm, "a")[("location", 0)]
    check("a multi-frame nudge can't hop over a key", frames_of(f) == [1, 10, 12, 30], frames_of(f))


@case
def remove_frames_never_crosses_the_playhead():
    arm = rig()
    key(arm, "a", "location", {1: (0, 0, 0), 10: (1, 0, 0), 12: (2, 0, 0), 30: (3, 0, 0)})
    select(arm, "a")
    sc.frame_set(10)
    bpy.ops.tweenkis.inbetween(delta=-5)
    f = fcs(arm, "a")[("location", 0)]
    check("removing several frames can't reorder keys", frames_of(f) == [1, 10, 12, 30], frames_of(f))


@case
def share_timing_preserves_motion():
    arm = rig()
    key(arm, "a", "location", {1: (0, 0, 0), 20: (5, 0, 0), 30: (0, 0, 0)})
    key(arm, "b", "location", {1: (0, 0, 0), 7: (0, 0, 0), 14: (0, 0, 0), 24: (0, 0, 0)})
    before = [val(arm, "a", "location", 0, f) for f in range(1, 31)]
    select(arm, "b", "a")
    bpy.ops.tweenkis.share_key_timing()
    dev = max(abs(x - val(arm, "a", "location", 0, f)) for f, x in zip(range(1, 31), before))
    check("Share Key Timing leaves the motion unchanged", dev < 1e-3, f"max deviation {dev:.4f}")


@case
def share_timing_keeps_stepped_keys():
    arm = rig()
    key(arm, "a", "location", {1: (0, 0, 0), 20: (5, 0, 0), 30: (0, 0, 0)})
    key(arm, "b", "location", {1: (0, 0, 0), 7: (0, 0, 0)})
    for fc in fcs(arm, "a").values():
        for k in fc.keyframe_points:
            k.interpolation = 'CONSTANT'
    select(arm, "b", "a")
    bpy.ops.tweenkis.share_key_timing()
    got = val(arm, "a", "location", 0, 15)
    check("Share Key Timing keeps stepped blocking stepped", near(got, 0.0), got)


@case
def tween_keeps_stepped_keys():
    arm = rig()
    key(arm, "a", "location", {1: (0, 0, 0), 20: (5, 0, 0), 30: (0, 0, 0)})
    for fc in fcs(arm, "a").values():
        for k in fc.keyframe_points:
            k.interpolation = 'CONSTANT'
    select(arm, "a")
    sc.frame_set(10)
    bpy.ops.tweenkis.apply_tween(factor=50)
    got = val(arm, "a", "location", 0, 15)
    check("tweening a stepped curve stays stepped", near(got, 2.5), got)


# ── Trails ───────────────────────────────────────────────────────────────────


@case
def removing_one_trail_keeps_similar_names():
    arm = rig(bones=("hand", "hand_ik"))
    for b in ("hand", "hand_ik"):
        key(arm, b, "location", {1: (0, 0, 0), 20: (4, 0, 0)})
    sc.frame_set(10)
    select(arm, "hand_ik")
    bpy.ops.tweenkis.smart_trail()
    select(arm, "hand")
    bpy.ops.tweenkis.smart_trail()
    bpy.ops.tweenkis.smart_trail()
    left = [b for _, _, b in trail.iter_trails()]
    check("removing the 'hand' trail keeps the 'hand_ik' trail", left == ["hand_ik"], left)


@case
def trail_with_very_long_names():
    long = "DEF-" + "x" * 50 + ".L"
    arm = rig("RIG-" + "y" * 40, bones=(long,))
    key(arm, long, "location", {1: (0, 0, 0), 20: (4, 0, 0)})
    sc.frame_set(10)
    select(arm, long)
    bpy.ops.tweenkis.smart_trail()
    n = len(bpy.data.objects)
    bpy.ops.tweenkis.refresh_trails()
    bpy.ops.tweenkis.refresh_trails()
    check(
        "refreshing trails with long names leaks no objects",
        len(bpy.data.objects) == n,
        f"{n} -> {len(bpy.data.objects)}",
    )


@case
def trail_draws_only_its_own_dots():
    arm = rig()
    key(arm, "a", "location", {1: (3, 0, 0), 20: (5, 2, 0)})
    sc.frame_set(10)
    select(arm, "a")
    bpy.ops.tweenkis.smart_trail()

    def drawn():
        dots = {d.name for line, _, _ in trail.iter_trails() for c in line.children for d in c.children}
        deps = bpy.context.evaluated_depsgraph_get()
        found = [i.is_instance for i in deps.object_instances if i.object.name in dots]
        return found.count(True), found.count(False)

    frames = len(trail.trail_frames(sc, 10, sc.tweenkis_trail_range))
    check("the dots' template spheres aren't drawn at the world origin", drawn() == (frames, 0), drawn())
    # A trail saved by an older version still has visible templates
    for line, _, _ in trail.iter_trails():
        for dot in line.children_recursive:
            dot.hide_set(False)
    bpy.ops.tweenkis.refresh_trails()
    check("…and refreshing an older trail hides them", drawn() == (frames, 0), drawn())


@case
def trail_survives_armature_rename():
    arm = rig()
    key(arm, "a", "location", {1: (0, 0, 0), 20: (4, 0, 0)})
    sc.frame_set(10)
    select(arm, "a")
    bpy.ops.tweenkis.smart_trail()
    arm.name = "Renamed"
    check("a trail still follows its rig after a rename", len(list(trail.iter_trails())) == 1)
    bpy.ops.tweenkis.smart_trail()
    check(
        "…and the button still toggles it off",
        not [o for o in bpy.data.objects if o.name.startswith("Trail_")],
    )


@case
def trail_sampling_keeps_other_rigs_unkeyed_pose():
    one = rig("One")
    key(one, "a", "location", {1: (0, 0, 0), 20: (4, 0, 0)})
    bpy.ops.object.mode_set(mode='OBJECT')
    two = rig("Two")
    key(two, "a", "rotation_euler", {1: (0, 0, 0), 20: (1, 0, 0)})
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.view_layer.objects.active = one
    bpy.ops.object.mode_set(mode='POSE')
    sc.frame_set(10)
    select(one, "a")
    two.pose.bones["a"].rotation_euler = (0, 0, 9.0)
    bpy.ops.tweenkis.smart_trail()
    bpy.context.view_layer.update()
    got = two.pose.bones["a"].rotation_euler
    check("trail sampling keeps unkeyed poses on other rigs", near(got.z, 9.0), tuple(got))
    one.pose.bones["a"].location = (1, 2, 3)
    one.pose.bones["b"].rotation_euler = (0, 0, 9.0)
    bpy.ops.tweenkis.refresh_trails()
    bpy.context.view_layer.update()
    check("…and multi-turn Euler values on this one", near(one.pose.bones["b"].rotation_euler.z, 9.0))


@case
def edit_trail_without_local_location():
    arm = rig(bones=("root", "ctrl"), parent=True)
    arm.data.bones["ctrl"].use_local_location = False
    bpy.ops.object.mode_set(mode='EDIT')
    arm.data.edit_bones["ctrl"].tail = (1.7, 0.4, 0.6)
    bpy.ops.object.mode_set(mode='POSE')
    key(arm, "root", "rotation_euler", {1: (0, 0, 0), 30: (0.4, 0, 1.2)})
    key(arm, "ctrl", "location", {1: (0, 0, 0), 10: (1, 0, 0), 20: (0, 1, 0)})
    select(arm, "ctrl")
    sc.frame_set(10)
    ed = tedit.TrailEditor()
    ed.setup(sc, arm, "ctrl")
    i = ed.frames.index(10)
    target = ed.display[i] + Vector((0.5, -0.3, 0.2))
    ed.begin_drag(i)
    ed.move_key_to(i, target)
    sc.frame_set(10)
    got = (arm.matrix_world @ arm.pose.bones["ctrl"].matrix).translation
    check("Edit Trail is exact with Local Location off", (got - target).length < 1e-3, (got - target).length)


@case
def edit_trail_key_on_one_axis_only():
    arm = rig()
    key(arm, "a", "location", {1: (0, 0, 0), 20: (4, 0, 0)})
    key(arm, "a", "location", {10: 2.0}, index=0)
    select(arm, "a")
    sc.frame_set(10)
    ed = tedit.TrailEditor()
    ed.setup(sc, arm, "a")
    i = ed.frames.index(10)
    target = ed.display[i] + Vector((0.5, 0.5, 0.5))
    ed.begin_drag(i)
    ed.move_key_to(i, target)
    sc.frame_set(10)
    got = (arm.matrix_world @ arm.pose.bones["a"].matrix).translation
    check(
        "dragging a key that exists on one axis still follows the cursor",
        (got - target).length < 1e-3,
        (got - target).length,
    )


@case
def helpers_show_in_the_current_scene():
    arm = rig()
    key(arm, "a", "location", {1: (0, 0, 0), 20: (4, 0, 0)})
    other = bpy.data.scenes.new("Other")
    for name in (trail.HELPER_COLLECTION, GhostManager.COLLECTION_NAME):
        other.collection.children.link(bpy.data.collections.new(name))
    sc.frame_set(10)
    select(arm, "a")
    bpy.ops.tweenkis.smart_trail()
    ok = trail.HELPER_COLLECTION in {c.name for c in sc.collection.children_recursive}
    GhostManager.ensure_ghost_collection()
    ok2 = GhostManager.COLLECTION_NAME in {c.name for c in sc.collection.children_recursive}
    bpy.data.scenes.remove(other)
    check("trail shows in the current scene of a multi-scene file", ok)
    check("ghosts show in the current scene of a multi-scene file", ok2)


@case
def auto_refresh_survives_file_load():
    # Loading a file drops pending timers; the add-on must notice and re-arm.
    arm = rig()
    key(arm, "a", "location", {1: (0, 0, 0), 20: (4, 0, 0)})
    sc.frame_set(10)
    select(arm, "a")
    bpy.ops.tweenkis.smart_trail()
    sc.tweenkis_trail_auto_refresh = True

    def touch(v):
        k = fcs(arm, "a")[("location", 0)].keyframe_points[0]
        k.co = (k.co[0], v)
        bpy.context.view_layer.update()

    touch(0.1)
    if bpy.app.timers.is_registered(tedit._refresh_timer):
        bpy.app.timers.unregister(tedit._refresh_timer)
    touch(0.2)
    check(
        "trail auto-refresh re-arms after its timer is dropped",
        bpy.app.timers.is_registered(tedit._refresh_timer),
    )


# ── Ghosts ───────────────────────────────────────────────────────────────────


def _skinned(arm, name, how='MODIFIER'):
    me = bpy.data.meshes.new(name)
    me.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    ob = bpy.data.objects.new(name, me)
    sc.collection.objects.link(ob)
    if how == 'MODIFIER':
        ob.modifiers.new("Armature", 'ARMATURE').object = arm
    elif how == 'BONE':
        ob.parent, ob.parent_type, ob.parent_bone = arm, 'BONE', "a"
    return ob


def _ghost_verts():
    col = bpy.data.collections.get(GhostManager.COLLECTION_NAME)
    return [len(o.data.vertices) for o in col.objects] if col else []


@case
def ghosts_keep_unkeyed_pose():
    arm = rig()
    key(arm, "a", "location", {1: (0, 0, 0), 20: (4, 0, 0)})
    _skinned(arm, "Body")
    sc.frame_set(10)
    select(arm, "a")
    arm.pose.bones["a"].location = (1, 2, 3)
    sc.tweenkis_ghost_steps = 1
    bpy.ops.tweenkis.create_ghosts()
    bpy.context.view_layer.update()
    got = arm.pose.bones["a"].location
    check("creating ghosts keeps an unkeyed pose", (got - Vector((1, 2, 3))).length < 1e-5, tuple(got))


@case
def ghosts_skip_hidden_meshes():
    arm = rig()
    key(arm, "a", "location", {1: (0, 0, 0), 20: (4, 0, 0)})
    _skinned(arm, "Body")
    _skinned(arm, "HiddenOutfit").hide_viewport = True
    _skinned(arm, "HiddenEye").hide_set(True)
    sc.frame_set(10)
    select(arm, "a")
    sc.tweenkis_ghost_steps = 1
    bpy.ops.tweenkis.create_ghosts()
    check("hidden meshes are not ghosted", _ghost_verts() == [3, 3], _ghost_verts())


@case
def ghosts_include_bone_parented_meshes():
    arm = rig()
    key(arm, "a", "location", {1: (0, 0, 0), 20: (4, 0, 0)})
    _skinned(arm, "Body")
    _skinned(arm, "Eye", 'BONE')
    sc.frame_set(10)
    select(arm, "a")
    sc.tweenkis_ghost_steps = 1
    bpy.ops.tweenkis.create_ghosts()
    check("meshes parented to bones (eyes, props) are ghosted", _ghost_verts() == [6, 6], _ghost_verts())


# ── Registration ─────────────────────────────────────────────────────────────


@case
def register_cycle_is_clean():
    import contextlib
    import io

    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        Tweenkis.unregister()
        left = [p for p in dir(bpy.types.Scene) if p.startswith("tweenkis")]
        ops = dir(bpy.ops.tweenkis)
        Tweenkis.register()
        Tweenkis.unregister()
        Tweenkis.register()
    check("unregister leaves no properties or operators", not left and not ops, (left, ops))
    check("register/unregister cycle prints no errors", "rror" not in out.getvalue(), out.getvalue()[:200])


for t in TESTS:
    try:
        reset()
        t()
    except Exception as e:
        traceback.print_exc()
        check(t.__name__, False, f"raised {type(e).__name__}: {e}")

passed = sum(ok for _, ok, _ in RESULTS)
print("\n==== TWEENKIS REGRESSIONS ====")
for n, ok, d in RESULTS:
    if not ok:
        print(f"  FAIL  {n}  [{d}]")
print(f"==== {passed}/{len(RESULTS)} passed ====")
if passed != len(RESULTS):
    sys.exit(1)
