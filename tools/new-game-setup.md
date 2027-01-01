# First launch of a new Unity game

Apply this checklist at project creation, before the first gameplay implementation.
Use the approved plan, platform and project pattern. For an existing game, inspect its
settings and dependencies before changing anything.

1. Start from the game's canonical repository. Put `Assets`, `Packages` and `ProjectSettings`
   at its root. Keep the approved GDD, specification and restoration notes alongside them
   under `Docs`. Ignore `Library`, `Temp`, `Logs`, local captures and builds.
   For a tracked project, use the existing [bootstrap](../setup_project.bat) for the documentation
   and folder structure.
2. Resolve [UniTask](libraries-setup.md#unitask-cysharp) through UPM using its pinned Git URL.
   Commit the manifest and Unity-generated lockfile. On new mobile games, set up the
   [Input System](input-system.md) and verify that the scene's event module uses it. Pick the
   render pipeline and UI stack from the plan. Add reusable libraries such as NeoXiderTools,
   DOTween or localization only when the selected pattern or a game requirement needs them.
3. Configure the product label, package identifier, icons, orientation and first scene.
   For Android, set the build profile, supported SDKs and ABIs for the target devices.
   Set `EditorUserBuildSettings.buildAppBundle = false` for each game export.
   Keep debug tools and test UI off by default. Record the intended signing flow.
4. Disable Unity's stock splash in **Edit → Project Settings → Player → Splash Image** by
   turning off **Show Splash Screen**. For Editor automation use
   `PlayerSettings.SplashScreen.show = false` with the installed Editor. Follow approved
   game-owned intro requirements and let the operating system handle its launch screen.
   [Unity SplashScreen.show](https://docs.unity.com/en-us/engine/6000.0/script-reference/unityeditor/playersettings/splashscreen/show)
5. Wait for package resolution and compilation. Confirm the selected build profile starts at the
   intended scene and do one fresh GameView launch. Check the first interactive screen, input,
   orientation and console. Record the Unity version, resolved packages and settings in the first
   iteration log. Verify the splash and launcher in the first authorized player build.
