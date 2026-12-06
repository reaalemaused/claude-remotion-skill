"""Shared helpers for the character build stages (bpy 5.x, run with the bvenv python)."""
import bpy, bmesh, numpy as np, math
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

RIG, BODY = 'RIG_Character', 'CH_Body'

def coll(name, parent=None):
    c = bpy.data.collections.get(name)
    if not c:
        c = bpy.data.collections.new(name)
        (parent or bpy.context.scene.collection).children.link(c)
    return c

def link(ob, cname):
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    coll(cname).objects.link(ob)
    return ob

def smooth(x, a, b):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)

def norm(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)

class Body:
    """Rest-pose snapshot of the body: evaluated vertex positions (shape keys applied), triangles, normals,
    a BVH, and the dense skin-weight matrix used for weight transfer."""
    def __init__(self, name=BODY, rest=True):
        rig = bpy.data.objects[RIG]
        ob = bpy.data.objects[name]
        old = rig.data.pose_position
        if rest:
            rig.data.pose_position = 'REST'
        masks = [m for m in ob.modifiers if m.type in ('MASK', 'CLOTH', 'SOLIDIFY', 'SUBSURF') and m.show_viewport]
        for m in masks: m.show_viewport = False
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        ev = ob.evaluated_get(dg)
        m = ev.to_mesh()
        n = len(m.vertices)
        co = np.empty(n * 3, 'f'); m.vertices.foreach_get('co', co)
        nr = np.empty(n * 3, 'f'); m.vertex_normals.foreach_get('vector', nr)
        m.calc_loop_triangles()
        tr = np.empty(len(m.loop_triangles) * 3, 'i'); m.loop_triangles.foreach_get('vertices', tr)
        mw = np.array(ob.matrix_world)
        self.co = (co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]).astype(np.float64)
        self.nrm = norm(nr.reshape(-1, 3).astype(np.float64) @ mw[:3, :3].T)
        self.tris = tr.reshape(-1, 3)
        ev.to_mesh_clear()
        for m in masks: m.show_viewport = True
        rig.data.pose_position = old
        self.ob = ob
        self.bvh = BVHTree.FromPolygons(self.co.tolist(), self.tris.tolist())
        self.gnames = [g.name for g in ob.vertex_groups]
        W = np.zeros((n, len(self.gnames)), np.float32)
        for v in ob.data.vertices:
            for e in v.groups:
                W[v.index, e.group] = e.weight
        self.W = W
        # polygons of the original mesh (same vertex order)
        self.polys = [tuple(p.vertices) for p in ob.data.polygons]

    def w(self, *names):
        idx = [self.gnames.index(n) for n in names if n in self.gnames]
        return self.W[:, idx].sum(1)

    def wlike(self, *prefixes):
        idx = [i for i, n in enumerate(self.gnames) if n.startswith(prefixes)]
        return self.W[:, idx].sum(1)

    def nearest(self, P):
        """Nearest surface point, normal (interpolated), triangle and barycentrics for every row of P."""
        P = np.asarray(P, float)
        loc = np.empty_like(P); fi = np.empty(len(P), int)
        f = self.bvh.find_nearest
        for i, p in enumerate(P):
            l, n, k, d = f(Vector(p))
            loc[i] = l; fi[i] = k
        t = self.tris[fi]
        bc = bary(loc, self.co[t[:, 0]], self.co[t[:, 1]], self.co[t[:, 2]])
        nn = norm((self.nrm[t] * bc[:, :, None]).sum(1))
        return loc, nn, t, bc

    def signed(self, P):
        loc, nn, t, bc = self.nearest(P)
        return ((np.asarray(P) - loc) * nn).sum(1), loc, nn

def bary(p, a, b, c):
    v0, v1, v2 = b - a, c - a, p - a
    d00 = (v0 * v0).sum(1); d01 = (v0 * v1).sum(1); d11 = (v1 * v1).sum(1)
    d20 = (v2 * v0).sum(1); d21 = (v2 * v1).sum(1)
    den = d00 * d11 - d01 * d01
    den[abs(den) < 1e-20] = 1e-20
    v = (d11 * d20 - d01 * d21) / den
    w = (d00 * d21 - d01 * d20) / den
    out = np.stack([1 - v - w, v, w], 1)
    out = np.clip(out, 0, 1)
    return out / out.sum(1, keepdims=True)

