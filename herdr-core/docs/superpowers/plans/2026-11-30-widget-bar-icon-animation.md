# Widget Bar Icon Animation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a local, visually reviewable working spinner and attention pulse to the Herdr Core bar widget.

**Architecture:** Keep status selection and presentation in `bar.luau`. The widget's periodic `update()` callback advances animation only for working or attention states; existing static rendering remains for idle/offline. No new dependencies or assets.

**Tech Stack:** Luau plugin entry, Noctalia `barWidget` and runtime APIs.

## Global Constraints

- Keep the existing bar count, tooltip, click behavior, and tone/status priority.
- Update at 250 ms; offline and idle remain static.
- Attention pulse includes urgent and unseen-done attention entries; it wins over working animation.
- Leave the implementation local and uncommitted for visual review.

---

### Task 1: Add and visually inspect status animation

**Files:**
- Modify: `bar.luau`

**Interfaces:**
- Consumes: existing `status.view` fields `tone`, `attention`, `feed`; existing `render()` presentation.
- Produces: `update()` advances the working glyph frame or attention color phase at 250 ms, while `render()` continues to update status, count, tooltip, and click behavior.

- [ ] Set the 250 ms update interval and keep an animation phase in the widget entry.
- [ ] Make working status cycle a short sequence of available glyph frames; make nonempty attention alternate the glyph color between its tone color and `on_surface`. Prefer attention when both states are present. Preserve static offline/idle rendering and reset the phase when animation ends.
- [ ] Run `noctalia plugins lint herdr-core` from the repository root.
- [ ] Reload the plugin in Noctalia and visually inspect working, attention (urgent and unseen-done), idle/offline, and simultaneous working-plus-attention states. Confirm the count, tooltip, and click still work.
- [ ] Leave the code uncommitted for the user's local visual review; adjust cadence or frames only in response to that review.
