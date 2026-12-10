"""
moto_anim_generator.py — Blender (4.2+) animation generator for the motorcycle ride / low-speed tip / stand-on-bike /
head-grab reaction sequence, targeting the UE5 Mannequin (Manny / Quinn) bone names.

Run inside Blender (Scripting tab → Run Script) or headless:
    blender --background --python moto_anim_generator.py -- --rig SKM_Manny --out //moto_fbx
    blender --background --python moto_anim_generator.py -- --proxy --out /tmp/moto_fbx

Arguments (after "--"):
    --rig NAME        armature object to animate (e.g. the SKM_Manny armature imported from an FBX exported out of UE5).
    --proxy           build a UE5-named proxy skeleton + skinned proxy mesh instead (its clips import straight onto SK_Mannequin).
    --out DIR         where the FBX files, curves JSON and preview data go (default: //moto_fbx next to the .blend,
                      or ./moto_fbx when the file is unsaved).
    --no-export       build the actions only.

What it produces (60 fps, quaternion rotation, Bézier keys with auto-clamped handles = ease-in/ease-out, no Euler
gimbal lock, quaternion sign continuity enforced per bone):
    Anim_Moto_Ride_Lean_Blend            271 f (4.5 s)  seated ride. Lean holds: frames 75–105 full LEFT,
                                                        180–210 full RIGHT, 0 / 270 neutral. Frames 105→180 are a
                                                        linear, bounce-free sweep from full LEFT (lean +1) through
                                                        neutral (142.5) to full RIGHT (lean -1): the AnimBP samples
                                                        it with a Sequence Evaluator, time = 1.75 + 0.625·(1 − lean) s.
    Anim_Moto_LowSpeedTip_To_Crouch      102 f (1.7 s)  seated → hands release (0.22 s) → crouch/kneel over the bike.
    Anim_Moto_StandOnBike_Rise           138 f (2.3 s)  crouch → stand on the side of the downed bike (root motion).
    Anim_Moto_Reaction_HeadGrab_Additive 426 f (7.1 s)  head-grab / disbelief / sigh / weight-shift idle.
                                                        Import as Local Space additive, base = its own frame 0.
    Anim_Moto_GetUp_FaceDown             132 f (2.2 s)  prone → hands and knees → kneeling lunge → stand (root motion).
    Anim_Moto_GetUp_FaceUp               140 f (2.33 s) supine → sit up → squat → stand (root motion).
moto_report.json also lists bike_sockets_cm_from_RiderRoot: where to put the Seat / Grip_L / Grip_R / Peg_L / Peg_R
sockets on the bike mesh relative to its RiderRoot socket for this exact rig (docs/01_Blender.md).
Plus moto_curves.json (HandIK_Alpha / FootIK_Alpha / PelvisLock_Alpha keys per clip) which the UE Python importer
(ue5/Python/import_moto_anims.py) writes onto the sequences as float curves.

HOW THE POSING WORKS (rig-agnostic)
Poses are authored in a canonical character frame: X = character's left, Y = back, Z = up, metres, ground under the
rest pelvis = origin. The script detects the rig's own up / left / back axes and its leg length, so the same poses
drive a generated proxy, an imported UE5 Manny (cm, X-along-bone axes) or any rig with these bone names. Every bone
gets an armature-space rotation delta D relative to its parent; Blender's local pose basis is then
L = R_rest⁻¹ · D · R_rest, which depends only on that bone's rest matrix. Limbs are placed with analytic two-bone IK
(hand → handlebar grip, ankle → foot peg / bike surface, hands → sides of the head) plus aim rotations for
hands and feet, so contacts are exact at every authored key regardless of the rig's bone roll.
Overlapping action: clavicles / neck / head keys are written 3–5 frames after the pelvis/spine keys of the same pose
(follow-through), except where they would break a hand IK contact (the ride clip lags only neck and head).
"""
import bpy, sys, os, json, math
from mathutils import Vector, Quaternion, Matrix

FPS = 60
UE_BONES = ['root', 'pelvis', 'spine_01', 'spine_02', 'spine_03', 'spine_04', 'spine_05', 'neck_01', 'head',
            'clavicle_l', 'upperarm_l', 'lowerarm_l', 'hand_l', 'clavicle_r', 'upperarm_r', 'lowerarm_r', 'hand_r',
            'thigh_l', 'calf_l', 'foot_l', 'ball_l', 'thigh_r', 'calf_r', 'foot_r', 'ball_r']
SPINE = ['spine_01', 'spine_02', 'spine_03', 'spine_04', 'spine_05']

# --------------------------------------------------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------------------------------------------------
def V(x, y, z): return Vector((x, y, z))
def rot(p=0.0, b=0.0, y=0.0):
    """canonical delta rotation: p = pitch forward (+X axis), b = side bend toward the character's left (+Y axis),
    y = yaw toward the character's left (+Z axis). Applied yaw ∘ pitch ∘ bend."""
    return Quaternion((0, 0, 1), y) @ Quaternion((1, 0, 0), p) @ Quaternion((0, 1, 0), b)
def lerp(a, b, t): return a + (b - a) * t
def smooth(t): t = max(0.0, min(1.0, t)); return t * t * (3 - 2 * t)
def mirror(v): return V(-v.x, v.y, v.z)

# --------------------------------------------------------------------------------------------------------------------
# proxy skeleton (UE5 Manny-like proportions, A-pose, metres, facing -Y) + skinned proxy mesh
# --------------------------------------------------------------------------------------------------------------------
PROXY = {  # name: (head, tail, parent)
    'root': (V(0, 0, 0), V(0, 0.18, 0), None),
    'pelvis': (V(0, 0.0, 0.98), V(0, 0.0, 1.06), 'root'),
    'spine_01': (V(0, 0.0, 1.03), V(0, 0.0, 1.12), 'pelvis'),
    'spine_02': (V(0, 0.0, 1.12), V(0, 0.0, 1.21), 'spine_01'),
    'spine_03': (V(0, 0.0, 1.21), V(0, 0.0, 1.30), 'spine_02'),
    'spine_04': (V(0, 0.0, 1.30), V(0, 0.0, 1.38), 'spine_03'),
    'spine_05': (V(0, 0.0, 1.38), V(0, 0.0, 1.48), 'spine_04'),
    'neck_01': (V(0, 0.0, 1.48), V(0, -0.01, 1.57), 'spine_05'),
    'head': (V(0, -0.01, 1.57), V(0, -0.01, 1.77), 'neck_01'),
    'clavicle_l': (V(0.03, -0.02, 1.43), V(0.17, 0.02, 1.45), 'spine_05'),
    'upperarm_l': (V(0.18, 0.02, 1.44), V(0.385, 0.03, 1.235), 'clavicle_l'),
    'lowerarm_l': (V(0.385, 0.03, 1.235), V(0.565, 0.0, 1.055), 'upperarm_l'),
    'hand_l': (V(0.565, 0.0, 1.055), V(0.625, -0.02, 0.995), 'lowerarm_l'),
    'thigh_l': (V(0.09, 0.0, 0.95), V(0.10, 0.0, 0.52), 'pelvis'),
    'calf_l': (V(0.10, 0.0, 0.52), V(0.10, 0.03, 0.09), 'thigh_l'),
    'foot_l': (V(0.10, 0.03, 0.09), V(0.10, -0.10, 0.02), 'calf_l'),
    'ball_l': (V(0.10, -0.10, 0.02), V(0.10, -0.17, 0.02), 'foot_l'),
}
for n in list(PROXY):
    if n.endswith('_l'):
        h, t, p = PROXY[n]
        PROXY[n[:-2] + '_r'] = (mirror(h), mirror(t), p[:-2] + '_r' if p.endswith('_l') else p)

