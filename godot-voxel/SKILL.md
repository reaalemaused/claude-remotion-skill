---
name: godot-voxel
description: Build, script and debug voxel worlds in Godot 4 with Zylann's Voxel Tools (godot_voxel), either as a module or a GDExtension — blocky Minecraft-style worlds or smooth Transvoxel terrain with caves, tunnels and overhangs, digging and building, destructible terrain, infinite or planet-scale streaming with LOD, save/load, foliage instancing and procedural generators (noise, VoxelGeneratorGraph, scripts). Use this skill whenever the user mentions Voxel Tools, godot_voxel, Zylann, VoxelTerrain, VoxelLodTerrain, VoxelTool, VoxelMesherBlocky, VoxelMesherTransvoxel, VoxelGeneratorGraph or VoxelViewer, or asks for digging, caves, tunnels, destructible or infinite terrain in Godot. Also use it to decide whether voxels are needed at all (heightmaps, e.g. Terrain3D, are often better).
---

# Voxel Tools for Godot 4 (godot_voxel)

- Repo: https://github.com/Zylann/godot_voxel
- Docs: https://voxel-tools.readthedocs.io; sources in `doc/source/*.md`, API in `doc/source/api/*.md`.
- Version line: 1.7 (August 2026); master is 1.7.1-dev.
- Demos: https://github.com/Zylann/voxelgame (blocky and smooth) and https://github.com/Zylann/solar_system_demo.

## First decide: do you need voxels?

Prefer a heightmap (such as the `terrain3d` skill) unless the player must **edit** the volume or you need true 3D overhangs and caves generated at runtime.

| Need | Better alternative |
|---|---|
| Static caves, arches or cliffs | Modelled meshes on a heightmap |
| A planet | 6 spherified heightmaps |
| Precise destruction | CSG or pre-fractured meshes |
| Teardown-style micro-voxels | Out of scope: this module is polygon-based |

## Getting it

There are two editions with the same API:

1. **Module.** A custom Godot editor build, "Godot 4.x.x + Voxel Tools 1.x.x", from GitHub Releases (or dev builds from GitHub Actions).
   - It includes FastNoise2 (SIMD).
   - Exports need the **matching custom export templates**; vanilla templates fail to open voxel scenes. Set "Custom Template" in the export preset.
2. **GDExtension.** A release zip with "GDExtension" in the title. Copy `addons/zylann.voxel` into the project. It works with official Godot 4.4.1+.
   - No FastNoise2; a little less tested.
   - Exports with normal templates; the platforms are listed in `addons/zylann.voxel/voxel.gdextension`.

Notes:
- C# Mono builds need extra work (see `getting_the_module.md`).
- GPU features need Forward+ (compute shaders).
- Web export needs threads.

## Core concepts

| Concept | Classes |
|---|---|
| Terrain nodes (inherit `VoxelNode`; properties `generator`, `mesher`, `stream`) | `VoxelTerrain`: grid of blocks, Minecraft-like view distance (`max_view_distance`, default 128), best for blocky. `VoxelLodTerrain`: octree LOD (`lod_count` 4, `lod_distance` 48, `view_distance` 512), huge smooth worlds. |
| What loads where | `VoxelViewer` node (child of the camera or player): `view_distance`, `requires_collisions`, `requires_visuals`. **Without a VoxelViewer nothing loads in game.** |
| Data | `VoxelBuffer` channels: `CHANNEL_TYPE` (blocky model id), `CHANNEL_SDF` (smooth; negative = matter, positive = air; 16-bit default ±500), `CHANNEL_COLOR`, `CHANNEL_INDICES`/`CHANNEL_WEIGHTS` (smooth texturing). Uniform blocks cost almost nothing. |
| Meshers | `VoxelMesherBlocky` + `VoxelBlockyLibrary` (or `VoxelBlockyTypeLibrary` with attributes), `VoxelMesherTransvoxel` (smooth, LOD seams), `VoxelMesherCubes` (coloured cubes). |
| Generators | `VoxelGeneratorFlat`, `Waves`, `Image`, `Noise2D` (heightmap), `Noise` (3D spongy), `VoxelGeneratorGraph` (node graph, fast, CPU or GPU), `VoxelGeneratorScript` (`_generate_block`). |
| Streams (save/load) | `VoxelStreamSQLite` (recommended; also saves instancer data), `VoxelStreamRegionFiles`, `VoxelStreamScript`. |
| Editing | `VoxelTool` from `terrain.get_voxel_tool()`; subclasses `VoxelToolTerrain` and `VoxelToolLodTerrain`. |
| Foliage | `VoxelInstancer` (child of the terrain) + `VoxelInstanceLibrary`; works with LOD and edits. |

