"""
import_moto_anims.py — Unreal Editor Python (UE 5.3 / 5.4 / 5.5). Imports the six Blender clips onto the UE5
Mannequin skeleton and finishes every asset setting the MotoKit pipeline needs:

  * FBX import at 60 fps (custom sample rate), animation only, onto SKELETON_PATH
  * HandIK_Alpha / FootIK_Alpha / PelvisLock_Alpha float curves written from moto_curves.json
  * Anim_Moto_StandOnBike_Rise, Anim_Moto_GetUp_FaceDown, Anim_Moto_GetUp_FaceUp : root motion ON (root lock = ref pose)
  * Anim_Moto_Reaction_HeadGrab_Additive : Local Space additive, base pose = its own frame 0
  * 16-bit compression: ABC_Moto_16bit (Bitwise codec, rotation Fixed48NoW = 3 x 16 bit, translation
    IntervalFixed32NoW, scale Identity) assigned to all six sequences
  * montages: AM_Moto_StandOnBike_Rise (slot DefaultGroup.FullBody, Motion Warping window "BikeTop", Skew Warp,
    translation incl. Z), AM_Moto_Reaction_HeadGrab (slot DefaultGroup.UpperBody),
    AM_Moto_GetUp_FaceDown and AM_Moto_GetUp_FaceUp (slot DefaultGroup.FullBody, root motion)

RUN
  1. Edit ▸ Plugins: enable "Python Editor Script Plugin" (+ "Motion Warping", "Control Rig"), restart.
  2. Output Log ▸ "Python" console:
        py "C:/path/ue5-moto-crash-kit/ue5/Python/import_moto_anims.py" --src "C:/path/moto_fbx"
     optional: --skeleton /Game/Characters/Mannequins/Meshes/SK_Mannequin   --dest /Game/Moto/Animations
  3. Read the [moto] lines in the Output Log. Anything printed as MANUAL is a one-click fallback described in
     docs/02_UE5_Setup.md (only happens when an engine version does not expose that property to Python).

Before running: in the Skeleton editor open Window ▸ Anim Slot Manager and add the slots "FullBody" and
"UpperBody" to DefaultGroup (the AnimGraph Slot nodes and the montages use these names).
"""
import json
import os
import sys

import unreal

FPS = 60
CLIPS = [
    'Anim_Moto_Ride_Lean_Blend',
    'Anim_Moto_LowSpeedTip_To_Crouch',
    'Anim_Moto_StandOnBike_Rise',
    'Anim_Moto_Reaction_HeadGrab_Additive',
    'Anim_Moto_GetUp_FaceDown',
    'Anim_Moto_GetUp_FaceUp',
]
RISE = 'Anim_Moto_StandOnBike_Rise'
REACTION = 'Anim_Moto_Reaction_HeadGrab_Additive'
GETUPS = {'Anim_Moto_GetUp_FaceDown': 'AM_Moto_GetUp_FaceDown', 'Anim_Moto_GetUp_FaceUp': 'AM_Moto_GetUp_FaceUp'}
ROOT_MOTION = (RISE,) + tuple(GETUPS)
RISE_WARP_START_S = 0.0          # warp window covers the whole climb: root motion runs frames 0..100
RISE_WARP_END_S = 100.0 / FPS
WARP_TARGET = 'BikeTop'

ASSET_TOOLS = unreal.AssetToolsHelpers.get_asset_tools()
EAL = unreal.EditorAssetLibrary


def log(msg):
    unreal.log('[moto] ' + msg)


def warn(msg):
    unreal.log_warning('[moto] MANUAL: ' + msg)


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


