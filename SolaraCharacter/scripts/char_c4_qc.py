"""Stage C4 - quality control on the finished character file. Measures, it does not fix:
proportions, body symmetry, garment-through-body clipping per pose, skin stretch per pose, NLA transitions
(pose jumps at strip boundaries), materials/textures, actions. Writes ../out/qc_report.json and prints a summary."""
import bpy, sys, json, math, numpy as np
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
from mathutils import Vector
bpy.ops.wm.open_mainfile(filepath='../out/solara_character.blend')
SC = bpy.context.scene; O = bpy.data.objects; rig = O['RIG_Character']
R = {}

def ev(name, mask_off=False):
    ob = O[name]; saved = []
    if mask_off:
        for m in ob.modifiers:
            if m.type == 'MASK': saved.append((m, m.show_viewport)); m.show_viewport = False
    dg = bpy.context.evaluated_depsgraph_get(); e = ob.evaluated_get(dg); me = e.to_mesh()
    P = np.array([ob.matrix_world @ v.co for v in me.vertices]); F = [tuple(p.vertices) for p in me.polygons]
    E = np.array([tuple(ed.vertices) for ed in me.edges]); e.to_mesh_clear()
    for m, s in saved: m.show_viewport = s
    return P, F, E

# ---------------------------------------------------------------- proportions (rest stance, frame 1 of the neutral idle)
SC.frame_set(1)
B, BF, BE = ev('CH_Body', True)
hair = O['CH_Hair']
H = np.array([hair.matrix_world @ Vector(p.vector) for p in hair.data.attributes['position'].data])
top_head = float(B[:, 2].max()); top_hair = float(H[:, 2].max())
sole = min(float(ev(n)[0][:, 2].min()) for n in ('CH_Shoe_L_Sole', 'CH_Shoe_R_Sole'))
# menton: lowest midline point of the face front (the profile drops back from the chin to the throat below it)
chin = float(B[(np.abs(B[:, 0]) < 0.004) & (B[:, 1] < -0.12) & (B[:, 2] > 1.5)][:, 2].min())
ua = [rig.matrix_world @ rig.pose.bones['upperarm01.' + s].head for s in 'LR']
sh = B[np.abs(B[:, 2] - ua[0].z) < 0.01]
R['proportions'] = {
    'height_with_shoes_m': round(top_head - sole, 3), 'height_to_top_of_hair_m': round(top_hair - sole, 3),
    'head_height_chin_to_crown_m': round(top_head - chin, 3),
    'heads_tall': round((top_head - sole) / (top_head - chin), 2),
    'bideltoid_width_m': round(float(sh[:, 0].max() - sh[:, 0].min()), 3),
    'shoulder_joint_spacing_m': round((ua[0] - ua[1]).length, 3),
    'hip_joint_height_m': round(float((rig.matrix_world @ rig.pose.bones['upperleg01.L'].head).z - sole), 3)}

# ---------------------------------------------------------------- symmetry of the rest body mesh (undeformed data)
co = np.array([v.co for v in O['CH_Body'].data.vertices])
kd = KDTree(len(co))
for i, p in enumerate(co): kd.insert(p, i)
kd.balance()
err = np.array([kd.find((-p[0], p[1], p[2]))[2] for p in co])
R['symmetry'] = {'vertices': len(co), 'mirror_error_mean_mm': round(float(err.mean() * 1000), 3),
                 'mirror_error_max_mm': round(float(err.max() * 1000), 3), 'over_1mm': int((err > 0.001).sum())}

# ---------------------------------------------------------------- per-pose clipping + stretch
marks = {m.name: m.frame for m in SC.timeline_markers}
poses = {'Idle': marks.get('Idle', 1) + 60, 'Walk': marks['Walk'] + 20, 'Run': marks['Run'] + 26,
         'TurnLeft': marks['TurnLeft'] + 25, 'LookOverShoulder': marks['LookOverShoulder'] + 55,
         'HandGesture': marks['HandGesture'] + 45, 'Talk': marks['Talk'] + 40, 'Sit': marks['Sit'] + 45,
         'StandUp': marks['StandUp'] + 25, 'Wave': marks['Wave'] + 30, 'Turntable_back': marks['Showcase_Turntable'] + 120}
garments = ['CH_TankTop', 'CH_Jeans']
rest_len = {}
SC.frame_set(1)
for g in ['CH_Body'] + garments:
    P, F, E = ev(g, g == 'CH_Body'); rest_len[g] = np.linalg.norm(P[E[:, 0]] - P[E[:, 1]], axis=1)
