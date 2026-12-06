"""Stage C2 - raise the rig onto the sneaker soles, cloth physics (tank top + jeans: Armature -> Cloth -> Solidify,
pin groups, body/shoe collision), the full-body showcase turntable action, and an NLA demo reel that lays every
reusable action on the timeline. Bakes a cloth test over a walk + run segment. Saves char_c2.blend."""
import bpy, sys, time, math, numpy as np
sys.path.insert(0, '.')
from cu import *
t0 = time.time()
bpy.ops.wm.open_mainfile(filepath='../out/char_c1.blend')
SC = bpy.context.scene
SC.render.fps = 30
rig = bpy.data.objects[RIG]
ST = 0.030
rig.location.z = ST                       # sneaker sole stack: the outsoles now touch z = 0
O = bpy.data.objects

def move_to(ob, name, index):
    with bpy.context.temp_override(object=ob, active_object=ob):
        bpy.ops.object.modifier_move_to_index(modifier=name, index=index)

# ---------------------------------------------------------------- skin-weight repairs (found in showcase QC)
# The imported eyes, teeth and lashes carried most of their weight on 'root', so they lagged behind the head
# whenever the neck or spine bent; the jeans hem extension had no weights at all, so its cloth goal never
# followed the legs (the hem flapped and pinched on the turntable).
def rigid(ob, assign):
    bones = {b.name for b in rig.data.bones if b.use_deform}
    for g in list(ob.vertex_groups):
        if g.name in bones: ob.vertex_groups.remove(g)
    by = {}
    for i, n in enumerate(assign): by.setdefault(n, []).append(i)
    for n, idx in by.items():
        (ob.vertex_groups.get(n) or ob.vertex_groups.new(name=n)).add(idx, 1.0, 'REPLACE')
def wsum(ob, name):
    g = ob.vertex_groups.get(name); w = np.zeros(len(ob.data.vertices))
    if g:
        for v in ob.data.vertices:
            for e in v.groups:
                if e.group == g.index: w[v.index] = e.weight
    return w
eyes = O['CH_Eyes']; E = mesh_co(eyes)
rigid(eyes, ['eye.L' if x > 0 else 'eye.R' for x in E[:, 0]])
teeth = O['CH_Teeth']; T = mesh_co(teeth); wj = wsum(teeth, 'jaw')
# lower teeth + gum: every connected piece that carried any jaw weight, or sits below the bite plane
zbite = float(np.median(T[:, 2]))
asg = []
comp = np.zeros(len(T), int)
import bmesh as _bm
bmT = _bm.new(); bmT.from_mesh(teeth.data); bmT.verts.ensure_lookup_table(); seen = np.full(len(T), -1)
k = 0
for v in bmT.verts:
    if seen[v.index] >= 0: continue
    st = [v]; seen[v.index] = k
    while st:
        a = st.pop()
        for e in a.link_edges:
            o = e.other_vert(a)
            if seen[o.index] < 0: seen[o.index] = k; st.append(o)
    k += 1
bmT.free()
lower = np.zeros(k, bool)
for c in range(k):
    m = seen == c
    lower[c] = wj[m].max() > 0.05 or T[m, 2].mean() < zbite
rigid(teeth, ['jaw' if lower[seen[i]] else 'head' for i in range(len(T))])
print('teeth pieces', k, 'lower', int(lower.sum()))
lash = O['CH_Eyelashes']; wr = wsum(lash, 'root'); gr = lash.vertex_groups.get('root')
if gr:
    idx = [i for i in range(len(wr)) if wr[i] > 0]
    gh = lash.vertex_groups.get('head') or lash.vertex_groups.new(name='head')
    wh = wsum(lash, 'head')
    for i in idx: gh.add([i], float(min(1, wh[i] + wr[i])), 'REPLACE')
    lash.vertex_groups.remove(gr)
# jeans: copy weights to unweighted vertices from the nearest weighted vertex
jn = O['CH_Jeans']; J = mesh_co(jn)
bones = [g for g in jn.vertex_groups if g.name in rig.data.bones]
W = np.stack([wsum(jn, g.name) for g in bones], 1)
un = W.sum(1) < 1e-4
if un.any():
    from mathutils.kdtree import KDTree
    kd = KDTree(int((~un).sum())); ids = np.where(~un)[0]
    for j, i in enumerate(ids): kd.insert(J[i] * (1, 1, 0.3), j)   # favour the same height band, same leg
    kd.balance()
    for i in np.where(un)[0]:
        _, j, _ = kd.find(J[i] * (1, 1, 0.3)); src = ids[j]
        for b, g in enumerate(bones):
            if W[src, b] > 0: g.add([int(i)], float(W[src, b]), 'REPLACE')
