# UI Screenshot Evidence That Does Not Lie

Screenshots are the main evidence for `ScreenshotOnly` and for every UI acceptance round. A capture
harness that quietly changes rendering conditions produces evidence that is worse than none: it looks
like proof while hiding the defect. This file is the canon for capturing and for reading UI evidence.

## The failure this prevents

A capture harness forced `canvas.scaleFactor` and rendered at its own resolution. Every acceptance
screenshot looked correct for weeks. On device, the startup pages occupied **34 % of screen width
instead of 86 %** — they had been authored in a mockup-sized reference resolution, and the forced
scale factor masked it in every single screenshot.

**Rule: never force `scaleFactor`, never render at a resolution the player never sees, never
super-size.** Capture exactly what the player gets.

## Capture method

Read the intended view from each profile. Use **Device Simulator** for a
simulated notch and safe area. Use **GameView** for profiles that explicitly
require the ordinary game view. Do not assume a previous QA attempt restored
the right window. A simulator capture does not establish physical device behavior.

Before starting Test Runner, verify `UnityEditor.PlayModeWindow.GetViewType()`
against the intended profile in the owned, visible editor. Switch deliberately
and wait for a repaint, then check the actual view, GameView dimensions and
safe-area insets. Reacquire the view after a switch rather than reusing the old
window object. Record a wrong view as a setup failure and retry only affected
cases. Restore the prior view and zoom when done. Never take focus from an
unrelated project.

- `UnityEditor.PlayModeWindow.SetViewType(PlayModeWindow.PlayModeViewTypes.SimulatorView)` is public
  API and switches the view.
- Selecting the device needs reflection: `SimulatorWindow` → `m_Main` → `deviceIndex`.
- `ScreenCapture.CaptureScreenshot` / `ReadPixels` read the render target, so the cosmetic device
  bezel is **not** in the image. A frameless capture is correct, not a mistake.
- Verify each written file by parsing the PNG `IHDR` for real width/height. A file that exists is not
  a file at the resolution you asked for.

Compare actual capture dimensions against [the planned profiles](ui-review.md). A screenshot
from Game view can document a specific state. Label it accurately and leave device or safe-area
claims unverified until the corresponding target is exercised.

### Resolutions

Shoot the primary device plus the extremes of the aspect range. For portrait mobile: a notched phone
(e.g. `1170 x 2532`, top inset 141, bottom 102), the plain portrait reference (`1080 x 1920`), and a
tablet (`1536 x 2048`) — tablets break adaptive layouts far more often than phones.

### When a profile does not exist

There may be no built-in 16:9 profile, and custom `.device` assets are **not** picked up by
`DeviceLoader.LoadDevices()` in current Unity versions — a hand-written `.device` file parses into an
empty `DeviceInfo`. Workaround: clone an existing `DeviceInfoAsset` **in memory**, override
`width` / `height` / `safeArea`, and inject it into the simulator's device list (the `devices`
property is read-only; assign the private backing field).

Two obligations follow:

1. Restore the real list afterwards (`DeviceLoader.LoadDevices()`) and reset the device index.
2. **State in the report that the synthetic profile has no insets**, so nobody believes those frames
   proved notch safety. They did not.

## Capture orientation

`ScreenCapture.CaptureScreenshotIntoRenderTexture` returns the frame vertically flipped on graphics APIs where `SystemInfo.graphicsUVStartsAtTop` is true (Direct3D, Metal, Vulkan); `ScreenCapture.CaptureScreenshot` and `CaptureScreenshotAsTexture` are upright. Flip the render texture before `ReadPixels` when that flag is set: Blit it to a temporary with scale `(1, -1)` and offset `(0, 1)`, then Blit back. Open one saved frame and look at it: an upside-down frame still passes size, luma and "not blank" checks, so only a look catches it.

## Reading the evidence

Visual claims must be measured, not eyeballed. Two concrete misreadings from one session:

- "The disabled button looks just as bright as the enabled one." Pixel sampling showed channel ratios
  of `0.72 / 0.76` — exactly the configured disabled tint. The claim was false.
- "The slider handle is twice the mockup size." Measured: mockup ≈ 81 px, build ≈ 95 px — a 15 %
  difference, and the fix magnitude derived from the wrong claim would have been wrong too.

Before reporting a visual defect, produce a number: sampled pixel values, measured screen rects, or
glyph bounds. Compare against the mockup **scaled to the same width** — comparing a `390`-wide export
to a `1170`-wide capture without normalising is the most common source of bogus findings.

## Agents and screenshots

- **Never read PNGs back into an agent's context.** A capture agent that loads its own screenshots
  stalls and dies; the coordinator reads images, the capture agent writes files and reports numbers.
- A capture agent that cannot see pixels must say so, and must not claim mockup similarity it could
  not check. Instrumental measurements and visual comparison are different evidence.

## One editor, one driver

A Unity editor is a single-writer resource. Two agents driving it will switch scenes and toggle Play
Mode under each other, and every screenshot taken during the overlap is of an unknown state.

- Serialise captures: in a [shared-editor session](shared-editor.md) an edit-mode capture needs the
  focus token, a Play Mode capture happens inside your hot session, and files go outside `Assets/`
  (a capture saved under `Assets/` triggers an import). Without a broker, one agent drives the Editor
  at a time, batched by page group. Independent [workspaces](parallel-editors.md) may capture in
  parallel with their own Editor and pinned MCP instance; never select another workspace's Editor.
- Scene mutation and `SaveScene` **fail during Play Mode** ("cannot be used during play mode"), and
  edits applied in Play Mode are discarded on exit. Read the editor state before editing.
- Require every editor agent to exit Play Mode and restore any device/profile it changed. A left-on
  Play Mode blocks the next agent and burns wall-clock time silently.
- Watch progress externally (a stall signal on the output folder), so a dead agent is noticed in
  minutes rather than after a timeout. Track the **newest write time**, not the file count: a
  re-shoot overwrites existing files, so a counter sits still while the work runs fine and cries
  "stalled" at a healthy agent. A progress signal that can look plausible while being wrong is
  worse than none.

## Editor side effects to audit afterwards

Record dirty files before the run. Compare status and diffs afterwards. Restore only confirmed
test-generated changes whose prior contents are known. Preserve pre-existing edits. Check these common changes.

- `ProjectSettings/UnityConnectSettings.asset` — analytics `m_Enabled` flips `0 → 1`.
- TMP fallback font asset lists getting cleared.
- `EditorSettings.asset` — `m_EnterPlayModeOptions` changing under you.
- New `.slnx` / `.vsconfig` / IDE files — add to `.gitignore` rather than committing.

## Placeholder naming

Objects named `*_Placeholder_MissingArt` that have since received real art cause a false alarm in
every acceptance round. Audit them by resolving the sprite guid, rename once the art lands, and keep
the name in a single const if a builder recreates the object.
