"""Headless regression checks for Tweenkis.

Run against the WORKING TREE (factory-startup avoids loading any installed copy):

    /Applications/Blender.app/Contents/MacOS/Blender \\
        --background --factory-startup \\
        --python tests/verify_headless.py

Tested on Blender 5.0 and 5.1. The pass/fail summary prints at the end.
"""
import sys, os, traceback
import bpy
from mathutils import Vector, Matrix

# This file lives at <repo>/tests/, so the add-on package dir is the repo itself;
# put its parent on sys.path so `import Tweenkis` resolves to the working tree.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

RESULTS = []
def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(f"[{'PASS' if cond else 'FAIL'}] {name}  {detail}")

def mat_close(a, b, tol=1e-3):
    return max(abs(a[i][j]-b[i][j]) for i in range(4) for j in range(4)) < tol

# ── Register addon ──────────────────────────────────────────────────────────
try:
    import Tweenkis
    Tweenkis.register()
    check("addon registers", True, f"v{Tweenkis.bl_info['version']}")
except Exception as e:
    check("addon registers", False, str(e)); traceback.print_exc();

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
            eb.parent = arm_data.edit_bones[names[i-1]]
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
    tgt.location = (2.0, 0.0, 1.0); tgt.keyframe_insert("location", frame=1)
    tgt.location = (0.0, 2.0, 3.0); tgt.keyframe_insert("location", frame=20)
    return arm, tgt

# ── TEST 1: IK-aware bone ghosts (bug #2) ─────────────────────────────────────
try:
    reset()
    arm, tgt = build_ik_rig()
    sc = bpy.context.scene
    sc.frame_set(10)

    from Tweenkis.ops_ghost import GhostManager
    # capture the ground-truth solved pose at a target frame
    target_frame = 14
    sc.frame_set(target_frame)
    dg = bpy.context.evaluated_depsgraph_get()
    truth = {pb.name: arm.evaluated_get(dg).pose.bones[pb.name].matrix.copy()
             for pb in arm.pose.bones}
    sc.frame_set(10)

    ghost = GhostManager.create_bone_ghost(arm, target_frame, (1.0, 0.2, 0.2), 0.5)
    check("bone ghost created", ghost is not None)

    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    gh_eval = ghost.evaluated_get(dg)
    # The IK-solved chain bends; b2's solved matrix is NOT identity-FK.
    # Verify the ghost reproduces the solved matrices (within tolerance).
    worst = 0.0
    for n, m_truth in truth.items():
        m_ghost = gh_eval.pose.bones[n].matrix
        d = max(abs(m_ghost[i][j]-m_truth[i][j]) for i in range(4) for j in range(4))
        worst = max(worst, d)
        print(f"      bone {n}: diff={d:.5f}")
    check("ghost matches IK-solved pose", worst < 5e-3, f"max matrix diff={worst:.5f}")

    # sanity: the solve actually moved things (else the test is vacuous)
    moved = (truth["b2"].translation - Vector((0,0,3))).length
    check("IK solve is non-trivial", moved > 0.1, f"b2 tip displacement={moved:.3f}")
    check("frame restored after ghost", sc.frame_current == 10, f"frame={sc.frame_current}")
except Exception as e:
    check("IK ghost test", False, str(e)); traceback.print_exc()

# ── TEST 2: mesh-ghost decimation from POSE mode (bug #3) ─────────────────────
try:
    reset()
    arm, tgt = build_ik_rig()
    # high-poly mesh (>5000 verts) skinned to the armature
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=90, y_subdivisions=90)
    mesh = bpy.context.active_object
    check("mesh is high-poly", len(mesh.data.vertices) > 5000, f"verts={len(mesh.data.vertices)}")
    am = mesh.modifiers.new("Armature", 'ARMATURE'); am.object = arm
    # go into POSE mode (this is the context that broke modifier_apply before)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='POSE')
    check("in POSE mode for mesh ghost", bpy.context.mode == 'POSE')

    from Tweenkis.ops_ghost import GhostManager
    g = GhostManager.create_mesh_ghost(mesh, 12, (0.2, 0.2, 1.0), 0.5)
    check("mesh ghost created from POSE mode", g is not None)
    has_dec = g is not None and any(m.type == 'DECIMATE' for m in g.modifiers)
    check("decimate modifier present (not applied)", has_dec)
