"""Render every showcase camera. args: out_dir scale samples [cams...]"""
import bpy, sys, os, math, numpy as np
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:]
out, scale, samples = a[0], float(a[1]), int(a[2])
only = a[3:]
bpy.ops.wm.open_mainfile(filepath='../out/solara_character.blend')
SC = bpy.context.scene
SC.frame_set(int(SC['showcase_frame']))
SC.cycles.samples = samples
O = bpy.data.objects
def center(name):
    dg = bpy.context.evaluated_depsgraph_get()
    ob = O[name]; ev = ob.evaluated_get(dg); m = ev.to_mesh()
    P = np.array([ob.matrix_world @ v.co for v in m.vertices]); ev.to_mesh_clear(); return Vector(P.mean(0))
def aim_watch(cw):
    rig = O['RIG_Character']
    c = center('CH_Watch_Dial')
    a = rig.matrix_world @ rig.pose.bones['lowerarm02.L'].head; b = rig.matrix_world @ rig.pose.bones['wrist.L'].head
    ax = (b - a).normalized(); q = a + ax * (c - a).dot(ax)
    n = (c - q).normalized()                       # out of the back of the wrist, through the dial
    d = (n * 0.8 + Vector((0, -1, 0.2)) * 0.5).normalized()
    cw.location = c + d * 0.36
    cw.rotation_euler = (c - cw.location).to_track_quat('-Z', 'Y').to_euler(); cw.data.dof.focus_distance = 0.36
os.makedirs(out, exist_ok=True)
for ob in O:
    if ob.type != 'CAMERA' or (only and ob.name not in only): continue
    SC.camera = ob
    SC.frame_set(int(SC['showcase_frame']) + int(round(ob.get('turn', 0) / 360 * 240)))
    if ob.name == 'CAM_Watch': aim_watch(ob)
    rx, ry = ob.get('res', (1200, 1500))
    SC.render.resolution_x, SC.render.resolution_y = int(rx * scale), int(ry * scale)
    SC.render.filepath = os.path.join(out, ob.name + '.png')
    bpy.ops.render.render(write_still=True)
    print('rendered', ob.name, flush=True)
