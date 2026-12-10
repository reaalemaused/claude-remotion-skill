---
name: jolt-physics
description: Build, integrate and debug rigid-body and soft-body physics with Jolt Physics (C++) or JoltPhysics.js (WebAssembly, npm `jolt-physics`), including Three.js scenes. Use this skill whenever the user mentions Jolt, JoltPhysics, jolt-physics, or wants physics in a C++ engine or a browser/Three.js game: falling or stacking bodies, collision layers, raycasts, sensors and triggers, buoyancy, ragdolls, constraints and motors, character controllers, wheeled/tracked vehicles, motorcycles, soft bodies, determinism or double precision. Also use it when Jolt code crashes, leaks memory, or bodies won't move. Read it BEFORE writing any Jolt code.
---

# Jolt Physics

Jolt is a multi-core rigid/soft-body physics engine in C++17 (MIT licence, used in
Horizon Forbidden West and Death Stranding 2). JoltPhysics.js wraps the same API for
the browser via Emscripten. Upstream: `github.com/jrouwe/JoltPhysics` (C++),
`github.com/jrouwe/JoltPhysics.js` (JS). The authoritative design document is
`Docs/Architecture.md` in the C++ repo; the smallest complete program is
`HelloWorld/HelloWorld.cpp`. When an API detail here is unclear, read those two (or
`JoltJS.idl` for the JS binding surface) rather than guessing.

## Non-negotiable rules

1. **Layers come first.** Every world needs an object-layer pair filter, a
   broad-phase layer interface and an object-vs-broad-phase filter. Minimum: two
   object layers (`NON_MOVING=0`, `MOVING=1`) mapped to two broad-phase layers; static
   vs static never collides. Bodies on a layer the filters don't know are silently
   ignored.
2. **Bodies don't wake themselves.** `AddBody(id, EActivation::Activate)` for dynamic
   bodies, `DontActivate` for static ones. Changing a body's position, velocity or
   shape through `BodyInterface` without activating it leaves it asleep.
3. **Use `BodyInterface`, never raw `Body*` writes from outside the step.** It takes
   the locks. Use `GetBodyInterfaceNoLock()` only on the physics thread or when you
   know nothing else is running.
4. **Never change velocities or add/remove bodies inside contact callbacks.** They run
   on worker threads mid-step. Record what happened, then act after `Update`.
5. **Fixed step.** Step at 1/60 s (clamp large frame `dt` to ≤ 1/30, and use 2
   collision steps when `dt > 1/55`). Render from body transforms after the step.
6. **Call `OptimizeBroadPhase()` once** after bulk-adding the level's bodies, never
   every frame.
7. **Units are metres, kilograms, seconds; Y is up by default** (gravity −9.81 Y).
   A 100-unit "metre" breaks sleep thresholds, speculative contacts and solver tuning.
8. **Convex radius:** boxes/cylinders/hulls have a rounded convex radius (default
   0.05). Shapes smaller than ~2× that need a smaller radius or they lose detail.
9. **Mesh and heightfield shapes are static-only** (they can't collide with each
   other). Moving bodies need convex shapes or compounds of them.
10. **JS: every `new Jolt.X` needs `Jolt.destroy(x)`** unless ownership passed to
    another object (see Memory below). Leaks grow the WASM heap until it aborts.

## C++ world setup (from HelloWorld)

