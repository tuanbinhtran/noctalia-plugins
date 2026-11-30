# Widget Bar Icon Animation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a local, visually reviewable working spinner and attention pulse to the Herdr Core bar widget.

**Architecture:** Keep status selection and presentation in `bar.luau`. The widget's periodic `update()` callback advances animation only for working or attention states; existing static rendering remains for idle/offline. No new dependencies or assets.

**Tech Stack:** Luau plugin entry, Noctalia `barWidget` and runtime APIs.

## Global Constraints

- Keep the existing bar count, tooltip, click behavior, and tone/status priority.
- Update at 250 ms; offline and idle remain static.
- Urgent attention pulses every 250 ms and wins over working animation; unseen-done attention stays static.
- Keep animation local to `bar.luau`; add no dependencies or assets.

---

### Task 1: Add and visually inspect status animation

**Files:**
- Modify: `bar.luau`

**Interfaces:**
- Consumes: existing `status.view` fields `tone`, `attention`, `feed`; existing `render()` presentation.
- Produces: `update()` advances the working glyph frame every 500 ms or urgent attention color phase every 250 ms, while `render()` continues to update status, count, tooltip, and click behavior.

- [x] Set the 250 ms update interval and keep animation phases in the widget entry.
- [x] Cycle valid Tabler loader glyphs every 500 ms while working. Pulse urgent attention color every 250 ms; reset frame and pulse phase only when tone changes.
- [x] Run `../scripts/test.sh herdr-core` and `noctalia plugins lint .` from the plugin directory.
- [x] Reload Noctalia and visually confirm the live attention pulse and unchanged count.
- [ ] Visually inspect the working-only spinner; it remains unobserved because two current attention items take priority.
- [x] Keep the preview widget on `bar.default.start` and implementation on the feature branch for review.
