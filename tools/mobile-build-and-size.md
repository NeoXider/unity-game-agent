# Mobile build, texture size, and sprite atlases

Measured on a portrait casual game with 1290×2796 art: **APK 166 MB → 64 MB** from compression and
atlases alone, no art removed. Do this before the first build handed to the owner.

## Deliver a signed QA build through LogicAtlas

Before an **authorized** build, verify that independent Unity QA covers
the exact clean Git revision. Confirm the task, the active lease, free space
on each volume and capacity for the new APK or the server's replacement path.
The extra audit slot belongs to the reviewer. Keep the reports, review decisions
and provenance needed for recovery.

Check the Android delivery format and size against the latest owner decision.
If the tracked specification still names AAB or an older limit, record the
current decision in the task and synchronize the specification at the next
authorized source revision. Keep a candidate on its approved revision while
its independent review is in progress.

When a child Unity review has passed and the parent APK queue is idle, check
the full SHA against the official approval on the final delivery card. Use the
matching installation's LogicAtlas module in the authenticated runner.

```powershell
python -B tools/android-qa-export.py --studio-android "$atlasSrc/studio_android.py" clearance $deliveryTaskId $queuedSha
```

In another session add `--history` with that card's full authorized history
response. A match from a snapshot describes that board revision. A different
or missing approval calls for the existing independent QA route on the final
delivery card. Recheck the affected cases and approved scope before requesting
the current review. The diagnostic leaves the queue, local checkout and
approval unchanged.

Prefer the installation's signed-in delivery CLI for the upload. It uses
binary chunks sized by the server and checks the returned digest and size.
A 79,148,369-byte test buffer took 19 data chunks at 4 MiB, versus 403 at
the 192 KiB MCP file limit. This measures request count only. Initialization,
finish and download are separate. Use MCP for the card, permissions, receipt
and any required read confirmation. Keep file bytes out of model context.

For a **new** Android export use the matching installation's
`src/studio_android.py` and `src/studio_delivery.py`. Read
`docs/work-orchestration.md` in that installation. Verify both commands are
available, the output path is fresh, and the project and role permit them.
Run the export preparation from the authorized Android session. Keep the
pre-build record, staging directory and output in a fresh managed workspace
outside the source checkout. Use the SDK and JDK from the build.

The LogicAtlas QA uploader accepts one universal APK up to 256 MiB. Include the
required ABIs in that file. The project's size budget still applies. Sign this
QA build with the Android Debug certificate and check the expected signing
fingerprint. Keep release signing separate.

For a standard Unity Gradle export, prepare the workspace before invoking the
game's exporter. Set `$work` to a new child of the task's managed scratch and
`$apkName` to the final APK filename. Add `--min-sdk` or `--offline` to
`begin` only when required by the approved specification.

```powershell
$studioAndroid = Join-Path $atlasSrc 'studio_android.py'
python -B tools/android-qa-export.py --studio-android $studioAndroid begin $work $repo $apkName
if ($LASTEXITCODE) { throw "Check the project and pre-build approval" }
$export = Join-Path $work 'gradle'
$record = Join-Path $work 'build.json'
$apk = Join-Path $work $apkName
# Export from the team's assigned Unity Editor to $export.
# After a successful export, run this before starting Gradle.
python -B tools/android-qa-export.py --studio-android $studioAndroid stage $work
if ($LASTEXITCODE) { throw "Resolve the export or marker mismatch before assembly" }
```

`begin` uses the installation's existing pre-build generator. `stage` checks
the current review and clean revision, then copies the original public marker
into `launcher/src/main/assets/`. The same stage call can be retried on that
workspace. An existing export is not a new build workspace. When a project
uses custom Android asset source sets, follow its exporter and verify the
same marker in the source set used by the target Gradle variant before
assembly. Keep the local build record outside the APK and Git. Verify launcher
resources, build, sign, and check size, ABIs, package, label and Git state.

Before the first upload, run the following local check from the skill root.
Use the original pre-build record. In a paired session the runner supplies
`LA_GAMEVIEW_REVISION` and `LA_GAMEVIEW_REVIEW`. For a separate local check
supply both `--revision` and `--gameview-review` from the independent Unity
PASS on the card. Never derive approval from the APK itself. Explicit values
cannot override the runner. Set `$candidateChecks` to the approved ABIs, size
policy, any justified size exception and other required arguments.

