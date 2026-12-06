"""Stage B3 - tank top and loose black jeans built from the body surface (so they follow its anatomy), then
detailed: ribbed tank with bindings + hem stitching; jeans with baggy wide legs that stack over the sneakers,
waistband, belt loops, brown leather belt with buckle, fly J-stitch, front scoop pockets, coin pocket, yoke,
back patch pockets, thigh patch pocket, side seams, inseams, hems, rivets and button - all real geometry.
Skins everything, hides the body under the clothes with a Mask modifier. Saves char_b3.blend."""
import bpy, bmesh, sys, time, math, numpy as np
sys.path.insert(0, '.')
from cu import *
t0 = time.time()
bpy.ops.wm.open_mainfile(filepath='../out/char_b2.blend')
B = Body()
co, nr = B.co, B.nrm
x, y, z = co[:, 0], co[:, 1], co[:, 2]
ARM = B.wlike('upperarm', 'lowerarm', 'wrist', 'finger', 'metacarpal')
FOOT = B.wlike('foot', 'toe')
ST = 0.030
SHOES = Surf.from_objects([o for o in bpy.data.objects if o.name.startswith('CH_Shoe_') and ('Upper' in o.name or 'Sole' in o.name or 'Tongue' in o.name or 'Laces' in o.name)])

def relax(V, F, fixed, iters, fac, body_off=None):
    bi = boundary_info(len(V), F)
    adj = (len(V), bi[2])
    fixed = fixed | bi[1]          # a free boundary would shrink and scallop under Laplacian smoothing
    for _ in range(iters):
        A = lap_avg(V, adj)
        V = np.where(fixed[:, None], V, V + (A - V) * fac)
    return V

def keep_outside(V, off):
    sd, loc, nn = B.signed(V)
    bad = sd < off
    V = V.copy(); o_ = np.broadcast_to(np.asarray(off, float), (len(V),)); V[bad] = loc[bad] + nn[bad] * o_[bad][:, None]
    return V

def smooth_boundary(V, F, iters=12, fac=0.5, reproj=None):
    bed, bv, _ = boundary_info(len(V), F)
    nbE = np.array(bed)
    for _ in range(iters):
        S = np.zeros_like(V); c = np.zeros(len(V))
        np.add.at(S, nbE[:, 0], V[nbE[:, 1]]); np.add.at(S, nbE[:, 1], V[nbE[:, 0]])
        np.add.at(c, nbE[:, 0], 1); np.add.at(c, nbE[:, 1], 1)
        m = bv & (c > 0)
        V[m] = V[m] + (S[m] / c[m, None] - V[m]) * fac
        if reproj is not None:
            V[m] = reproj(V[m])
    return V

BE = boundary_info(len(co), B.polys)[2]
BNB = [[] for _ in range(len(co))]
for a_, b_ in BE: BNB[a_].append(b_); BNB[b_].append(a_)
def snap_iso(V, F, src, f):
    """Move each boundary vertex onto the f=0 iso-line along its body edges to excluded neighbours."""
    bed, bv, _ = boundary_info(len(V), F)
    V = V.copy()
    for i in np.where(bv)[0]:
        b = src[i]; fb = f[b]
        pts = []
        for u in BNB[b]:
            if f[u] <= 0 < fb:
                t = fb / (fb - f[u]); pts.append(co[b] + (co[u] - co[b]) * t)
        if pts:
            V[i] = np.mean(pts, 0)
    return V

def onbody(P):
    loc, nn, t, bc = B.nearest(P)
    return loc

def uv_cyl(me, center_xy, seam_dir=(0, 1)):
    li = np.empty(len(me.loops), 'i'); me.loops.foreach_get('vertex_index', li)
    V = mesh_co_me(me)
    th = np.arctan2(V[:, 0] - center_xy[0], -(V[:, 1] - center_xy[1])) / (2 * math.pi)
    uv = np.zeros((len(li), 2))
    for p in me.polygons:
        ids = list(range(p.loop_start, p.loop_start + p.loop_total))
        u = th[li[ids]]
        if u.max() - u.min() > 0.5:
            u = np.where(u < 0, u + 1, u)
        uv[ids, 0] = u + 0.5
        uv[ids, 1] = V[li[ids], 2]
    l = me.uv_layers.new(name='UVMap'); l.data.foreach_set('uv', uv.astype(np.float32).ravel())

def mesh_co_me(me):
    c = np.empty(len(me.vertices) * 3, 'f'); me.vertices.foreach_get('co', c); return c.reshape(-1, 3).astype(float)