```cpp
RegisterDefaultAllocator();                  // or RegisterCustomAllocator
Trace = MyTrace; JPH_IF_ENABLE_ASSERTS(AssertFailed = MyAssertFailed;)
Factory::sInstance = new Factory();
RegisterTypes();

TempAllocatorImpl temp_allocator(10 * 1024 * 1024);   // per-step scratch
JobSystemThreadPool job_system(cMaxPhysicsJobs, cMaxPhysicsBarriers,
                               thread::hardware_concurrency() - 1);

// Your three layer classes:
//   ObjectLayerPairFilterImpl::ShouldCollide(ObjectLayer, ObjectLayer)
//   BPLayerInterfaceImpl : BroadPhaseLayerInterface (GetNumBroadPhaseLayers,
//       GetBroadPhaseLayer, GetBroadPhaseLayerName under JPH_EXTERNAL_PROFILE/PROFILE)
//   ObjectVsBroadPhaseLayerFilterImpl::ShouldCollide(ObjectLayer, BroadPhaseLayer)
// (or the ready-made ObjectLayerPairFilterTable / BroadPhaseLayerInterfaceTable /
//  ObjectVsBroadPhaseLayerFilterTable)

PhysicsSystem physics_system;
physics_system.Init(cMaxBodies, cNumBodyMutexes /*0 = auto*/, cMaxBodyPairs,
                    cMaxContactConstraints, bp_layer_interface,
                    object_vs_bp_filter, object_pair_filter);
physics_system.SetContactListener(&contact_listener);      // optional
physics_system.SetBodyActivationListener(&activation_listener); // optional

BodyInterface &bi = physics_system.GetBodyInterface();
BodyCreationSettings floor(new BoxShape(Vec3(100, 1, 100)), RVec3(0, -1, 0),
                           Quat::sIdentity(), EMotionType::Static, Layers::NON_MOVING);
bi.CreateAndAddBody(floor, EActivation::DontActivate);
BodyID ball = bi.CreateAndAddBody(
    BodyCreationSettings(new SphereShape(0.5f), RVec3(0, 2, 0), Quat::sIdentity(),
                         EMotionType::Dynamic, Layers::MOVING),
    EActivation::Activate);
physics_system.OptimizeBroadPhase();

while (running) physics_system.Update(1.0f / 60.0f, 1, &temp_allocator, &job_system);

bi.RemoveBody(ball); bi.DestroyBody(ball);   // remove first, then destroy
UnregisterTypes(); delete Factory::sInstance; Factory::sInstance = nullptr;
```

Shapes are ref-counted (`Ref<Shape>` / `RefConst<Shape>`). Build complex ones from
settings and check the result: `ShapeSettings::ShapeResult r = settings.Create();
if (r.HasError()) ... r.Get()`.

## Building the C++ library

- Linux/macOS: `cd Build && ./cmake_linux_clang_gcc.sh Release clang++` then
  `cmake --build Linux_Release -j$(nproc)`. Configs: `Debug` (asserts),
  `Release` (profiler + debug renderer), `Distribution` (ship this). Extra flags:
  `--double` (double precision), `--deterministic`, `--shared`.
- Windows: `Build/cmake_vs2022_cl.bat`, open `Build/VS2022_CL/JoltPhysics.sln`.
- Unit tests: run `UnitTests` from the build dir (doctest: `-ts=Suite`, `-tc=Case`).
- In your project, prefer CMake `FetchContent` on `JoltPhysics` with `SOURCE_SUBDIR
  Build` (see the `JoltPhysicsHelloWorld` repo). Useful options: `DOUBLE_PRECISION`,
  `CROSS_PLATFORM_DETERMINISTIC`, `USE_ASSERTS`, `OBJECT_LAYER_BITS`,
  `TARGET_UNIT_TESTS/SAMPLES/VIEWER=OFF` when embedding.
- **ABI trap:** your code and the library must be compiled with identical defines
  (`JPH_DOUBLE_PRECISION`, `JPH_CROSS_PLATFORM_DETERMINISTIC`, `JPH_OBJECT_LAYER_BITS`,
  `JPH_DEBUG_RENDERER`, `JPH_PROFILE_ENABLED`, `JPH_FLOATING_POINT_EXCEPTIONS_ENABLED`,
  ...). Link the CMake target `Jolt` so they propagate; `JPH_VERSION_ID` / 
  `VerifyJoltVersionID()` catches mismatches at startup.
- No RTTI, no exceptions. Library source files are listed explicitly in
  `Jolt/Jolt.cmake`; adding a file to the library means editing that list.

## JoltPhysics.js (browser, Three.js)

Install `npm i jolt-physics`, or import from a CDN with a pinned version:

```js
import initJolt from 'https://www.unpkg.com/jolt-physics@1.1.2/dist/jolt-physics.wasm-compat.js';
const Jolt = await initJolt();
```

Flavours: `wasm-compat` (default; WASM embedded, single file - use this for
artifacts and simple hosting), `wasm` (separate .wasm, pass `locateFile`), `asm`
(no WASM), `debug-wasm-compat` (asserts on - use while debugging), and
`*-multithread` variants (need `SharedArrayBuffer`, i.e. COOP/COEP headers).

The full setup, step loop, Three.js sync and per-feature recipes (raycast, buoyancy,
character, vehicle, contact listener) are in **`references/js-recipes.md`**. Read it
before writing JS.

### Memory (the #1 source of JS bugs)

- Plain value objects (`Vec3`, `RVec3`, `Quat`, `BodyCreationSettings`,
  `RRayCast`, collectors, filters, `JoltSettings`) → `Jolt.destroy(x)` when done.
  Reuse scratch `Vec3`s in the frame loop instead of allocating per frame.
