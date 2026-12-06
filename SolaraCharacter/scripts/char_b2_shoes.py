"""Stage B2 - original white leather court sneakers (no logos), built parametrically around the foot:
upper (vamp, quarter, perforated toe box), raised overlays (toe cap, heel counter, eyestays, foxing), padded collar,
tongue, 6 metal eyelets per side, criss-cross flat laces with a bow and aglets, cupsole midsole + outsole, and real
stitch geometry. Left shoe is built, right is mirrored. Weights come from the foot/toe bones. Saves char_b2.blend."""
import bpy, bmesh, sys, time, math, numpy as np
sys.path.insert(0, '.')
from cu import *
t0 = time.time()
bpy.ops.wm.open_mainfile(filepath='../out/char_b1.blend')
B = Body()
ST = 0.030                                    # sole stack under the foot (the rig is raised by this at the end)
Hp, Tp = np.array([0.204, 0.068]), np.array([0.190, -0.248])
Lf = np.linalg.norm(Tp - Hp); fdir = (Tp - Hp) / Lf; ldir = np.array([-fdir[1], fdir[0]])
if ldir[0] < 0: ldir = -ldir
def ip(s, keys):
    k = np.array(keys); return np.interp(s, k[:, 0], k[:, 1])
WM = [(0, 0), (.02, .017), (.05, .028), (.1, .034), (.25, .038), (.45, .043), (.62, .048), (.72, .050), (.82, .046), (.9, .038), (.96, .026), (.985, .014), (1, 0)]
WL = [(0, 0), (.02, .017), (.05, .028), (.1, .035), (.25, .041), (.45, .053), (.62, .066), (.72, .072), (.82, .070), (.9, .058), (.96, .038), (.985, .019), (1, 0)]
HH = [(0, .125), (.3, .125), (.37, .121), (.48, .103), (.59, .083), (.70, .066), (.81, .054), (.93, .041), (.985, .03), (1, .024)]
GG = [(0, 1.0), (.12, 1.12), (.25, 1.2), (.33, .95), (.40, .30), (.50, .22), (.62, .13), (.665, 0.0), (1, 0.0)]
Z0 = -0.004
def F(s, phi, off=0.0):
    s = np.asarray(s, float); phi = np.asarray(phi, float)
    c = Hp[None] + s[..., None] * (Tp - Hp)[None] if s.ndim else Hp + s * (Tp - Hp)
    cp = np.cos(phi)
    w = np.where(cp > 0, ip(s, WM), ip(s, WL))
    xo = -cp * w
    z = Z0 + ip(s, HH) * np.clip(np.sin(phi), 0, 1) ** 0.42
    xy = c + xo[..., None] * ldir
    P = np.stack([xy[..., 0], xy[..., 1], z], -1)
    if off:
        P = P + Fn(s, phi) * off
    return P
def Fn(s, phi):
    e = 1e-4
    ds = F(np.clip(s + e, 0, 1), phi) - F(np.clip(s - e, 0, 1), phi)
    dp = F(s, phi + e) - F(s, phi - e)
    n = norm(np.cross(ds, dp))
    s = np.asarray(s, float)
    c = Hp + s[..., None] * (Tp - Hp)
    ctr = np.stack([c[..., 0], c[..., 1], np.full(s.shape, 0.03)], -1)
    P = F(s, phi)
    sg = np.sign(((P - ctr) * n).sum(-1, keepdims=True)); sg[sg == 0] = 1
    return n * sg
G = lambda s: ip(s, GG)