# ================================================================= TANK TOP
yt = smooth(y, -0.07, 0.03)                      # 0 front .. 1 back
zlow = 1.455 + (1.500 - 1.455) * yt          # back neckline sits at the base of the neck
ax_ = 0.080
f_neck = np.where(np.abs(x) < ax_, zlow + (1.605 - zlow) * (np.abs(x) / ax_) ** 2.2 - z, 0.2)
xa = 0.134 + (0.188 - 0.134) * np.clip((1.575 - z) / (1.575 - 1.29), 0, 1) ** 2.6
f_arm = np.where(z > 1.29, xa - np.abs(x), 0.2)
hem = 0.944 + 0.056 * smooth(y, -0.06, 0.06)
f_hem = z - hem
f_tank = np.minimum.reduce([f_neck, f_arm, f_hem, (0.35 - ARM) * 0.05, (1.615 - z)])
in_tank = f_tank > 0
kf = [all(in_tank[list(p)]) for p in B.polys]
V, F, src_t = submesh(co, B.polys, kf)
print('tank faces', len(F), 'verts', len(V))
V = snap_iso(V, F, src_t, f_tank)
V = smooth_boundary(V, F, 6, 0.4, onbody)
fixed = np.zeros(len(V), bool)
V = relax(V, F, fixed, 2, 0.3); V = onbody(V)
sd, loc, nn = B.signed(V)
zz = V[:, 2]
off = 0.0042 + 0.018 * smooth(1.12 - zz, 0, 0.12) + 0.002 * smooth(zz, 1.25, 1.45) * 0
V = loc + nn * off[:, None]
V = relax(V, F, fixed, 3, 0.35)
V = keep_outside(V, (0.0042 + 0.018 * smooth(1.12 - V[:, 2], 0, 0.12)))
tank = new_mesh('CH_TankTop', V, F, '03_CLOTHING')
shade_smooth(tank)
bed, bv, _ = boundary_info(len(V), F)
# binding attribute: distance to the nearest boundary vertex (rib binding at neck/armholes, hem band)
from mathutils.kdtree import KDTree
kd = KDTree(int(bv.sum()))
for i in np.where(bv)[0]: kd.insert(Vector(V[i]), int(i))
kd.balance()
dist_b = np.array([kd.find(Vector(p))[2] for p in V])
add_attr(tank.data, 'edge_dist', dist_b)
uv_cyl(tank.data, (0, -0.01))
# hem/binding stitching: offset each boundary loop inward along the surface
loops = loops_from_edges(bed)
nb = [[] for _ in range(len(V))]
for f in F:
    for a, b in zip(f, f[1:] + f[:1]): nb[a].append(b); nb[b].append(a)
def tris_of(F):
    out = []
    for f in F:
        for k in range(1, len(f) - 1): out.append([f[0], f[k], f[k + 1]])
    return out
TS = Surf(V, tris_of(F))
paths = []
for lp in loops:
    P = V[lp]
    inn = np.array([V[[n for n in nb[i] if not bv[n]] or [i]].mean(0) - V[i] for i in lp])
    T_ = norm(np.roll(P, -1, 0) - np.roll(P, 1, 0)); Nn = TS.normals(P)
    d_in = norm(np.cross(Nn, T_)); d_in *= np.sign((d_in * inn).sum(1))[:, None]
    hem_l = (P[:, 2].mean() < 1.1)
    for dd in ((0.016, 0.022) if hem_l else (0.0095,)):
        Q = P + d_in * dd
        Q, _ = TS.nearest(Q)
        Q = np.vstack([Q, Q[:1]])
        paths.append(Q)
Vs, Fs = dashes(paths, TS.normals, r=0.00028, dash=0.0022, gap=0.0012, lift=0.0007)
tst = new_mesh('CH_TankTop_Stitch', Vs, Fs, '03_CLOTHING')
s_ = tank.modifiers.new('Solidify', 'SOLIDIFY'); s_.thickness = 0.0016; s_.offset = 0; s_.use_even_offset = False; s_.use_rim = True
tank_faces_src = set(np.array(B.polys, dtype=object)[np.array(kf)].tolist()) if False else None

