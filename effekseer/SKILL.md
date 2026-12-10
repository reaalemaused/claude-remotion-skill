---
name: effekseer
description: Add particle and visual effects — explosions, magic spells, sword trails, hit sparks, lasers, auras, portals, muzzle flashes — authored in the Effekseer editor and played at runtime, especially in the browser with EffekseerForWebGL (Three.js or raw WebGL), plus the native runtimes for Unity, Unreal, Godot and C++. Use this skill whenever the user mentions Effekseer, .efkefc / .efk / .efkpkg files, EffekseerForWebGL or EffekseerForWeb, or wants game-quality VFX in a Three.js scene. Also use it when Effekseer effects don't show, appear in the wrong place, break Three.js rendering (black screen, missing objects), play at the wrong speed, fail to load textures, or need to work with EffectComposer post-processing.
---

# Effekseer VFX

Effekseer is a free, MIT-licensed particle-effect toolchain:

- **Effekseer editor** (Windows / macOS / Linux): build effects visually from node trees of sprites, ribbons, tracks, rings, models and curves, with textures, sounds, distortion and custom node-based materials. It saves `.efkefc`. It can also export `.efkpkg` (an effect plus all its resources in one zip) and, in old versions, `.efk`.
- **Runtimes**: C++ (DirectX, OpenGL, Vulkan, Metal), Unity, Unreal, Godot (EffekseerForGodot), Cocos and others. The web runtime is **EffekseerForWebGL**.

Links:
- https://effekseer.github.io
- Main repo: https://github.com/effekseer/Effekseer
- Web: https://github.com/effekseer/EffekseerForWebGL. The newer WebGPU/WebGL runtime is EffekseerForWeb (https://github.com/effekseer/EffekseerForWeb); check it for new projects.

Only use effects you have rights to. Make them in the editor, use the bundled samples, or use packs whose licence allows it. Don't rip effects from games.

## EffekseerForWebGL: files

- Download a release zip from the README (latest listed is 1.80.8, at `github.com/effekseer/Effekseer/releases/download/1808/EffekseerForWebGL1.80.8.zip`). It contains:
  - `effekseer.min.js` + `effekseer.wasm` (WASM build, preferred);
  - `effekseer_asmjs.js` (asm.js fallback, larger, no `.wasm`);
  - `effekseer.d.ts` (typings).
- It is a classic script that defines the global `effekseer`, not an ES module. Load it with `<script src>` before your module code. From an ES module you can also `fetch` it and inject a script tag.
- Serve the `.wasm` and the effect resources (textures, models, sounds, materials) **from paths relative to the effect file**, exactly as the editor saved them. Or ship an `.efkpkg` so everything is in one file.

## Three.js integration (core loop)

```js
// after <script src="effekseer.min.js">
await new Promise((ok, fail) => effekseer.initRuntime('effekseer.wasm', ok, fail)); // WASM only; skip for asm.js

const renderer = new THREE.WebGLRenderer({ antialias: true });
const ctx = effekseer.createContext();
ctx.init(renderer.getContext());                   // optional 2nd arg: { instanceMaxCount: 4000, squareMaxCount: 10000, enablePremultipliedAlpha, enableTimerQuery, ... }
ctx.setRestorationOfStatesFlag(false);             // fast mode: we reset three's state ourselves

const effects = {};
function load(name, url, scale = 1) {
  return new Promise((ok, fail) => {
    effects[name] = ctx.loadEffect(url, scale, () => ok(effects[name]), (msg, path) => fail(new Error(msg + ' ' + path)));
  });
}
await load('boom', 'fx/Explosion.efkefc', 1.0);    // scale = editor units → your world units

const clock = new THREE.Clock();
renderer.setAnimationLoop(() => {
  const dt = Math.min(clock.getDelta(), 0.1);
  ctx.update(dt * 60.0);                           // update() takes FRAMES at 60 fps, not seconds
  renderer.render(scene, camera);
  ctx.setProjectionMatrix(camera.projectionMatrix.elements);
  ctx.setCameraMatrix(camera.matrixWorldInverse.elements);   // after render: matrices are current
  ctx.draw();
  renderer.resetState();                           // REQUIRED in fast mode, or three draws garbage next frame
});
```

### Playing and controlling effects

```js
const h = ctx.play(effects.boom, x, y, z);  // returns EffekseerHandle
h.setRotation(rx, ry, rz);                  // radians
h.setScale(s, s, s);
h.setMatrix(obj.matrixWorld.elements);      // attach to a moving object: call every frame
h.setTargetLocation(tx, ty, tz);            // homing or laser target (when the effect uses "target")
h.setSpeed(1.5); h.setPaused(true); h.setShown(false); h.setAllColor(255, 120, 120, 255);
h.setDynamicInput(0, power);                // dynamic parameters defined in the editor
h.sendTrigger(0);                           // editor-defined triggers (e.g. "end loop")
h.stopRoot();                               // let looping effects finish emitting and fade out
h.stop();                                   // kill immediately
if (!h.exists) { /* finished → drop the reference */ }
```

Context-wide calls:
- `ctx.stopAll()`, `ctx.releaseEffect(effect)`, `effekseer.releaseContext(ctx)`.
- Stats: `ctx.getRestInstancesCount()`, `getUpdateTime()`, `getDrawTime()`.
- Other camera setters: `setProjectionPerspective(fov, aspect, near, far)`, `setCameraLookAt(...)`.

### Game patterns

