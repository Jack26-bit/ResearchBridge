# ResearchBridge Design System

**Aesthetic direction:** A private rare-books reading room run by a very precise machine — calm, warm, exacting, archival. Evidence is the central visual differentiator: claims carry reference numerals, sources sit in the margin or slide in as a printed page, and published author statements are typographically distinct from AI-suggested synthesis.

---

## 1. Colour Tokens (`shared/styles/tokens.css`)

| Role | Vellum (Light) | Reading Room (Dark) | Contrast & Use |
| --- | --- | --- | --- |
| Background (`--bg`) | `#F3EEE4` | `#12110E` | Primary paper / reading-room canvas |
| Surface (`--surface`) | `#FAF7F0` | `#1B1914` | Cards, panels, inputs, sidenotes |
| Raised (`--surface-raised`) | `#FFFDF8` | `#24211B` | Drawers, command bar, tooltips |
| Ink (`--ink`) | `#17150F` | `#ECE6D8` | Primary body & heading text (> 14:1) |
| Graphite (`--graphite`) | `#4A463E` | `#A9A193` | Secondary text, labels, em-dash `not_reported` (> 6.5:1) |
| Rule (`--rule`) | `#D9D0BF` | `#34302A` | Hairline borders & booktabs mid-rules |
| Oxblood (`--oxblood`) | `#6B1F24` | `#CE737C` | Links, focus rings, active indicators (AA verified: > 5.0:1 on `--surface`) |
| Oxblood Fill (`--oxblood-fill`) | `#6B1F24` | `#8B2C34` | Primary button background with `#FAF7F0` ink (> 6.8:1) |
| Brass (`--brass`) | `#9C7A3C` | `#C2A05E` | Hairline ornaments, progress fills, active sidenote rule (never body text) |
| Verdigris (`--verdigris`) | `#2F5D57` | `#6FA79E` | `Published` provenance mark |

- **Paper grain:** Inline SVG noise at `3.5%` opacity on `body::before` in the web app only; disabled in the Chrome extension (`.rb-extension`) and when `prefers-reduced-motion: reduce`, `prefers-reduced-transparency: reduce`, or `[data-reduced-motion="true"]` is set.
- **Border radii:** `2 px` on paper/table/card surfaces (`--radius-paper`), `4–6 px` max on buttons/inputs/overlays.

---

## 2. Self-Hosted Typography

All fonts are self-hosted via `@fontsource/*` (zero runtime Google Fonts requests in web or extension):

| Role | Typeface | Scale & Rules |
| --- | --- | --- |
| Display (`--font-display`) | **Libre Caslon Display** | Page titles & landing headline (`>= 40 px`, `-0.01em` tracking) and topbar wordmark |
| Reading (`--font-reading`) | **Source Serif 4** (`opsz` variable) | Summaries, answers, excerpts, titles (`18 px`, `1.55` line-height, `66–72 ch` measure) |
| Interface (`--font-ui`) | **IBM Plex Sans** | Navigation, buttons, labels, forms, table headers; `all-small-caps` for section/provenance labels |
| Data (`--font-mono`) | **IBM Plex Mono** | arXiv IDs, DOIs, chunk IDs, page numbers, metrics (`tabular-nums lining-nums`) |

---

## 3. Signature Elements

1. **Evidence as marginalia (`Sidenote.tsx`):** Superscript Plex Mono reference numerals link bi-directionally to Tufte-style margin sidenotes (`> 1080 px`) or bottom sheets (`<= 1080 px`).
2. **Typographic provenance marks (`ProvenanceMark.tsx`):** `■ PUBLISHED` (verdigris small caps) vs `□ AI SUGGESTED` (oxblood italic small caps + dotted underline `.rb-ai-text` on suggested prose). Never pills; never identical treatment.
3. **Source drawer (`SourceDrawer.tsx`):** Radix Dialog + Motion slide-in passage viewer with an animated SVG highlighter stroke drawing left-to-right once over the cited excerpt.
4. **Journal comparison matrix (`ComparisonMatrix.tsx`):** Booktabs rules (2 px top/bottom, 1 px mid-rules, no vertical lines, no zebra stripes), sticky paper column, `—` em-dash with tooltip for `not_reported`.
5. **Catalogue cards & typeset progress (`CatalogueCard.tsx`, `ProgressLine.tsx`):** Mono call number, small-caps access/licence line, bottom ingestion rule.
6. **Command bar (`CommandBar.tsx`):** `⌘K` / `Ctrl K` search-and-jump palette.
7. **Section rail (`SectionRail.tsx`):** Sticky left rail with page ranges and inline `LOW_CONFIDENCE` warnings.

---

## 4. Motion Rules (`motion`)

- **Durations:** `120–180 ms` hover/press, `200–280 ms` drawers/panels, `450–700 ms` only for the one signature moment per page.
- **Easing:** `cubic-bezier(0.2, 0, 0, 1)` entrances, `cubic-bezier(0.4, 0, 1, 1)` exits.
- **Budget:** At most one signature animation per page, playing once (never looping). Animate only `transform` and `opacity` (and SVG `pathLength` in the Source Drawer).
- **Reduced motion:** `prefers-reduced-motion` or the Settings override sets durations to `0 ms` and displays final states immediately.

---

## 5. Do Not Use List

- No purple/blue/neon gradients, gradient text, glowing orbs, aurora/mesh blobs, sparkle icons, or robot/brain illustrations.
- No glassmorphism cards, frosted blurred navbars, or coloured glow shadows.
- No generic bento grids or 3-column icon-above-heading feature rows.
- No Inter, Poppins, Montserrat, Space Grotesk, Outfit, Manrope, DM Sans, Plus Jakarta Sans, Sora, Urbanist, Roboto, Open Sans, or system-default primary fonts.
- No emoji in UI, no rainbow pill badges, no oversized border radii (`> 6 px`).
- No marketing clichés ("Unlock", "Supercharge", "Revolutionize", "Seamless", "Elevate", "Next-gen", "AI-powered", "the first").
- No fabricated citations, statistics, logos, or placeholder text.
