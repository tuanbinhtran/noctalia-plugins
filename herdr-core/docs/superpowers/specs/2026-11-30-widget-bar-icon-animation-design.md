# Widget bar icon animation

## Goal

Add subtle status-driven animation to the Herdr Core bar widget so working and attention states are easier to notice. This is a local implementation for visual review before deciding whether to keep it.

## Design

Keep the existing imperative `barWidget` API and status mapping. Set a 250 ms widget update interval and use `update()` to change the glyph/color only while animation is warranted; do not animate idle or offline states.

- While work is active (`tone == "working"`), cycle a small set of glyph frames to suggest a spinner.
- When attention items exist (`#attention > 0`), gently alternate the glyph color to create a pulse. This includes urgent and unseen-done items, matching the existing attention count.
- Preserve status priority: offline remains static; attention animation takes priority over working animation, as attention tones already do.
- Reset frame/color state when the status changes or animation stops. Keep count, tooltip, click behavior, and static tone colors unchanged outside animation.

Noctalia documents periodic widget `update()` calls and imperative `setGlyph`/`setGlyphColor`, but no native bar-icon animation API. The result is discrete frame/color changes, not smooth motion. A custom animated image is rejected for this trial because it adds assets and complexity without improving the first visual test.

## Review criteria

On a running local Noctalia bar, verify the working glyph cycles, attention color pulses, offline/idle remain static, and attention takes priority when both conditions are present. Check that text/count, tooltip, and click behavior remain unchanged. Adjust cadence or frames only after visual review.
