# Device adoption: Qt owns the device, bgfx adopts it

**Status (2026-09-08): design agreed, not started.** This is the macOS-side
implementation plan for the route the two renderer sessions settled on. The
shared cross-platform design is `docs/RenderEngine.md` section 7.10, written on
the Linux box; this file is the part that only matters here, plus the staging.

## 1. Why this route

The bgfx renderer draws a frame; something has to put it on screen next to
everything Qt draws. Three routes were weighed.

- **Aliasing / GL interop.** bgfx renders into a texture the Qt GL context can
  sample. Viable on Linux and Windows. **Dead on macOS**: Apple's compatibility
  profile caps at GL 2.1, `prepare()` refuses anything below 3.1
  (`BGFXRendererP.h`, the version test above the platform branch), and Apple
  does not share resources across profiles. The 2.1 cap is structural, not a
  driver limit: nothing in `src/Gui` requests a GL version or profile at all --
  the one `setProfile(QSurfaceFormat::CoreProfile)` in the tree is commented out
  at `Quarter/QuarterWidget.cpp:163` -- because Coin's fixed-function drawing
  needs the compatibility profile, and macOS caps that at 2.1.
- **Native child surface.** bgfx presents to its own window, embedded with
  `QWidget::createWindowContainer`. **Disqualified on every platform.** A native
  child surface composites ABOVE the parent's painting on Cocoa, X11, Wayland
  and Win32 alike, so every non-native Qt widget over the viewport goes dark --
  `Gui/Flag.cpp:364-368` (Flag widgets under a FlagLayout on the viewer) and the
  whole transparent overlay dock system in `Gui/OverlayWidgets.cpp`. Measured
  here: a QLabel childed to the container stays non-native (`internalWinId` 0),
  i.e. painted into the backing store, which Cocoa composites UNDER the subview.
- **Readback.** GPU -> CPU -> `glTexSubImage2D` -> textured quad. Works
  everywhere including GL 2.1, preserves every Qt overlay, needs no bgfx change.
  Correctness path, not the destination -- see the numbers in section 2.
- **Device adoption (this route).** Qt owns the graphics device through QRhi;
  bgfx adopts the same device; bgfx's render target is imported as a
  `QRhiTexture`. Same device, so no export/import and no external memory. A
  `QRhiWidget` composites into the widget tree the way `QOpenGLWidget` does, so
  Flags and the overlay docks survive.

## 2. What readback costs, measured

Two boxes, full serialization on both (no pipelining), 1920x1080 unless noted.

| step                                    | this box (Iris Pro 6200) | RTX 2000 Ada |
|-----------------------------------------|--------------------------|--------------|
| GPU->CPU readback                       | 1.71 ms (Metal)          | 2.51 ms (Vulkan) |
| `glTexSubImage2D` RGBA8/UNSIGNED_BYTE   | 0.94 ms                  | 0.57 ms      |
| `glTexSubImage2D` BGRA/UNSIGNED_INT_REV | 2.68 ms                  | 1.97 ms      |
| textured quad                           | 0.31 ms                  | ~0.3 ms      |
| **total, fast upload**                  | **2.96 ms (18% of 60Hz)**| **3.4 ms (20%)** |

At 1440p the discrete box is ~5.2 ms (31%) and at 4K ~10.7 ms (64%), which is
what makes readback a staging step rather than a destination.

**RGBA beats BGRA on both vendors and both APIs** -- 2.9x here, 3.5x there. The
BGRA path falls off the fast DMA route rather than merely being slower. So read
into an RGBA8 target instead of swizzling. Corroboration: Qt's own
`QRhiWidget::grabFramebuffer` on this box returns `QImage::Format_RGBA8888`.

Note the integrated GPU here is only ~1.5x faster than the discrete one at 1080p
despite having no PCIe transfer at all. The serialization dominates, not the bus.

## 3. What macOS needs, and what already works

Verified against the vendored bgfx and Qt 6.11.1 on this box.

- **bgfx adopts an external device on Metal.** `renderer_mtl.cpp:874`:
  `m_device = (MTL::Device*)g_platformData.context;`, falling back to
  `CreateSystemDefaultDevice()` only when null, then `retain`s it. Structurally
  identical to `renderer_vk.cpp:2006-2011`.
- **bgfx Metal has an explicit headless path.** `renderer_mtl.cpp:1127`:
  `nwh == NULL` traces "Headless." and skips swapchain creation. So this route
  needs no window handle at all.
- **Qt exports what bgfx wants.** `QRhiMetalNativeHandles` (`rhi/qrhi_platform.h:169`)
  carries `MTLDevice *dev` and `MTLCommandQueue *cmdQueue`;
  `QRhiTexture::nativeTexture()` and `createFrom(NativeTexture)` bridge both
  directions; `QRhiWidget` exposes `rhi()`, `colorTexture()` and `render(cb)`.
- **It comes up here.** A `QRhiWidget` with `Api::Metal` initialises on this box
  (Intel Iris Pro 6200, macOS 12), reports backend "Metal", hands out a live
  device and queue, renders a frame, and -- the point -- a child QLabel stays
  non-native and composites above it.

### The price: a Qt private-API dependency

`QRhiWidget` itself is a public QtWidgets header. `QRhi`, `QRhiTexture` and
`QRhiMetalNativeHandles` are not: they live under the versioned private path
(`include/qt6/QtGui/6.11.1/QtGui/rhi/`) and need `Qt6::GuiPrivate` to link. The
public `QRhiWidget` returns those types from `rhi()` and `colorTexture()`, so
there is no way to use the widget for this route without taking the private
dependency. `qrhi.h` says so in its own words:

    // This file is part of the RHI API, with limited compatibility guarantees.
    // Usage of this API may make your code source and binary incompatible with
    // future versions of Qt.

**This codebase currently links no Qt private module at all** -- Route D would be
the first. `Qt6GuiPrivate` is present in the conda env here, so it builds; the
cost is version fragility, in a tree that deliberately tracks upstream's Qt
closely and has already moved 6.11.1 -> 6.11.2 between boxes. It applies to
every platform, not just this one: the Vulkan and D3D12 forms of this route need
the same headers for their own native-handle structs.

That is a decision to take deliberately rather than discover at link time.

**Pinning Qt in the dev env does not settle it.** `.conda/freecad/conda-meta/pinned`
already carries `qt6-main ==6.11.1`, which fixes THIS box. What governs a
released package is the run-export the Qt package declares, and qt6-main's is

    "weak": ["qt6-main >=6.11.1,<7.0a0"]

-- effectively unpinned across all of Qt 6. So a build made against 6.11.1
installs and runs against 6.12, 6.13, anything short of Qt 7. For public Qt API
that is correct by design and is why the range is so wide. For RHI it is exactly
the case Qt refuses to guarantee, and the failure is not a link error at install
time but a struct layout that moved under code already compiled.

Making it actually safe means the feedstock carrying an explicit tight run
constraint (`qt6-main ==6.11.1`) for our package rather than inheriting the
run-export. That works, and it costs: the package becomes uninstallable beside
anything wanting a different Qt patch release, and every conda-forge Qt
migration forces a coordinated rebuild before users can update. That is a
distribution decision, not a renderer one.

The mitigation is real and cheaper than it sounds. `qrhiwidget.h` includes only
`qwidget.h` and forward-declares `QRhi`, `QRhiTexture` and the rest, so
subclassing QRhiWidget needs no private include at all -- only the code that
CALLS into QRhi does. The surface that route needs is about six symbols:
`QRhi::nativeHandles()`, the `dev`/`cmdQueue` fields of the Metal handle struct,
`QRhiTexture::nativeTexture()` and `createFrom()`, and
`QRhiCommandBuffer::beginPass`/`endPass`. Confining those to one translation
unit does not remove the dependency; it bounds what a Qt release can break and
makes the blast radius reviewable.

**Not yet measured:** how much `qrhi.h` actually churns between Qt releases.
Only 6.11.1 is on this box. That is checkable -- the other box has 6.11.2, and
Qt's history is public -- and it is the number that would turn this from a
stated risk into a sized one.

### The queue is backend-specific

`PlatformData` has a `queue` field (`bgfx.h:644`) but its comment says D3D12 and
the code agrees: used at `renderer_d3d12.cpp:1305`, referenced zero times in the
Vulkan and Metal backends.

| backend | device        | queue                                          | sync needed |
|---------|---------------|------------------------------------------------|-------------|
| D3D12   | adopted       | adopted (`platformData.queue`)                 | one queue by design |
| Vulkan  | adopted       | `vkGetDeviceQueue(family, 0)` -- may BE Qt's   | host lock if same, semaphores if not; compare handles at runtime |
| Metal   | adopted       | `newCommandQueue()` at `renderer_mtl.cpp:4740`, unconditional | always two queues: MTLEvent or completion handler |

So the sync abstraction must cover same-queue-lock and cross-queue-signal, and
the backend picks. Metal can never take the lock path.

## 4. The two constraints

1. **Coin gates the viewport.** A `QRhiWidget` viewport has no GL context, so
   Coin cannot traverse anywhere -- there is nothing to composite over the frame
   with. Note this is NOT a matter of inverting the composite: on screen the
   direction is already backend-first (`renderScene()` asks the backend, Coin
   traverses over it; `docs/CoinRetirement.md` 88-110 records
   `renderToFramebuffer()` being changed to match). Everything Coin still draws
   must be gone or moved to an overlay feed BEFORE the viewport can change.
   That makes this the Coin-retirement endgame, not a self-contained change.
2. **`bgfx::init` is once per process**, so the QRhi device must exist before the
   FIRST 3D view -- otherwise bgfx creates its own device and every later view is
   stuck with it. Works in a prototype, fails on the second document.

   **The hook for this already exists.** `Application.cpp:3007` brings the
   backend up under the splasher when render cache is 3, before any 3D view,
   using a hidden 1x1 `QOpenGLWidget` named `GLSurfaceWarmup` that MainWindow
   keeps for the window's lifetime (`MainWindow.cpp:464-469`), and seeds
   `setMaxViewIds` there because view ids are a startup option. Route D needs an
   RHI analogue of that widget and a `warmup()` that takes it. The ordering
   requirement is therefore already satisfied architecturally; what changes is
   what the warm-up hands over.

## 5. Staging

1. **Design agreed.** This file plus `RenderEngine.md` 7.10. Done.
2. **Startup ordering. DONE** -- section 9.
3. **The Coin on-screen audit. DONE** -- sections 7 and 8. Cost is fixed and
   small, per-frame geometry emission is zero, with the scope limits both
   sections state.
4. **The QRhiWidget viewport.** Unblocked by step 3 for the scene class it
   measured. Not started.
5. **Device adoption.** Last, because it is the part already proven by probe.

