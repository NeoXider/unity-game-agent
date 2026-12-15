# Checking a reskinned or localized Unity game

Use the cases affected by the change. Put the evidence in the existing QA brief. A useful row
records the starting save, visible cue, action, expected result, observed result, device or viewport,
locale and capture. Tag states that were inspected visually separately from driven transitions.

For a full [redesign](ui-redesign.md), record [required states and actual coverage](ui-review.md) separately.

## Test what the player sees

- Before wiring a reskin, map the visible artwork and caption to a destination. Review every
  occurrence of repeated icons. A top basket named `btnOpenProfile` and a bottom basket named
  `btnShop` can both pass name-based button tests while leading to different pages. Start from
  both visible positions, check the top hit and assert the resulting page and Back destination.
  Check profile access separately. Include newly instantiated prefabs and overlays.
- Measure after the layout pass and opening tween have settled. Compare the dialog centre and
  bounds to its **actual safe parent** in one coordinate system. For top-left coordinates use
  `x = (parent.rect.width - panelWidth) / 2`. A 760-wide card at x=100 is 60 units left of
  centre in a 1080-wide frame. Test the common dialog helper on short and multiline content,
  with the keyboard or asymmetric insets if applicable. Check the header, body and footer together.
- Equal RectTransforms can show unequal icons. Compare opaque bounds, visual centre and padding
  of the rendered artwork. Use a consistent visual box inside a separate hit target. Preserve
  aspect ratio, inspect on/off overlays and verify disabled and pressed states in Settings and Pause.
- For a screen-wide review, inventory reachable states from the current GDD, scenes and runtime
  routes. Match each to a capture and action result, including blocked, empty and claimed states.
  Group captures by route on labelled contact sheets, then zoom into text, seams and tap targets.
  Count unique states separately from frames. A contact sheet cannot prove reachability or timing.

## Catch stale state

| Path | Assertion that catches the regression |
|---|---|
| Finish the last level of a page → collect → dismiss offers → Home → Levels | The play CTA, highlighted number and page agree with the newly unlocked level **without reloading**. Example for ten per page: complete 10, see 11 on page two, verify 12 is locked and start 11. Loading a save already on 11 can hide the bug. |
| Replay an earlier stage → Pause → Levels → Back | Where this route exists, the selected stage and return destination follow the current attempt. Check the furthest unlock again on Home. Test locked and final entries, zero lives and persistence separately. |
| Pick up → release outside, on the same slot or on an illegal target | Wait for snap-back. Compare inventory, score, original tint, material/renderer colour, selection, target highlights, ghost and input lock with the pre-drag state. Then do a legal move. |
| Lose focus or cancel mid-drag | Verify cleanup once, including pointer ownership. A second pointer must not complete the first pointer's move. Preserve intentional hints and disguised-item tint. |
| Offline standings or simulated transactions | Only when specified, exercise rank changes around the player and bottom rows, persistence and clock boundaries. Check cancel, retry and single reward delivery without external calls, real payments or friend services. |

Keep the product's actual progression and cancellation rules. Exercise real input for device claims.
See [QA workflow](../roles/qa.md) and [capture guidance](ui-screenshot-truth.md).

## Localization is a state change

1. Reuse the game's locale store and text binding. Keep saved IDs, offer logic, analytics keys
   and test locators independent of translated captions. Audit prefabs, hidden roots, pooled UI,
   dynamic labels, timer units, reward formatting, button variants and tutorial messages.
2. Check missing keys and placeholder parity, including rich text, sprite tags and escaped braces.
   Check the actual font and fallback glyphs. Exercise longest strings and large counters at the
   smallest supported width. Inspect wrapping, clipping and readability after autosizing.
3. Isolate preferences in tests and restore them even on failure. Start with **no language key**
   to verify the specified first-run default. Switch both ways while the game is running. Revisit
   the HUD, persistent Home layer, dialogs and newly created content. Verify persistence after a
   reload and preservation of progress, mute state and pending rewards. A forced test locale alone
   cannot verify defaults. Native language names in the selector may be intentional.
4. Report exactly which locales, routes and aspect ratios ran. Keep the original repro as a
   regression even when an easier seeded state is also useful.
