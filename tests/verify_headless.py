"""Headless regression checks for Tweenkis.

Run against the WORKING TREE (factory-startup avoids loading any installed copy):

    /Applications/Blender.app/Contents/MacOS/Blender \\
        --background --factory-startup \\
        --python tests/verify_headless.py

The pass/fail summary prints at the end.
"""

import os
import sys
import traceback

import bpy

# This file lives at <repo>/tests/, so the add-on package dir is the repo itself;
# put its parent on sys.path so `import Tweenkis` resolves to the working tree.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(f"[{'PASS' if cond else 'FAIL'}] {name}  {detail}")


def mat_close(a, b, tol=1e-3):
    return max(abs(a[i][j] - b[i][j]) for i in range(4) for j in range(4)) < tol


# ── Register addon ──────────────────────────────────────────────────────────
try:
    import Tweenkis

    Tweenkis.register()
    check("addon registers", True, f"v{Tweenkis.bl_info['version']}")
except Exception as e:
    check("addon registers", False, str(e))
    traceback.print_exc()


def reset():
    # Clear scene data WITHOUT read_factory_settings (which would unregister the
    # addon's operators). Removing the active pose-mode object drops us to OBJECT.
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for coll in (bpy.data.actions, bpy.data.armatures, bpy.data.meshes):
        for d in list(coll):
            coll.remove(d)


# ── Build a 3-bone IK chain driven by an animated target ──────────────────────
def build_ik_rig():
    arm_data = bpy.data.armatures.new("Arm")
    arm = bpy.data.objects.new("Arm", arm_data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    names = ["b0", "b1", "b2"]
    for i, n in enumerate(names):
        eb = arm_data.edit_bones.new(n)
        eb.head = (0, 0, float(i))
        eb.tail = (0, 0, float(i + 1))
        if i > 0:
            eb.parent = arm_data.edit_bones[names[i - 1]]
            eb.use_connect = True
    bpy.ops.object.mode_set(mode='POSE')

    # IK target empty, animated so the solved pose differs from FK identity
    tgt = bpy.data.objects.new("IKtgt", None)
    bpy.context.scene.collection.objects.link(tgt)
    con = arm.pose.bones["b2"].constraints.new('IK')
    con.target = tgt
    con.chain_count = 3

    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, 20
    tgt.location = (2.0, 0.0, 1.0)
    tgt.keyframe_insert("location", frame=1)
    tgt.location = (0.0, 2.0, 3.0)
    tgt.keyframe_insert("location", frame=20)
    return arm, tgt


# ── Onion skin — crash-safe bake from POSE mode ───────────
try:
    reset()
    arm, tgt = build_ik_rig()
    # high-poly mesh (>5000 verts) skinned to the armature
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=90, y_subdivisions=90)
    mesh = bpy.context.active_object
    check("mesh is high-poly", len(mesh.data.vertices) > 5000, f"verts={len(mesh.data.vertices)}")
    am = mesh.modifiers.new("Armature", 'ARMATURE')
    am.object = arm
    # enter POSE mode — the context that crashed mesh ghosts on 5.x before
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='POSE')
    check("in POSE mode for onion skin", bpy.context.mode == 'POSE')

    from Tweenkis.ops_ghost import GhostManager

    sc = bpy.context.scene
    sc.frame_set(10)
    # (frame, side, step, fade): two past + two future, one combined mesh per frame
    specs = [(6, -1, 2, 0.4), (8, -1, 1, 0.5), (12, 1, 1, 0.5), (14, 1, 2, 0.4)]
    created = GhostManager.create_onion_skin([mesh], specs)
    check("onion skin baked from POSE mode (no crash)", created == 4, f"created={created}")
    check("frame restored after onion skin", sc.frame_current == 10, f"frame={sc.frame_current}")

    coll = bpy.data.collections.get(GhostManager.COLLECTION_NAME)
    ghosts = list(coll.objects) if coll else []
    check("one ghost object per frame", len(ghosts) == 4, f"objects={len(ghosts)}")
    check("ghost meshes have geometry", ghosts and all(len(g.data.vertices) > 0 for g in ghosts))
    g12 = next((g for g in ghosts if g.name.endswith("f12")), None)
    check("ghost has transparent material", g12 is not None and len(g12.data.materials) > 0)
    # ghosts must NOT be the cluttered full-rig copy — they are plain meshes
    check("ghost is a mesh (not rig copy)", g12 is not None and g12.type == 'MESH')
except Exception as e:
    check("mesh onion skin test", False, str(e))
    traceback.print_exc()