Beside the staging, and not on it: **the readback composite is implemented**
(section 10). It is the route this one is weighed against, it is what makes a
Metal or Vulkan session put a frame on the screen at all, and until stage 4 it
is what those sessions use.

## 6. Dead code this retires

The non-GL branch of `prepare()` creates a `QWindow` and hands `winId()` to bgfx
as `platformData.nwh`. On macOS that never worked and cannot: a Qt6 `QNSView`'s
backing layer is a `QContainerLayer`, so bgfx takes its `setLayer:` branch -- and
`QNSView` overrides `-setLayer:` and ignores it (verified against `NSView` with
`class_getInstanceMethod`, in both orderings). bgfx is left holding a
`CAMetalLayer` detached from the view hierarchy: it renders, it presents, nobody
sees it, and no warning fires because the layer pointer is non-null.

So the comment at `BGFXRendererP.h:1765` -- which attributes Metal showing
nothing to `BGFXView::blit` standing aside -- is incomplete. That is true, and
there is a second independent cause. Under this route bgfx needs no `nwh` at
all, so the honest change is deleting the surface path rather than repairing it.

**Retired 2026-09-13.** The non-GL branch of `prepare()` now brings bgfx up
headless -- all-null `PlatformData`, a 0x0 backbuffer, no swapchain on any
backend -- and the `QWindow` is gone. What forced it was Linux, not macOS: on Qt
Wayland that window is a `wl_surface` with no role, never mapped, so the
compositor sends it no frame callbacks, and Mesa's Wayland WSI in FIFO mode
waits for one before every present with no timeout. A Vulkan session froze at
zero CPU inside `SwapChainVK::present`. X11 hid it, because a present to an
unmapped X11 window completes.

Deleting the window exposed two traps, both of which crashed dzn in
`vkCmdBeginRenderPass` on a null framebuffer a few frames into a real scene:

- **`bgfx::touch()` is an empty SUBMIT, not a no-op.** The frame touches three
  draw-nothing views -- the capture and id-readback blit anchors, and the
  trailing present view that exists to make bgfx resolve the MSAA scene target
  by leaving it (`BGFXFrame.cpp`, `configPresent`) -- and all three sat on
  `BGFX_INVALID_HANDLE`, i.e. on a backbuffer that no longer exists. They now
  sit on the view's 1x1 discard target (`sinkFbo`) at a 1x1 rect whenever
  `BGFXRendererLibP::noBackbuffer` is set. The resolve is unaffected: leaving
  `bgfxFbo` triggers it whatever the next target is, and a blit ignores its
  view's framebuffer. GL keeps the backbuffer it really has.
- **bgfx's Vulkan backend called a headless backbuffer renderable.**
  `FrameBufferVK::isRenderable()` answered true for "no window handle", which is
  right for an owned framebuffer and wrong for the backbuffer, which has no
  window, no attachments and no `VkFramebuffer`. Fixed in the bgfx fork
  (`renderer_vk.cpp`) as a backstop, so a view left on the backbuffer is skipped
  instead of crashing the driver. D3D12 already guards on its swapchain; Metal
  was not checked on a device.

## 7. The Coin audit, part one: what the residual traversal costs

Run here 2026-09-08, `FC_BGFX_METAL=1` with render cache 3 and
`RenderDebug_Timing` on, 1400x900 viewport, camera rotating every tick so no
frame is a no-op, ~900 frames per run. The instrument is the tree's own:
`Render::FrameOutside::Coin` brackets `inherited::actualRedraw()` at
`View3DInventorViewer.cpp:6591`, and `FC_RENDERER_PARALLEL_GL=1` forces the
internal pass back on, which is the control -- it is the one switch that makes
`SoFCRenderer::render()` NOT return early on `canSkipInternal()`
(`SoFCRenderer.cpp:2866-2873`).

| Part::Box solids | coin, skip active | coin, internal pass forced on |
|------------------|-------------------|-------------------------------|
| 192              | 0.54 ms/frame     | 2.24 ms/frame                 |
| 768              | 0.56 ms/frame     | 5.74 ms/frame                 |

Two things follow, and the second is the one worth having.

- **The skip is real and effective.** 4.1x at 192 solids, 10.2x at 768.
- **The residual is FIXED, not proportional to the graph.** Four times the
  geometry moves it by 0.02 ms. The forced-on column over the same step goes
  2.24 -> 5.74, which is the positive control: the instrument does see
  scene-dependent cost when there is any, so the flat column is a measurement
  and not a broken probe.

So the thesis in the comment above that bracket -- "if it is a large share of the
frame it is walking the whole scene graph for no pixels -- a bug, not a cost" --
does **not** hold here. At cache mode 3 the traversal is not walking the scene
for pixels. That is the good outcome, and it means step 4 is not blocked on a
performance bug.

**What this does NOT establish, and why step 4 is still gated.** A fixed 0.55 ms
is not zero, and cost is not the question Route D asks. Route D asks whether the
residual traversal *draws*, because a QRhiWidget viewport has no GL context for
it to draw into -- a traversal that costs nothing but emits one GL call is still
fatal, and a traversal that costs 0.55 ms doing no drawing is harmless. Nothing
here separates those. The remaining work is to count GL emission inside that
bracket, not milliseconds.

Scope of the run, so it is not read as broader than it is: one scene type
(Part boxes), no workbench-specific scene graph, no selection highlight, no
section planes, shadows or hidden-line, dpr 1. The `chrome` bucket (0.27-0.40
ms) is separate from `coin` and is known GL work outside the traversal -- axis
cross, NaviCube, dimensions -- which the nine overlay feeds exist to absorb.

Incidental, and a separate defect: two of the four runs segfaulted at exit,
after the data was collected and the frames were done. Not chased.

## 8. The Coin audit, part two: does the traversal EMIT?

Section 7 measured what the residual traversal costs and said plainly that cost
is the wrong question -- a QRhiWidget viewport has no GL context, so what gates
step 4 is whether anything still *emits* GL. This is that measurement.

**Method.** A `DYLD_INSERT_LIBRARIES` shim interposing the GL drawing entry
points (`glDrawArrays`, `glDrawElements`, `glBegin`, `glCallList(s)`,
`glDrawPixels`, `glBitmap`, `glRectf`, `glClear`) and counting them. This works
here for a reason peculiar to this box: on a Metal session the backend draws
through Metal, so **every GL call left in the process comes from Coin or Qt**,
not from the renderer. That separation does not exist on a GL backend, which is
why this number is easier to get here than on the Linux box.

Note SIP strips `DYLD_*` across `/bin/bash`, so the variable has to be re-added
with `env` after the conda wrapper, not exported before it.

Same harness as section 7: ~870 frames per run, camera rotating, 1400x900.

| config              | objects | drawarrays | drawelements | glBegin | drawpixels | bitmap | clear |
|---------------------|---------|------------|--------------|---------|------------|--------|-------|
| skip active         | 0       | 2674       | 0            | 0       | 0          | 0      | 1779  |
| skip active         | 192     | 2824       | 576          | 0       | 0          | 0      | 1870  |
| skip active         | 768     | 2792       | 2304         | 0       | 0          | 0      | 1838  |
| `PARALLEL_GL` (ctl) | 192     | 2732       | 525572       | 38456   | 2622       | 2622   | 2683  |

**Per-frame geometry emission with the skip active is ZERO.** The
`glDrawElements` totals are 576 at 192 objects and 2304 at 768 -- exactly 3 per
object, and *independent of the 870 frames*. They are a one-time cost at scene
construction, not per-frame drawing. Nothing else geometry-shaped fires at all:
`glBegin`, `glCallList`, `glDrawPixels` and `glBitmap` are flat zero.

**The control proves the counter sees emission when there is any.** Forcing the
internal pass back on takes `glDrawElements` to 611/frame and `glBegin` to
45/frame, and lights up the `drawpixels`/`bitmap` paths that are zero otherwise.

**What is left per frame is small, flat, and probably not Coin.** About 3.2
`glDrawArrays` and 2.1 `glClear` per frame, and the telling detail is that
`glDrawArrays` is ~3.2/frame in *every* configuration -- including the control
where Coin draws all 192 solids, and including the run with an empty document.
A count invariant to both scene content and whether Coin is drawing is not
Coin's scene drawing. `QOpenGLWidget` compositing its FBO into the window is the
obvious candidate, and that work does not survive into a QRhiWidget viewport at
all: Qt does the same job through QRhi instead.

**Verdict for step 4: the gate is open enough to proceed, with one caveat.** The
fear was that a QRhiWidget viewport would silently lose drawing Coin still does.
It does not do any, per frame, at least for this scene class. What has NOT been
established is attribution of the residual ~3.2 draws: "invariant across every
configuration" is strong evidence they are Qt's compositing, but it is inference,
not a bracket-scoped count. Confirming that needs counters scoped to the
`FrameOutside::Coin` span rather than process-wide totals.

Scope carries over from section 7 unchanged -- one scene class, no selection
highlight, section planes, shadows or hidden-line, no workbench-specific graph.
Those are exactly the cases that would introduce chrome the nine feeds must
absorb, and they remain unmeasured.

## 9. Stage 2: the startup ordering, as built

Constraint 2 of section 4 says the device must exist before the first 3D view,
because `bgfx::init` is once per process. Section 4 also says the hook for that
already exists and the change is not WHEN the device comes up but WHOSE it is.
That is exactly what landed, and it is smaller than the design made it sound.

**The seam.** `src/Gui/Renderer/DeviceAdopt.h` declares `Render::AdoptedDevice`
-- api, device, queue, and for Vulkan the instance, physical device and queue
family -- and four functions in `Render::QtRhi`. The header includes no Qt RHI
header at all, and nothing else in the tree does either.

**The one translation unit.** `QtRhiDevice.cpp` is the only file that includes
`<rhi/qrhi.h>` and `<rhi/qrhi_platform.h>`. It holds a `QRhiWidget` subclass
(`WarmupSurface`), the four functions, and the switch that turns a live `QRhi`
into an `AdoptedDevice`. Its Qt-private surface is what section 3 predicted:
`QRhi::nativeHandles()`, `QRhi::backend()`, `QRhi::create()`, the `dev` /
`cmdQueue` / `physDev` / `gfxQueue` fields, and `backendName()`. CMake scopes
`FC_RENDERER_QT_RHI` to that file alone with `set_source_files_properties`, so
the switch keeps saying where the private headers are allowed; without
`Qt6::GuiPrivate` the file still compiles as a set of functions that answer
"no".

**The surface.** `MainWindow`'s constructor creates a hidden 1x1
`RhiSurfaceWarmup` beside `GLSurfaceWarmup`, under `FC_RENDER_RHI=1`. Beside,
not instead: adoption settles whose device bgfx runs on, and the Qt GL context
is still what the frame is composited through until stage 4.