def transfer_weights(ob, body, P=None, maxinf=4, only=None, smooth_iters=0):
    """Skin `ob` to the rig by copying the body's weights from the nearest body surface point (barycentric)."""
    if P is None:
        P = mesh_co(ob, world=True)
    loc, nn, t, bc = body.nearest(P)
    Wt = (body.W[t] * bc[:, :, None].astype(np.float32)).sum(1)
    if only is not None:
        keep = np.array([any(n.startswith(o) for o in only) for n in body.gnames])
        Wt[:, ~keep] = 0
    if smooth_iters:
        adj = adjacency(ob.data)
        for _ in range(smooth_iters):
            Wt = 0.5 * Wt + 0.5 * lap_avg(Wt, adj)
    # keep the strongest influences
    idx = np.argsort(-Wt, 1)[:, :maxinf]
    Wk = np.take_along_axis(Wt, idx, 1)
    Wk /= np.maximum(Wk.sum(1, keepdims=True), 1e-8)
    ob.vertex_groups.clear()
    used = sorted(set(idx[Wk > 1e-4].ravel().tolist()))
    vg = {gi: ob.vertex_groups.new(name=body.gnames[gi]) for gi in used}
    for vi in range(len(P)):
        for k in range(maxinf):
            if Wk[vi, k] > 1e-4:
                vg[idx[vi, k]].add([vi], float(Wk[vi, k]), 'REPLACE')
    rig = bpy.data.objects[RIG]
    m = ob.modifiers.get('Armature') or ob.modifiers.new('Armature', 'ARMATURE')
    m.object = rig
    # armature first in the stack
    while ob.modifiers.find('Armature') > 0:
        with bpy.context.temp_override(object=ob):
            bpy.ops.object.modifier_move_up(modifier='Armature')
    ob.parent = rig
    return Wk

def mesh_co(ob, world=False):
    me = ob.data
    co = np.empty(len(me.vertices) * 3, 'f'); me.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3).astype(np.float64)
    if world:
        mw = np.array(ob.matrix_world)
        co = co @ mw[:3, :3].T + mw[:3, 3]
    return co

def set_co(me, co):
    me.vertices.foreach_set('co', np.asarray(co, np.float32).ravel())
    me.update()

def adjacency(me):
    n = len(me.vertices)
    e = np.empty(len(me.edges) * 2, 'i'); me.edges.foreach_get('vertices', e); e = e.reshape(-1, 2)
    return n, e

def lap_avg(X, adj):
    n, e = adj
    S = np.zeros_like(X); c = np.zeros(n)
    np.add.at(S, e[:, 0], X[e[:, 1]]); np.add.at(S, e[:, 1], X[e[:, 0]])
    np.add.at(c, e[:, 0], 1); np.add.at(c, e[:, 1], 1)
    c = np.maximum(c, 1)
    return S / (c[:, None] if X.ndim > 1 else c)

