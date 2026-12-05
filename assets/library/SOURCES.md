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

Re-verified 2026-12-05 (round R7-C, from the VM, independently of the
2026-12-04 checks): every license below was re-fetched from its origin;
every vendored file was re-fetched from its recorded source URL and
compared geometry/fills against the committed file (see the
"License checks" table). The noto license-text gap is resolved in this
round — see the noto row. No vendored SVG file was added, removed, or
modified in R7-C; the only new file is `noto-LICENSE.txt` (verbatim
upstream text).

## License checks (re-verified 2026-12-04)

| Set | License (checked) | Check source (2026-12-04) |
|---|---|---|
| fluent-emoji-flat | MIT | Iconify collections API `license` object (`https://api.iconify.design/collections?prefixes=...`, SPDX `MIT`, url `https://github.com/microsoft/fluentui-emoji/blob/main/LICENSE`) + `iconify/icon-sets` `collections.md` ("Fluent Emoji Flat — License: MIT"). License text fetched verbatim from the raw LICENSE URL (HTTP 200 both 2026-12-04 and 2026-12-05). R7-C: each of the 3 vendored files re-fetched from its Iconify source URL (HTTP 200) — viewBox, element count, fills and path data identical to the committed files except the documented `1em` → `32` size normalisation. |
| noto | Apache 2.0 | Iconify collections API (`SPDX Apache-2.0`, license url `https://github.com/googlefonts/noto-emoji/blob/main/svg/LICENSE`) + `collections.md` ("Noto Emoji — License: Apache 2.0"). RESOLVED 2026-12-05 (R7-C): the linked `svg/LICENSE` path returns HTTP 404 because upstream restructured the repo on 2026-09-17 (`svg/` → `2D/svg/`); the license file now published at `2D/svg/LICENSE` was fetched verbatim (raw URL HTTP 200, 574 bytes, contains "Licensed under the Apache License, Version 2.0", SHA-256 in `NOTICE.md` §2) and vendored as `noto-LICENSE.txt`. The repo-root `LICENSE` is the OFL 1.1 font license (HTTP 200, 0 occurrences of "Apache") and does NOT govern the SVGs. The 5 emoji source files exist under `2D/svg/` (HTTP 200 each: `emoji_u26f0`, `emoji_u1f3e2`, `emoji_u1f334`, `emoji_u1f40b`, `emoji_u1f6a6`); their palettes match the vendored Iconify-served files. R7-C: each of the 5 vendored files re-fetched from its Iconify source URL (HTTP 200). |
| game-icons | CC BY 3.0 (per author; a few CC0) | `https://github.com/game-icons/icons/blob/master/license.txt` read verbatim (CC BY 3.0, "Each sub-folders … correspond to a different contributor", "include a mention 'Icons made by {author}'") + Iconify collections API (`CC BY 3.0`, same license URL) + `collections.md` ("Game Icons — License: CC BY 3.0"). Authors below come from the upstream folder of each file. R7-C: `license.txt` re-fetched 2026-12-05 (HTTP 200, 1421 bytes, byte-identical to the `NOTICE.md` §3.1 quotation); each of the 20 files re-fetched from `raw.githubusercontent.com/game-icons/icons/master/<author>/<name>.svg` (HTTP 200 at the claimed author folder for all 20) — path data identical to the committed file after the documented plate-path removal, glyph fill `#fff` → `currentColor` as documented. No attribution correction was needed. |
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

License text: `noto-LICENSE.txt` in this directory — verbatim fetch of
upstream `2D/svg/LICENSE`, 2026-12-05 (see `NOTICE.md` §2 for URL, size,
SHA-256, and why the old `svg/LICENSE` URL 404s). Same endpoint as above.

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

---

# REBUILD-B appendix (2026-12-05, +45 files, total 73)

