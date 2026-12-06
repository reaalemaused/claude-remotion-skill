# Solara Bay – hero character (Blender)

`SolaraCharacter.blend` is an original male character built to match the reference outfit: short curly dark-brown hair,
a white ribbed tank top, washed charcoal baggy jeans with a brown belt, white low-top leather sneakers, a silver chain
with a cross, a watch on the left wrist and a chain bracelet on the right. It has no logos, brand marks or real-person
likeness. Made in Blender 5.3 with Python (bpy); every stage is a script in this folder.

## Open it
1. Open `SolaraCharacter.blend` in Blender 5.x. It was saved in 5.3 and uses slotted actions, so older versions may not open it correctly.
2. The cloth cache is **not baked** in this copy, to keep the file at 30 MB instead of 190 MB.
   To bake it, select `CH_Jeans`, then go to Physics properties › Cloth › Cache › **Bake All Dynamics**.
   That takes about 5–6 minutes on a desktop CPU for the 1874-frame demo reel. Until you bake, scrubbing simulates live.
3. Render: Cycles, AgX. Pick a `CAM_*` camera, or run `render_showcase.py`.

## Outliner
| Collection | Contents |
|---|---|
| 00_RIG | `RIG_Character` – 163 deform bones (spine, neck/head, arms, three joints per finger, legs, feet, every toe joint, jaw, tongue, eyes, face) plus 12 control bones |
| 01_BODY | body, eyes, teeth, tongue, eyelashes, brow card |
| 02_HAIR | `CH_Hair` (36 000 curly strands, hair-curves object) and `CH_Eyebrows_Hair` |
| 03_CLOTHING | tank top and stitching; jeans with waistband, belt loops, pockets, panels, hardware and stitching; belt; both sneakers in parts (upper, tongue, collar, eyelets, laces, cup-sole, stitching) |
| 04_ACCESSORIES | necklace chain and cross; watch case, bracelet, dial, crystal, hands; right-wrist chain bracelet |
| 05_PROPS | `COL_Body_Proxy` (cloth collider, hidden in render), floor reference, sit bench |
| 06_SHOWCASE | cyclorama, five studio lights, 11 cameras |
| 09_WIDGETS | bone-shape widgets |

No modifier is applied. Body: Armature → Mask (hides skin under clothing). Garments: Armature → Cloth → Solidify.
Seam and pocket details: Surface Deform onto the jeans. Cross: Bevel.

## Rig controls
- **IK/FK** on arms and legs: the `PROPS` bone has the sliders `ik_arm_L`, `ik_arm_R`, `ik_leg_L` and `ik_leg_R`
  (0 = FK, 1 = IK). Their targets are `IK_hand.*` and `IK_foot.*`, and their poles are `IK_elbow.*` and `IK_knee.*`.
- **Face**: the `FACE` bone has 25 sliders: blink, squint, wide (L/R), brow up/down/inner (L/R), smile, frown,
  mouthOpen, pucker, wide, press, upperUp, lowerDown, protrude, sneer (L/R), noseWrinkle and platysma. They drive the
  shape keys on the body, brows and lashes; the jaw, tongue and eye bones can also be posed directly.
  For eye look-at, move `EYE_target`; `PROPS › eye_track` blends it in.
- `MASTER` moves or turns the whole character. `root` is the hips.

## Actions (reusable, each with a fake user)
`CH_Idle`, `CH_StandRelaxed`, `CH_Walk` (cycle), `CH_Run` (cycle), `CH_Sprint`, `CH_TurnLeft`, `CH_TurnRight`,
`CH_LookAround`, `CH_LookOverShoulder`, `CH_HandGesture`, `CH_Talk`, `CH_Expressions` (neutral › smile › angry ›
surprised › smirk), `CH_SitDown`, `CH_Sit`, `CH_StandUp`, `CH_Wave`, `CH_Showcase_Turntable`, plus `CH_Jump`,
`CH_Interact`, `CH_Phone` and `CH_Drive` for the game. `CH_RestPose` is the neutral base layer.

The NLA lays them out as a demo reel. Timeline markers name each clip. Clips alternate between the tracks
`DemoReel_A` and `DemoReel_B` with 10-frame crossfades, and the turntable ends the reel.
To reuse a clip, push it onto another rig's NLA or set it as the active action.

## Rebuild from scratch
Stages run in order: `char_a_rig.py`, `char_b1_hair.py`, `char_b2_shoes.py`, `char_b3_clothes.py`,
`char_b4_jewelry.py`, `char_c1_materials.py`, `char_c2_cloth_anim.py --bake all`, `char_c3_showcase.py`, then
`char_c4_qc.py` for the QC report. They expect the base-body GLB exported by `tools/charglb.js`.