# ================================================================= JEANS
waist = 0.986 + 0.037 * smooth(y, -0.06, 0.06)
in_j = (z <= waist) & (z >= 0.215) & (FOOT < 0.3) & (ARM < 0.1) & (np.abs(x) < 0.33)
kj = [all(in_j[list(p)]) for p in B.polys]
V, F, src_j = submesh(co, B.polys, kj)
print('jeans faces', len(F), 'verts', len(V))
f_j = np.minimum.reduce([waist - z, z - 0.215, (0.3 - FOOT) * 0.05, (0.1 - ARM) * 0.05])
V = snap_iso(V, F, src_j, f_j)
V = smooth_boundary(V, F, 4, 0.4, onbody)
bones = {b.name: b for b in bpy.data.objects[RIG].data.bones}
def leg_axis(zq, side):
    s = '.L' if side > 0 else '.R'
    pts = np.array([bones['upperleg01' + s].head_local[:], bones['lowerleg01' + s].head_local[:], bones['foot' + s].head_local[:]])
    pts = pts[::-1]
    return np.stack([np.interp(zq, pts[:, 2], pts[:, 0]), np.interp(zq, pts[:, 2], pts[:, 1])], -1)
side = np.where(V[:, 0] >= 0, 1.0, -1.0)
zz = V[:, 2]
A = np.where(side[:, None] > 0, leg_axis(zz, 1), leg_axis(zz, -1))
r = V[:, :2] - A; rl = np.linalg.norm(r, axis=1); rh = r / np.maximum(rl, 1e-9)[:, None]
R = np.interp(zz, [0.0, 0.25, 0.55, 0.75, 0.86], [0.110, 0.110, 0.114, 0.124, 0.132])
leg = A + rh * np.maximum(rl + 0.006, R)[:, None]
sd, loc, nn = B.signed(V)
hip_off = 0.0045 + 0.007 * smooth(waist[src_j] - zz, 0.04, 0.1)
hipP = loc + nn * hip_off[:, None]
tl = smooth(0.93 - zz, 0.0, 0.13)
newV = hipP.copy()
newV[:, :2] = hipP[:, :2] * (1 - tl[:, None]) + leg * tl[:, None]
newV[:, 0] = np.where(side > 0, np.maximum(newV[:, 0], 0.0045 * tl + newV[:, 0] * (1 - tl) * 0 + (newV[:, 0] * (1 - tl))), newV[:, 0])
newV[:, 0] = np.where(side > 0, np.maximum(newV[:, 0], 0.0045), np.minimum(newV[:, 0], -0.0045)) * (tl > 0.02) + newV[:, 0] * (tl <= 0.02)
V = newV
bed, bv, allE = boundary_info(len(V), F)
top_ring = bv & (V[:, 2] > 0.8)
bot_ring = bv & (V[:, 2] < 0.4)
V = relax(V, F, top_ring, 8, 0.45)
V = keep_outside(V, 0.0042)
# ---- extend each leg down over the shoes (hem stacking)
loops = [lp for lp in loops_from_edges(bed) if V[lp, 2].mean() < 0.4]
NE = 16
Vx = [V]; Fx = list(F); base = len(V)
hem_rings = []
ext_index = []
for lp in loops:
    sgn = 1.0 if V[lp, 0].mean() > 0 else -1.0
    P0 = V[lp]
    a0 = leg_axis(P0[:, 2], sgn)
    rr = P0[:, :2] - a0
    # hem height: drop to the floor, but rest on the shoe where it is underneath
    O = np.c_[P0[:, :2] + rr * 0.04, np.full(len(lp), 0.25)]
    H, Nh = SHOES.ray(O, np.array([[0, 0, -1.0]]))
    hz = np.where(np.isnan(H[:, 2]), -ST + 0.014, H[:, 2] + 0.006)
    hz = np.maximum(hz, -ST + 0.014)
    # smooth the hem height around the loop
    for _ in range(6):
        hz = 0.5 * hz + 0.25 * (np.roll(hz, 1) + np.roll(hz, -1))
    rings = []
    for k in range(1, NE + 1):
        t = k / NE
        zk = P0[:, 2] * (1 - t) + hz * t
        ak = leg_axis(zk, sgn)
        flare = 1 + 0.06 * t
        Pk = np.c_[ak + rr * flare, zk]
        rings.append(Pk)
    for k, Pk in enumerate(rings):
        Vx.append(Pk)
        ext_index.append(np.arange(len(lp)) + base + k * len(lp))
    prev = np.array(lp)
    n = len(lp)
    for k in range(NE):
        cur = base + k * n + np.arange(n)
        for i in range(n):
            j = (i + 1) % n
            Fx.append([prev[i], prev[j], cur[j], cur[i]])
        prev = cur
    hem_rings.append((base + (NE - 1) * n + np.arange(n), base + (NE - 3) * n + np.arange(n)))
    base += NE * n
