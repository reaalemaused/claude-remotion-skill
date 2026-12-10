# 1 · Blender: generating the six clips

Script: `blender/moto_anim_generator.py` (Blender 4.2+, also runs in the `bpy` 4.2 Python module).

## What it makes

| Clip | Frames @60 | Seconds | Content | IK curves |
|---|---|---|---|---|
| `Anim_Moto_Ride_Lean_Blend` | 0–270 | 4.5 | Seated sport tuck. 0 neutral → 75–105 full **left** hang-off → **105–180 linear lean sweep, no bounce** → 180–210 full **right** → 270 neutral. The lean bends the spine into the turn (5 spine bones, 0.055 rad bend each), hips slide 7.5 cm to the inside, and the neck/head counter-roll to keep the eyes level and yaw to the apex. Neck and head lag 4/5 frames. Bounce keys sit outside the sweep only. | Hand 1 · Foot 1 · Pelvis 1 |
| `Anim_Moto_LowSpeedTip_To_Crouch` | 0–101 | 1.7 | Seated → hands leave the bars (frame 13 = **0.22 s**) → legs gather → absorb (frame 50) → crouch, kneeling on the bike flank. The bike lies to the rider's **left**. Clavicles lag 4, neck 3, head 5. | Hand 1→0 by f13 · Foot 1→0.5→1 · Pelvis 1→0.6→0 |
| `Anim_Moto_StandOnBike_Rise` | 0–137 | 2.3 | Crouch → push on the knee → left foot plants on the engine cover → rise with arms out → balance overshoot and counter-wobble → settle. Root motion: 25 cm toward the bike, 6 cm forward, 42 cm up. | Hand 0 · Foot 1 · Pelvis 0 |
| `Anim_Moto_Reaction_HeadGrab_Additive` | 0–425 | 7.1 | Disbelief → both hands to the head (frame 50) → head down → shakes → look up → sigh and slump (262) → weight-shift idle (300–425). Authored as a full pose, imported as additive on its own frame 0. | Hand 0 · Foot 1 · Pelvis 0 |
| `Anim_Moto_GetUp_FaceDown` | 0–131 | 2.2 | Prone, head toward the root's forward, cheek on the ground → hands slide under the shoulders (20) → hips rise, knees slide in (31) → hands and knees, toes tucked (42) → right foot swings through (53) → kneeling lunge (64) → weight onto the right foot (76) → drive up, arms out (88) → standing with a small overshoot (108) → settled (131). Root motion: 30 cm forward, ending with the feet under the root. Clavicles and neck lag 3, head 5. | all 0 |
| `Anim_Moto_GetUp_FaceUp` | 0–139 | 2.33 | Supine, feet toward the root's forward → curl up, hands swing back (12) → sitting up on the hands planted behind (24) → tall sit, feet drawn in (46) → weight rolls over the feet (58) → deep squat, arms reaching forward (70) → rise (96) → overshoot (118) → settled (139). Root motion: 42 cm forward. Same lag as face down. | all 0 |

Both get-ups start with the root on the ground directly under the pelvis, which is where `UMotoRiderComponent::RecoverFromRagdoll` puts the capsule (yaw = head direction when face down, opposite of it when face up), and they end in the same relaxed stance as the reaction clip's ground pose, so locomotion picks up without a pop.

All keys are quaternion rotations with Bézier **AUTO_CLAMPED** handles, which gives ease-in/ease-out with no overshoot past a key. Quaternions have no gimbal lock, and the script keeps the sign of each quaternion continuous so it never interpolates the long way round. Every contact (hand on a grip, ankle on a peg or the bike surface, hands on the head or the ground) is placed with analytic two-bone IK at each key. The script then reads Blender's own interpolated result back and measures the contact error.

**Floor pass.** Between two keys Blender interpolates local rotations, so a planted or swinging foot can pitch its toes a few centimetres through the floor even though both keys are clean. After baking, `clamp_feet_to_floor` evaluates every frame and, wherever a `ball_*` joint is below the ground plane, pitches the foot bone about the ankle just enough to put it back on the floor; the ankle (the IK contact) does not move. Feet that needed it are keyed on every frame. The report lists how many foot-frames were corrected (`floor_clamped_foot_frames`): 0 for the four bike clips, 38 and 48 for the two get-ups.

## Run