# ── Time Offset 5.x layered-action fallback ───────────────────
try:
    reset()
    arm, tgt = build_ik_rig()
    sc = bpy.context.scene
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='POSE')
    # animate a pose bone directly so it has its own fcurves
    pb = arm.pose.bones["b0"]
    pb.rotation_mode = 'XYZ'
    pb.rotation_euler = (0.1, 0, 0)
    pb.keyframe_insert("rotation_euler", frame=1)
    pb.rotation_euler = (0.5, 0, 0)
    pb.keyframe_insert("rotation_euler", frame=20)
    bpy.ops.pose.select_all(action='SELECT')
    sc.frame_set(20)
    before = pb.rotation_euler.x
    sc.tweenkis_time_shift = 3.0
    bpy.context.view_layer.update()
    check(
        "time offset works on layered actions",
        pb.rotation_euler.x < before - 1e-3,
        f"{before} -> {pb.rotation_euler.x}",
    )
except Exception as e:
    check("time offset works on layered actions", False, str(e))
    traceback.print_exc()

# ── Tween core + playblast state save/restore ─────────────────────────
try:
    reset()
    arm, tgt = build_ik_rig()
    sc = bpy.context.scene
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='POSE')
    pb = arm.pose.bones["b0"]
    pb.rotation_mode = 'XYZ'
    pb.rotation_euler = (0.0, 0, 0)
    pb.keyframe_insert("rotation_euler", frame=1)
    pb.rotation_euler = (1.0, 0, 0)
    pb.keyframe_insert("rotation_euler", frame=20)
    bpy.ops.pose.select_all(action='SELECT')
    sc.frame_set(10)
    res = bpy.ops.tweenkis.apply_tween(factor=50.0)
    check("apply_tween runs", 'FINISHED' in res, str(res))

    # playblast: opengl render can't run headless (no GL ctx) but state must restore
    r = sc.render
    before = (r.image_settings.file_format, r.use_stamp, r.filepath, r.ffmpeg.format)
    try:
        bpy.ops.tweenkis.render_playblast()
    except Exception:
        pass  # GL failure expected headless; we only care that settings restore
    after = (r.image_settings.file_format, r.use_stamp, r.filepath, r.ffmpeg.format)
    check("playblast restores render settings", before == after, f"{before} == {after}")
except Exception as e:
    check("tween/playblast test", False, str(e))
    traceback.print_exc()

# ── Tweening Euler and axis-angle bones writes the right values ─
for mode, prop, end in (
    ('XYZ', 'rotation_euler', (0.6, 0.0, 0.0)),
    ('AXIS_ANGLE', 'rotation_axis_angle', (0.6, 1.0, 0.0, 0.0)),
):
    try:
        reset()
        arm, tgt = build_ik_rig()
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode='POSE')
        pb = arm.pose.bones["b0"]
        pb.rotation_mode = mode
        setattr(pb, prop, (0.0, *end[1:]))
        pb.keyframe_insert(prop, frame=1)
        setattr(pb, prop, end)
        pb.keyframe_insert(prop, frame=20)
        bpy.ops.pose.select_all(action='SELECT')
        bpy.context.scene.frame_set(10)
        bpy.ops.tweenkis.apply_tween(factor=50.0)
        got = getattr(pb, prop)[0]
        check(f"tween keys {mode} rotation", abs(got - 0.3) < 1e-4, f"{got:.4f}")
    except Exception as e:
        check(f"tween keys {mode} rotation", False, str(e))
        traceback.print_exc()

# ── Playblast configures FFMPEG via media_type, restores it ────
try:
    reset()
    sc = bpy.context.scene
    ims = sc.render.image_settings
    mt_before = ims.media_type if hasattr(ims, 'media_type') else None
    try:
        bpy.ops.tweenkis.render_playblast()  # GL render fails headless; config path runs
    except Exception:
        pass
    mt_after = ims.media_type if hasattr(ims, 'media_type') else None
    check("playblast restores media_type", mt_before == mt_after, f"{mt_before} == {mt_after}")
except Exception as e:
    check("playblast media_type test", False, str(e))
    traceback.print_exc()

# ── Summary ───────────────────────────────────────────────────────────────────
print("\n==== TWEENKIS VERIFY SUMMARY ====")
passed = sum(1 for _, ok, _ in RESULTS if ok)
for n, ok, _ in RESULTS:
    print(f"  {'PASS' if ok else 'FAIL'}  {n}")
print(f"==== {passed}/{len(RESULTS)} passed ====")
if passed != len(RESULTS):
    sys.exit(1)