print('jeans unweighted fixed', int(un.sum()))

# ---------------------------------------------------------------- colliders
body = O['CH_Body']
# collision proxy: torso + legs only (hands and arms would otherwise be trapped inside the baggy jeans / tank)
B = Body()
keepv = (B.wlike('upperarm', 'lowerarm', 'wrist', 'finger', 'metacarpal') < 0.25) & (B.w('head') < 0.5) & (B.wlike('foot', 'toe') < 0.5) & (B.co[:, 2] > 0.26)
polys = [p for p in B.polys if all(keepv[list(p)])]
used = sorted({v for p in polys for v in p}); rm = {v: i for i, v in enumerate(used)}
proxy = new_mesh('COL_Body_Proxy', B.co[used], [[rm[v] for v in p] for p in polys], '05_PROPS')
for gi, gname in enumerate(B.gnames):
    w = B.W[used, gi]
    nz = np.where(w > 1e-4)[0]
    if len(nz):
        g = proxy.vertex_groups.new(name=gname)
        for i in nz: g.add([int(i)], float(w[i]), 'REPLACE')
proxy.parent = rig
am = proxy.modifiers.new('Armature', 'ARMATURE'); am.object = rig
proxy.modifiers.new('Collision', 'COLLISION')
proxy.collision.thickness_outer = 0.004; proxy.collision.thickness_inner = 0.02; proxy.collision.damping = 0.7
proxy.collision.cloth_friction = 8
proxy.hide_render = True; proxy.display_type = 'WIRE'
# ground reference plane (not a collider: a sticky floor caught the hems while running)
bpy.ops.mesh.primitive_plane_add(size=3, location=(0, 0, 0.0))
floor = bpy.context.active_object; floor.name = 'COL_Floor'
for c in list(floor.users_collection): c.objects.unlink(floor)
coll('05_PROPS').objects.link(floor)
floor.hide_render = True; floor.display_type = 'WIRE'
# ---------------------------------------------------------------- cloth
def pin_group(ob, w):
    g = ob.vertex_groups.get('PIN_cloth') or ob.vertex_groups.new(name='PIN_cloth')
    for i, v in enumerate(w):
        g.add([i], float(v), 'REPLACE')
    return g
def cloth(ob, w, mass, tension, bend, shear, pin_stiff, quality=7):
    pin_group(ob, w)
    m = ob.modifiers.new('Cloth', 'CLOTH')
    move_to(ob, 'Cloth', 1)                        # Armature -> Cloth -> Solidify
    s = m.settings
    s.quality = quality; s.mass = mass
    s.tension_stiffness = s.compression_stiffness = tension
    s.shear_stiffness = shear; s.bending_stiffness = bend
    s.air_damping = 1.5
    s.vertex_group_mass = 'PIN_cloth'; s.pin_stiffness = pin_stiff
    s.shrink_min = 0.0
    c = m.collision_settings
    c.use_collision = True; c.distance_min = 0.004; c.collision_quality = 4
    c.use_self_collision = False
    c.impulse_clamp = 0.5
    m.point_cache.frame_start = 1; m.point_cache.frame_end = 250
    return m
import bmesh
def split_concave(ob):
    bm = bmesh.new(); bm.from_mesh(ob.data)
    bad = []
    for f in bm.faces:
        if len(f.verts) < 4: continue
        n = f.normal; vs = [v.co for v in f.verts]; k = len(vs)
        sg = [((vs[(i + 1) % k] - vs[i]).cross(vs[(i + 2) % k] - vs[(i + 1) % k])).dot(n) for i in range(k)]
        if min(sg) <= 1e-12: bad.append(f)
    bmesh.ops.triangulate(bm, faces=bad)
    bm.to_mesh(ob.data); bm.free()
    return len(bad)
print('concave faces split', split_concave(O['CH_TankTop']), split_concave(O['CH_Jeans']))
tank = O['CH_TankTop']; V = mesh_co(tank)
ed = np.array([d.value for d in tank.data.attributes['edge_dist'].data])
w_t = np.clip(smooth(V[:, 2], 1.08, 1.32) * 0.75 + 0.25, 0, 1)
w_t = np.maximum(w_t, (ed < 0.012) * (V[:, 2] > 1.25))   # bindings at neck/armholes stay put
w_t = np.maximum(w_t, 0.9 * (ed < 0.03) * (V[:, 2] < 1.1))   # stitched hem band follows the skinned stitches
cloth(tank, w_t, 0.2, 12, 0.6, 5, 1.5, quality=10)
for ob_ in (O['CH_TankTop'], O['CH_Jeans'], O['CH_Jeans_Details'], O['CH_Jeans_Waistband'], O['CH_Belt']):
    for md in ob_.modifiers:
        if md.type == 'SOLIDIFY': md.use_even_offset = False   # even offset spikes on sharply folded cloth