Blocks (chunks) are 16³ voxels by default (`mesh_block_size` 16 or 32).

## Recipes (from the official quick start)

**Blocky world:**
1. Add a `VoxelTerrain` node.
2. Material slot 0: `StandardMaterial3D` with `vertex_color_use_as_albedo`.
3. Generator: `VoxelGeneratorNoise2D` with `channel = TYPE` and a noise resource.
4. Mesher: `VoxelMesherBlocky`. Its library holds model 0 = `VoxelBlockyModelEmpty` (air) and model 1 = `VoxelBlockyModelCube`.
5. Add a Camera3D with a child `VoxelViewer`, plus a light and a WorldEnvironment.
6. Terrain menu → Re-generate.

**Smooth terrain with caves and overhangs:**
1. Add a `VoxelLodTerrain` node.
2. Generator: `VoxelGeneratorNoise` (channel SDF) or a `VoxelGeneratorGraph`.
3. Mesher: `VoxelMesherTransvoxel`.
4. Add a VoxelViewer under the camera.
5. Texture with a **triplanar** shader: grass on top and rock on the sides by normal; smooth meshes have no UVs.

For crack-free LOD seams, use the transition snippet from `smooth_terrain.md` in the vertex shader. It reads `CUSTOM0` and `u_transition_mask`.

## Digging and building (VoxelTool)

```gdscript
@onready var terrain: VoxelLodTerrain = $VoxelLodTerrain
var vt: VoxelTool

func _ready():
    vt = terrain.get_voxel_tool()            # cache it: each call creates a new instance
    vt.channel = VoxelBuffer.CHANNEL_SDF     # TYPE for blocky, COLOR for cubes

func dig(p: Vector3, r := 3.0):
    vt.mode = VoxelTool.MODE_REMOVE
    vt.do_sphere(p, r)

func build(p: Vector3, r := 2.0):
    vt.mode = VoxelTool.MODE_ADD
    vt.do_sphere(p, r)

func place_block(cell: Vector3i, id: int):   # blocky
    vt.channel = VoxelBuffer.CHANNEL_TYPE
    vt.mode = VoxelTool.MODE_SET
    vt.value = id                            # used by do_*; set_voxel takes the value directly
    vt.set_voxel(cell, id)
```

Other operations:
- `do_box(begin, end)`, `do_path(points, radii)` (tunnels), `do_mesh(VoxelMeshSDF, xform)`.
- `smooth_sphere`, `grow_sphere`.
- `MODE_TEXTURE_PAINT` with `texture_index` and `texture_opacity`.
- `copy`/`paste` of `VoxelBuffer`s.
- `get_voxel`, `get_voxel_f`, `set_voxel_metadata`.

`VoxelToolLodTerrain` adds:
- `do_sphere_async`, `do_hemisphere`;
- `do_graph(graph, xform, size)`: a custom SDF brush;
- `get_voxel_f_interpolated`;
- `separate_floating_chunks(aabb, parent)`: turns cut-off pieces into falling RigidBodies;
- `run_blocky_random_tick`.

**Limits:**
- Edits only work where blocks are loaded. Check `vt.is_area_editable(AABB)` first.
- With `VoxelLodTerrain`, only LOD0 (full resolution, near viewers) is editable.
- `vt.sdf_scale` / `sdf_strength` tune the smooth-brush falloff.

### Picking what the player looks at

```gdscript
var hit := vt.raycast(cam.global_position, -cam.global_basis.z, 10.0)
if hit:
    var cell: Vector3i = hit.position          # voxel hit
    var before: Vector3i = hit.previous_position # empty cell in front, where blocks are placed
```

The ray works in voxel space; convert with the terrain's transform if the node is moved, rotated or scaled. Blocky raycasts can filter by the models' `collision_mask`.