V = np.concatenate(Vx); F = Fx
# orientation: faces created from the body follow body winding; check extension faces against outward direction
# stacking folds near the ankle: rings of bulges with a diagonal phase
side = np.where(V[:, 0] >= 0, 1.0, -1.0)
A = np.where(side[:, None] > 0, leg_axis(V[:, 2], 1), leg_axis(V[:, 2], -1))
r = V[:, :2] - A; rl = np.linalg.norm(r, axis=1); th = np.arctan2(r[:, 1], r[:, 0] * side)
zone = 1 - smooth(V[:, 2], 0.12, 0.42)
wave = (np.sin((V[:, 2] / 0.05) * 2 * math.pi + 1.7 * th + side + 0.8 * np.sin(2.3 * th)) * (0.005 + 0.004 * np.sin(th * 2 + side)) * zone
        + np.sin(th * 3 + V[:, 2] * 40) * 0.003 * zone + np.sin(th * 5 - V[:, 2] * 23) * 0.002 * zone)
V[:, :2] = A + (r / np.maximum(rl, 1e-9)[:, None]) * (rl + wave)[:, None]
bed, bv, allE = boundary_info(len(V), F)
top_ring = bv & (V[:, 2] > 0.8)
V = relax(V, F, top_ring, 3, 0.3)
V = keep_outside(V, 0.004)
jeans = new_mesh('CH_Jeans', V, F, '03_CLOTHING')
bm = bmesh.new(); bm.from_mesh(jeans.data); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(jeans.data); bm.free()
# make the normals point away from the body
me = jeans.data
pn = np.array([p.normal[:] for p in me.polygons]); pc = np.array([p.center[:] for p in me.polygons])
sd, loc, nn = B.signed(pc[:200])
if ((pn[:200] * nn).sum(1) < 0).mean() > 0.5:
    for p in me.polygons: p.flip()
shade_smooth(jeans)
Vj = V
uv_cyl(jeans.data, (0, 0.0))
# wear map for the shader: front thighs, knees, seat and hem edges fade on washed black denim
fr = smooth(-(V[:, 1] - A[:, 1]) / np.maximum(rl, 1e-6), 0.2, 0.9)
wear = 0.6 * fr * (smooth(V[:, 2], 0.45, 0.6) * (1 - smooth(V[:, 2], 0.8, 0.9)) + 0.6 * np.exp(-((V[:, 2] - 0.52) / 0.06) ** 2)) \
    + 0.35 * smooth(V[:, 2], 0.85, 0.9) * (1 - smooth(V[:, 2], 0.95, 0.97)) * smooth(V[:, 1], 0.0, 0.08)
add_attr(jeans.data, 'wear', np.clip(wear, 0, 1))
JS = Surf.from_objects([jeans], eval_rest=False)
s_ = jeans.modifiers.new('Solidify', 'SOLIDIFY'); s_.thickness = 0.0024; s_.offset = 0; s_.use_even_offset = False; s_.use_rim = True

# ----------------------------------------------------------------- waistband, belt, loops
def ring_points(zf, off, n=128, yc=-0.005):
    th = np.linspace(-math.pi, math.pi, n + 1)[:-1]
    d = np.stack([np.sin(th), -np.cos(th), np.zeros(n)], 1)
    zq = zf(th)
    O = np.c_[d[:, :2] * 0.4 + np.array([0, yc]), zq]
    H, N = JS.ray(O, -d)
    miss = np.isnan(H[:, 0])
    miss |= ~(((np.nan_to_num(H[:, :2]) - np.array([0, yc])) * d[:, :2]).sum(1) > 0.02)
    if miss.any():
        ok_ = np.where(~miss)[0]; bad_ = np.where(miss)[0]
        for k in range(3):
            H[bad_, k] = np.interp(bad_, ok_, H[ok_, k], period=n)
        L_, N_ = JS.nearest(H[bad_] + d[bad_] * 0.01)
        H[bad_] = np.maximum(0, ((H[bad_] - L_) * N_).sum(1))[:, None] * N_ * 0 + H[bad_]
        N[bad_] = N_
    return H + N * off * np.sign((N * d).sum(1))[:, None], th
# the waistband follows the real top edge of the jeans
_bed = boundary_info(len(Vj), F)[0]
_top = [lp for lp in loops_from_edges(_bed) if Vj[lp, 2].mean() > 0.8][0]
_T = Vj[_top]; _th = np.arctan2(_T[:, 0], -(_T[:, 1] + 0.005)); _o = np.argsort(_th)
_T, _th = _T[_o], _th[_o]
def top_z(th):
    return np.interp(th, _th, _T[:, 2] - 0.003, period=2 * math.pi)