```powershell
python -B tools/apk-check.py $apk --build-tools $buildTools --signing signed `
    --apk-build $record --package $package --launcher-label $label @candidateChecks
if ($LASTEXITCODE) { throw "Keep the file local and inspect the failed check" }
```

Require a passing receipt with `logicatlas_build` matching the exact source
revision, review and build ID. A standalone signature check cannot bind a file
to a review. A missing, mismatched, oversized or repeated mark blocks upload.
Preserve the evidence, correct the export inputs and sign a fresh candidate
under the same approval only if the approved sources still match. Recheck the
card's available space before uploading. After transfer, confirm the server
accepted the candidate for the intended stage before linking it for review.

```powershell
# Run from the authorized agent session after the preceding checks.
python -B "$atlasSrc/studio_delivery.py" $taskId apk $apk --apk-build $record
if ($LASTEXITCODE) { throw "Reconcile the receipt before resuming delivery" }
```

Re-read the card by ID after a timeout. Compare the attachment digest
and size before retrying. Resume the same upload from its confirmed offset.
Keep one uploader. Reconcile stored candidates by hash after the upload.
Never change transport midway, insert a marker into an existing signed APK
or rebuild to get a progress update. If the original workflow requires MCP, keep the explicit chunked
transfer and verify every returned offset and revision. When the handoff
requires download verification, read the complete stored file, verify its
SHA-256 and size and confirm the download against the original file revision.
A build receipt grants no installation, publication or acceptance permission.

### Replace the current game APK

1. Identify the game root and canonical review card. Check the current APK's
   file ID and SHA-256 before building. Use one stored binary per game across
   its cards, chats and documents. Link to it from other cards and reports.
2. Verify the signed replacement locally as above. Switch the canonical download
   only when the server has accepted the upload and its size and digest match.
   Same-card upload can retire an unpinned APK before the download check. If the
   current file is on that card, have a human project administrator use
   **Keep when replaced** for its exact file ID. Confirm `kept=true` and room for
   both files. Check other unpinned files on the card for live links before proceeding.
   Resolve any gap in the current download, pin or capacity before upload.
3. Check the stored bytes against the signed file and update the live links to the
   verified replacement. Keep the old build's SHA, version, verdict and reports
   in history. Remove the temporary pin and retire superseded APKs and duplicates
   under the game's retention policy. Check the game-wide inventory separately,
   including earlier review cards and archives. Use project storage or the authorized
   administrator for files outside the uploader's scope. Report any file still occupying storage.

Use the worker's managed scratch for temporary exports and QA captures. Split
the replayable build outputs from source inputs, the signed APK and its receipts.
Check room before exporting and before a long capture. After verifying the
stored APK and required evidence, release finished scratch through the configured
retention tool. Remove regenerable export intermediates and extra local copies
only after checking the verified handoff, current readers and any open review.
For reports keep the active full report and unresolved findings. A newer report
can replace raw evidence only after covering the same case IDs, profiles and
settings. Use lossless packing or managed expiry for disposable media.

For a staging APK or report archive with an identical retained copy, use the
[NeoXider duplicate manifest](https://github.com/NeoXider/neoxider-agents/blob/main/docs/TEMP_STORAGE.md#verified-apk-and-qa-archive-copies).
List only disposable paths and verify the retained copy's digest before handoff.
Link reports to the retained copy and include the manifest in the finished task's
cleanup preview. Different hashes require a reviewed replacement or archive.

## After redesign integration

1. Identify the largest shipped assets using the last comparable build artifact and its
   BuildReport where available. Separate textures, audio, video, engine libraries and player data.
   Confirm the actual packed texture formats before choosing new import settings.
   Record the baseline SHA, file type and bytes. Use the same build profile, build options,
   architectures and signing when comparing. Record a candidate size without a savings claim
   if a comparable baseline is unavailable. Follow existing build authorization.
2. Tune platform texture resolution and compression to the size seen on supported screens,
   including alpha and fallback quality. Group co-visible sprites into atlases and verify the
   packed pages. Review audio, textures for effects, animation, video and meshes where present.
   Keep source masters and project references. Check whether loose textures, atlas copies, raw
   designer exports or unused dependencies enter the player through Resources, Addressables or
   StreamingAssets. Confirm dynamic loads before excluding an asset. Preserve supported devices,
   scenes, levels, languages and game content.
3. Before packaging, review the changed screens and effects in GameView on the existing profiles.
   Check small text and icons, sliced panels, transparent edges, atlas bleed, backgrounds, animation
   and audio playback. Record the affected checks against the optimized SHA. Preserve the separate
   final Unity and Android review requirements. Verify that packing does not increase runtime
   texture residency or create a new performance issue on supported targets.
4. Report signed build bytes before and after, absolute and percentage change, and the main
   savings by asset category. Compare the same package type and ABI set. Report a split package
   separately. Record the final SHA, exact delivered file hash and any quality or size constraints.

## 1. Measure first

List every texture with its runtime size on the active build target (switch to Android first):

```csharp
foreach (var g in AssetDatabase.FindAssets("t:Texture2D", new[] { "Assets/_source" })) {
    var p = AssetDatabase.GUIDToAssetPath(g);
    var t = AssetDatabase.LoadAssetAtPath<Texture2D>(p);
    long bytes = UnityEngine.Profiling.Profiler.GetRuntimeMemorySizeLong(t);
    // log bytes, t.width x t.height, t.format, importer max size / platform override
}
```

Sort by size. Any `RGBA32` / `RGB24` in the list is uncompressed and is the first target.

For a file budget measure **the delivered file on disk**, in bytes. Name the artifact (APK,
AAB, split set, download or installed footprint), ABI, signing state and inclusive or exclusive
limit. A local Unity report counted 425,007,072 bytes while the signed APK measured 41,538,160.
Use the report to attribute costs. Runtime texture memory and packed asset totals measure different
things. When comparing builds keep content, architectures, version and signing conditions comparable.
Use `BuildOptions.CompressWithLz4HC` where supported and check player data, audio and libraries
separately. Verify the actual target format and warnings before resizing anything.

## 2. Why art ends up uncompressed: ETC2 needs multiples of 4

Designer art at phone resolution (1290×2796, 1289×2796, 1109×314 …) is not a multiple of 4. In one
Android import these textures fell back from ETC2 to RGBA32 — 32 bits per pixel,
13.8 MB for one full-screen background. In the measured project 187 of 224 textures were stored raw.

Fix with platform overrides (Android and iOS), not by resizing the art:

| Texture | Override |
|---|---|
| Full-screen backgrounds, map paintings (≥ 2000 px) | **ASTC 6×6** (3.56 bpp) |
| UI panels, cards, banners, sprite sheets | **ASTC 5×5** (5.12 bpp) |
| Small icons, dots, glyph-like art (≤ 256 px) | ASTC 4×4 (8 bpp) |

Choose ASTC only for a compatible device set. Check the project's fallback and memory budget
on the least capable supported device. Keep source art intact, compare platform overrides on real
screens and verify the resulting format. Pair batch edits with `StopAssetEditing()` in `finally`.

This is a size/memory task the owner asked for; unrequested normalisation of import settings a human
tuned is still forbidden (see SKILL.md guardrails).

## Measure the bytes in a shipped package

Use [apk-footprint.py](apk-footprint.py) with an existing passing
`apk-check.py` receipt. The tool runs locally without launching Unity,
unpacking the APK, installing it or changing the checkout.

```powershell
python -B tools/apk-footprint.py $apk --receipt $verified --repo $root --revision $sha --top 20
python -B tools/apk-footprint.py $apk --receipt $verified --repo $root --revision $sha --baseline $priorApk $priorReceipt $priorSha
```

If the signed size exceeds the target, add `--textures` where the optional
UnityPy reader is available. It reads Texture2D metadata from the largest
serialized containers in memory and shows the actual format, dimensions and
payload bytes. Use this to confirm which large textures shipped as RGB24 or
RGBA32. The APK contribution is the packed container size, which can include
other objects. Unsupported or over-budget containers remain unresolved.
The reader inspects up to 32 MiB per container and 128 MiB per APK.

Inspect the ZIP contribution per native ABI, Unity data, other resources,
code and container overhead. The sum must equal the signed file size.
Compare only a common Android package and identical ABI set. Check SDK,
signer, build configuration and quality independently. A negative delta
means fewer bytes. Record the whole-build change, not the sum of just the
largest decreases. An unchanged GUID can refer to changed content.

Unity GUID entries and companion streams are grouped by their names.
The report looks up the biggest groups in the chosen Git commit's tracked
`Assets/**/*.meta` and requires an actual non-Editor file. It reports
unmapped entries rather than guessing from filenames. Treat inferred
mappings as leads. Check the build provenance separately and confirm
attribution with Unity BuildReport, including bundles and atlases. A
receipt with a revision must match, but a receipt alone cannot establish
which code built the file. One serialized container can serve many assets.

Protect runtime loads, sprites cut by coordinates, gradients, transparent
edges and audio quality. Try target-specific compression on a measured
bottleneck. Verify the visible outcome before the full matrix, then check
the resulting package. Never remove an ABI, reduce approved coverage, or
delete a source file solely because it appears near the top of this list.
The report is diagnostic and cannot clear the size or signing gates.

## 3. Sprite atlases

Group small and medium UI sprites **per screen** (one atlas per sprite folder: Common, Gameplay,
Shop, Win …) so a page loads one texture and batches its draw calls.

- Check the packer mode first: `EditorSettings.spritePackerMode` — `AlwaysOnAtlas`/`BuildTimeAtlas`
  use V1 `.spriteatlas` (`SpriteAtlas` + `SpriteAtlasExtensions`), `SpriteAtlasV2` uses
  `.spriteatlasv2` (`SpriteAtlasAsset` + `SpriteAtlasImporter`). Do not mix.
- Packing for uGUI: **tight packing off, rotation off**, padding 4, alpha dilation on. Tight packing
  and rotation assume sprite meshes; `Image` draws the rect and shows neighbours' pixels.
- Add textures/sprites explicitly rather than whole folders when some sprites must stay out.
- **Sliced sheets and designer kits go into atlases** — packing keeps only the used sub-sprites and
  drops the sheet's empty space, which is why a sparse kit is not a reason to cut it into files
  ([../project-profiles/plain-ugui.md](../project-profiles/plain-ugui.md)).
- **Keep out of atlases:** full-screen backgrounds and anything > ~1300 px (they just waste a page),
  and every sprite drawn with a custom material or a
  shader effect that reads UV as "position inside the sprite" (shine sweeps, SDF dots, radial
  fills) — list them from the scenes/prefabs and runtime material owners first. See
  [shaders-and-vfx.md](shaders-and-vfx.md) §3.
- Atlas platform settings: max 4096, ASTC 5×5 on Android/iOS. Pack
  (`SpriteAtlasUtility.PackAllAtlases(BuildTarget.Android)`) and read the page sizes back: a
  4096 page where 2048 would do means padding or a stray large sprite.
- Confirm the built player actually includes the atlases. Group by co-visibility, count pages,
  check for redundant loose textures and test packed sprites at runtime. Inspect transparent
  borders, pivots, small icons, sliced controls, TMP material references and background coverage.
  Check [audio imports](audio.md) separately. Count clips by distinct source path or GUID:
  a clip can have multiple rows for metadata and sample data.
- First Play Mode after creating atlases packs them and can block the editor for a minute; MCP evals
  time out meanwhile — wait and retry, do not interrupt.

## 4. Player settings audit before a build

- Compare the editor's live values with git **before** saving anything: company, product name,
  bundle id, version, splash, icons. If they differ, the owner likely changed them in the editor —
  ask, never overwrite them from git.
- Match Active Input Handling to the actual input module and runtime calls, including any
  dynamically created EventSystem. Switching a working StandaloneInputModule to New-only
  can leave the build without working taps. See [input-system.md](input-system.md).
- Orientation matches the game (portrait-only games: auto-rotation off).
- Check the intended startup scene at index 0 and keep legacy sample scenes out of the selected build profile.
- Keep test assemblies out of the player. Audit enabled scenes, Resources, dynamic loads,
  plugin callbacks and missing scripts. Keep unrelated legacy/plugin repairs separate. Preserve human changes.
- Resolve signing intent before packaging. See §5c for the three handoff cases.

## 5. Building from automation

- Set `EditorUserBuildSettings.buildAppBundle = false` for every game export.
  For an exported Gradle project, use the matching `assemble` task. Game delivery
  accepts standalone `.apk` files. Omit AABs, including `.aab.zip`, from build jobs,
  review cards, chat, documents and QA evidence archives.
- Watch phase, log timestamp and child activity. Check free disk on the staging, cache and
  output volumes. Read bounded tails and specific diagnostics. A quiet Editor log during
  atlas import, Bee compilation, IL2CPP or Gradle can still mean progress. Inspect the active
  child or task before retrying. Never kill unrelated Editors, shared compilers or daemons.
- For an SDK package-list delay, test the same installed SDK manager and Java outside Unity.
  Confirm timeouts reach that specific subprocess. Reuse an offline Gradle cache only when it
  has the required dependencies. Keep workarounds scoped to this build.
- Respect the active Editor's ownership and unsaved state. Use its build path or a separate
  authorized workspace with matching Unity, packages and project settings. A reduced staging
  copy must include runtime loads and preserve .meta GUIDs. Compare inputs, report exclusions
  and confirm the same scenes, levels, clips and languages in the result. Dry-running a staging
  script does not prove a clean rebuild. Preserve pre-existing changes when handling test churn.
- Check BuildResult, totalErrors, actionable log lines and process exit separately. Unity can
  return Succeeded and exit 0 with a nonzero error count. Identify the error and state the
  impact or uncertainty. Report editor tests, artifact checks and device runs independently.
- Record versionCode, source revision and build settings. Check the actual manifest and hash
  of the file handed over. Keep earlier builds distinguishable. Recheck if the source changed.

## 5b. Android APK (sideload build)

For full game acceptance, verify the independent [Unity review](ui-review.md#gameview-before-an-android-build)
for the exact source revision and paired plan before building, installing or testing an APK.

- The editor needs Android Build Support with the SDK, NDK and OpenJDK modules (Unity Hub, Installs, Add modules). Check the SDK and JDK paths in External Tools before the first build.
- For an ARM64 sideload target, use IL2CPP and ARM64; add ARMv7 only when the supported devices require it. Preserve the project's agreed minimum SDK and verify the exact Editor, package and device requirements. API 26 can be a project choice, not a universal Unity 6 minimum: [Unity 6.0 requirements](https://docs.unity3d.com/6000.0/Documentation/Manual/system-requirements.html) list API 23+. If using automatic target SDK selection, report the resolved API level and verify it against the intended distribution requirements.
- For an APK use `EditorUserBuildSettings.buildAppBundle = false` with `BuildOptions.CompressWithLz4HC`. Switching the active build target reimports the whole project (tens of minutes on a cold cache). Do it once in an otherwise idle editor.
- Only use a test key for an intended test install. An unsigned APK needs signing before install.
  Resolve ambiguity from the request and existing delivery profile. If necessary, clarify whether
  the owner needs a test install, an unsigned handoff or a release signed by their pipeline.
  Do not invent a key or silently default to a debug certificate for a release.

## 5c. Verify the exact APK before handoff

| Requested outcome | Check |
|---|---|
| Unsigned file for later signing | Gradle release signing disabled. Inspect the final file for signing data and check the verifier's reason for rejection. Keep the unsigned filename explicit. |
| Installable test | Verify the signature and identify the test certificate. Disclose it. Use a disposable save or test device for a clean install. |
| Release-signed | Use the owner's authorized signing flow. Compare the public signer fingerprint with the expected certificate for this artifact. A valid signature alone cannot establish signer identity. |

A non-development Unity build and a Gradle release variant can still contain the Android Debug
certificate. Check the generated launcher's release signing configuration. For unsigned output,
use the project's supported Gradle customization, for example setting
`android.buildTypes.release.signingConfig = null` in the launcher before variants are finalized.
Check Gradle's output metadata and any Unity collector expecting a different filename. Renaming
a signed APK changes no signing data. If only signing changes, compare unpacked payload entries,
allowing for signature metadata. Keep private keys and passwords out of scripts, logs and Git.

[apk-check.py](apk-check.py) reads a standalone APK using Python 3.9+, Android SDK Build Tools
with `zipalign -P` support and the matching JDK. Example in PowerShell with `JAVA_HOME` set:

```powershell
python tools/apk-check.py $apk --build-tools $buildTools --signing unsigned --max-bytes 70000000 --package com.example.game --version-code 2 --abis arm64-v8a
if ($LASTEXITCODE -ne 0) { throw "APK checks failed" }
```

Substitute actual requirements. `--max-bytes` is exclusive. Omit optional assertions when
unspecified. Standalone `--signing signed` accepts any verified signer including debug.
For LogicAtlas QA, `--apk-build` also requires an Android Debug signer and the pre-build
record. A paired handoff or size check requires this record. For a single release
signer use `--signing release --cert-sha256 <public-hex>`. The unsigned check is conservative:
unknown diagnostics fail. JSON includes signer fingerprints and `android_debug_dn` for the
conventional Android Debug subject. A false value alone cannot identify a release signer.
Repeat the size and signer checks **after** signing. This check covers file integrity, alignment,
identity and signing expectations. Installation, device behavior and BuildReport remain separate.

For a signed candidate under the 70 MB policy, use `--size-budget 70-100` with
`--signing signed` or `--signing release` and omit `--max-bytes`. Up to 70,000,000 bytes
passes the size check normally. From 70,000,001 through 100,000,000 bytes, supply
`--size-exception "reason for this candidate"` with the actual justification.
Larger files always fail. Keep the JSON receipt with `bytes`, `size_exception_required`
and the reason. Review the justification against the approved scope.

Run `python -B tools/test-apk-check.py` from the skill root for the offline contract tests.
For an integration check, use a known APK and repeat with a deliberately incorrect version
or signature expectation. A mismatch must produce a nonzero exit code.

### Launcher appearance

Before the first Gradle task run [android-launcher-preflight.py](android-launcher-preflight.md)
on a fresh export. Check project identity, density coverage, adaptive layers
and source art. Resolve a mismatch before packaging. Use an approved project
check for unsupported icon layouts. Re-verify the actual APK after Gradle.

Record the approved player-facing name and the exact installed application ID separately.
When changing Unity's product name, keep the application ID explicit so upgrades preserve saves.
Inspect both the legacy icon and adaptive icon layers in Android Player Settings. Preview small
sizes, a circle, a rounded square and light/dark notification backgrounds before packaging.

For Unity builds with raster launcher art, add `--launcher-label "Approved Name"` and
`--package <approved.application.id>` to the signed APK command. This requires Pillow and
the SDK's aapt2. It follows the manifest's resource ID through the packaged table, including
renamed files. It checks the visible name, legacy images and adaptive foregrounds and flags
known stock Unity 6 artwork using decoded pixels. A failed result lists the broken checks.
Use the receipt's SHA-256 to tie it to the actual candidate in the review card.
For a supported six-density Unity preflight with project sources, add
[`--launcher-proof`](android-launcher-preflight.md#match-the-signed-apk-to-the-export)
to compare all six legacy, six background and six foreground images.

Vector icons, activity overrides and unconventional resource shapes may require a separate
platform check. Inspect the adaptive background, optional round/monochrome variants and actual
launcher crop. A successful fingerprint check alone cannot determine whether the art suits the game.

## Customer Git handoff

**SHIP-01. Turn off all player-facing debugging before the final candidate is
reviewed and before pushing to the customer's repository.** Apply this rule
to source-only handoffs too. Normal development pushes and explicitly requested
internal playtests can retain their separate QA profile.

Pin the relevant exact Play Mode names in the [GameView preflight](test-selection.md#check-release-defaults-before-a-long-gameview-run).
Use existing verified XML from the current candidate and role before recording a long matrix.

1. Inventory the actual entry points and actions in the game. Include menu
   buttons, inactive prefabs, HUD panels, the console, FPS overlays, cheat
   commands, level or currency grants, test ad controls, shortcuts, deep links,
   long presses, secret tap sequences and invisible input targets. Keep ordinary
   settings and the production behavior required by the approved specification.
2. Disable registration and execution by default. Keep tools behind an explicit
   internal opt-in that is absent from the delivered Git tree and build profiles.
   For instance, guard both construction and callbacks with
   `#if GAME_QA_TOOLS && (UNITY_EDITOR || DEVELOPMENT_BUILD)`. Exclude or disable
   serialized objects and events too. `UNITY_EDITOR` alone still exposes tools when
   the recipient opens the project. Hiding a button leaves other handlers reachable.
   Disallow activation from an old save, PlayerPrefs, remote config or launch arguments.
   Preserve normal player data.