def new_mesh(name, verts, faces, cname=None, uvs=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata(np.asarray(verts, float).tolist(), [], [list(map(int, f)) for f in faces])
    me.validate(clean_customdata=False)
    me.update()
    ob = bpy.data.objects.new(name, me)
    (coll(cname) if cname else bpy.context.scene.collection).objects.link(ob)
    return ob

def shade_smooth(ob):
    ob.data.shade_smooth() if hasattr(ob.data, 'shade_smooth') else [setattr(p, 'use_smooth', True) for p in ob.data.polygons]

def add_attr(me, name, vals, domain='POINT', typ='FLOAT'):
    a = me.attributes.get(name) or me.attributes.new(name, typ, domain)
    a.data.foreach_set('value', np.asarray(vals, np.float32).ravel())
    return a

# ---------------------------------------------------------------- stitch / tube geometry
def resample(path, step):
    path = np.asarray(path, float)
    seg = np.linalg.norm(np.diff(path, axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    if s[-1] < 1e-6:
        return path[:1], s[:1]
    q = np.arange(0, s[-1], step)
    out = np.stack([np.interp(q, s, path[:, k]) for k in range(3)], 1)
    return out, q

def dashes(paths, normals_fn, r=0.00035, dash=0.0026, gap=0.0016, lift=0.0005):
    """Real stitch geometry: small flattened boxes along each path. normals_fn(P)->unit normals."""
    V, F = [], []
    for path in paths:
        P, s = resample(path, 0.0005)
        if len(P) < 4:
            continue
        N = normals_fn(P)
        T = norm(np.gradient(P, axis=0))
        L = s[-1]
        a = 0.0
        while a + dash <= L:
            i0 = int(a / 0.0005); i1 = min(int((a + dash) / 0.0005), len(P) - 1)
            for (i, j) in ((i0, i1),):
                t = norm(P[j] - P[i]); n = N[(i + j) // 2]
                bvec = np.cross(t, n); bvec /= max(np.linalg.norm(bvec), 1e-9)
                n = np.cross(bvec, t)
                base = len(V)
                for p in (P[i] + n * lift, P[j] + n * lift):
                    for sb, sn in ((-1, 0), (0, 1), (1, 0), (0, -0.4)):
                        V.append(p + bvec * sb * r + n * sn * r)
                F += [[base + 0, base + 1, base + 5, base + 4], [base + 1, base + 2, base + 6, base + 5],
                      [base + 2, base + 3, base + 7, base + 6], [base + 3, base + 0, base + 4, base + 7],
                      [base + 3, base + 2, base + 1, base + 0], [base + 4, base + 5, base + 6, base + 7]]
            a += dash + gap
    return np.array(V).reshape(-1, 3), F

def tube(path, radius, sides=8, closed=False, flatten=1.0, up=None):
    """Swept circular (or flattened) tube along a polyline. Returns verts, faces."""
    P = np.asarray(path, float)
    T = norm(np.gradient(P, axis=0)) if len(P) > 2 else norm(np.repeat((P[1] - P[0])[None], len(P), 0))
    ref = np.array(up if up is not None else (0, 0, 1.0))
    V, F = [], []
    prev_n = None
    for i, (p, t) in enumerate(zip(P, T)):
        if prev_n is None:
            n = np.cross(t, ref)
            if np.linalg.norm(n) < 1e-6:
                n = np.cross(t, (1, 0, 0))
        else:
            n = prev_n - t * np.dot(prev_n, t)
        n /= np.linalg.norm(n); prev_n = n
        b = np.cross(t, n)
        for k in range(sides):
            a = 2 * math.pi * k / sides
            V.append(p + radius * (math.cos(a) * n * flatten + math.sin(a) * b))
    m = len(P)
    for i in range(m - 1 + (1 if closed else 0)):
        i2 = (i + 1) % m
        for k in range(sides):
            k2 = (k + 1) % sides
            F.append([i * sides + k, i * sides + k2, i2 * sides + k2, i2 * sides + k])
    if not closed:
        F.append(list(range(sides))[::-1])
        F.append([(m - 1) * sides + k for k in range(sides)])
    return np.array(V), F

def merge(parts):
    V, F, o = [], [], 0
    for v, f in parts:
        v = np.asarray(v).reshape(-1, 3)
        V.append(v); F += [[i + o for i in face] for face in f]; o += len(v)
    return (np.concatenate(V) if V else np.zeros((0, 3))), F

def bone_parent(ob, bone):
    rig = bpy.data.objects[RIG]
    rig.data.pose_position = 'REST'
    bpy.context.view_layer.update()
    mw = ob.matrix_world.copy()
    ob.parent = rig; ob.parent_type = 'BONE'; ob.parent_bone = bone
    bpy.context.view_layer.update()
    ob.matrix_world = mw
    bpy.context.view_layer.update()

class Surf:
    """BVH over an arbitrary triangle soup with face normals: nearest / ray helpers for projected details."""
    def __init__(self, V, tris):
        self.V = np.asarray(V, float); self.T = np.asarray(tris, int)
        self.bvh = BVHTree.FromPolygons(self.V.tolist(), self.T.tolist())
    @classmethod
    def from_objects(cls, obs, eval_rest=True):
        rig = bpy.data.objects[RIG]; old = rig.data.pose_position
        rig.data.pose_position = 'REST'; bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        Vs, Ts, o = [], [], 0
        for ob in obs:
            ev = ob.evaluated_get(dg) if eval_rest else ob
            m = ev.to_mesh(); m.calc_loop_triangles()
            n = len(m.vertices)
            co = np.empty(n * 3, 'f'); m.vertices.foreach_get('co', co)
            tr = np.empty(len(m.loop_triangles) * 3, 'i'); m.loop_triangles.foreach_get('vertices', tr)
            mw = np.array(ob.matrix_world)
            Vs.append(co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]); Ts.append(tr.reshape(-1, 3) + o); o += n
            ev.to_mesh_clear()
        rig.data.pose_position = old
        return cls(np.concatenate(Vs), np.concatenate(Ts))
    def normals(self, P):
        out = np.zeros((len(P), 3))
        for i, p in enumerate(np.asarray(P, float)):
            l, n, k, d = self.bvh.find_nearest(Vector(p))
            out[i] = n if n is not None else (0, 0, 1)
        return out
    def nearest(self, P):
        P = np.asarray(P, float); L = np.empty_like(P); N = np.empty_like(P)
        for i, p in enumerate(P):
            l, n, k, d = self.bvh.find_nearest(Vector(p)); L[i] = l; N[i] = n
        return L, N
    def ray(self, O, D, maxd=10.0):
        O = np.asarray(O, float); D = norm(np.asarray(D, float) * np.ones_like(O))
        H = np.full_like(O, np.nan); N = np.zeros_like(O)
        for i in range(len(O)):
            l, n, k, d = self.bvh.ray_cast(Vector(O[i]), Vector(D[i]), maxd)
            if l is not None:
                H[i] = l; N[i] = n
        return H, N
    def project(self, P2, axis, side, off=0.0, far=1.0):
        """P2: points with the projection coordinate ignored; cast from `side*far` along -side on `axis` (0=x,1=y)."""
        O = np.array(P2, float); O[:, axis] = side * far
        D = np.zeros_like(O); D[:, axis] = -side
        H, N = self.ray(O, D, 2 * far)
        N = N * np.sign((N[:, axis] * side))[:, None]
        return H + N * off, N

def components(nv, faces):
    parent = list(range(nv))
    def f(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]; a = parent[a]
        return a
    for fc in faces:
        r = f(fc[0])
        for v in fc[1:]:
            parent[f(v)] = r
    return np.array([f(i) for i in range(nv)])

def submesh(co, polys, keep_face):
    sel = [p for p, k in zip(polys, keep_face) if k]
    used = sorted({v for p in sel for v in p})
    remap = {v: i for i, v in enumerate(used)}
    F = [[remap[v] for v in p] for p in sel]
    V = co[used]
    # largest connected piece only
    comp = components(len(V), F)
    vals, cnt = np.unique(comp, return_counts=True)
    big = vals[np.argmax(cnt)]
    keepv = comp == big
    idx = -np.ones(len(V), int); idx[keepv] = np.arange(keepv.sum())
    F = [[idx[v] for v in fc] for fc in F if keepv[fc[0]]]
    return V[keepv], F, np.array(used)[keepv]

def boundary_info(nv, faces):
    from collections import defaultdict
    ec = defaultdict(int)
    for fc in faces:
        for a, b in zip(fc, fc[1:] + fc[:1]):
            ec[(min(a, b), max(a, b))] += 1
    bed = [e for e, c in ec.items() if c == 1]
    allE = np.array(list(ec.keys()))
    bv = np.zeros(nv, bool)
    for a, b in bed: bv[a] = bv[b] = True
    return bed, bv, allE

def loops_from_edges(bed):
    from collections import defaultdict
    nb = defaultdict(list)
    for a, b in bed: nb[a].append(b); nb[b].append(a)
    seen = set(); loops = []
    for s in list(nb):
        if s in seen: continue
        lp = [s]; seen.add(s); prev = None; cur = s
        while True:
            nx = [n for n in nb[cur] if n != prev and n not in seen]
            if not nx: break
            prev, cur = cur, nx[0]; lp.append(cur); seen.add(cur)
        loops.append(lp)
    return loops
