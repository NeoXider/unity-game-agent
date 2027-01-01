# Libraries setup — how to add (for agent)

Instructions for the agent: how to add commonly used libraries to a Unity project. **Full install list** — step by step below.

---

## Discover before installing

Discover existing project packages first. Use the [new-game baseline](new-game-setup.md)
when starting a Unity game. Add further dependencies for a concrete feature, user request or
approved plan item.

Also discover ready solutions before building custom systems. Check Unity built-ins, official samples, maintained UPM/GitHub packages, open-source Unity games or feature slices, Asset Store packages, reusable asset packs, shipped game references, tutorials, talks, and technical breakdowns. Prefer reuse or a thin adapter when it is smaller and safer than custom code.

Classify each candidate as `direct reuse`, `adapt`, or `reference-only`. Directly import/copy when the source is usable for the project; otherwise use it to understand behavior, APIs, data layout, architecture, tuning, and edge cases, then reimplement the logic independently. If the user explicitly asks for a from-scratch implementation, do not import external code/assets; use references only to validate behavior and edge cases.

**New-game baseline:** **UniTask** for timers, scene loads and operation chains.

**Common candidates (install only when needed):**
- **DOTween** — tweens; if no Asset Store access, note in DEV_STATE and use Animator/code where tweens are needed.
- **Newtonsoft.Json** — JSON saves, configs, API data; Unity package `com.unity.nuget.newtonsoft-json`.

**As needed (per task / GAME_DESIGN / DEV_CONFIG):**
- **Unity Localization** — only if multiple languages are required.
- **Input System** — the default for new mobile projects (Active Input Handling = Input System only);
  switching an existing project: [input-system.md](input-system.md).
- Rest (VContainer, Cinemachine) — only when explicitly required.

### Proven mobile casual stack

What a shipped casual puzzle used, and why each piece earned its place. Install only what the game
needs; check `manifest.json` and `Assets/Plugins` first.