## Custom generator (script)

```gdscript
@tool
extends VoxelGeneratorScript
const CH := VoxelBuffer.CHANNEL_SDF

func _get_used_channels_mask() -> int: return 1 << CH

func _generate_block(out: VoxelBuffer, origin: Vector3i, lod: int) -> void:
    var s := out.get_size()
    for z in s.z:
        for x in s.x:
            var wx := origin.x + (x << lod); var wz := origin.z + (z << lod)
            var h := 10.0 * (sin(wx * .1) + cos(wz * .1))
            for y in s.y:
                out.set_voxel_f((origin.y + (y << lod)) - h, x, y, z, CH)  # SDF = height above surface
```

- Generators run on **worker threads**: no scene tree access, no shared mutable state without a `Mutex`, and no lazily-baked resources (bake `Curve`s up front).
- Output real gradients for SDF, not 0/1.
- Early-out whole blocks with `out.fill_f(100.0)` (air) or `fill_f(-100.0)` (solid).
- Prefer `VoxelGeneratorGraph` for speed; scripts are slowest in GDScript. Graphs support range analysis, SDF clipping, XZ caching and GPU generation (`use_gpu_generation` on the terrain).

## Saving

```gdscript
func _ready():
    terrain.stream = VoxelStreamSQLite.new()
    terrain.stream.database_path = "user://worlds/world1.sqlite"   # the folder must exist
func save_now():
    var tracker = terrain.save_modified_blocks()   # async; tracker reports completion
```

- Only modified blocks are saved, and only on unload or `save_modified_blocks()`. Saving is **asynchronous**: wait for completion before quitting or switching worlds.
- Don't embed the stream resource in the scene for per-save worlds; create a new stream per session.
- Godot's Stop button kills the process, so pending saves are lost. Quit the game normally when testing saves.
- The editor and the running game can fight over the same locked file: use a different file in the editor, or close the scene before running.

## Collision and physics

- `generate_collisions` (default on) builds trimesh shapes per block alongside the meshes.
  - Slow to rebuild on edit; `collision_lod_count` and `collision_update_delay` tune it.
  - Thin: fast bodies tunnel. Use CCD, raycasts for bullets, or limit speed.
- Blocky games can use `VoxelBoxMover` (an AABB mover like Minecraft, immune to tunnelling) instead of physics:
  `motion = box_mover.get_motion(pos, velocity*delta, AABB(Vector3(-.4,-.9,-.4), Vector3(.8,1.8,.8)), terrain)`.

## Navigation and AI

There is no built-in navmesh for dynamic voxel terrain. Options:
- `VoxelAStarGrid3D` for blocky worlds (1×2 agents, limited range).
- AStar3D waypoints scattered with raycasts.
- Runtime-baked Godot `NavigationMesh` around agents (threaded; expensive).
- Run Recast yourself on the meshed blocks (see the `recast-navigation` skill).

## Performance knobs

- Project Settings → `voxel/threads/count/*` (`minimum`, `margin_below_maximum`, `ratio_over_maximum`) and `voxel/threads/main/time_budget_ms`.
- Fewer draw calls: `mesh_block_size` 32, a shorter view or LOD distance.
- `VoxelLodTerrain.normalmap_enabled` gives distant detail with fewer polygons.
- Check stats with `VoxelEngine.get_stats()`, `terrain.get_statistics()` and the debug-draw flags.
- Bulk edits (`do_box`, `paste`) beat per-voxel loops.

## Multiplayer

The server is authoritative. `VoxelViewer.set_network_peer_id()` and the `VoxelTerrainMultiplayerSynchronizer` stream blocks to clients. See `doc/source/multiplayer.md`.

## Gotchas checklist

- Nothing appears in game → missing `VoxelViewer`, or no light or environment (everything grey).
- Edits do nothing:
  - wrong `vt.channel` for the mesher;
  - area not loaded or not LOD0;
  - `mode` not set.
- Blocky models wrong:
  - model 0 must be air;
  - textures come from an atlas (`atlas_size_in_tiles`, `set_tile(side, pos)`) or per-model materials.
- A crash or hang inside a generator → thread-safety; test with `debug_measure_microseconds_per_voxel`.
- The exported game can't open scenes → module edition without matching custom templates.
