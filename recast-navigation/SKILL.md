---
name: recast-navigation
description: Generate navigation meshes and drive AI movement with Recast & Detour — natively in C++ (recastnavigation; Recast build pipeline, Detour pathfinding queries, DetourCrowd steering and avoidance, DetourTileCache obstacles) or in the browser and Node with recast-navigation-js (WASM; npm `recast-navigation`, `@recast-navigation/three`). Use this skill whenever the user mentions Recast, Detour, navmesh/navigation mesh, recast-navigation-js, or wants NPCs or enemies that find paths, chase the player, patrol, flee, wander to random points, or crowds that avoid each other, plus door, ladder and jump links, dynamic obstacles, or pathfinding on a Three.js, Babylon or PlayCanvas level or a custom C++ engine. Also use it when agents get stuck, walk through walls, jitter, or the navmesh is empty or has holes.
---

# Recast & Detour navigation

| Library | Where |
|---|---|
| **Recast** | Builds the navmesh: voxelises the level geometry, filters what an agent can stand on, then re-triangulates it into a polygon mesh. |
| **Detour** | Runtime: path queries, nearest point, raycasts and random points on the mesh. |
| **DetourCrowd** | Many agents steering, with local avoidance and separation. |
| **DetourTileCache** | Temporary box and cylinder obstacles with fast tile rebuilds. |

C++ repo: https://github.com/recastnavigation/recastnavigation (zlib licence). The web port is https://github.com/isaac-mason/recast-navigation-js (MIT; v0.44 at the time of writing). Its examples are at https://recast-navigation-js.isaacmason.com, and a no-code navmesh builder that exports glTF is at https://navmesh.isaacmason.com.

A navmesh is **not** collision geometry and its paths are not animation splines. Keep the physics engine for collision and steer the agents along the path.

## Choosing the agent parameters (both APIs)

Everything is sized for one agent type, and huge, human and tiny agents need separate navmeshes.

| Param | Meaning | Typical (human, metres) |
|---|---|---|
| `cs` | Cell size on XZ (world units) | 0.2–0.3. Smaller is more accurate but slower and uses more memory. |
| `ch` | Cell height (world units) | 0.1–0.2 |
| `walkableSlopeAngle` | Max slope, in degrees | 45 |
| `walkableHeight` | Agent height, **in cells** | `ceil(1.8 / ch)` |
| `walkableClimb` | Max step up, **in cells** | `floor(0.4 / ch)` |
| `walkableRadius` | Agent radius, **in cells (cs)** | `ceil(0.4 / cs)` |
| `maxEdgeLen` | Max contour edge length, in cells | `12 / cs` (about 12 m) |
| `maxSimplificationError` | Contour simplification | 1.3 |
| `minRegionArea` / `mergeRegionArea` | Remove islands / merge small regions (cells²) | 8 / 20 |
| `maxVertsPerPoly` | Polygon vertices | 6 |
| `detailSampleDist` / `detailSampleMaxError` | Height detail, in world units (dist 0 or ≥ 0.9) | 6 / 1 |
| `tileSize` | Cells per tile side (tiled / tile cache) | 32–64 for a tile cache |

The most common bug is passing metres where the API expects cells. The recast-navigation-js defaults are cs=ch=0.2, walkableHeight 2, walkableClimb 2 and walkableRadius 0.5, in cells. Those are tiny, so always set them for your agent.

## Web: recast-navigation-js with Three.js

```bash
npm i recast-navigation @recast-navigation/three three
# Vite: optimizeDeps: { exclude: ['recast-navigation'] }
```

To use it without a bundler, add an importmap that maps `@recast-navigation/core`, `@recast-navigation/wasm` (`dist/recast-navigation.wasm-compat.js`, which has the WASM inlined, so there is no separate .wasm fetch), `@recast-navigation/generators` and `@recast-navigation/three` to `https://cdn.jsdelivr.net/npm/<pkg>@<ver>/dist/index.mjs` (jsdelivr also serves npm). Pin one version for all four.