except Exception as e:
    check("mesh ghost test", False, str(e)); traceback.print_exc()

# ── TEST 3: Time Offset 5.x layered-action fallback (bug #1) ───────────────────
try:
    reset()
    arm, tgt = build_ik_rig()
    sc = bpy.context.scene
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='POSE')
    # animate a pose bone directly so it has its own fcurves
    pb = arm.pose.bones["b0"]
    pb.rotation_mode = 'XYZ'
    pb.rotation_euler = (0.1, 0, 0); pb.keyframe_insert("rotation_euler", frame=1)
    pb.rotation_euler = (0.5, 0, 0); pb.keyframe_insert("rotation_euler", frame=20)
    bpy.ops.pose.select_all(action='SELECT')
    sc.frame_set(10)  # NO key here -> forces the old `action.fcurves` fallback branch
    res = bpy.ops.tweenkis.time_offset(offset_frames=3.0)
    check("time_offset runs on 5.x (no crash)", 'FINISHED' in res or 'CANCELLED' in res, str(res))
except Exception as e:
    # An AttributeError on action.fcurves is exactly bug #1 resurfacing
    check("time_offset runs on 5.x (no crash)", False, str(e)); traceback.print_exc()

# ── TEST 4: tween core + playblast state save/restore ─────────────────────────
try:
    reset()
    arm, tgt = build_ik_rig()
    sc = bpy.context.scene
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='POSE')
    pb = arm.pose.bones["b0"]; pb.rotation_mode = 'XYZ'
    pb.rotation_euler = (0.0, 0, 0); pb.keyframe_insert("rotation_euler", frame=1)
    pb.rotation_euler = (1.0, 0, 0); pb.keyframe_insert("rotation_euler", frame=20)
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
    check("tween/playblast test", False, str(e)); traceback.print_exc()

# ── TEST 5: apply_pose_data accepts a raw Euler (bug A) ───────────────────────
try:
    import mathutils
    from Tweenkis.ops_tween import apply_pose_data
    reset()
    arm, tgt = build_ik_rig()
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='POSE')
    pb = arm.pose.bones["b0"]; pb.rotation_mode = 'XYZ'
    pose = {"b0": {'location': pb.location.copy(),
                    'rotation': mathutils.Euler((0.3, 0.0, 0.0), 'XYZ'),  # raw Euler!
                    'scale': pb.scale.copy(), 'rotation_mode': 'XYZ'}}
    apply_pose_data(arm, pose)
    got = arm.pose.bones["b0"].rotation_euler.x
    check("apply_pose_data accepts Euler input", abs(got - 0.3) < 1e-4, f"euler.x={got:.4f}")
except Exception as e:
    check("apply_pose_data accepts Euler input", False, str(e)); traceback.print_exc()

# ── TEST 6: playblast configures FFMPEG via media_type, restores it (bug B) ────
try:
    reset()
    sc = bpy.context.scene
    ims = sc.render.image_settings
    mt_before = ims.media_type if hasattr(ims, 'media_type') else None
    try:
        bpy.ops.tweenkis.render_playblast()   # GL render fails headless; config path runs
    except Exception:
        pass
    mt_after = ims.media_type if hasattr(ims, 'media_type') else None
    check("playblast restores media_type", mt_before == mt_after, f"{mt_before} == {mt_after}")
except Exception as e:
    check("playblast media_type test", False, str(e)); traceback.print_exc()

# ── Summary ───────────────────────────────────────────────────────────────────
print("\n==== TWEENKIS VERIFY SUMMARY ====")
passed = sum(1 for _, ok, _ in RESULTS if ok)
for n, ok, d in RESULTS:
    print(f"  {'PASS' if ok else 'FAIL'}  {n}")
print(f"==== {passed}/{len(RESULTS)} passed ====")
