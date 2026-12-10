# 2 · UE5 setup: plugin, assets, character, bike, input

Target: UE 5.3–5.5, C++ project, UE5 Mannequin skeleton (`SK_Mannequin`), iOS (A18) at 60 fps.

## 2.1 Install the plugin

1. Copy `ue5/Plugins/MotoKit` to `<YourProject>/Plugins/MotoKit`.
2. Right-click the `.uproject` ▸ **Generate Visual Studio / Xcode project files**, then build the editor target.
3. In **Edit ▸ Plugins**, confirm that **MotoKit**, **Motion Warping**, **Control Rig** and **Python Editor Script Plugin** are enabled, then restart the editor.

The module depends on `Core`, `CoreUObject`, `Engine` and `MotionWarping` (see `MotoKit.Build.cs`).

## 2.2 Skeleton slots and the mirror table

1. Open `SK_Mannequin` (the Skeleton asset) and go to **Window ▸ Anim Slot Manager**. Under **DefaultGroup**, click **Add Slot** and create `FullBody`, then `UpperBody`.
2. In the Content Browser, right-click `SK_Mannequin` ▸ **Create ▸ Mirror Data Table** and name it `MDT_Mannequin`. The defaults pair `_l` and `_r` bones, which is correct for Manny.

## 2.3 Import the clips (one command)

In the Output Log, switch the console to **Python** and run:

```
py "C:/path/ue5-moto-crash-kit/ue5/Python/import_moto_anims.py" --src "C:/path/moto_fbx" --skeleton /Game/Characters/Mannequins/Meshes/SK_Mannequin --dest /Game/Moto/Animations
```

The script creates:
- the six `Anim_Moto_*` sequences, with the IK curves, root motion on the rise and both get-ups, the reaction's additive setup and 16-bit compression
- `ABC_Moto_16bit`
- `AM_Moto_StandOnBike_Rise`: slot FullBody, a Motion Warping window from 0 to 1.67 s, Skew Warp to `BikeTop` with Ignore Z Axis off
- `AM_Moto_Reaction_HeadGrab`: slot UpperBody
- `AM_Moto_GetUp_FaceDown` and `AM_Moto_GetUp_FaceUp`: slot FullBody, blend in 0.10 s, blend out 0.25 s

If a line starts with `[moto] MANUAL:`, that property is not exposed to Python on your engine build. Do that step in the asset editor exactly as the message says. Each one is a single property.

Check after import:
- Open `Anim_Moto_StandOnBike_Rise` and confirm **Asset Details ▸ Root Motion ▸ EnableRootMotion** is ticked. The preview should rise about 42 cm.
- Same check on `Anim_Moto_GetUp_FaceDown` / `_FaceUp`: with root motion on, the preview stands up in place; the root travels 30 / 42 cm forward.
- Open the **Curves** panel of any clip and confirm the three `*_Alpha` curves are present.
- Workflow B (clips generated on the proxy): the proxy uses Manny's bone names and parent chain, so the same script imports the clips **directly onto `SK_Mannequin`**. Bones the proxy lacks (fingers, twist, `ik_*`, `neck_02`) keep their reference pose. Then make Manny's own proportions win. In the Skeleton editor, right-click `pelvis` ▸ **Recursively Set Translation Retargeting Skeleton**, then set `pelvis` = **AnimationScaled** and `root` = **Animation**. The in-game hand and foot IK then closes the small contact differences. Workflow A (clips generated on your own Manny) needs none of this.

## 2.4 The bike (actor and mesh)

1. Add a **MotoCrashMonitor** component to the bike actor.
   - The bike's root component must be the physics body (Chaos Vehicle mesh or your custom simulated mesh). The monitor turns on **Simulation Generates Hit Events** itself.
   - Defaults: Low Speed Threshold 22 mph, Crash Roll 55°, Roll Hold 0.12 s, Impact Approach 9 mph, Obstacle Normal Max Z 0.55.
2. Add sockets to the bike **mesh**, for example in the bike Skeletal Mesh editor ▸ Skeleton Tree ▸ right-click the chassis bone ▸ Add Socket. Put the grips on the **handlebar/steering bone** so they turn with the bars.

   | Socket | Where |
   |---|---|
   | `RiderRoot` | On the ground plane, directly under the seat, X forward. **Its presence marks the mesh as rideable.** |
   | `Seat` | `RiderRoot` + (-3.7, 0, 84.3) cm |
   | `Grip_L` / `Grip_R` | `RiderRoot` + (54.4, ∓31, 97.3) cm. Child of the steering bone, then move them onto the grip rubbers. |
   | `Peg_L` / `Peg_R` | `RiderRoot` + (-23.2, ∓17, 43.7) cm: the **ankle** position with the ball of the foot on the peg. |
   | `TipAnchor` | Optional. Midpoint of the tyre contact patches. The tipped rider is placed 25 cm to the high side of it. |

   The numbers come from `moto_report.json` for the rig you generated with (see `01_Blender.md`). Place `RiderRoot` first, then offset the others from it. They do not need to match exactly, because the IK reaches the real grips and pegs.
3. The bike mesh needs **query collision** on its physics asset bodies (Collision Enabled: Query and Physics) for two things:
   - the foot traces (`LineTraceComponent`) and the rise probe
   - the character standing on it afterwards, which requires its collision to **Block Pawn**
4. An upright bike is not part of this kit. Before calling `Mount` again on a bike that is lying down, set it upright in your bike code.

