"""Stage B4 - jewelry and watch as separate editable objects: silver curb/cable chain with a beveled Latin cross
pendant and bail, a three-hand watch on the left wrist (case, fluted bezel, domed crystal, dial, indices, hands,
crown, lugs, 3-link bracelet) and a fine silver chain bracelet on the right wrist. Saves char_b4.blend."""
import bpy, bmesh, sys, time, math, numpy as np
sys.path.insert(0, '.')
from cu import *
t0 = time.time()
bpy.ops.wm.open_mainfile(filepath='../out/char_b3.blend')
B = Body()
rig = bpy.data.objects[RIG]
bones = rig.data.bones
SURF = Surf.from_objects([bpy.data.objects['CH_TankTop'], bpy.data.objects['CH_Body']])

def oval_link(c, t, u, Lk, Wk, r, n=14, m=6):
    """Oval torus link centred at c, long axis t, plane spanned by t and u."""
    v = np.cross(t, u)
    V, F = [], []
    for i in range(n):
        a = 2 * math.pi * i / n
        # stadium-ish oval centreline
        p = c + t * (Lk / 2 - r) * math.cos(a) + u * (Wk / 2 - r) * math.sin(a)
        dp = norm(-t * (Lk / 2 - r) * math.sin(a) + u * (Wk / 2 - r) * math.cos(a))
        nn = np.cross(dp, v)
        for j in range(m):
            b = 2 * math.pi * j / m
            V.append(p + r * (math.cos(b) * nn + math.sin(b) * v))
    for i in range(n):
        for j in range(m):
            i2, j2 = (i + 1) % n, (j + 1) % m
            F.append([i * m + j, i * m + j2, i2 * m + j2, i2 * m + j])
    return np.array(V), F

def chain(path, pitch, Lk, Wk, r, normals, closed=True):
    P, s = resample(np.vstack([path, path[:1]]) if closed else path, pitch)
    T = norm(np.roll(P, -1, 0) - np.roll(P, 1, 0)) if closed else norm(np.gradient(P, axis=0))
    N = normals(P)
    parts = []
    for i, (p, t, nn) in enumerate(zip(P, T, N)):
        u = norm(nn - t * np.dot(nn, t))
        if i % 2: u = np.cross(t, u)
        c = p + nn * (r * 1.4 if i % 2 == 0 else Wk / 2)
        parts.append(oval_link(c, t, u, Lk, Wk, r))
    return merge(parts), P

# ================================================================= necklace
psi = np.linspace(-math.pi, math.pi, 361)[:-1]
d = np.stack([np.sin(psi), -np.cos(psi), np.zeros(len(psi))], 1)
zc = 1.578 - 0.152 * np.maximum(0, np.cos(psi)) ** 1.5
ax = np.array([0, -0.012])
O = np.c_[ax + d[:, :2] * 0.4, zc]
H, N = SURF.ray(O, -d)
ok = ~np.isnan(H[:, 0])
H, N, psi_ok = H[ok], N[ok], psi[ok]
N = N * np.sign((N * d[ok]).sum(1))[:, None]
path = H + N * 0.0016
for _ in range(20):
    path = 0.5 * path + 0.25 * (np.roll(path, 1, 0) + np.roll(path, -1, 0))
path, _ = SURF.nearest(path)
_, Nn = SURF.nearest(path)
Nn = Nn * np.sign((Nn * np.c_[path[:, 0], path[:, 1] - ax[1], np.zeros(len(path))]).sum(1))[:, None]
path = path + Nn * 0.0017
def nfun(P):
    L_, N_ = SURF.nearest(P)
    return N_ * np.sign((N_ * np.c_[P[:, 0], P[:, 1] - ax[1], np.zeros(len(P))]).sum(1))[:, None]
(Vc, Fc), links = chain(path, 0.0042, 0.0062, 0.0040, 0.00062, nfun)
neck = new_mesh('CH_Necklace_Chain', Vc, Fc, '04_ACCESSORIES'); shade_smooth(neck)
# pendant: bail + Latin cross at the lowest front point
k = np.argmin(path[:, 2] + 10 * (path[:, 1] > 0))
top = path[k]
nrm = nfun(top[None])[0]
upv = norm(np.array([0, 0, 1.0]) - nrm * nrm[2])
rgt = np.cross(upv, nrm)
bail_c = top - upv * 0.0035 + nrm * 0.0006
bail = [bail_c + 0.0032 * (math.cos(a) * upv + math.sin(a) * nrm) for a in np.linspace(0, 2 * math.pi, 17)[:-1]]
Vb, Fb = tube(bail, 0.0008, 8, closed=True)
# cross outline in (right, up) plane
H_, W_, bw, arm_y = 0.036, 0.024, 0.0058, -0.011
hb, hw = bw / 2, W_ / 2
outl = [(-hb, 0), (hb, 0), (hb, arm_y + hb), (hw, arm_y + hb), (hw, arm_y - hb), (hb, arm_y - hb), (hb, -H_), (-hb, -H_),
        (-hb, arm_y - hb), (-hw, arm_y - hb), (-hw, arm_y + hb), (-hb, arm_y + hb)]
