# SOURCES.md — vendored library subset (R6-E)

Checked and vendored 2026-12-04 (+07) by the R6-E implementer, from the
VM, independently of the R6-LIB evaluation (its `manifest.json` /
`LIBRARY_EVALUATION.md` were the scope input, not the license evidence).
Every license below was re-checked from its origin on 2026-12-04 before
any file was committed to this directory.

Subset rule: ONLY assets serving `richness_floor_coverage` or the golden
S02 13-category list in the R6-LIB manifest — no whole sets vendored.
Every vendored file: valid XML, has a `viewBox`, 0 embedded raster, 0
text/font dependency, 0 script/`on*`/external reference after sanitize.

## License checks (re-verified 2026-12-04)

| Set | License (checked) | Check source (2026-12-04) |
|---|---|---|
| fluent-emoji-flat | MIT | Iconify collections API `license` object (`https://api.iconify.design/collections?prefixes=...`, SPDX `MIT`, url `https://github.com/microsoft/fluentui-emoji/blob/main/LICENSE`) + `iconify/icon-sets` `collections.md` ("Fluent Emoji Flat — License: MIT"). License text fetched verbatim from the raw LICENSE URL. |
| noto | Apache 2.0 | Iconify collections API (`SPDX Apache-2.0`, license url `https://github.com/googlefonts/noto-emoji/blob/main/svg/LICENSE`) + `collections.md` ("Noto Emoji — License: Apache 2.0"). DISCREPANCY: the linked `svg/LICENSE` file itself returned HTTP 404 on 2026-12-04 (both raw fetch and page fetch). Recorded in `NOTICE.md`; re-check before push. The noto-emoji root `LICENSE` fetched the same day is an OFL font license — NOT the emoji SVG license; it was not used. |
| game-icons | CC BY 3.0 (per author; a few CC0) | `https://github.com/game-icons/icons/blob/master/license.txt` read verbatim (CC BY 3.0, "Each sub-folders … correspond to a different contributor", "include a mention 'Icons made by {author}'") + Iconify collections API (`CC BY 3.0`, same license URL) + `collections.md` ("Game Icons — License: CC BY 3.0"). Authors below come from the upstream folder of each file. |
| openmoji (runtime only) | CC BY-SA 4.0 | Iconify collections API. Not vendored. See `RUNTIME_ATTRIBUTION.md`. |
| twemoji (runtime only) | CC BY 4.0 | Iconify collections API. Not vendored. See `RUNTIME_ATTRIBUTION.md`. |
| Kenney | CC0 1.0 | `https://kenney.nl/support` ("all game assets … are public domain licensed (CC0)", "Attribution is not required"). License is clean; the FORMAT/download is the blocker — see "Not vendored" below. |
| unDraw | Custom (pack distribution forbidden) | `https://undraw.co/license` (R6-LIB, re-affirmed: distributing assets in packs is excluded). Not vendored, not downloaded. |

## Vendored files and their exact sources

### fluent-emoji-flat (MIT, Microsoft Corporation)

Downloaded via the same public endpoint the repo already uses
(`modules/iconify_engine.py`): `GET https://api.iconify.design/{prefix}/{name}.svg`,
no API key.

| File | Source URL |
|---|---|
| `fluent-emoji-flat/castle.svg` | https://api.iconify.design/fluent-emoji-flat/castle.svg |
| `fluent-emoji-flat/newspaper.svg` | https://api.iconify.design/fluent-emoji-flat/newspaper.svg |
| `fluent-emoji-flat/whale.svg` | https://api.iconify.design/fluent-emoji-flat/whale.svg |

### noto (Apache 2.0, Google Inc)

Same endpoint as above.

| File | Source URL |
|---|---|
| `noto/mountain.svg` | https://api.iconify.design/noto/mountain.svg |
| `noto/office-building.svg` | https://api.iconify.design/noto/office-building.svg |
| `noto/palm-tree.svg` | https://api.iconify.design/noto/palm-tree.svg |
| `noto/whale.svg` | https://api.iconify.design/noto/whale.svg |
| `noto/vertical-traffic-light.svg` | https://api.iconify.design/noto/vertical-traffic-light.svg |

### game-icons (CC BY 3.0, per-author)

Taken from the upstream repo clone (`https://github.com/game-icons/icons`,
shallow clone 2026-12-04, 22 MB) so each file carries its contributor
folder = author (the Iconify API does not return per-icon authors).
Attribution per file is in `NOTICE.md` and `manifest.json`.

