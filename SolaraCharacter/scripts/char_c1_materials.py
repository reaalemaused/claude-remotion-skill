"""Stage C1 - PBR materials (Cycles/EEVEE node trees). Procedural detail is built from undeformed (Generated)
coordinates converted back to metres, so pores, twill and ribs stay glued to the surface while the rig moves.
Saves char_c1.blend."""
import bpy, sys, time, math, numpy as np
sys.path.insert(0, '.')
from cu import *
t0 = time.time()
bpy.ops.wm.open_mainfile(filepath='../out/char_b4.blend')

class NT:
    def __init__(self, name):
        m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
        m.use_nodes = True
        self.m = m; self.nt = m.node_tree; self.nt.nodes.clear(); self.x = 0
        self.out = self.n('ShaderNodeOutputMaterial')
    def n(self, typ, **kw):
        nd = self.nt.nodes.new(typ); nd.location = (self.x, 0); self.x += 180
        for k, v in kw.items():
            if k.startswith('_'):
                setattr(nd, k[1:], v)
            else:
                self.set(nd, k, v)
        return nd
    def set(self, nd, k, v):
        sock = nd.inputs[k] if isinstance(k, int) else next((i for i in nd.inputs if i.name == k and i.enabled), None) or nd.inputs[k]
        if hasattr(v, 'bl_idname') or isinstance(v, bpy.types.NodeSocket):
            self.nt.links.new(v if isinstance(v, bpy.types.NodeSocket) else v.outputs[0], sock)
        else:
            sock.default_value = v
    def L(self, a, b):
        self.nt.links.new(a, b)
    def math(self, op, a, b=None, c=None, clamp=False):
        nd = self.n('ShaderNodeMath', _operation=op, _use_clamp=clamp)
        for i, v in enumerate((a, b, c)):
            if v is None: continue
            if isinstance(v, (int, float)): nd.inputs[i].default_value = v
            else: self.L(v if isinstance(v, bpy.types.NodeSocket) else v.outputs[0], nd.inputs[i])
        return nd.outputs[0]
    def vmath(self, op, a, b=None, scale=None):
        nd = self.n('ShaderNodeVectorMath', _operation=op)
        for i, v in enumerate((a, b)):
            if v is None: continue
            if isinstance(v, (tuple, list)): nd.inputs[i].default_value = v
            else: self.L(v if isinstance(v, bpy.types.NodeSocket) else v.outputs[0], nd.inputs[i])
        if scale is not None: nd.inputs['Scale'].default_value = scale
        return nd.outputs['Vector'] if op not in ('DOT_PRODUCT', 'LENGTH', 'DISTANCE') else nd.outputs['Value']
    def mix(self, fac, a, b, blend='MIX'):
        nd = self.n('ShaderNodeMix', _data_type='RGBA', _blend_type=blend)
        for k, v in (('Factor', fac), ('A', a), ('B', b)):
            sock = next(i for i in nd.inputs if i.name == k and i.type in ('RGBA', 'VALUE') and (k == 'Factor' or i.type == 'RGBA'))
            if isinstance(v, (int, float)): sock.default_value = v
            elif isinstance(v, (tuple, list)): sock.default_value = v
            else: self.L(v if isinstance(v, bpy.types.NodeSocket) else v.outputs[0], sock)
        return next(o for o in nd.outputs if o.type == 'RGBA')
    def metres(self, ob):
        """Undeformed position in metres from Generated coordinates + the mesh texture space."""
        tc = self.n('ShaderNodeTexCoord')
        me = ob.data
        bb = np.array([v.co[:] for v in me.vertices]) if ob.type == 'MESH' else np.zeros((2, 3))
        lo, hi = bb.min(0), bb.max(0)
        p = self.vmath('MULTIPLY', tc.outputs['Generated'], tuple((hi - lo).tolist()))
        return self.vmath('ADD', p, tuple(lo.tolist()))
    def bump(self, height, strength, dist, normal=None):
        b = self.n('ShaderNodeBump', Strength=strength, Distance=dist)
        self.set(b, 'Height', height)
        if normal is not None: self.set(b, 'Normal', normal)
        return b.outputs['Normal']
    def bsdf(self, **kw):
        p = self.n('ShaderNodeBsdfPrincipled', **kw)
        self.L(p.outputs[0], self.out.inputs['Surface'])
        return p

