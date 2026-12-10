# 3 · ABP_PlayerCharacter: AnimGraph, state machine, inertialization

## 3.1 Create and parent

1. Right-click `SK_Mannequin` ▸ **Create ▸ Anim Blueprint** and name it `ABP_PlayerCharacter`. To use your existing locomotion ABP instead, open it.
2. **Class Settings ▸ Parent Class = `MotoRiderAnimInstance`**.
3. Class Settings:
   - **Use Multi Threaded Animation Update = true**
   - **Enable Fast Path** stays on; every rule below is a plain bool member
4. Class Defaults (inherited, optional): `Foot Left Bone = foot_l`, `Foot Right Bone = foot_r`. `Ankle Height Override = 0` measures it from the reference pose.

The C++ parent provides every variable used below. Reach them with **Property Access** or by dragging from My Blueprint ▸ Show Inherited Variables:
- state bools: `bMounted`, `bTipping`, `bStandingUpOnBike`, `bReacting`, `bGrounded`, `bRagdoll`
- `bTipMirror`
- `RideLeanTime`
- `RagdollSnapshotAlpha`
- `SurfaceIKNodeAlpha`
- the Control Rig inputs: `HandTargetL/R`, `FootTargetL/R`, `FootNormalL/R`, `FootLockXY`, `FootIKOverride`, `PelvisOffset`, `PelvisLockDelta`

## 3.2 AnimGraph: exact node chain (left → right)

```
[State Machine "MotoRider"]
   └─► [Slot 'DefaultGroup.FullBody']                        (rise montage, get-up montages)
          └─► [Save Cached Pose "MotoBody"]

[Use Cached Pose "MotoBody"] ─────────────────────────────► Base Pose ┐
[Use Cached Pose "MotoBody"] ─► [Slot 'DefaultGroup.UpperBody'] ─► Blend Poses 0 ┤ [Layered Blend Per Bone]
                                                                                ┘        │
   ┌─────────────────────────────────────────────────────────────────────────────────────┘
   └─► [Mirror]  ─► [Blend] (A) ─► [Inertialization] ─► [Control Rig CR_MotoSurfaceIK] ─► [Output Pose]
                    [Pose Snapshot "MotoRagdoll"] ─► (B)
```

Node settings:

| Node | Setting |
|---|---|
| **Slot** (first) | Slot Name `DefaultGroup.FullBody` |
| **Slot** (second) | Slot Name `DefaultGroup.UpperBody`. The reaction montage is additive; the slot adds it onto its source pose automatically. |
| **Layered Blend Per Bone** | Layer Setup ▸ Index 0 ▸ Branch Filters ▸ + ▸ Bone Name `spine_01`, Blend Depth `0`. **Mesh Space Rotation Blend = true** (the upper body keeps its world orientation over the planted legs). Mesh Space Scale Blend = false. **Curve Blend Option = Use Base Pose** (IK alphas come from the state pose). Blend Weights 0 = 1.0. |
| **Mirror** | Mirror Data Table `MDT_Mannequin`. **Mirror** pin ◄ `bTipMirror`. **Blend Time on Mirror State Change = 0.20** (this requests an inertialization when it flips). Reset Child on Mirror State Change = false. Mirror Root Motion: leave default. The rise is warped to a world target, so the lateral sign of its raw root motion does not matter. |
| **Blend** | Alpha ◄ `RagdollSnapshotAlpha`. A = Mirror output, B = Pose Snapshot. |
| **Pose Snapshot** | Mode **Snapshot Pose**, Snapshot Name **`MotoRagdoll`** (= `UMotoRiderComponent::RagdollSnapshotName`). |
| **Inertialization** | Defaults. Every Inertialization blend upstream (state transitions, montage stop with Inertialization blend mode, Mirror blend time) resolves here. |
| **Control Rig** | Control Rig Class `CR_MotoSurfaceIK`. Details ▸ **Alpha Input Type = Float Value**, **Alpha** ◄ `SurfaceIKNodeAlpha` (0 = node skipped entirely in normal locomotion). **LOD Threshold = 1** (no IK below LOD1). Input pins (tick "Use Pin" for each public rig variable, then wire): `HandTarget_L` ◄ `HandTargetL`, `HandTarget_R` ◄ `HandTargetR`, `FootTarget_L` ◄ `FootTargetL`, `FootTarget_R` ◄ `FootTargetR`, `FootNormal_L` ◄ `FootNormalL`, `FootNormal_R` ◄ `FootNormalR`, `FootLockXY` ◄ `FootLockXY`, `FootIKOverride` ◄ `FootIKOverride`, `PelvisOffset` ◄ `PelvisOffset`, `PelvisLockDelta` ◄ `PelvisLockDelta`. |

Inertialization comes before the Control Rig on purpose. The FK pose blends smoothly first, then the IK pins the contacts exactly, so a foot never slides on the bike while a blend is running.

## 3.3 State machine "MotoRider"

Entry ▸ **Grounded_Locomotion**.