def build_proxy(name='SK_MotoProxy'):
    arm = bpy.data.armatures.new(name)
    obj = bpy.data.objects.new('Armature', arm)  # an armature object named "Armature" is skipped by the UE importer
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode='EDIT')
    for n in UE_BONES:
        h, t, p = PROXY[n]
        eb = arm.edit_bones.new(n); eb.head, eb.tail = h, t; eb.roll = 0.0
        if p: eb.parent = arm.edit_bones[p]; eb.use_connect = False
    bpy.ops.object.mode_set(mode='OBJECT')
    # rigid-skinned box mesh so UE can create a Skeleton asset from it
    import bmesh
    me = bpy.data.meshes.new(name + '_Mesh'); bm = bmesh.new(); groups = []
    for n in UE_BONES[1:]:
        h, t, _ = PROXY[n]; d = t - h; L = d.length
        w = 0.09 if n in ('pelvis', 'head') or n.startswith('spine') else 0.05
        if n.startswith(('hand', 'ball')): w = 0.04
        q = d.to_track_quat('Z', 'Y')
        ret = bmesh.ops.create_cube(bm, size=1.0)
        vs = ret['verts']
        for v in vs:
            c = Vector((v.co.x * w, v.co.y * w, (v.co.z + 0.5) * L))
            v.co = h + q @ c
        groups.append((n, [v.index for v in vs]))
    bm.verts.index_update(); bm.to_mesh(me); bm.free()
    mobj = bpy.data.objects.new('SK_MotoProxy', me); bpy.context.scene.collection.objects.link(mobj)
    for n, ids in groups:
        vg = mobj.vertex_groups.new(name=n); vg.add(ids, 1.0, 'REPLACE')
    mobj.parent = obj; mod = mobj.modifiers.new('Armature', 'ARMATURE'); mod.object = obj
    return obj

# --------------------------------------------------------------------------------------------------------------------
# rig adapter: canonical frame ↔ armature space, rest data, FK/IK pose solver
# --------------------------------------------------------------------------------------------------------------------
class Rig:
    def __init__(self, obj):
        self.obj = obj; B = obj.data.bones
        missing = [n for n in UE_BONES if n not in B]
        if missing: raise RuntimeError('armature %s is missing UE5 bones: %s' % (obj.name, missing))
        self.R = {b.name: b.matrix_local.to_quaternion() for b in B}
        self.H = {b.name: b.head_local.copy() for b in B}
        self.T = {b.name: b.tail_local.copy() for b in B}
        self.parent = {b.name: (b.parent.name if b.parent else None) for b in B}
        self.order = []
        def walk(b):
            self.order.append(b.name)
            # neck chain before clavicles so head-relative hand targets can be resolved
            for c in sorted(b.children, key=lambda c: (0 if c.name.startswith('neck') else 1, c.name)): walk(c)
        for b in B:
            if b.parent is None: walk(b)
        H = self.H
        up = (H['head'] - H['pelvis']).normalized()
        left = (H['thigh_l'] - H['thigh_r']); left = (left - up * left.dot(up)).normalized()
        back = up.cross(left).normalized()
        self.F = Matrix((left, back, up)).transposed()       # columns = canonical axes in armature space
        self.Fq = self.F.to_quaternion()
        legL = (H['calf_l'] - H['thigh_l']).length + (H['foot_l'] - H['calf_l']).length
        self.s = legL / 0.86                                   # canonical leg length 0.86 m
        foot_low = min((self.F.transposed() @ (H[n] - H['pelvis'])).z for n in ('ball_l', 'ball_r'))
        pel_h = -foot_low + 0.02 * self.s
        self.O = H['pelvis'] - up * pel_h                      # canonical origin: ground under the rest pelvis
        self.canon_pelvis_h = pel_h / self.s

    def to_arm(self, p): return self.O + self.F @ (p * self.s)
    def to_can(self, p): return (self.F.transposed() @ (p - self.O)) / self.s
    def qarm(self, qc): return self.Fq @ qc @ self.Fq.conjugated()
    def rest_dir(self, n, child=None):
        if child: return (self.H[child] - self.H[n]).normalized()
        return (self.T[n] - self.H[n]).normalized()

    def solve(self, pose):
        """pose (canonical): root (Vector), pelvis_pos (Vector, rest pelvis is (0,0,canon_pelvis_h)), rot {bone: Quat},
        arms {side: {target, pole, hand_dir} | {head_offset, pole, hand_dir}}, legs {side: {target, pole, foot_dir, ball_dir}}.
        Returns basis {bone: (Quaternion, Vector|None)} and armature-space head positions."""
        G, P, out = {}, {}, {}
        rots = {k: self.qarm(q) for k, q in pose.get('rot', {}).items()}
        aims = {}
        ik_pending = {}
        for side in ('l', 'r'):
            if side in pose.get('arms', {}): ik_pending['upperarm_' + side] = ('arm', side)
            if side in pose.get('legs', {}): ik_pending['thigh_' + side] = ('leg', side)
        for n in self.order:
            p = self.parent[n]; Gp = G[p] if p else Quaternion(); Pp = P[p] if p else None
            pos = (Pp + Gp @ (self.H[n] - self.H[p])) if p else self.H[n].copy()
            loc = None
            if n == 'root' and 'root' in pose:
                want = self.to_arm(pose['root']) - self.O + self.H['root']
                loc = self.R[n].conjugated() @ (want - pos); pos = want
            if n == 'pelvis' and 'pelvis_pos' in pose:
                want = self.to_arm(pose['pelvis_pos'] + pose.get('root', V(0, 0, 0)))
                off = want - pos
                loc = self.R[n].conjugated() @ (Gp.conjugated() @ off); pos = want
            if n in ik_pending:
                kind, side = ik_pending[n]; self._ik(kind, side, pose, pos, Gp, P, G, aims)
            if n in aims:
                tgt = aims[n]
                cur = Gp @ (self.rest_dir(n, self._aim_child(n)))
                S = cur.rotation_difference(tgt)
                D = Gp.conjugated() @ S @ Gp
            else:
                D = rots.get(n, Quaternion())
            G[n] = Gp @ D; P[n] = pos
            out[n] = (self.R[n].conjugated() @ D @ self.R[n], loc)
        return out, P, G

    def _aim_child(self, n):
        side = n[-1]
        return {'upperarm': 'lowerarm_', 'lowerarm': 'hand_', 'thigh': 'calf_', 'calf': 'foot_', 'foot': 'ball_'}.get(n[:-2], None) and \
            {'upperarm': 'lowerarm_', 'lowerarm': 'hand_', 'thigh': 'calf_', 'calf': 'foot_', 'foot': 'ball_'}[n[:-2]] + side

    def _ik(self, kind, side, pose, A, Gp, P, G, aims):
        if kind == 'arm':
            up, lo, end = 'upperarm_' + side, 'lowerarm_' + side, 'hand_' + side
            spec = pose['arms'][side]
            if 'head_offset' in spec:  # target relative to the posed head (hands on head follow head motion)
                hq = G['head']; T = P['head'] + hq @ (self.F @ (spec['head_offset'] * self.s))
            else:
                T = self.to_arm(spec['target'] + pose.get('root', V(0, 0, 0)))
        else:
            up, lo, end = 'thigh_' + side, 'calf_' + side, 'foot_' + side
            spec = pose['legs'][side]; T = self.to_arm(spec['target'] + pose.get('root', V(0, 0, 0)))
        l1 = (self.H[lo] - self.H[up]).length; l2 = (self.H[end] - self.H[lo]).length
        pole = A + self.F @ (spec['pole'] * self.s)
        d = T - A; dist = max(1e-5, min(d.length, (l1 + l2) * 0.9995)); n = d.normalized()
        ca = max(-1.0, min(1.0, (l1 * l1 + dist * dist - l2 * l2) / (2 * l1 * dist)))
        pl = pole - A; bend = (pl - n * pl.dot(n))
        if bend.length < 1e-6: bend = self.F @ V(0, -1, 0)
        bend.normalize()
        E = A + n * (ca * l1) + bend * (math.sqrt(max(0.0, 1 - ca * ca)) * l1)
        Tc = A + n * dist
        aims[up] = (E - A).normalized(); aims[lo] = (Tc - E).normalized()
        if kind == 'arm' and 'hand_dir' in spec: aims[end] = (self.F @ spec['hand_dir']).normalized()
        if kind == 'leg':
            aims[end] = (self.F @ spec.get('foot_dir', V(0, -0.82, -0.57))).normalized()
            aims['ball_' + side] = (self.F @ spec.get('ball_dir', V(0, -1, 0))).normalized()