| File | Upstream path (folder = author) |
|---|---|
| `game-icons/bridge.svg` | `lorc/bridge.svg` |
| `game-icons/stone-bridge.svg` | `delapouite/stone-bridge.svg` |
| `game-icons/chest.svg` | `delapouite/chest.svg` |
| `game-icons/nest-eggs.svg` | `delapouite/nest-eggs.svg` |
| `game-icons/oyster-pearl.svg` | `delapouite/oyster-pearl.svg` |
| `game-icons/park-bench.svg` | `delapouite/park-bench.svg` |
| `game-icons/temple-gate.svg` | `delapouite/temple-gate.svg` |
| `game-icons/habitat-dome.svg` | `delapouite/habitat-dome.svg` |
| `game-icons/rock-golem.svg` | `delapouite/rock-golem.svg` |
| `game-icons/castle-ruins.svg` | `delapouite/castle-ruins.svg` |
| `game-icons/wooden-fence.svg` | `lorc/wooden-fence.svg` |
| `game-icons/desk.svg` | `delapouite/desk.svg` |
| `game-icons/desk-lamp.svg` | `lorc/desk-lamp.svg` |
| `game-icons/lava.svg` | `sbed/lava.svg` |
| `game-icons/tv-tower.svg` | `delapouite/tv-tower.svg` |
| `game-icons/office-chair.svg` | `delapouite/office-chair.svg` |
| `game-icons/trash-can.svg` | `delapouite/trash-can.svg` |
| `game-icons/street-light.svg` | `delapouite/street-light.svg` |
| `game-icons/dust-cloud.svg` | `lorc/dust-cloud.svg` |
| `game-icons/shattered-glass.svg` | `lorc/shattered-glass.svg` |

## Transformations applied at vendoring time (all files)

1. XML parse; removed `script` / `foreignObject` / `iframe` / `<image>` /
   `<text>` elements (none were present in the 28 chosen files — the step
   is a guard, verified by re-inspection), `on*` attributes, external
   `href`s, and font attributes.
2. `id` attributes (gradient/clipPath ids, where present) namespaced to
   `lib-<canonical>-<original>` and all `url(#…)` references updated.
   (No vendored file actually uses a gradient fill — see exclusions.)
3. `width`/`height="1em"` normalised to the viewBox pixel size.
4. game-icons only: removed the leading full-canvas plate path
   (`M0 0h512v512H0z`, unfilled) present in upstream source files — the
   Iconify-served file for the same icon omits it (verified side by side
   for `office-chair` on 2026-12-04) — and normalised the glyph
   `fill="#fff"` to `fill="currentColor"` to match the Iconify-served file.
5. Colours otherwise unchanged in the committed files. Recolour is a
   resolve-time operation only (`modules/library_assets.py`).

## Inspected but NOT vendored (residuals — do not silently re-add)

| Candidate | Reason (measured 2026-12-04, this run) |
|---|---|
| `noto:castle` | 14 distinct fills (>8 recolour rule, COMPOSER_PLAN §6 / eval §5). Registry `castle` painter leads the category. |
| `noto:house` | 12 distinct fills (>8). Houses are covered by the repo's arch modules. |
| `noto:newspaper` | 1 baked gradient fill (`url(#…)`). Fluent-emoji-flat `newspaper` (0 gradients) covers the golden category instead. |
| `noto:sunset` | 12 gradient fills, 18 fills total. Registry `sun`/`sunset_sun` painter leads. |
| `noto:volcano` | 10–12 gradient fills (R6-LIB counted 10; this run counted 12 `url(#…)` fills). Registry `volcano` leads. |
| `game-icons:newspaper` | Exists upstream (Delapouite) but duplicates the `newspaper` stem; only the fluent-emoji-flat file was vendored to keep one canonical per stem. |
| `game-icons:vertical-traffic-light` | Does not exist (no such upstream file; traffic-light glyphs are `traffic-lights-*`). The noto file was vendored instead. |
| `game-icons:f1-car` | Exists as a name, but is the wrong vehicle type for a street car (R6-LIB). Not vendored; registry cars lead. |
| Kenney (any pack) | CC0 is clean, but NO file could be downloaded from this VM: the Background Elements pack page (HTTP 200) exposes no usable download link in static HTML (the `download-link/` href is JS-driven/empty), and the signed-download endpoint pattern from R6-LIB returns `forbidden`/`not found` without a browser session. Zero Kenney files vendored; needs a human browser download + an upscale check at 1080×1920 before any Kenney PNG enters the repo. |
| unDraw (any) | License forbids distributing assets in packs and automated download without consent. Zero files, deliberately not downloaded. |
| Open Peeps (any) | People-parts only; original bundle needs a human $0 Gumroad checkout (no direct URL/API found). Hero must stay the vector rig. Zero files. |
| openmoji / twemoji (any) | CC BY-SA 4.0 / CC BY 4.0 with share-alike/attribution duties + multi-colour/gradient fills resist palette unification. Kept as runtime fallback only, with `RUNTIME_ATTRIBUTION.md`. Zero files vendored. |
| Flaticon | Proprietary free-tier per-author attribution + no-resale clause; excluded in R6-LIB. Zero files. |

## Recolour notes (per asset, in `manifest.json`)

- `recolor_mode: "roles"` — flat fills (≤8, no gradients); resolve-time
  role mapping (body/trim/accent) applies. game-icons glyphs are single
  `currentColor` fills → body colour + INK stroke.
- `recolor_mode: "original"` — `noto:vertical-traffic-light` only: the
  lamp colours carry meaning (red/amber/green); resolve returns the
  original colours with the note "không recolor được" recorded in
  `modules/library_assets.py`. Palette unification for that asset comes
  from the single atmosphere pass, not from recolour.