| State | Contents (→ Output Animation Pose) |
|---|---|
| **Grounded_Locomotion** | Your existing locomotion. Either paste your locomotion state machine inside this state, or use a **Linked Anim Layer / Linked Anim Graph** that points to your current locomotion ABP. |
| **Moto_Mounted** | **Sequence Evaluator** `Anim_Moto_Ride_Lean_Blend`, **Explicit Time** ◄ `RideLeanTime`, Teleport to Explicit Time = false. Frames 105–180 of the clip are a linear lean sweep from full left (1.75 s) to full right (3.0 s), so this is a 1-D lean blend made from one asset. Suspension bounce is added by the rig (`PelvisOffset`). |
| **Moto_TipCrouch_Recovery** | **Sequence Player** `Anim_Moto_LowSpeedTip_To_Crouch`, Loop Animation = false, Play Rate 1. It holds the last frame while the bike finishes sliding. |
| **Moto_StandOnBike** | **Sequence Evaluator** `Anim_Moto_LowSpeedTip_To_Crouch`, Explicit Time **1.683** (its last frame). The rise montage plays over it on the FullBody slot and its first frame equals this pose. |
| **Moto_Reaction_Idle** | **Sequence Evaluator** `Anim_Moto_StandOnBike_Rise`, Explicit Time **2.283** (its last frame = the reaction's base frame 0). The head-grab montage is added on the UpperBody slot; the weight shift comes from `PelvisOffset`. |
| **Moto_Ragdoll** | **Sequence Evaluator** `Anim_Moto_LowSpeedTip_To_Crouch`, Explicit Time **0.50** (arms out, legs gathered). This is only the physical-animation bracing target. |

### Transitions (rule = one bool, Blend Settings in the transition's Details)

| # | From → To | Rule | Duration | Blend Logic |
|---|---|---|---|---|
| 1 | Grounded_Locomotion → Moto_Mounted | `bMounted` | **0.28** | Inertialization |
| 2 | Moto_Mounted → Moto_TipCrouch_Recovery | `bTipping` | **0.22** | Inertialization |
| 3 | Moto_TipCrouch_Recovery → Moto_StandOnBike | `bStandingUpOnBike` | **0.15** | Standard Blend (poses identical) |
| 4 | Moto_StandOnBike → Moto_Reaction_Idle | `bReacting` | **0.15** | Standard Blend (poses identical) |
| 5 | Moto_Reaction_Idle → Grounded_Locomotion | `bGrounded` | **0.25** | Inertialization |
| 6 | Moto_StandOnBike → Grounded_Locomotion | `bGrounded` | **0.22** | Inertialization |
| 7 | Moto_TipCrouch_Recovery → Grounded_Locomotion | `bGrounded` | **0.25** | Inertialization |
| 8 | Moto_Mounted → Grounded_Locomotion | `bGrounded` | **0.28** | Inertialization |
| 9 | Moto_Reaction_Idle → Moto_Mounted | `bMounted` | **0.28** | Inertialization |
| 10 | Moto_Mounted → Moto_Ragdoll | `bRagdoll` | **0.15** | Inertialization |
| 11 | Moto_Ragdoll → Grounded_Locomotion | `bGrounded` | **0.0** | Standard. The pose-snapshot blend (0.35 s) handles it; the get-up montage on FullBody covers the locomotion underneath. |

For every transition: Priority Order 1, Bidirectional off, **Automatic Rule Based on Sequence Player = off**. Each rule graph is just the bool wired to **Can Enter Transition**, which keeps it on the fast path (no Blueprint VM). Transitions 2 and 9 run while the IK curves change. Inertialization blends the FK pose and the rig re-solves the contacts on top, so the 0.22 s hand-IK blend-out is the curve itself (HandIK_Alpha 1 → 0 over frames 0–13).

## 3.4 What drives what (runtime sequence)

| Time | Event | Graph |
|---|---|---|
| 0–4.5 s | Riding. `RideLeanTime` follows the bike roll (45° = full lean). Hand IK to `Grip_*`, feet to `Peg_*`, pelvis corrected onto the bike's `Seat` (delta from the clip's own seat height) plus the suspension spring. | Moto_Mounted |
| 4.5 s | Monitor: tilt > 55° for 0.12 s at < 22 mph, giving **LowSpeedTip**. The rider detaches, follows the sliding bike, and the camera tightens to 76° FOV and lags. | → Moto_TipCrouch_Recovery (Inertialization 0.22) |
| 4.5–4.72 s | `HandIK_Alpha` 1 → 0 (hands leave the bars), `PelvisLock_Alpha` 1 → 0.6. The feet move from pegs to traced surface over 0.4 s. | curves |
| 6.2 s | Tip clip done and bike at rest. The flank is probed and `BikeTop` warp target set, Flying mode, rise montage on FullBody. | → Moto_StandOnBike |
| 6.2–8.5 s | Root motion is skew-warped onto the flank. Foot IK traces the tilted surface and the ankles align to the hit normal. | FullBody slot + CR |
| 8.5 s | Rise ends. The reaction montage plays on UpperBody; the weight shift starts at 4.6 s into the reaction. | → Moto_Reaction_Idle |
| 8.5–15.6 s | Head grab, then weight-shift idle. The stick or jump at any point stops the montage with Inertialization 0.2 s, switches to Walking and blends to locomotion in 0.25 s. | → Grounded_Locomotion |

High-speed crash branch:

| Time | Event | Graph |
|---|---|---|
| 0 s | Monitor: impact or tilt at ≥ 22 mph, giving **HighSpeedCrash**. Physics on, physical animation bracing toward the Moto_Ragdoll pose, fading out over 0.8 s. | → Moto_Ragdoll |
| settle + 0.6 s | `RecoverFromRagdoll`: the pose is snapshotted, physics off, capsule moved under the pelvis and turned (head direction if face down, feet direction if face up), RiderState = Grounded, get-up montage on FullBody with root motion. `IsGettingUp` = true. | → Grounded_Locomotion, FullBody slot |
| + 0–0.35 s | `RagdollSnapshotAlpha` 1 → 0: the snapshot blends into the get-up's first frame. | Blend node |
| + 0–1.65 s (face down) / 1.75 s (face up) | Input blocked (`GetUpInterruptibleFraction` 0.75). | |
| after that | Stick or jump: the get-up montage stops with Inertialization 0.2 s. Otherwise it ends and blends out over 0.25 s into locomotion. | Grounded_Locomotion |
