# UE5 Moto Crash Kit

Motorcycle riding, low-speed tip recovery, stand-on-the-bike, head-grab reaction, high-speed ragdoll and face-down / face-up get-ups for a UE5 third-person game, targeting iOS at 60 fps.

```
blender/moto_anim_generator.py        Blender bpy: 6 clips @60 fps on UE5 Manny bone names (+ IK alpha curves, socket report)
ue5/Plugins/MotoKit/                  C++ runtime plugin
   MotoCrashMonitorComponent          on the bike: tilt > 55° / impact detection, <22 mph tip vs ≥22 mph crash
   MotoRiderComponent                 on the character: state pipeline, motion-warped rise, montages, ragdoll +
                                      physical animation recovery + get-up montages, crash camera (lag, FOV, micro-shake), input cancel
   MotoRiderAnimInstance              ABP parent: Control Rig inputs, foot traces on the tilted bike, lean time
   MotoKitLibrary                     mobile URO / tick settings, mph helpers
ue5/Python/import_moto_anims.py       Unreal Editor Python: import + curves + root motion + additive + 16-bit + montages
docs/01_Blender.md                    running the generator, clip table, measured contact errors, bike socket offsets
docs/02_UE5_Setup.md                  plugin, slots, mirror table, import, bike sockets, character, input code, PIE tests
docs/03_AnimBP_StateMachine.md        AnimGraph chain, 6 states, 11 transitions with blend times, inertialization
docs/04_ControlRig_CR_MotoSurfaceIK.md  node-by-node Control Rig wiring
docs/05_iOS_Performance.md            IK budget, 16-bit compression, URO, zero-alloc, measuring on device
```

## Order of work

1. **Blender**: `blender --background your_manny.blend --python blender/moto_anim_generator.py -- --rig Armature --out //moto_fbx` (or `--proxy`). See `docs/01_Blender.md`.
2. **Plugin**: copy `ue5/Plugins/MotoKit` into your project and build. See `docs/02_UE5_Setup.md §2.1`.
3. **Slots and mirror table**: `docs/02 §2.2`.
4. **Import**: `py ".../import_moto_anims.py" --src ".../moto_fbx"`. See `docs/02 §2.3`.
5. **Bike**: MotoCrashMonitor component and the 7 sockets. See `docs/02 §2.4`.
6. **Character**: Motion Warping and MotoRider components plus 4 lines of input code. See `docs/02 §2.5`.
7. **Control Rig** `CR_MotoSurfaceIK`: `docs/04`.
8. **AnimBP** `ABP_PlayerCharacter`: `docs/03`.
9. **Mobile settings**: `docs/05`.

## What was verified, and what was not

- **Verified (Blender, bpy 4.2.0):**
  - All six clips generate and export (ride, tip, rise, reaction, get-up face down, get-up face up).
  - Contact error measured on Blender's own interpolated result: hands ≤ 4.6 mm, ankles 0 mm.
  - Get-ups checked on every frame: no joint more than 2 mm below the floor.
  - The same result on a foreign rig (cm units, random bone rolls, different proportions).
  - FBX re-import matches within 2 mm at 60 fps.
  - The ride clip's 105–180 lean sweep is monotonic, with constant pelvis height.
- **Not verified:**
  - The UE5 C++ plugin and the Unreal Python importer have **not been compiled or run**: no Unreal Engine was available here.
  - No device profiling was done. Treat the 0.35 ms IK figure in `docs/05` as an estimate until it is measured with the procedure given there.

  The code targets UE 5.3–5.5 APIs. If your engine version renames a property the Python importer uses, it prints a `[moto] MANUAL:` line with the one-click fix instead of failing.

## Samples

`samples/moto_fbx_proxy/` holds the generator output for the proxy rig (Manny proportions): the 6 clips, `SK_MotoProxy.fbx`, `moto_curves.json` and `moto_report.json`. You can feed them straight to the importer (`--src samples/moto_fbx_proxy`) and test the UE side before running Blender. `docs/moto_contact_sheet.png` shows side and front stick-figure frames of every clip.