jeans = O['CH_Jeans']; V = mesh_co(jeans)
w_j = 0.5 + 0.5 * smooth(V[:, 2], 0.80, 0.93)
w_j = np.maximum(w_j, 0.35 * (1 - smooth(V[:, 2], 0.30, 0.55)) * 0)       # legs swing freely below the hips
cmj = cloth(jeans, w_j, 0.4, 30, 4.0, 12, 2.5, quality=10)
# the stacked hem below the shins does not take part in body collisions (it only hangs from the leg)
gnc = jeans.vertex_groups.new(name='NO_COLLIDE')
gnc.add([int(i) for i in np.where(V[:, 2] < 0.24)[0]], 1.0, 'REPLACE')
cmj.collision_settings.vertex_group_object_collisions = 'NO_COLLIDE'
# stitches and pocket panels follow the simulated cloth through Surface Deform (bound at the first frame)
SC.frame_set(1)
for nm, tgt in (('CH_Jeans_Stitch', jeans), ('CH_Jeans_Details', jeans)):
    ob = O[nm]
    am = ob.modifiers.get('Armature')
    sd = ob.modifiers.new('SurfaceDeform', 'SURFACE_DEFORM'); sd.target = tgt; sd.falloff = 4.0
    move_to(ob, 'SurfaceDeform', 0)
    if am: ob.modifiers.remove(am)
    with bpy.context.temp_override(object=ob, active_object=ob):
        bpy.ops.object.surfacedeform_bind(modifier='SurfaceDeform')
    print(nm, 'surface-deform bound', sd.is_bound)

# ---------------------------------------------------------------- showcase turntable action (MASTER yaw 360 deg)
pb = rig.pose.bones['MASTER']; pb.rotation_mode = 'XYZ'
act = bpy.data.actions.new('CH_Showcase_Turntable')
sl = act.slots.new(id_type='OBJECT', name='RIG_Character')
lay = act.layers.new('Layer'); st = lay.strips.new(type='KEYFRAME'); cb = st.channelbag(sl, ensure=True)
fc = cb.fcurves.new('pose.bones["MASTER"].rotation_euler', index=2)
fc.keyframe_points.add(2); fc.keyframe_points.foreach_set('co', [0, 0, 240, 2 * math.pi])
for k in fc.keyframe_points: k.interpolation = 'LINEAR'
fc.update()
act.use_frame_range = True; act.frame_range = (0, 240); act.use_cyclic = True; act.use_fake_user = True
for a in bpy.data.actions:
    if a.name.startswith('CH_'): a.use_fake_user = True

# ---------------------------------------------------------------- NLA demo reel
ad = rig.animation_data or rig.animation_data_create()
ad.action = None
for t in list(ad.nla_tracks): ad.nla_tracks.remove(t)
# neutral base layer at the bottom of the stack: channels the current strip does not key (face sliders,
# eye tracking) fall back to rest instead of holding the last value of a previous strip
base = bpy.data.actions.new('CH_RestPose'); base.use_fake_user = True
slb = base.slots.new(id_type='OBJECT', name='RIG_Character')
cbb = base.layers.new('Layer').strips.new(type='KEYFRAME').channelbag(slb, ensure=True)
def keyb(path, idx, val):
    fc = cbb.fcurves.new(path, index=idx) if idx is not None else cbb.fcurves.new(path)
    fc.keyframe_points.add(2); fc.keyframe_points.foreach_set('co', [0, val, 3000, val])
    for k in fc.keyframe_points: k.interpolation = 'CONSTANT'
    fc.update()
for k in rig.pose.bones['FACE'].keys():
    if isinstance(rig.pose.bones['FACE'][k], float):
        keyb('pose.bones["FACE"]["%s"]' % k, None, 0.0)
for b_ in rig.pose.bones:
    if rig.data.bones[b_.name].use_deform:
        for i, v in enumerate((1, 0, 0, 0)): keyb('pose.bones["%s"].rotation_quaternion' % b_.name, i, v)
keyb('pose.bones["root"].location', 0, 0.0); keyb('pose.bones["root"].location', 1, 0.0); keyb('pose.bones["root"].location', 2, 0.0)
trb = ad.nla_tracks.new(); trb.name = 'Base_Neutral'
sb_ = trb.strips.new('RestPose', 1, base); sb_.action_slot = slb
reel = [('CH_Idle', 1), ('CH_Walk', 3), ('CH_Run', 4), ('CH_TurnLeft', 1), ('CH_TurnRight', 1), ('CH_LookAround', 1),
        ('CH_LookOverShoulder', 1), ('CH_StandRelaxed', 1), ('CH_HandGesture', 1), ('CH_Talk', 1), ('CH_Expressions', 1),
        ('CH_SitDown', 1), ('CH_Sit', 1), ('CH_StandUp', 1), ('CH_Wave', 1)]