```js
import { init, NavMeshQuery, Crowd, exportNavMesh, importNavMesh } from '@recast-navigation/core';
import { threeToSoloNavMesh, threeToTileCache, NavMeshHelper, CrowdHelper, DebugDrawer } from '@recast-navigation/three';

await init();                                         // once; async (WASM)

const walkables = [];                                 // ground, ramps, buildings, static props
scene.traverse(o => { if (o.isMesh && o.userData.navigable) walkables.push(o); });

const cs = 0.25, ch = 0.15, agentH = 1.8, agentR = 0.4, climb = 0.4;
const { success, navMesh } = threeToSoloNavMesh(walkables, {
  cs, ch,
  walkableSlopeAngle: 45,
  walkableHeight: Math.ceil(agentH / ch),
  walkableClimb: Math.floor(climb / ch),
  walkableRadius: Math.ceil(agentR / cs),
  maxEdgeLen: Math.round(12 / cs),
  minRegionArea: 8, mergeRegionArea: 20,
  detailSampleDist: 6, detailSampleMaxError: 1,
});
if (!success) throw new Error('navmesh failed');      // usually the wrong units or empty input
scene.add(new NavMeshHelper(navMesh));                // debug view (or a DebugDrawer)

const query = new NavMeshQuery(navMesh);
const { success: ok, path } = query.computePath(npc.position, player.position); // [{x,y,z}, ...]
const near = query.findClosestPoint(clickPos, { halfExtents: { x: 2, y: 10, z: 2 } }); // snap to the mesh
if (near.success) target = near.point;  // default halfExtents is only 1 m: a miss returns success:false and a garbage point
const { randomPoint } = query.findRandomPointAroundCircle(home, 15);            // wander
```

- `threeToSoloNavMesh` suits small or medium levels. For big worlds use `threeToTiledNavMesh(meshes, { tileSize: 32–64, ... })`.
- Without three, `getPositionsAndIndices(meshes)` from `@recast-navigation/three` or your own flat arrays feed `generateSoloNavMesh(positions, indices, cfg)` / `generateTiledNavMesh` / `generateTileCache` from `@recast-navigation/generators`.
- Input must be right-handed with counter-clockwise winding. Bake world transforms; the helper does this for `THREE.Mesh`.
- Only include surfaces agents may stand on or must avoid. Exclude water, skyboxes, foliage cards and invisible triggers.

### Crowd (many NPCs with avoidance)

```js
const crowd = new Crowd(navMesh, { maxAgents: 64, maxAgentRadius: 0.6 });
const snap = p => query.findClosestPoint(p, { halfExtents: { x: 2, y: 10, z: 2 } }).point;
const agent = crowd.addAgent(snap(spawn), {
  radius: 0.4, height: 1.8, maxSpeed: 3.5, maxAcceleration: 8,
  collisionQueryRange: 2.5, pathOptimizationRange: 10, separationWeight: 2,
});
agent.requestMoveTarget(snap(target));            // targets must be on the mesh
// each frame:
crowd.update(Math.min(dt, 0.1));                   // variable step; simplest and robust
npcMesh.position.copy(agent.position());
const v = agent.velocity(); if (v.x * v.x + v.z * v.z > 1e-4) npcMesh.rotation.y = Math.atan2(v.x, v.z);
```

- Fixed stepping plus interpolation (`crowd.update(1/60, dt, 10)` and `agent.interpolatedPosition`) is deterministic. In v0.44 it is a lag filter: tested in Node, when frame dt equals the fixed dt exactly, `interpolatedPosition` never moves (z stayed at −8 while the agent reached −1.7). Use `agent.position()` unless you need determinism, and test it if you do.
- Other agent controls: `requestMoveVelocity`, `resetMoveTarget`, `teleport`, `updateParameters`, `state()` (for example, on an off-mesh link), `corners()`, and `crowd.removeAgent(agent)`.
- Re-path chasing NPCs every 0.25–0.5 s, not every frame.
- Use `scene.add(new CrowdHelper(crowd))` and call `.update()` to debug.

### Dynamic obstacles (doors, parked cars, barricades)

```js
const { navMesh, tileCache } = threeToTileCache(walkables, { ...cfg, tileSize: 32 });
const { obstacle } = tileCache.addBoxObstacle(pos, { x: 1, y: 1, z: 2 }, yaw); // or addCylinderObstacle(pos, r, h)
tileCache.removeObstacle(obstacle);
for (let i = 0; i < 5; i++) if (tileCache.update(navMesh).upToDate) break; // call regularly; max 64 queued requests
```

### Off-mesh links (ladders, jumps, teleporters)

Pass `offMeshConnections: [{ startPosition, endPosition, radius, bidirectional, area, flags }]` to the solo or tiled generators. For a tile cache, set them in a `TileCacheMeshProcess`.

### Bake offline and load fast

```js
const bytes = exportNavMesh(navMesh);   // Uint8Array → save as .bin
const { navMesh } = importNavMesh(bytes);
```

