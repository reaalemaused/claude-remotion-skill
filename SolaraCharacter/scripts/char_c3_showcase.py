"""Stage C3 - showcase studio: curved cyclorama, cinematic three-point + rim lighting, named cameras (front, side,
back, three-quarter, face close-ups, necklace, watch, sneakers, back pockets, hair), a bench prop that appears for
the sit actions, Cycles render settings. Saves solara_character.blend (final)."""
import bpy, bmesh, sys, time, math, numpy as np
sys.path.insert(0, '.')
from cu import *
from mathutils import Vector
t0 = time.time()
bpy.ops.wm.open_mainfile(filepath='../out/char_c2.blend')
SC = bpy.context.scene
O = bpy.data.objects
rig = O[RIG]
SHOW = '06_SHOWCASE'
# ---------------------------------------------------------------- cyclorama
prof = [(y, 0.0) for y in np.linspace(-5, 1.6, 12)]
R = 1.4
for a in np.linspace(0, math.pi / 2, 14)[1:]:
    prof.append((1.6 + R * math.sin(a), R - R * math.cos(a)))
prof += [(1.6 + R, z) for z in np.linspace(R + 0.3, 5, 6)]
V, F = [], []
xs = np.linspace(-6, 6, 13)
for x in xs:
    for (y, z) in prof:
        V.append((x, y, z))
n = len(prof)
for i in range(len(xs) - 1):
    for j in range(n - 1):
        F.append([i * n + j, (i + 1) * n + j, (i + 1) * n + j + 1, i * n + j + 1])
cyc = new_mesh('STUDIO_Cyclorama', np.array(V), F, SHOW); shade_smooth(cyc)
m = bpy.data.materials.new('MAT_Studio_Backdrop')
nt = m.node_tree if m.node_tree else None
m.use_nodes = True; nt = m.node_tree
pbsdf = nt.nodes.get('Principled BSDF') or nt.nodes.new('ShaderNodeBsdfPrincipled')
pbsdf.inputs['Base Color'].default_value = (0.16, 0.165, 0.175, 1); pbsdf.inputs['Roughness'].default_value = 0.7
cyc.data.materials.append(m)
# ---------------------------------------------------------------- lights
def area(name, loc, target, energy, size, color=(1, 1, 1), shape='RECTANGLE', sy=None):
    L = bpy.data.lights.new(name, 'AREA'); L.energy = energy; L.color = color; L.shape = shape
    L.size = size; L.size_y = sy or size
    ob = bpy.data.objects.new(name, L); coll(SHOW).objects.link(ob)
    ob.location = loc; ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    return ob
area('LGT_Key', (-2.2, -2.6, 3.0), (0, 0, 1.3), 520, 1.6, (1.0, 0.95, 0.9))
area('LGT_Fill', (2.8, -2.4, 1.6), (0, 0, 1.1), 140, 2.5, (0.92, 0.95, 1.0))
area('LGT_Rim_L', (-1.8, 2.2, 2.4), (0, 0, 1.4), 380, 0.4, (0.85, 0.9, 1.0), 'RECTANGLE', 2.2)
area('LGT_Rim_R', (1.9, 2.0, 2.2), (0, 0, 1.3), 330, 0.4, (0.9, 0.93, 1.0), 'RECTANGLE', 2.2)
area('LGT_Top', (0, 0.3, 4.2), (0, 0, 1.2), 160, 1.2, (1, 1, 1))
SC.world = SC.world or bpy.data.worlds.new('World')
SC.world.use_nodes = True
SC.world.node_tree.nodes['Background'].inputs[0].default_value = (0.012, 0.013, 0.015, 1)
# ---------------------------------------------------------------- cameras
CAMS = {}
def cam(name, target, yaw, pitch, dist, lens, res=(1200, 1500)):
    c = bpy.data.cameras.new(name); c.lens = lens; c.sensor_width = 36
    c.dof.use_dof = lens >= 85; c.dof.aperture_fstop = 4.0 if lens < 120 else 5.6
    ob = bpy.data.objects.new(name, c); coll(SHOW).objects.link(ob)
    tg = Vector(target); y, p = math.radians(yaw), math.radians(pitch)
    d = Vector((math.sin(y) * math.cos(p), -math.cos(y) * math.cos(p), math.sin(p)))
    ob.location = tg + d * dist
    ob.rotation_euler = (tg - ob.location).to_track_quat('-Z', 'Y').to_euler()
    c.dof.focus_distance = dist
    ob['res'] = res
    CAMS[name] = ob
    return ob
