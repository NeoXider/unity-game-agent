# UI Motion, Reveal Order, and Monetisation Priority (uGUI)

Load this for any mobile/casual screen that opens, rewards, or sells something. A static screen reads
as unfinished no matter how good the art is; a screen whose buttons can be pressed before they are
visible is a bug. The recipes below are DOTween-based and assume uGUI; they were shaped over eight QA
rounds on a shipped casual puzzle game.

## 1. Three layers of motion

| Layer | What moves | Owner |
|---|---|---|
| Page transition | the whole page (fade / slide / scale) | page framework (`UIPage` in NeoxiderPages, or one `PageTransition` component) |
| In-page entrance | the page's items, one after another | one stagger component per page (`UiStaggerIn` pattern below) |
| Feedback | a single control reacting to the finger or to a state change | per-control component (`UiButtonPress`, punch on arrival, attention loop on a CTA) |

Keep the layers on different properties or different objects, or they fight: a page entrance that
scales items and a press effect that scales the same button will leave it stuck at 0.93.

## 2. In-page entrance (stagger)

Animate **alpha and scale only** — never position — so layout groups keep ownership of placement.

Rules that each cost a QA round when missing:

- **Invisible items take no taps.** Set `CanvasGroup.blocksRaycasts = false` at the start and turn it
  on in the fade tween's `OnStart`, not `OnComplete`: the control answers the moment it starts to
  appear. Without this, a fast player taps an invisible `Claim` and gets a reward they never saw.
- **Store the rest scale once** (first `Play`) and restore it on `OnDisable` (kill with complete).
  Re-reading `localScale` on every show captures a half-animated value and the item shrinks a little
  on every visit.
- **Replay on every show** (`OnEnable`), with `SetUpdate(true)` so a paused game (`timeScale = 0`)
  still animates its pause/Win/Lose pages.
- **`SetLink(gameObject)` on every tween** so destroying or disabling the page kills its tweens; a
  tween outliving its target throws or animates a pooled object.
- Typical timings: delay 0.05 s, stagger 0.05 s, duration 0.35 s, from-scale 0.9, `Ease.OutBack`.

## 3. Press feedback on every button

A tactile press (scale to 0.93 in 0.08 s, spring back with `OutBack` in 0.28 s) should exist on
**every** `Button` — inject it at startup by walking the page root
(`GetComponentsInChildren<Button>(true)`) instead of hand-adding it, and skip objects that are not
real buttons (map markers, debug toggles).

- Take the rest scale in `Awake` and snap near-1 values (within 0.15) to exactly 1: `Awake` can run
  while an entrance still has the button at 0.9, and that value must not become the rest size.
- Kill only the component's own tween — never `DOTween.Kill(transform)`, which also kills the
  entrance or a reward punch on the same object.
- Release on `PointerUp` **and** `PointerExit`, and restore the rest scale in `OnDisable` if the
  finger was down when the page closed. Otherwise a button pressed during a page switch comes back
  small ("sticky scale").

## 4. Result screens and optional offers

- Start with the outcome, then explain the earned reward and progress. Keep the primary action
  stable as counters advance. Respect existing reveal timing, Back behavior and dismissal.
- Take offer priority from the approved flow. A visual refresh alone gives no reason to delay
  the free action or add ads. Keep exit and decline readable and easy to reach. Do not shift
  controls beneath a pending tap. Show the real price or reward before accepting input.
- When the brief calls for emphasis, isolate the effect on its own transform or material.
  Stop it on disabled, consumed or unavailable states. At paused time scales use an appropriate
  clock and verify interruption, reopening, cancellation and repeated taps.
- Preserve test stubs and offline mode where specified. Confirm once-only rewards and no balance
  change on cancellation. Check both the initial result and an already-claimed replay.

## 5. Reward flights ("coins fly into the counter")

The flight is the reward. Rules:

- **Fly on the screen that shows the counter.** A reward earned on a popup that is about to close
  (Win, Gift) is *queued* and played when the destination screen opens (after its own entrance,
  ~0.35 s). Flying into a counter that is being hidden looks like the coins vanished.
- **The counter starts at the old balance and ticks per arrival**, landing exactly on the real
  balance. Write the balance to the save immediately; only the display is deferred.
- Cap the number of flying items (≈12 coins, 5 hints); big rewards count up in bigger steps.
- Items shrink to ~0.3 as they land and the target icon gets a small punch per arrival — arrivals
  melt into the counter instead of piling on it.
- Fly from the thing that produced the reward (the claimed pin, the daily banner, the button), or
  from the middle of the screen when there is none.
- A collected world object (a coin pin on a map) disappears **and stays gone**: persist the claim
  before the animation, and verify by reopening the screen that it does not come back.
- Tools: NeoxiderTools `AnimationFly` (`Neo.UI`), or `UIParticleAttractor` from
  `com.coffee.ui-particle` for a particle-based version.

## 6. Tween hygiene

- Raise DOTween capacity at startup before the first burst
  (`DOTween.SetTweensCapacity(500, 200)` from a `RuntimeInitializeOnLoadMethod(BeforeSceneLoad)`):
  auto-growth mid-animation logs a warning and hitches on the frame of the first big entrance.
- `SetLink` every infinite tween (`SetLoops(-1)`), or it outlives its page.
- `SetUpdate(true)` for anything that must move while the game is paused.
- Every fade ends with an `OnComplete` that pins the final state (`alpha = 1`, `blocksRaycasts = true`,
  rest scale). A fade interrupted by a page switch, or run on a slow frame, otherwise strands an element
  half-transparent ("the coin pill is sometimes see-through").

## 7. What to verify (and how)

- Capture the page at the start, during the transition and after settling. Pause the actual
  animation clock or sample rendered frames. Unscaled tweens continue with timeScale zero. A screenshot
  after the animation finished proves nothing (see [playmode-qa-automation.md](playmode-qa-automation.md)).
- Tap each button at its centre *during* the entrance through `EventSystem.RaycastAll`: an invisible
  item must not be hit.
- Press a button, switch pages while holding, come back: its scale must be exactly the rest scale.
- Collect a reward, reopen the screen, restart the app: the balance matches and nothing respawns.

## 8. First-visit explainer card

A system the player may not understand (a city to light, a collection, a streak) gets one short card the
first time its screen opens: a title, two lines of plain benefit ("light up the buildings, collect coins
every day"), the number the player gets (read from the economy config, never typed into the text), and one
button.

- The card sits inside the screen's page, above a dim, popping in with the page's own motion.
- **Paint the screen's true state first, then show the card**, and start any reveal animation (buildings
  lighting up) only when the card closes. Never let the authored scene state show behind it.
- Back closes the card like its button. The "seen" flag lives in the profile and is saved on dismissal;
  an older save has no flag, so existing players see the card once on the next visit.
- Build it from the project's own popup so it shares the kit art, and give it a contract test (wired,
  closed by default, child of the screen) and a profile test (shown once, remembered).

## 9. Curved or styled titles

Search first (Prime Rule): a maintained TextMeshPro effects package already does arcs, waves, tilts and
per-character animation, and one that is installed or free beats code you maintain. Evaluate it for
compatibility with the project's Unity and TMP versions, license, and whether it can drive a single static
title cheaply. Write a small vertex modifier only when that evaluation fails or the need is one static
curve and integrating the package costs more than the modifier (a TextMeshPro component that lifts each
glyph by an `AnimationCurve` and turns it to the slope is about a hundred lines, one mesh, no extra draw
calls). Record which way it went and why: a custom modifier with no recorded search is the failure the
Prime Rule exists to prevent.