def assign(ob, *mats):
    ob.data.materials.clear()
    for m in mats: ob.data.materials.append(m.m if isinstance(m, NT) else m)

O = bpy.data.objects
# ================================================================= skin
body = O['CH_Body']
img = [n.image for n in body.data.materials[0].node_tree.nodes if n.type == 'TEX_IMAGE'][0]
img.name = 'TEX_Skin_Albedo'
s = NT('MAT_Skin')
P = s.metres(body)
tex = s.n('ShaderNodeTexImage', _image=img, _interpolation='Cubic')
hs = s.n('ShaderNodeHueSaturation', Saturation=1.15, Value=1.0, Color=tex)
col = s.mix(1.0, hs.outputs[0], (0.80, 0.60, 0.47, 1), 'MULTIPLY')
mott = s.n('ShaderNodeTexNoise', Vector=P, Scale=38.0, Detail=6.0, Roughness=0.6)
col = s.mix(0.10, col, mott.outputs['Color'], 'OVERLAY')
red = s.n('ShaderNodeTexNoise', Vector=P, Scale=9.0, Detail=3.0)
col = s.mix(s.math('MULTIPLY', red.outputs['Fac'], 0.18), col, (0.62, 0.32, 0.27, 1), 'MULTIPLY')
# stubble: beard mask attribute x fine hair dots
ab = s.n('ShaderNodeAttribute', _attribute_name='_ABEARD')
dots = s.n('ShaderNodeTexVoronoi', Vector=P, Scale=2600.0, _feature='F1')
dmask = s.math('LESS_THAN', dots.outputs['Distance'], 0.34)
stub = s.math('MULTIPLY', s.math('MULTIPLY', ab.outputs['Fac'], dmask), 0.85)
shadow = s.math('MULTIPLY', ab.outputs['Fac'], 0.28)
col = s.mix(shadow, col, (0.33, 0.25, 0.21, 1), 'MULTIPLY')
col = s.mix(stub, col, (0.07, 0.055, 0.045, 1))
sc = s.n('ShaderNodeAttribute', _attribute_name='scalp')
col = s.mix(s.math('MULTIPLY', sc.outputs['Fac'], 0.9), col, (0.06, 0.045, 0.035, 1))
pores = s.n('ShaderNodeTexVoronoi', Vector=P, Scale=1500.0, _feature='SMOOTH_F1')
fine = s.n('ShaderNodeTexNoise', Vector=P, Scale=420.0, Detail=8.0, Roughness=0.7)
nb = s.bump(pores.outputs['Distance'], 0.22, 0.0004)
nb = s.bump(fine.outputs['Fac'], 0.10, 0.0003, nb)
nb = s.bump(stub, 0.25, 0.0002, nb)
rv = s.n('ShaderNodeTexNoise', Vector=P, Scale=14.0, Detail=4.0)
rough = s.n('ShaderNodeMapRange', Value=rv.outputs['Fac'], **{'From Min': 0.3, 'From Max': 0.7, 'To Min': 0.38, 'To Max': 0.58})
s.bsdf(**{'Base Color': col, 'Roughness': rough, 'Subsurface Weight': 0.22, 'Subsurface Radius': (1.0, 0.38, 0.22),
          'Subsurface Scale': 0.012, 'Specular IOR Level': 0.48, 'Normal': nb, 'Coat Weight': 0.04, 'Coat Roughness': 0.35})