- Tile caches use `exportTileCache` / `importTileCache` together with `createDefaultTileCacheMeshProcess()`.
- To keep the main thread smooth, build in a Web Worker and transfer the exported bytes.
- `getNavMeshPositionsAndIndices(navMesh)` exports the mesh for glTF or other pathfinders (for example three-pathfinding).
- Free WASM objects when you are done: `navMesh.destroy()`, `crowd.destroy()`, `query.destroy()`, `debugDrawer.dispose()`.

The snippets above were verified in Node with recast-navigation 0.44.0 and three 0.169:
- a solo navmesh, a path routed around a wall, and random points;
- a crowd agent reaching its target;
- export and import;
- a tile cache with a box obstacle.

Statuses are numbers; check them with `statusSucceed(status)` and `statusToReadableString(status)`.

The same author also has **navcat**, a pure-JS port of these algorithms with no WASM. Consider it when bundle size or a CSP blocks WASM.

## Native C++: recastnavigation

**Integration:**
- Add the source folders to your build: `Recast` (build), `Detour` (runtime), `DetourCrowd`, `DetourTileCache` and `DebugUtils`.
- Alternatively use CMake or `vcpkg install recast`. The RecastDemo needs SDL2 and premake5.
- Defines: `DT_POLYREF64` (huge worlds), `RC_DISABLE_ASSERTS`, `DT_VIRTUAL_QUERYFILTER` (to subclass filters).

**Build pipeline** (see `Sample_SoloMesh::handleBuild`; tiled builds follow `Sample_TileMesh`):

```cpp
rcConfig cfg{}; cfg.cs=0.3f; cfg.ch=0.2f; cfg.walkableSlopeAngle=45;
cfg.walkableHeight=(int)ceilf(2.0f/cfg.ch); cfg.walkableClimb=(int)floorf(0.9f/cfg.ch);
cfg.walkableRadius=(int)ceilf(0.6f/cfg.cs); cfg.maxEdgeLen=(int)(12/cfg.cs); cfg.maxSimplificationError=1.3f;
cfg.minRegionArea=8*8; cfg.mergeRegionArea=20*20; cfg.maxVertsPerPoly=6;
cfg.detailSampleDist=cfg.cs*6; cfg.detailSampleMaxError=cfg.ch*1;
rcVcopy(cfg.bmin,bmin); rcVcopy(cfg.bmax,bmax); rcCalcGridSize(cfg.bmin,cfg.bmax,cfg.cs,&cfg.width,&cfg.height);
rcContext ctx;
rcHeightfield* hf=rcAllocHeightfield(); rcCreateHeightfield(&ctx,*hf,cfg.width,cfg.height,cfg.bmin,cfg.bmax,cfg.cs,cfg.ch);
std::vector<unsigned char> areas(ntris,0);
rcMarkWalkableTriangles(&ctx,cfg.walkableSlopeAngle,verts,nverts,tris,ntris,areas.data());
rcRasterizeTriangles(&ctx,verts,nverts,tris,areas.data(),ntris,*hf,cfg.walkableClimb);
rcFilterLowHangingWalkableObstacles(&ctx,cfg.walkableClimb,*hf);
rcFilterLedgeSpans(&ctx,cfg.walkableHeight,cfg.walkableClimb,*hf);
rcFilterWalkableLowHeightSpans(&ctx,cfg.walkableHeight,*hf);
rcCompactHeightfield* chf=rcAllocCompactHeightfield(); rcBuildCompactHeightfield(&ctx,cfg.walkableHeight,cfg.walkableClimb,*hf,*chf);
rcErodeWalkableArea(&ctx,cfg.walkableRadius,*chf);
// optional: rcMarkConvexPolyArea(...) for water, roads or other custom areas
rcBuildDistanceField(&ctx,*chf); rcBuildRegions(&ctx,*chf,0,cfg.minRegionArea,cfg.mergeRegionArea); // or Monotone/Layers for speed
rcContourSet* cset=rcAllocContourSet(); rcBuildContours(&ctx,*chf,cfg.maxSimplificationError,cfg.maxEdgeLen,*cset);
rcPolyMesh* pmesh=rcAllocPolyMesh(); rcBuildPolyMesh(&ctx,*cset,cfg.maxVertsPerPoly,*pmesh);
rcPolyMeshDetail* dmesh=rcAllocPolyMeshDetail(); rcBuildPolyMeshDetail(&ctx,*pmesh,*chf,cfg.detailSampleDist,cfg.detailSampleMaxError,*dmesh);
for(int i=0;i<pmesh->npolys;++i) if(pmesh->areas[i]==RC_WALKABLE_AREA) pmesh->flags[i]=1; // flags drive query filters
dtNavMeshCreateParams p{}; /* fill verts/polys/detail from pmesh+dmesh, walkableHeight/Radius/Climb in world units, bmin/bmax, cs, ch, buildBvTree=true */
unsigned char* data; int size; dtCreateNavMeshData(&p,&data,&size);
dtNavMesh* nav=dtAllocNavMesh(); nav->init(data,size,DT_TILE_FREE_DATA);
rcFreeHeightField(hf); rcFreeCompactHeightfield(chf); rcFreeContourSet(cset); // free the polymeshes too after building
```