```
# Workflow A — your own UE5 Manny (preferred):
#   UE5: right-click SKM_Manny ▸ Asset Actions ▸ Export ▸ FBX (Skeletal Mesh: on, Level of Detail: off)
#   Blender: File ▸ Import ▸ FBX (Automatic Bone Orientation OFF, Primary Bone Axis Y, Secondary X)
#   The imported armature object is usually called "root" or "Armature" — use its name below.
blender --background your_manny.blend --python blender/moto_anim_generator.py -- --rig Armature --out //moto_fbx

# Workflow B — no Manny at hand: build a UE5-named proxy (skeleton + rigid-skinned box mesh); clips import onto SK_Mannequin
blender --background --python blender/moto_anim_generator.py -- --proxy --out ./moto_fbx
```

From the Blender UI, open the Scripting tab, load the file and press Run Script. Without `--rig`, the script builds the proxy.

Output in `--out`:
- `Anim_Moto_*.fbx`: 6 clips, armature only, 60 fps, exported time range, no leaf bones
- `SK_MotoProxy.fbx`: only with `--proxy`
- `moto_curves.json`: `HandIK_Alpha`, `FootIK_Alpha` and `PelvisLock_Alpha` keys per clip (seconds, value). The UE importer writes them onto the sequences.
- `moto_report.json`: per-clip frames, keys and the **measured max hand/ankle contact error**, plus `bike_sockets_cm_from_RiderRoot` (below).
- `moto_preview_positions.json`: canonical joint positions every 6 frames, for previews and diffing.

## Measured results (bpy 4.2.0, this repo's run)

| Clip | Keys | Max hand error | Max ankle error |
|---|---|---|---|
| Ride_Lean_Blend | 19 | 0.0 mm | 0.0 mm |
| LowSpeedTip_To_Crouch | 6 | 3.4 mm | 0.0 mm |
| StandOnBike_Rise | 7 | 0.0 mm | 0.0 mm |
| Reaction_HeadGrab | 12 | 3.8 mm | 0.0 mm |
| GetUp_FaceDown | 10 | 4.6 mm | 0.0 mm |
| GetUp_FaceUp | 9 | 4.2 mm | 0.0 mm |

Floor check on the two get-ups, evaluated on **every** frame (not only the keys): the lowest joint of the whole skeleton is 1.7 mm (face down) and 1.9 mm (face up) below the ground plane, i.e. on it. Before the floor pass and the in-between keys the knees, toes and hands went up to 20 cm through it.

The 3–5 mm hand error is intentional. The clavicles are keyed 3–4 frames after the torso for overlapping action, and that delay carries the hand slightly off the IK target between keys.

Robustness check: the same script was run on a foreign rig. It was in centimetres, had random bone rolls (±180°), 6 % longer legs and arm proportions different from the proxy. The errors were identical, which shows the pose solver does not depend on bone roll or units. The FBX round trip (re-import into a clean scene) reproduces joint distances within 2 mm (2.2 mm on the get-ups, measured between hands, balls of the feet, ankles and head over 8 frames).

## Rig-agnostic posing (how)

Poses are written in a canonical frame: X = the character's left, Y = back, Z = up, metres, origin = the ground under the rest pelvis. The script detects your rig's up, left and back axes from the `pelvis`, `head` and `thigh_*` rest positions, and its scale from the leg length. Each bone receives an armature-space delta **D**. The local pose basis is `L = R_rest⁻¹ · D · R_rest`, so bone roll and axis conventions cancel out. Root motion and pelvis translation are converted through the parent's posed world matrix.

## Bike sockets for your rig

`moto_report.json ▸ bike_sockets_cm_from_RiderRoot` gives each socket position in the **RiderRoot socket frame** (X forward, Y right, Z up, cm), taken from the neutral riding pose of the rig you ran. For the proxy (Manny proportions):

| Socket | X | Y | Z |
|---|---|---|---|
| Seat (pelvis) | -3.7 | 0.0 | 84.3 |
| Grip_L (hand_l) | 54.4 | -31.0 | 97.3 |
| Grip_R (hand_r) | 54.4 | 31.0 | 97.3 |
| Peg_L (foot_l = ankle) | -23.2 | -17.0 | 43.7 |
| Peg_R (foot_r = ankle) | -23.2 | 17.0 | 43.7 |

Placement on your bike mesh is covered in `02_UE5_Setup.md §4`. Hand and foot IK fix small differences between your bike and these numbers. Large differences (a cruiser instead of a sport bike) look better if you move the `GRIP_*`, `PEG_*` and `SEAT_PELVIS` constants at the top of the pose library and re-run the script.