origin = bail_c - upv * 0.0034
def cross_solid(scale, thick, lift):
    bm = bmesh.new()
    vs = [bm.verts.new(origin + rgt * x * scale + upv * (y * scale + (1 - scale) * arm_y) + nrm * lift) for x, y in outl]
    f = bm.faces.new(vs)
    bmesh.ops.reverse_faces(bm, faces=[f]) if np.dot(np.array(f.normal), nrm) < 0 else None
    ext = bmesh.ops.extrude_face_region(bm, geom=[f])
    nv = [g for g in ext['geom'] if isinstance(g, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, verts=nv, vec=tuple(nrm * thick))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new('tmp'); bm.to_mesh(me); bm.free()
    V = np.array([v.co[:] for v in me.vertices]); F = [list(p.vertices) for p in me.polygons]
    bpy.data.meshes.remove(me)
    return V, F
cs1 = cross_solid(1.0, 0.0022, 0.0)
cs2 = cross_solid(0.80, 0.0008, 0.0021)        # raised inset centre -> bordered cross
Vp, Fp = merge([cs1, cs2, (Vb, Fb)])
pend = new_mesh('CH_Necklace_Cross', Vp, Fp, '04_ACCESSORIES')
bv = pend.modifiers.new('Bevel', 'BEVEL'); bv.width = 0.00045; bv.segments = 2; bv.limit_method = 'ANGLE'
for ob in (neck, pend):
    transfer_weights(ob, B, only=('spine', 'neck', 'clavicle', 'breast', 'shoulder'))

# ================================================================= watch (left wrist)
def wrist_frame(s):
    w = np.array(bones['wrist.' + s].head_local); la = np.array(bones['lowerarm02.' + s].head_local)
    fd = norm(w - la)
    mid = np.array(bones['finger3-1.' + s].head_local)
    across = norm(np.array(bones['finger2-1.' + s].head_local) - np.array(bones['finger5-1.' + s].head_local))
    dn = norm(np.cross(norm(mid - w), across))
    if np.dot(dn, (1 if s == 'L' else -1, 0, 0)) < 0: dn = -dn
    dn = norm(dn - fd * np.dot(dn, fd))
    return w, fd, dn, np.cross(dn, fd)
def section(c, fd, nvec, n=36):
    b = np.cross(fd, nvec)
    ang = np.linspace(0, 2 * math.pi, n + 1)[:-1]
    D = np.array([math.cos(a) * nvec + math.sin(a) * b for a in ang])
    H, N = Surf.ray(BODYS, c + D * 0.12, -D)
    rr = np.linalg.norm(np.nan_to_num(H - c), axis=1)
    rr = np.where(np.isnan(H[:, 0]), np.nanmedian(np.where(np.isnan(H[:, 0]), np.nan, rr)), rr)
    return ang, rr, D
BODYS = Surf(B.co, B.tris)
w, fd, dn, sv = wrist_frame('L')
c = w - fd * 0.030
ang, rr, D = section(c, fd, dn)
r_top = rr[0]
parts = {'case': [], 'metal': [], 'dial': [], 'glass': [], 'hands': []}
cc = c + dn * (r_top + 0.0042)
def disc(center, nvec, u, R, h, n=48, top_dome=0.0):
    v = np.cross(nvec, u)
    V = []
    for zf in (0, h):
        for i in range(n):
            a = 2 * math.pi * i / n
            V.append(center + nvec * zf + R * (math.cos(a) * u + math.sin(a) * v))
    V.append(center); V.append(center + nvec * (h + top_dome))
    F = [[i, (i + 1) % n, n + (i + 1) % n, n + i] for i in range(n)]
    F += [[2 * n, (i + 1) % n, i] for i in range(n)] + [[n + i, n + (i + 1) % n, 2 * n + 1] for i in range(n)]
    return np.array(V), F
u3 = fd                        # 3 o'clock toward the hand
u12 = -sv
parts['case'].append(disc(cc - dn * 0.0042, dn, u3, 0.0196, 0.0092))
# fluted bezel ring
nb, Vz = 72, []
bez_c = cc + dn * 0.0050
v12 = np.cross(dn, u3)
Vbz, Fbz = [], []
for i in range(nb):
    a = 2 * math.pi * i / nb
    fl = 0.0007 * (i % 2)
    radial = math.cos(a) * u3 + math.sin(a) * v12
    for (rad, hz) in ((0.0198 - fl * 0.3, 0.0), (0.0196 - fl, 0.0018), (0.0168, 0.0026), (0.0158, 0.0022)):
        Vbz.append(bez_c + radial * rad + dn * hz)
for i in range(nb):
    i2 = (i + 1) % nb
    for j in range(3):
        Fbz.append([i * 4 + j, i2 * 4 + j, i2 * 4 + j + 1, i * 4 + j + 1])
parts['metal'].append((np.array(Vbz), Fbz))
parts['dial'].append(disc(cc + dn * 0.0046, dn, u3, 0.0158, 0.0003))
parts['glass'].append(disc(cc + dn * 0.0052, dn, u3, 0.0157, 0.0012, top_dome=0.0009))
def box(center, ax1, ax2, ax3, s1, s2, s3):
    V = [center + ax1 * a * s1 + ax2 * b * s2 + ax3 * c_ * s3 for a in (-1, 1) for b in (-1, 1) for c_ in (-1, 1)]
    F = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]
    return np.array(V), F