# --------------------------------------------------------------------------------------------------------------------
# POSE LIBRARY (canonical metres; bike faces -Y; X = rider's left)
# --------------------------------------------------------------------------------------------------------------------
GRIP_L, GRIP_R = V(0.31, -0.56, 0.97), V(-0.31, -0.56, 0.97)
PEG_L, PEG_R = V(0.17, 0.10, 0.36), V(-0.17, 0.10, 0.36)
ANKLE_FROM_BALL = V(0, 0.115, 0.075)
SEAT_PELVIS = V(0, 0.02, 0.84)

def ride_pose(lean=0.0, bounce=0.0):
    """seated, tucked sport-bike pose. lean: +1 = full lean into a LEFT turn (inside = +X), -1 = right turn.
    The bike's own roll comes from attaching the rider to the bike; this is the rider's hang-off on top of it:
    hips slide to the inside, spine curves in, head yaws to the apex and counter-rolls to keep the eyes level."""
    L = lean
    r = {'pelvis': rot(0.26 + bounce * 0.4, 0.10 * L, 0.04 * L)}
    for i, s in enumerate(SPINE): r[s] = rot([0.10, 0.09, 0.07, 0.05, 0.03][i] - bounce * 0.08, 0.055 * L, 0.02 * L)
    r['neck_01'] = rot(-0.30 - bounce * 0.2, -0.16 * L, 0.18 * L)
    r['head'] = rot(-0.26, -0.20 * L, 0.20 * L)
    r['clavicle_l'] = rot(0.0, 0.0, 0.10); r['clavicle_r'] = rot(0.0, 0.0, -0.10)
    pel = SEAT_PELVIS + V(0.075 * L, 0.0, bounce * 0.012)
    inside_l = max(0.0, L); inside_r = max(0.0, -L)
    return {
        'pelvis_pos': pel, 'rot': r,
        'arms': {'l': {'target': GRIP_L, 'pole': V(0.40 + 0.1 * inside_l, 0.05, -0.80 - 0.2 * inside_l), 'hand_dir': V(-0.25, -0.85, -0.45)},
                 'r': {'target': GRIP_R, 'pole': V(-0.40 - 0.1 * inside_r, 0.05, -0.80 - 0.2 * inside_r), 'hand_dir': V(0.25, -0.85, -0.45)}},
        'legs': {'l': {'target': PEG_L + ANKLE_FROM_BALL, 'pole': V(0.25 + 0.35 * inside_l, -0.6, 0.15)},
                 'r': {'target': PEG_R + ANKLE_FROM_BALL, 'pole': V(-0.25 - 0.35 * inside_r, -0.6, 0.15)}},
        'curves': {'HandIK_Alpha': 1.0, 'FootIK_Alpha': 1.0, 'PelvisLock_Alpha': 1.0}}

# bike lying on its LEFT side after the tip: its right flank faces up. Surface points (canonical, root-space at the
# moment the slide ends): engine cover low and rear, fuel tank high and forward -> uneven footing.
SURF_REAR, SURF_FRONT = V(0.34, 0.08, 0.40), V(0.16, -0.20, 0.45)

def crouch_pose():
    """low athletic crouch / kneel on the bike's flank: right foot planted on the tank, left knee down on the engine
    cover, right hand braced on the tank, left arm out for balance."""
    r = {'pelvis': rot(0.38, 0.06, -0.10)}
    for i, s in enumerate(SPINE): r[s] = rot([0.12, 0.10, 0.08, 0.05, 0.03][i], 0.02, -0.03)
    r['neck_01'] = rot(-0.30, 0, 0.05); r['head'] = rot(-0.22, 0, 0.08)
    r['clavicle_l'] = rot(0, 0, 0.05); r['clavicle_r'] = rot(0.05, 0, -0.08)
    return {'pelvis_pos': V(0.26, 0.06, 0.80), 'rot': r,
            'arms': {'l': {'target': V(0.62, -0.18, 1.02), 'pole': V(0.4, 0.2, -0.4), 'hand_dir': V(0.6, -0.5, -0.2)},
                     'r': {'target': SURF_FRONT + V(-0.02, -0.18, 0.06), 'pole': V(-0.4, 0.1, -0.2), 'hand_dir': V(0.1, -0.6, -0.8)}},
            'legs': {'l': {'target': V(0.38, 0.22, 0.525), 'pole': V(0.08, -0.9, -0.25), 'foot_dir': V(0, 0.55, -0.83), 'ball_dir': V(0, 0.35, -0.94)},
                     'r': {'target': SURF_FRONT + ANKLE_FROM_BALL, 'pole': V(-0.1, -0.7, 0.2)}},
            'curves': {'HandIK_Alpha': 0.0, 'FootIK_Alpha': 1.0, 'PelvisLock_Alpha': 0.0}}

def stand_pose(root, arms_out=0.0, wobble=0.0):
    """balanced stance on the bike flank (feet on uneven surface), canonical relative to the moved root."""
    sr = SURF_REAR - root; sf = SURF_FRONT - root
    mid = (sr + sf) * 0.5
    r = {'pelvis': rot(0.02, wobble * 0.05, -0.25)}
    for i, s in enumerate(SPINE): r[s] = rot(0.01, -wobble * 0.03, 0.03)
    r['neck_01'] = rot(0.02, wobble * 0.05, 0.1); r['head'] = rot(0.04, 0, 0.12)
    r['clavicle_l'] = rot(0, -0.06 * arms_out, 0); r['clavicle_r'] = rot(0, 0.06 * arms_out, 0)
    a = arms_out
    return {'root': root, 'pelvis_pos': V(mid.x + wobble * 0.02, mid.y + 0.04, mid.z + 0.93), 'rot': r,
            'arms': {'l': {'target': V(mid.x + 0.30 + 0.30 * a, mid.y - 0.03 * a, mid.z + 0.80 + 0.17 * a), 'pole': V(0.3, 0.4, -0.2), 'hand_dir': V(0.3 + 0.5 * a, 0, -1)},
                     'r': {'target': V(mid.x - 0.30 - 0.30 * a, mid.y - 0.03 * a, mid.z + 0.80 + 0.17 * a), 'pole': V(-0.3, 0.4, -0.2), 'hand_dir': V(-0.3 - 0.5 * a, 0, -1)}},
            'legs': {'l': {'target': sr + ANKLE_FROM_BALL, 'pole': V(0.1, -0.6, 0.1), 'foot_dir': V(-0.15, -0.80, -0.58)},
                     'r': {'target': sf + ANKLE_FROM_BALL, 'pole': V(-0.1, -0.6, 0.1), 'foot_dir': V(0.1, -0.82, -0.56)}},
            'curves': {'HandIK_Alpha': 0.0, 'FootIK_Alpha': 1.0, 'PelvisLock_Alpha': 0.0}}

ROOT_END = V(0.25, -0.06, 0.42)  # root motion of the rise: onto the bike flank

