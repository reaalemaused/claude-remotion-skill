# 4 · CR_MotoSurfaceIK: node-by-node wiring

One Control Rig handles:
- hand IK to the grips
- foot IK to the pegs, or to the traced (tilted) bike surface with the ankle aligned to the surface normal
- the seat lock, suspension bounce and foot-reach pelvis drop

It reads the clips' IK alpha curves itself. Cost: 4 × Basic IK plus about 70 math nodes. See `05_iOS_Performance.md` for the budget.

"Global" in Control Rig = the skeletal mesh **component space**, the same space the C++ AnimInstance writes the targets in. Manny's component space: **+Y forward, +X = character's left, +Z up**.

## 4.1 Create

1. Right-click `SK_Mannequin` (Skeletal Mesh) ▸ **Create ▸ Control Rig**. Name it `CR_MotoSurfaceIK`. The bone hierarchy imports automatically.
2. Rig Hierarchy panel ▸ right-click ▸ **Import** (or Refresh) from `SKM_Manny`. Then right-click ▸ **New ▸ Curve** three times: `HandIK_Alpha`, `FootIK_Alpha`, `PelvisLock_Alpha`. If they already show (imported with the skeleton curves), skip this.
3. **My Blueprint ▸ Variables**: create these and click the eye icon to make each one **Public**, so it becomes a pin on the AnimBP node.

| Variable | Type | Default |
|---|---|---|
| `HandTarget_L` | Vector | 0,0,0 |
| `HandTarget_R` | Vector | 0,0,0 |
| `FootTarget_L` | Vector | 0,0,0 |
| `FootTarget_R` | Vector | 0,0,0 |
| `FootNormal_L` | Vector | 0,0,1 |
| `FootNormal_R` | Vector | 0,0,1 |
| `FootLockXY` | Float | 0 |
| `FootIKOverride` | Float | 0 |
| `PelvisOffset` | Vector | 0,0,0 |
| `PelvisLockDelta` | Vector | 0,0,0 |

   Private variables (eye closed), used as a cache so later nodes read the **pre-IK** pose: `AnimFoot_L` (Transform), `AnimFoot_R` (Transform), `AnimHand_L` (Transform), `AnimHand_R` (Transform), `AnimPelvis` (Transform).

RigVM evaluates pure nodes when a later mutable node needs them, so a `Get Transform foot_l` wired directly into the leg IK would read the foot **after** the pelvis has moved. The cache variables are set first in the execution chain, which makes the order explicit.

## 4.2 Function `MotoLimbIK` (reused 4×)

**My Blueprint ▸ Functions ▸ +** and name it `MotoLimbIK`. Leave Mutable checked.

Inputs:
- `Root` (Rig Element Key)
- `Mid` (Rig Element Key)
- `End` (Rig Element Key)
- `Target` (Vector)
- `EndRotation` (Quat)
- `PoleBias` (Vector)
- `Weight` (Float)

No outputs.

Nodes inside, with numbers used for wiring:

| # | Node | Pins |
|---|---|---|
| L1 | **Get Transform** | Item ◄ `Root`, Space = Global Space, Initial = false |
| L2 | **Get Transform** | Item ◄ `Mid`, Global, Initial = false |
| L3 | **Get Transform** | Item ◄ `End`, Global, Initial = false |
| L4 | **Get Transform** | Item ◄ `Mid`, **Space = Local Space, Initial = true** (the child's rest offset in the parent = the bone's primary axis, whatever your rig's axis convention) |
| L5 | **Unit** (Vector) | Value ◄ L4.Transform.Translation → `PrimaryAxis` |
| L6 | **Interpolate** (Vector) | A ◄ L1.Translation, B ◄ L3.Translation, T = 0.5 → chain midpoint |
| L7 | **Subtract** (Vector) | A ◄ L2.Translation, B ◄ L6 → bend direction |
| L8 | **Scale** (Vector) | Value ◄ L7, Factor = **4.0** |
| L9 | **Add** (Vector) | A ◄ L8, B ◄ L2.Translation |
| L10 | **Add** (Vector) | A ◄ L9, B ◄ `PoleBias` → **Pole** (location; keeps the animated knee/elbow plane, with the bias for a straight limb) |
| L11 | **Subtract** (Vector) | A ◄ L10, B ◄ L1.Translation → pole direction (global) |
| L12 | **Unrotate** (Quaternion) | Value ◄ L1.Rotation, Vector ◄ L11 → pole direction in Root's local space |
| L13 | **Dot** (Vector) | A ◄ L12, B ◄ L5 |
| L14 | **Scale** (Vector) | Value ◄ L5, Factor ◄ L13 |
| L15 | **Subtract** (Vector) | A ◄ L12, B ◄ L14 |
| L16 | **Unit** (Vector) | Value ◄ L15 → `SecondaryAxis` (the local axis that currently points at the pole, so a target equal to the animation returns exactly the animated pose and the twist is preserved) |
| L17 | **Basic IK** | **Item A** ◄ `Root`, **Item B** ◄ `Mid`, **Effector Item** ◄ `End`. **Effector** (right-click ▸ Split Struct Pin): Translation ◄ `Target`, Rotation ◄ `EndRotation`, Scale = 1,1,1. **Primary Axis** ◄ L5, **Secondary Axis** ◄ L16, **Secondary Axis Weight = 1**, **Pole Vector** ◄ L10, **Pole Vector Kind = Location**, **Pole Vector Space** = (None), **Enable Stretch = false**, **Weight** ◄ `Weight`, Item A Length = 0, Item B Length = 0 (auto), **Propagate To Children = true** |

Execution: **Entry → L17 Basic IK → Return**.

## 4.3 Forwards Solve graph

### Step A: alphas (pure)

| # | Node | Pins |
|---|---|---|
| A1 | **Get Curve Value** | Curve = `HandIK_Alpha` → **HandA** |
| A2 | **Get Curve Value** | Curve = `FootIK_Alpha` |
| A3 | **Max** (Float) | A ◄ A2, B ◄ `FootIKOverride` → **FootA** |
| A4 | **Get Curve Value** | Curve = `PelvisLock_Alpha` → **PelvisA** |
| A5 | **Subtract** (Float) | A = 1, B ◄ A4 → **1 − PelvisA** |

### Step B: cache the animated pose (execution chain starts here)

**Forwards Solve** ► `Set AnimPelvis` ► `Set AnimFoot_L` ► `Set AnimFoot_R` ► `Set AnimHand_L` ► `Set AnimHand_R`

Each **Set** takes its value from a **Get Transform** (Global, Initial = false):

| Set node | Get Transform item |
|---|---|
| `Set AnimPelvis` | `pelvis` |
| `Set AnimFoot_L` | `foot_l` |
| `Set AnimFoot_R` | `foot_r` |
| `Set AnimHand_L` | `hand_l` |
| `Set AnimHand_R` | `hand_r` |

### Step C: pelvis (lock + offset + reach drop)

| # | Node | Pins |
|---|---|---|
| C1 | **Get AnimFoot_L** → Split Struct → Translation → **Break Vector** (or split again) | → Z = animZ_L |
| C2 | **Get AnimFoot_R** → Translation → split | → Z = animZ_R |
| C3 | **Break Vector** `FootTarget_L` | → Z = tgtZ_L |
| C4 | **Break Vector** `FootTarget_R` | → Z = tgtZ_R |
| C5 | **Subtract** (Float) | A ◄ tgtZ_L, B ◄ animZ_L → dzL |
| C6 | **Subtract** (Float) | A ◄ tgtZ_R, B ◄ animZ_R → dzR |
| C7 | **Min** (Float) | A ◄ C5, B ◄ C6 |
| C8 | **Clamp** (Float) | Value ◄ C7, Minimum = **-30**, Maximum = **0** (only ever drop, never lift; 30 cm cap) |
| C9 | **Multiply** (Float) | A ◄ C8, B ◄ **FootA** |
| C10 | **Multiply** (Float) | A ◄ C9, B ◄ A5 (no reach drop while seated) → DropZ |
| C11 | **Make Vector** | X = 0, Y = 0, Z ◄ C10 |
| C12 | **Get AnimPelvis** → Translation | |
| C13a | **Scale** (Vector) | Value ◄ `PelvisLockDelta`, Factor ◄ **PelvisA** (seat correction; keeps the authored hang-off hip slide) |
| C13 | **Add** (Vector) | A ◄ C12, B ◄ C13a |
| C14 | **Add** (Vector) | A ◄ C13, B ◄ `PelvisOffset` |
| C15 | **Add** (Vector) | A ◄ C14, B ◄ C11 → NewPelvis |
| C16 | **Set Translation** | Item = `pelvis` (Bone), Space = Global Space, Translation ◄ C15, Weight = 1, **Propagate To Children = true** |

Execution: `Set AnimHand_R` ► **C16**.

### Step D: legs

Left leg:

| # | Node | Pins |
|---|---|---|
| D1 | **Get AnimFoot_L** → Translation | |
| D2 | **Interpolate** (Vector) | A ◄ D1, B ◄ `FootTarget_L`, T ◄ `FootLockXY` |
| D3 | **Break Vector** D2 → X, Y ; **Break Vector** `FootTarget_L` → Z | |
| D4 | **Make Vector** | X ◄ D2.X, Y ◄ D2.Y, Z ◄ `FootTarget_L`.Z → leg target (animated XY unless locked, surface height always) |
| D5 | **From Two Vectors** (Quaternion) | A = (0, 0, 1), B ◄ `FootNormal_L` → surface tilt |
| D6 | **Multiply** (Quaternion) | A ◄ D5, B ◄ `AnimFoot_L`.Rotation → foot rotation aligned to the surface |
| D7 | **MotoLimbIK** | Root = `thigh_l` (Bone), Mid = `calf_l`, End = `foot_l`, Target ◄ D4, EndRotation ◄ D6, **PoleBias = (0, 15, 0)** (knee forward), Weight ◄ **FootA** |

Right leg: the same nodes D1′–D7′ with `AnimFoot_R`, `FootTarget_R`, `FootNormal_R`, and `thigh_r` / `calf_r` / `foot_r`. PoleBias is also (0, 15, 0).

Execution: C16 ► D7 ► D7′.

### Step E: arms

| # | Node | Pins |
|---|---|---|
| E1 | **MotoLimbIK** | Root = `upperarm_l`, Mid = `lowerarm_l`, End = `hand_l`, Target ◄ `HandTarget_L`, EndRotation ◄ `AnimHand_L`.Rotation, **PoleBias = (10, -10, -10)** (elbow out, back, down; +X = left), Weight ◄ **HandA** |
| E2 | **MotoLimbIK** | Root = `upperarm_r`, Mid = `lowerarm_r`, End = `hand_r`, Target ◄ `HandTarget_R`, EndRotation ◄ `AnimHand_R`.Rotation, **PoleBias = (-10, -10, -10)**, Weight ◄ **HandA** |

Execution: D7′ ► E1 ► E2. This is the end of Forwards Solve.

Full execution chain:

```
Forwards Solve ► Set AnimPelvis ► Set AnimFoot_L ► Set AnimFoot_R ► Set AnimHand_L ► Set AnimHand_R
               ► Set Translation(pelvis) ► MotoLimbIK(L leg) ► MotoLimbIK(R leg) ► MotoLimbIK(L arm) ► MotoLimbIK(R arm)
```

## 4.4 Check it in the rig editor

- Preview `Anim_Moto_StandOnBike_Rise` in the rig preview (Preview Scene ▸ Preview Controls ▸ Animation). With all targets at their default (0) the curves still drive the alphas, so the feet will snap toward Z = 0. That is expected. Set `FootTarget_L` = `(the foot's preview X, Y, 20)` to see the ankle lift, tilt (`FootNormal_L` = (0.3, 0, 0.95)) and the pelvis drop follow.
- Set `HandTarget_L` to a point near the grip with `Anim_Moto_Ride_Lean_Blend` previewing. The hand should reach it with the elbow staying outward.
- If a knee or elbow flips, the pole is behind the limb for your pose. Increase the forward PoleBias Y for knees, or the -Y for elbows. The secondary axis is derived from the pose, so axis-convention flips cannot happen.