for h in range(12):
    a = 2 * math.pi * h / 12
    radial = math.cos(a) * u12 + math.sin(a) * u3
    tang = np.cross(dn, radial)
    L = 0.0034 if h % 3 else 0.0045
    parts['hands'].append(box(cc + dn * 0.0051 + radial * (0.0128 - L / 2), radial, tang, dn, L / 2, 0.00055 if h % 3 else 0.0008, 0.0002))
def hand(angle, L, wd, hz):
    radial = math.cos(angle) * u12 + math.sin(angle) * u3
    tang = np.cross(dn, radial)
    return box(cc + dn * (0.0051 + hz) + radial * (L / 2 - 0.002), radial, tang, dn, L / 2, wd, 0.00015)
parts['hands'] += [hand(math.radians(305), 0.0095, 0.0007, 0.0003), hand(math.radians(60), 0.0135, 0.0005, 0.0006), hand(math.radians(200), 0.0145, 0.00018, 0.0009)]
parts['hands'].append(disc(cc + dn * 0.0058, dn, u3, 0.0009, 0.0006))
# crown at 3 o'clock, lugs at 12 and 6
parts['metal'].append(tube([cc + u3 * 0.0192, cc + u3 * 0.0225], 0.0026, 16))
for sg in (1, -1):
    for lat in (1, -1):
        parts['case'].append(box(cc + u12 * sg * 0.0205 + u3 * lat * 0.0085 + dn * 0.0005, u12, u3, dn, 0.0038, 0.0014, 0.0030))
# 3-link bracelet following the wrist section, from lug to lug around the underside
b2 = np.cross(fd, dn)
ell = [(c + D[i] * (rr[i] + 0.0030)) for i in range(len(ang))]
ell = np.array(ell + [ell[0]])
for _ in range(5):
    ell[1:-1] = 0.5 * ell[1:-1] + 0.25 * (ell[:-2] + ell[2:])
pts, sarc = resample(ell, 0.0005)
Ltot = sarc[-1]
gap0 = 0.024                     # arc covered by the case + lugs, centred on the top (s = 0)
rowsS = np.arange(gap0 / 2, Ltot - gap0 / 2, 0.0056)
for s_ in rowsS:
    i = int(s_ / 0.0005) % len(pts)
    p = pts[i]; t = norm(pts[(i + 1) % len(pts)] - pts[i - 1])
    nn = norm(p - c - fd * np.dot(p - c, fd))
    for off_, wdt in ((0.0, 0.0042), (0.0073, 0.0028), (-0.0073, 0.0028)):
        parts['metal'].append(box(p + fd * off_, t, fd, nn, 0.0026, wdt, 0.0017 if off_ == 0 else 0.0015))
mats = {}
wobs = []
for key, lst in parts.items():
    if not lst: continue
    V_, F_ = merge(lst)
    ob = new_mesh('CH_Watch_' + key.capitalize(), V_, F_, '04_ACCESSORIES')
    shade_smooth(ob)
    if key in ('case', 'metal'):
        bv = ob.modifiers.new('Bevel', 'BEVEL'); bv.width = 0.0003; bv.segments = 2; bv.limit_method = 'ANGLE'
    bone_parent(ob, 'lowerarm02.L')
    wobs.append(ob)

# ================================================================= right wrist chain bracelet
w, fd, dn, sv = wrist_frame('R')
c = w - fd * 0.022
ang, rr, D = section(c, fd, dn)
loop = np.array([c + D[i] * (rr[i] + 0.0042) - fd * 0.002 * math.cos(ang[i]) for i in range(len(ang))])
def nf2(P):
    return norm(P - c - np.outer((P - c) @ fd, fd))
(Vr, Fr), _ = chain(loop, 0.0034, 0.0050, 0.0033, 0.00055, nf2)
br = new_mesh('CH_Bracelet_R', Vr, Fr, '04_ACCESSORIES'); shade_smooth(br)
bone_parent(br, 'lowerarm02.R')
rig.data.pose_position = 'POSE'
bpy.ops.wm.save_as_mainfile(filepath='../out/char_b4.blend')
print('chain links', len(links), 'B4 saved %.1f s' % (time.time() - t0))