def band_ring(f, off, n=128):
    th = np.linspace(-math.pi, math.pi, n + 1)[:-1]
    P = np.stack([np.interp(th, _th, _T[:, k], period=2 * math.pi) for k in range(3)], 1)
    P[:, 2] -= 0.003 + WB * f
    d = np.stack([np.sin(th), -np.cos(th), np.zeros(n)], 1)
    for _ in range(2):
        L_, N_ = JS.nearest(P + d * 0.004)
        P = L_
    N_ = N_ * np.sign((N_ * d).sum(1))[:, None]
    return P + N_ * off, th
WB = 0.040
rows = [band_ring(f, 0.0018)[0] for f in (0.0, 0.33, 0.66, 1.0)]
n = len(rows[0])
Vb = np.concatenate(rows); Fb = [[r * n + i, r * n + (i + 1) % n, (r + 1) * n + (i + 1) % n, (r + 1) * n + i] for r in range(3) for i in range(n)]
band = new_mesh('CH_Jeans_Waistband', Vb, Fb, '03_CLOTHING'); shade_smooth(band)
s_ = band.modifiers.new('Solidify', 'SOLIDIFY'); s_.thickness = 0.003; s_.offset = 1; s_.use_rim = True
BS = Surf(Vb, [t for f in Fb for t in ([f[0], f[1], f[2]], [f[0], f[2], f[3]])])
# belt (brown leather) sits on the band
BH = 0.034
belt_rows = []
for f in (0.08, 0.5, 0.92):
    P, th = band_ring(f, 0.0018 + 0.0032 + 0.0006)
    belt_rows.append(P)