Checked and vendored 2026-12-05 (+07) by the REBUILD-B implementer.
Scope input: R6-LIB `LIBRARY_EVALUATION.md` / `COMPOSER_PLAN.md` (§2.2,
§6, §1.5), the golden S02 shot, and the independent re-score baseline
(`BASELINE.md`: whale, clock tower, golem, dinosaur herd, bridge, rubble).
Evaluation first: the registry + parameterised painters already cover
many R6-LIB GAPs at 19a5117 (rubble, cracked_ground, layered_clouds,
speed_streaks, dust_burst, fire_hydrant, airship, tower/robot/monster/
bridge/castle, crystal, dome, whale, golem, nest/egg, pearl, jewel,
sun/sunset, lake, cliff) — the library only adds small props/dressing
where no registry/painter canonical of the same name leads, or a
qualified-only support glyph. Hero categories already owned by a
registry/painter canonical were NOT shadowed with a library stem
(see the coverage table below and `modules/focal_registry.py`
`UNMAPPED_FILENAME_STEMS`).

## License re-checks (2026-12-05, fetched from origin, SHA-256)

| Set | License | Fetch (2026-12-05) |
|---|---|---|
| fluent-emoji-flat | MIT | https://raw.githubusercontent.com/microsoft/fluentui-emoji/main/LICENSE — HTTP 200, 1141 bytes, SHA-256 `c2cfccb812fe482101a8f04597dfc5a9991a6b2748266c47ac91b6a5aae15383` |
| noto | Apache 2.0 | https://raw.githubusercontent.com/googlefonts/noto-emoji/main/2D/svg/LICENSE — HTTP 200, 574 bytes, SHA-256 `611ceab36dae96644ca84e8ace6873821790192bf6f73b0d0624a21b24b4b332` (identical to vendored `noto-LICENSE.txt`) |
| game-icons | CC BY 3.0 | https://raw.githubusercontent.com/game-icons/icons/master/license.txt — HTTP 200, 1421 bytes, SHA-256 `fac95252798668fab5ea2cb08338f2ebc6bf894a72b19a15af1ca62f0a6d2e79` (byte-identical to the `NOTICE.md` §3.1 quotation) |
| Kenney | CC0 1.0 | Re-tested: `https://kenney.nl/download-link/1` and `https://kenney.nl/assets/background-elements` both HTTP 403 Forbidden from this VM. Zero files vendored. |
| unDraw | Custom (pack distribution forbidden) | Not re-downloaded; exclusion from R6-LIB stands. Zero files. |

## New vendored files and their exact sources

### game-icons (CC BY 3.0, per-author; upstream repo file is the authority)

