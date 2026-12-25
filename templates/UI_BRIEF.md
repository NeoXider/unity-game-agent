# UI brief

Fill only the affected sections. Reuse existing GDD and design decisions. This is a working
plan for uGUI/TMP, UI Toolkit or the existing game stack.

## Scope and visual direction

- Player goal and first visible action:
- Approved reference(s), owner, revision and permitted use:
- Reference controls: style only / exact approved layout / selected components
- Preserve: game rules, save IDs, controls, copy, existing art or other requirements
- Change: named defects, visual targets, new content and excluded scope
- Stack, startup scene, runtime view factory and active build profile:
- Device, orientation, viewport, safe insets and localization requirements:

## Screen inventory

| Visible route and starting save | State and primary action | Destination / Back | Required profile and locale | Reference / before |
|---|---|---|---|---|
| [entry and trigger] | [normal / edge state] | [observable result] | [width × height, insets, locale] | [source] |

## Shared visual rules

| Family | Reference measurement or decision | Runtime owner | Acceptance |
|---|---|---|---|
| Background and board | [crop, bleed, contrast, contact line] | [scene / panel] | [smallest screen] |
| Typography | [licensed face, fallback, size floor, outline] | [style / material] | [longest string, digits] |
| Icons and buttons | [visible bounds, gutters, hit area, feedback] | [shared control] | [normal, pressed, muted, disabled] |
| Modal | [safe parent, padding, title, dismiss, footer] | [shared frame] | [centre, wrapping, input blocking] |
| Objects | [scale, silhouette, pivot, light, shadow] | [sprite set / atlas] | [actual play size, selected, returned] |

## Redesign coverage and corrections

- Frozen review plan and supported viewport, safe-area and locale combinations:
- Background layers, source ratios, fit mode, crop focus and protected regions:
- Common controls and all screens using them:
- Final candidate revision, independent review and outstanding blockers:

| Finding ID | State and profile | Before and expected behavior | Fix and revision | After, input trace and verdict |
|---|---|---|---|---|
| [ID] | [route, variant, size, locale] | [frame, measured defect] | [change] | [repeat on same profile] |

## Pilot and rollout

- Representative live screen, dense state and difficult modal:
- Motion start, midpoint, final and interruption behavior:
- Artwork source → runtime asset → consumers, including hidden variants:
- Critical defect that must fail before the fix:
- Review plan, measurable tolerances, device checks and remaining gaps:

Use the existing QA brief for outcomes. Keep raw captures separate from the design spec.