3. Inspect the exact committed project and delivery configuration, including
   scene overrides, scripting defines, Resources, build scripts and CI. Turn off
   Development Build, Script Debugging, Wait for Managed Debugger, Autoconnect
   Profiler and any project-specific debug switches. Restore QA settings only
   in an isolated local configuration after verification. Never restore them in
   the customer's commit.
4. Independent QA starts the game in Play Mode with the delivered defaults and
   checks the actual non-development player. Exercise every former entry point
   on a clean profile and a disposable copy of a previously debug-enabled save,
   then restart. Verify that controls are absent, taps reach the correct UI,
   no panel opens and no debug action changes state. Check boot, home, gameplay,
   pause, settings and results. Record the source SHA, build profile, build hash,
   attempted inputs, outcomes and evidence links. Never modify real user saves.
5. For an APK add `--handoff` to the [existing artifact check](#5c-verify-the-exact-apk-before-handoff).
   It checks the packaged Android manifest for `debuggable` and `testOnly`, and
   known Unity debugger/profiler switches when `boot.config` is present.
   Certificate identity, build flags and in-game UI are separate checks. A test
   certificate may be used for an authorized sideload. Apply the agreed release
   signing policy for publication. For other platforms verify their native
   release settings and the same runtime behavior.
6. Block customer delivery on active or unverified debug paths. If the candidate
   changes, rebuild and verify the affected paths on the new revision. Bind human
   acceptance to the actual candidate. Keep the development remote separate.
   Confirm the recipient's branch, verify the remote commit after pushing and
   compare delivered Unity files with the reviewed source if a snapshot has a
   different Git SHA. A transfer does not authorize publication.

## 6. Pushing a repository with heavy QA evidence

Confirm the requested repository, remote and branch. Inspect status and staged paths, then
push only when authorized. Compare `git rev-parse HEAD` with the hash from
`git ls-remote --heads <remote> refs/heads/<branch>`. A clean worktree alone says nothing about the remote. Distinguish source,
locally ignored APKs and any separately published artifacts. Keep QA images local per project
policy. If a host rejects a large push, diagnose the actual size limit before choosing a remedy.

## 7. Publishing a snapshot to another remote

Complete [SHIP-01](#customer-git-handoff) before sending a customer snapshot.

For an authorized source-only transfer, keep the Unity root, approved GDD and TZ, and
compact reconstruction materials. Exclude the agreed temporary and internal evidence
folders when preparing the snapshot.

- Build the single commit with plumbing, not by copying the working tree: with a temporary index
  (`GIT_INDEX_FILE`) run `git read-tree HEAD`, `git rm --cached -r -q <evidence folders>`, `git write-tree`,
  `git commit-tree <tree> -m "..."`, then push the new commit to the agreed empty branch.
  Stop on divergent history unless replacement was explicitly authorized.
- Check the result by hash with `git ls-remote --heads <url>`, not by exit code: a push piped through
  `| tail` returns `tail`'s status, so a failed push looks like success. Check `$?` / `PIPESTATUS` or do not pipe.
- Check the reviewed and delivered commits with `git-handoff-check.py`.
  It compares the Git trees of Assets, Packages and ProjectSettings and checks
  for the GDD, TZ and reconstruction files at the Unity root. Remote checks
  read filtered Git metadata without checking out another project.
- Commands for the owner to run must name the shell: PowerShell (`;`, `$env:X`, `2>$null`) and `cmd`
  (`&&`, `2>nul`) are not interchangeable, and pasting one into the other silently does nothing. When
  automation is not allowed to touch an unfamiliar host, give the exact command and stop; do not route
  around the block.

```powershell
python -B tools/git-handoff-check.py --reviewed $repo --reviewed-sha $reviewedSha --delivery $releaseRemote --delivery-sha $deliveredSha --delivery-branch $releaseBranch
if ($LASTEXITCODE) { throw "The delivered Git snapshot needs correction" }
```

For a prepared local snapshot, pass its repository and commit as `--delivery`
and `--delivery-sha`. Run the same check against the actual recipient branch
after pushing. The source check accompanies the independent QA and acceptance
record for the reviewed candidate.
