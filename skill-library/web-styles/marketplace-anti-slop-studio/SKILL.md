---
name: marketplace-anti-slop-studio
description: Studio-grade, anti-AI-slop art direction and verification rules for Notion Marketplace, Gumroad product gallery slides (2048x1280 Desktop + 750x1500 Mobile), launch thumbnails, and screen-first Remotion product videos. Enforces real product dominance, editorial typography, physical print realism, and bans SaaS-card/Tailwind-slop patterns.
---

# Marketplace Anti-Slop Studio

Design packaging, marketplace galleries, and launch media that look like an independent editorial or hardware studio produced them—never like an LLM-generated Tailwind dashboard.

## 1. Hard Bans (Anti-Reference Audit)

Reject and rebuild any asset that contains any of the following tropes observed in generic AI packaging:

1. **No Eyebrow/Kicker Spam**: Never place an ALL-CAPS tracked label, colored status dot, or micro-pill above a slide headline. Let the headline carry its own authority.
2. **No SaaS Chrome Rails**: Never bracket slides with topbars (`border-bottom`), metadata footer rails (`border-top`), or middle-dot tag strings (`A · B · C`).
3. **No Decorative Numbering**: Never stamp `01 / 07`, `SECTION 01..06`, or step counters unless the slide literally documents a chronological process.
4. **No Uniform Card Grids or Metric Boxes**: Never chop a marketing slide into `2x2` or `3x2` identical white rounded-border stat boxes (`big number + small label`).
5. **No Pill Badge Spam**: Never scatter pastel capsule tags (`border-radius: 999px`) outside genuine inside-the-product UI captures.
6. **No Fake CSS Browser Chrome**: Never draw red/yellow/green traffic-light dots, fake address bars, or synthetic "Duplicate Ready" browser headers around Notion screenshots. Frame real UI with clean natural edges, subtle `1px` hairlines (`rgba(..., 0.08)`), directional elevation shadows, or deliberate canvas edge bleeds.
7. **No Half-Colored Headlines or Costume Monospace**: Never color one random phrase inside a headline green/accent, and never use monospace fonts (`JetBrains Mono`) as decorative "technical" marketing labels. Monospace belongs exclusively to data, dates, code, or real product UI.
8. **No Synthetic HTML Card Videos**: Never assemble launch reels or walkthroughs out of floating rounded HTML boxes and karaoke capsule subtitles when genuine high-DPI browser capture (`playwright-recording`), real interactive cursor/scroll moves, and physical printable sheet renders exist.

## 2. Positive Studio Grammar

### 75-85% Product-Artifact Dominance
- Lead with **real retina (`2x`+) product captures** and **high-DPI physical printable renders**, never abstract diagrams pretending to be the product.
- Trim away dead Notion side gutters and empty viewport margins so real database rows, formulas, callouts, and typography stay crisp at gallery thumbnail scale.
- Use **macro crops (`130%-180%`)** and **1- or 2-edge canvas bleeds** so slides feel spatial, tactile, and zoomed-in rather than shrunken floating boxes in empty rooms.

### Restrained Editorial Typography
- Use **sentence case** headlines (`4-9` words, `text-wrap: balance`, tracking `-0.02em` to `-0.03em`). Never `font-weight: 800` shouting when `500-600` plus clean contrast creates sharper poise.
- Limit body copy per slide to at most **1 crisp, concrete sentence** (`40-60ch`, `line-height: 1.45-1.5`).
- Pair at most 2 typefaces with genuine contrast (e.g., optical display serif `Newsreader` paired with clean `Inter`, or restrained single-family `Inter` `600/400`).
- On dark or tinted grounds (`#0D241A`), tint supporting copy from the ground hue (`#D2DFD7`) rather than flat neutral gray (`#888`).

### Physical Print & Elevation Honesty
- Real digital UI frames can carry `10px-16px` top/corner radii when cropped cleanly at a bleed edge; **physical printable sheets (`Letter` / `A4` PDFs) must look like real paper** (`2px-4px` crisp corners, pure paper stock surface, realistic directional contact + cast shadow onto the plane behind them).
- Declare elevation once: never stack a heavy border on top of a blurry neon/dark halo.

### 7-Slide Deck Composition Rhythm
Vary layout energy across the gallery so no two adjacent slides look stamped from one template:
1. **Hero Bleed**: Immediate clarity of product identity and medium (Notion vault + printed output if applicable).
2. **Macro Action View**: Close-up of the highest-urgency workflow (e.g., alert status / action queue).
3. **Architecture Without Boxes**: Clean visual walkthrough of relational flow or database depth using real views, not `01..06` cards.
4. **Tactile Offline / Mobile Spread**: Physical binder/PDF pages paired cleanly with live mobile view.
5. **Contrast Dark-Ground Slide**: Deep brand ground (`#0D241A`) breaking the light cadence to spotlight privacy/safety/handover.
6. **Practical Walkthrough Moment**: Setup flow or family-sharing path without SaaS chrome.
7. **Honest Kit Index / Free vs. Full Comparison**: Clean editorial ledger/table or split artifact showcase—never cluttered `2x2` bento boxes.

## 3. Mandatory Verification Gate (Never Skip)
1. **Before batch production**, generate ONLY Slide 01 (`2048x1280`) prototypes (1-2 distinct creative directions), inspect rendered PNGs directly via `read_file`, fix every crop/font/contrast flaw, and obtain explicit user sign-off.
2. Verify all web fonts (`Inter`, `Newsreader`, etc.) are genuinely loaded before headless Chromium capture (`await document.fonts.ready`).
3. Maintain zero emoticons/emojis across slides, captions, listings, and code.
4. Apply the same discipline across every paired `750x1500` mobile slide: adapt composition cleanly for vertical reading rather than shrinking desktop columns.
