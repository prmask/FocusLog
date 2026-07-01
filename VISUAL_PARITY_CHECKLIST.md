# Visual Parity Checklist — FocusLog

Use this to verify the built app matches `FocusLog Design Reference.html` pixel-for-pixel.
Open the reference in a browser next to the running app. Check each item; if it fails, tell
Claude Code exactly which line failed and point it at the matching frame in the reference.

How to read it: every box is a pass/fail you can eyeball. Hex values are exact — sample them
with a color picker if unsure. "ref" = the matching frame in the design reference HTML.

---

## 0. Global tokens (check once, applies everywhere)

- [ ] `ctk.set_appearance_mode("dark")` is set
- [ ] Window/background = `BG_APP` #1a1b1e; cards/popup body = `BG_PANEL` #22242a
- [ ] Inputs / inset wells / even rows = `BG_INPUT` #16181c; odd rows = `BG_ROW_ODD` #1c1e23
- [ ] 1px borders = `BORDER` #34373d; subtle dividers = `BORDER_SOFT` #2a2c31
- [ ] Text ramp: primary `TEXT` #e9eaec · dim #a7a9ad · faint #7e8085 · ghost #5c5e63
- [ ] Accent teal = `ACCENT` #3dd7c4; ink on accent = `ACCENT_INK` #0c2622; danger = #e0533d
- [ ] Category colors pulled from `CAT` map (Deep Work #46d6b0, Admin #f0b54a, Distraction
      #e0533d, Break #5aa3e8, Unlogged #5c5e63) — never hardcoded per-widget
- [ ] Fonts: UI = Space Grotesk (fallback Segoe UI); mono = JetBrains Mono (fallback Consolas)
- [ ] Corner radius: cards/popups 14 · buttons/inputs 9 · pills 999 · chips 4
- [ ] No raw color hex inline in widgets — all come from `theme.py`

---

## 1. Popup (Screen 1) — ref: Popup frame

- [ ] Card ~400px wide, radius 14, `BG_PANEL`, 1px `BORDER`
- [ ] Title "What are you working on?" 16px / weight 500 / `TEXT_DIM`; ✕ is a small bordered button top-right
- [ ] Task field: `CTkEntry`, `BG_INPUT`, radius 9, 15px, autofocused
- [ ] Category + Project: two equal-width `CTkOptionMenu` in a row, each with a mono 10px UPPERCASE label above
- [ ] Interval row: 4 buttons `15m 30m 60m 90m`; **active** = fill #23423d / text #8fe6d6 / border `ACCENT`; others transparent w/ `BORDER`
- [ ] "NEXT CHECK-IN" label left, computed `fires at HH:MM` right in teal mono; updates when you click an interval
- [ ] Log It = primary, `ACCENT` fill, `ACCENT_INK` text, weight 600
- [ ] Same as Last = secondary, transparent, 1px `BORDER`, `TEXT_DIM`
- [ ] Footer divider, then `Last: {task} · {project} · {time}` (faint label, task in `TEXT_DIM`)
- [ ] Behavior: Enter = Log It · ESC = snooze · always-on-top · centered

---

## 2. Dashboard (Screen 2) — ref: Dashboard frame

**Top bar**
- [ ] Teal rounded logo mark + "FocusLog" 17px / 700, left
- [ ] Center week label in mono `TEXT_DIM`
- [ ] Streak pill (`BG_INPUT`, radius 999, 🔥 + mono number in #f0b54a + "day streak")
- [ ] Run Weekly Review = `ACCENT` primary button, right; 1px bottom border under whole bar

**Top stat strip** (4 tiles: Tracked Today / Focus Ratio / Check-ins / Avg Session)
- [ ] 4 equal-width `BG_INPUT` cards, radius 10; mono UPPERCASE label + big mono value + sub-label

**Left — summary cards** (Deep Work / Distraction / Admin / Unlogged)
- [ ] `BG_INPUT`, radius 10, **3px left border in the category color**
- [ ] Header (dot + name + delta) · big mono metric in category color + "% of day" · thin progress bar · faint detail line
- [ ] Cards are top-aligned and content-height — NOT stretched to fill the column

**Center**
- [ ] Today's timeline = single horizontal stacked bar, segments by category color, hour-tick axis in faint mono below
- [ ] This week by project = horizontal bars in teal ramp (#3dd7c4→#17443f by rank), value in mono at right, biggest on top; thin bars, small gaps
- [ ] One-line category legend under the bars

**Right — recent logs**
- [ ] `CTkScrollableFrame`, zebra rows (`BG_INPUT` / `BG_ROW_ODD`), newest first
- [ ] Row = time (mono faint) · task (`TEXT`) + project (`TEXT_GHOST`), both ellipsized · 8px category square at right
- [ ] No text truncated mid-word

---

## 3. Weekly Review (Screen 3) — ref: Weekly Review frame

- [ ] Header "Weekly Review — Week NN" + date range right
- [ ] Spinner / progress state while the Claude call runs
- [ ] Left report panel renders rendered widgets (NOT raw markdown):
  - [ ] Honesty bar: label + teal `CTkProgressBar` + mono %
  - [ ] Category table: color dot + name + `hours · pct%` in mono
  - [ ] Project table: name + hours
  - [ ] AI Observations: bullets with teal `›` markers
  - [ ] One Recommendation callout: bg #15302c, teal border, soft teal text
- [ ] Right charts (matplotlib, dark): donut (`width=0.32`, center "28.5 / hrs logged") + grouped this-vs-last bars w/ legend
- [ ] Bottom bar: "Report saved · Copied to Obsidian ✓" · deletion counts · Yes, Delete Raw Data (DANGER) + Keep Raw Data (secondary)

---

## 4. Delete Confirmation (Screen 4) — ref: Delete frame

- [ ] Modal `CTkToplevel` ~380px, centered, dimmed backdrop behind it
- [ ] Amber ⚠️ tile: 38px rounded square, bg #3a2f17
- [ ] Title "Delete Raw Data?" 17px / 600; body in `TEXT_DIM` 13px with real counts
- [ ] Yes, Delete Everything = DANGER button; Cancel = secondary
- [ ] "This cannot be undone" caption in `TEXT_GHOST` 11px, centered

---

## 5. Charts — the dark-styling gate (every matplotlib figure)

- [ ] `fig.patch.set_facecolor("#22242a")` and `ax.set_facecolor("#22242a")`
- [ ] All spines hidden; tick labels in a light/faint color
- [ ] No white backgrounds anywhere (this is the #1 thing that breaks the dark look)
- [ ] Figure sized in pixels AFTER the host frame has settled (`self.after(150, self._draw_charts)`)

---

## 6. Fonts (exact match)

- [ ] Space Grotesk + JetBrains Mono installed (or bundled + registered via `AddFontResourceEx`)
- [ ] If falling back to Segoe UI / Consolas, the layout still holds — only the typeface differs
