# Unity Project Structure

Use this reference for every Unity task and every mode, including `fast` and Quick Fix. Mode changes
delivery cadence, not folder hygiene.

Run the read-only policy check with:

```powershell
& tools/audit-project-structure.ps1 -ProjectRoot <UnityProjectRoot> [-AuthoringRoot Assets/_source]
```

Pass `-AuthoringRoot` when the project uses a different project-owned root; the audit does not detect
it. Exit code 1 means at least one `ERROR`; `WARN` findings are advisory.

## Full-cycle game repositories

For games delivered as complete Git projects, open the Git top level directly in Unity.
Each game owns one repository. Keep its references and recovery work beside the Unity project.
Existing `Docs/` task records and local QA output can stay in their established locations.

| Tracked path from the shared root | Contents |
|---|---|
| `Assets/`, `Packages/manifest.json`, `ProjectSettings/ProjectVersion.txt` | Game assets, dependencies and Unity version |
| `GDD/GDD.md` | Game design research with links to the relevant materials |
| `TZ/MVP.md` | Approved implementation and QA scope, subject to subsequent owner decisions |
| `Reconstruction/README.md` | Index of recovery projects, available inputs, reproduction steps and evidence |
| `Reconstruction/project.json` | Project identity and exact Android IDs |
| `Reconstruction/` subfolders | Actual text sources, scripts, inventories and compact representative evidence |

```json
{"schema":1,"slug":"example","game_id":"61d662ed-4160-49c7-9e45-3d804e539831","android":{"packages":["com.example.Game"]}}
```

Use the game's assigned UUID. Keep package IDs case-sensitive and unique. Include only confirmed
IDs for this game. Extra manifest fields are allowed. The package list identifies the project and
grants no device access by itself. Keep temporary exports, raw capture sets, built packages, large
dumps, caches and private data outside the tracked recovery materials. Record origin, location and
hashes where needed for reproducibility. Review staged paths and file sizes.

Keep existing workstation TZ paths as aliases to the approved version in the game repository.
Check the alias resolves to the same content. Report any divergence before overwriting either
version. Keep repository links portable. Until GDD work and specification approval are complete,
track the actual stage and leave the future TZ pending. Never invent approval or placeholders.

Before using embedded config values in a TZ, record the asset revision, the
key used by the active code path and its trigger. Keep unassigned arrays and
inactive placements in GDD coverage. For a tracked Unity config asset, use
`gdd-config-audit.py` with the optional PyYAML reader to inspect selected
keys, nested JSON shapes and literal C# references at an exact commit.

```powershell
python -B tools/gdd-config-audit.py --repo $game --revision $sha --asset Assets/Resources/RemoteConfigSettings.asset --source-root Assets/Scripts levels level_models
```

Follow the reference to the loader and distinguish embedded defaults from
the behavior observed in the original runtime. Early asset preparation can
continue with the existing GDD and coverage record.

Apply the full check at [final game acceptance](final-review.md). Ordinary non-Git work,
narrow fixes and UI-only reviews do not require Git initialization or moving an existing root.

## Existing Project

Preserve the project's established authoring root and naming. Extend its existing feature layout
instead of imposing a migration. Still enforce these boundaries:

- runtime code, editor-only code, tests, and non-code assets do not share folders;
- new files belong to a named feature/system or screen, never a generic dumping ground;
- third-party/package content stays outside the project-owned authoring root;
- do not move existing files merely to match this reference unless the user approves a migration.

## New Project Default

Use `Assets/_source` as the project-owned authoring root:

```text
Assets/_source/
|-- Scripts/<Feature>/<CodeArea>/
|-- Editor/<Feature>/
|-- Scripts/Tests/<Feature>/EditMode/
|-- Scripts/Tests/<Feature>/PlayMode/
|-- Scenes/
|-- Prefabs/<Feature>/
|-- Settings/<Feature>/
|-- Sprites/<FeatureOrScreen>/
|-- Materials/<Feature>/
|-- Animations/<Feature>/
|-- Audio/<Feature>/
|-- Models/<Feature>/
|-- Textures/<Feature>/
`-- Fonts/
```

Documentation may live at project-root `Docs/` or under the existing authoring root (for example
`Assets/_source/Docs/`). Resolve and reuse the project's current canonical docs root; never create a
second competing docs tree. New-project bootstrap uses project-root `Docs/`.

`CodeArea` is a pragmatic responsibility name such as `Core`, `Runtime`, `Lifecycle`,
`Presentation`, `Input`, `Economy`, or `Result`. These names organize a feature; they do not imply
Clean Architecture layers. Use only the folders the feature needs.

## Hard Rules

- `Scripts/<Feature>` contains runtime C# and runtime asmdefs only.
- Editor-only C# lives under `Editor/<Feature>` with an Editor-only asmdef when an asmdef is used.
- Tests live only under `Scripts/Tests/<Feature>/EditMode|PlayMode`; test asmdefs use
  `defineConstraints: ["UNITY_INCLUDE_TESTS"]` so they cannot enter player builds.
- Prefabs, ScriptableObjects, sprites, materials, animations, audio, models, and textures live in
  their typed roots, then under the owning feature/screen. Do not put them under `Scripts`.
- Do not create redundant roots such as `_source/Features`, `Scripts/<Feature>/Scripts`,
  `Scripts/<Feature>/Prefabs`, or `Scripts/<Feature>/Settings`.
- Do not leave project-owned code or assets loose directly under `Assets`, `_source`, `Scripts`,
  `Editor`, `Prefabs`, `Settings`, or `Sprites`.
- Namespace policy is mode-specific: new `fast` and `standard` project scripts stay in the global
  namespace; `pro` follows the existing project and may use product/feature namespaces. Never strip
  an existing namespace merely to satisfy the selected mode. Create asmdefs only at meaningful
  dependency boundaries, never as a mode-driven quota.

## Removing A Feature

Deleting the code is not the end of it. Sweep scene/prefab YAML for serialized overrides that still
point at the removed members, delete the objects the feature owned, and re-check the build for vendored
demo content and textures nobody uses — they can dominate build size.

## Editing A Versioned Package In The Project

When the task touches an embedded/local UPM package (a `Packages/<id>` folder or an in-`Assets` package
such as NeoxiderTools):

- **A version bump must update every file that repeats the version**, not only `package.json`:
  changelog, README badges, docs headers, and any constant in code. Projects that ship a version-parity
  test fail on the first missed file.
- **Run the parity/version test before you change anything.** It is frequently already red from an
  earlier bump; discovering that after your edit costs a debugging round on someone else's defect. Say
  in the report whether it was red on arrival.
- Package content stays outside the project-owned authoring root; do not mix project code into it.

## Editor Builder Ban

Tracked Editor builders are forbidden. Do not add or keep `*Builder.cs`, `*SetupBuilder.cs`, menu
commands, tests, or bootstraps that generate, rebuild, rewire, or save gameplay scenes, prefabs, UI,
or configuration assets.

Why: a builder creates a second source of truth and can overwrite hand-authored scene/prefab work.
Idempotency does not make it safe. A test that proves a builder is idempotent still runs the unsafe
mutation and is not acceptable protection.

Use these alternatives:

- author and wire scenes/prefabs directly through Unity/MCP with Undo and explicit saves;
- create ScriptableObject assets directly through Unity/MCP;
- use read-only validators, inspectors, and audit scripts for repeatable checks;
- for a one-time migration, perform the migration directly, verify the resulting serialized assets,
  and remove the temporary migration code before handoff. Do not commit it as project infrastructure.

Before handoff, scan the project-owned Editor root for builder filenames/classes and scan tests for
scene/prefab/asset writes. Any hit is a blocker until removed or explicitly approved by the user.

## Repurposed Project: Legacy Names

When a project is turned into another game, the old name survives in places the owner still sees: the
folder and repository name, `AddComponentMenu` paths in the Inspector, class prefixes, the package id, log
tags. List them for the owner and fix the cheap, visible ones first (component menu strings, window and
product names). Renaming classes touches scenes, tests and every reference, so do it only on request. Keep
the package id and company unless the owner asks: changing them breaks installs and signing.
