"""Stage A — base character: import the MakeHuman-based GLB (tools/charglb.js), rebuild the armature with properly
oriented bones (heads/tails from the MakeHuman default skeleton, rolls aligned for clean bending axes), retarget every
baked clip onto it as a reusable action (bones + face controls in one action), turn the morph targets into face
controls driven from a FACE bone, add IK/FK controls, and clean the body mesh (welded seams, quads).

Run:  python char_a_rig.py --glb base.glb --pack pack.json --out out      (Blender 5.x bpy module or blender -b -P)
"""
import bpy, bmesh, json, math, os, sys, time
from mathutils import Vector, Matrix, Quaternion

T0 = time.time()
argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
def arg(k, d=None):
    return argv[argv.index(k) + 1] if k in argv else d
GLB, PACK, OUT = arg('--glb'), arg('--pack'), arg('--out', 'out')
os.makedirs(OUT, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
SC = bpy.context.scene
SC.render.fps = 30
SC.name = 'Character'

# ------------------------------------------------------------------------------------------------ collections
COLL = {}
def coll(name, parent=None):
    if name in COLL:
        return COLL[name]
    c = bpy.data.collections.new(name)
    (parent or SC.collection).children.link(c)
    COLL[name] = c
    return c
for n in ['00_RIG', '01_BODY', '02_HAIR', '03_CLOTHING', '04_ACCESSORIES', '05_PROPS', '06_SHOWCASE', '09_WIDGETS']:
    coll(n)

def move_to(ob, c):
    for u in list(ob.users_collection):
        u.objects.unlink(ob)
    c.objects.link(ob)

# ------------------------------------------------------------------------------------------------ import
bpy.ops.import_scene.gltf(filepath=os.path.abspath(GLB), bone_heuristic='BLENDER')
old = bpy.data.objects['Character']
meshes = {o.name: o for o in bpy.data.objects if o.type == 'MESH' and o.parent == old}
rename = {'Mesh_0': 'CH_Body', 'Eyes': 'CH_Eyes', 'Eyebrows': 'CH_Eyebrows_Card', 'Eyelashes': 'CH_Eyelashes',
          'Teeth': 'CH_Teeth', 'Tongue': 'CH_Tongue'}
for k, o in meshes.items():
    o.name = rename.get(k, k)
    o.data.name = o.name
for o in list(bpy.data.objects):
    if o.type == 'EMPTY' or o.name.startswith('Icosphere'):
        bpy.data.objects.remove(o)
for t in list(old.animation_data.nla_tracks):
    old.animation_data.nla_tracks.remove(t)
for o in bpy.data.objects:
    if o.type == 'MESH' and o.data.shape_keys and o.data.shape_keys.animation_data:
        sk = o.data.shape_keys.animation_data
        for t in list(sk.nla_tracks):
            sk.nla_tracks.remove(t)
        sk.action = None

# ------------------------------------------------------------------------------------------------ new armature
pack = json.load(open(PACK))
BD = pack['bones']
B = lambda p: Vector((p[0], -p[2], p[1]))        # three.js Y-up -> Blender Z-up (character faces -Y)
arm = bpy.data.armatures.new('RIG_Character')
rig = bpy.data.objects.new('RIG_Character', arm)
coll('00_RIG').objects.link(rig)
arm.display_type = 'OCTAHEDRAL'
rig.show_in_front = True
bpy.context.view_layer.objects.active = rig
rig.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
eb = arm.edit_bones
hd = {b['name']: B(b['head']) for b in BD}
tl = {b['name']: B(b['tail']) for b in BD}

def dorsal(s):
    """Back-of-hand direction for side s ('L'/'R'): perpendicular to the finger direction and the knuckle line."""
    w, mid = hd['wrist.' + s], hd['finger3-1.' + s]
    d = (mid - w).normalized()
    across = (hd['finger2-1.' + s] - hd['finger5-1.' + s]).normalized()
    n = d.cross(across).normalized()
    out = Vector((1 if s == 'L' else -1, 0, 0))
    return n if n.dot(out) > 0 else -n
DORS = {'L': dorsal('L'), 'R': dorsal('R')}
ARMB = ('clavicle', 'shoulder01', 'upperarm', 'lowerarm')
HANDB = ('wrist', 'metacarpal', 'finger')
FLAT = ('foot', 'toe', 'pelvis', 'breast')
for b in BD:
    e = eb.new(b['name'])
    e.head, e.tail = hd[b['name']], tl[b['name']]
    if (e.tail - e.head).length < 1e-4:
        e.tail = e.head + Vector((0, 0, .01))
for b in BD:
    e = eb[b['name']]
    if b['parent'] >= 0:
        e.parent = eb[BD[b['parent']]['name']]
    n = b['name']
    side = n[-1] if n[-2:] in ('.L', '.R') else None
    d = (e.tail - e.head).normalized()
    if n.startswith(HANDB) and side:
        e.align_roll(DORS[side])
    elif n.startswith(FLAT) or n.startswith(('clavicle', 'shoulder01')):
        e.align_roll(Vector((0, 0, 1)))
    elif n.startswith(ARMB) or abs(d.z) > .6:
        e.align_roll(Vector((0, -1, 0)))
    else:
        e.align_roll(Vector((0, 0, 1)))
    e.use_deform = True
# controls (no deform)
def ctrl(name, head, tail, parent=None, roll_to=None):
    e = eb.new(name)
    e.head, e.tail = head, tail
    if parent:
        e.parent = eb[parent]
    if roll_to:
        e.align_roll(roll_to)
    e.use_deform = False
    return e
ctrl('MASTER', Vector((0, 0, 0)), Vector((0, .45, 0)))
eb['root'].parent = eb['MASTER']
for s, sx in (('L', 1), ('R', -1)):
    ank, toe = hd['foot.' + s], tl['foot.' + s]
    ctrl('IK_foot.' + s, ank, ank + (toe - ank).normalized() * .16, 'MASTER', Vector((0, 0, 1)))
    knee = hd['lowerleg01.' + s]
    ctrl('IK_knee.' + s, knee + Vector((0, -.45, 0)), knee + Vector((0, -.5, 0)), 'MASTER')
    wr = hd['wrist.' + s]
    ctrl('IK_hand.' + s, wr, wr + (hd['finger3-1.' + s] - wr).normalized() * .1, 'MASTER', DORS[s])
    el = hd['lowerarm01.' + s]
    ctrl('IK_elbow.' + s, el + Vector((0, .4, 0)), el + Vector((0, .45, 0)), 'MASTER')
headp = hd['head']
ctrl('FACE', headp + Vector((0, -.22, .12)), headp + Vector((0, -.22, .17)), 'head')
ctrl('EYE_target', Vector((0, -.6, hd['eye.L'].z)), Vector((0, -.65, hd['eye.L'].z)), 'head')
ctrl('PROPS', Vector((.35, 0, 0)), Vector((.35, 0, .12)), 'MASTER')

# IK pole angles (computed from the rest pose so enabling IK does not twist the limbs)
def signed_angle(a, b, n):
    ang = a.angle(b)
    return -ang if n.dot(a.cross(b)) < 0 else ang
def pole_angle(base, ikb, pole_pos):
    pn = (ikb.tail - base.head).cross(pole_pos - base.head)
    proj = pn.cross(base.tail - base.head)
    return signed_angle(base.x_axis, proj, base.tail - base.head)
POLE = {}
for s in 'LR':
    POLE['leg' + s] = pole_angle(eb['upperleg01.' + s], eb['lowerleg02.' + s], eb['IK_knee.' + s].head)
    POLE['arm' + s] = pole_angle(eb['upperarm01.' + s], eb['lowerarm02.' + s], eb['IK_elbow.' + s].head)
REST = {e.name: e.matrix.copy() for e in eb}
bpy.ops.object.mode_set(mode='OBJECT')

# bone collections (layers)
BC = {}
for n in ('Controls', 'IK', 'Fingers', 'Face', 'Mechanism'):
    BC[n] = arm.collections.new(n)
FACEB = ('jaw', 'levator', 'special', 'temporalis', 'oris', 'oculi', 'risorius', 'orbicularis', 'tongue', 'eye.')
for b in arm.bones:
    n = b.name
    if n.startswith(('IK_',)):
        BC['IK'].assign(b)
    elif n.startswith(('finger', 'metacarpal', 'toe')):
        BC['Fingers'].assign(b)
    elif n.startswith(FACEB) or n in ('FACE', 'EYE_target'):
        BC['Face'].assign(b)
    elif n.startswith(('upperarm02', 'lowerarm02', 'upperleg02', 'lowerleg02', 'breast', 'pelvis', 'special')):
        BC['Mechanism'].assign(b)
    else:
        BC['Controls'].assign(b)
BC['Mechanism'].is_visible = False
BC['Face'].is_visible = True

for pb in rig.pose.bones:
    pb.rotation_mode = 'QUATERNION'
# custom properties: IK/FK switches, eye tracking
for k in ('ik_leg_L', 'ik_leg_R', 'ik_arm_L', 'ik_arm_R', 'eye_track'):
    rig.pose.bones['PROPS'][k] = 0.0
    ui = rig.pose.bones['PROPS'].id_properties_ui(k)
    ui.update(min=0.0, max=1.0, soft_min=0.0, soft_max=1.0, description='0 = FK (baked actions), 1 = IK controls' if k != 'eye_track' else 'eyes aim at EYE_target')

def drive(con, prop):
    fc = con.driver_add('influence')
    d = fc.driver
    d.type = 'AVERAGE'
    v = d.variables.new()
    v.name = 'v'
    v.targets[0].id_type = 'OBJECT'
    v.targets[0].id = rig
    v.targets[0].data_path = 'pose.bones["PROPS"]["%s"]' % prop
for s in 'LR':
    for limb, ikb, tgt, pole, twist, hinge, end in (('leg', 'lowerleg02', 'IK_foot', 'IK_knee', ('upperleg02', 'lowerleg02'), 'lowerleg01', 'foot'),
                                                 ('arm', 'lowerarm02', 'IK_hand', 'IK_elbow', ('upperarm02', 'lowerarm02'), 'lowerarm01', 'wrist')):
        c = rig.pose.bones[ikb + '.' + s].constraints.new('IK')
        c.target, c.subtarget = rig, tgt + '.' + s
        c.pole_target, c.pole_subtarget = rig, pole + '.' + s
        c.pole_angle = POLE[limb + s]
        c.chain_count = 4
        drive(c, 'ik_%s_%s' % (limb, s))
        for tb in twist:
            p = rig.pose.bones[tb + '.' + s]
            p.lock_ik_x = p.lock_ik_z = True
        cr = rig.pose.bones[end + '.' + s].constraints.new('COPY_ROTATION')
        cr.target, cr.subtarget = rig, tgt + '.' + s
        drive(cr, 'ik_%s_%s' % (limb, s))
for s in 'LR':
    c = rig.pose.bones['eye.' + s].constraints.new('DAMPED_TRACK')
    c.target, c.subtarget = rig, 'EYE_target'
    c.track_axis = 'TRACK_Y'
    drive(c, 'eye_track')

# ------------------------------------------------------------------------------------------------ meshes -> new rig
for o in meshes.values():
    mw = o.matrix_world.copy()
    o.parent = rig
    o.matrix_world = mw
    for m in o.modifiers:
        if m.type == 'ARMATURE':
            m.object = rig
    move_to(o, coll('01_BODY'))

# body: weld UV-seam duplicates, rebuild quads, drop imported custom normals
body = bpy.data.objects['CH_Body']
def clean_normals(me):
    for a in ('custom_normal', 'sharp_face', 'sharp_edge'):
        if a in me.attributes:
            me.attributes.remove(me.attributes[a])
bm = bmesh.new()
bm.from_mesh(body.data)
nv0 = len(bm.verts)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
bmesh.ops.join_triangles(bm, faces=bm.faces, angle_face_threshold=math.radians(40), angle_shape_threshold=math.radians(40), cmp_uvs=True)
for f in bm.faces:
    f.smooth = True
bm.to_mesh(body.data)
bm.free()
for o in meshes.values():
    clean_normals(o.data)
    for p in o.data.polygons:
        p.use_smooth = True
print('body verts', nv0, '->', len(body.data.vertices), 'faces', len(body.data.polygons),
      'quads', sum(1 for p in body.data.polygons if len(p.vertices) == 4))
SHAPE = {'muscle': .55, 'jaw': .35, 'chin': .15, 'faceSquare': .25, 'thin': .1}
EXPR = ['blinkL', 'blinkR', 'squintL', 'squintR', 'wideL', 'wideR', 'browUpL', 'browUpR', 'browDownL', 'browDownR', 'browInnerL', 'browInnerR',
        'smile', 'frown', 'mouthOpen', 'pucker', 'wide', 'press', 'upperUp', 'lowerDown', 'protrude', 'sneerL', 'sneerR', 'noseWrinkle', 'platysma']
for o in meshes.values():
    if not o.data.shape_keys:
        continue
    for kb in o.data.shape_keys.key_blocks[1:]:
        kb.value = SHAPE.get(kb.name, 0.0)
        kb.slider_min = -1.0 if kb.name in SHAPE else 0.0

# face controls: FACE bone custom properties drive the expression shape keys on every head mesh
face = rig.pose.bones['FACE']
for k in EXPR:
    face[k] = 0.0
    face.id_properties_ui(k).update(min=0.0, max=1.0, soft_min=0.0, soft_max=1.0)
for o in meshes.values():
    if not o.data.shape_keys:
        continue
    for kb in o.data.shape_keys.key_blocks:
        if kb.name in EXPR:
            fc = kb.driver_add('value')
            d = fc.driver
            d.type = 'AVERAGE'
            v = d.variables.new()
            v.name = 'v'
            v.targets[0].id_type = 'OBJECT'
            v.targets[0].id = rig
            v.targets[0].data_path = 'pose.bones["FACE"]["%s"]' % kb.name

# ------------------------------------------------------------------------------------------------ retarget actions
# new pose (armature space) = old pose @ old_rest^-1 @ new_rest; local basis from the parent chain
for o in meshes.values():
    for m in o.modifiers:
        m.show_viewport = False
old_rest = {b.name: b.matrix_local.copy() for b in old.data.bones}
new_rest = {b.name: b.matrix_local.copy() for b in rig.data.bones}
parent = {b.name: (b.parent.name if b.parent else None) for b in rig.data.bones}
order = [b.name for b in rig.data.bones]          # parents come before children
deform = [b['name'] for b in BD]
corr = {n: old_rest[n].inverted() @ new_rest[n] for n in deform}
LOOP = {'Walk', 'Run', 'Sprint', 'Idle', 'StandRelaxed', 'Talk', 'Sit'}
src_actions = [a for a in bpy.data.actions]
for a in src_actions:
    a.name = 'SRC_' + a.name
old.animation_data_create()
NEW = []
for act in src_actions:
    name = act.name[4:]
    f0, f1 = int(round(act.frame_range[0])), int(round(act.frame_range[1]))
    old.animation_data.action = act
    slot = next(s for s in act.slots if s.target_id_type == 'OBJECT')
    old.animation_data.action_slot = slot
    frames = list(range(f0, f1 + 1))
    Pm = {n: [] for n in deform}
    for f in frames:
        SC.frame_set(f)
        for n in deform:
            Pm[n].append(old.pose.bones[n].matrix @ corr[n])
    # local bases
    rot = {n: [] for n in deform}
    loc_root = []
    for i in range(len(frames)):
        for n in deform:
            p = parent[n]
            P = Pm[n][i]
            if p in Pm:
                basis = (new_rest[p].inverted() @ new_rest[n]).inverted() @ Pm[p][i].inverted() @ P
            else:   # 'root' under MASTER (identity pose)
                basis = new_rest[n].inverted() @ P
            l, q, s = basis.decompose()
            if rot[n] and rot[n][-1].dot(q) < 0:
                q = -q
            rot[n].append(q)
            if n == 'root':
                loc_root.append(l)
    na = bpy.data.actions.new('CH_' + name)
    na.use_fake_user = True
    sl = na.slots.new(id_type='OBJECT', name='RIG_Character')
    lay = na.layers.new('Base')
    st = lay.strips.new(type='KEYFRAME')
    cb = st.channelbag(sl, ensure=True)
    def curve(path, idx, vals, group):
        fc = cb.fcurves.new(path, index=idx)
        g = cb.groups.get(group) or cb.groups.new(group)
        fc.group = g
        fc.keyframe_points.add(len(vals))
        co = []
        for f, v in zip(frames, vals):
            co += [f - f0, v]
        fc.keyframe_points.foreach_set('co', co)
        fc.update()
    for n in deform:
        qs = rot[n]
        if all(abs(q.w - 1) < 2e-4 and abs(q.x) < 2e-4 and abs(q.y) < 2e-4 and abs(q.z) < 2e-4 for q in qs) and n != 'root':
            continue
        for k in range(4):
            curve('pose.bones["%s"].rotation_quaternion' % n, k, [q[k] for q in qs], n)
    for k in range(3):
        curve('pose.bones["root"].location', k, [l[k] for l in loc_root], 'root')
    # morph target animation -> FACE control properties (shape-family keys stay static)
    kslot = next((s for s in act.slots if s.target_id_type == 'KEY'), None)
    if kslot:
        kcb = act.layers[0].strips[0].channelbag(kslot)
        for fc in kcb.fcurves:
            kn = fc.data_path.split('"')[1]
            if kn not in EXPR:
                continue
            vals = [fc.evaluate(f) for f in frames]
            if max(abs(v) for v in vals) < 1e-4:
                continue
            curve('pose.bones["FACE"]["%s"]' % kn, 0, vals, 'FACE')
    na.use_frame_range = True
    na.frame_start, na.frame_end = 0, f1 - f0
    na.use_cyclic = name in LOOP
    NEW.append(na)
for a in src_actions:
    bpy.data.actions.remove(a)
bpy.data.objects.remove(old)
for o in meshes.values():
    for m in o.modifiers:
        m.show_viewport = True
rig.animation_data_create()
print('actions', [(a.name, int(a.frame_end)) for a in bpy.data.actions])

# ------------------------------------------------------------------------------------------------ widgets
def widget(name, verts, edges):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, edges, [])
    o = bpy.data.objects.new(name, me)
    coll('09_WIDGETS').objects.link(o)
    return o