| Need | Package | Source |
|---|---|---|
| Pages, audio, save, economy, fly animations, haptics wrapper | NeoxiderTools `com.neoxider.tools` (+ NeoxiderPages sample) | `https://github.com/NeoXider/NeoxiderTools.git?path=Assets/Neoxider#<commit>` — pin a commit |
| Tweens (entrances, presses, flights) | DOTween | Asset Store / site (see below) |
| Async flows | UniTask `com.cysharp.unitask` | git URL below |
| UI filters, transitions | UIEffect `com.coffee.ui-effect` | `https://github.com/mob-sakai/UIEffect.git?path=Packages/src` |
| Particles in Canvas, coin attractors | ParticleEffectForUGUI `com.coffee.ui-particle` | `https://github.com/mob-sakai/ParticleEffectForUGUI.git#4.13.1` |
| Shine / glow on monetisation buttons | Sprite Shaders Ultimate (paid) | only if already owned; see [shaders-and-vfx.md](shaders-and-vfx.md) |
| Vibration iOS + Android | MobileHapticFeedback `com.tsyk5.mobilehapticfeedback` | `https://github.com/tsyk5/MobileHapticFeedback.git?path=package/com.tsyk5.mobilehapticfeedback` |
| JSON saves/configs | Newtonsoft `com.unity.nuget.newtonsoft-json` | Unity registry |
| New input | Input System `com.unity.inputsystem` | Unity registry |
| Editor automation | Unity MCP (`com.coplaydev.unity-mcp` or the project's bridge) | [../mcp-commands.md](../mcp-commands.md) |

Audio is generated or sourced, not a package: [audio.md](audio.md). Motion and reveal order:
[ui-motion-and-monetization.md](ui-motion-and-monetization.md). Build size: [mobile-build-and-size.md](mobile-build-and-size.md).

A plugin that throws on editor start (e.g. a debug console incompatible with the installed TMP) and
is not used by any scene should be removed, with the owner's agreement — it pollutes every console
baseline.

Check **Packages/manifest.json** and **Assets**: if a package is already present — do not add again. After install record in `Docs/DEV_LOG/` or `Docs/AGENT_MEMORY.md`.

---

## UniTask (Cysharp)

**Purpose:** async/await for Unity, no allocation, cancellation, await for AsyncOperation and coroutines. Recommended for delays, scene load, operation chains.

### How to add

**Option 1: Package Manager (recommended)**

1. In Unity: **Window → Package Manager**.
2. **+** (Add) → **Add package from git URL...**.
3. Paste URL:
   ```
   https://github.com/Cysharp/UniTask.git?path=src/UniTask/Assets/Plugins/UniTask#2.5.11
   ```
4. **Add**. Wait for import.

**Option 2: manifest.json (if editing files directly)**

In `Packages/manifest.json`, inside `dependencies` add (with comma after previous entry):

```json
"com.cysharp.unitask": "https://github.com/Cysharp/UniTask.git?path=src/UniTask/Assets/Plugins/UniTask#2.5.11"
```

Save and let Unity resolve the package and regenerate `Packages/packages-lock.json`.
Keep an existing compatible project pin. For a different Unity version, verify package
compatibility before changing the pin.

**Requirements:** Git installed. Unity 2018.4+.

**Verify:** Package Manager shows the resolved package and scripts compile. Add an `asmdef`
reference to `UniTask` when a game assembly uses `Cysharp.Threading.Tasks`.

**Docs:** [Install from Git](https://github.com/Cysharp/UniTask#install-via-git-url), [UniTask 2.5.11](https://github.com/Cysharp/UniTask/releases/tag/2.5.11).

---

## DOTween (Demigiant)

**Purpose:** tweens for transform, UI, arbitrary values. Quick animation setup without Animator.

### How to add

DOTween is distributed via **Asset Store** and developer site; no official UPM from Demigiant.

**Option 1: Asset Store**

1. [DOTween (HOTween v2) on Asset Store](https://assetstore.unity.com/packages/tools/animation/dotween-hotween-v2-27676).
2. Add to cart / get (free version available).
3. Unity: **Window → Package Manager** → **My Assets** (or **Asset Store**) → find DOTween → **Download** / **Import**.
4. Import into project.
5. After first import: **Tools → Demigiant → DOTween Utility Panel** → **Setup** (select modules: Unity, TextMeshPro, 2D etc.) → Apply.

**Option 2: Developer site**

1. Go to [dotween.demigiant.com](https://dotween.demigiant.com/download.php).
2. Download latest **DOTween*.unitypackage**.
3. Unity: **Assets → Import Package → Custom Package** → select .unitypackage → **Import**.
4. After import: **Tools → Demigiant → DOTween Utility Panel** → **Setup** (select modules) → **Apply**.

**Verify:** e.g. `transform.DOMove(...)` with `using DG.Tweening;`.

**Docs:** [DOTween Documentation](https://dotween.demigiant.com/documentation.php).

---

## Newtonsoft.Json (Json.NET)

**Purpose:** JSON serialize/deserialize — saves, config load, API responses. Often already in project or needed for first save feature.

### How to add

**Unity 2022+ (official Unity package)**

1. **Window → Package Manager**.
2. **+** → **Add package by name...**.
3. Package name: `com.unity.nuget.newtonsoft-json`.
4. **Add**.

**manifest.json:** in `dependencies` add:
```json
"com.unity.nuget.newtonsoft-json": "3.2.2"
```
(or current version from Unity package list.)

**Verify:** `using Newtonsoft.Json;` (e.g. `JsonConvert.SerializeObject`, `JsonConvert.DeserializeObject`).

---

## Unity Localization (as needed)

**Purpose:** localization — string tables, keys, text by language. Built-in Unity package.

### How to add

1. **Window → Package Manager**.
2. **+** → **Add package by name...**.
3. Name: `com.unity.localization`.
4. **Add**.

Then create Tables, keys, assign locales. Docs: [Unity Localization](https://docs.unity3d.com/Packages/com.unity.localization@1.0/manual/index.html). Add only if GAME_DESIGN or user request requires multiple languages.

---

## uGUI effect packages (mob-sakai, MIT)

Evaluate these **before writing any custom uGUI effect**. What each one does, its components, and its
limits: [../project-profiles/plain-ugui.md](../project-profiles/plain-ugui.md) → "Ready uGUI effect
packages".

| Package | Id | Repo |
|---|---|---|
| ParticleEffectForUGUI | `com.coffee.ui-particle` | `https://github.com/mob-sakai/ParticleEffectForUGUI` |
| SoftMaskForUGUI | `com.coffee.softmask-for-ugui` | `https://github.com/mob-sakai/SoftMaskForUGUI` |
| UIEffect | `com.coffee.ui-effect` | `https://github.com/mob-sakai/UIEffect` |

### How to add

**Option 1: git URL** — Package Manager → **+** → *Add package from git URL*, or add the dependency to
`Packages/manifest.json`. Use the exact URL from the repo's README (SoftMask and UIEffect are published
from a subfolder: `https://github.com/mob-sakai/<Repo>.git?path=Packages/src`). Requires Git installed.
Pin a tag (`#4.13.0`) rather than tracking the default branch.

**Option 2: OpenUPM** — needs a scoped registry once in `Packages/manifest.json`:

```json
"scopedRegistries": [
  { "name": "package.openupm.com", "url": "https://package.openupm.com", "scopes": ["com.coffee"] }
]
```

then add `"com.coffee.ui-particle": "<version>"` to `dependencies`. Do not hand-edit
`Packages/packages-lock.json`; Unity regenerates it on resolve.

**After install:** SoftMask and UIEffect require their shader variants to be registered in Project
Settings, otherwise effects work in the editor and break in the build. Verify in a build, not only in
Play Mode.

---

## Other (as needed)

- **VContainer / Zenject** — DI for large projects (Pro mode). Install only when architecture clearly needs IoC. VContainer: UPM/Git; Zenject (Extenject): Asset Store or [GitHub](https://github.com/Mathijs-Bakker/Extenject).
- **Cinemachine** — camera (follow, virtual cameras). Built-in: `com.unity.cinemachine`. Add when advanced camera is needed.
- **Input System** — new input. Built-in: `com.unity.inputsystem`. Default for mobile; switching and Android Back: [input-system.md](input-system.md).

---

## Porting a purchased plugin from another project

Copy plugin DLLs, **not their `.dll.meta` files**, between projects on different Unity versions. An old
`PluginImporter` `serializedVersion` (1 where Unity 6.3+ needs 2) throws inside
`GetPrecompiledAssemblies` and blocks **all** script compilation. The symptom misleads: the MCP bridge is
C# too, so it never compiles, and the failure looks like "MCP is broken / no Unity instances". Grep
`Logs/Editor.log` for `below the supported minimum`; delete the stale `.dll.meta` files and let Unity
regenerate them.

---

## For the agent

- Before adding a library check **Packages/manifest.json** and **Assets** — it may already be installed.
- After adding any library from this file record in iteration file (`Docs/DEV_LOG/`) or `Docs/AGENT_MEMORY.md` so it is not added again.
- After the new-game baseline, add dependencies for a concrete need. Common cases are Newtonsoft for saves, DOTween for tweens, and Localization for multiple languages. Follow explicit package choices.
