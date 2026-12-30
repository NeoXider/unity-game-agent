# Capture a completed GameView frame

Copy [EndOfFrameCapture.cs](EndOfFrameCapture.cs) into the game's Play Mode
test assembly. The helper is Editor-only and uses built-in Unity modules
and .NET APIs. Keep GameView visible and playing. Batch mode is unsupported.
Use a fresh output directory under the review run, outside Assets.

Freeze the exact subject and phase in the [UI review](ui-review.md#edge-and-text-regressions).
Merge these fields into the planned state, using the game's full hierarchy
path and overlay patterns. Keep the existing art, controls and route checks.

```json
{
  "id": "contact",
  "frame_sync": true,
  "shadow_probes": [
    {"path": "Root/Tile_x0031_/Shadow", "phase": "contact", "overlays": ["*/Wave*/Flash*"]}
  ]
}
```

This example uses the project's existing uGUI images. Supply a function
that observes the actual motion phase and enumerate all relevant images,
including repeated flashes and foreground sprites.

```csharp
using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using UnityEngine.UI;
using UnityGameAgent.Tests;

// Inside the Play Mode fixture.
IEnumerator Record(string run, string sha, Image expectedShadow, Func<string> phase,
                   Func<IEnumerable<Image>> images, Action<int> recordFrame)
{
    const string subject = "Root/Tile_x0031_/Shadow";
    var shot = new EndOfFrameCapture(Path.Combine(run, "contact.png"),
        1080, 1920, "contact", "gameview-phone", sha);
    yield return shot.Run(frame =>
    {
        var data = new EndOfFrameCapture.Geometry();
        string observed = phase();
        if (observed != "contact") throw new InvalidOperationException("Missed contact");
        data.Add("motionPhase", observed);
        bool found = false;
        foreach (var image in images())
        {
            if (!image || !image.isActiveAndEnabled || image.color.a <= 0) continue;
            var renderer = image.canvasRenderer;
            if (renderer.cull || renderer.GetAlpha() <= 0 || renderer.GetInheritedAlpha() <= 0) continue;
            string key = data.AddSprite(renderer, image.overrideSprite);
            if (image == expectedShadow && key == subject) found = true;
        }
        if (!found) throw new InvalidOperationException("Missing expected shadow " + subject);
        return data;
    });
    if (shot.Frame < 0) throw new InvalidOperationException("Capture did not complete");
    recordFrame(shot.Frame);
}
```

In the manifest use that integer `frame`, `image: "contact.png"` and
`measurements: "contact.json"` relative to the manifest. The sidecar includes
`state`, `profile`, `revision`, `size`, `frame` and the verified lowercase
`pngSha256`. Keep the original bytes. File creation is exclusive. Wait for
success before consuming either file. Never reuse a previous run after failure.

- For an exact event, start `shot.Run(measure, expectedFrame)` on a live
  MonoBehaviour before end of that frame. Use a bounded test timeout.
  Keep the callback read-only. Do not advance animation, rebuild the canvas,
  force a render or write a second capture. An unfocused view can stall.
- `AddSprite` records the projected mesh bounds in bottom-left screen pixels
  as `ink`, the atlas rectangle `source` as x, y, width, height, the texture
  name, renderer ID and integer `absoluteDepth` as `drawOrder`. It returns
  the unique key. Repeated paths become `PearlWave[1]/Flash` or
  `Tile[1]/Shadow`. Keep enumeration stable across runs and confirm the ID.
- For packed sprites, custom meshes or world-space UI use `AddVisual` with
  independently measured values. Only mark an unclipped, axis-aligned,
  fully opaque simple projection as `opaqueSprite`. For alpha checks supply
  `data.Add("shadowLayers", new Dictionary<string, string> { ["Atlas"] = "frames/Atlas.png" });`
  with the actual RGBA evidence. Include cutout or interaction fields via
  `Add` when needed. A matching hash cannot resolve an obscured shadow.

For a key-preservation regression, include both `Tile1` and the literal
`Tile_x0031_` under `Root` in an isolated test. Check the saved sidecar.

```python
import json
from pathlib import Path
data = json.loads(Path("contact.json").read_text(encoding="utf-8-sig"))
a, b = "Root/Tile1/Shadow", "Root/Tile_x0031_/Shadow"
assert data[a]["path"] == a and data[b]["path"] == b and data[a]["id"] != data[b]["id"]
```