# the studio is a turntable: every camera looks from the front and the character is turned by the
# CH_Showcase_Turntable action; 'turn' is the yaw (degrees, counter-clockwise from above) used for that shot
H = 0.97
for nm, tgt, yaw, pitch, dist, lens, res, turn in (
        ('CAM_Front', (0, 0, H), 0, 2, 4.7, 70, (1200, 1500), 0),
        ('CAM_Side', (0, 0, H), 0, 2, 4.7, 70, (1200, 1500), 90),
        ('CAM_Back', (0, 0, H), 0, 2, 4.7, 70, (1200, 1500), 180),
        ('CAM_ThreeQuarter', (0, 0, H), 0, 4, 4.7, 70, (1200, 1500), 325),
        ('CAM_Face_Front', (0, -0.06, 1.79), 0, 2, 1.25, 100, (1200, 1200), 0),
        ('CAM_Face_Profile', (0, -0.06, 1.79), 0, 2, 1.25, 100, (1200, 1200), 90),
        ('CAM_Hair', (0, -0.03, 1.86), 0, 28, 1.2, 100, (1200, 1200), 330),
        ('CAM_Necklace', (0, -0.12, 1.47), 0, 6, 0.85, 100, (1200, 1200), 352),
        ('CAM_Watch', (0.0, 0.0, 1.0), 0, 0, 0.8, 100, (1200, 1200), 300),
        ('CAM_Sneakers', (0.0, -0.1, 0.08), 0, 12, 1.25, 85, (1400, 1000), 332),
        ('CAM_BackPockets', (0, 0.05, 0.86), 0, 4, 1.5, 85, (1200, 1200), 180)):
    c_ = cam(nm, tgt, yaw, pitch, dist, lens, res)
    c_['turn'] = turn
SC.camera = CAMS['CAM_ThreeQuarter']
# ---------------------------------------------------------------- bench for the sit actions
mk = dict((m.name, m.frame) for m in SC.timeline_markers)
rig.data.pose_position = 'POSE'
SC.frame_set(mk['Sit'] + 30)
dg = bpy.context.evaluated_depsgraph_get()
j = O['CH_Jeans']; ev = j.evaluated_get(dg); mm = ev.to_mesh()
P = np.array([j.matrix_world @ v.co for v in mm.vertices]); ev.to_mesh_clear()
pel = rig.matrix_world @ rig.pose.bones['root'].head
seat = P[(np.abs(P[:, 0]) < 0.18) & (P[:, 1] > pel.y - 0.02) & (P[:, 1] < pel.y + 0.25) & (P[:, 2] < pel.z)]
top = float(np.percentile(seat[:, 2], 3)) if len(seat) else pel.z - 0.12
yc = float(np.median(seat[:, 1])) + 0.02 if len(seat) else pel.y + 0.08
print('bench top %.3f at y %.3f (pelvis z %.3f)' % (top, yc, pel.z))
bm = bmesh.new()
def bx(cx, cy, cz, sx, sy, sz):
    r = bmesh.ops.create_cube(bm, size=1.0)
    for v in r['verts']:
        v.co.x = v.co.x * sx + cx; v.co.y = v.co.y * sy + cy; v.co.z = v.co.z * sz + cz
bx(0, yc + 0.06, top - 0.025, 1.3, 0.42, 0.05)
for sx in (-0.58, 0.58):
    for sy in (-0.13, 0.25):
        bx(sx, yc + sy, (top - 0.05) / 2, 0.05, 0.05, top - 0.05)
bench = bpy.data.objects.new('PROP_Bench', bpy.data.meshes.new('PROP_Bench')); bm.to_mesh(bench.data); bm.free()
coll('05_PROPS').objects.link(bench)
bv = bench.modifiers.new('Bevel', 'BEVEL'); bv.width = 0.006; bv.segments = 3
wood = bpy.data.materials.new('MAT_Bench_Wood'); wood.use_nodes = True
wb = wood.node_tree.nodes['Principled BSDF']; wb.inputs['Base Color'].default_value = (0.2, 0.12, 0.07, 1); wb.inputs['Roughness'].default_value = 0.5
bench.data.materials.append(wood)
for fr, vis in ((1, False), (mk['SitDown'] - 1, False), (mk['SitDown'], True), (mk['StandUp'] + 48, True), (mk['StandUp'] + 49, False)):
    bench.hide_render = bench.hide_viewport = not vis
    bench.keyframe_insert('hide_render', frame=fr); bench.keyframe_insert('hide_viewport', frame=fr)
# ---------------------------------------------------------------- render settings
SC.render.engine = 'CYCLES'; SC.cycles.device = 'CPU'
SC.cycles.samples = 96; SC.cycles.use_denoising = True; SC.cycles.use_adaptive_sampling = True
SC.cycles.max_bounces = 8; SC.cycles.transparent_max_bounces = 16
SC.view_settings.view_transform = 'AgX'
for lk in ('AgX - Medium High Contrast', 'Medium High Contrast'):
    try:
        SC.view_settings.look = lk; break
    except TypeError:
        pass
SC.render.image_settings.file_format = 'PNG'
SC['showcase_frame'] = mk['Showcase_Turntable']
SC.frame_set(SC['showcase_frame'])
for o in O:
    if o.name.startswith('WGT_'): o.hide_render = True
try:
    bpy.ops.file.pack_all()
except Exception as e:
    print('pack', e)
bpy.ops.wm.save_as_mainfile(filepath='../out/solara_character.blend', compress=True)
print('C3 saved %.1f s' % (time.time() - t0))