## 2.5 The character

In the player Character Blueprint (or C++ constructor):
1. **Add Component ▸ Motion Warping**.
2. **Add Component ▸ Moto Rider**, then set:
   - `Rise Montage = AM_Moto_StandOnBike_Rise`
   - `Reaction Montage = AM_Moto_Reaction_HeadGrab`
   - `Get Up Face Down Montage = AM_Moto_GetUp_FaceDown`
   - `Get Up Face Up Montage = AM_Moto_GetUp_FaceUp`
   - `Get Up Interruptible Fraction` = 0.75 (default): input is ignored until the rider is on their feet, after that the stick or jump cancels the rest with an inertial blend
   - The AnimBP's **Root Motion Mode** must stay at the default, **Root Motion from Montages Only** (Class Defaults); the get-ups move the capsule through it
   - leave the socket names at their defaults

   Other notes:
   - A **PhysicalAnimation** component is created automatically if the character has none.
   - The rider finds the **SpringArm** and **Camera** on the character. Its ground camera profile is read from their values at BeginPlay.
   - The character mesh's **Physics Asset** must exist (Manny's `PA_Mannequin`). Collision profile **Ragdoll** is the engine default.
3. Set Mesh ▸ **Anim Class** to `ABP_PlayerCharacter`. Its parent must be `MotoRiderAnimInstance` (see `03_AnimBP_StateMachine.md`).
4. Mobile anim settings, in BeginPlay: call **Apply Mobile Anim Settings** (Mesh, Is Local Player = true) on the player. For NPC riders and every bike skeletal mesh, call it with false (see `05_iOS_Performance.md`).

### Input (Enhanced Input): zero-lag joystick override

C++ (your character class):

```cpp
// MyCharacter.h
UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Moto")
TObjectPtr<class UMotoRiderComponent> MotoRider;

// MyCharacter.cpp — constructor
MotoRider = CreateDefaultSubobject<UMotoRiderComponent>(TEXT("MotoRider"));
// (add UMotionWarpingComponent the same way if you prefer C++ over the Blueprint component list)

// IA_Move (Triggered)
void AMyCharacter::Move(const FInputActionValue& Value)
{
	const FVector2D Axis = Value.Get<FVector2D>();
	MotoRider->NotifyMoveInput(Axis);          // may cancel a crash recovery right now
	if (MotoRider->BlocksLocomotionInput())    // riding / ragdoll / first 0.6 s of the tip / first 75 % of a get-up
	{
		return;                                // (while riding, route Axis to your bike instead)
	}
	const FRotator YawRot(0.f, Controller->GetControlRotation().Yaw, 0.f);
	AddMovementInput(FRotationMatrix(YawRot).GetUnitAxis(EAxis::X), Axis.Y);
	AddMovementInput(FRotationMatrix(YawRot).GetUnitAxis(EAxis::Y), Axis.X);
}

// IA_Jump (Started)
void AMyCharacter::JumpPressed()
{
	if (MotoRider->NotifyJumpPressed())        // true = Grounded now (possibly just cancelled a recovery)
	{
		Jump();
	}
}

// IA_Interact (Started) — mount / remount (also cancels a recovery with an inertial blend)
void AMyCharacter::InteractPressed()
{
	if (MotoRider->GetRiderState() == EMotoRiderState::Mounted) { MotoRider->Dismount(); return; }
	if (AActor* Bike = FindNearbyBike()) { MotoRider->Mount(Bike); }   // your own proximity query
}
```

Blueprint equivalent:
- **IA_Move Triggered** ▸ `Moto Rider ▸ Notify Move Input (Action Value)` ▸ Branch (`Moto Rider ▸ Blocks Locomotion Input`). On False, run your Add Movement Input nodes.
- **IA_Jump Started** ▸ `Notify Jump Pressed` ▸ Branch. On True, call Jump.

Why there is zero input lag:
- Enhanced Input fires the handlers during the PlayerController tick, before CharacterMovement and the mesh tick.
- `NotifyMoveInput` cancels synchronously: the state is set to Grounded, the montages stop with a 0.2 s Inertialization, and the movement mode becomes Walking.
- The `AddMovementInput` on the next line therefore moves the character on the same frame.
- The AnimInstance reads the new state in the same frame's anim update. `UMotoRiderComponent` is made a tick prerequisite of the mesh, and the state machine transition is an Inertialization.

## 2.6 Quick tests in PIE

- Low-speed tip: ride slowly, then in the bike Blueprint call **MotoCrashMonitor ▸ Force Crash (Speed Mph 12, Fell To Left true)**. Expected sequence:
  1. Hands release over 0.22 s.
  2. Crouch alongside the bike.
  3. Rise onto the flank, warped to the traced surface.
  4. Head-grab.
  5. Return to Grounded after 7.1 s.

  Push the stick during steps 3–4 and the recovery cancels within one frame.
- High-speed crash: **Force Crash (35, false)**. The rider ragdolls with bracing that fades over 0.8 s, then recovers about 0.6 s after settling: the ragdoll pose blends (0.35 s) into the face-down or face-up get-up, which stands the rider up in 2.2 / 2.3 s. Pushing the stick during the first 75 % does nothing; after that it cancels the rest of the get-up within one frame. `Is Getting Up` is true while it plays.
- `stat MotoKit` shows `Moto Rider Tick` and `Moto AnimInstance Update (IK targets + traces)`.
- `showdebug animation` shows the state machine and the inertialization requests.
