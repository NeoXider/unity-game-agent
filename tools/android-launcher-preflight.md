# Check Unity's Android launcher before Gradle

Run `android-launcher-preflight.py` after the Unity export and the project's own
postprocessing, before the first Gradle task. It needs Python 3.9+, Pillow and the
adjacent `apk-check.py`. It reuses that check's decoded RGBA fingerprints for
known Unity defaults. It runs neither Unity nor Gradle.

## Inspect first

Pass a Unity project and its separate, disposable Gradle output. In PowerShell,
set `$project` and `$export` to their actual roots and `$iconPath` to the
project-relative folder containing the assigned originals.

```powershell
$check = @('tools/android-launcher-preflight.py', '--project', $project,
           '--export', $export, '--icons', $iconPath)
python -B @check
```

The default command is read-only. The JSON report lists the smallest density
first. Exit 0 means the inspected resources passed. Exit 1 stops packaging.
Omit `--icons` for a structural audit only. In this mode `source_checked` is false
and correctly sized artwork from another project can pass. Always supply
`--icons` before deciding that the export matches the game.

| Folder under `launcher/src/main/res` | Ready-made legacy PNG in the project's icon folder | Adaptive layers, px |
| --- | --- | --- |
| `mipmap-ldpi` | `legacy_36.png` | 81 |
| `mipmap-mdpi` | `legacy_48.png` | 108 |
| `mipmap-hdpi` | `legacy_72.png` | 162 |
| `mipmap-xhdpi` | `legacy_96.png` | 216 |
| `mipmap-xxhdpi` | `legacy_144.png` | 324 |
| `mipmap-xxxhdpi` | `legacy_192.png` | 432 |

A recorded Unity 6 failure had just one 96 × 96 default in `mipmap-mdpi/app_icon.png`.
The report showed `ldpi` missing, `mdpi` stock and four further missing densities.
A custom 512 × 512 icon in that same slot is a conflict. Keep it intact and
resolve the export configuration with the project owner.

## Restore an export

Use this only for `missing` or `stock_unity` rows, while you have exclusive access
to a fresh export. Inspect the paths first. The tool requires the six original
legacy PNGs under `Assets`, plus `background_<px>.png` and `foreground_<px>.png`
for each adaptive size in the table. The Unity `.meta` GUIDs must match the Android
legacy and adaptive slots in `ProjectSettings.asset`, in layer order. Both inspection
with `--icons` and repair compare all 12 exported layers to those sources by decoded
RGBA hash. For example, the `ldpi` pair uses `background_81.png` and
`foreground_81.png`. Repair copies legacy files byte for byte. It cannot derive
sizes from a single master, create artwork or edit the project.

```powershell
python -B @check --apply
if ($LASTEXITCODE -ne 0) { throw 'Launcher repair failed. Stop before Gradle.' }
```

The tool checks all six densities before writing. It leaves matching rasters and
adaptive layers untouched. A different custom image, unexpected resource variant,
bad input or unresolved reference stops the operation. Successful repair returns
`before`, `changed` and a rechecked `densities` list. A second run leaves matching
files alone. Keep the report with the export revision.

### Match the signed APK to the export

For Unity's six-density PNG layout, save a successful check with
`--icons` for the current build alongside the pre-build record and source
revision. Use fresh evidence paths outside the source tree.

```powershell
python -B @check > $iconProof
if ($LASTEXITCODE -ne 0) { throw "Inspect the export before packaging" }
# After assembly, include the approved ABI, size and delivery arguments in $candidateChecks.
python -B tools/apk-check.py $apk --build-tools $buildTools --signing signed `
    --package $package --launcher-label $label --launcher-proof $iconProof @candidateChecks
if ($LASTEXITCODE -ne 0) { throw "Hold delivery and check the launcher" }
```

Include the QA build record and approval arguments for LogicAtlas deliveries.
Check `launcher_slots_checked` equals 18 and `launcher_proof_sha256` matches
the saved report. The reader follows the manifest through AAPT2 resource IDs
and the adaptive XML. It compares each density's size and decoded pixels to
the legacy icon, background and foreground from the source-checked export.
Unreferenced files do not count. A structural report without source images,
a different package or a missing variant fails.

A separate round icon, vector art or custom layout needs an independent
project-specific comparison. Keep those designs intact. Do not fill an
unassigned slot with resized art to pass a check. The installed launcher's
actual crop needs a separate authorized device check.

## Scope and safeguards

- Supports the Unity 6 layout with a literal project path and application ID in
  `gradle.properties`. Duplicate `unity.projectPath` and `unity.applicationId`
  keys are rejected across equals, colon and whitespace separators. Use forward
  slashes for paths. Escaped keys and line continuations are unsupported.
  The check requires matching Android and launcher IDs, `@mipmap/app_icon` and
  conventional `mipmap-anydpi-v26/app_icon.xml` references to the foreground
  and background PNGs. Both layers must already exist in every density.
- Keep output outside Unity projects and source checkouts. Apply refuses Gradle
  build markers, source markers, linked files, symlinks, Windows reparse points
  and traversal. Use a local filesystem supporting hard links for atomic creation
  of missing files. Detected read-only targets stop the entire operation before
  any copies. Each write is separate. A later write or verification error triggers
  best-effort rollback of the files still matching this run's bytes. Check
  `rollback_errors` and `changed` for unresolved paths and densities. On interruption
  or write failure, discard the disposable export and export again. Never share
  it with another writer or run against an actively changing tree.
- The check covers the main launcher resources. Adaptive art placement, alternate
  source sets, activity or round icon overrides, resource merging and the installed
  appearance require separate checks. Inspect the final signed APK with
  [apk-check.py](mobile-build-and-size.md#launcher-appearance), including
  `--package` and `--launcher-label`. Keep device checks and the final size and
  signing requirements for the candidate.

## Regression tests

Run `python -B tools/test-android-launcher-preflight.py -v` from the skill root.
To include a recorded fallback, set the environment variables below
before running. The test reads the project and saved fallback. It applies the
repair only inside a temporary fixture.

```powershell
$env:LAUNCHER_SAMPLE_PROJECT = $project
$env:LAUNCHER_SAMPLE_FALLBACK = $recordedFallbackPng
$env:LAUNCHER_SAMPLE_ICONS = $iconPath
$env:LAUNCHER_SAMPLE_PACKAGE = $androidApplicationId
python -B tools/test-android-launcher-preflight.py -v
```
