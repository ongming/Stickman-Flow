# NOTICE — vendored SVG library (`assets/library/`)

Vendored 2026-12-04 (round R6-E) from the sources in `SOURCES.md`, plus
45 more files vendored 2026-12-05 (round REBUILD-B, see §5). Only the
73 files listed in `manifest.json` are vendored here. Every file was
sanitized before committing (dangerous elements/attributes removed, `id`s
namespaced per asset, `width`/`height` normalised from `1em` to the viewBox
size); colours in the committed files are the upstream colours, unchanged.
Restyle/recolour happens only at resolve time, in `modules/library_assets.py`,
and is recorded per asset in `manifest.json` (`recolor_mode`).

License for each set was re-checked independently on 2026-12-04 from the
origin (Iconify collections API + `iconify/icon-sets` `collections.md`,
game-icons `license.txt`, Kenney support page). See `SOURCES.md` for the
exact check sources and dates. On 2026-12-05 (round R7-C) all three sets
were re-verified again from their origins, and the noto license-text gap
(§2) was resolved: the upstream license file was found at its moved path
(`2D/svg/LICENSE`) and is vendored verbatim as `noto-LICENSE.txt`.

## 1. fluent-emoji-flat — MIT (3 files)

- Files: `fluent-emoji-flat/castle.svg`, `newspaper.svg`, `whale.svg`.
- Author: Microsoft Corporation — https://github.com/microsoft/fluentui-emoji
- License: MIT. The MIT copyright/license notice is reproduced below
  (fetched verbatim from
  https://raw.githubusercontent.com/microsoft/fluentui-emoji/main/LICENSE
  on 2026-12-04). No visible credit is required; this notice satisfies
  the MIT condition.

```
    MIT License

    Copyright (c) Microsoft Corporation.

    Permission is hereby granted, free of charge, to any person obtaining a copy
    of this software and associated documentation files (the "Software"), to deal
    in the Software without restriction, including without limitation the rights
    to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
    copies of the Software, and to permit persons to whom the Software is
    furnished to do so, subject to the following conditions:

    The above copyright notice and this permission notice shall be included in all
    copies or substantial portions of the Software.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
    AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
    LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
    OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
    SOFTWARE
```

## 2. noto (Noto Emoji) — Apache License 2.0 (5 files)

- Files: `noto/mountain.svg`, `office-building.svg`, `palm-tree.svg`,
  `whale.svg`, `vertical-traffic-light.svg`.
