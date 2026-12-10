---
name: terrain3d
description: Build, script and troubleshoot large open-world terrain in Godot 4 with Terrain3D (TokisanGames, GDExtension, MIT) — clipmap terrain you sculpt, texture-paint, hole, mark navigable and populate with instanced grass, rocks and trees. Use this skill whenever the user mentions Terrain3D, Terrain3DData, Terrain3DAssets, Terrain3DInstancer, or wants a big sculptable/paintable landscape, heightmap import (exr, r16), foliage instancing, terrain collision, terrain navmesh baking, height queries for spawning, or procedurally generated terrain in Godot 4 (GDScript or C#). Also use it when Terrain3D shows a white, black or checkered terrain, flickering textures, missing tools, offset collision or crashes on load/export. For browser/Three.js terrain this skill does not apply directly; use its concepts only.
---

# Terrain3D for Godot 4

Terrain3D is a C++ GDExtension for Godot 4 (current line 1.x; the repo's `plugin.cfg` says 1.2.0-dev). It renders terrain with a **geometric clipmap**: one mesh centred on the camera, with LOD rings that geomorph (no popping) and follow the camera. Data lives in **regions** (square tiles of height, control and colour maps) on a world grid.

Repo: https://github.com/TokisanGames/Terrain3D. Docs: https://terrain3d.readthedocs.io (sources are in `doc/docs/*.md` and `doc/api/*.rst`).

## Mental model

| Object | What it is |
|---|---|
| `Terrain3D` (Node3D) | The node. It owns the clipmap mesh, `data`, `material`, `assets`, `collision` and `instancer`. Key properties: `region_size`, `vertex_spacing`, `mesh_lods`, `mesh_size`, `collision_mode`, `data_directory`, `debug_level`, `free_editor_textures`. |
| `Terrain3DData` (`terrain.data`) | All regions plus queries: `get_height`, `get_normal`, `get_texture_id`, `set_height`, `set_control_*`, `import_images`, `export_image`, `add_region_blank`, `update_maps`, `save_directory`/`load_directory`. |
| `Terrain3DRegion` | One tile: `height_map` (FORMAT_RF), `control_map` (FORMAT_RF, bit-packed), `color_map` (RGBA; alpha = roughness/wetness), and instancer data. Saved as `terrain3d_XX_YY.res` in the Data Directory. |
| `Terrain3DAssets` (`terrain.assets`) | Texture list (`Terrain3DTextureAsset`, up to 32) and mesh list (`Terrain3DMeshAsset`) for the instancer. |
| `Terrain3DMaterial` (`terrain.material`) | The shader and its parameters: auto-shader (slope-based blending), world background, overrides. |
| `Terrain3DInstancer` | Foliage and rocks via MultiMesh in 32 m cells. Instances have **no collision**. |
| `Terrain3DCollision` | Collision built from the heightmap (HeightMapShape3D). |

**Regions:** `region_size` is 64, 128, 256 (default), 512, 1024 or 2048 vertices. A region's grid location is `floor(world_pos / (region_size * vertex_spacing))`. Up to 32×32 regions, centred on the origin. With `vertex_spacing` = 1, the default 256 × 32 gives a world about 8 km on a side, and more with larger regions or spacing.

## Install (always a binary release)

1. Use **one** of these routes:
   - Godot AssetLib: search for "Terrain3D" by TokisanGames.
   - Download a **release zip** from GitHub Releases and copy `addons/terrain_3d` into `res://addons/terrain_3d`.

   Do NOT use the repo source code: it lacks the compiled libraries.
2. Restart Godot. The first launch after install may crash or show blank buttons, so restart twice.
3. Project Settings → Plugins → enable Terrain3D. Restart again.
4. Add a `Terrain3D` node and set **Data Directory** (for example `res://terrain_data`). Unsaved data is lost otherwise.
5. Click the Terrain3D node in the scene panel to show the tools and the asset dock.

The library version must match the Godot version exactly. Export games with **both** the debug and release libraries next to the executable.

Run Godot's **console** build (`Godot_v4.x_console.exe`, or from a terminal) and set `terrain.debug_level = Terrain3D.DEBUG`, or launch with `--terrain3d-debug=DEBUG` (ERROR, INFO, DEBUG or EXTREME). Most problems are explained there and not in the Output panel.

## Creating terrain from code (GDScript)

This follows the official `CodeGenerated.gd` demo:

```gdscript
var terrain := Terrain3D.new()
terrain.name = "Terrain3D"
terrain.free_editor_textures = false          # keep textures if reloading scenes from code
add_child(terrain, true)
terrain.owner = get_tree().current_scene       # only if you want it saved in the scene

terrain.material.world_background = Terrain3DMaterial.NONE
terrain.material.auto_shader_enabled = true
terrain.material.set_shader_param("auto_slope", 10)
terrain.material.set_shader_param("blend_sharpness", .975)
terrain.assets.set_texture_asset(0, grass_tex_asset)   # Terrain3DTextureAsset
terrain.assets.set_texture_asset(1, rock_tex_asset)
terrain.assets.set_mesh_asset(0, grass_mesh_asset)     # Terrain3DMeshAsset

# Heightmap from noise: a 32-bit float image, then import with an offset and scale
var noise := FastNoiseLite.new(); noise.frequency = 0.0005
var img := Image.create_empty(2048, 2048, false, Image.FORMAT_RF)
for x in img.get_width():
    for y in img.get_height():
        img.set_pixel(x, y, Color(noise.get_noise_2d(x, y), 0, 0, 1))
terrain.region_size = Terrain3D.SIZE_1024
# import_images([height, control, color], global_position, offset, scale)
terrain.data.import_images([img, null, null], Vector3(-1024, 0, -1024), 0.0, 150.0)
```

A texture asset needs albedo and normal textures; set `uv_scale` (for example 0.02) and optionally `detiling`. Use `Terrain3DTextureAsset.new()`, then `.name`, `.albedo_texture`, `.normal_texture`.

### Editing heights and paint at runtime

```gdscript
var d := terrain.data
d.set_height(Vector3(x, 0, z), 12.5)          # world-space; the region must exist
d.set_control_base_id(pos, 1)                 # texture slot 0..31
d.set_control_hole(pos, true)                 # cut a hole (caves, tunnels into voxel areas)
d.update_maps(Terrain3DRegion.TYPE_MAX)       # push the changes to the GPU after a batch
```

Call `add_region_blank(Vector2i(rx, rz))` (or `add_region_blankp(world_pos)`) before writing outside the existing regions.

## Queries for gameplay (spawning, AI, placing props)

```gdscript
var h: float = terrain.data.get_height(pos)      # NAN in holes or outside regions → check is_nan(h)
var n: Vector3 = terrain.data.get_normal(pos)
var tex: Vector3 = terrain.data.get_texture_id(pos)  # x=base id, y=overlay id, z=blend; for footstep sounds
var hit: Vector3 = terrain.get_intersection(cam_pos, dir)  # mouse picking: CPU raymarch up to 4 km; pass true for gpu_mode
```

- Use the physics engine's raycasts against terrain collision for gameplay hits.
- `get_intersection` works without collision. gpu_mode is faster at long range, but needs a camera and reads back from the GPU.
- For many lookups (thousands), read `terrain.data.get_region(loc).get_height_map()` once and sample the `Image` directly.

## Collision

`terrain.collision.mode` (enum `Terrain3DCollision.*`):

| Mode | Behaviour |
|---|---|
| `DYNAMIC_GAME` (default) | Builds collision only around `collision_target` (the camera, or a node you set such as the player), and only in game. |
| `DYNAMIC_EDITOR` | Dynamic collision in the editor too. |
| `FULL_GAME` / `FULL_EDITOR` | Generates all of it. Slow startup on big maps. |
| `DISABLED` | No collision. |

Tunables: `collision_radius`, `collision_shape_size`, `collision_layer`, `collision_mask`, `physics_material`.

**Gotchas:**
- With multiple cameras or viewports, call `terrain.set_camera(cam)`; otherwise collision is offset and low LODs show near the camera.
- Physics bodies far from the target have no ground under them. Either set `collision_target` to the player or use FULL modes.

## Textures (most common failure)

- Pack every texture set as:
  - **albedo RGB + height A**;
  - **normal RGB (OpenGL, Y+) + roughness A**.

  Use Terrain3D menu → **Pack Textures...** to do it.
- Every texture in the list must share the **same size and the same format**. Import PNG as *VRAM Compressed*, with mipmaps and *High Quality* (BPTC) on desktop.
- White terrain after adding a texture means a size or format mismatch (the console says which).
- Checkered terrain:
  - at startup: no texture has been painted yet;
  - when loading scenes from code: `free_editor_textures` released them, so set it false or reload `terrain.assets`.
- Black terrain: try the default shader. On mobile or the Compatibility renderer, texture arrays or formats may be unsupported; try VRAM Uncompressed or smaller textures.

## Foliage and instancer

```gdscript
var xforms: Array[Transform3D] = []
for p in points:
    p.y = terrain.data.get_height(p)
    xforms.append(Transform3D(Basis().rotated(Vector3.UP, randf()*TAU).scaled(Vector3.ONE*randf_range(.8,1.2)), p))
terrain.instancer.add_transforms(mesh_id, xforms)       # optional colors, update=true
```

- Other instancer calls: `add_instances(global_pos, params)` (brush-style), `clear_by_mesh`, `clear_by_location`, `update_transforms`.
- Mesh assets set LODs, visibility range, shadow casting, height offset and density.
- Instances have no collision. Place collidable trees and rocks as normal scenes, or add StaticBody3D nodes yourself at the same transforms.

## Navigation

1. Paint navigable areas with the **Navigable** tool. All terrain is un-navigable by default.
2. Terrain3D menu → **Set up Navigation**, which creates a `NavigationRegion3D` with a `NavigationMesh` and parents the terrain to it.
3. Bake with Terrain3D menu → **Bake NavMesh**. The stock NavigationRegion3D bake button does not include Terrain3D.

For runtime baking around the player, see the demo's `RuntimeNavigationBaker.gd`, which uses `terrain.generate_nav_mesh_source_geometry(aabb)`. Agents are ordinary Godot `NavigationAgent3D` nodes.

## Heightmap import and export

- Height: `exr` (real heights, 16/32-bit float RGB) or `r16` (0–65535, normalised; keep min/max yourself). Never use 8-bit PNG, which terraces.
- Import tool: open `addons/terrain_3d/tools/importer.tscn`, select Importer, set the files, position, offset and scale, click Run, then save to the data directory. Code: `import_images([...])`; `export_image(map_type)`.
- Colour map: png/webp; alpha is a roughness (wetness) modifier.
- Export a mesh to glTF with `terrain.bake_mesh(lod, filter)`.

## Other useful features

- Auto-shader: slope-based texture blending (`auto_slope`, `auto_base_texture`, `auto_overlay_texture`).
- Displacement and tessellation (`tessellation_level`, `displacement_scale`).
- World background (NONE, FLAT or NOISE) for infinite-looking distance.
- An ocean mesh option (`ocean_enabled` and friends in newer builds).
- Double precision builds; occlusion culling (`bake_mesh` → OccluderInstance3D).
- `cull_margin` stops segments disappearing when shader backgrounds go above or below sculpted AABBs.
- Z-fighting with water at distance: raise `Camera3D.near` to about 0.25.
- Flickering with TAA, FSR or motion blur: use Godot 4.5+ and Terrain3D 1.0.2+ / 1.1+.

## C# and other languages

- The classes are visible through ClassDB.
- C# has generated wrappers (namespace `TokisanGames`; see `addons/terrain_3d/csharp` and `doc/docs/generating_csharp_bindings.md`).
- Without wrappers: `var terrain = GetNode("Terrain3D"); var data = terrain.Get("data").AsGodotObject(); data.Call("get_height", pos)`.

## Checklist before saying "it works"

- The console shows no Terrain3D errors and the library matches the Godot version.
- The data directory is set and the region `.res` files are on disk.
- Collision exists where the player is (`Debug → Visible Collision Shapes`).
- `get_height` checks for NAN.
- Texture sizes and formats match.
- Run the exported build in debug with the console before release.