def grid(svals, lo, hi, nphi, off=0.0, split=None):
    """Param-space patch: rows over svals, columns from lo(s) to hi(s). split=(a,b) -> two halves around a gap."""
    V, UV, F_ = [], [], []
    rows = []
    for s in svals:
        if split:
            a, b = split(s)
            ph = np.concatenate([np.linspace(lo(s), a, nphi // 2), np.linspace(b, hi(s), nphi // 2)])
        else:
            ph = np.linspace(lo(s), hi(s), nphi)
        P = F(np.full(len(ph), s), ph, off)
        rows.append(len(V)); V += P.tolist(); UV += [(s, p / math.pi) for p in ph]
    for i in range(len(svals) - 1):
        for j in range(nphi - 1):
            if split and j == nphi // 2 - 1:
                a0, b0 = split(svals[i]); a1, b1 = split(svals[i + 1])
                if b0 - a0 > 1e-6 or b1 - a1 > 1e-6:
                    continue
            r0, r1 = rows[i], rows[i + 1]
            F_.append([r0 + j, r0 + j + 1, r1 + j + 1, r1 + j])
    return np.array(V), F_, np.array(UV)

def mk(name, V, Fc, UV=None, cname='03_CLOTHING', weld=1e-6):
    ob = new_mesh(name, V, Fc, cname)
    me = ob.data
    if UV is not None:
        uvl = me.uv_layers.new(name='UVMap')
        li = np.empty(len(me.loops), 'i'); me.loops.foreach_get('vertex_index', li)
        uvl.data.foreach_set('uv', np.asarray(UV, np.float32)[li].ravel())
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-7)
    bm.to_mesh(me); bm.free()
    shade_smooth(ob)
    return ob

svals = np.concatenate([np.linspace(0, .08, 7)[:-1], np.linspace(.08, .9, 46)[:-1], np.linspace(.9, 1, 9)])
M = 44
gap = lambda s: (math.pi / 2 - G(s), math.pi / 2 + G(s))
# ---------------------------------------------------------------- upper
Vu, Fu, UVu = grid(svals, lambda s: 0.0, lambda s: math.pi, M, 0, gap)
parts = [(Vu, Fu, UVu)]
# overlays (raised leather panels)
O = 0.0011
cap = grid(np.linspace(.79, 1, 14), lambda s: 0, lambda s: math.pi, M, O)                       # toe cap
heel = grid(np.linspace(0, .2, 12), lambda s: 0, lambda s: math.pi, M, O,
            lambda s: (math.pi / 2 - max(G(s), 0) - 0.0 - (0.28 if s > .14 else 0.12) * 0 , math.pi / 2 + G(s)))
def eye_lo(s): return math.pi / 2 - G(s) - 0.30
eyeM = grid(np.linspace(.36, .69, 18), lambda s: max(eye_lo(s), 0.6), lambda s: math.pi / 2 - G(s), 6, O)
eyeL = grid(np.linspace(.36, .69, 18), lambda s: math.pi / 2 + G(s), lambda s: min(math.pi - eye_lo(s), math.pi - 0.6), 6, O)
foxM = grid(np.linspace(.15, .82, 30), lambda s: 0.0, lambda s: 0.42, 5, O)
foxL = grid(np.linspace(.15, .82, 30), lambda s: math.pi - 0.42, lambda s: math.pi, 5, O)
parts += [cap, heel, eyeM, eyeL, foxM, foxL]
Vup, Fup = merge([(p[0], p[1]) for p in parts])
UVup = np.concatenate([p[2] for p in parts])
up = mk('CH_Shoe_L_Upper', Vup, Fup, UVup)
# make sure normals point out of the shoe
me = up.data
pn = np.array([p.normal[:] for p in me.polygons]); pc = np.array([p.center[:] for p in me.polygons])
ctr = np.array([Hp[0], 0, 0.03]); out = ((pc - ctr) * pn)[:, [0, 2]].sum(1)
if (out < 0).mean() > 0.5:
    for p in me.polygons: p.flip()
sol = up.modifiers.new('Solidify', 'SOLIDIFY'); sol.thickness = 0.0022; sol.offset = -1; sol.use_even_offset = True; sol.use_rim = True
# ---------------------------------------------------------------- collar padding, tongue
cs = np.linspace(0.0, 0.40, 40)
lat = F(cs[::-1], np.array([math.pi / 2 + G(s) for s in cs[::-1]]), -0.0025)
med = F(cs[1:], np.array([math.pi / 2 - G(s) for s in cs[1:]]), -0.0025)
cpath = np.concatenate([lat, med])
Vc, Fc_ = tube(cpath, 0.0055, 10)
tong = grid(np.linspace(.27, .70, 22), lambda s: math.pi / 2 - 0.45, lambda s: math.pi / 2 + 0.45, 12, -0.004)
Vt, Ft, UVt = tong
# lift the top of the tongue a little so it pokes above the collar
st = np.clip((0.36 - UVt[:, 0]) / 0.09, 0, 1)
Vt = Vt + np.array([0, 0.004, 0.012]) * st[:, None]
tg = mk('CH_Shoe_L_Tongue', Vt, Ft, UVt)
s2 = tg.modifiers.new('Solidify', 'SOLIDIFY'); s2.thickness = 0.0045; s2.offset = 1
col = mk('CH_Shoe_L_Collar', Vc, Fc_)
# ---------------------------------------------------------------- eyelets and laces
ks = np.linspace(0.425, 0.645, 6)
EM = [F(s, math.pi / 2 - G(s) - 0.085, 0.0012) for s in ks]
EL = [F(s, math.pi / 2 + G(s) + 0.085, 0.0012) for s in ks]
NM = [Fn(s, math.pi / 2 - G(s) - 0.085) for s in ks]
NL = [Fn(s, math.pi / 2 + G(s) + 0.085) for s in ks]
ey = []
for P, N in list(zip(EM, NM)) + list(zip(EL, NL)):
    a = norm(np.cross(N, (1, 0, 0))); b = np.cross(N, a)
    ring = [P + 0.0026 * (math.cos(t) * a + math.sin(t) * b) for t in np.linspace(0, 2 * math.pi, 17)[:-1]]
    ey.append(tube(ring, 0.0008, 6, closed=True))
Vey, Fey = merge(ey)
eyl = mk('CH_Shoe_L_Eyelets', Vey, Fey)
def lace_seg(A, Bp, lift):
    mid = (A + Bp) / 2
    smid = (ks[0] + ks[-1]) / 2
    up_ = Fn(smid, math.pi / 2)
    pts = [A - up_ * 0.0005]
    for t in np.linspace(0, 1, 13)[1:-1]:
        q = A * (1 - t) + Bp * t
        pts.append(q + up_ * (lift * math.sin(t * math.pi) + 0.0018))
    pts.append(Bp - up_ * 0.0005)
    return tube(pts, 0.0024, 8, flatten=0.38, up=up_)
la = [lace_seg(EL[0], EM[0], 0.0015)]
for k in range(5):
    la.append(lace_seg(EM[k], EL[k + 1], 0.0022 + 0.0016 * (k % 2)))
    la.append(lace_seg(EL[k], EM[k + 1], 0.0022 + 0.0016 * ((k + 1) % 2)))
# bow: two loops and two hanging ends with aglets, tied over the top eyelets
top = (EM[-1] + EL[-1]) / 2 + Fn(ks[-1], math.pi / 2) * 0.006
upn = Fn(ks[-1], math.pi / 2)
fw = norm(np.append(fdir, 0) - upn * np.dot(np.append(fdir, 0), upn))
sd = np.cross(upn, fw)
for sgn in (-1, 1):
    loop = [top + sd * sgn * (0.002 + 0.016 * (1 - math.cos(t)) / 2 * 2) + fw * (0.011 * math.sin(t)) + upn * (0.004 * math.sin(t / 2))
            for t in np.linspace(0, 2 * math.pi, 26)]
    la.append(tube(loop, 0.0022, 8, flatten=0.45, up=upn))
    end = [top + sd * sgn * 0.003 + fw * (-0.004 - 0.012 * t) + sd * sgn * (0.022 * t) + upn * (0.003 - 0.03 * t * t) for t in np.linspace(0, 1, 14)]
    la.append(tube(end, 0.0022, 8, flatten=0.45, up=upn))
    d = norm(end[-1] - end[-2])
    la.append(tube([end[-1], end[-1] + d * 0.014], 0.0017, 8))       # aglet
Vla, Fla = merge(la)
lac = mk('CH_Shoe_L_Laces', Vla, Fla)
# ---------------------------------------------------------------- cupsole (midsole + outsole)
ss = np.concatenate([np.linspace(0, .06, 8)[:-1], np.linspace(.06, .94, 40)[:-1], np.linspace(.94, 1, 8)])
medo = F(ss, np.zeros(len(ss)))[:, :2]; lato = F(ss, np.full(len(ss), math.pi))[:, :2]
outline = np.concatenate([medo, lato[::-1][1:-1]])
sall0 = np.concatenate([ss, ss[::-1][1:-1]])
# resample the closed outline uniformly by arc length
cl = np.vstack([outline, outline[:1]]); sl = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(cl, axis=0), axis=1))])
qq = np.linspace(0, sl[-1], 181)[:-1]
outline = np.stack([np.interp(qq, sl, cl[:, 0]), np.interp(qq, sl, cl[:, 1])], 1)
sall = np.interp(qq, sl, np.append(sall0, sall0[0]))
# outward polygon normals
def offset_poly(P, d):
    n = len(P); Q = np.empty_like(P)
    for i in range(n):
        a, b = P[i - 1], P[(i + 1) % n]
        t = b - a; t /= np.linalg.norm(t)
        Q[i] = P[i] + d * np.array([t[1], -t[0]])
    return Q