| File | Source URL / upstream path | Author |
|---|---|---|
| `game-icons/zeppelin.svg` | https://github.com/game-icons/icons/blob/master/skoll/zeppelin.svg (upstream_path `skoll/zeppelin.svg`) | Skoll |
| `game-icons/coral.svg` | https://github.com/game-icons/icons/blob/master/delapouite/coral.svg (upstream_path `delapouite/coral.svg`) | Delapouite |
| `game-icons/bubbles.svg` | https://github.com/game-icons/icons/blob/master/lorc/bubbles.svg (upstream_path `lorc/bubbles.svg`) | Lorc |
| `game-icons/spiral-shell.svg` | https://github.com/game-icons/icons/blob/master/lorc/spiral-shell.svg (upstream_path `lorc/spiral-shell.svg`) | Lorc |
| `game-icons/fern.svg` | https://github.com/game-icons/icons/blob/master/delapouite/fern.svg (upstream_path `delapouite/fern.svg`) | Delapouite |
| `game-icons/dinosaur-egg.svg` | https://github.com/game-icons/icons/blob/master/lorc/dinosaur-egg.svg (upstream_path `lorc/dinosaur-egg.svg`) | Lorc |
| `game-icons/crystal-cluster.svg` | https://github.com/game-icons/icons/blob/master/lorc/crystal-cluster.svg (upstream_path `lorc/crystal-cluster.svg`) | Lorc |
| `game-icons/floating-crystal.svg` | https://github.com/game-icons/icons/blob/master/lorc/floating-crystal.svg (upstream_path `lorc/floating-crystal.svg`) | Lorc |
| `game-icons/fluffy-cloud.svg` | https://github.com/game-icons/icons/blob/master/lorc/fluffy-cloud.svg (upstream_path `lorc/fluffy-cloud.svg`) | Lorc |
| `game-icons/clock-tower.svg` | https://github.com/game-icons/icons/blob/master/caro-asercion/clock-tower.svg (upstream_path `caro-asercion/clock-tower.svg`) | Caro Asercion |
| `game-icons/gears.svg` | https://github.com/game-icons/icons/blob/master/lorc/gears.svg (upstream_path `lorc/gears.svg`) | Lorc |
| `game-icons/cog.svg` | https://github.com/game-icons/icons/blob/master/lorc/cog.svg (upstream_path `lorc/cog.svg`) | Lorc |
| `game-icons/lantern.svg` | https://github.com/game-icons/icons/blob/master/lorc/lantern.svg (upstream_path `lorc/lantern.svg`) | Lorc |
| `game-icons/fire-gem.svg` | https://github.com/game-icons/icons/blob/master/delapouite/fire-gem.svg (upstream_path `delapouite/fire-gem.svg`) | Delapouite |
| `game-icons/pine-tree.svg` | https://github.com/game-icons/icons/blob/master/lorc/pine-tree.svg (upstream_path `lorc/pine-tree.svg`) | Lorc |
| `game-icons/steam-locomotive.svg` | https://github.com/game-icons/icons/blob/master/delapouite/steam-locomotive.svg (upstream_path `delapouite/steam-locomotive.svg`) | Delapouite |
| `game-icons/rope-bridge.svg` | https://github.com/game-icons/icons/blob/master/delapouite/rope-bridge.svg (upstream_path `delapouite/rope-bridge.svg`) | Delapouite |
| `game-icons/broken-wall.svg` | https://github.com/game-icons/icons/blob/master/delapouite/broken-wall.svg (upstream_path `delapouite/broken-wall.svg`) | Delapouite |
| `game-icons/brick-pile.svg` | https://github.com/game-icons/icons/blob/master/delapouite/brick-pile.svg (upstream_path `delapouite/brick-pile.svg`) | Delapouite |
| `game-icons/falling-rocks.svg` | https://github.com/game-icons/icons/blob/master/delapouite/falling-rocks.svg (upstream_path `delapouite/falling-rocks.svg`) | Delapouite |
| `game-icons/high-grass.svg` | https://github.com/game-icons/icons/blob/master/delapouite/high-grass.svg (upstream_path `delapouite/high-grass.svg`) | Delapouite |
| `game-icons/jellyfish.svg` | https://github.com/game-icons/icons/blob/master/lorc/jellyfish.svg (upstream_path `lorc/jellyfish.svg`) | Lorc |
| `game-icons/waterfall.svg` | https://github.com/game-icons/icons/blob/master/delapouite/waterfall.svg (upstream_path `delapouite/waterfall.svg`) | Delapouite |
| `game-icons/island.svg` | https://github.com/game-icons/icons/blob/master/delapouite/island.svg (upstream_path `delapouite/island.svg`) | Delapouite |
| `game-icons/burning-embers.svg` | https://github.com/game-icons/icons/blob/master/lorc/burning-embers.svg (upstream_path `lorc/burning-embers.svg`) | Lorc |
| `game-icons/traffic-cone.svg` | https://github.com/game-icons/icons/blob/master/delapouite/traffic-cone.svg (upstream_path `delapouite/traffic-cone.svg`) | Delapouite |
| `game-icons/pocket-watch.svg` | https://github.com/game-icons/icons/blob/master/skoll/pocket-watch.svg (upstream_path `skoll/pocket-watch.svg`) | Skoll |
| `game-icons/ancient-ruins.svg` | https://github.com/game-icons/icons/blob/master/delapouite/ancient-ruins.svg (upstream_path `delapouite/ancient-ruins.svg`) | Delapouite |

### fluent-emoji-flat (MIT, Microsoft Corporation; Iconify endpoint)