- Author: Google Inc — https://github.com/googlefonts/noto-emoji
- License: Apache 2.0 (SPDX `Apache-2.0`), per the Iconify collections API
  license object and `iconify/icon-sets` `collections.md` (both checked
  2026-12-04, re-checked 2026-12-05) AND the license file published in
  the upstream SVG source directory itself, reproduced verbatim below
  and vendored as `noto-LICENSE.txt` in this directory (fetched verbatim
  from
  https://raw.githubusercontent.com/googlefonts/noto-emoji/main/2D/svg/LICENSE
  on 2026-12-05: HTTP 200, 574 bytes, SHA-256
  `611ceab36dae96644ca84e8ace6873821790192bf6f73b0d0624a21b24b4b332`;
  blob page:
  https://github.com/googlefonts/noto-emoji/blob/main/2D/svg/LICENSE).
  The file is the short Apache-2.0 header notice published by upstream
  for that directory (it points to the full license text at
  https://www.apache.org/licenses/LICENSE-2.0); no text has been added
  or invented — `noto-LICENSE.txt` is byte-identical to the fetch.
- Why the old URL was 404 (resolved 2026-12-05, R7-C): the license URL
  recorded by Iconify/collections.md
  (`https://github.com/googlefonts/noto-emoji/blob/main/svg/LICENSE`)
  returned HTTP 404 on 2026-12-04 and still does on 2026-12-05, because
  upstream restructured the repository on 2026-09-17 ("change the
  directory structure"): the `svg/` directory moved to `2D/svg/`, and
  its `LICENSE` moved with it. The GitHub API recursive tree of `main`
  (checked 2026-12-05) lists exactly one `LICENSE` under the SVG source
  tree: `2D/svg/LICENSE`. The repo-root `LICENSE` is a different file:
  it is the SIL Open Font License 1.1 governing the emoji *fonts*
  (verified 2026-12-05: HTTP 200, 4330 bytes, zero occurrences of
  "Apache"), and it does NOT govern these SVG images — do not cite it
  as the SVG license. The upstream README's license section agrees
  with this split: fonts under OFL, "tools and most image resources"
  under Apache 2.0.
- Changes made to the files: see the header of this notice (sanitize,
  id-namespacing, `1em` → viewBox size). No colours were changed in the
  committed files. This statement of changes is kept here as required
  by the Apache 2.0 license for modified files.

```
Copyright 2013 Google, Inc. All Rights Reserved.

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.
```

## 3. game-icons — CC BY 3.0, per-author attribution (20 files)

- Files: `game-icons/*.svg` (20 files, listed in `manifest.json`).
- Source: https://github.com/game-icons/icons (upstream files, one folder
  per contributor) — https://game-icons.net
- License: Creative Commons Attribution 3.0 Unported (CC BY 3.0),
  except icons by Viscious Speed / Zeromancer which are CC0 (none of the
  20 vendored files is by those authors — all 20 are CC BY 3.0).
  License text: https://github.com/game-icons/icons/blob/master/license.txt
  (checked verbatim 2026-12-04; reproduced in §3.1 below).
- Attribution (required, per file — also recorded in `manifest.json`):

  | Author | Files |
  |---|---|
  | Lorc | bridge, wooden-fence, desk-lamp, dust-cloud, shattered-glass |
  | Delapouite | stone-bridge, chest, nest-eggs, oyster-pearl, park-bench, temple-gate, habitat-dome, rock-golem, castle-ruins, desk, tv-tower, office-chair, trash-can, street-light |
  | Sbed | lava |

  Credit line per icon, as required by `license.txt`:
  "Icons made by {author}. Available on https://game-icons.net".
  Changes made to the files: the upstream source files contain a leading
  full-canvas plate path (`M0 0h512v512H0z`, no fill) that the
  Iconify-served file omits; it was removed at vendoring time, and the
  glyph `fill="#fff"` was normalised to `fill="currentColor"` to match the
  Iconify-served file the repo already renders at runtime. Colours are
  otherwise unchanged in the committed files. Restyled/recoloured
  derivatives (INK stroke + palette body colour) are produced at resolve
  time by `modules/library_assets.py`; the CC BY 3.0 attribution above
  covers those derivatives too.

### 3.1 game-icons `license.txt` (verbatim, fetched 2026-12-04)

```
Icons provided under the Creative Commons 3.0 BY or CC0 if mentioned below.

Each sub-folders in this archive correspond to a different contributor :

- Lorc, http://lorcblog.blogspot.com
- Delapouite, http://delapouite.com
- John Colburn, http://ninmunanmu.com
- Felbrigg, http://blackdogofdoom.blogspot.co.uk
- John Redman, http://www.uniquedicetowers.com
- Carl Olsen, https://twitter.com/unstoppableCarl
- Sbed, http://opengameart.org/content/95-game-icons
- PriorBlue
- Willdabeast, http://wjbstories.blogspot.com
- Viscious Speed, http://viscious-speed.deviantart.com - CC0
- Lord Berandas, http://berandas.deviantart.com
- Irongamer, http://ecesisllc.wix.com/home
- HeavenlyDog, http://www.gnomosygoblins.blogspot.com
- Lucas
- Faithtoken, http://fungustoken.deviantart.com
- Skoll
- Andy Meneely, http://www.se.rit.edu/~andy/
- Cathelineau
- Kier Heyl
- Aussiesim
- Sparker, http://citizenparker.com
- Zeromancer - CC0
- Rihlsul
- Quoting
- Guard13007, https://guard13007.com
- DarkZaitzev, http://darkzaitzev.deviantart.com
- SpencerDub
- GeneralAce135
- Zajkonur
- Catsu
- Starseeker
- Pepijn Poolman
- Pierre Leducq
- Caro Asercion
- SeregaCthtuf

Please, include a mention "Icons made by {author}" in your derivative work.

If you use them in one of your project, don't hesitate to drop a message to delapouite@gmail.com or ping @GameIcons on twitter.

More info and icons available at https://game-icons.net
```

## 5. REBUILD-B (2026-12-05) — 45 additional files

- **fluent-emoji-flat — MIT (11 files):** `coral.svg`, `spiral-shell.svg`,
  `cloud.svg`, `gem-stone.svg`, `egg.svg`, `nest-with-eggs.svg`,
  `deciduous-tree.svg`, `jellyfish.svg`, `volcano.svg`, `sunset.svg`,
  `crystal-ball.svg`. Same MIT notice as §1 (Microsoft Corporation);
  the license text was re-fetched verbatim from
  https://raw.githubusercontent.com/microsoft/fluentui-emoji/main/LICENSE
  on 2026-12-05 (HTTP 200, 1141 bytes, SHA-256
  `c2cfccb812fe482101a8f04597dfc5a9991a6b2748266c47ac91b6a5aae15383`).
- **noto — Apache 2.0 (6 files):** `bubbles.svg`, `spiral-shell.svg`,
  `cloud.svg`, `gem-stone.svg`, `egg.svg`, `deciduous-tree.svg`. Same
  Apache 2.0 header as §2; `noto-LICENSE.txt` was re-fetched and its
  SHA-256 re-verified unchanged
  (`611ceab36dae96644ca84e8ace6873821790192bf6f73b0d0624a21b24b4b332`).
- **game-icons — CC BY 3.0, per-author attribution (28 files):** taken
  from the upstream repo at the author folder recorded in
  `manifest.json` (`upstream_path`), plate path removed, glyph fill
  normalised `#fff` → `currentColor` (same transforms as §3). The
  `license.txt` was re-fetched verbatim from
  https://raw.githubusercontent.com/game-icons/icons/master/license.txt
  on 2026-12-05 (HTTP 200, 1421 bytes, SHA-256
  `fac95252798668fab5ea2cb08338f2ebc6bf894a72b19a15af1ca62f0a6d2e79`);
  the §3.1 quotation is byte-identical to it.

  | Author | Files |
  |---|---|
  | Skoll | zeppelin, pocket-watch |
  | Delapouite | coral, fern, fire-gem, steam-locomotive, rope-bridge, broken-wall, brick-pile, falling-rocks, high-grass, waterfall, island, traffic-cone, ancient-ruins |
  | Lorc | bubbles, spiral-shell, dinosaur-egg, crystal-cluster, floating-crystal, fluffy-cloud, gears, cog, lantern, pine-tree, jellyfish, burning-embers |
  | Caro Asercion | clock-tower |

  Credit line per icon, as required by `license.txt`:
  "Icons made by {author}. Available on https://game-icons.net".
  Authors were resolved from the GitHub API recursive tree of
  `game-icons/icons` (`master`, not truncated) — each new file exists
  at exactly one author folder (except `cog`, where the `badges/`
  variant was not used; the `lorc/cog.svg` file was vendored).
  Geometry was checked against the Iconify-served file for the same
  icon: the numeric sequences differ slightly (upstream edits and
  Iconify's command-letter normalisation), so the upstream file is
  the vendored authority and the Iconify comparison is recorded as
  informational only in `SOURCES.md` — the vendored files are NOT
  claimed byte-identical to the Iconify-served files.
- **Recolour:** 41 of the 45 use `recolor_mode: "roles"`. Four are
  `"original"` (recorded in `manifest.json` with reasons, eye-checked
  on probe renders 2026-12-05): `fluent-emoji-flat:cloud`,
  `noto:cloud`, `fluent-emoji-flat:volcano`,
  `fluent-emoji-flat:sunset` — role recolour destroyed their meaning
  (solid red cloud, yellow triangle volcano, flat yellow sunset
  block). They keep original colours; palette unification comes from
  the single atmosphere pass, as for `noto:vertical-traffic-light`.
- **Kenney re-test (2026-12-05):** `GET
  https://kenney.nl/download-link/1` and the Background Elements pack
  page both returned HTTP 403 Forbidden from this VM. Zero Kenney
  files vendored, as in R6-E/R6-LIB.
- Changes made to the files: see the header of this notice (sanitize,
  id-namespacing, `1em` → viewBox size; game-icons plate removal +
  fill normalisation). No colours were changed in the committed files.

## 6. What is NOT in this directory (and why)

- **openmoji / twemoji**: CC BY-SA 4.0 / CC BY 4.0 — not vendored in the
  primary subset. Runtime fetching of those sets is covered by
  `RUNTIME_ATTRIBUTION.md`.
- **Kenney**: CC0, but no pack could be downloaded from this VM (signed
  download link is JS-driven; the static pack page exposes no usable link
  — see `SOURCES.md`). Zero Kenney files vendored.
- **unDraw**: license forbids distributing assets in packs — zero files,
  deliberately not downloaded.
- **Open Peeps**: people-parts only; hero must stay the vector rig. Zero
  files vendored.