area2 = np.sum(outline[:, 0] * np.roll(outline[:, 1], -1) - np.roll(outline[:, 0], -1) * outline[:, 1])
sgn = 1 if area2 < 0 else -1
FL = 0.0055                                        # cupsole flare beyond the upper
toptz = lambda s: 0.016 + 0.007 * (1 - smooth(s, 0.2, 0.6))
rings = [(FL - 0.004, -ST), (FL - 0.0016, -ST + 0.0007), (FL - 0.0003, -ST + 0.0022), (FL, -ST + 0.0045), (FL, -ST + 0.0083),
         (FL - 0.0012, -ST + 0.0096), (FL - 0.0012, -ST + 0.0110), (FL, -ST + 0.0123), (FL + 0.0004, -0.003), (FL, -0.0012),
         (FL - 0.0012, 0.0), (FL - 0.0055, 0.0), (FL - 0.0068, -0.0012), (FL - 0.0075, 'floor')]
V, Fs = [], []
nO = len(outline)
for d, z in rings:
    Q = offset_poly(outline, sgn * d)
    for i in range(nO):
        tz = toptz(sall[i])
        zz = 0.0 if z == 'floor' else (z if z < -0.004 else tz + z)
        V.append([Q[i, 0], Q[i, 1], zz])
for r in range(len(rings) - 1):
    for i in range(nO):
        a, b = r * nO + i, r * nO + (i + 1) % nO
        Fs.append([a, b, b + nO, a + nO])