# Clips alternate between two tracks and overlap by BL frames; every strip on the upper track fades in over the
# end of the clip below it and fades out over the start of the next one, so each cut becomes a BL-frame blend.
BL = 10
trA = ad.nla_tracks.new(); trA.name = 'DemoReel_A'
trB = ad.nla_tracks.new(); trB.name = 'DemoReel_B'
f = 1
marks = []
for i, (name, rep) in enumerate(reel + [('CH_StandRelaxed', 1)]):
    a = bpy.data.actions[name]
    up = i % 2 == 1
    s = (trB if up else trA).strips.new(name.replace('CH_', '') if i < len(reel) else 'StandForTurntable', int(f), a)
    s.action_slot = a.slots[0]
    s.repeat = rep if i < len(reel) else 2
    s.extrapolation = 'NOTHING'
    if up: s.blend_in = s.blend_out = BL
    if i < len(reel): marks.append((name, int(f)))
    last = s
    f = s.frame_end - BL
# turntable: starts once the relaxed stance has fully blended in, on its own track combined on top
tt_start = int(last.frame_start) + BL
tt = ad.nla_tracks.new(); tt.name = 'Turntable'
s2 = tt.strips.new('Turntable', tt_start, act); s2.action_slot = act.slots[0]; s2.blend_type = 'COMBINE'
s2.extrapolation = 'HOLD_FORWARD'
marks.append(('CH_Showcase_Turntable', tt_start))
reel_end = tt_start
for n, fr in marks:
    SC.timeline_markers.new(n.replace('CH_', ''), frame=fr)
SC.frame_start = 1; SC.frame_end = reel_end + 240
print('reel frames', SC.frame_end)
for m in (tank.modifiers['Cloth'], jeans.modifiers['Cloth']):
    m.point_cache.frame_start = 1; m.point_cache.frame_end = SC.frame_end

# ---------------------------------------------------------------- cloth test bake over idle + walk + run
test_end = (SC.frame_end if sys.argv[sys.argv.index('--bake') + 1] == 'all' else int(sys.argv[sys.argv.index('--bake') + 1])) if '--bake' in sys.argv else int(dict(marks)['CH_TurnLeft'])
for m in (tank.modifiers['Cloth'], jeans.modifiers['Cloth']):
    m.point_cache.frame_end = test_end
tb = time.time()
worst = []
E0 = {}
for ob in (tank, jeans):
    e = np.empty(len(ob.data.edges) * 2, 'i'); ob.data.edges.foreach_get('vertices', e); E0[ob.name] = e.reshape(-1, 2)
for fr in range(1, test_end + 1):
    SC.frame_set(fr)
    if fr % 2 == 0:
        dg = bpy.context.evaluated_depsgraph_get()
        for ob in (tank, jeans):
            ev = ob.evaluated_get(dg); m = ev.to_mesh()
            c_ = np.empty(len(m.vertices) * 3, 'f'); m.vertices.foreach_get('co', c_); c_ = c_.reshape(-1, 3)
            ev.to_mesh_clear()
            e = E0[ob.name]
            e = e[e.max(1) < len(c_)]
            worst.append((float(np.linalg.norm(c_[e[:, 0]] - c_[e[:, 1]], axis=1).max()), fr, ob.name))
worst.sort(reverse=True)
print('longest cloth edge per frame (rest max 0.065 m):', [(round(d, 3), f, n) for d, f, n in worst[:6]])
SC['cloth_longest_edge'] = worst[0][0]
print('cloth test bake frames 1-%d: %.1f s (%.2f s/frame)' % (test_end, time.time() - tb, (time.time() - tb) / test_end))
# mark the caches as baked so they persist in the file
with bpy.context.temp_override(scene=SC, active_object=tank, object=tank, point_cache=tank.modifiers['Cloth'].point_cache):
    try:
        bpy.ops.ptcache.bake_from_cache()
    except Exception as e:
        print('bake_from_cache', e)
with bpy.context.temp_override(scene=SC, active_object=jeans, object=jeans, point_cache=jeans.modifiers['Cloth'].point_cache):
    try:
        bpy.ops.ptcache.bake_from_cache()
    except Exception as e:
        print('bake_from_cache', e)
SC['cloth_test_end'] = test_end
bpy.ops.wm.save_as_mainfile(filepath='../out/char_c2.blend')
print('C2 saved %.1f s' % (time.time() - t0))
