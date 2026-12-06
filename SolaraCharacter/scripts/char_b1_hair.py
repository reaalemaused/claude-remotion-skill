"""Stage B1 - procedural curly hair (real Blender hair curves, clumped helical curls grown from the scalp) and
eyebrow hairs over the brow card. Loads char_a.blend, saves char_b1.blend."""
import bpy, sys, time, math, numpy as np
sys.path.insert(0, '.')
from cu import *
from mathutils import Vector
from mathutils.kdtree import KDTree
t0 = time.time()
bpy.ops.wm.open_mainfile(filepath='../out/char_a.blend')
B = Body()
rng = np.random.default_rng(11)
C = np.array([0, -0.065, 1.745])

# ---------------------------------------------------------------- scalp sampling
hw = B.w('head')
tm = hw[B.tris].min(1) > 0.6
T = B.tris[tm]
A, Bv, Cv = B.co[T[:, 0]], B.co[T[:, 1]], B.co[T[:, 2]]
area = 0.5 * np.linalg.norm(np.cross(Bv - A, Cv - A), axis=1)
NS = 90000
ti = rng.choice(len(T), NS, p=area / area.sum())
r1, r2 = np.sqrt(rng.random(NS)), rng.random(NS)
bc = np.stack([1 - r1, r1 * (1 - r2), r1 * r2], 1)
P = (B.co[T[ti]] * bc[:, :, None]).sum(1)
N = norm((B.nrm[T[ti]] * bc[:, :, None]).sum(1))
d = P - C
alpha = np.arctan2(np.abs(d[:, 0]), -d[:, 1])        # 0 = front, pi = back
K = np.array([(0, 1.809), (0.45, 1.806), (0.72, 1.797), (0.98, 1.778), (1.2, 1.752), (1.38, 1.712), (1.5, 1.714),
              (1.58, 1.766), (1.98, 1.768), (2.2, 1.705), (2.6, 1.664), (math.pi, 1.655)])
zh = np.interp(alpha, K[:, 0], K[:, 1])
margin = P[:, 2] - zh
# ears never grow hair
ear = (np.abs(P[:, 0]) > 0.079) & (P[:, 2] < 1.765) & (P[:, 1] > -0.07) & (P[:, 1] < -0.02)
keep = (rng.random(NS) < smooth(margin, -0.002, 0.012)) & ~ear
P, N, alpha, margin = P[keep], N[keep], alpha[keep], margin[keep]
print('scalp samples', len(P))

# ---------------------------------------------------------------- clumps
NSTR = min(36000, len(P))
sel = rng.choice(len(P), NSTR, replace=False)
P, N, alpha, margin = P[sel], N[sel], alpha[sel], margin[sel]
NC = 2900
ci = rng.choice(NSTR, NC, replace=False)
kd = KDTree(NC)
for i, k in enumerate(ci):
    kd.insert(Vector(P[k]), i)
kd.balance()
clump = np.array([kd.find(Vector(p))[1] for p in P])
cP, cN, cA, cM = P[ci], N[ci], alpha[ci], margin[ci]

# clump parameters: length/curl from region (long curly top, short tapered sides and back)
top = smooth(cP[:, 2], 1.778, 1.832)
back = smooth(cA, 1.9, 2.8)
fringe = smooth(-cP[:, 1] - 0.07, 0.0, 0.06) * top
burn = smooth(cA, 1.15, 1.3) * (1 - smooth(cA, 1.5, 1.6)) * (1 - smooth(cP[:, 2], 1.75, 1.78))
L = (0.008 + 0.047 * top) * (1 - 0.3 * back * (1 - top)) * (0.8 + 0.4 * rng.random(NC))
L *= 1 - 0.5 * (1 - smooth(cM, 0.0, 0.02))            # shorter at the hairline
L *= 1 - 0.7 * burn
L = np.maximum(L, 0.004)
R = (0.0016 + 0.0052 * top) * (0.75 + 0.5 * rng.random(NC))
pitch = (0.007 + 0.013 * top) * (0.8 + 0.4 * rng.random(NC))
hand = np.where(rng.random(NC) < 0.5, -1.0, 1.0)
phase = rng.random(NC) * 2 * math.pi
# flow direction: forward/up on top (curls piled toward the forehead), down/back on the tapered sides and nape
down = np.array([0, 0.35, -1.0])
fwd = np.array([0, -1.0, 0.1])
flow = fwd[None] * (0.7 * top + 0.6 * fringe)[:, None] + down[None] * (1 - top)[:, None] + rng.normal(0, 0.3, (NC, 3))
flow = norm(flow - cN * (flow * cN).sum(1, keepdims=True))
lift = 0.12 + 0.3 * top                                 # top curls stand off the scalp, the sides lie close

