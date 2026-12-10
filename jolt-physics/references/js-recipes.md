# JoltPhysics.js recipes (browser + Three.js)

Taken from the upstream `JoltPhysics.js/Examples`. Names match `JoltJS.idl`.
`RVec3` equals `Vec3` unless the build uses double precision.

## 1. Init, layers, world

```js
import initJolt from 'https://www.unpkg.com/jolt-physics@1.1.2/dist/jolt-physics.wasm-compat.js';
// npm: import initJolt from 'jolt-physics';            (or 'jolt-physics/debug-wasm-compat')
const Jolt = await initJolt();

const L_STATIC = 0, L_MOVING = 1, NUM_LAYERS = 2;

const settings = new Jolt.JoltSettings();
settings.mMaxWorkerThreads = 3;                      // ignored by single-thread builds

const pairs = new Jolt.ObjectLayerPairFilterTable(NUM_LAYERS);
pairs.EnableCollision(L_STATIC, L_MOVING);
pairs.EnableCollision(L_MOVING, L_MOVING);

const BP_STATIC = new Jolt.BroadPhaseLayer(0), BP_MOVING = new Jolt.BroadPhaseLayer(1);
const bp = new Jolt.BroadPhaseLayerInterfaceTable(NUM_LAYERS, 2);
bp.MapObjectToBroadPhaseLayer(L_STATIC, BP_STATIC);
bp.MapObjectToBroadPhaseLayer(L_MOVING, BP_MOVING);
Jolt.destroy(BP_STATIC); Jolt.destroy(BP_MOVING);   // copied into bp

settings.mObjectLayerPairFilter = pairs;
settings.mBroadPhaseLayerInterface = bp;
settings.mObjectVsBroadPhaseLayerFilter =
  new Jolt.ObjectVsBroadPhaseLayerFilterTable(bp, 2, pairs, NUM_LAYERS);

// Optional while debugging (pair with the debug-wasm-compat flavour):
const onAssert = new Jolt.AssertFailedHandlerJS();
onAssert.OnAssertFailed = (expr, msg, file, line) =>
  console.error(`Jolt assert ${Jolt.UTF8ToString(expr)} ${Jolt.UTF8ToString(msg)} ${Jolt.UTF8ToString(file)}:${line}`);
settings.mAssertFailedHandler = onAssert;

const jolt = new Jolt.JoltInterface(settings);
Jolt.destroy(settings);
const physicsSystem = jolt.GetPhysicsSystem();
const bodyInterface = physicsSystem.GetBodyInterface();
// physicsSystem.SetGravity(new Jolt.Vec3(0, -9.81, 0));
```

## 2. Bodies

In JS, `BodyCreationSettings` takes a built **`Shape`**, never `ShapeSettings` (passing settings
crashes inside WASM with "null function or function signature mismatch"). Build shapes first:

```js
// ShapeSettings -> Shape, keeping our own reference while the settings are freed
function makeShape(settings) {
  const r = settings.Create();
  if (r.HasError()) throw new Error(r.GetError().c_str());
  const shape = r.Get(); shape.AddRef(); r.Clear(); Jolt.destroy(settings);
  return shape;                     // call shape.Release() once a body holds it
}

function addBody(shape, pos, rot, motion, layer, { mass, friction, restitution } = {}) {
  const p = new Jolt.RVec3(pos.x, pos.y, pos.z);
  const q = rot ? new Jolt.Quat(rot.x, rot.y, rot.z, rot.w) : Jolt.Quat.prototype.sIdentity();
  const cs = new Jolt.BodyCreationSettings(shape, p, q, motion, layer);
  if (friction !== undefined) cs.mFriction = friction;
  if (restitution !== undefined) cs.mRestitution = restitution;
  if (mass !== undefined) {
    cs.mOverrideMassProperties = Jolt.EOverrideMassProperties_CalculateInertia;
    cs.mMassPropertiesOverride.mMass = mass;
  }
  const body = bodyInterface.CreateBody(cs);
  Jolt.destroy(cs); Jolt.destroy(p); if (rot) Jolt.destroy(q);
  bodyInterface.AddBody(body.GetID(),
    motion === Jolt.EMotionType_Static ? Jolt.EActivation_DontActivate : Jolt.EActivation_Activate);
  return body;
}

const floor = addBody(makeShape(new Jolt.BoxShapeSettings(new Jolt.Vec3(50, 0.5, 50), 0.05)),
  { x: 0, y: -0.5, z: 0 }, null, Jolt.EMotionType_Static, L_STATIC);
const ball = addBody(new Jolt.SphereShape(0.5),          // simple shapes also have direct constructors
  { x: 0, y: 5, z: 0 }, null, Jolt.EMotionType_Dynamic, L_MOVING);
physicsSystem.OptimizeBroadPhase();   // once, after the level is loaded
```

Other shapes: `CapsuleShapeSettings(halfHeight, radius)`,
`CylinderShapeSettings(halfHeight, radius, convexRadius)`,
`ConvexHullShapeSettings` (push points into `mPoints`), `StaticCompoundShapeSettings`
(`AddShape(pos, rot, shapeSettings)`), `MeshShapeSettings` (static only),
`HeightFieldShapeSettings` (see `heightfield.html`), `RotatedTranslatedShapeSettings`
and `OffsetCenterOfMassShapeSettings` to move a centre of mass (cars: lower it).