| File | Source URL / upstream path | Author |
|---|---|---|
| `fluent-emoji-flat/coral.svg` | https://api.iconify.design/fluent-emoji-flat/coral.svg | Microsoft Corporation |
| `fluent-emoji-flat/spiral-shell.svg` | https://api.iconify.design/fluent-emoji-flat/spiral-shell.svg | Microsoft Corporation |
| `fluent-emoji-flat/cloud.svg` | https://api.iconify.design/fluent-emoji-flat/cloud.svg | Microsoft Corporation |
| `fluent-emoji-flat/gem-stone.svg` | https://api.iconify.design/fluent-emoji-flat/gem-stone.svg | Microsoft Corporation |
| `fluent-emoji-flat/egg.svg` | https://api.iconify.design/fluent-emoji-flat/egg.svg | Microsoft Corporation |
| `fluent-emoji-flat/nest-with-eggs.svg` | https://api.iconify.design/fluent-emoji-flat/nest-with-eggs.svg | Microsoft Corporation |
| `fluent-emoji-flat/deciduous-tree.svg` | https://api.iconify.design/fluent-emoji-flat/deciduous-tree.svg | Microsoft Corporation |
| `fluent-emoji-flat/jellyfish.svg` | https://api.iconify.design/fluent-emoji-flat/jellyfish.svg | Microsoft Corporation |
| `fluent-emoji-flat/volcano.svg` | https://api.iconify.design/fluent-emoji-flat/volcano.svg | Microsoft Corporation |
| `fluent-emoji-flat/sunset.svg` | https://api.iconify.design/fluent-emoji-flat/sunset.svg | Microsoft Corporation |
| `fluent-emoji-flat/crystal-ball.svg` | https://api.iconify.design/fluent-emoji-flat/crystal-ball.svg | Microsoft Corporation |

### noto (Apache 2.0, Google Inc; Iconify endpoint)

| File | Source URL / upstream path | Author |
|---|---|---|
| `noto/bubbles.svg` | https://api.iconify.design/noto/bubbles.svg | Google Inc |
| `noto/spiral-shell.svg` | https://api.iconify.design/noto/spiral-shell.svg | Google Inc |
| `noto/cloud.svg` | https://api.iconify.design/noto/cloud.svg | Google Inc |
| `noto/gem-stone.svg` | https://api.iconify.design/noto/gem-stone.svg | Google Inc |
| `noto/egg.svg` | https://api.iconify.design/noto/egg.svg | Google Inc |
| `noto/deciduous-tree.svg` | https://api.iconify.design/noto/deciduous-tree.svg | Google Inc |

## Coverage before/after REBUILD-B (library column only)

“Covered” below means a library file exists for the category; the
registry/painter still LEADS every hero category it already owned.
Categories with no library source remain painter/registry-covered
or an honest GAP — nothing is hidden by counting a glyph as a scene.

| Category | Before (R6-E library) | After REBUILD-B |
|---|---|---|
| rubble / debris | GAP (no source) | PARTIAL — brick-pile, broken-wall, falling-rocks dressing; painter `rubble` leads; no single `rubble` icon exists in any set (search 0 hits) |
| airship | GAP (0 hits for `airship`) | SUPPORT — `game-icons:zeppelin` (qualified-only; phrase path owned by painter `airship`); painter `airship` leads |
| cracked ground (large) | GAP | GAP for library — painter `cracked_ground` leads; `cracked-*` glyphs name objects, not ground |
| large layered clouds | GAP (pictogram only) | PARTIAL — `fluffy-cloud` glyph + `cloud` pictograms (original-mode) as small puffs; painter `layered_clouds` leads |
| tower / clock tower | tv-tower (R6-E); painter leads | SUPPORT — `game-icons:clock-tower` (qualified-only; painter `clock_tower` leads) |
| robot | painter leads; no library file | UNCHANGED — painter `robot` leads; `vintage-robot`/`robot-golem` glyphs deliberately not vendored |
| monster / dragon | painter leads; no library file | UNCHANGED — painter `monster`/`dragon` lead; dragon glyphs deliberately not vendored (hero creature) |
| bridge | bridge, stone-bridge (R6-E) | COVERED — + `rope-bridge` variant |
| sunset | painter `sunset_sun` (sun disc) | SUPPORT — `fluent-emoji-flat:sunset` landscape (original-mode; phrase `sunset` still resolves to the painter) |
| crystal / jewel | registry `crystal`/`jewel` lead | COVERED (dressing) — crystal-cluster, floating-crystal, fire-gem, crystal-ball, gem-stone (noto + fluent) |
| dome | habitat-dome (R6-E); registry leads | UNCHANGED — covered |
| whale | whale x2 (R6-E); registry leads | UNCHANGED — covered |
| golem | rock-golem (R6-E); painter leads | UNCHANGED — covered |
| nest / eggs | nest-eggs (R6-E); registry leads | COVERED — + dinosaur-egg, nest-with-eggs, egg (noto + fluent) |
| coral / reef (F1) | registry `coral` leads | COVERED (dressing) — coral (game-icons + fluent), spiral-shell x3 sets, bubbles x2 sets, jellyfish x2 sets |
| seaweed / kelp (F1) | GAP | STILL GAP — no `seaweed`/`kelp` icon in any evaluated set (search 0 hits); painter/registry must cover or record undrawn |
| volcano (F2) | gradient emoji excluded; registry leads | SUPPORT — `fluent-emoji-flat:volcano` (original-mode, qualified-only); registry `volcano` leads |
| fern / grass / tree (F4) | palm-tree (R6-E) | COVERED (dressing) — fern, high-grass, pine-tree, deciduous-tree x2 sets |
| gears / clockwork (F5) | registry `gear`/`clock` lead | COVERED (dressing) — gears, cog, lantern, pocket-watch, steam-locomotive, fire-gem |
| golden S02 street | newspaper/office-chair/trash-can/street-light/dust-cloud/shattered-glass (R6-E) | PARTIAL — + brick-pile, broken-wall, falling-rocks, traffic-cone; speed streaks / cracked sidewalk / hydrant / dust burst / tire smoke remain painter/FX GAPs (correctly outside library scope) |
| hydrant | GAP (0 hits) | GAP for library — painter `fire_hydrant` leads |
| skyscraper / sidewalk | GAP (0 hits) | STILL GAP — no icon exists; horizon modules / painter must cover |

