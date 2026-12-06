import bpy
bpy.ops.wm.open_mainfile(filepath='../out/solara_character.blend')
with bpy.context.temp_override(scene=bpy.context.scene):
    bpy.ops.ptcache.free_bake_all()
for ob in bpy.data.objects:
    for m in ob.modifiers:
        if m.type == 'CLOTH': m.point_cache.use_disk_cache = False
for c in list(bpy.data.collections):
    if not c.objects and not c.children: bpy.data.collections.remove(c)
bpy.context.scene.frame_set(1)
bpy.ops.wm.save_as_mainfile(filepath='../out/SolaraCharacter.blend', compress=True, copy=True)