assign(body, s.m)
# eyes: keep the iris texture, add a clear wet coat
for nm in ('CH_Eyes',):
    m = O[nm].data.materials[0]
    pb = [n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'][0]
    pb.inputs['Roughness'].default_value = 0.25
    pb.inputs['Coat Weight'].default_value = 1.0; pb.inputs['Coat Roughness'].default_value = 0.02
    m.name = 'MAT_Eyes'
for nm, mn in (('CH_Eyelashes', 'MAT_Eyelashes'), ('CH_Eyebrows_Card', 'MAT_Brow_Card'), ('CH_Teeth', 'MAT_Teeth'), ('CH_Tongue', 'MAT_Tongue')):
    O[nm].data.materials[0].name = mn
# ================================================================= hair
def hair_mat(name, mel, red, rough):
    h = NT(name)
    info = h.n('ShaderNodeHairInfo')
    hb = h.n('ShaderNodeBsdfHairPrincipled', _parametrization='MELANIN')
    for k, v in (('Melanin', mel), ('Melanin Redness', red), ('Roughness', rough), ('Radial Roughness', 0.38), ('Coat', 0.12),
                 ('Random Color', 0.12), ('Random Roughness', 0.15), ('IOR', 1.55)):
        h.set(hb, k, v)
    h.set(hb, 'Random', info.outputs['Random'])
    h.L(hb.outputs[0], h.out.inputs['Surface'])
    return h.m
assign(O['CH_Hair'], hair_mat('MAT_Hair_Curly', 0.88, 0.32, 0.30))
assign(O['CH_Eyebrows_Hair'], hair_mat('MAT_Hair_Brows', 0.93, 0.28, 0.35))
# ================================================================= tank top (white ribbed cotton)
tank = O['CH_TankTop']
t = NT('MAT_Cotton_Rib')
P = t.metres(tank)
xs = t.n('ShaderNodeSeparateXYZ', Vector=P)
th = t.math('ARCTAN2', xs.outputs['X'], t.math('MULTIPLY', t.math('ADD', xs.outputs['Y'], 0.01), -1.0))
rib = t.math('SINE', t.math('MULTIPLY', th, 170.0))
ed = t.n('ShaderNodeAttribute', _attribute_name='edge_dist')
band = t.math('LESS_THAN', ed.outputs['Fac'], 0.011)
rib2 = t.math('SINE', t.math('MULTIPLY', th, 340.0))
ribs = t.mix(band, rib, rib2)
knit = t.n('ShaderNodeTexNoise', Vector=P, Scale=900.0, Detail=4.0)
dirt = t.n('ShaderNodeTexNoise', Vector=P, Scale=5.0, Detail=6.0, Roughness=0.65)
dmask = t.n('ShaderNodeMapRange', Value=dirt.outputs['Fac'], **{'From Min': 0.45, 'From Max': 0.75})
col = t.mix(t.math('MULTIPLY', dmask.outputs[0], 0.35), (0.80, 0.78, 0.74, 1), (0.66, 0.62, 0.55, 1))
nb = t.bump(ribs, 0.35, 0.0006)
nb = t.bump(knit.outputs['Fac'], 0.15, 0.0002, nb)
t.bsdf(**{'Base Color': col, 'Roughness': 0.88, 'Sheen Weight': 0.6, 'Sheen Roughness': 0.45, 'Sheen Tint': (1, 1, 1, 1), 'Normal': nb,
          'Subsurface Weight': 0.05, 'Subsurface Radius': (0.5, 0.5, 0.5), 'Subsurface Scale': 0.003})
assign(tank, t.m)
th_ = NT('MAT_Thread_White'); th_.bsdf(**{'Base Color': (0.74, 0.72, 0.68, 1), 'Roughness': 0.8, 'Sheen Weight': 0.4})
assign(O['CH_TankTop_Stitch'], th_.m)
# ================================================================= washed black denim
def denim(ob, name):
    d = NT(name)
    P = d.metres(ob)
    geo = d.n('ShaderNodeNewGeometry')
    xs = d.n('ShaderNodeSeparateXYZ', Vector=P)
    # twill: diagonal lines in the two vertical projection planes, blended by the normal
    def twill(a, b):
        return d.math('SINE', d.math('MULTIPLY', d.math('ADD', d.math('MULTIPLY', a, 0.75), b), 2 * math.pi / 0.0011))
    na = d.n('ShaderNodeSeparateXYZ', Vector=geo.outputs['Normal'])
    wx = d.math('ABSOLUTE', na.outputs['X'])
    tw = d.mix(wx, twill(xs.outputs['X'], xs.outputs['Z']), twill(xs.outputs['Y'], xs.outputs['Z']))
    slub = d.n('ShaderNodeTexNoise', Vector=d.vmath('MULTIPLY', P, (60, 60, 6)), Scale=1.0, Detail=5.0)
    base = d.mix(d.math('MULTIPLY', d.math('ADD', tw, 1.0), 0.5), (0.011, 0.011, 0.013, 1), (0.034, 0.034, 0.037, 1))
    wear = d.n('ShaderNodeAttribute', _attribute_name='wear')
    fn = d.n('ShaderNodeTexNoise', Vector=P, Scale=4.0, Detail=6.0, Roughness=0.6)
    fade = d.math('MULTIPLY', d.math('MULTIPLY', wear.outputs['Fac'], fn.outputs['Fac']), 1.6, clamp=True)
    streak = d.math('MULTIPLY', d.math('SUBTRACT', slub.outputs['Fac'], 0.42, clamp=True), 0.5)
    pt = d.n('ShaderNodeMapRange', Value=geo.outputs['Pointiness'], **{'From Min': 0.56, 'From Max': 0.66, 'To Min': 0.0, 'To Max': 0.25})
    f_all = d.math('ADD', d.math('ADD', fade, streak), pt.outputs[0], clamp=True)
    col = d.mix(f_all, base, (0.075, 0.072, 0.075, 1))
    nb = d.bump(tw, 0.18, 0.0005)
    nb = d.bump(slub.outputs['Fac'], 0.08, 0.001, nb)
    d.bsdf(**{'Base Color': col, 'Roughness': 0.9, 'Sheen Weight': 0.12, 'Sheen Roughness': 0.6, 'Sheen Tint': (0.3, 0.3, 0.32, 1), 'Normal': nb, 'Specular IOR Level': 0.3})
    return d.m
dm = denim(O['CH_Jeans'], 'MAT_Denim_Black')
for nm in ('CH_Jeans', 'CH_Jeans_Details', 'CH_Jeans_Waistband'):
    assign(O[nm], dm)
tj = NT('MAT_Thread_Denim'); tj.bsdf(**{'Base Color': (0.21, 0.19, 0.16, 1), 'Roughness': 0.75, 'Sheen Weight': 0.3})
assign(O['CH_Jeans_Stitch'], tj.m)
# ================================================================= leather belt, hardware
b = NT('MAT_Leather_Brown')
P = b.metres(O['CH_Belt'])
gr = b.n('ShaderNodeTexVoronoi', Vector=P, Scale=700.0, _feature='DISTANCE_TO_EDGE')
nz = b.n('ShaderNodeTexNoise', Vector=P, Scale=60.0, Detail=6.0)
col = b.mix(b.math('MULTIPLY', nz.outputs['Fac'], 0.5), (0.13, 0.065, 0.032, 1), (0.22, 0.12, 0.06, 1))
b.bsdf(**{'Base Color': col, 'Roughness': 0.48, 'Normal': b.bump(gr.outputs['Distance'], 0.25, 0.0003), 'Coat Weight': 0.15, 'Coat Roughness': 0.3})
assign(O['CH_Belt'], b.m)
gm = NT('MAT_Metal_Gunmetal'); gm.bsdf(**{'Base Color': (0.42, 0.40, 0.37, 1), 'Metallic': 1.0, 'Roughness': 0.32})
assign(O['CH_Jeans_Hardware'], gm.m)
# ================================================================= sneakers
def leather_white(name):
    w = NT(name)
    uvn = w.n('ShaderNodeUVMap', _uv_map='UVMap')
    P = w.n('ShaderNodeTexCoord').outputs['Object']
    gr = w.n('ShaderNodeTexVoronoi', Vector=P, Scale=900.0, _feature='DISTANCE_TO_EDGE')
    cr = w.n('ShaderNodeTexNoise', Vector=P, Scale=90.0, Detail=8.0, Roughness=0.7)
    # perforations on the toe box (UV u = position along the shoe, v = around)
    sep = w.n('ShaderNodeSeparateXYZ', Vector=uvn.outputs['UV'])
    u, v = sep.outputs['X'], sep.outputs['Y']
    gu = w.math('FRACT', w.math('MULTIPLY', u, 150.0)); gv = w.math('FRACT', w.math('MULTIPLY', v, 46.0))
    dd = w.math('ADD', w.math('POWER', w.math('SUBTRACT', gu, 0.5), 2.0), w.math('POWER', w.math('SUBTRACT', gv, 0.5), 2.0))
    hole = w.math('LESS_THAN', dd, 0.045)
    region = w.math('MULTIPLY', w.math('MULTIPLY', w.math('GREATER_THAN', u, 0.83), w.math('LESS_THAN', u, 0.965)),
                    w.math('MULTIPLY', w.math('GREATER_THAN', v, 0.27), w.math('LESS_THAN', v, 0.73)))
    perf = w.math('MULTIPLY', hole, region)
    dirt = w.n('ShaderNodeTexNoise', Vector=P, Scale=25.0, Detail=6.0)
    dm_ = w.n('ShaderNodeMapRange', Value=dirt.outputs['Fac'], **{'From Min': 0.55, 'From Max': 0.8, 'To Max': 0.25})
    col = w.mix(dm_.outputs[0], (0.84, 0.84, 0.82, 1), (0.62, 0.6, 0.56, 1))
    col = w.mix(perf, col, (0.25, 0.25, 0.25, 1))
    nb = w.bump(gr.outputs['Distance'], 0.12, 0.0002)
    nb = w.bump(cr.outputs['Fac'], 0.06, 0.0004, nb)
    nb = w.bump(w.math('SUBTRACT', 1.0, perf), 0.6, 0.0006, nb)
    w.bsdf(**{'Base Color': col, 'Roughness': 0.42, 'Normal': nb, 'Coat Weight': 0.1, 'Coat Roughness': 0.25})
    return w.m
lw = leather_white('MAT_Leather_White')
lw2 = NT('MAT_Leather_White_Plain')
P = lw2.n('ShaderNodeTexCoord').outputs['Object']
gr = lw2.n('ShaderNodeTexVoronoi', Vector=P, Scale=900.0, _feature='DISTANCE_TO_EDGE')
lw2.bsdf(**{'Base Color': (0.84, 0.84, 0.82, 1), 'Roughness': 0.45, 'Normal': lw2.bump(gr.outputs['Distance'], 0.12, 0.0002)})
mid = NT('MAT_Rubber_Midsole'); P = mid.n('ShaderNodeTexCoord').outputs['Object']
nz = mid.n('ShaderNodeTexNoise', Vector=P, Scale=300.0, Detail=4.0)
mid.bsdf(**{'Base Color': (0.86, 0.86, 0.84, 1), 'Roughness': 0.55, 'Normal': mid.bump(nz.outputs['Fac'], 0.05, 0.0002)})
outm = NT('MAT_Rubber_Outsole'); P = outm.n('ShaderNodeTexCoord').outputs['Object']
xs = outm.n('ShaderNodeSeparateXYZ', Vector=P)
tread = outm.math('SINE', outm.math('MULTIPLY', outm.math('ADD', xs.outputs['Y'], outm.math('MULTIPLY', xs.outputs['X'], 0.4)), 900.0))
outm.bsdf(**{'Base Color': (0.5, 0.5, 0.5, 1), 'Roughness': 0.8, 'Normal': outm.bump(tread, 0.5, 0.001)})
lace = NT('MAT_Lace_Cotton'); P = lace.n('ShaderNodeTexCoord').outputs['Object']
wv = lace.n('ShaderNodeTexWave', Vector=P, Scale=600.0, _wave_type='BANDS', _bands_direction='DIAGONAL')
lace.bsdf(**{'Base Color': (0.88, 0.88, 0.86, 1), 'Roughness': 0.9, 'Sheen Weight': 0.5, 'Normal': lace.bump(wv.outputs['Fac'], 0.3, 0.0003)})
silver = NT('MAT_Silver')
P = silver.n('ShaderNodeTexCoord').outputs['Object']
sc_ = silver.n('ShaderNodeTexNoise', Vector=silver.vmath('MULTIPLY', P, (4000, 30, 30)), Scale=1.0, Detail=3.0)
rr = silver.n('ShaderNodeMapRange', Value=sc_.outputs['Fac'], **{'To Min': 0.12, 'To Max': 0.24})
silver.bsdf(**{'Base Color': (0.93, 0.93, 0.94, 1), 'Metallic': 1.0, 'Roughness': rr})
st_w = NT('MAT_Thread_Shoe'); st_w.bsdf(**{'Base Color': (0.8, 0.8, 0.78, 1), 'Roughness': 0.8})
for ob in O:
    if not ob.name.startswith('CH_Shoe_'): continue
    if 'Upper' in ob.name: assign(ob, lw)
    elif 'Tongue' in ob.name or 'Collar' in ob.name: assign(ob, lw2)
    elif 'Sole' in ob.name: assign(ob, mid.m, outm.m)
    elif 'Laces' in ob.name: assign(ob, lace.m)
    elif 'Eyelets' in ob.name: assign(ob, silver.m)
    elif 'Stitch' in ob.name: assign(ob, st_w.m)
# ================================================================= jewelry and watch
for nm in ('CH_Necklace_Chain', 'CH_Necklace_Cross', 'CH_Bracelet_R'):
    assign(O[nm], silver.m)
wc = NT('MAT_Watch_Steel_Black'); wc.bsdf(**{'Base Color': (0.06, 0.06, 0.065, 1), 'Metallic': 1.0, 'Roughness': 0.28})
assign(O['CH_Watch_Case'], wc.m); assign(O['CH_Watch_Metal'], wc.m)
dial = NT('MAT_Watch_Dial'); P = dial.n('ShaderNodeTexCoord').outputs['Object']
nz = dial.n('ShaderNodeTexNoise', Vector=P, Scale=2000.0)
dial.bsdf(**{'Base Color': (0.015, 0.016, 0.02, 1), 'Roughness': 0.35, 'Metallic': 0.3, 'Normal': dial.bump(nz.outputs['Fac'], 0.05, 0.0001)})
assign(O['CH_Watch_Dial'], dial.m)
hd = NT('MAT_Watch_Hands'); hd.bsdf(**{'Base Color': (0.9, 0.9, 0.88, 1), 'Roughness': 0.3, 'Metallic': 0.6})
assign(O['CH_Watch_Hands'], hd.m)
gl = NT('MAT_Watch_Crystal'); gl.bsdf(**{'Base Color': (1, 1, 1, 1), 'Roughness': 0.0, 'Transmission Weight': 1.0, 'IOR': 1.52})
assign(O['CH_Watch_Glass'], gl.m)
bpy.ops.wm.save_as_mainfile(filepath='../out/char_c1.blend')
print('materials', len([m for m in bpy.data.materials if m.users]), 'C1 saved %.1f s' % (time.time() - t0))