- RefTarget objects (`ShapeSettings`, `Shape`, `PhysicsMaterial`,
  `ConstraintSettings`, `Constraint`, ...) are ref-counted: passing one into
  another object hands it over (`new BoxShapeSettings(size, r, material)` owns
  `material`; `BodyCreationSettings` holds a reference to its shape). Keep one with
  `AddRef()`, drop it with `Release()`; don't `destroy` a ref-counted object that
  something else still owns.
- `BodyCreationSettings` takes a built `Shape`, not `ShapeSettings`: call
  `settings.Create().Get()` first (or a direct constructor like `new Jolt.SphereShape(r)`).
  Passing settings crashes in WASM with "null function or function signature mismatch".
- Bodies: `bodyInterface.RemoveBody(id)` then `bodyInterface.DestroyBody(id)`.
- Getters like `body.GetPosition()` return a temporary view: copy the numbers out
  immediately (`p.GetX()`), don't keep the object across calls.
- Pointers from callbacks are raw ints: `Jolt.wrapPointer(ptr, Jolt.Body)`.
  Polymorphic returns need `Jolt.castObject(obj, Jolt.WheeledVehicleController)`.

## Feature map (what to reach for)

| Need | Use |
|---|---|
| Trigger volume | `BodyCreationSettings.mIsSensor = true` + contact listener |
| Water / buoyancy | Sensor volume, then `body.ApplyBuoyancyImpulse(...)` after the step |
| Kinematic platform | `EMotionType::Kinematic` + `MoveKinematic(id, pos, rot, dt)` |
| Raycast / mouse pick | `GetNarrowPhaseQuery().CastRay` with a closest-hit collector |
| Sweep / overlap | `CastShape`, `CollideShape`, `CollidePoint`; broad-phase only: `GetBroadPhaseQuery()` |
| Player controller | `CharacterVirtual` (kinematic, stairs, slopes); `Character` is the rigid-body variant |
| Car / truck / bike / tank | `VehicleConstraint` + `WheeledVehicleControllerSettings` / `MotorcycleControllerSettings` / `TrackedVehicleControllerSettings` |
| Joints | Fixed, Point, Distance, Hinge, Slider, Cone, SwingTwist, SixDOF, Path, Gear, RackAndPinion, Pulley (most with motors and limits) |
| Ragdoll | `RagdollSettings` from a `Skeleton`, drive with `DriveToPoseUsingMotors` |
| Cloth / jelly | `SoftBodyCreationSettings` + `SoftBodySharedSettings` |
| Terrain | `HeightFieldShapeSettings` (static only) |
| Huge worlds | `--double` / `DOUBLE_PRECISION` (positions become `RVec3`/`DVec3`) |
| Replays / lockstep | `CROSS_PLATFORM_DETERMINISTIC` + same body add order + `SaveState`/`RestoreState` |
| Debug draw | Release build `DebugRenderer`; JS: `render-debug` example |

## Debugging checklist

- Body doesn't move: not activated; on a layer filtered against everything; mass
  zero (static/kinematic); or gravity factor 0.
- Falls through floor: tunnelling → `mMotionQuality = EMotionQuality::LinearCast`
  for fast small bodies; floor thinner than the convex radius; wrong layer filter.
- Jitter / explosions: scale too big or tiny, mass ratios above ~1:100 in stacks or
  joints, overlapping spawn positions, too few solver iterations
  (`PhysicsSettings::mNumVelocitySteps/mNumPositionSteps`).
- Assert/abort in JS: switch to `debug-wasm-compat` and install an assert handler
  (`new Jolt.AssertFailedHandlerJS` in `JoltSettings`) to see the message.
- Leak in JS: watch `Jolt.HEAP8.length` / count `new Jolt.` in the frame loop.
- C++ link errors or random corruption: define mismatch (see ABI trap).

## Where to look upstream

- `Docs/Architecture.md` - bodies, shapes, layers, threading, sleeping, determinism.
- `HelloWorld/HelloWorld.cpp` - minimal C++ program.
- `Samples/Tests/**` - one C++ test scene per feature (vehicles, characters, soft
  bodies, constraints); the best reference for any feature.
- JoltPhysics.js `Examples/*.html` - falling_shapes, buoyancy, character_virtual,
  vehicle_wheeled, vehicle_motorcycle, vehicle_tank, ray_cast, contact_listener,
  heightfield, constraints, soft bodies, proper_cleanup, snapshot, render-debug.
- JoltPhysics.js `JoltJS.idl` - the exact JS-visible API.
