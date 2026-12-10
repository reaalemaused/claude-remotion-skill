# 5 · iOS (A18, locked 60 fps) constraints and how the kit meets them

**Important:** the C++ in this kit has **not been compiled or profiled on a device**: no Unreal Engine or iPhone was available where it was written. The numbers below are budgets and estimates, labelled as such. Section 5.6 is the procedure to measure them on the device.

## 5.1 IK under 0.35 ms per frame

What runs each frame for the player rider:

| Work | Thread | Est. cost on A18 |
|---|---|---|
| `UMotoRiderAnimInstance::NativeUpdateAnimation`: socket reads, ≤ 4 line traces against **one** bike component (`LineTraceComponent`), falling back to a world line trace only on a miss | game | ≈ 0.02–0.06 ms (component traces against a physics asset are a few µs each) |
| `CR_MotoSurfaceIK`: 4 × Basic IK (analytic two-bone), about 70 RigVM math nodes, 5 cached transforms | anim worker (multi-threaded update) | ≈ 0.05–0.12 ms |
| Total IK | | **≈ 0.07–0.18 ms estimated**, inside the 0.35 ms budget with margin |

Why it is cheap:
- Basic IK is closed-form: no iterations and no Full Body IK solver.
- The traces target only the bike component. The ray start and end straddle last frame's foot, so they are short and never re-trace for convergence.
- The Control Rig node's **Alpha is bound to `SurfaceIKNodeAlpha`**. In normal locomotion (not on a bike) it is 0 and the node is **skipped entirely**.
- The Control Rig node's **LOD Threshold = 1**, so there is no IK at LOD2 and beyond.

## 5.2 16-bit compressed animations

`import_moto_anims.py` creates **`ABC_Moto_16bit`**, a Bone Compression Settings asset using the Bitwise codec:
- **Rotation `ACF_Fixed48NoW`**: quaternion X/Y/Z stored as three 16-bit fixed-point values, W reconstructed
- **Translation `ACF_IntervalFixed32NoW`**: range-reduced 11/11/10 bits, 32 bits per key
- **Scale `ACF_Identity`**: the clips have no scale

The settings are assigned to all four sequences. Curve compression stays at the project default. The three alpha curves are only a few keys each.

To trade exact 16-bit for smaller memory later, switch the codec to ACL (`AnimBoneCompressionCodec_ACL`, default in UE 5.3+), which uses variable bit rate and is usually smaller still. The Bitwise codec is used here because the requirement was an explicit fixed 16-bit format.

## 5.3 Distance-based update throttling (URO)

`UMotoKitLibrary::ApplyMobileAnimSettings(Mesh, bIsLocalPlayer)`:
- **Player**: URO off and `AlwaysTickPose`. The player is always close and crash cameras can briefly lose sight of the mesh, so it is never skipped.
- **NPC riders and all bike skeletal meshes**:
  - `bEnableUpdateRateOptimizations = true`, `OnlyTickPoseWhenRendered`
  - LOD map: LOD0 every frame, LOD1 every 2nd, LOD2 every 3rd, LOD3+ every 4th
  - `BaseNonRenderedUpdateRate = 4`, `MaxEvalRateForInterpolation = 4` (skipped frames are interpolated)

Call it in BeginPlay, after the mesh is registered. Give NPC meshes LODs with **LOD screen sizes 1.0 / 0.5 / 0.25 / 0.12** so the LOD index tracks distance.

`DefaultEngine.ini`:

```ini
[/Script/Engine.Engine]
bAllowMultiThreadedAnimationUpdate=True

[/Script/IOSRuntimeSettings.IOSRuntimeSettings]
FrameRateLock=PUFRL_60
```

In `DefaultDeviceProfiles.ini` for the iPhone profiles:

```ini
[IOS DeviceProfile]
+CVars=a.URO.ForceAnimRate=0
+CVars=a.ParallelAnimUpdate=1
+CVars=a.ParallelAnimEvaluation=1
```

In `ABP_PlayerCharacter` Class Settings: **Use Multi Threaded Animation Update** on. Keep every transition rule a single bool (fast path); the compiler warns if any rule leaves the fast path.

## 5.4 Zero per-tick heap allocations

What the kit does:
- All per-frame state is fixed member data: floats, vectors, weak pointers.
- `FCollisionQueryParams` are built once, at BeginPlay or on Mount, and passed by const reference. Their ignore lists never grow per frame.
- Montage end delegates are bound once in BeginPlay and re-used (`Montage_SetEndDelegate` copies a delegate that is already bound).
- The camera shake is analytic (sum of sines): no `UCameraShakeBase` instance spawned per hit.
- Allocations happen only in BeginPlay, `Mount()` and the URO setup, plus `UE_LOG` on a crash event, which is not per tick.
- Montages are started on events, never per tick.

To verify on device, run a Development build with `-trace=memory,cpu` and Unreal Insights ▸ Memory Insights. Filter allocations by the call stack `UMotoRider*` / `UMotoCrashMonitor*` during a steady 10 s ride. There should be no allocations attributed to them after the first frame.

## 5.5 Joystick override with zero input lag

See `02_UE5_Setup.md §2.5`. The cancel runs inside the Enhanced Input handler, before CharacterMovement and before the mesh/anim tick of the same frame:
- The rider component is a tick prerequisite of the mesh.
- The montage stop uses the **Inertialization** blend mode, so the pose change is absorbed by the AnimGraph's Inertialization node instead of a cross-fade delay.

## 5.6 Measure it

1. Package **Development** for iOS. Run with `-trace=cpu,frame,anim,memory -statnamedevents`.
2. Ride, crash at 12 mph (`Force Crash`), and let the full 15 s recovery play.
3. In Unreal Insights, look at:
   - **`Moto AnimInstance Update (IK targets + traces)`** and **`Moto Rider Tick`** (game thread)
   - **`FAnimNode_ControlRig`** / `ControlRig_Execute` (worker)

   Their sum per frame is the IK cost to hold under 0.35 ms.
4. For a quick check, use `stat MotoKit`, `stat anim` and `stat unit` in the console of a device build.