- **Pool by effect, not by handle.** Load each effect once and call `play()` per event. Drop handles when `exists` is false.
- **Attach to bones and weapons:** each frame, `h.setMatrix(bone.matrixWorld.elements)`. For sword trails, use a ribbon or track effect attached the same way.
- **Hit sparks and impacts:** play at the contact point; orient with `setRotation` from the surface normal.
- **Muzzle flash:** set the matrix from the gun barrel; keep it short-lived.
- **Pause the game:** stop calling `update()`, or pass 0. `draw()` still renders the frozen state.
- **Time scale:** `ctx.update(dt * 60 * timeScale)` for every effect, or `h.setSpeed()` for one.

Verified in headless Chromium with EffekseerForWebGL 1.80.8 and three r160, using this exact loop:
- `Laser02.efk` rendered;
- `h.exists` went false when the effect ended;
- a three.js mesh drew correctly;
- with `resetState()` removed, the three mesh disappeared even before any effect played.

## Loading variants

- `loadEffect(url, scale, onload, onerror, redirect)`. `redirect(path)` rewrites resource URLs, for example to a CDN or a hashed asset path.
- `loadEffectPackage(urlOrArrayBuffer, Zlib.Unzip, scale, onload, onerror)` loads `.efkpkg`. It needs an Unzip class with `new Unzip(uint8).decompress(name)`, such as zlib.js's `Zlib.Unzip` (`unzip.min.js`).
- `ctx.setResourceLoader((path, onload, onerror) => {...})` plugs in a custom fetcher (IndexedDB, blob URLs, single-file builds).
- `effekseer.setImageCrossOrigin('anonymous')` is needed when textures come from another origin. The default is none.
- `effekseer.setSetLogEnabled(true)` turns on logs. The typo is in the real API.

## Post-processing (EffectComposer)

Draw Effekseer inside a custom pass so bloom and other passes apply to it (pattern from `tests/post_processing_threejs.html`):

```js
class EffekseerPass extends Pass {
  constructor(camera, ctx) { super(); this.camera = camera; this.ctx = ctx; this.needsSwap = false; }
  render(renderer, writeBuffer, readBuffer) {
    renderer.setRenderTarget(this.renderToScreen ? null : readBuffer);
    this.ctx.setProjectionMatrix(this.camera.projectionMatrix.elements);
    this.ctx.setCameraMatrix(this.camera.matrixWorldInverse.elements);
    this.ctx.draw();
    renderer.resetState();
  }
}
composer.addPass(new RenderPass(scene, camera));
composer.addPass(new EffekseerPass(camera, ctx));   // then UnrealBloomPass, OutputPass...
```

- Distortion (heat haze) effects sample the background. Call `ctx.captureBackground(x, y, w, h)` after the scene draws, and `resetBackground()` when it is not needed.
- With a premultiplied-alpha canvas or composer, `init(gl, { enablePremultipliedAlpha: true })`.

## Depth and sorting

- Effekseer draws after the scene with depth testing against the current depth buffer, so walls occlude it. It does **not** write into three's transparent sort.
- Draw three's own transparent objects (water, glass) before Effekseer and accept the result, or split rendering.
- Soft particles and depth fades need the depth buffer of the target Effekseer draws into. Draw into the same render target the scene used.

## Performance

- Budget instances: `getRestInstancesCount()` (the default pool is `instanceMaxCount` 4000 and `squareMaxCount` 10000, set in `init` settings). Long-lived high-emission effects are the usual culprit.
- Mobile: prefer the WASM build, small textures, fewer distortion effects, and `setRestorationOfStatesFlag(false)` + `resetState()`.
- Measure GPU cost with `init(gl, { enableTimerQuery: true, onTimerQueryReport: ns => ..., timerQueryReportIntervalCount: 60 })`.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Nothing visible | `update()` not called, or called with seconds instead of frames; matrices set before `render()` on the first frame; effect far too small or big (the `scale` argument); camera far plane; play called before onload |
| Three.js objects vanish, flicker or turn black after the first effect | Missing `renderer.resetState()` after `draw()` in fast mode. Or set `setRestorationOfStatesFlag(true)`. Old three versions have a resetState bug, so use a recent one. |
| Textures pink, white or missing | Resource paths are relative to the effect file; check the 404s in the network tab; cross-origin needs `setImageCrossOrigin`; or use `.efkpkg` |
| `initRuntime` never calls back | The `.wasm` URL is wrong or served with the wrong MIME type (`application/wasm`), or a CSP blocks wasm. Use the asm.js build. |
| Effect plays at the wrong speed | Pass `dt*60` (frames). The editor timeline is in 60 fps frames. |
| Old `.efk` won't load in new runtimes, or new `.efkefc` won't load in old ones | Match the runtime version to the editor version; re-save in the editor. |

## Native runtimes, briefly (check each plugin's docs for exact names)

- **Unity**: Effekseer package (`EffekseerEmitter` component; `EffekseerSystem.PlayEffect(asset, pos)`).
- **Unreal**: Effekseer plugin (an `EffekseerEmitter` component; spawn via Blueprint).
- **Godot 4**: EffekseerForGodot add-on (`EffekseerEmitter3D` node; `play()`, `stop()`, `set_dynamic_input()`).
- **C++**: `Effekseer::Manager` + a renderer backend (`EffekseerRendererGL/DX11/DX12/Vulkan/Metal`). Per frame:
  1. `manager->Update(deltaFrames)`;
  2. set the projection and camera matrices on the renderer;
  3. `renderer->BeginRendering()`, `manager->Draw()`, `renderer->EndRendering()`.

  Load with `Effekseer::Effect::Create(manager, u"path.efkefc")`; play with `manager->Play(effect, pos)` (returns a handle).