clip = {}
for pose, f in poses.items():
    SC.frame_set(int(f))
    B, BF, BE = ev('CH_Body', True)
    bvh = BVHTree.FromPolygons([Vector(p) for p in B], BF)
    row = {'frame': int(f)}
    for g in garments:
        P, F, E = ev(g)
        n = len(rest_len[g]); P2 = P  # evaluated garment includes solidify: test every shell vertex
        inside = 0; deep = 0
        for p in P2:
            loc, nrm, _, d = bvh.find_nearest(Vector(p))
            if loc is None or d > 0.05: continue
            s = (Vector(p) - loc).dot(nrm)
            if s < -0.002: inside += 1
            if s < -0.008: deep += 1
        row[g] = {'verts': len(P2), 'inside_2mm': inside, 'inside_8mm': deep, 'pct_inside': round(100 * inside / len(P2), 2)}
        if len(E) == n:
            L = np.linalg.norm(P[E[:, 0]] - P[E[:, 1]], axis=1); r = L / np.maximum(rest_len[g], 1e-6)
            row[g]['edge_stretch_max'] = round(float(r.max()), 2); row[g]['edges_over_1.5x'] = int((r > 1.5).sum())
    L = np.linalg.norm(B[BE[:, 0]] - B[BE[:, 1]], axis=1); r = L / np.maximum(rest_len['CH_Body'], 1e-6)
    row['CH_Body'] = {'edge_stretch_max': round(float(r.max()), 2), 'edge_squash_min': round(float(r.min()), 2),
                      'edges_over_1.4x': int((r > 1.4).sum()), 'edges_under_0.6x': int((r < 0.6).sum())}
    clip[pose] = row
    print(pose, f, {k: (v['inside_2mm'] if isinstance(v, dict) and 'inside_2mm' in v else '') for k, v in row.items()},
          row['CH_Body'])
R['poses'] = clip

# ---------------------------------------------------------------- NLA transitions: pose jump across each strip boundary
def pose_q():
    return {b.name: b.matrix.to_quaternion() for b in rig.pose.bones if rig.data.bones[b.name].use_deform}
strips = sorted([s for t in rig.animation_data.nla_tracks if t.name.startswith('DemoReel') for s in t.strips], key=lambda s: s.frame_start)
jumps = []
for a, b in zip(strips, strips[1:]):
    # largest single-frame change of any deform bone inside the transition window vs. inside the clip itself
    ang = lambda p, q: min(math.degrees(p.rotation_difference(q).angle), 360 - math.degrees(p.rotation_difference(q).angle))
    def step(lo, hi):
        best = (None, 0.0); SC.frame_set(lo); prev = pose_q()
        for fr in range(lo + 1, hi + 1):
            SC.frame_set(fr); cur = pose_q()
            for n in cur:
                d = ang(prev[n], cur[n])
                if d > best[1]: best = (n, d)
            prev = cur
        return best
    fb = int(b.frame_start); fe = int(min(a.frame_end, b.frame_start + 12)) + 1
    worst = step(fb - 1, fe); typical = step(max(int(a.frame_start), fb - 30), fb - 2)
    jumps.append({'from': a.name, 'to': b.name, 'frame': fb, 'max_bone_step_in_transition_deg_per_frame': round(worst[1], 1), 'bone': worst[0],
                  'max_bone_step_before_transition_deg_per_frame': round(typical[1], 1)})
R['transitions'] = jumps

# ---------------------------------------------------------------- materials, textures, actions, hierarchy
mats = {}
for ob in O:
    if ob.type in ('MESH', 'CURVES') and not ob.name.startswith(('COL_', 'STUDIO', 'PROP', 'WGT_')):
        mats[ob.name] = [s.material.name if s.material else None for s in ob.material_slots]
R['materials'] = {'objects': mats, 'objects_without_material': [k for k, v in mats.items() if not v or None in v],
                  'images': {im.name: {'size': list(im.size), 'packed': bool(im.packed_file)} for im in bpy.data.images if im.users and im.size[0]}}
R['actions'] = {a.name: [round(a.frame_range[0]), round(a.frame_range[1])] for a in bpy.data.actions if a.name.startswith('CH_')}
R['collections'] = {c.name: len(c.objects) for c in bpy.data.collections}
R['modifiers_applied'] = 'none - every modifier is live (Armature, Cloth, Solidify, Mask, Surface Deform, Bevel)'
json.dump(R, open('../out/qc_report.json', 'w'), indent=1)
print(json.dumps({k: R[k] for k in ('proportions', 'symmetry')}, indent=1))
print('transitions', [(j['to'], j['max_bone_step_in_transition_deg_per_frame'], j['max_bone_step_before_transition_deg_per_frame'], j['bone']) for j in jumps])
print('no material', R['materials']['objects_without_material'])
