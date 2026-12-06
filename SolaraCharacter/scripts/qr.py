"""Quick look render: python qr.py file.blend out.png view [action frame]"""
import bpy, sys, math
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
bpy.ops.wm.open_mainfile(filepath=a[0])
out, view = a[1], a[2]
SC = bpy.context.scene
rig = bpy.data.objects['RIG_Character']
if len(a) > 3 and a[3] != '-':
    act = bpy.data.actions[a[3]]
    rig.animation_data_create(); rig.animation_data.action = act; rig.animation_data.action_slot = act.slots[0]
    SC.frame_set(int(a[4]))
elif len(a) > 4:
    SC.frame_set(int(a[4]))
def mat_hair():
    m = bpy.data.materials.get('QR_hair')
    if m: return m
    m = bpy.data.materials.new('QR_hair'); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    h = nt.nodes.new('ShaderNodeBsdfHairPrincipled'); o = nt.nodes.new('ShaderNodeOutputMaterial')
    h.parametrization = 'MELANIN'
    for i in h.inputs:
        if i.name == 'Melanin': i.default_value = .88
        if i.name == 'Roughness': i.default_value = .35
    nt.links.new(h.outputs[0], o.inputs[0]); return m
for o in bpy.data.objects:
    if o.type == 'CURVES' and not o.data.materials:
        o.data.materials.append(mat_hair())
    if o.type == 'MESH' and not o.data.materials and not o.name.startswith('WGT'):
        m = bpy.data.materials.get('QR_grey') or bpy.data.materials.new('QR_grey'); o.data.materials.append(m)
for o in bpy.data.objects:
    if o.name.startswith('WGT'): o.hide_render = True
VIEWS = {  # target, distance, yaw(deg, 0=front), pitch, lens
 'head': ((0, -0.06, 1.76), 0.75, 0, 2, 85), 'head34': ((0, -0.06, 1.76), 0.75, 35, 4, 85), 'headside': ((0, -0.06, 1.76), 0.75, 90, 2, 85),
 'headback': ((0, -0.06, 1.76), 0.75, 180, 8, 85), 'headtop': ((0, -0.06, 1.78), 0.75, 25, 40, 85),
 'full': ((0, 0, 0.92), 4.6, 0, 3, 50), 'full34': ((0, 0, 0.92), 4.6, 35, 3, 50), 'fullside': ((0, 0, 0.92), 4.6, 90, 3, 50), 'fullback': ((0, 0, 0.92), 4.6, 180, 3, 50),
 'feet': ((0.0, -0.08, 0.08), 1.1, 30, 18, 60), 'foot': ((0.21, -0.08, 0.06), 0.6, 60, 18, 60), 'footm': ((0.21, -0.08, 0.06), 0.6, -50, 12, 60), 'torso': ((0, -0.05, 1.3), 1.6, 20, 2, 60),
 'hips': ((0, 0, 0.9), 1.6, 25, 2, 60), 'hipsback': ((0, 0, 0.9), 1.6, 200, 2, 60), 'wrist': ((0.55, -0.2, 1.16), 0.45, 70, 10, 70),
 'neck': ((0, -0.1, 1.48), 0.6, 10, 5, 70),
}
tg, dist, yaw, pitch, lens = VIEWS[view]
tg = Vector(tg); tg.z += rig.location.z
yaw, pitch = math.radians(yaw), math.radians(pitch)
d = Vector((math.sin(yaw) * math.cos(pitch), -math.cos(yaw) * math.cos(pitch), math.sin(pitch)))
cam = bpy.data.objects.new('QRcam', bpy.data.cameras.new('QRcam')); SC.collection.objects.link(cam)
cam.data.lens = lens; cam.location = tg + d * dist
cam.rotation_euler = (tg - cam.location).to_track_quat('-Z', 'Y').to_euler(); SC.camera = cam
for i, (yy, pp, e, s) in enumerate(((-35, 35, 260, 1.5), (60, 15, 90, 2.5), (170, 45, 220, 1))):
    L = bpy.data.objects.new('QRL%d' % i, bpy.data.lights.new('QRL%d' % i, 'AREA')); SC.collection.objects.link(L)
    L.data.energy = e; L.data.size = s
    y_, p_ = math.radians(yy), math.radians(pp)
    L.location = tg + Vector((math.sin(y_) * math.cos(p_), -math.cos(y_) * math.cos(p_), math.sin(p_))) * 3
    L.rotation_euler = (tg - L.location).to_track_quat('-Z', 'Y').to_euler()
if not SC.world: SC.world = bpy.data.worlds.new('W')
SC.world.use_nodes = True; SC.world.node_tree.nodes['Background'].inputs[0].default_value = (.08, .085, .09, 1)
SC.render.engine = 'CYCLES'; SC.cycles.device = 'CPU'; SC.cycles.samples = int(a[5]) if len(a) > 5 else 24
SC.cycles.use_denoising = True
SC.render.resolution_x = SC.render.resolution_y = 640 if view.startswith(('head', 'foot', 'wrist', 'neck')) else 520
if view.startswith('full'): SC.render.resolution_x, SC.render.resolution_y = 420, 760
SC.render.film_transparent = False
SC.render.filepath = out
bpy.ops.render.render(write_still=True)