# open the belt at the front for the buckle
keepi = np.where(np.abs(th) > 0.11)[0]
order = np.r_[keepi[th[keepi] > 0], keepi[th[keepi] < 0]]
Vbl = np.concatenate([r[order] for r in belt_rows]); m_ = len(order)
Fbl = [[r * m_ + i, r * m_ + i + 1, (r + 1) * m_ + i + 1, (r + 1) * m_ + i] for r in range(2) for i in range(m_ - 1)]
belt = new_mesh('CH_Belt', Vbl, Fbl, '04_ACCESSORIES'); shade_smooth(belt)
s_ = belt.modifiers.new('Solidify', 'SOLIDIFY'); s_.thickness = 0.0035; s_.offset = 1; s_.use_rim = True
# buckle: rectangular frame + prong at the front centre
fc, _ = band_ring(0.5, 0.0018 + 0.0032 + 0.0045, n=360)
c0 = fc[180]; th0 = 0.0
bx, bz = 0.026, 0.023
frame = [c0 + np.array([sx * bx, 0, sz * bz]) for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
fp = []
for i in range(4):
    a, b2 = frame[i], frame[(i + 1) % 4]
    fp += [a + (b2 - a) * t for t in np.linspace(0, 1, 6)[:-1]]
hw = []
hw.append(tube(fp, 0.0024, 8, closed=True, up=(0, -1, 0)))
hw.append(tube([c0 + np.array([-bx, -0.002, 0]), c0 + np.array([bx * 0.25, -0.004, 0])], 0.0013, 6))
# rivets and button
def rivet(P, Nn, r=0.0032, h=0.0018):
    if np.isnan(P).any() or np.isnan(Nn).any(): return np.zeros((0, 3)), []
    a = norm(np.cross(Nn, (0, 0, 1))); b2 = np.cross(Nn, a)
    ring0 = [P + r * (math.cos(t) * a + math.sin(t) * b2) for t in np.linspace(0, 2 * math.pi, 13)[:-1]]
    V_ = ring0 + [p + Nn * h * 0.7 for p in ring0] + [P + Nn * h]
    n_ = len(ring0); F_ = [[i, (i + 1) % n_, n_ + (i + 1) % n_, n_ + i] for i in range(n_)] + [[n_ + i, n_ + (i + 1) % n_, 2 * n_] for i in range(n_)]
    return np.array(V_), F_
# belt loops
lp_parts = []
for th_l in (-2.45, -1.55, -0.62, 0.62, 1.55, 2.45, math.pi):
    d = np.array([math.sin(th_l), -math.cos(th_l), 0])
    zt = float(top_z(np.array([th_l]))[0])
    zs = np.linspace(zt - WB - 0.008, zt + 0.003, 9)
    O = np.c_[np.tile(d[:2] * 0.4 + np.array([0, -0.005]), (9, 1)), zs]
    H, N = JS.ray(O, np.tile(-d, (9, 1)))
    lift = 0.0018 + 0.0032 + 0.0035 + 0.0012
    prof = np.sin(np.linspace(0, math.pi, 9)) ** 0.25 * lift + 0.0018
    side_v = norm(np.cross(d, (0, 0, 1)))
    Vl, Fl = [], []
    for k in range(9):
        p = H[k] + d * prof[k]
        Vl += [p - side_v * 0.0055, p + side_v * 0.0055]
    for k in range(8):
        Fl.append([2 * k, 2 * k + 1, 2 * k + 3, 2 * k + 2])
    lp_parts.append((np.array(Vl), Fl))
# ----------------------------------------------------------------- stitching and panels from projections
stitches = []
FRONT, BACK = -1, 1
def proj_path(xz, side_, off=0.0009, n=80):
    xz = np.asarray(xz, float)
    P2 = np.c_[xz[:, 0], np.zeros(len(xz)), xz[:, 1]]
    H, N = JS.project(P2, 1, side_, off)
    return H[~np.isnan(H[:, 0])]
def spline(pts, n=60):
    pts = np.asarray(pts, float); t = np.linspace(0, 1, len(pts)); q = np.linspace(0, 1, n)
    from numpy.polynomial import polynomial as Pn
    return np.stack([np.interp(q, t, pts[:, k]) for k in range(pts.shape[1])], 1)
def bez(p0, p1, p2, n=40):
    t = np.linspace(0, 1, n)[:, None]; p0, p1, p2 = map(np.asarray, (p0, p1, p2))
    return (1 - t) ** 2 * p0 + 2 * (1 - t) * t * p1 + t ** 2 * p2
wb_bot = lambda xq: float(top_z(np.array([0.0]))[0]) - WB + 0.001
# fly J stitch (wearer's left = +x), double row
for o in (0.0, 0.0065):
    J = np.vstack([np.c_[np.full(20, 0.036 + o), np.linspace(wb_bot(0) - 0.002, 0.872, 20)], bez((0.036 + o, 0.872), (0.036 + o, 0.838 - o), (0.004, 0.832 - o), 20)])
    stitches.append(proj_path(J, FRONT))
stitches.append(proj_path(np.c_[np.zeros(30) + 0.002, np.linspace(0.832, 0.80, 30)], FRONT))
# front scoop pockets
for sg in (1, -1):
    for o in (0.0, 0.006):
        C = bez((sg * (0.098 - o * 0), wb_bot(0) - 0.001), (sg * (0.112 + o), 0.858 - o), (sg * (0.185), 0.842 - o), 40)
        stitches.append(proj_path(C, FRONT))
    edge = proj_path(bez((sg * 0.098, wb_bot(0) - 0.001), (sg * 0.106, 0.86), (sg * 0.186, 0.846), 50), FRONT, off=0.0012)
    lp_parts.append(tube(edge, 0.0011, 6))
    for P in (edge[0], edge[-1]):
        Nn = JS.normals([P])[0]; lp_parts.append(rivet(P + Nn * 0.0004, Nn)) if False else hw.append(rivet(P + Nn * 0.0004, Nn))
# coin pocket on the wearer's right (-x)
cx0, cx1, cz0, cz1 = -0.142, -0.094, 0.885, wb_bot(0) - 0.001
gx, gz = np.meshgrid(np.linspace(cx0, cx1, 8), np.linspace(cz0, cz1, 7))
coin_P = proj_path(np.c_[gx.ravel(), gz.ravel()], FRONT, off=0.0011)
if len(coin_P) == 56:
    Fc = [[r * 8 + c, r * 8 + c + 1, (r + 1) * 8 + c + 1, (r + 1) * 8 + c] for r in range(6) for c in range(7)]
    lp_parts.append((coin_P, Fc))
for o in (0.0035,):
    stitches.append(proj_path(np.r_[np.c_[np.full(10, cx0 + o), np.linspace(cz1, cz0 + o, 10)], np.c_[np.linspace(cx0 + o, cx1 - o, 14), np.full(14, cz0 + o)], np.c_[np.full(10, cx1 - o), np.linspace(cz0 + o, cz1, 10)]], FRONT, off=0.0024))
    stitches.append(proj_path(np.c_[np.linspace(cx0, cx1, 14), np.full(14, cz1 - 0.008)], FRONT, off=0.0024))
for P2 in ((cx0, cz1 - 0.002), (cx1, cz1 - 0.002)):
    P = proj_path(np.array([P2]), FRONT, off=0.0022)
    if len(P): hw.append(rivet(P[0], JS.normals(P)[0], 0.0026))
# button on the waistband front
P = BS.project(np.array([[0.0, 0, float(top_z(np.array([0.0]))[0]) - 0.003 - WB / 2]]), 1, FRONT, 0.0032)[0]
hw.append(rivet(P[0], np.array([0, -1.0, 0]), 0.0085, 0.003))
# back: yoke, centre seam, patch pockets
for o in (0.0, 0.0065):
    Yk = np.r_[bez((-0.19, 0.925 - o), (-0.09, 0.915 - o), (0.0, 0.895 - o), 30), bez((0.0, 0.895 - o), (0.09, 0.915 - o), (0.19, 0.925 - o), 30)[1:]]
    stitches.append(proj_path(Yk, BACK))
stitches.append(proj_path(np.c_[np.full(40, 0.003), np.linspace(0.97, 0.80, 40)], BACK))
stitches.append(proj_path(np.c_[np.full(40, -0.004), np.linspace(0.97, 0.80, 40)], BACK))
for sg in (1, -1):
    cx = sg * 0.088
    poly = np.array([(cx - 0.068, 0.878), (cx + 0.068, 0.878), (cx + 0.063, 0.758), (cx, 0.732), (cx - 0.063, 0.758)])
    # fill grid clipped to the pentagon (by row interpolation between the edges)
    rowsP = []
    nr_, nc_ = 12, 10
    for i in range(nr_):
        t = i / (nr_ - 1)
        zt = 0.878 + (0.735 - 0.878) * t
        def edgex(sgn):
            if zt >= 0.758:
                return cx + sgn * (0.068 - 0.005 * (0.878 - zt) / 0.12)
            u = (0.758 - zt) / 0.026
            return cx + sgn * 0.063 * (1 - min(u, 0.98))
        xs = np.linspace(edgex(-1), edgex(1), nc_)
        rowsP.append(np.c_[xs, np.full(nc_, zt)])
    G2 = np.concatenate(rowsP)
    Pp = proj_path(G2, BACK, off=0.0011)
    if len(Pp) == nr_ * nc_:
        Fp = [[r * nc_ + c, r * nc_ + c + 1, (r + 1) * nc_ + c + 1, (r + 1) * nc_ + c] for r in range(nr_ - 1) for c in range(nc_ - 1)]
        lp_parts.append((Pp, Fp))
    for o in (0.004, 0.0095):
        sh = poly.copy(); sh[:, 0] = cx + (sh[:, 0] - cx) * (1 - o / 0.068); sh[:2, 1] -= o * 0.4; sh[2:, 1] += o * 0.5
        loopp = np.vstack([sh, sh[:1]])
        dense = np.concatenate([np.linspace(loopp[i], loopp[i + 1], 20)[:-1] for i in range(len(loopp) - 1)] + [loopp[-1:]])
        stitches.append(proj_path(dense, BACK, off=0.0023))
    stitches.append(proj_path(np.c_[np.linspace(cx - 0.066, cx + 0.066, 30), np.full(30, 0.866)], BACK, off=0.0023))
    for P2 in ((cx - 0.066, 0.875), (cx + 0.066, 0.875)):
        P = proj_path(np.array([P2]), BACK, off=0.0021)
        if len(P): hw.append(rivet(P[0], JS.normals(P)[0], 0.0024))
# side seams and inseams per leg, hems
def side_path(sgn, outer, z0, z1, n=120):
    zq = np.linspace(z0, z1, n)
    a = leg_axis(zq, sgn)
    if outer:
        O = np.c_[np.full(n, sgn * 0.7), a[:, 1], zq]; D = np.tile([-sgn, 0, 0], (n, 1))
    else:
        O = np.c_[np.zeros(n), a[:, 1], zq]; D = np.tile([sgn, 0, 0], (n, 1))
    H, N = JS.ray(O, D)
    N = N * np.sign(N[:, 0] * (sgn if outer else -sgn))[:, None]
    P = H + N * 0.001
    return P[~np.isnan(P[:, 0])]
for sgn in (1, -1):
    stitches.append(side_path(sgn, True, 0.92, 0.10))
    s2 = side_path(sgn, True, 0.92, 0.10); stitches.append(s2 + norm(np.cross(JS.normals(s2), (0, 0, 1))) * 0.006)
    stitches.append(side_path(sgn, False, 0.80, 0.10))
    lp_parts.append(tube(side_path(sgn, True, 0.93, 0.08), 0.0011, 5))
for hr, hr2 in hem_rings:
    for frac in (0.55, 0.8):
        ring = Vj[hr] * (1 - frac) + Vj[hr2] * frac
        H_, N_ = JS.nearest(ring)
        stitches.append(np.vstack([H_ + N_ * 0.0012, (H_ + N_ * 0.0012)[:1]]))
# thigh patch pocket on the left leg (outer side, as in the side view of the reference)
sgn = 1
zs = np.linspace(0.50, 0.665, 9)
a = leg_axis(zs, sgn)
gy = np.linspace(-0.058, 0.058, 8)
rowsP = [np.c_[np.full(8, sgn * 0.7), a[i, 1] + gy, np.full(8, zs[i])] for i in range(9)]
O = np.concatenate(rowsP); H, N = JS.ray(O, np.tile([-sgn, 0, 0], (len(O), 1)))
if not np.isnan(H).any():
    N = N * np.sign(N[:, 0] * sgn)[:, None]
    Pp = H + N * 0.0013
    lp_parts.append((Pp, [[r * 8 + c, r * 8 + c + 1, (r + 1) * 8 + c + 1, (r + 1) * 8 + c] for r in range(8) for c in range(7)]))
    G3 = Pp.reshape(9, 8, 3)
    inset = lambda g: g + 0
    border = np.concatenate([G3[0, :], G3[:, -1], G3[-1, ::-1], G3[::-1, 0]])
    stitches.append(border + N[:len(border)] * 0.0009)
    stitches.append(G3[-2, :] + N[:8] * 0.0012)
Vs, Fs = dashes([s for s in stitches if len(s) > 3], JS.normals, r=0.00042, dash=0.003, gap=0.0016, lift=0.0006)
jst = new_mesh('CH_Jeans_Stitch', Vs, Fs, '03_CLOTHING')
lp_parts = [pp for pp in lp_parts if len(pp[0]) and not np.isnan(np.asarray(pp[0])).any()]
Vd, Fd = merge(lp_parts)
det = new_mesh('CH_Jeans_Details', Vd, Fd, '03_CLOTHING'); shade_smooth(det)
s_ = det.modifiers.new('Solidify', 'SOLIDIFY'); s_.thickness = 0.0014; s_.offset = 1
hw = [pp for pp in hw if len(pp[0]) and not np.isnan(np.asarray(pp[0])).any()]
Vh, Fh = merge(hw)
hwo = new_mesh('CH_Jeans_Hardware', Vh, Fh, '04_ACCESSORIES'); shade_smooth(hwo)

# ================================================================= skinning
for ob in (tank, tst):
    transfer_weights(ob, B)
for ob in (jeans,):
    transfer_weights(ob, B, only=('root', 'spine', 'pelvis', 'upperleg', 'lowerleg'))
JB = Body('CH_Jeans')
for ob in (jst, det, band, belt, hwo):
    transfer_weights(ob, JB)
# ================================================================= body mask: hide skin fully covered by clothes
nv = len(co)
cov = np.zeros(nv, bool)
for keep, src in ((kf, None), (kj, None)):
    vs = np.zeros(nv, bool)
    inside = np.ones(nv, bool)
    for p, k in zip(B.polys, keep):
        if not k:
            for v in p: inside[v] = False
    cov |= inside & np.isin(np.arange(nv), np.array([v for p, k in zip(B.polys, keep) if k for v in p]))
# erode 2 rings so no skin hole shows at garment edges
adjE = boundary_info(nv, B.polys)[2]
for _ in range(2):
    bad = np.zeros(nv, bool)
    a_, b_ = adjE[:, 0], adjE[:, 1]
    bad[a_[~cov[b_]]] = True; bad[b_[~cov[a_]]] = True
    cov &= ~bad
cov |= (FOOT > 0.2) | (z < 0.22)
g = B.ob.vertex_groups.get('HIDE_under_clothes') or B.ob.vertex_groups.new(name='HIDE_under_clothes')
g.add(np.where(cov)[0].tolist(), 1.0, 'REPLACE')
mm = B.ob.modifiers.new('Mask_Clothes', 'MASK'); mm.vertex_group = g.name; mm.invert_vertex_group = True
print('hidden body verts', int(cov.sum()), 'of', nv)
bpy.ops.wm.save_as_mainfile(filepath='../out/char_b3.blend')
print('B3 saved %.1f s' % (time.time() - t0))