Remove: `bodyInterface.RemoveBody(id); bodyInterface.DestroyBody(id);`

Velocity / forces (from outside the step): `bodyInterface.SetLinearVelocity(id, v)`,
`AddForce(id, f)`, `AddImpulse(id, j)`, `AddTorque`, `AddAngularImpulse`,
`MoveKinematic(id, pos, rot, dt)` for kinematic bodies,
`SetPositionAndRotation(id, p, q, Jolt.EActivation_Activate)` to teleport.

## 3. Step and sync to Three.js

```js
const meshes = new Map();          // BodyID index -> { body, mesh }
function link(body, mesh) { meshes.set(body.GetID().GetIndexAndSequenceNumber(), { body, mesh }); }

function step(dt) {
  dt = Math.min(dt, 1 / 30);
  jolt.Step(dt, dt > 1 / 55 ? 2 : 1);           // (deltaTime, collisionSteps)
  for (const { body, mesh } of meshes.values()) {
    const p = body.GetPosition(), r = body.GetRotation();   // temporaries: copy now
    mesh.position.set(p.GetX(), p.GetY(), p.GetZ());
    mesh.quaternion.set(r.GetX(), r.GetY(), r.GetZ(), r.GetW());
  }
}
```

For smooth rendering at variable frame rates, step at a fixed 1/60 with an
accumulator and lerp/slerp between the previous and current transforms.

## 4. Raycast (closest hit)

```js
const ray = new Jolt.RRayCast();
ray.mOrigin.Set(ox, oy, oz);
ray.mDirection.Set(dx * len, dy * len, dz * len);   // direction carries the length
const rs = new Jolt.RayCastSettings();
const col = new Jolt.CastRayClosestHitCollisionCollector();
const bpF = new Jolt.DefaultBroadPhaseLayerFilter(jolt.GetObjectVsBroadPhaseLayerFilter(), L_MOVING);
const objF = new Jolt.DefaultObjectLayerFilter(jolt.GetObjectLayerPairFilter(), L_MOVING);
const bodyF = new Jolt.BodyFilter(), shapeF = new Jolt.ShapeFilter();
physicsSystem.GetNarrowPhaseQuery().CastRay(ray, rs, col, bpF, objF, bodyF, shapeF);
if (col.HadHit()) {
  const hitPoint = ray.GetPointOnRay(col.mHit.mFraction);
  const body = physicsSystem.GetBodyLockInterfaceNoLock().TryGetBody(col.mHit.mBodyID);
  const n = body.GetWorldSpaceSurfaceNormal(col.mHit.mSubShapeID2, hitPoint);
}
// All hits: CastRayAllHitCollisionCollector -> col.mHits.size() / col.mHits.at(i)
// Keep ray/settings/filters/collector alive and reuse them; col.Reset() between casts.
```

## 5. Contact listener and sensors

```js
const listener = new Jolt.ContactListenerJS();
listener.OnContactValidate = (b1, b2, baseOffset, result) =>
  Jolt.ValidateResult_AcceptAllContactsForThisBodyPair;
listener.OnContactAdded = (b1, b2, manifold, settings) => {
  b1 = Jolt.wrapPointer(b1, Jolt.Body); b2 = Jolt.wrapPointer(b2, Jolt.Body);
  // record only - no velocity changes, no add/remove here (worker thread, mid-step)
};
listener.OnContactPersisted = listener.OnContactAdded;
listener.OnContactRemoved = (subShapePair) => {};
physicsSystem.SetContactListener(listener);
```

All four callbacks must be assigned. A sensor is any body with
`creationSettings.mIsSensor = true`; it reports contacts but never pushes. To let a
static sensor detect sleeping or kinematic bodies, set
`mCollideKinematicVsNonDynamic = true` and keep it on a layer that collides with them.

## 6. Buoyancy (water volume)

```js
// Waves: fit a plane to your wave function under the hull each step (mean height + slopes along and
// across), pass its point and normal; Jolt computes the exact submerged volume of the hull below it.
// Tune `buoyancy` so the body floats at its drawn waterline: equilibrium submerged volume = total volume / buoyancy.
// 1. sensor box covering the water, on L_STATIC (collides with L_MOVING)
// 2. listener records bodies touching it into a Set each step
// 3. after jolt.Step:
const surfacePos = new Jolt.RVec3(0, waterY, 0), up = new Jolt.Vec3(0, 1, 0);
const flow = new Jolt.Vec3(0, 0, 0), g = physicsSystem.GetGravity();
for (const body of inWater)
  body.ApplyBuoyancyImpulse(surfacePos, up, 1.1 /*buoyancy*/, 0.3 /*linear drag*/,
                            0.05 /*angular drag*/, flow, g, dt);
inWater.clear();
```