def circle(n=32, r=1.0):
    v = [(r * math.cos(i / n * 2 * math.pi), 0, r * math.sin(i / n * 2 * math.pi)) for i in range(n)]
    return v, [(i, (i + 1) % n) for i in range(n)]
W_CIRC = widget('WGT_circle', *circle())
bv = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
W_BOX = widget('WGT_box', bv, [(0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3), (4, 6), (5, 7), (0, 4), (1, 5), (2, 6), (3, 7)])
W_DIA = widget('WGT_diamond', [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)],
               [(0, 2), (2, 1), (1, 3), (3, 0), (0, 4), (4, 1), (1, 5), (5, 0), (2, 4), (4, 3), (3, 5), (5, 2)])
coll('09_WIDGETS').hide_render = True
bpy.context.view_layer.layer_collection.children['09_WIDGETS'].exclude = True
SHAPES = {'MASTER': (W_CIRC, 2.4), 'root': (W_CIRC, 3.2), 'PROPS': (W_DIA, 1.0), 'FACE': (W_DIA, 1.2), 'EYE_target': (W_CIRC, 2.5)}
for n in ('spine05', 'spine04', 'spine03', 'spine02', 'spine01'):
    SHAPES[n] = (W_CIRC, 2.2)
for n in ('neck01', 'neck02', 'neck03'):
    SHAPES[n] = (W_CIRC, 3.0)
SHAPES['head'] = (W_CIRC, 8.0)
for s in 'LR':
    SHAPES['IK_foot.' + s] = (W_BOX, .45)
    SHAPES['IK_hand.' + s] = (W_BOX, .5)
    SHAPES['IK_knee.' + s] = (W_DIA, .8)
    SHAPES['IK_elbow.' + s] = (W_DIA, .8)
    SHAPES['clavicle.' + s] = (W_CIRC, .6)
for n, (w, sc) in SHAPES.items():
    pb = rig.pose.bones[n]
    pb.custom_shape = w
    pb.custom_shape_scale_xyz = (sc, sc, sc)
    pb.use_custom_shape_bone_size = True

json.dump({'shape': SHAPE, 'expr': EXPR}, open(os.path.join(OUT, 'char_a.json'), 'w'))
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(os.path.join(OUT, 'char_a.blend')), compress=True)
print('stage A saved %.1f s' % (time.time() - T0))