# ---------------------------------------------------------------------------------------------------------------------
# import
# ---------------------------------------------------------------------------------------------------------------------
def import_clip(fbx_path, dest, skeleton):
    ui = unreal.FbxImportUI()
    ui.set_editor_property('import_mesh', False)
    ui.set_editor_property('import_as_skeletal', True)
    ui.set_editor_property('import_animations', True)
    ui.set_editor_property('import_materials', False)
    ui.set_editor_property('import_textures', False)
    ui.set_editor_property('skeleton', skeleton)
    ui.set_editor_property('mesh_type_to_import', unreal.FBXImportType.FBXIT_ANIMATION)
    ad = ui.get_editor_property('anim_sequence_import_data')
    ad.set_editor_property('animation_length', unreal.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME)
    ad.set_editor_property('import_custom_attribute', True)
    ad.set_editor_property('remove_redundant_keys', False)
    ad.set_editor_property('delete_existing_morph_target_curves', False)
    try:
        ad.set_editor_property('use_default_sample_rate', False)
        ad.set_editor_property('custom_sample_rate', FPS)
    except Exception as e:  # property names differ on very old versions
        warn('set the FBX import "Custom Sample Rate" to 60 by hand (%s)' % e)

    task = unreal.AssetImportTask()
    task.set_editor_property('filename', fbx_path)
    task.set_editor_property('destination_path', dest)
    task.set_editor_property('automated', True)
    task.set_editor_property('replace_existing', True)
    task.set_editor_property('save', False)
    task.set_editor_property('options', ui)
    ASSET_TOOLS.import_asset_tasks([task])

    name = os.path.splitext(os.path.basename(fbx_path))[0]
    seq = EAL.load_asset('%s/%s' % (dest, name))
    if not isinstance(seq, unreal.AnimSequence):
        # FBX importers sometimes append the take name; find whatever sequence was created
        for p in task.get_editor_property('imported_object_paths') or []:
            obj = EAL.load_asset(p)
            if isinstance(obj, unreal.AnimSequence):
                if obj.get_name() != name:
                    EAL.rename_asset(p, '%s/%s' % (dest, name))
                    obj = EAL.load_asset('%s/%s' % (dest, name))
                seq = obj
                break
    if not isinstance(seq, unreal.AnimSequence):
        raise RuntimeError('import of %s produced no AnimSequence' % fbx_path)
    log('imported %s (%.3f s)' % (name, seq.get_play_length()))
    return seq


# ---------------------------------------------------------------------------------------------------------------------
# curves
# ---------------------------------------------------------------------------------------------------------------------
def write_curves(seq, curves):
    lib = unreal.AnimationLibrary
    for cname, keys in curves.items():
        if lib.does_curve_exist(seq, cname, unreal.RawCurveTrackTypes.RCT_FLOAT):
            lib.remove_curve(seq, cname, False)
        lib.add_curve(seq, cname, unreal.RawCurveTrackTypes.RCT_FLOAT, False)
        times = [float(k[0]) for k in keys]
        values = [float(k[1]) for k in keys]
        lib.add_float_curve_keys(seq, cname, times, values)
    log('%s: curves %s' % (seq.get_name(), ', '.join(sorted(curves))))


# ---------------------------------------------------------------------------------------------------------------------
# compression (16-bit)
# ---------------------------------------------------------------------------------------------------------------------
def make_compression(dest):
    path = dest + '/ABC_Moto_16bit'
    settings = EAL.load_asset(path) if EAL.does_asset_exist(path) else None
    if settings is None:
        settings = ASSET_TOOLS.create_asset('ABC_Moto_16bit', dest, unreal.AnimBoneCompressionSettings,
                                            unreal.AnimBoneCompressionSettingsFactory())
    try:
        codec = unreal.new_object(unreal.AnimCompress_BitwiseCompressOnly, outer=settings)
        codec.set_editor_property('rotation_compression_format', unreal.AnimationCompressionFormat.ACF_FIXED48_NO_W)
        codec.set_editor_property('translation_compression_format', unreal.AnimationCompressionFormat.ACF_INTERVAL_FIXED32_NO_W)
        codec.set_editor_property('scale_compression_format', unreal.AnimationCompressionFormat.ACF_IDENTITY)
        settings.set_editor_property('codecs', [codec])
        log('ABC_Moto_16bit: Bitwise, rotation Fixed48NoW (16-bit/component), translation IntervalFixed32NoW')
    except Exception as e:
        warn('open %s, Codecs ▸ + "Compress each track independently" (Bitwise): Rotation = ACF_Fixed48NoW, '
             'Translation = ACF_IntervalFixed32NoW, Scale = ACF_Identity (%s)' % (path, e))
    EAL.save_loaded_asset(settings)
    return settings


# ---------------------------------------------------------------------------------------------------------------------
# montages
# ---------------------------------------------------------------------------------------------------------------------
def make_montage(seq, dest, name, slot, blend_in, blend_out):
    path = '%s/%s' % (dest, name)
    if EAL.does_asset_exist(path):
        EAL.delete_asset(path)
    factory = unreal.AnimMontageFactory()
    factory.set_editor_property('source_animation', seq)
    montage = ASSET_TOOLS.create_asset(name, dest, unreal.AnimMontage, factory)
    try:
        tracks = montage.get_editor_property('slot_anim_tracks')
        tracks[0].set_editor_property('slot_name', slot)
        montage.set_editor_property('slot_anim_tracks', tracks)
    except Exception as e:
        warn('%s: set the montage slot to DefaultGroup.%s (%s)' % (name, slot, e))
    for prop, t in (('blend_in', blend_in), ('blend_out', blend_out)):
        try:
            b = montage.get_editor_property(prop)
            b.set_editor_property('blend_time', t)
            montage.set_editor_property(prop, b)
        except Exception as e:
            warn('%s: set %s time to %.2f (%s)' % (name, prop, t, e))
    log('montage %s (slot %s, blend in %.2f / out %.2f)' % (name, slot, blend_in, blend_out))
    return montage