# --------------------------------------------------------------------------------------------------------------------
# CLIPS: list of (frame, pose, lag) — lag {bone: frames} for overlapping action
# --------------------------------------------------------------------------------------------------------------------
def clip_ride():
    keys = []
    def lean_at(f):
        if f <= 75: return smooth(f / 75.0)
        if f <= 105: return 1.0
        if f <= 180: return 1.0 - 2.0 * (f - 105) / 75.0   # linear sweep L -> R: the AnimBP samples this as the lean axis
        if f <= 210: return -1.0
        return -1.0 + smooth((f - 210) / 60.0)
    for f in range(0, 271, 15):
        # suspension bounce only outside the 105-180 lean sweep, so sampling the sweep gives pure lean (the live bounce
        # comes from the bike's suspension through CR_MotoSurfaceIK's PelvisOffset)
        b = 0.0 if (f in (0, 270) or 105 <= f <= 180) else (0.6 if (f // 15) % 2 else -0.6) * (0.5 if f in (75, 90, 195, 210) else 1.0)
        keys.append((f, ride_pose(lean_at(f), b)))
    return keys, {'neck_01': 4, 'head': 5}

def clip_tip():
    p0 = ride_pose(0.0)
    # 0.22 s (13 f): hands leave the grips, arms lift for balance, rider starts going over with the bike
    p1 = ride_pose(0.0); p1['pelvis_pos'] = SEAT_PELVIS + V(0.08, 0.0, 0.02)
    p1['arms'] = {'l': {'target': V(0.52, -0.42, 1.10), 'pole': V(0.4, 0.0, -0.4), 'hand_dir': V(0.3, -0.8, -0.3)},
                  'r': {'target': V(-0.24, -0.50, 1.08), 'pole': V(-0.4, 0.0, -0.4), 'hand_dir': V(-0.2, -0.8, -0.4)}}
    p1['rot']['pelvis'] = rot(0.24, 0.12, 0.0); p1['rot']['head'] = rot(-0.15, -0.15, 0.25)
    p1['curves'] = {'HandIK_Alpha': 0.0, 'FootIK_Alpha': 1.0, 'PelvisLock_Alpha': 0.6}
    # 30 f: legs gather off the pegs toward the frame, body drops with the bike
    p2 = crouch_pose(); p2['pelvis_pos'] = V(0.18, 0.05, 0.78)
    p2['legs'] = {'l': {'target': V(0.30, 0.25, 0.52), 'pole': V(0.3, -0.6, 0.0)}, 'r': {'target': V(0.02, -0.05, 0.55), 'pole': V(-0.1, -0.7, 0.2)}}
    p2['arms']['r'] = {'target': V(0.0, -0.55, 0.85), 'pole': V(-0.4, 0, -0.3), 'hand_dir': V(0.1, -0.7, -0.7)}
    p2['rot']['pelvis'] = rot(0.45, 0.10, -0.05); p2['curves'] = {'HandIK_Alpha': 0.0, 'FootIK_Alpha': 0.5, 'PelvisLock_Alpha': 0.0}
    # 50 f: absorb — deepest point, right hand plants on the tank
    p3 = crouch_pose(); p3['pelvis_pos'] = V(0.25, 0.07, 0.72); p3['rot']['pelvis'] = rot(0.48, 0.08, -0.08)
    for i, s in enumerate(SPINE): p3['rot'][s] = rot([0.15, 0.12, 0.10, 0.06, 0.04][i], 0.02, -0.03)
    p4 = crouch_pose(); p4['pelvis_pos'] = V(0.26, 0.06, 0.82)
    p5 = crouch_pose()
    return [(0, p0), (13, p1), (30, p2), (50, p3), (72, p4), (101, p5)], {'clavicle_l': 4, 'clavicle_r': 4, 'neck_01': 3, 'head': 5}

def clip_rise():
    c = crouch_pose(); c['root'] = V(0, 0, 0)
    # 20 f: weight forward over the right foot, right hand pushes on the right knee
    p1 = crouch_pose(); p1['root'] = V(0.02, 0.0, 0.02); p1['pelvis_pos'] = V(0.22, 0.02, 0.80) - p1['root']
    p1['rot']['pelvis'] = rot(0.55, 0.04, -0.12)
    p1['arms']['r'] = {'target': SURF_FRONT + V(0.0, -0.12, 0.42) - p1['root'], 'pole': V(-0.4, 0.2, -0.2), 'hand_dir': V(0.1, -0.5, -0.85)}
    for k in ('l', 'r'):
        p1['legs'][k]['target'] = p1['legs'][k]['target'] - p1['root']
    p1['arms']['l']['target'] = p1['arms']['l']['target'] - p1['root']
    # 45 f: left foot comes through from the kneel and plants on the engine cover, hips start up
    rt = V(0.08, -0.02, 0.14)
    p2 = stand_pose(rt, arms_out=0.3); p2['pelvis_pos'] = V(0.20, -0.02, 0.88) - rt; p2['rot']['pelvis'] = rot(0.50, 0.0, -0.18)
    for i, s in enumerate(SPINE): p2['rot'][s] = rot(0.08, 0.0, 0.0)
    p2['arms']['r'] = {'target': SURF_FRONT + V(0.02, -0.08, 0.45) - rt, 'pole': V(-0.4, 0.2, -0.2), 'hand_dir': V(0.1, -0.5, -0.85)}
    # 75 f: rising, torso coming up, arms opening for balance
    rt3 = V(0.18, -0.05, 0.33)
    p3 = stand_pose(rt3, arms_out=0.8); p3['pelvis_pos'] = p3['pelvis_pos'] - V(0, 0, 0.10); p3['rot']['pelvis'] = rot(0.25, 0.0, -0.22)
    # 100 f: up — small balance overshoot to the left, arms out
    p4 = stand_pose(ROOT_END, arms_out=1.0, wobble=1.0)
    # 120 f: counter-wobble, arms lowering
    p5 = stand_pose(ROOT_END, arms_out=0.45, wobble=-0.5)
    p6 = stand_pose(ROOT_END, arms_out=0.0, wobble=0.0)
    for p in (p2, p3, p4, p5, p6): p['curves'] = {'HandIK_Alpha': 0.0, 'FootIK_Alpha': 1.0, 'PelvisLock_Alpha': 0.0}
    return [(0, c), (20, p1), (45, p2), (75, p3), (100, p4), (120, p5), (137, p6)], {'neck_01': 3, 'head': 4}

def clip_reaction():
    base = stand_pose(ROOT_END)
    def P(**kw):
        p = stand_pose(ROOT_END)
        for k, v in kw.items():
            if k == 'rot':
                p['rot'].update(v)
            else:
                p[k] = v
        return p
    grab = lambda: {'l': {'head_offset': V(0.11, 0.02, 0.07), 'pole': V(0.55, -0.15, 0.35), 'hand_dir': V(-0.45, 0.0, 0.85)},
                    'r': {'head_offset': V(-0.11, 0.02, 0.07), 'pole': V(-0.55, -0.15, 0.35), 'hand_dir': V(0.45, 0.0, 0.85)}}
    keys = [(0, base)]
    keys.append((25, P(rot={'spine_03': rot(-0.04), 'spine_04': rot(-0.03), 'clavicle_l': rot(0, -0.05, 0), 'clavicle_r': rot(0, 0.05, 0)})))
    keys.append((50, P(arms=grab(), rot={'neck_01': rot(-0.10), 'head': rot(-0.10), 'clavicle_l': rot(0, 0.12, 0), 'clavicle_r': rot(0, -0.12, 0)})))
    keys.append((70, P(arms=grab(), rot={'neck_01': rot(-0.30), 'head': rot(-0.32), 'spine_04': rot(-0.06), 'spine_05': rot(-0.06), 'clavicle_l': rot(0, 0.15, 0), 'clavicle_r': rot(0, -0.15, 0)})))
    keys.append((110, P(arms=grab(), rot={'neck_01': rot(-0.22, 0.14, 0.10), 'head': rot(-0.20, 0.16, 0.06), 'clavicle_l': rot(0, 0.15, 0), 'clavicle_r': rot(0, -0.15, 0)})))
    keys.append((150, P(arms=grab(), rot={'neck_01': rot(-0.22, -0.14, -0.10), 'head': rot(-0.20, -0.16, -0.06), 'clavicle_l': rot(0, 0.15, 0), 'clavicle_r': rot(0, -0.15, 0)})))
    keys.append((185, P(arms=grab(), rot={'neck_01': rot(-0.26, 0.08, 0.04), 'head': rot(-0.24, 0.08, 0.0), 'clavicle_l': rot(0, 0.13, 0), 'clavicle_r': rot(0, -0.13, 0)})))
    keys.append((222, P(arms=grab(), rot={'neck_01': rot(0.18), 'head': rot(0.16), 'spine_05': rot(0.05), 'clavicle_l': rot(0, 0.10, 0), 'clavicle_r': rot(0, -0.10, 0)})))
    # the sigh: arms drop, shoulders slump, spine rounds then recovers
    keys.append((262, P(rot={'spine_03': rot(0.07), 'spine_04': rot(0.06), 'neck_01': rot(0.15), 'head': rot(0.10), 'clavicle_l': rot(0, -0.10, 0), 'clavicle_r': rot(0, 0.10, 0)})))
    keys.append((300, P(rot={'spine_03': rot(0.03), 'neck_01': rot(0.06), 'head': rot(0.04)}, pelvis_pos=base['pelvis_pos'] + V(0.035, 0, -0.01))))
    sw = P(pelvis_pos=base['pelvis_pos'] + V(0.045, 0.0, -0.012), rot={'pelvis': rot(0.02, -0.05, -0.25), 'spine_02': rot(0, 0.03, 0)})
    keys.append((360, sw))
    keys.append((425, P(pelvis_pos=base['pelvis_pos'] + V(0.03, 0.0, -0.008))))
    for _, p in keys: p['curves'] = {'HandIK_Alpha': 0.0, 'FootIK_Alpha': 1.0, 'PelvisLock_Alpha': 0.0}
    return keys, {'clavicle_l': 3, 'clavicle_r': 3, 'neck_01': 4, 'head': 5}

# --------------------------------------------------------------------------------------------------------------------
# GET-UPS after a high-speed ragdoll. Convention shared with UMotoRiderComponent::RecoverFromRagdoll: frame 0 has the
# root directly under the pelvis; FACE DOWN lies with the head toward the character's forward (-Y), FACE UP lies with
# the feet forward (head toward +Y). Root motion carries the capsule to the final stance (feet under the root).
# Poses are authored in absolute canonical space and converted to root-relative with at_root().
# --------------------------------------------------------------------------------------------------------------------
GETUP_CURVES = {'HandIK_Alpha': 0.0, 'FootIK_Alpha': 0.0, 'PelvisLock_Alpha': 0.0}

def at_root(pose, root):
    """absolute canonical pose -> root-relative pose with root motion `root`."""
    pose['root'] = root
    pose['pelvis_pos'] = pose['pelvis_pos'] - root
    for limb in ('arms', 'legs'):
        for spec in pose.get(limb, {}).values():
            if 'target' in spec: spec['target'] = spec['target'] - root
    pose['curves'] = dict(GETUP_CURVES)
    return pose

def spine_rots(r, flex, bend=0.0, twist=0.0):
    for i, sb in enumerate(SPINE): r[sb] = rot(flex * [0.24, 0.22, 0.2, 0.18, 0.16][i], bend * 0.2, twist * 0.2)
    return r

def ground_stand(root, arms=0.0, lean=0.0, sway=0.0):
    """relaxed standing on flat ground, feet under the root (absolute canonical)."""
    r = spine_rots({'pelvis': rot(0.04 + lean, sway * 0.04, 0.0)}, 0.02)
    r['neck_01'] = rot(-0.02 - lean * 0.5); r['head'] = rot(0.02)
    r['clavicle_l'] = rot(0, -0.04 * arms, 0); r['clavicle_r'] = rot(0, 0.04 * arms, 0)
    a = arms
    return {'pelvis_pos': root + V(sway * 0.02, 0.0 - lean * 0.15, 0.935 - lean * 0.05), 'rot': r,
            'arms': {'l': {'target': root + V(0.22 + 0.12 * a, -0.02 - 0.10 * a, 0.86 + 0.10 * a), 'pole': V(0.15, 0.5, 0.0), 'hand_dir': V(0.1, -0.1 * a, -1)},
                     'r': {'target': root + V(-0.22 - 0.12 * a, -0.02 - 0.10 * a, 0.86 + 0.10 * a), 'pole': V(-0.15, 0.5, 0.0), 'hand_dir': V(-0.1, -0.1 * a, -1)}},
            'legs': {'l': {'target': root + V(0.11, 0.03, 0.085), 'pole': V(0.05, -0.6, 0.0)},
                     'r': {'target': root + V(-0.11, 0.03, 0.085), 'pole': V(-0.05, -0.6, 0.0)}}}

def clip_getup_facedown():
    """prone (head forward) -> hands under shoulders -> push back to hands and knees -> kneeling lunge on the right
    foot -> drive up, left foot steps through -> stand, small balance settle."""
    Z = V(0, 0, 0)
    # f0 prone, head turned to the left cheek, arms bent by the head, legs straight back, toes on the floor
    r0 = spine_rots({'pelvis': rot(math.pi / 2)}, 0.0)
    r0['neck_01'] = rot(-0.15, 0, 0.45); r0['head'] = rot(-0.05, 0, 0.45)
    p0 = at_root({'pelvis_pos': V(0, 0, 0.12), 'rot': r0,
                  'arms': {'l': {'target': V(0.34, -0.62, 0.05), 'pole': V(0.6, 0.2, 0.1), 'hand_dir': V(0.15, -1, -0.1)},
                           'r': {'target': V(-0.34, -0.62, 0.05), 'pole': V(-0.6, 0.2, 0.1), 'hand_dir': V(-0.15, -1, -0.1)}},
                  'legs': {'l': {'target': V(0.11, 0.885, 0.13), 'pole': V(0.05, 0.0, -1.0), 'foot_dir': V(0, 0.55, -0.83), 'ball_dir': V(0, 0.8, -0.6)},
                           'r': {'target': V(-0.11, 0.885, 0.13), 'pole': V(-0.05, 0.0, -1.0), 'foot_dir': V(0, 0.55, -0.83), 'ball_dir': V(0, 0.8, -0.6)}}}, Z)
    # f20 hands slide under the shoulders, head comes up to look forward
    r1 = spine_rots({'pelvis': rot(math.pi / 2)}, -0.15)
    r1['neck_01'] = rot(-0.35); r1['head'] = rot(-0.15)
    p1 = at_root({'pelvis_pos': V(0, 0, 0.12), 'rot': r1,
                  'arms': {'l': {'target': V(0.27, -0.36, 0.055), 'pole': V(0.35, 0.4, 0.6), 'hand_dir': V(0.1, -1, -0.05)},
                           'r': {'target': V(-0.27, -0.36, 0.055), 'pole': V(-0.35, 0.4, 0.6), 'hand_dir': V(-0.1, -1, -0.05)}},
                  'legs': {'l': {'target': V(0.11, 0.875, 0.13), 'pole': V(0.05, 0.0, -1.0), 'foot_dir': V(0, 0.55, -0.83), 'ball_dir': V(0, 0.8, -0.6)},
                           'r': {'target': V(-0.11, 0.875, 0.13), 'pole': V(-0.05, 0.0, -1.0), 'foot_dir': V(0, 0.55, -0.83), 'ball_dir': V(0, 0.8, -0.6)}}}, Z)
    # f31 hips rising, knees sliding forward along the floor
    r1b = spine_rots({'pelvis': rot(1.5)}, 0.05)
    r1b['neck_01'] = rot(-0.33); r1b['head'] = rot(-0.12)
    p1b = at_root({'pelvis_pos': V(0, 0.05, 0.30), 'rot': r1b,
                   'arms': {'l': {'target': V(0.27, -0.36, 0.065), 'pole': V(0.3, 0.5, 0.3), 'hand_dir': V(0.1, -1, -0.05)},
                            'r': {'target': V(-0.27, -0.36, 0.065), 'pole': V(-0.3, 0.5, 0.3), 'hand_dir': V(-0.1, -1, -0.05)}},
                   'legs': {'l': {'target': V(0.11, 0.84, 0.14), 'pole': V(0.03, 0.0, -1.0), 'foot_dir': V(0, 0.55, -0.83), 'ball_dir': V(0, 0.8, -0.6)},
                            'r': {'target': V(-0.11, 0.84, 0.14), 'pole': V(-0.03, 0.0, -1.0), 'foot_dir': V(0, 0.55, -0.83), 'ball_dir': V(0, 0.8, -0.6)}}}, Z)
    # f42 pushed back onto hands and knees (toes tucked)
    r2 = spine_rots({'pelvis': rot(1.45)}, 0.25)
    r2['neck_01'] = rot(-0.30); r2['head'] = rot(-0.10)
    kneel = lambda x: {'target': V(x, 0.52, 0.16), 'pole': V(0.0, -0.5, -0.9), 'foot_dir': V(0, 0.35, -0.94), 'ball_dir': V(0, -1, -0.1)}
    p2 = at_root({'pelvis_pos': V(0, 0.10, 0.50), 'rot': r2,
                  'arms': {'l': {'target': V(0.27, -0.36, 0.05), 'pole': V(0.3, 0.5, 0.0), 'hand_dir': V(0.1, -1, -0.1)},
                           'r': {'target': V(-0.27, -0.36, 0.05), 'pole': V(-0.3, 0.5, 0.0), 'hand_dir': V(-0.1, -1, -0.1)}},
                  'legs': {'l': kneel(0.11), 'r': kneel(-0.11)}}, Z)
    # f53 hands leave the floor, right foot swings forward off the ground
    r2b = spine_rots({'pelvis': rot(1.0, 0.0, 0.03)}, 0.2)
    r2b['neck_01'] = rot(-0.35); r2b['head'] = rot(-0.12)
    p2b = at_root({'pelvis_pos': V(0, 0.13, 0.52), 'rot': r2b,
                   'arms': {'l': {'target': V(0.30, -0.26, 0.46), 'pole': V(0.4, 0.4, -0.2), 'hand_dir': V(0.2, -0.6, -0.8)},
                            'r': {'target': V(-0.22, -0.26, 0.44), 'pole': V(-0.4, 0.4, -0.2), 'hand_dir': V(-0.1, -0.6, -0.8)}},
                   'legs': {'l': kneel(0.11), 'r': {'target': V(-0.12, 0.02, 0.26), 'pole': V(-0.05, -1.0, 0.1), 'foot_dir': V(0, -0.5, -0.86)}}}, Z)
    # f64 kneeling lunge: right foot planted forward, left knee down, right hand on the right knee
    r3 = spine_rots({'pelvis': rot(0.45, 0.0, 0.05)}, 0.12)
    r3['neck_01'] = rot(-0.25); r3['head'] = rot(-0.10)
    r3['clavicle_r'] = rot(0.05, 0.06, 0)
    p3 = at_root({'pelvis_pos': V(0, 0.14, 0.52), 'rot': r3,
                  'arms': {'l': {'target': V(0.33, -0.05, 0.64), 'pole': V(0.4, 0.4, -0.2), 'hand_dir': V(0.3, -0.2, -0.9)},
                           'r': {'target': V(-0.16, -0.20, 0.53), 'pole': V(-0.5, 0.3, 0.0), 'hand_dir': V(0.0, -0.6, -0.8)}},
                  'legs': {'l': {'target': V(0.11, 0.56, 0.16), 'pole': V(0.0, -0.5, -0.9), 'foot_dir': V(0, 0.35, -0.94), 'ball_dir': V(0, -1, -0.1)},
                           'r': {'target': V(-0.12, -0.32, 0.085), 'pole': V(-0.05, -0.8, 0.3)}}}, Z)
    # f76 weight transferring onto the right foot, left knee leaving the floor
    r3b = spine_rots({'pelvis': rot(0.40, -0.02, 0.025)}, 0.10)
    r3b['neck_01'] = rot(-0.22); r3b['head'] = rot(-0.08)
    root3b = V(0, -0.075, 0)
    p3b = at_root({'pelvis_pos': V(-0.01, 0.01, 0.66), 'rot': r3b,
                   'arms': {'l': {'target': V(0.35, -0.17, 0.75), 'pole': V(0.4, 0.4, -0.2), 'hand_dir': V(0.35, -0.25, -0.85)},
                            'r': {'target': V(-0.26, -0.24, 0.70), 'pole': V(-0.45, 0.35, -0.1), 'hand_dir': V(-0.2, -0.45, -0.8)}},
                   'legs': {'l': {'target': V(0.11, 0.30, 0.30), 'pole': V(0.05, -0.9, -0.1), 'foot_dir': V(0, 0.2, -0.98)},
                            'r': {'target': V(-0.12, -0.32, 0.085), 'pole': V(-0.05, -0.8, 0.3)}}}, root3b)
    # f88 driving up off the right foot, left leg swinging through, arms out
    r4 = spine_rots({'pelvis': rot(0.35, -0.04, 0.0)}, 0.08)
    r4['neck_01'] = rot(-0.20); r4['head'] = rot(-0.05)
    r4['clavicle_l'] = rot(0, -0.06, 0); r4['clavicle_r'] = rot(0, 0.06, 0)
    root4 = V(0, -0.15, 0)
    p4 = at_root({'pelvis_pos': V(-0.02, -0.12, 0.80), 'rot': r4,
                  'arms': {'l': {'target': V(0.36, -0.28, 0.86), 'pole': V(0.4, 0.4, -0.2), 'hand_dir': V(0.4, -0.3, -0.8)},
                           'r': {'target': V(-0.36, -0.28, 0.86), 'pole': V(-0.4, 0.4, -0.2), 'hand_dir': V(-0.4, -0.3, -0.8)}},
                  'legs': {'l': {'target': V(0.11, -0.06, 0.22), 'pole': V(0.05, -0.9, 0.2), 'foot_dir': V(0, -0.6, -0.8)},
                           'r': {'target': V(-0.12, -0.32, 0.085), 'pole': V(-0.05, -0.8, 0.3)}}}, root4)
    root_end = V(0, -0.30, 0)
    p5 = at_root(ground_stand(root_end, arms=0.6, lean=0.06, sway=0.6), root_end)   # f108 up, small overshoot
    p6 = at_root(ground_stand(root_end, arms=0.0), root_end)                          # f131 settled
    return [(0, p0), (20, p1), (31, p1b), (42, p2), (53, p2b), (64, p3), (76, p3b), (88, p4), (108, p5), (131, p6)], {'clavicle_l': 3, 'clavicle_r': 3, 'neck_01': 3, 'head': 5}

def clip_getup_faceup():
    """supine (feet forward) -> sit up onto the hands -> tall sit, feet drawn in, hands to the knees -> rock forward
    into a deep squat over the feet, arms reaching forward -> stand up, settle."""
    Z = V(0, 0, 0)
    r0 = spine_rots({'pelvis': rot(-math.pi / 2)}, 0.0)
    r0['neck_01'] = rot(0.12, 0, -0.3); r0['head'] = rot(0.05, 0, -0.2)
    p0 = at_root({'pelvis_pos': V(0, 0, 0.12), 'rot': r0,
                  'arms': {'l': {'target': V(0.30, 0.0, 0.06), 'pole': V(0.6, 0.0, 0.2), 'hand_dir': V(0.1, -1, 0)},
                           'r': {'target': V(-0.30, 0.0, 0.06), 'pole': V(-0.6, 0.0, 0.2), 'hand_dir': V(-0.1, -1, 0)}},
                  'legs': {'l': {'target': V(0.13, -0.83, 0.10), 'pole': V(0.05, 0.0, 1.0), 'foot_dir': V(0.1, -0.45, 0.89), 'ball_dir': V(0.1, -0.6, 0.8)},
                           'r': {'target': V(-0.13, -0.83, 0.10), 'pole': V(-0.05, 0.0, 1.0), 'foot_dir': V(-0.1, -0.45, 0.89), 'ball_dir': V(-0.1, -0.6, 0.8)}}}, Z)
    # f12 curling up, hands swing back off the floor
    r0b = spine_rots({'pelvis': rot(-1.25)}, 0.25)
    r0b['neck_01'] = rot(0.35); r0b['head'] = rot(0.15)
    p0b = at_root({'pelvis_pos': V(0, 0.01, 0.12), 'rot': r0b,
                   'arms': {'l': {'target': V(0.36, 0.30, 0.16), 'pole': V(0.5, 0.3, 0.2), 'hand_dir': V(0.2, 1, -0.2)},
                            'r': {'target': V(-0.36, 0.30, 0.16), 'pole': V(-0.5, 0.3, 0.2), 'hand_dir': V(-0.2, 1, -0.2)}},
                   'legs': {'l': {'target': V(0.13, -0.72, 0.10), 'pole': V(0.1, -0.1, 1.0), 'foot_dir': V(0.1, -0.7, 0.7)},
                            'r': {'target': V(-0.13, -0.72, 0.10), 'pole': V(-0.1, -0.1, 1.0), 'foot_dir': V(-0.1, -0.7, 0.7)}}}, Z)
    # f24 sit up onto the hands planted behind, knees bending
    r1 = spine_rots({'pelvis': rot(-0.75)}, 0.20)
    r1['neck_01'] = rot(0.25); r1['head'] = rot(0.15)
    p1 = at_root({'pelvis_pos': V(0, 0.02, 0.12), 'rot': r1,
                  'arms': {'l': {'target': V(0.28, 0.42, 0.06), 'pole': V(0.4, 0.5, 0.0), 'hand_dir': V(0.2, 1, -0.1)},
                           'r': {'target': V(-0.28, 0.42, 0.06), 'pole': V(-0.4, 0.5, 0.0), 'hand_dir': V(-0.2, 1, -0.1)}},
                  'legs': {'l': {'target': V(0.14, -0.55, 0.09), 'pole': V(0.1, -0.2, 1.0)},
                           'r': {'target': V(-0.14, -0.55, 0.09), 'pole': V(-0.1, -0.2, 1.0)}}}, Z)
    # f46 tall sit, feet drawn in, hands come forward to the knees
    r2 = spine_rots({'pelvis': rot(-0.15)}, 0.30)
    r2['neck_01'] = rot(-0.05); r2['head'] = rot(0.0)
    p2 = at_root({'pelvis_pos': V(0, -0.02, 0.13), 'rot': r2,
                  'arms': {'l': {'target': V(0.22, -0.40, 0.50), 'pole': V(0.4, 0.3, -0.4), 'hand_dir': V(0.0, -0.6, -0.8)},
                           'r': {'target': V(-0.22, -0.40, 0.50), 'pole': V(-0.4, 0.3, -0.4), 'hand_dir': V(0.0, -0.6, -0.8)}},
                  'legs': {'l': {'target': V(0.15, -0.40, 0.085), 'pole': V(0.15, -0.3, 1.0)},
                           'r': {'target': V(-0.15, -0.40, 0.085), 'pole': V(-0.15, -0.3, 1.0)}}}, Z)
    # f58 weight rolling forward over the feet (keeps the feet pinned flat through the transition)
    r2b = spine_rots({'pelvis': rot(0.30)}, 0.30)
    r2b['neck_01'] = rot(-0.25); r2b['head'] = rot(-0.08)
    root2b = V(0, -0.06, 0)
    p2b = at_root({'pelvis_pos': V(0, -0.14, 0.20), 'rot': r2b,
                   'arms': {'l': {'target': V(0.25, -0.72, 0.62), 'pole': V(0.4, 0.3, -0.3), 'hand_dir': V(0.05, -0.9, -0.4)},
                            'r': {'target': V(-0.25, -0.72, 0.62), 'pole': V(-0.4, 0.3, -0.3), 'hand_dir': V(-0.05, -0.9, -0.4)}},
                   'legs': {'l': {'target': V(0.15, -0.40, 0.085), 'pole': V(0.2, -0.8, 0.8)},
                            'r': {'target': V(-0.15, -0.40, 0.085), 'pole': V(-0.2, -0.8, 0.8)}}}, root2b)
    # f70 rock forward into a deep squat over the feet, arms reaching forward for balance
    r3 = spine_rots({'pelvis': rot(0.75)}, 0.20)
    r3['neck_01'] = rot(-0.45); r3['head'] = rot(-0.20)
    r3['clavicle_l'] = rot(0, 0, -0.10); r3['clavicle_r'] = rot(0, 0, 0.10)
    root3 = V(0, -0.15, 0)
    p3 = at_root({'pelvis_pos': V(0, -0.24, 0.40), 'rot': r3,
                  'arms': {'l': {'target': V(0.26, -0.95, 0.78), 'pole': V(0.4, 0.2, -0.3), 'hand_dir': V(0.1, -1, -0.2)},
                           'r': {'target': V(-0.26, -0.95, 0.78), 'pole': V(-0.4, 0.2, -0.3), 'hand_dir': V(-0.1, -1, -0.2)}},
                  'legs': {'l': {'target': V(0.15, -0.40, 0.085), 'pole': V(0.2, -1.0, 0.3)},
                           'r': {'target': V(-0.15, -0.40, 0.085), 'pole': V(-0.2, -1.0, 0.3)}}}, root3)
    # f96 rising, arms lowering
    r4 = spine_rots({'pelvis': rot(0.32)}, 0.08)
    r4['neck_01'] = rot(-0.18); r4['head'] = rot(-0.05)
    root4 = V(0, -0.32, 0)
    p4 = at_root({'pelvis_pos': V(0, -0.34, 0.74), 'rot': r4,
                  'arms': {'l': {'target': V(0.30, -0.62, 0.95), 'pole': V(0.4, 0.4, -0.2), 'hand_dir': V(0.2, -0.6, -0.8)},
                           'r': {'target': V(-0.30, -0.62, 0.95), 'pole': V(-0.4, 0.4, -0.2), 'hand_dir': V(-0.2, -0.6, -0.8)}},
                  'legs': {'l': {'target': V(0.14, -0.38, 0.085), 'pole': V(0.1, -0.8, 0.2)},
                           'r': {'target': V(-0.14, -0.38, 0.085), 'pole': V(-0.1, -0.8, 0.2)}}}, root4)
    root_end = V(0, -0.40, 0)
    p5 = at_root(ground_stand(root_end, arms=0.5, lean=0.05, sway=-0.5), root_end)  # f118 up, small overshoot
    p6 = at_root(ground_stand(root_end, arms=0.0), root_end)                          # f139 settled
    return [(0, p0), (12, p0b), (24, p1), (46, p2), (58, p2b), (70, p3), (96, p4), (118, p5), (139, p6)], {'clavicle_l': 3, 'clavicle_r': 3, 'neck_01': 3, 'head': 5}

CLIPS = [('Anim_Moto_Ride_Lean_Blend', 270, clip_ride), ('Anim_Moto_LowSpeedTip_To_Crouch', 101, clip_tip),
         ('Anim_Moto_StandOnBike_Rise', 137, clip_rise), ('Anim_Moto_Reaction_HeadGrab_Additive', 425, clip_reaction),
         ('Anim_Moto_GetUp_FaceDown', 131, clip_getup_facedown), ('Anim_Moto_GetUp_FaceUp', 139, clip_getup_faceup)]

# --------------------------------------------------------------------------------------------------------------------
# keying
# --------------------------------------------------------------------------------------------------------------------
def iter_fcurves(action):
    if getattr(action, 'layers', None):  # Blender 4.4+ layered actions
        for layer in action.layers:
            for strip in layer.strips:
                for bag in getattr(strip, 'channelbags', []):
                    yield from bag.fcurves
    else:
        yield from action.fcurves

def bake_clip(rig, name, last, builder):
    obj = rig.obj
    keys, lag = builder()
    act = bpy.data.actions.get(name)
    if act: bpy.data.actions.remove(act)
    act = bpy.data.actions.new(name); act.use_fake_user = True
    obj.animation_data_create(); obj.animation_data.action = act
    animated = [n for n in rig.order if n in UE_BONES]
    prevq = {}
    for pb in obj.pose.bones:
        pb.rotation_mode = 'QUATERNION'; pb.rotation_quaternion = Quaternion(); pb.location = Vector(); pb.scale = Vector((1, 1, 1))
    targets = []; curves = {}
    for f, pose in keys:
        basis, P, G = rig.solve(pose)
        targets.append((f, pose, P))
        for n in animated:
            q, loc = basis[n]
            if n in prevq and prevq[n].dot(q) < 0: q = -q
            prevq[n] = q
            pb = obj.pose.bones[n]; kf = min(last, f + lag.get(n, 0)) if f > 0 else 0
            pb.rotation_quaternion = q; pb.keyframe_insert('rotation_quaternion', frame=kf, group=n)
            if n in ('root', 'pelvis'):
                pb.location = loc if loc is not None else Vector(); pb.keyframe_insert('location', frame=kf, group=n)
        for c, v in pose.get('curves', {}).items(): curves.setdefault(c, []).append((round(f / FPS, 5), v))
    for fc in iter_fcurves(act):
        for kp in fc.keyframe_points:
            kp.interpolation = 'BEZIER'; kp.handle_left_type = 'AUTO_CLAMPED'; kp.handle_right_type = 'AUTO_CLAMPED'
        fc.update()
    act.frame_range = (0, last)
    act['floor_clamped_frames'] = sum(clamp_feet_to_floor(rig, act, last).values())
    return act, targets, curves

def clamp_feet_to_floor(rig, act, last, floor=0.0, tol=0.002):
    """Keys are authored poses and Blender interpolates the local rotations between them, so a planted or sliding
    foot can pitch its toes through the floor between two keys. This pass evaluates every frame and, where a ball
    joint is below the floor plane (canonical z = `floor`), pitches the foot bone about the ankle just enough to put
    the ball back on the floor. The ankle (the IK contact) does not move. A foot that needs it is then keyed on every
    frame. Returns {side: frames clamped}."""
    obj = rig.obj; sc = bpy.context.scene; obj.animation_data.action = act
    up = V(0, 0, 1); report = {}
    for side in ('l', 'r'):
        foot, ball = 'foot_' + side, 'ball_' + side
        if foot not in obj.pose.bones or ball not in obj.pose.bones: continue
        pb = obj.pose.bones[foot]; quats = []; n_clamped = 0
        for f in range(0, last + 1):
            sc.frame_set(f); bpy.context.view_layer.update()
            q = pb.rotation_quaternion.copy()
            a = rig.to_can(pb.head); b = rig.to_can(obj.pose.bones[ball].head); v = b - a
            if b.z < floor - tol and a.z > floor and v.length > 1e-6:
                e0 = math.asin(max(-1.0, min(1.0, v.z / v.length)))
                e1 = math.asin(max(-1.0, min(1.0, (floor - a.z) / v.length)))
                k = v.cross(up)
                if k.length > 1e-6:
                    R = (rig.F @ Quaternion(k.normalized(), e1 - e0).to_matrix() @ rig.F.transposed()).to_4x4()
                    h = pb.head.copy()
                    pb.matrix = Matrix.Translation(h) @ R @ Matrix.Translation(-h) @ pb.matrix
                    q = pb.rotation_quaternion.copy(); n_clamped += 1
            if quats and quats[-1].dot(q) < 0: q = -q
            quats.append(q)
        report[side] = n_clamped
        if n_clamped:
            for f, q in enumerate(quats):
                pb.rotation_quaternion = q; pb.keyframe_insert('rotation_quaternion', frame=f, group=foot)
    return report

# --------------------------------------------------------------------------------------------------------------------
# validation: evaluate the baked action in Blender and measure contact errors at the authored keys
# --------------------------------------------------------------------------------------------------------------------
def validate(rig, act, targets, last):
    obj = rig.obj; sc = bpy.context.scene; obj.animation_data.action = act
    worst = {'hand': 0.0, 'ankle': 0.0, 'flip': 0}
    for f, pose, P in targets:
        sc.frame_set(f); bpy.context.view_layer.update()
        for side in ('l', 'r'):
            for kind, bone in (('hand', 'hand_' + side), ('ankle', 'foot_' + side)):
                got = obj.pose.bones[bone].head
                worst[kind] = max(worst[kind], (got - P[bone]).length / rig.s)
    return worst

def sample_positions(rig, act, last, step=6):
    obj = rig.obj; sc = bpy.context.scene; obj.animation_data.action = act; frames = {}
    for f in list(range(0, last + 1, step)) + [last]:
        sc.frame_set(f); bpy.context.view_layer.update()
        frames[f] = {n: list(rig.to_can(obj.pose.bones[n].head)) for n in UE_BONES}
    return frames

# --------------------------------------------------------------------------------------------------------------------
# export
# --------------------------------------------------------------------------------------------------------------------
def export_fbx(rig, act, path, with_mesh=False):
    obj = rig.obj; sc = bpy.context.scene
    obj.animation_data.action = act; sc.frame_start, sc.frame_end = 0, int(act.frame_range[1])
    bpy.ops.object.select_all(action='DESELECT'); obj.select_set(True)
    if with_mesh:
        for c in obj.children: c.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={'ARMATURE', 'MESH'} if with_mesh else {'ARMATURE'},
                             apply_unit_scale=True, apply_scale_options='FBX_SCALE_UNITS', global_scale=1.0,
                             axis_forward='-Z', axis_up='Y', add_leaf_bones=False, primary_bone_axis='Y', secondary_bone_axis='X',
                             armature_nodetype='NULL', bake_anim=True, bake_anim_use_all_actions=False,
                             bake_anim_use_nla_strips=False, bake_anim_force_startend_keying=True, bake_anim_step=1.0,
                             bake_anim_simplify_factor=0.0, use_armature_deform_only=False)

def main(argv):
    proxy = '--proxy' in argv; export = '--no-export' not in argv
    rig_name = argv[argv.index('--rig') + 1] if '--rig' in argv else None
    out = argv[argv.index('--out') + 1] if '--out' in argv else ('//moto_fbx' if bpy.data.filepath else os.path.abspath('moto_fbx'))
    out = bpy.path.abspath(out); os.makedirs(out, exist_ok=True)
    sc = bpy.context.scene; sc.render.fps = FPS; sc.render.fps_base = 1.0
    sc.unit_settings.system = 'METRIC'
    if proxy or not rig_name:
        obj = build_proxy()
    else:
        obj = bpy.data.objects[rig_name]
    rig = Rig(obj)
    print('[moto] rig %s: scale %.3f, canonical pelvis height %.3f' % (obj.name, rig.s, rig.canon_pelvis_h))
    report = {}; all_curves = {}; previews = {}
    for name, last, builder in CLIPS:
        act, targets, curves = bake_clip(rig, name, last, builder)
        err = validate(rig, act, targets, last)
        report[name] = {'frames': last + 1, 'seconds': round((last + 1) / FPS, 3), 'keys': len(targets),
                        'max_hand_err_m': round(err['hand'], 5), 'max_ankle_err_m': round(err['ankle'], 5),
                        'floor_clamped_foot_frames': int(act.get('floor_clamped_frames', 0))}
        all_curves[name] = curves
        previews[name] = sample_positions(rig, act, last)
        if export:
            export_fbx(rig, act, os.path.join(out, name + '.fbx'))
        print('[moto] %s %s' % (name, report[name]))
    # Bike socket offsets (UE cm, in the RiderRoot socket frame: X forward, Y right, Z up) measured on this rig's
    # neutral riding pose (ride clip frame 0: lean 0, no bounce). Seat = pelvis, Grip = hand, Peg = foot (ankle).
    ride0 = previews['Anim_Moto_Ride_Lean_Blend'][0]
    k = rig.s * obj.matrix_world.to_scale().x * sc.unit_settings.scale_length * 100.0
    r0 = Vector(ride0['root'])
    def ue_cm(bone):
        p = Vector(ride0[bone]) - r0
        return [round(-p.y * k, 1), round(-p.x * k, 1), round(p.z * k, 1)]
    report['bike_sockets_cm_from_RiderRoot'] = {'Seat': ue_cm('pelvis'), 'Grip_L': ue_cm('hand_l'), 'Grip_R': ue_cm('hand_r'),
                                                'Peg_L': ue_cm('foot_l'), 'Peg_R': ue_cm('foot_r')}
    print('[moto] bike sockets (cm from RiderRoot, X fwd / Y right / Z up): %s' % report['bike_sockets_cm_from_RiderRoot'])
    if export and proxy:
        export_fbx(rig, bpy.data.actions['Anim_Moto_Ride_Lean_Blend'], os.path.join(out, 'SK_MotoProxy.fbx'), with_mesh=True)
    with open(os.path.join(out, 'moto_curves.json'), 'w') as f: json.dump(all_curves, f, indent=1)
    with open(os.path.join(out, 'moto_report.json'), 'w') as f: json.dump(report, f, indent=1)
    with open(os.path.join(out, 'moto_preview_positions.json'), 'w') as f: json.dump(previews, f)
    obj.animation_data.action = bpy.data.actions['Anim_Moto_Ride_Lean_Blend']
    return report

if __name__ == '__main__':
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    main(argv)