**The warm-up.** `Application.cpp` runs the adoption first and the existing
widget warm-up straight after. `RendererLib::warmup(const AdoptedDevice &, ...)`
is a new overload beside the QOpenGLWidget one; `BGFXRendererLib` implements it
by checking that the backend the session asked for and the API Qt's device
actually is are the same thing -- they are configured independently, so that is
a real mismatch to catch -- and then calling `BGFXRendererLibP::prepareAdopted`.

**`prepareAdopted` is `prepare()`'s device half and nothing else.** It sets
`platformData.context` to the adopted device, sets `platformData.queue` only on
D3D12 (section 3's table), passes NO window handle, and asks for a 0x0
resolution. It deliberately does not build the Qt GL context or the offscreen
surface: there is no widget yet to take a pixel format from. The widget warm-up
that follows finds `currentType != Noop`, skips `bgfx::init`, and does exactly
its remaining half -- the GL context, the anchor view, the shader programs.
That split is what lets Route D change the device without touching startup
ordering that was already right.

Two things worth stating because they are easy to get wrong from the docs
alone:

- **`m_headless` is not what the Metal backend's "Headless." trace means.**
  bgfx's `Context::init` sets `m_headless` only when the WHOLE `PlatformData`
  is null, and refuses a non-zero resolution in that case. Setting
  `platformData.context` clears `m_headless`, so the resolution rule does not
  apply -- while `renderer_mtl.cpp` still takes its no-swapchain path, because
  that one is keyed on `nwh` alone. Both are wanted, and they are different
  tests.
- **The anchor view still matters.** `removeView()` of the last view calls
  `shutdown()`, so a session whose only warm-up was the adopted one would tear
  the device down when the first 3D view closed. Running the widget warm-up
  after the adoption keeps the anchor view that has held the device since it
  was introduced.

**What stage 2 does NOT establish.** Whether Qt's own `QRhi` is up at the
moment the warm-up runs. A `QRhiWidget` draws through the top-level's backing
store and the warm-up is deliberately early, under the splash screen. When
Qt's is not up, `warmupDevice()` falls back to a `QRhi` it creates itself and
says so in the log, because that satisfies the ORDERING constraint (bgfx has a
device, and not one it chose) without satisfying stage 4 (a QRhiWidget viewport
must share the WINDOW's device to hand its texture over without a copy). The
fallback covers Metal and D3D only: `QRhiVulkanInitParams` wants a
`QVulkanInstance`, and one made here would be a second instance beside Qt's,
which is the opposite of what adopting a device is for.

## 10. The readback composite, as built

Section 2 costs this route from a standalone probe. It is now in the frame.

`BGFXView::blitReadback` (`BGFXViewLifecycle.cpp`) is the composite that
`BGFXView::blit` could never be: `blit` wraps bgfx's own attachments in a GL
framebuffer, which requires the attachment to BE a GL texture, which is true
only while bgfx runs on GL. The readback route copies the finished frame to
system memory, uploads it into a GL texture and draws a quad, and it does that
on any backend.

- **The copy is queued where the capture is queued**, before the frame
  boundary, riding on `ViewCapture` -- the last view id -- so what it copies is
  the finished image, present pass included.
- **RGBA8 / `GL_UNSIGNED_BYTE`, never BGRA.** Section 2 measured RGBA 2.9x
  faster here and 3.5x on the discrete box; BGRA falls off the fast DMA route
  rather than merely costing a swizzle, and bgfx hands back RGBA anyway.
- **The flip is in the texture coordinates, not in the buffer.** `originBottomLeft`
  says whether the backend's rows came back top-down; inverting `v` costs
  nothing, and flipping the CPU image would be a full copy per frame.
- **The quad is fixed-function.** The destination is the QOpenGLWidget's
  framebuffer, and that context is a compatibility one in every build of this
  application -- Coin needs it, which on macOS is also what caps it at GL 2.1.
  GL 1.1 is the one thing guaranteed to be there. `glPushAttrib` carries the
  whole state block back for Coin, which traverses next.
- **Pipelined only inside a run of frames** (2026-10-07; it was pipelined
  always). A pipelined frame that arrives before its copy has landed redraws
  the previous image rather than waiting, so the screen trails the scene by a
  frame or two. That lag is as much this route's cost as the milliseconds
  are, which is why the report counts stale frames beside the times -- and
  when the frames stop it does not go away: nothing draws the frame that
  would show the last copy, so a hover highlight came with the NEXT redraw
  and a resized view kept its old picture (docs/HandsOnQueue.md entries 9
  and 10). So a frame waits for its copy -- `syncReadback` spins frames until
  it lands, the fully serialized form section 2 costed -- unless the host
  said it is one of a run (`Renderer::setFramePipelined`). The setting is
  `Render/ReadbackFrameMode`: `Wait`, `Pipelined while animating` (the
  default: a camera animation, a spin, the backend's own animated content),
  `Pipelined`. After a pipelined frame the host owes one frame that waits
  (`Renderer::frameTrails`, `Gui::ReadbackFramePacer`: a 50 ms timer every
  further frame puts off), which is what makes `Pipelined` safe to choose.
  The pacer sits in `View3DInventorViewer::renderScene`. The shared canvas of
  a split view (`ViewAreaCanvas::paintGL`, `View/UnifiedCanvas`) is not a
  second place for it: it draws each cell with `captureWidth` set, the
  sizing channel, so its frames are captures to this code and have always
  waited -- the setting does not reach it, and a probe of it shows no
  trailing picture before or after. `FC_BGFX_READBACK_SYNC` holds one form
  for a benchmark leg whatever the setting: 1 every frame waits, 0 none
  does and nothing settles.
  What the wait costs on Direct3D 11 is flat, 0.2 to 0.7 ms a frame from a
  box to a 14 ms frame (docs/HandsOnQueue.md entry 9), because bgfx reads
  the copy there with a blocking map inside the next frame boundary
  whichever form is used: waiting adds two nearly empty boundaries and no
  GPU synchronisation that was not already paid. Not measured on the other
  read-back backends.
- **On the copy route a still frame waits for its copy with a bound** (register
  800, 2026-12-31). Flat on a discrete GPU, the wait is not flat on an Intel
  iGPU, and the copy is Intel's DEFAULT route there: its GL refuses
  `WGL_NV_DX_interop2`, so nothing is shared (section 17). There the blocking
  map inside the boundary was now and then a whole GPU frame, 0.3 to 0.55 s,
  with nothing else running: one highlight in eight or so under a moving pointer
  stood still for more than 0.2 s.
  Now, on the copy route, a frame that is neither a capture nor one that serves
  a picture, nor in `Wait` mode, queues its copy as a polled read
  (`bgfx::readTexturePolled`, known by its own ticket: `bgfx::readbackLanded`),
  sends it to the GPU at once and waits for it 10 ms at most, asking between
  sleeps of half a millisecond (`BGFXView::awaitReadback`). Where the GPU keeps
  up the copy is here by then, and the paint shows its own frame as before. One
  of a run does not wait, nor one that finds the copy before it still on its
  way: the GPU is behind.
  Where the copy is late the paint shows the newest that is back. The host polls
  for it between paints, the application's events running (`ReadbackFramePacer`,
  a 2 ms timer while `Renderer::compositeInFlight`), and when it lands asks for a
  catch-up paint (`Renderer::landComposite`, `setPresentOnly`). That paint
  only presents the copy -- uploads and draws it, nothing of bgfx's runs --
  where nothing has changed since the frame it is a copy of: the scene and
  the selection (`sceneDirty`), the settings (`feedDirty`), a shader
  compiled since, a picture waiting, animated content, a sub-view frame, the
  camera's matrices, the background, the widget's size. On any of those it
  is a whole frame instead, counted as declined. A pipelined frame owes no
  frame that waits any more (`frameTrails` is false for it): the catch-up
  is the poll's. A copy older than the one on the screen is never shown. A
  ring rebuilt at a new size, or a view closed, with such a copy in flight
  retires its buffer to the library until the read lands
  (`BGFXRendererLibP::retireRead`) instead of waiting for it; a copy still
  on its way after 2 s says so once. The Direct3D 11, Vulkan and Metal
  backends poll; any other, a shared ring, a capture, a picture's frame, `Wait`
  mode and `FC_BGFX_READBACK_POLL=0` (or `_SYNC`) wait as before. So does a host
  that does not ask (`setFrameCatchUp`, for one frame each time): the canvas of a
  split view has no pacer, and a cell's frame is always a whole one.
  So do the frames drawn while `waitFrameComplete` waits
  (`ReadbackFramePacer::ShownWait`, register 1638): its caller may read the window
  next, and a frame that is only drawn is not there yet. Such a frame that finds
  the ring full of copies still on their way gives up the oldest, whose buffer is
  retired, and queues its own. Row: `GuiWaitFrameShown`.
  And so does the frame Qt draws to take a picture of the view: the viewport's
  `grab()` and `grabFramebuffer()`, a `QWidget::render()` of a parent
  (`View3DInventorViewer::paintPicture`, register 1668). Qt reads the framebuffer
  right after it, and had the scene before the last change on a GPU that was behind.
  The viewer's own `grabFramebuffer()` goes the same way with anti-aliasing off.
  One asked for from inside a paint of the same view waits for nothing. Row:
  `GuiGrabShowsItsFrame`.
  **Why not the catch-up alone:** it was tried (2026-12-22). No paint stood still,
  but every highlight was seen one paint later, 33 ms on Intel: the copy was sent
  to the GPU only by the first poll, after the paint.
  `FC_BGFX_READBACK_WAIT_MS` sets another bound, for a measurement (0: none);
  `FC_BGFX_READBACK_TIMES=1` says on stderr how long each copy took. The report
  line (`Render/DebugTiming`) counts the copies that came within the wait, those
  that were late, the frames that did not wait since the GPU was behind, and the
  catch-up paints. Rows: `GuiReadbackCopyNoWait` (each copy made to take 500 ms),
  `_noknob`, `_poll0` (the paint waits, as before), `GuiReadbackHoverLastPicture`
  (after a stream of pointer moves the last picture is there), `_bound`, `_slow`,
  `GuiCloseViewWithReadbackInFlight_slow`, `GuiReadbackSplitLastPicture`.
- **A copy at a size the view has left is drained, not shown** (2026-12-02).
  The ring cannot be rebuilt while a copy is in flight (bgfx still owes that
  buffer a write), so a frame at a new size with an old copy in flight queues
  nothing of its own: the copy is *deferred*. Pipelined, that frame shows the
  previous image, as a pipelined frame does anyway. But a view can change size
  twice in two frames -- a window manager that clamps the window to the screen
  gives it the size asked for and then the one it gets (the Mac mini's
  1280x720 screen: 886x654, then 886x311) -- and then the frame that waits,
  the settling frame after the run, met the first size's copy still in
  flight: it waited for that OLD copy, showed it, and reported the screen
  caught up, so a picture of the frame before at the size before stayed until
  something drew again (`GuiReadbackFrameMode`, `Pipelined`, three resizes
  on Metal; mode 1 by its own route, a spin that ends in a resize). Now a
  frame that waits and was deferred drains (`BGFXView::drainReadback`): it
  spins frames until the old copies land, drops them unread, rebuilds the
  ring at its size and copies its own image, which its frame boundary has
  just drawn and nothing has drawn over, and `syncReadback` waits for that
  copy as for any other. It costs only where it happens -- a waiting frame,
  a ring at another size, a copy in flight; the steady path does one flag
  test more -- and it is bounded by the ceiling `syncReadback` has
  (`kReadbackSyncMaxFrames`): a copy that never lands leaves the frame as it
  was before, the previous image and nothing trailing, with one warning.
  With `Render/DebugTiming` each drain prints a `render readback drain` line
  with the frames it spun and its time.
- **Except for a capture, which is always serialized** (2026-09-27).
  `renderOffscreen()` is read once, straight after its frame, and nothing
  redraws it later, so a pipelined capture is the PREVIOUS request's frame.
  Found by the material icons on Direct3D 11, the Windows default: each
  icon came out wearing the one before it and the first was blank -- the
  grab already rendered twice, for the feed's own one-frame lag, and the
  composite's lag came on top. OpenGL, whose composite is the direct blit,
  never showed it. A frame with `captureWidth` set always waits.
- **Colour only.** `blit` also transfers depth; this does not. At render cache 3
  Coin emits no per-frame geometry (section 8), so nothing is currently depth
  testing against the frame -- but that is a measured fact about one scene
  class, not a guarantee, and it is the first thing to check if chrome ever
  looks wrong over a readback composite.

**Controls.** `FC_BGFX_READBACK`: 0 off, 1 (default) wherever the GL blit
cannot run, 2 always -- including on GL, which is the only way to compare the
two routes on one box, one scene and one camera. Per-step costs are drained
into a `render readback composite (ms/frame)` line beside the existing frame
lines, under `RenderDebug_Timing`.

**Measuring it.** `scripts/composite_cost_probe.py` is one leg -- a fixed grid
of `Part::Box` solids, a camera that turns every tick so no frame is a no-op, a
fixed duration. `scripts/composite-cost.sh` drives the legs and reduces the
report lines, because the route is read from the environment once at startup
and a leg therefore has to be a process.

**Confirmed on screen 2026-09-09 -- by a person looking at the window.**
The composite does put the frame there: eight `Part::Box` solids, correct
geometry, on a Metal session where the viewport had previously shown nothing.
That is worth recording as the ONLY confirmation, because four instruments
failed to produce it first:

- `QWidget::grab()` does not capture the 3D view's GL content here (a
  plain-Coin control grabbed blank too, which is what proved it).
- `View3DInventorViewer::saveImage` is served by the backend's own portable
  frame dump, so it renders the scene whether the composite runs or not -- the
  composite-off control returned the same picture.
- `screencapture` returns a desktop with no windows without macOS Screen
  Recording permission, and does it with a byte-identical file each time.
- The in-composite verify (`FC_BGFX_READBACK_VERIFY`) was DEGENERATE in its
  first form: it reported `before` and `after` both at 100.00% with a worst
  channel delta of 0, unchanged at 34 degrees of camera rotation per frame,
  which no real measurement of a destination framebuffer can do. Adding the
  `before` sample did not rescue it, because both samples shared one read path
  and one comparison source. Rebuilt on the Windows box 2026-09-09; see
  section 11.

Two of those four returned a plausible picture rather than nothing, which is
the more dangerous half: a blank result invites suspicion and a correct-looking
one does not.

**A separate defect the confirmation surfaced**, pre-existing and not the
composite's: each box draws its two far-side edges DOTTED while the three near
intersecting edges are solid. It is present in the backend's own frame dump, so
the composite is faithfully carrying it. Far edges should be fully occluded;
punching through intermittently is the signature of a depth-bias fight on the
line pass, and the renderer has an explicit NDC depth bias for line draws
(`u_params.w`) as the place to start.

**Consequence for the backend list.** The stated reason Metal and Vulkan are
opt-in was that they render and capture but cannot reach the screen. That hole
is now closed and the gates stay anyway, with the reason rewritten in the code:
what remains is a cost, and a default nobody has run and looked at is a worse
answer than an opt-in.


## 11. The verify, rebuilt -- and the composite confirmed on four backends

Section 10 closed with the in-composite verify reporting a number that could
not fail. This is what replaced it, and what it then established on Windows
(RTX 2000 Ada, 2026-09-09).

**Why the first form could not work.** It compared the destination framebuffer
against the buffer that had just been UPLOADED. Two independent defects, and a
fix has to answer both:

- The two samples shared one read path and one comparison source, so they could
  not disagree. `before` and `after` were the same measurement taken twice.
- An image compared against itself matches wherever BOTH sides are zero -- and
  a `glReadPixels` that fails leaves the destination buffer as the zeros it was
  allocated with. So the failure mode of the instrument scored as a perfect
  pass.

**What it does now.** On every Nth landed frame (the value of
`FC_BGFX_READBACK_VERIFY` is the period; 1 probes every frame) a SYNTHETIC
pattern is uploaded in place of the scene, through the same texture, the same
`glTexSubImage2D` and the same quad the real frame uses. The expected texels
are then DERIVED from the frame's nonce at compare time, never read back out of
the uploaded buffer -- that is what makes the two sides independent. Four
properties earn their place:

- **Nothing else can produce the pattern.** It is keyed on (nonce, x, y), and
  the nonce is minted that frame.
- **No channel is ever zero** (biased to 40..216). Black is what a failed read
  leaves behind and what an untouched framebuffer holds, so neither can match.
- **Both row mappings are scored.** An upside-down composite is the single most
  likely defect on this route -- the flip lives in the texture coordinates and
  the derivation has been got wrong once already -- and scoring the opposite
  mapping turns it from an unexplained low number into a named fault.
- **Non-black texels are counted**, which separates "the quad drew nothing"
  from "the read came back empty".

The report states a VERDICT, and `INSTRUMENT BLIND` is one of the verdicts:
`glReadPixels` failed, or a nonce minted this frame was somehow already on
screen, or the destination read back black. An instrument that cannot see must
say so rather than return a low number that reads as a broken composite.

**Measured.** The `before / after / opposite-mapping` triple is the evidence,
because those three MUST disagree:

    render readback composite verify: COMPOSITE DRAWS (14 probes, 504000
    texels: pattern on 0.00% before the quad, 100.00% after, 0.00% after
    under the opposite row mapping, 100.00% of the destination not black,
    glReadPixels err 0x0)

`COMPOSITE DRAWS` on all four backends: **Vulkan, Direct3D 11, Direct3D 12,
and OpenGL under `FC_BGFX_READBACK=2`.** Every non-GL backend on this box now
reaches the screen.

**And on Metal, 2026-09-10, macOS box (Intel Iris Pro 6200, Qt 6.11.1).** That
was the one backend the Windows box could not run, and it is the one that
matters most, because Metal is the ONLY backend that can run this renderer on
macOS at all -- the GL path is capped at 2.1 there against shaders that need
3.1, so if the readback composite did not work on Metal, nothing would put a
bgfx frame on a Mac screen:

    render readback composite verify: COMPOSITE DRAWS (70 probes, 2590560
    texels: pattern on 0.00% before the quad, 100.00% after, 0.00% after
    under the opposite row mapping, 100.00% of the destination not black,
    glReadPixels err 0x0)

Five report cycles, ~347 probes, the same verdict every time, and the triple
disagrees the way it must. The composite had been confirmed here by eye on
2026-09-09; this is the same conclusion from an instrument that can fail.

The warning above about measuring with the verify on holds here too, and more
strongly: `quad` went from 0.07 ms to 5.51 ms with `FC_BGFX_READBACK_VERIFY=1`.
Those are the instrument's two full-viewport `glReadPixels`, not the route's.
The composite's real cost on this box is section 12's 0.33 ms.

**! Do not measure the composite with the verify on.** Each probe frame costs
two full-viewport `glReadPixels` inside the timed quad section, which took
`quad` from 0.08 ms to 1.8-3.2 ms. Those are the instrument's milliseconds, not
the route's.

### The composite is exact, not merely present

The verify says pixels ARRIVED; it says nothing about whether they arrived in
the right place. `FC_BGFX_READBACK=2` answers that, and it is the reason that
mode is worth having: it forces the readback composite onto OpenGL, where the
native GL blit also works, so both routes can be run on one backend, one scene
and one camera and compared.

Captured through each and compared pixel for pixel: **621964 texels, 0
differing, worst channel delta 0 -- bit identical.** No scale, no offset, no
flip, no colour shift. That is a stronger statement than any verify percentage,
and it is only obtainable on a backend where both composites work.

### Confirmed by eye on Windows too, and how the capture was made honest

Our user looked at the window and saw the nine boxes, as on macOS. The control
matters more than the picture: with `FC_BGFX_READBACK=0` the same scene on
Vulkan comes up BLACK -- no boxes and no background, because at render cache
mode 3 Coin emits no per-frame geometry and `blit()` stands aside, so nothing
paints that widget at all and what shows is the widget's uninitialized FBO.
Losing the background as well as the geometry is the stronger control.

Two things about capturing it that cost time:

- **A screen capture photographs a screen RECTANGLE**, so anything on top of
  the window lands in the file. `SetForegroundWindow` from a background process
  is refused by Windows' foreground lock, and a bare capture then produced a
  sharp screenshot of an unrelated terminal saved under the name of a render
  capture. The capture now PROVES the window is foreground and refuses
  otherwise.
- **`PrintWindow` with `PW_RENDERFULLCONTENT` DOES capture the 3D view's GL
  content on Windows.** This is the same class of call as `QWidget::grab`,
  which section 10 records returning blank on macOS -- so it is not trusted on
  the strength of the API, it is trusted because the composite-OFF control
  comes back black through that same path while the ON run comes back with the
  scene. An instrument that discriminates between the two cases is seeing what
  differs between them. It needs no foreground, so it does not steal focus from
  someone using the machine.

## 12. Stage 2, RUN -- and the one composition API per window

Stage 2 had never been executed. Run 2026-09-09 on this box (Intel Iris Pro
6200, macOS 12, Qt 6.11.1), `FC_RENDER_RHI=1` with render cache 3 and type
`bgfx - Metal`, driving `scripts/composite_cost_probe.py`.

**Note on getting there.** Neither parameter is read from the configuration
at all. `RenderParams::selectRenderPath()`, called unconditionally from
`Application.cpp:2379` before anything reads them, forces render cache 3 and
sets the type to `preferredType()` -- the first registered backend whose name
starts with `bgfx`. So a session's render path is DECIDED at startup, not
configured, and the `Type` value in a `user.cfg` is an output of that decision
rather than an input to it.

What stopped stage 2 was therefore not configuration but two gates in the code.
`FC_RENDER_RHI=1` is required for the adoption block to run at all
(`QtRhi::warmupEnabled`). And before section 13, `bgfx - Metal` was registered
only under `FC_BGFX_METAL`, so on macOS `preferredType()` could only reach
`bgfx - OpenGL` -- which cannot run here, because `prepare()` finds GL 2.1
against a shader pack needing 3.1, sets `glUnsupported` and returns false. The
run below sets `FC_RENDER_RHI=1`, which happens to register Metal too.

### The ordering works

    Log: Init: Qt RHI is up on Metal; device 0x7f9a1fb27000, queue 0x7f9a202a38c0
    Log: Init: render backend 'bgfx - Metal' adopted a Metal device in 40 ms
    Log: Init: render backend 'bgfx - Metal' warmed up in 571 ms
         (context 1, device 0, programs 39, flush 531)

Adoption first at 40 ms; the widget warm-up after it reports `device 0`,
because `bgfx::init` was already done and it did only its remaining half. The
split section 9 describes holds exactly. The `SEPARATE QRhi` fallback never
fired.

### But `fromQt` does not mean what it was written to mean

One line earlier, Qt says:

    Wrn: The top-level window is already using another graphics API for
         composition, 'OpenGL' is not compatible with this widget

So Qt DID build a QRhi and it is NOT the window's. `WarmupSurface::fromQt`
was written to distinguish "the window's device" from "a device we made"; it
actually distinguishes "Qt made it" from "we made it", and there is a third
state -- Qt made it, for this widget alone, because the window was already
spoken for. Stage 2's ordering constraint is met either way. Stage 4's
shared-device requirement is NOT met, and not for the reason section 9
predicted: Qt's QRhi is up this early, it is simply the wrong one.

### The cause is ours, and the fix is not available

Control run, same everything, with a temporary gate skipping the
`GLSurfaceWarmup` `QOpenGLWidget` that `MainWindow`'s constructor creates
immediately BEFORE the RHI surface:

| run | composition | adoption | frames drawn | GL context failures |
| --- | --- | --- | --- | --- |
| with `GLSurfaceWarmup` | OpenGL | Metal, a widget-local QRhi | 6 reports, scene renders | 0 |
| without it | **Metal** | Metal, no complaint | **0** | **2497** |

Removing the GL widget does let the `QRhiWidget` take the window, and the
warning disappears. Then the real viewport arrives and Qt refuses IT:

    Wrn: The top-level window is not using OpenGL for composition,
         'Metal' is not compatible with QOpenGLWidget
    Wrn: No valid GL context found!            (x2497)

Nothing rendered at all.

**A Qt top-level window has exactly ONE composition API, and every RHI-backed
widget in it must agree.** The two configurations are the only two available:

- Window on OpenGL. `QuarterWidget`'s `CustomGLWidget` works, Coin draws, the
  readback composite puts bgfx's frame on screen -- and a Metal `QRhiWidget`
  gets a device of its own, so there is no shared device to hand a texture
  through. This is what ships today.
- Window on Metal. The `QRhiWidget` has the window's device -- and every
  `QOpenGLWidget` in the window is dead, starting with the viewport Coin draws
  through.

### What that does to stage 4

Stage 4 was listed as "unblocked for that scene class" after the Coin audit.
It is not independent work: **the viewport must stop being a `QOpenGLWidget`
before the window can be Metal, and Coin draws through that widget.** So stage
4 cannot land incrementally beside Coin the way the readback composite did. It
needs the scene class in section 8's audit to be drawn entirely by the backend
in a `QRhiWidget` viewport, with Coin's contribution to that window gone --
which couples stage 4 to the Coin retirement, and is why section 5 put it after
the audit rather than beside it.

The audit's scope limits are therefore stage 4's scope limits, restated as a
gate rather than a caveat: one scene class, no selection highlight, no section
planes, no shadows, no hidden-line.

### The readback composite, in a real session

From the same run, steady state at 1026x576:

    render readback composite (ms/frame): queue 0.00 | wait 0.00 | convert 0.00
        | upload 0.26 | quad 0.07 | total 0.33
        -- 160 frames, 160 landed, 0 stale, mean latency 2.0 frames
    render frame: 1026x576 frame 6.28ms gpu 2.96ms
        | cpu ours 5.11ms (bgfx::frame 4.16ms)

**0.33 ms**, against the 2.96 ms section 2 costed. Both numbers are right and
they measure different things: section 2 serialized deliberately, and this
viewport has 3.5x fewer pixels than the 1920x1080 in that table. `queue`,
`wait` and `convert` are all 0.00 with a mean latency of 2.0 frames and 0 stale
-- the ring is absorbing the copy exactly as designed, so the composite costs
about 5% of this frame rather than 18%. The readback cost that motivates Route
D is a 4K-and-serialized cost, not one visible at this size.


## 13. Metal is the default on macOS

Changed 2026-09-10, and it is one line: `bgfx - Metal` is registered in
`BGFXRendererLibP`'s constructor unconditionally, where it used to sit behind
`FC_BGFX_METAL`.

**Nothing else was needed, and the reason is worth stating because it inverts
the framing.** `RenderParams::selectRenderPath()` runs unconditionally from
`Application.cpp:2379`, before anything reads the parameters. It forces render
cache 3 and sets the type to `preferredType()` -- the first REGISTERED backend
whose name starts with `bgfx`. `typeMap` is a sorted map and `bgfx - Metal`
sorts before `bgfx - OpenGL`, so Metal wins here the moment it exists.

So macOS was never a different POLICY from the other platforms. They have
defaulted to bgfx all along; this box was the one whose only registered backend
could not run -- `prepare()` finds GL 2.1 against a shader pack needing 3.1,
sets `glUnsupported`, returns false, and the session falls back to the render
cache's own GL renderer. Every macOS session has been doing that silently. This
change does not promote macOS ahead of anyone; it stops macOS being the one
platform whose default is unreachable.

A first attempt added a `RendererFactory::resolveType()` that mapped
`"Default"` to a per-platform backend, threaded through both `warmup()`
overloads, `create()`, `setRendererType()`, `SceneServeSource` and
`ViewAreaCanvas::wanted()`. It was reverted unused: `selectRenderPath()`
already decides this, and two mechanisms settling the same question is a defect
waiting for a maintainer.

### Measured, both directions

Neutral probe -- a copy of `composite_cost_probe.py` with the two lines that
set `RenderCache` and `Type` removed, so the run observes what the
application chose rather than dictating it -- against a `user.cfg` holding
nothing but autosave, and with `FC_BGFX_METAL` and `FC_RENDER_RHI` unset:

| leg | warm-up | bgfx frames | verify |
| --- | --- | --- | --- |
| default | `bgfx - Metal` in 77 ms | 6 reports | `COMPOSITE DRAWS` x6 |
| `FC_BGFX_METAL=0` | none | 0 | GL 2.1 refusal, Coin draws |

The opt-out leg is the control that gives the first one its meaning: with Metal
unregistered, `preferredType()` can only reach `bgfx - OpenGL`, which logs
"is below the 3.1 this renderer's shaders need; drawing through the render cache
instead" -- exactly the behaviour every macOS session had before this change.
So `FC_BGFX_METAL=0` is a true restore, not merely a different failure.

### The caveat

Measured on ONE Mac: Intel Iris Pro 6200, macOS 12, Qt 6.11.1. Apple Silicon is
untested here. The failure mode on a machine this does not suit is the one above
-- `prepare()` fails, the renderer is null, Coin draws -- so the cost of being
wrong is a slower 3D view, not a broken one.
## 14. What the composite costs, measured (2026-09-09)

Section 2 priced a readback as a serialized transfer -- 2.42-2.51 ms at
1080p on this box -- and section 10 built the pipelined route on top of it.
This is what the finished route costs inside a real frame, measured on
`MiSTerFlat.FCStd` (17058 solids, 41259 draws, 1280x720) by running each
backend with the composite live and again with `FC_BGFX_READBACK=0` in the
SAME binary. Full method and the backend tables: `docs/RenderEngine.md` 7.10,
"The composite priced".

| Backend | composite off | composite live | price | what `screen` reports | unaccounted |
| --- | --- | --- | --- | --- | --- |
| Direct3D 11 | 85.83 | 88.00 | **+2.17** | 0.84 | 1.33 |
| Direct3D 12 | 88.43 | 95.52 | **+7.09** | 0.78 | 6.31 |
| Vulkan | 90.36 | 97.97 | **+7.61** | 1.23 | 6.38 |

Every figure is a measured leg, with the two discard legs excluded; the
live columns are pair means. One Vulkan leg reads about 6% high on terms
no backend can move, and dropping it puts Vulkan's price at +5.52 rather
than +7.61 -- either way, several times what Direct3D 11 pays.

**Three things follow, and two of them are warnings about our own
instrument.**

**The `screen` row is honest about its section and misleading as a total.**
It reports the upload and the quad, which it measures correctly at
0.78-1.23 ms. The rest of the price -- 1.3 ms on Direct3D 11, 6.3 on the
other two -- is inside `bgfx::frame`, where bgfx services the readback
itself. Anyone sizing Route A off the `screen` row alone will size it 3x to
9x light.

**`wait 0.00` is correct and proves nothing about cost.** The route reads a
frame late by design, so our code genuinely never blocks -- and the readback
still costs the frame. The counter answers "did WE stall", not "what did
this cost", and those separated the moment the route was pipelined.

**The price is strongly backend-specific, which is a Route D argument.**
Direct3D 11 pays 2.17 ms for the composite where Direct3D 12 pays 7.09 and
Vulkan 7.61. With it live, D3D11 is 8% ahead of both on a workload where
submission is a three-way tie (19.6-21.2 ms), so on Windows today the
readback -- not the API -- picks the winner. Route D removes that term
entirely rather than optimizing it, and the backends that Route A punishes
hardest are the two whose device adoption section 3 already examined.

The lag is unchanged from section 10 and is the cost that does not appear in
any millisecond column: 0 stale frames of 197-208 landed on every backend,
mean latency exactly 2.0 frames, so the screen trails the scene by about 180
ms on a model this size.

**! The binaries carried no `NDEBUG`** (`src/3rdParty/cycles` FORCEs the
global MSVC flag variables and its strings omitted it). That was fixed and
re-measured afterwards, and it moved nothing: `pre` came back identical to a
hundredth of a millisecond on two backends. So these are absolute frame times
as well as deltas. `docs/RenderEngine.md` 7.10 carries the numbers and
withdraws the earlier guess that asserts were inflating them.

## 15. Deferred readback: the GPU is no longer waited for every frame (698, 2026-12-19)

**What was wrong.** `bgfx::readTexture()` has always promised its data
two frames out -- it returns the frame number the data lands by -- and the
composite (section 10) reads a copy only once that frame has come. But every
bgfx backend waited for the GPU inside `readTexture()` anyway:

| Backend | where it waits (our fork, before 698) |
| --- | --- |
| Vulkan | `kick(true)`: `vkWaitForFences` on the submission holding the copy |
| Direct3D 11 | `Map(D3D11_MAP_READ)` on the staging texture right after the copy |
| Direct3D 12 | `finish()`: the queue drained |
| Metal | `kick(false, true)`: `waitUntilCompleted` |
| WebGPU | `kick()` then `wait()` |

The composite reads back every frame, so every frame waited for the GPU to
finish the frame it had just been handed, and no frame overlapped the next.
Section 14's "unaccounted" milliseconds inside `bgfx::frame` were this. It
costs little where the GPU finishes well inside the CPU's frame (+2.2 ms on
D3D11 there) and everything where it does not: on dell (RTX 3060) the
17800-object MiSTer spends 60 ms of GPU a frame, and `bgfx::frame` took
91-96 ms against 26 ms of submit. The earlier "Vulkan GPU +60%" reading
(memory and notes of 2026-12-19) was this wait seen through a frame timer
that the readback's submit splits; per pass the GPU cost is the same as GL.