def add_warp_window(montage):
    lib = unreal.AnimationLibrary
    try:
        lib.add_animation_notify_track(montage, 'MotionWarping')
    except Exception:
        pass  # track already exists
    try:
        state = lib.add_animation_notify_state_event(montage, 'MotionWarping', RISE_WARP_START_S,
                                                     RISE_WARP_END_S - RISE_WARP_START_S,
                                                     unreal.AnimNotifyState_MotionWarping)
        mod = unreal.new_object(unreal.RootMotionModifier_SkewWarp, outer=state)
        mod.set_editor_property('warp_target_name', WARP_TARGET)
        mod.set_editor_property('warp_translation', True)
        mod.set_editor_property('ignore_z_axis', False)      # the climb is mostly vertical: warp Z too
        mod.set_editor_property('warp_rotation', False)      # yaw stays the rider's
        state.set_editor_property('root_motion_modifier', mod)
        log('%s: Motion Warping window %.2f-%.2f s, Skew Warp -> "%s" (Z included)' % (montage.get_name(), RISE_WARP_START_S, RISE_WARP_END_S, WARP_TARGET))
    except Exception as e:
        warn('%s: add a "Motion Warping" notify state from 0.00 s to %.2f s; Root Motion Modifier = Skew Warp, '
             'Warp Target Name = %s, Ignore Z Axis = OFF, Warp Rotation = OFF (%s)'
             % (montage.get_name(), RISE_WARP_END_S, WARP_TARGET, e))


# ---------------------------------------------------------------------------------------------------------------------
def main():
    src = arg('--src', '')
    dest = arg('--dest', '/Game/Moto/Animations')
    skeleton_path = arg('--skeleton', '/Game/Characters/Mannequins/Meshes/SK_Mannequin')
    if not src or not os.path.isdir(src):
        raise RuntimeError('pass --src <folder with the six FBX files and moto_curves.json>')
    skeleton = EAL.load_asset(skeleton_path)
    if not isinstance(skeleton, unreal.Skeleton):
        raise RuntimeError('no Skeleton at %s (pass --skeleton)' % skeleton_path)
    with open(os.path.join(src, 'moto_curves.json')) as f:
        curves = json.load(f)
    if not EAL.does_directory_exist(dest):
        EAL.make_directory(dest)

    compression = make_compression(dest)
    seqs = {}
    for name in CLIPS:
        fbx = os.path.join(src, name + '.fbx')
        if not os.path.isfile(fbx):
            raise RuntimeError('missing ' + fbx)
        seq = import_clip(fbx, dest, skeleton)
        write_curves(seq, curves[name])
        seq.set_editor_property('enable_root_motion', name in ROOT_MOTION)
        if name in ROOT_MOTION:
            seq.set_editor_property('root_motion_root_lock', unreal.RootMotionRootLock.REF_POSE)
            seq.set_editor_property('force_root_lock', False)
        if name == REACTION:
            seq.set_editor_property('additive_anim_type', unreal.AdditiveAnimationType.AAT_LOCAL_SPACE_BASE)
            seq.set_editor_property('ref_pose_type', unreal.AdditiveBasePoseType.ABPT_LOCAL_ANIM_FRAME)
            seq.set_editor_property('ref_frame_index', 0)
            log('%s: additive Local Space, base = own frame 0' % name)
        seq.set_editor_property('bone_compression_settings', compression)
        EAL.save_loaded_asset(seq)
        seqs[name] = seq

    rise_m = make_montage(seqs[RISE], dest, 'AM_Moto_StandOnBike_Rise', 'FullBody', 0.15, 0.20)
    add_warp_window(rise_m)
    EAL.save_loaded_asset(rise_m)
    react_m = make_montage(seqs[REACTION], dest, 'AM_Moto_Reaction_HeadGrab', 'UpperBody', 0.20, 0.25)
    EAL.save_loaded_asset(react_m)
    for seq_name, montage_name in GETUPS.items():
        # blend in short (the ragdoll pose snapshot already covers the hand-off), blend out long into locomotion
        getup_m = make_montage(seqs[seq_name], dest, montage_name, 'FullBody', 0.10, 0.25)
        EAL.save_loaded_asset(getup_m)
    log('done: %d sequences + %d montages in %s' % (len(seqs), 2 + len(GETUPS), dest))


main()
