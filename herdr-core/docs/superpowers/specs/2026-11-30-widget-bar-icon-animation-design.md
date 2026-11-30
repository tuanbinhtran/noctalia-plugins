# Widget bar icon animation

## Goal

Add subtle status-driven animation to the Herdr Core bar widget so working and attention states are easier to notice. This is a local implementation for visual review before deciding whether to keep it.

## Design

Keep the existing imperative `barWidget` API and status mapping. Set a 250 ms widget update interval and use `update()` to change the glyph/color only while animation is warranted; do not animate idle or offline states.

- While work is active (`tone == "working"`), cycle a small set of glyph frames every 500 ms to suggest a spinner.
- When urgent attention items exist (`tone == "urgent"` and `#attention > 0`), alternate the glyph color every 250 ms. Done attention keeps its static glyph color.
- Preserve status priority: offline remains static; urgent attention animation takes priority over working animation, as its tone does.
- Reset the frame and pulse phase only when the tone changes. Keep count, tooltip, click behavior, and static tone colors unchanged outside animation.

Noctalia documents periodic widget `update()` calls and imperative `setGlyph`/`setGlyphColor`, but no native bar-icon animation API. The result is discrete frame/color changes, not smooth motion. A custom animated image is rejected for this trial because it adds assets and complexity without improving the first visual test.

## Review criteria

On a running local Noctalia bar, verify the working glyph cycles every 500 ms, urgent attention color pulses, done attention remains static, and offline/idle remain static. Check that text/count, tooltip, and click behavior remain unchanged. Adjust cadence or frames only after visual review.
