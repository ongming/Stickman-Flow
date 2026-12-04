# NOTICE — vendored SVG library (`assets/library/`)

Vendored 2026-12-04 (round R6-E) from the sources in `SOURCES.md`. Only the
28 files listed in `manifest.json` are vendored here. Every file was
sanitized before committing (dangerous elements/attributes removed, `id`s
namespaced per asset, `width`/`height` normalised from `1em` to the viewBox
size); colours in the committed files are the upstream colours, unchanged.
Restyle/recolour happens only at resolve time, in `modules/library_assets.py`,
and is recorded per asset in `manifest.json` (`recolor_mode`).

License for each set was re-checked independently on 2026-12-04 from the
origin (Iconify collections API + `iconify/icon-sets` `collections.md`,
game-icons `license.txt`, Kenney support page). See `SOURCES.md` for the
exact check sources and dates.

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
  2026-12-04). The license file linked by both sources
  (`https://github.com/googlefonts/noto-emoji/blob/main/svg/LICENSE`)
  returned HTTP 404 when fetched on 2026-12-04, so no license text is
  reproduced here — the discrepancy is recorded, not papered over.
  Re-checked 2026-12-04 (R6 integration): the raw URL
  (https://raw.githubusercontent.com/googlefonts/noto-emoji/main/svg/LICENSE)
  and the blob page URL both still return HTTP 404, so the upstream
  noto-emoji license text itself remains unverified — no text is
  reproduced or invented here. The generic Apache-2.0 terms at
  https://www.apache.org/licenses/LICENSE-2.0 were confirmed
  reachable the same day; that confirms the license's terms, not
  that this file is the noto-emoji license file. Before any public
  push, re-check the noto URL again; keep this notice + a statement
  of the changes made (sanitize / id-namespacing / size
  normalisation, listed above).
- Changes made to the files: see the header of this notice (sanitize,
  id-namespacing, `1em` → viewBox size). No colours were changed in the
  committed files.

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

## 4. What is NOT in this directory (and why)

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