**The design, one for every backend** (bgfx fork, branch
`fc-deferred-readback`):

- `RendererContextI::readTexture()` may only record and submit the copy and
  leave `_data` unwritten. `RendererContextI::finishReadbacks(bool land)`
  writes every pending read (waiting for the GPU where it must) or, with
  `land` false, drops them. Its default does nothing, so a backend that still
  writes the data inside `readTexture()` is correct unchanged.
- The common layer (`Context::renderFrame`) calls `finishReadbacks(true)`
  right after the NEXT frame's `submit()`. The data is therefore in place
  before `bgfx::frame()` returns the number `readTexture()` gave -- the
  contract is unchanged, so no caller changes. By then the GPU has had a
  whole frame of the application's CPU work to finish the copy, so the wait
  is normally none.
- `bgfx::readTextureWait()` is the blocking form for a caller that wants the
  pixels at the very next frame: the common layer calls `finishReadbacks(true)`
  right after executing it, and it returns one frame sooner than
  `readTexture()`. Picture captures use it (`BGFXView::readbackCapture`);
  the composite uses `readTexture()`.
- `FC_BGFX_READBACK_WAIT=1` makes every read wait, as before 698 -- the
  A/B switch for measuring.

**Porting a backend** is filling in those two functions: in `readTexture()`,
record the copy into a staging resource the backend owns, submit it without
waiting, and queue (staging, destination pointer, mip, completion token);
in `finishReadbacks()`, wait on each token, copy into the destination, free
the staging. Vulkan's token is the submission's fence (a reused fence stands
for a later submission on the same queue, so waiting on it is still enough).
The natural tokens elsewhere: a D3D11 event query issued after the copy and
`Map` only once it signals, or simply `Map` in `finishReadbacks()` with a
staging texture per pending read; a D3D12 fence value; Metal's command
buffer `waitUntilCompleted` moved into `finishReadbacks()` (or its completed
handler); WebGPU's `mapAsync`. Shutdown drops what is still pending: the
buffers may be gone.