**Query:**

```cpp
dtNavMeshQuery* q=dtAllocNavMeshQuery(); q->init(nav,2048);
dtQueryFilter filter; filter.setIncludeFlags(0xffff); filter.setExcludeFlags(0);
const float ext[3]={2,4,2}; dtPolyRef sRef,eRef; float sPt[3],ePt[3];
q->findNearestPoly(start,ext,&filter,&sRef,sPt); q->findNearestPoly(end,ext,&filter,&eRef,ePt);
dtPolyRef polys[256]; int n; q->findPath(sRef,eRef,sPt,ePt,&filter,polys,&n,256);
float straight[256*3]; unsigned char fl[256]; dtPolyRef sp[256]; int ns;
q->findStraightPath(sPt,ePt,polys,n,straight,fl,sp,&ns,256);   // corner points to walk
```

**Crowd:**

```cpp
dtCrowd* crowd=dtAllocCrowd(); crowd->init(128,0.6f,nav);
dtCrowdAgentParams ap{}; ap.radius=.4f; ap.height=1.8f; ap.maxAcceleration=8; ap.maxSpeed=3.5f;
ap.collisionQueryRange=ap.radius*12; ap.pathOptimizationRange=ap.radius*30; ap.separationWeight=2;
ap.updateFlags=DT_CROWD_ANTICIPATE_TURNS|DT_CROWD_OPTIMIZE_VIS|DT_CROWD_OPTIMIZE_TOPO|DT_CROWD_OBSTACLE_AVOIDANCE|DT_CROWD_SEPARATION;
int idx=crowd->addAgent(pos,&ap); crowd->requestMoveTarget(idx,eRef,ePt);
crowd->update(dt,nullptr);  // then read crowd->getAgent(idx)->npos / ->vel
```

- Serialise tiles yourself (`dtNavMesh::getTile`, `addTile`/`removeTile`), or use `DetourTileCache` (`dtTileCache`) with `addObstacle`/`addBoxObstacle`/`removeObstacle`/`update`.
- Areas and costs: `dtQueryFilter::setAreaCost(area, cost)`, for example making roads cheap and water expensive.

## Engines

- **Godot 4**: `NavigationServer3D` is built on Recast and exposed as NavigationRegion3D, NavigationMesh and NavigationAgent3D. Use it directly; with Terrain3D use its Bake NavMesh.
- **Unity**: NavMesh is Recast-derived. **Unreal**: the Recast NavMesh is built in.
- **Babylon**: use `babylonjs-recast-navigation-js`. **PlayCanvas**: use `@recast-navigation/playcanvas`.

## Troubleshooting

- `success:false` or an empty mesh:
  - units in metres where cells were expected;
  - `walkableRadius` erodes everything;
  - geometry winding is clockwise;
  - the geometry is scaled but the transform was not applied.
- Agents float or sink: `detailSampleDist` is too large, or `ch` is coarse. Snap the visual Y to `query.findClosestPoint`, or raycast to the ground.
- Agents never move:
  - the target or start is off the mesh: snap with `findClosestPoint` and **check `.success`**; the default `halfExtents` is 1×1×1 m, so pass a larger one;
  - `maxSpeed`/`maxAcceleration` are 0;
  - you render `interpolatedPosition` at exactly the fixed dt (see Crowd).
- Paths cut through thin walls: `cs` is too big relative to the wall thickness.
- Paths hug walls: increase `walkableRadius`.
- Rooftops or tables are walkable: exclude them from the input, mark them `RC_NULL_AREA`, or prune with flood fill (`examples/#example-flood-fill-pruning`).
- Slow builds: use tiled builds plus a worker, raise `cs`, or bake offline and import.