## Inspected but NOT vendored in REBUILD-B (residuals)

| `noto:coral` | 10 distinct fills (>8 recolour rule). Fluent coral (3 fills) covers the category instead. |
| `noto:t-rex` | 11 distinct fills (>8). Hero creature; painter `dinosaur` leads. Fluent t-rex (3 fills) also not vendored — hero must stay the rig/painter, not library art. |
| `noto:dragon`, `noto:jellyfish`, `noto:volcano`, `noto:sunset`, `noto:crystal-ball` | Baked gradient fills (`url(#…)`). Fluent equivalents without gradients were vendored instead (dragon deliberately not vendored — hero creature). |
| `noto:nest-with-eggs` | 9 distinct fills (>8). Fluent nest-with-eggs (6 fills) covers the category. |
| `fluent-emoji-flat:bubbles` | 9 distinct fills (>8). Noto bubbles (3 fills) covers the category. |
| `game-icons:dinosaur-rex`, `game-icons:volcano`, `game-icons:chimney`, `game-icons:stalactites`, `game-icons:sea-dragon`, `game-icons:dragon-head`, `game-icons:suspension-bridge` | Painter/registry canonical of the same name already leads (dinosaur/volcano/chimney/dragon/bridge); vendoring a monochrome glyph would shadow or duplicate it. Not vendored. |
| `game-icons:cog` under `badges/` | Badge variant exists at `badges/cog.svg`; the `lorc/cog.svg` file was vendored instead. |
| Kenney (any pack) | HTTP 403 on the signed-download endpoint and pack page from this VM (re-tested 2026-12-05). Zero files. |
| unDraw / Flaticon / Open Peeps | Exclusions from R6-LIB stand. Zero files. |

## Filename normalisation (REBUILD-B)

Unqualified stems added to `modules/focal_registry.py` only where the
stem is unique in the subset and does not equal a registry/painter
canonical (26 stems: zeppelin, fern, dinosaur-egg, crystal-cluster,
floating-crystal, fluffy-cloud, gears, cog, lantern, fire-gem,
pine-tree, steam-locomotive, rope-bridge, broken-wall, brick-pile,
falling-rocks, high-grass, waterfall, island, burning-embers,
traffic-cone, pocket-watch, ancient-ruins, sunset, crystal-ball,
nest-with-eggs). Stems recorded as UNMAPPED (bare stem returns "",
qualified `set/name` form still resolves): coral, bubbles,
spiral-shell, cloud, gem-stone, egg, deciduous-tree, jellyfish
(ambiguous across 2–3 sets), volcano and clock-tower (registry/
painter canonical owns the phrase). Three qualified ids are
shadowed on the phrase-query path by design and reachable only via
exact-id library resolution (`game-icons:zeppelin` → painter
`airship`, `fluent-emoji-flat:sunset` → painter `sunset_sun`,
`game-icons:clock-tower` → painter `clock_tower`); the registry/
painter lead is intentional and was probe-verified.

