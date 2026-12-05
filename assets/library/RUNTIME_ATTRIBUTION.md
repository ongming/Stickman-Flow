# Runtime Iconify attribution (R6-E compliance note)

## What this file is

The repo fetches Iconify SVGs at RUNTIME (no vendored file involved) from
`modules/iconify_engine.py` (`search_iconify` → `GET
https://api.iconify.design/search`, `get_iconify_svg` → `GET
https://api.iconify.design/{prefix}/{name}.svg`, disk cache under the
gitignored `assets/iconify_cache/`). The runtime fetch covers all five
sets below, including sets whose licenses REQUIRE attribution. Before
R6-E there was no attribution file anywhere in the tree for this runtime
path (finding recorded in R6-LIB §0/§6). This file supplies it. It does
NOT change any runtime behaviour, and it does NOT license anything by
itself — it records the attribution the runtime path owes.

Hardcoded runtime ids also exist outside `iconify_engine.py` (examples
found by grep at 7afd4a4): `ico__twemoji__*` / `ico__game-icons__*` in
`modules/script_gen.py` (anatomical GFX table, rig wings) and
`ico__noto__sauropod` in `modules/vector_assets.py`. Those go through the
same `iconify_engine` fetch path and are covered by the same table below.

## Runtime sets, licenses, attribution

| Prefix (runtime) | License | Attribution required? | Author / source |
|---|---|---|---|
| `fluent-emoji-flat` | MIT | Keep the copyright/license notice in the repo (this file + `NOTICE.md` §1) | Microsoft Corporation — https://github.com/microsoft/fluentui-emoji — license: https://github.com/microsoft/fluentui-emoji/blob/main/LICENSE |
| `noto` | Apache 2.0 | Keep license + NOTICE; state changes if modified | Google Inc — https://github.com/googlefonts/noto-emoji — license file: https://github.com/googlefonts/noto-emoji/blob/main/2D/svg/LICENSE (vendored verbatim as `noto-LICENSE.txt`; the old `svg/LICENSE` URL recorded by Iconify returns HTTP 404 since upstream moved `svg/` → `2D/svg/` on 2026-09-17 — resolved 2026-12-05, see `NOTICE.md` §2; the repo-root `LICENSE` is the OFL font license and does not govern the SVGs) |
| `openmoji` | CC BY-SA 4.0 | YES — credit OpenMoji + link + indicate changes; adaptations (including recolour/restyle) must be shared under the same license | OpenMoji — https://github.com/hfg-gmuend/openmoji — license: https://creativecommons.org/licenses/by-sa/4.0/ |
| `twemoji` | CC BY 4.0 | YES — credit Twitter/Twemoji + link + indicate changes | Twitter — https://github.com/jdecked/twemoji — license: https://creativecommons.org/licenses/by/4.0/ |
| `game-icons` | CC BY 3.0 (per author; a few CC0) | YES — per-author credit: "Icons made by {author}. Available on https://game-icons.net" | GameIcons — https://github.com/game-icons/icons — license: https://github.com/game-icons/icons/blob/master/license.txt |

REBUILD-B (2026-12-05) adds NO runtime set and changes no runtime
behaviour: the 45 new files are vendored only, with per-file attribution
in `NOTICE.md` §5 and `manifest.json`. The runtime path below is unchanged.

License facts re-verified 2026-12-04 from the Iconify collections API
license objects + `iconify/icon-sets` `collections.md` (see
`SOURCES.md`), and re-verified 2026-12-05 (R7-C) from the origins,
including resolution of the noto license-file move (`svg/LICENSE` →
`2D/svg/LICENSE`). The Iconify framework's own license does NOT cover the
icons; each set's license above governs.

## Required credit lines (copy-ready)

- OpenMoji (CC BY-SA 4.0): "Emoji artwork by OpenMoji
  (https://openmoji.org), licensed under CC BY-SA 4.0
  (https://creativecommons.org/licenses/by-sa/4.0/). Modified
  (restyled/recoloured) versions are shared under the same license."
- Twemoji (CC BY 4.0): "Emoji artwork by Twemoji (Twitter)
  (https://github.com/jdecked/twemoji), licensed under CC BY 4.0
  (https://creativecommons.org/licenses/by/4.0/). Modified
  (restyled/recoloured)."
- Game Icons (CC BY 3.0): per icon, "Icons made by {author}. Available
  on https://game-icons.net" — the runtime path does NOT record the
  author per icon (the Iconify API returns no author), so a runtime-fetched
  game-icons icon cannot currently be credited per author. That gap is
  why the R6-E vendored subset takes game-icons files from upstream
  (folder = author) with per-file attribution in `NOTICE.md`.

## Residuals / limits of this file (honest)

1. This file attributes the SETS. It cannot attribute individual
   runtime-fetched game-icons icons (no author data at runtime) or
   individual openmoji/twemoji modifications frame-by-frame in rendered
   video. Per-frame credit lines are not part of this round's scope.
2. Restyled openmoji derivatives at runtime are CC BY-SA 4.0 adaptations:
   if the product ever distributes those derivatives, they must be shared
   under CC BY-SA 4.0 with a changes note. The vendored subset avoids
   this entirely by not vendoring openmoji/twemoji.
3. The on-disk runtime cache (`assets/iconify_cache/`, gitignored) holds
   restyled copies with no per-file license header. If that cache is ever
   committed or shipped, this file alone is NOT sufficient — per-file
   attribution must be added first. The compliant path is the vendored
   subset in this directory (`assets/library/`), resolved by
   `modules/library_assets.py`.
4. Whether the runtime fetch path stays enabled as a fallback, or is
   locked to the vendored subset, is a coordinator/stream-B decision
   (COMPOSER_PLAN §3 step 1). This file takes no position on it; it only
   records what the runtime path owes while it exists.