**Measured** (dell, RTX 3060, 1920x1080, `render-bench.py` under
`gui-test.sh --vdesk`, `FC_BGFX_READBACK_SYNC=0` so every frame is
pipelined the way an animation's are; old = `FC_BGFX_READBACK_WAIT=1` in
the same binary, legs in mirrored order):

| ms per frame | old | new | GL (no readback) |
| --- | --- | --- | --- |
| MiSTer, 45945 draws: frame | 229-244 | 140-163 | 156-209 (noisy box) |
| MiSTer: bgfx::frame / its submit | 91-96 / 26-27 | 26-32 / 26-27 | 49-53 / 49 |
| 200 boxes, 415 draws: frame | 6.4-6.6 | 4.8-5.1 | 1.9 |

A frame that waits for its own copy (a still frame, the frame that settles a
run) still waits -- correctly; it gains a little (MiSTer 225 -> 191-205 ms)
because the wait now falls in the spin frame. On the small model GL stays
ahead: what is left there is the composite's fixed cost, mostly uploading a
1080p image every frame, which only zero-copy interop removes (section 12).

**Latency and correctness.** The composite still shows a copy only from the
frame bgfx promised it by, so what is on screen is unchanged by
construction: mean latency 2.0 frames and 0 stale frames, old and new, on
both models. A render dump taken through the deferred path is byte-identical
to the blocking one. After a pipelined camera run stops, the screen (read
through the shell's screenshot on `--vdesk`) matches a dump of the FINAL
camera, not the one before: mean channel difference 0.004 against 4.44
(ReadbackFrameMode 2) and 0.21 against 4.29 (mode 1), old and new alike.

Vulkan is ported. Direct3D 11 (the Windows default) is ported too: the
subresource is copied into a staging texture of the read's own and mapped in
`finishReadbacks()` (four kept for reuse; a 3D texture keeps the blocking
form); on the Windows box dumps are byte-identical old and new, a camera run
shows 102 frames, 0 stale, mean latency 2.0, and the view after a camera stop
holds the final camera's picture (698). Metal (the macOS default) is ported
too, on the Mac mini: `readTexture()` commits the managed texture's
synchronize without waiting, and `finishReadbacks()` waits on that command
buffer -- normally done by then -- and reads the bytes the frame after.
Shared storage (iOS, visionOS) is read live and still waits at once, as does
anything not managed. Direct3D 12 and WebGPU are next.

**A closed view lands its copies first (715, 2026-12-20).** The read is
written into the ring slot's buffer -- FreeCAD's memory, a member of the
view -- from inside a later `bgfx::frame()`. A frame that waits leaves
nothing pending, but a pipelined one (a spin, a camera animation) leaves
its last two copies in flight, and frames go on after the view dies: the
Direct3D 11 trim's own, right after a release (section 17), and every
other view's. A view closed while it spun therefore had its copies land in
freed memory, and on the copy route every such close crashed (Intel UHD
770, 32.0.101.7079; `GuiCloseViewWithReadbackInFlight`). `freeReadbackTargets()`
now runs the frames that land them before the buffers go, as a frame that
waits does (`syncReadback`'s loop and ceiling); a copy still pending past
the ceiling keeps its buffer, handed to the library until bgfx shuts down.
Landing was chosen over keeping every buffer alive because it needs no
bookkeeping of which frame frees what, and the trim runs a frame at that
moment anyway. The last view's close is not exposed either way: it shuts
bgfx down, which drops what is pending.

**The other readers (718, 2026-12-20).** Every other deferred read checked
the same way. The cull audit (Render/DebugCullAudit) reads its id image into
`idPixels`, a member of the renderer, two frames after the frame that asks;
a renderer closed in between had it land in freed memory on the next view's
frame. It was hidden wherever a frame lands it first -- the copy route's
ring (a waiting frame spins until its own copy lands; since 715 a closed
view lands its ring) and the Direct3D 11 trim inside the teardown -- and
exposed on the shared route and with no composite, with no trim
(`GuiCloseViewWithCullAuditInFlight` runs with `FC_BGFX_READBACK=0` and
`FC_BGFX_D3D11_TRIM=0`: the first close crashed, memCopy in
`finishReadbacks`). The renderer's `deinit()` now lands it before the view
goes, through the frame loop the ring uses
(`BGFXRendererLibP::landReads`), and parks the buffer past the ceiling
(`strandReadback`). Not exposed: the portable capture, whose read waits
(`readTextureWait`) and is written by the frame `render()` runs right after
asking, before it returns; Page2D's `renderToImage`, which runs frames
until its read's frame before returning; and bgfx's OpenGL backend, whose
reads are written at the frame that executes them.

## 16. Direct sharing: the Vulkan frame is not copied at all (2026-12-19)

Section 15 took the GPU wait out of a pipelined frame, but two costs were
left: every frame still uploaded a whole image (about 1.8 ms at 1080p), and a
frame that waits for its own copy -- a selection, an edit, the frame that
settles a camera run, in the default ReadbackFrameMode -- still waited for the
GPU on the CPU, which on MiSTer made such a frame 20-35% slower than on GL.
Both come from the copy itself. Where the backend can export a texture and
the widget's GL can import it on the same GPU, there is nothing to copy.

**The route.** The composite keeps its ring, its quad, its flip and its
clear (sections 2 and 10); only where the pixels come from changes:

- The ring's textures are created with `BGFX_TEXTURE_EXTERNAL_SHARED`
  instead of `BGFX_TEXTURE_READ_BACK`. The frame's finished image is blitted
  into one exactly as before.
- The first time a slot lands, `bgfx::getExternalTexture()` hands over
  descriptors for its memory and two semaphores, and the widget's context
  imports them (`GL_EXT_memory_object_fd`, `GL_EXT_semaphore_fd`): a GL
  texture over the same memory (`glTexStorageMem2DEXT`, optimal tiling,
  dedicated), and the semaphores.
- A slot has landed as soon as the frame that blitted into it has been
  submitted -- the frame `bgfx::frame()` just returned -- because GL waits
  for it on the GPU (`glWaitSemaphoreEXT` on `ready`, layout GENERAL) before
  the quad samples it. So nothing spins and the latency is 0 frames: what
  is drawn this frame is shown this frame.
- The slot shown stays held until a newer one is shown; then GL signals its
  `released` semaphore (and flushes, so that the signal is submitted before
  Vulkan can wait on it) and calls `bgfx::releaseExternalTexture()`; bgfx's
  next blit into it waits for that signal on the GPU. A landed slot that is
  not the newest is waited for and released at once: every signal of a
  binary semaphore is waited for exactly once.
- The two APIs must be on the same GPU: GL's `GL_DEVICE_UUID_EXT` list has to
  contain the device UUID bgfx reports. Anything that does not work -- no
  export capability, no GL extension, another GPU, an import error -- falls
  back to the copy for good, with one line in the log saying which route was
  taken and why ("render readback composite: ..."; a log line since register
  1153, not in the report view: a test hears it by `tests/gui/console_lines.py`).
  The composite's report
  line ends in `route shared`, `route copy` or `route mixed`.
- `FC_BGFX_READBACK_SHARE=0` keeps the copy (the A/B, and the way out if a
  driver misbehaves). `FC_BGFX_READBACK_VERIFY` and `FC_BGFX_READBACK_DELAY`
  also keep it: those instruments live on the upload.

**The bgfx side** (fork branch `fc-vk-gl-interop`, on `fc-deferred-readback`),
one shape in the common layer like section 15: `bgfx::ExternalTexture`,
`getExternalTexture()` and `releaseExternalTexture()`, with
`RendererContextI` defaults that export nothing. Vulkan implements it with
`VK_KHR_external_memory_fd` / `VK_KHR_external_semaphore_fd`: a dedicated
exportable allocation (freed, never recycled into bgfx's memory LRU), two
exportable semaphores, a release barrier to `VK_QUEUE_FAMILY_EXTERNAL` in
GENERAL plus the `ready` signal at the end of a submission that wrote the
texture, and the `released` wait plus an acquire barrier before the next use.
Ports are the same pattern with other handles: Direct3D 11 already creates
`BGFX_TEXTURE_EXTERNAL_SHARED` textures as shared resources, and GL opens
those with `WGL_NV_DX_interop2` (supported by AMD and Intel too); Metal and GL
share an IOSurface on macOS.

**Measured** (dell, RTX 3060, 1920x1080, vdesk, one binary, legs in mirrored
order: GL, shared pipelined, shared default, copy default, copy pipelined,
and back). "Pipelined" is `FC_BGFX_READBACK_SYNC=0`, a camera run's frames;
"default" is every bench frame waiting for its copy, the way a still redraw
does:

| ms per frame | GL | VK shared, pipelined | VK shared, default | VK copy, pipelined | VK copy, default |
| --- | --- | --- | --- | --- | --- |
| MiSTer, 45945 draws | 155.2 / 151.8 | 153.7 / 145.5 | 161.1 / 143.4 | 145.7 / 145.7 | 207.6 / 209.5 |
| 4000 boxes | 31.1 / 31.0 | 28.4 / 27.7 | 27.8 / 27.7 | 28.5 / 30.3 | 38.5 / 37.5 |

The composite's own cost goes from 1.8-1.9 ms to 0.05 ms (the quad), the
latency from 2.0 frames to 0, and 0 stale frames either way. The frame that
waits is no longer slower than one that does not: on MiSTer 143-161 ms
against 208-210 ms copied, which is GL's 152-155 within this box's noise.
On 4000 boxes Vulkan is now about 10% ahead of GL. The same session measured
GL against the copy alone (deferred readback) at 154-162 against 149
pipelined and 197-209 waiting.

**Correctness.** `GuiReadbackShare` (tests/gui/readback-share.py), on the
Vulkan backend wherever the widget's GL has both extensions: the route is
shared; a still view, the view after each of three new sizes, and the view
after a spin of pipelined frames stops each hold the backend's own picture
of that frame (mean channel difference 0.000 on dell), and after the spin
not the camera before it. It fails on the copy route (scored with
`FC_BGFX_READBACK_SHARE=0`) and says SKIP under xvfb, whose GL has no
`GL_EXT_semaphore_fd`. `GuiReadbackFrameMode` passes on both Vulkan routes;
with sharing even 'Wait' waits 0 ms, so its comparison between the modes is
made only on the copy.

Not exercised: the half-float ring. A colour-managed frame is encoded to
RGBA8 by the present pass before the copy, so the ring is RGBA16F only when
that target failed to allocate; the import then asks GL for `GL_RGBA16F`.

### The Linux default

With the sharing in, Vulkan is the default backend on Linux:
`RenderParams::preferredType()` lists it before OpenGL there, and
`BGFXRendererLibP`'s constructor registers it without `FC_BGFX_VULKAN`
(`FC_BGFX_VULKAN=0` unregisters it). It is the default only where the
sharing works, because the measurement above says Vulkan pays for itself
only then: on the copy route it waits a frame or shows two frames late.
So a Vulkan chosen by default -- `Render/Type` unset or "Default", which
`RenderParams::engineType()` tells the library through
`RendererFactory::setDefaultChoice()` -- steps down to OpenGL at startup
(`BGFXRendererLibP::prepare`, `declineVulkan`):

- before Vulkan comes up, when the library's GL context (which shares with
  every widget's, so it is on their GPU) lacks `GL_EXT_memory_object_fd` or
  `GL_EXT_semaphore_fd`, or `FC_BGFX_READBACK_SHARE=0` -- xvfb's llvmpipe
  is the first case;
- after it comes up, when `probeReadbackShare()` fails. That is the view's
  import done end to end on a 4x4 texture with the ring's flags: bgfx
  exports it, GL must drive the GPU whose UUID bgfx reports, and must
  import its memory and both semaphores without an error. A hybrid laptop
  whose GL is on the integrated GPU and whose Vulkan picked the discrete one
  stops here.
- And whoever chose it, when Vulkan does not come up at all: bgfx's own
  fallback is off for Vulkan, since it would retry the headless Init on a GL
  with no context.

Each step down is one console line, "render backend: Vulkan <why>; drawing
with OpenGL", and no dialog. From then on the default means OpenGL for the
process, and so does every request for Vulkan if it did not come up
(`effectiveType`), so a later view neither tears the device down to be
refused again nor warns that the type is locked. A Vulkan the user named in
the preferences is obeyed, at startup or chosen later in the session:
where it cannot share it runs on the copy route, as before. `GuiVulkanDefault_{default,novulkan,named,namedgl}`
claim the four cases; `novulkan` points the Vulkan loader at a driver
manifest that does not exist.

What the default costs elsewhere: the TechDraw page's vg composite needs the
device to be the Qt GL one (`RendererFactory::deviceSharesQtGL()`), so on a
Vulkan session a page takes the readback path that Windows' Direct3D 11
sessions already take.

And in GPU memory (RTX 3060, driver 595.99.02, 2026-12-20; the process's own
figure from `nvidia-smi -q -d PIDS`): a Vulkan session holds about 220 MiB
more than an OpenGL one with the same single view (404 against 184 MiB).
That is a fixed cost: the Vulkan device next to Qt's GL context, plus bgfx's
Vulkan cache of freed allocations, kept for reuse up to 128 MiB
(`BGFX_CONFIG_CACHED_DEVICE_MEMORY_ALLOCATIONS_SIZE`). Each further view
costs about the same on both (5 panes added: +25 MiB Vulkan, +24 MiB OpenGL;
about 17 frame buffers and 34 textures a view either way), and opening and
closing a view 40 times leaves both flat, sharing or copying alike. A probe
of this kind must close what it opens: `Std_ViewCreate` adds a pane to the
view area, and only `Std_ViewSplitClose` (or closing the whole window) takes
it away again -- views left open read as a leak of about 15 MiB a view.

## 17. Direct sharing on Direct3D 11 (2026-12-20)

Section 16's sharing, ported to the Windows default backend: bgfx fork
`fc-vk-gl-interop-d3d11` (the Direct3D 11 deferred readback of section 15
under it, so the copy it falls back to is the deferred one), FreeCAD's
import next to `interopImport` (`interopImportD3D11`). The ring, the quad,
the fall-back and the report line are section 16's.

**The routes,** in the order the first import tries them when both are
allowed:

- `FC_BGFX_READBACK_SHARE=nvdx` -- WGL_NV_DX_interop2 (NVIDIA, AMD and
  Intel all offer it). GL opens bgfx's texture by pointer on bgfx's device
  (`wglDXOpenDeviceNV`, `wglDXRegisterObjectNV`); locking a landed slot is
  the wait, unlocking the shown one when a newer one is shown is the
  release. bgfx's fences are not used and bgfx is not told.
- `FC_BGFX_READBACK_SHARE=memobj` -- GL_EXT_memory_object_win32: the
  texture's KMT handle imported as a D3D11 image (`glTexStorageMem2DEXT`
  over it), and two shared `ID3D11Fence`s imported as
  `GL_HANDLE_TYPE_D3D12_FENCE_EXT` semaphores. They count: GL waits for
  `ready` to reach the slot's write count, and its Mth release signals M,
  which bgfx's next blit into the texture waits for
  (`ID3D11DeviceContext4::Wait`).
- anything that does not work -- GL on another adapter (GL's
  `GL_DEVICE_LUID_EXT` against the one bgfx exports, or the device
  refusing to open), an extension or entry point missing, an import
  refused -- is the copy for good, with one line saying why.

**WGL_NV_DX_interop2 only on the pair it was proved on (714, 2026-12-20).**
GL_VENDOR containing NVIDIA and the Direct3D 11 adapter's vendor 0x10DE
(`bgfx::getCaps()->vendorId`); anything else -- the default included --
is the copy, with the one line naming both vendors, and the memory-object
route is not tried either. That line is no error, nothing having failed: it is
said at the renderer's log level, `FreeCAD.setLogLevel('Renderer', 'Log')`
(register 1018). On Intel's GL (UHD 770, 32.0.101.7079, GL and
Direct3D 11 both on that adapter) `wglDXOpenDeviceNV` did not refuse the
device as the extension says a driver does: it faulted inside the driver
(`igxelpicd64.dll`, reading 0) at the first import, every time. So no
driver that has not been proved is asked. A route named with
`FC_BGFX_READBACK_SHARE=memobj` is unchanged: where GL cannot import, it
says so and copies (Intel: `GL_INVALID_ENUM` on the memory). The check
sits after the adapters' (`GL_DEVICE_LUID_EXT`), so a GL on another GPU
than Direct3D 11 still says that first.

Fences, not a keyed mutex: a keyed mutex needs the texture created with
`D3D11_RESOURCE_MISC_SHARED_KEYEDMUTEX`, which every Direct3D use of it
must then acquire, WGL_NV_DX_interop2's included -- the two routes could no
longer share one texture. The fences wait on the GPU, like section 16's
semaphores, and need no creation flag; they need Direct3D 11.4
(`ID3D11Device5`), and without it the memory-object route is refused.

Size 0: a Direct3D 11 image's allocation is padded, and Direct3D 11 does
not say by how much. `glImportMemoryWin32HandleEXT` with width x height x
texel took the memory, and the texture over it was refused
(`GL_INVALID_VALUE`, 400x300 RGBA8: 480000 bytes refused, 589824 taken, as
was 0). bgfx exports `size` 0 for Direct3D 11, which GL takes as the
image's own.

**The bgfx side** (fork commit c4bded049): `ExternalTexture::Handle::D3D11Kmt`,
and two new fields, `native` (the `ID3D11Texture2D*`) and `deviceLuid`. A
2D `BGFX_TEXTURE_EXTERNAL_SHARED` texture gets its two fences at creation;
a blit into it waits for `released`, and the submission that wrote it
signals `ready` and flushes. `BGFX_CAPS_TEXTURE_EXTERNAL_SHARED` is set.

**`FC_BGFX_ADAPTER=0xVVVV[:0xDDDD]`,** a test switch and not a preference:
the adapter a headless backend creates its device on (bgfx::Init's
`vendorId`/`deviceId`), logged when used. It puts Direct3D 11 on the
integrated GPU of a hybrid laptop to prove the fall-back.

**Memory: a counter that only adds (706).** Windows' per-process counter
`GPU Process Memory(pid_*)\Dedicated Usage` -- the figure Task Manager shows
as a process's "Dedicated GPU memory" -- adds every GL open of a Direct3D 11
allocation (a `wglDXRegisterObjectNV`, a `glImportMemoryWin32HandleEXT`) and
never subtracts it. A sharing session's figure therefore climbs by a ring
each time a view opens or changes size, while the card's use does not. A
user or tester watching Task Manager will see FreeCAD's "Dedicated GPU
memory" grow with every view opened; it is not memory taken. What is taken
is the whole adapter's counter (`GPU Adapter Memory(*)\Dedicated Usage`),
DXGI's figure for the process (`IDXGIAdapter3::QueryVideoMemoryInfo`), or
nvidia-smi.

`GuiD3D11TrimAfterViewRelease` reads that per-process counter, and with
sharing on it reported +4.8 to +7.0 MiB an open on WGL_NV_DX_interop2 and
+13.8 on GL_EXT_memory_object_win32 (+0.08 copied); for a while that was
taken for a leak and sharing on Direct3D 11 was made opt-in. It is not one:

- `scripts/d3d11-gl-interop-leak.cpp` does a ring slot's life outside
  FreeCAD and reads all three measures. Every variant -- both routes, every
  release order, a context or a device a round, 40 frames a round -- shows
  the counter growing about a texture an import (two on the memory
  object), DXGI and the whole adapter flat. `--long 6000 nvdx` took the
  counter to 11676 MiB on an 8188 MiB card, with the whole adapter at
  1780.5 MiB from the first round to the last and nvidia-smi at 1760 ->
  1778. (Its one variant that keeps memory on every measure,
  unregistering and closing the interop device with no GL context
  current, FreeCAD does not do: WGL has the view's context current at each
  unregister and close, and the library's at each deferred delete.)
- FreeCAD, the row per route with nvidia-smi sampling every 2 s: the card
  traced the same plateau on nvdx, memobj and the copy (about 1830-1838 MiB,
  then 1804-1810 in the trimmed phase), flat over the 16 opens, where the
  counter claimed +110 and +220 MiB.
- A sharing-default session (WGL_NV_DX_interop2), against the same with
  the copy: 40 opens and closes of a box document, then one view resized in
  50 steps (the ring rebuilt at every size), every step a timer callback
  through the main loop, the live `Gui::View3DInventor` count back to its
  baseline (0) after every close. Over the 40 opens DXGI's figure for the
  process went 43.0 -> 40.2 MiB shared and 43.0 -> 42.4 copied, the whole
  adapter 1813.2 -> 1813.0 and 1813.1 -> 1815.1: under 0.1 MiB a view on
  every true measure, no linear growth, where the per-process counter
  climbed 46.6 -> 238.2 shared (+4.8 a view) and stayed flat copied. The
  resize raised both routes alike while it went on (DXGI 86 -> 329 shared,
  73 -> 356 copied: the old-size targets the driver keeps until the trim
  after a resize settles) and both came back once it settled and the view
  closed (48.4 and 51.0 MiB; the adapter 1821.2 and 1823.7).

  A probe that drives the opens from inside one callback with
  `processEvents()` measures something else: the closed views' deferred
  deletes never run in a nested loop, the views stay alive, and the whole
  adapter climbed +6.4 MiB a view on both routes. Count the live views.

The row measures the render targets a D3D11 driver keeps, which has nothing
to do with how the frame reaches the widget, so it is registered with
`FC_BGFX_READBACK_SHARE=0`, and says SKIP if run with a route named.

**Measured** (dwin, RTX 2000 Ada laptop, 596.71, hidden desktop, legs in
mirrored order; a route named in the shared legs):

| | copy | nvdx | memobj |
| --- | --- | --- | --- |
| route line | the copy | direct sharing (WGL_NV_DX_interop2) | direct sharing (GL_EXT_memory_object_win32) |
| composite, ms a frame (~100 pipelined frames) | 0.31-0.44 | 0.04 | 0.04 |
| latency, frames / stale | 2.0 / 0 | 0.0 / 0 | 0.0 / 0 |
| render dumps | | byte-identical to the copy's | byte-identical to the copy's |
| camera stop (held vs final / vs before) | 0.0000 / 6.78 | 0.0000 / 6.78 | 0.0000 / 6.78 |
| per-process counter, MiB an open (not memory taken) | +0.08 | +4.8 to +7.0 | +13.8 |
| nvidia-smi over 16 opens | flat | flat | flat |

On the Intel (`FC_BGFX_ADAPTER=0x8086`, nvdx named): the copy, one line
("GL runs on another GPU than Direct3D 11 (their adapter LUIDs differ)"),
and the view holds the backend's picture (0.000). Its dumps are not
byte-comparable with NVIDIA's: another GPU, and the fall-back's warning
opens the Report view, which takes 24 px from the 3D view.

**Correctness.** `GuiReadbackShare` on Windows: with no route named the
composite shares (WGL_NV_DX_interop2 here); `_nvdx` and `_memobj` claim the
shared route and the route line naming it; all three hold the backend's
own picture still, after three new sizes and after a stopped spin (0.000);
`_otheradapter` claims the copy with one line and the same pictures (SKIP
where both land on one adapter, or the copy is named).

## 18. Direct sharing on Metal (2026-12-20)

Section 16's sharing, on the macOS default backend: bgfx fork
`fc-vk-gl-interop-metal` (Metal's deferred readback of section 15 under it,
so the copy it falls back to is the deferred one), FreeCAD's import next to
`interopImport` (`interopImportMetal`). The ring, the quad's place, the
fall-back and the report line are section 16's.

**The route.** Metal exports no memory handle GL can import, and macOS GL
has neither `GL_EXT_memory_object` nor `GL_EXT_semaphore`. What the two
APIs do share is an IOSurface:

- bgfx makes a `BGFX_TEXTURE_EXTERNAL_SHARED` 2D texture in a new IOSurface
  (`MTLDevice newTextureWithDescriptor:iosurface:plane:`, shared storage
  where memory is unified, managed otherwise), with two `MTLSharedEvent`s.
  `getExternalTexture()` hands over new references to all three
  (`ExternalTexture::Handle::IOSurface`: `memory` the `IOSurfaceRef`,
  `ready` and `released` the events, `deviceLuid` the device's
  `registryID`); the caller `CFRelease`s them.
- The widget's GL opens the IOSurface as a rectangle texture
  (`CGLTexImageIOSurface2D` on `GL_TEXTURE_RECTANGLE_ARB`), so the quad
  samples it in texels.
- The events count, as Direct3D 11's fences do (section 17). The frame's
  command buffer signals `ready` with N after the Nth write. GL cannot wait
  on a Metal event, so the CPU does: `interopWait` reads `signaledValue`
  until it reaches the slot's write count. That is the frame just
  submitted, so the latency is still 0 frames.
- Releasing a slot: the quad that drew it set a GL fence (`GL_APPLE_fence`),
  and the release waits for that fence (a frame later it has long passed),
  sets `released` to M with the Mth release, then calls
  `bgfx::releaseExternalTexture()`. bgfx's next blit into the texture waits
  for M on the GPU (`encodeWaitForEvent`). The value is set before bgfx
  counts the release, so that wait never waits on the CPU.

**8-bit frames come in as BGRA.** `CGLTexImageIOSurface2D` refuses an
8-bit IOSurface as `GL_RGBA` / `GL_UNSIGNED_BYTE` (`kCGLBadValue`), and takes
it only as `GL_BGRA` / `GL_UNSIGNED_INT_8_8_8_8_REV`. The bytes are bgfx's
RGBA, so red and blue arrive swapped. The fixes that come to mind do not
exist here:
- The legacy profile Coin needs has no texture swizzle
  (`GL_ARB_texture_swizzle` is not listed, and the parameter is
  `GL_INVALID_ENUM`).
- A Metal blit cannot copy between RGBA8 and BGRA8.

So the quad samples an 8-bit slot through a fragment-only GLSL 1.20 program
that reads `.bgra` (`readbackBgraProg`); the vertex stage stays
fixed-function like the rest of the quad. The half-float ring (an HDR scene
with no output transform, e.g. under a debug view mode) is taken as
`GL_RGBA16F_ARB` / `GL_RGBA` / `GL_HALF_FLOAT_ARB` and needs nothing.

**Only on the pair it was proved on**, Apple's GL on Apple silicon (an M2,
macOS 13.4): GL_VENDOR "Apple" and a GL_RENDERER starting "Apple M". The
714 lesson holds: a driver nobody has proved is not asked. Anywhere else (an
Intel or AMD Mac) the composite copies, and its one line names the pair. On
the pair, GL and Metal must also report the same GPU. The GL side is the
current renderer's `kCGLRPRegistryIDLow`/`High` (`CGLDescribeRenderer`),
which has to equal `MTLDevice.registryID`. A failed import falls back to the
copy for good, as everywhere.

`scripts/metal-gl-iosurface-probe.mm` asks all of this outside FreeCAD,
with no window. Metal blits a new picture into the IOSurface each round,
and GL draws it into an FBO and reads that back. On the M2 the RGBA8 route
(sampled `.bgra`) and the RGBA16F route were byte-exact over 48 rounds; the
CPU wait for `ready` was about 0.3 ms a round, GL's fence 0.2 ms.

**Measured** (the mini, Apple M2, macOS 13.4, Qt 6.11.1):

| | copy | shared |
| --- | --- | --- |
| route line | the copy | direct sharing (IOSurface), no copy |
| composite, ms a frame | 0.29-2.44 | 0.04-0.22 |
| latency, frames / stale | 2.0 / 1-2 a run | 0.0 / 0 |
| `GuiReadbackShare` pictures | | PNGs byte-identical to the copy's, RGBA8 and RGBA16F |
| camera stop (held vs final / vs before) | 0.000 / 14.705 | 0.000 / 14.705 |
| p14 page renderer, big drawing, pan median | 7.2-7.4 ms | 7.3-7.6 ms |

The page renderer's numbers do not move. Its frame cost lies elsewhere,
and the composite was never most of it.

**Correctness.** `GuiReadbackShare` on macOS claims the shared route and
the IOSurface route line, and holds the backend's own picture (0.000) still,
after three new sizes, and after a stopped spin. Off the proven pair it
claims the copy with one line. Before the port the route claims fail ("the
copy (this backend cannot export a texture)") and the pictures hold. Under
guard malloc (`libgmalloc`, `MallocScribble=1`) the row passes, and so does
715's close-while-spinning probe on the shared ring (20 of 20 closes, the
process living). `GuiCloseViewWithReadbackInFlight`, `GuiReadbackFrameMode`
and `GuiTwelveViewsDraw` pass with sharing on.