KP = 26
t = np.linspace(0, 1, KP)
# clump axis curves
ax = (cP[:, None, :] + cN[:, None, :] * (L * lift)[:, None, None] * np.sin(t * math.pi / 2)[None, :, None]
      + flow[:, None, :] * (L * (1 - lift * 0.5))[:, None, None] * (t ** 1.6)[None, :, None]
      + np.array([0, 0, -1.0])[None, None, :] * (L * (0.1 + 0.25 * fringe))[:, None, None] * (t ** 2)[None, :, None])
tang = norm(np.gradient(ax, axis=1))
u0 = norm(np.cross(tang, flow[:, None, :] + np.array([0.13, 0.07, 0.21])))
v0 = np.cross(tang, u0)

# ---------------------------------------------------------------- strands
c = clump
off = P - cP[c]
off -= N * (off * N).sum(1, keepdims=True)
ph = phase[c][:, None] + hand[c][:, None] * 2 * math.pi * (L[c] / pitch[c])[:, None] * t[None] + rng.normal(0, 0.35, (NSTR, 1))
rad = R[c][:, None] * smooth(t, 0.0, 0.22)[None] * (0.8 + 0.4 * rng.random((NSTR, 1)))
ls = (0.85 + 0.3 * rng.random(NSTR))                      # per-strand length jitter
ts = np.minimum(t[None] * ls[:, None], 1.0)
idx = np.clip(ts * (KP - 1), 0, KP - 1)
i0 = np.floor(idx).astype(int); i1 = np.minimum(i0 + 1, KP - 1); fr = (idx - i0)[..., None]
def samp(arr):
    a = arr[c]
    return np.take_along_axis(a, i0[..., None].repeat(3, 2), 1) * (1 - fr) + np.take_along_axis(a, i1[..., None].repeat(3, 2), 1) * fr
axs, us, vs = samp(ax), samp(u0), samp(v0)
pos = axs + off[:, None, :] * (1 - 0.7 * t[None, :, None]) \
    + (np.cos(ph)[..., None] * us + np.sin(ph)[..., None] * vs) * rad[..., None]
pos += rng.normal(0, 0.00035, pos.shape) * t[None, :, None]          # frizz
pos[:, 0] = P                                                          # exact roots on the scalp
# keep every point outside the skull
flat = pos.reshape(-1, 3)
sd, loc, nn = B.signed(flat)
minoff = 0.0012
bad = sd < minoff
flat[bad] = loc[bad] + nn[bad] * minoff
pos = flat.reshape(NSTR, KP, 3)
pos[:, 0] = P - N * 0.0004
print('pushed out', int(bad.sum()), 'of', len(flat))

hc = bpy.data.hair_curves.new('HAIR_Curly')
hc.add_curves([KP] * NSTR)
hc.attributes['position'].data.foreach_set('vector', pos.astype(np.float32).ravel())
topS = smooth(P[:, 2], 1.778, 1.832)[:, None]
radius = (0.00016 * (1 + 0.5 * (1 - topS)) * (1 - 0.6 * t[None]) * (0.8 + 0.4 * rng.random((NSTR, 1)))).astype(np.float32)
ra = hc.attributes.get('radius') or hc.attributes.new('radius', 'FLOAT', 'POINT')
ra.data.foreach_set('value', radius.ravel())
# per-strand random value for material variation
sa = hc.attributes.new('strand_rand', 'FLOAT', 'CURVE'); sa.data.foreach_set('value', rng.random(NSTR).astype(np.float32))
hob = bpy.data.objects.new('CH_Hair', hc)
coll('02_HAIR').objects.link(hob)
bone_parent(hob, 'head')