Fs.append(list(range(nO))[::-1])
Fs.append([(len(rings) - 1) * nO + i for i in range(nO)])
sole = mk('CH_Shoe_L_Sole', np.array(V), Fs)
bm = bmesh.new(); bm.from_mesh(sole.data)
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
bm.to_mesh(sole.data); bm.free()
# material slots: 0 midsole, 1 outsole
for p in sole.data.polygons:
    zc = p.center.z
    p.material_index = 1 if zc < -ST + 0.0095 else 0
sole.data.update(); shade_smooth(sole)
sole.data.set_sharp_from_angle(angle=math.radians(50))
# ---------------------------------------------------------------- stitching (real geometry)
def pstitch(fn, n=120):
    return [fn(t) for t in np.linspace(0, 1, n)]
sp = []
sp.append(F(np.full(60, .79 + .008), np.linspace(0.05, math.pi - 0.05, 60), O + 0.0012))                 # toe cap edge
sp.append(F(np.full(60, .79 + .016), np.linspace(0.05, math.pi - 0.05, 60), O + 0.0012))
hs = np.linspace(0.0, 0.2 - .008, 30)
sp.append(F(hs, np.full(30, 0.0) + 0.0, 0) * 0 + F(np.full(30, 0.2 - 0.008), np.linspace(0.05, 1.1, 30), O + 0.0012))
sp.append(F(np.full(30, 0.2 - 0.008), np.linspace(math.pi - 1.1, math.pi - 0.05, 30), O + 0.0012))
es = np.linspace(.37, .685, 40)
sp.append(F(es, np.array([math.pi / 2 - G(s) - 0.035 for s in es]), O + 0.0012))
sp.append(F(es, np.array([math.pi / 2 + G(s) + 0.035 for s in es]), O + 0.0012))
sp.append(F(es, np.array([max(eye_lo(s), 0.6) + 0.04 for s in es]), O + 0.0012))
sp.append(F(es, np.array([min(math.pi - eye_lo(s), math.pi - 0.6) - 0.04 for s in es]), O + 0.0012))
fs = np.linspace(.15, .82, 60)
sp.append(F(fs, np.full(60, 0.42 - 0.04), O + 0.0012)); sp.append(F(fs, np.full(60, math.pi - 0.42 + 0.04), O + 0.0012))
cs2 = np.linspace(0.0, 0.39, 40)
sp.append(np.concatenate([F(cs2[::-1], np.array([math.pi / 2 + G(s) + 0.10 for s in cs2[::-1]]), 0.0012),
                          F(cs2[1:], np.array([math.pi / 2 - G(s) - 0.10 for s in cs2[1:]]), 0.0012)]))