`buoyancy` > 1 floats, 1 neutral, < 1 sinks. For waves, set `surfacePos.y` per body
from your wave function (sample at the body's position) and tilt `up` to the
wave normal. The `bodyInterface.ApplyBuoyancyImpulse(bodyID, ...)` overload takes
the locks for you.

## 7. Character (CharacterVirtual)

```js
const cs = new Jolt.CharacterVirtualSettings();
cs.mShape = new Jolt.RotatedTranslatedShapeSettings(
  new Jolt.Vec3(0, 0.9, 0), Jolt.Quat.prototype.sIdentity(),
  new Jolt.CapsuleShapeSettings(0.6, 0.3)).Create().Get();
cs.mMass = 70; cs.mMaxSlopeAngle = Math.PI / 4;
cs.mSupportingVolume = new Jolt.Plane(Jolt.Vec3.prototype.sAxisY(), -0.3);
const character = new Jolt.CharacterVirtual(cs, Jolt.RVec3.prototype.sZero(),
  Jolt.Quat.prototype.sIdentity(), physicsSystem);

const upd = new Jolt.ExtendedUpdateSettings();          // mWalkStairsStepUp, mStickToFloorStepDown
const bpF = new Jolt.DefaultBroadPhaseLayerFilter(jolt.GetObjectVsBroadPhaseLayerFilter(), L_MOVING);
const objF = new Jolt.DefaultObjectLayerFilter(jolt.GetObjectLayerPairFilter(), L_MOVING);
const bodyF = new Jolt.BodyFilter(), shapeF = new Jolt.ShapeFilter();

function updateCharacter(dt, wishVel /*Jolt.Vec3*/, jump) {
  character.UpdateGroundVelocity();
  const v = character.GetLinearVelocity();              // build new velocity:
  // grounded: ground velocity + wishVel (+ jump); airborne: keep v, add gravity*dt
  character.SetLinearVelocity(newVel);
  character.ExtendedUpdate(dt, character.GetUp(), upd, bpF, objF, bodyF, shapeF,
                           jolt.GetTempAllocator());
  // character.GetPosition(), GetGroundState() === Jolt.EGroundState_OnGround
}
```

`ExtendedUpdate` handles stairs and sticking to slopes; plain `Update` doesn't.
`CharacterContactListenerJS` lets it push boxes or ignore bodies.

## 8. Wheeled vehicle

```js
// car body: OffsetCenterOfMassShapeSettings(new Vec3(0,-h,0), BoxShapeSettings(...)),
// mOverrideMassProperties = CalculateInertia, mass ~1500, then add as Dynamic/L_MOVING
const vehicle = new Jolt.VehicleConstraintSettings();
vehicle.mMaxPitchRollAngle = Math.PI / 3;
for (const [x, z, front] of wheelLayout) {
  const w = new Jolt.WheelSettingsWV();
  w.mPosition = new Jolt.Vec3(x, -0.9 * halfHeight, z);
  w.mMaxSteerAngle = front ? 0.5 : 0; w.mMaxHandBrakeTorque = front ? 0 : 4000;
  w.mRadius = 0.3; w.mWidth = 0.1;
  w.mSuspensionMinLength = 0.3; w.mSuspensionMaxLength = 0.5;
  vehicle.mWheels.push_back(w);
}
const ctl = new Jolt.WheeledVehicleControllerSettings();
ctl.mEngine.mMaxTorque = 500; ctl.mTransmission.mClutchStrength = 10;
const diff = new Jolt.VehicleDifferentialSettings();
diff.mLeftWheel = 0; diff.mRightWheel = 1;             // front-wheel drive
ctl.mDifferentials.push_back(diff);
vehicle.mController = ctl;
// anti-roll: VehicleAntiRollBar { mLeftWheel, mRightWheel } -> vehicle.mAntiRollBars.push_back

const constraint = new Jolt.VehicleConstraint(carBody, vehicle);
constraint.SetVehicleCollisionTester(new Jolt.VehicleCollisionTesterCastCylinder(L_MOVING, 0.05));
physicsSystem.AddConstraint(constraint);
physicsSystem.AddStepListener(new Jolt.VehicleConstraintStepListener(constraint));
const controller = Jolt.castObject(constraint.GetController(), Jolt.WheeledVehicleController);

// per frame, before jolt.Step:
controller.SetDriverInput(forward /*-1..1*/, right /*-1..1*/, brake /*0..1*/, handBrake /*0..1*/);
bodyInterface.ActivateBody(carBody.GetID());           // wake it when there's input
// wheel visuals: constraint.GetWheelWorldTransform(i, wheelRight, wheelUp)
```

Motorcycle: `MotorcycleControllerSettings` + `WheelSettingsWV` x2 (see
`vehicle_motorcycle.html`). Tank: `TrackedVehicleControllerSettings` +
`WheelSettingsTV` (see `vehicle_tank.html`).

## 9. Cleanup

```js
bodyInterface.RemoveBody(id); bodyInterface.DestroyBody(id);   // each body
Jolt.destroy(jolt);                                            // whole world
```

`proper_cleanup.html` walks through ownership step by step; `snapshot.html` shows
`SaveState`/`RestoreState` for replays and rollback.