# ---------------------------------------------------------------- eyebrow hairs (on top of the textured brow card)
eb = bpy.data.objects['CH_Eyebrows_Card']
img = [n.image for n in eb.data.materials[0].node_tree.nodes if n.type == 'TEX_IMAGE'][0]
w, h = img.size
px = np.array(img.pixels[:], np.float32).reshape(h, w, 4)
me = eb.data
me.calc_loop_triangles()
ev = mesh_co(eb, True)
uvl = me.uv_layers.active.data
tri_v = np.array([lt.vertices[:] for lt in me.loop_triangles])
tri_l = np.array([lt.loops[:] for lt in me.loop_triangles])
uv = np.array([uvl[i].uv[:] for i in range(len(uvl))])
A, Bv, Cv = ev[tri_v[:, 0]], ev[tri_v[:, 1]], ev[tri_v[:, 2]]
area = 0.5 * np.linalg.norm(np.cross(Bv - A, Cv - A), axis=1)
NB = 30000
ti = rng.choice(len(tri_v), NB, p=area / area.sum())
r1, r2 = np.sqrt(rng.random(NB)), rng.random(NB)
bc = np.stack([1 - r1, r1 * (1 - r2), r1 * r2], 1)
bp = (ev[tri_v[ti]] * bc[:, :, None]).sum(1)
buv = (uv[tri_l[ti]] * bc[:, :, None]).sum(1)
a = px[np.clip((buv[:, 1] % 1) * h, 0, h - 1).astype(int), np.clip((buv[:, 0] % 1) * w, 0, w - 1).astype(int), 3]
ok = rng.random(NB) < np.clip((a - 0.25) * 1.6, 0, 1) * 0.5
bp = bp[ok][:1400]
print('brow hairs', len(bp))
sd, loc, bn = B.signed(bp)
side = np.sign(bp[:, 0])
# brow hairs point toward the temple and slightly up, the inner ones more upward
inner = smooth(-np.abs(bp[:, 0]), -0.035, -0.015)
dirv = norm(np.stack([side * (1 - 0.6 * inner), -0.05 * np.ones(len(bp)), 0.35 + 0.8 * inner], 1))
dirv = norm(dirv - bn * (dirv * bn).sum(1, keepdims=True))
KB = 6
tb = np.linspace(0, 1, KB)
lb = (0.0055 + 0.004 * rng.random(len(bp)))
bpos = loc[:, None] + bn[:, None] * (0.0004 + 0.0007 * np.sin(tb * math.pi))[None, :, None] + dirv[:, None] * (lb[:, None] * tb[None])[..., None]
bpos += rng.normal(0, 0.0003, bpos.shape) * tb[None, :, None]
hb = bpy.data.hair_curves.new('HAIR_Brows')
hb.add_curves([KB] * len(bp))
hb.attributes['position'].data.foreach_set('vector', bpos.astype(np.float32).ravel())
ra = hb.attributes.get('radius') or hb.attributes.new('radius', 'FLOAT', 'POINT')
ra.data.foreach_set('value', np.tile(0.00007 * (1 - 0.6 * tb), len(bp)).astype(np.float32))
bob = bpy.data.objects.new('CH_Eyebrows_Hair', hb)
coll('02_HAIR').objects.link(bob)
bone_parent(bob, 'head')

# scalp darkening attribute on the body (used by the skin shader under the hair)
d = B.co - C
al = np.arctan2(np.abs(d[:, 0]), -d[:, 1])
zz = np.interp(al, K[:, 0], K[:, 1])
sc = smooth(B.co[:, 2] - zz, -0.004, 0.01) * (B.w('head') > 0.5) * (1 - ((np.abs(B.co[:, 0]) > 0.079) & (B.co[:, 2] < 1.765) & (B.co[:, 1] > -0.07) & (B.co[:, 1] < -0.02)))
add_attr(B.ob.data, 'scalp', sc)
bpy.data.objects[RIG].data.pose_position = 'POSE'
bpy.ops.wm.save_as_mainfile(filepath='../out/char_b1.blend')
print('B1 saved %.1f s' % (time.time() - t0))