def upper_normals(P):
    # nearest param sample normal: approximate by direction from the shoe axis
    c = np.array([Hp[0], 0, 0.03]); n = P - c; n[:, 1] *= 0.3
    return norm(n)
Vs, Fst = dashes(sp, upper_normals, r=0.0004, dash=0.0024, gap=0.0014, lift=0.0003)
# midsole stitch line around the cupsole wall
Q = offset_poly(outline, sgn * (FL + 0.0006))
loop = np.array([[q[0], q[1], -ST + 0.019] for q in Q] + [[Q[0, 0], Q[0, 1], -ST + 0.019]])
nrm2 = lambda P: norm(np.c_[P[:, :2] - P[:, :2].mean(0), np.zeros(len(P))])
V2, F2 = dashes([loop], nrm2, r=0.00045, dash=0.0032, gap=0.0018, lift=0.0004)
Vs, Fst = merge([(Vs, Fst), (V2, F2)])
sti = mk('CH_Shoe_L_Stitch', Vs, Fst, weld=0)
# ---------------------------------------------------------------- mirror to the right shoe, skin both to the feet
LEFT = [up, tg, col, eyl, lac, sole, sti]
for ob in LEFT:
    me2 = ob.data.copy(); me2.name = ob.name.replace('_L_', '_R_')
    co = mesh_co(ob); co[:, 0] *= -1; set_co(me2, co)
    for p in me2.polygons: p.flip()
    ob2 = bpy.data.objects.new(me2.name, me2); coll('03_CLOTHING').objects.link(ob2)
    for m in ob.modifiers:
        if m.type == 'SOLIDIFY':
            n2 = ob2.modifiers.new(m.name, 'SOLIDIFY'); n2.thickness = m.thickness; n2.offset = m.offset; n2.use_even_offset = True; n2.use_rim = True
    LEFT.append(ob2) if False else None
    ob2['side'] = 'R'
ALL = [o for o in bpy.data.objects if o.name.startswith('CH_Shoe_')]
for ob in ALL:
    side = '.R' if '_R_' in ob.name else '.L'
    transfer_weights(ob, B, only=('foot' + side, 'toe'), maxinf=3)
    # drop toe groups of the other side
    for g in list(ob.vertex_groups):
        if not g.name.endswith(side):
            ob.vertex_groups.remove(g)
    sd_ = ob.modifiers.new('Subdivision', 'SUBSURF'); sd_.levels = 1; sd_.render_levels = 2
    if 'Stitch' in ob.name or 'Eyelets' in ob.name or 'Sole' in ob.name:
        ob.modifiers.remove(sd_)
    ob.data['part'] = 'sneaker'
bpy.ops.wm.save_as_mainfile(filepath='../out/char_b2.blend')
print('shoe objects', len(ALL), 'B2 saved %.1f s' % (time.time() - t0))
