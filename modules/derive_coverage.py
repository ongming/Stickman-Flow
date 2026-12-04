"""Derivation-coverage record for render-time shot_spec derivation (R8-D).

Round 7 proved derivation runs at render time, but the derived specs
were thin (1-5 objects vs the floor of 7) and the derivation dropped
evidenced objects WITHOUT a recorded reason: ``_render_spec_objects_
from_bg`` discarded ``normalize_scene_objects``' reasons, so an
extracted object could vanish between the bg_description and the spec
and nothing said why (e.g. F4 S09 'jungle clearing': extracted, absent
from the spec, no reason anywhere).

This module is the coverage bookkeeping for that derivation. It is
stdlib-only and imports NOTHING from ``modules`` (no cycle: it is
imported lazily by ``world_composer``). It never reads narration or
title, and it never invents a drawable: a rescue target must already
resolve through the caller's own ``canonical_query`` callable (the
focal registry's vocabulary, owned elsewhere). Every rule here is
grammatical and topic-free: plural normalisation and head-noun
reduction. No topic word, no per-scene mapping, no new canonical.

Record schema (JSON-serialisable, plain data only)::

    {
      "version": 1,
      "source": "bg" | "diagram",
      "candidates": N, "kept": M, "dropped": D,
      "primary": <asset name or None>,
      "entries": [
        {"candidate": str, "layer": str, "source": "bg" | "diagram",
         "outcome": "kept" | "dropped",
         "reason": <named reason; see below>,
         "asset": <spec asset when kept, else None>,
         "primary": bool, "detail": <str or None>},
        ... in candidate order ...
      ],
      "fallback": bool,            # bg path only: normalize kept none,
                                   # raw entries declared (R7-A rule)
      "shadowed_bg_candidates": int,  # diagram path only: bg entries
                                      # never consulted (see below)
      "diagram_invalid_dropped": int,  # bg path only, when a stored
                                      # diagram existed but yielded no
                                      # objects (all entries invalid):
                                      # how many diagram entries were
                                      # passed over before bg was used
    }

Reason vocabulary. Kept entries carry ``kept`` (possibly with a
suffix); dropped entries carry exactly one named reason:

* ``kept`` — the candidate reached the spec unchanged.
* ``kept:rescued:plural`` — the candidate's full phrase singularised
  to a resolving form (``airships`` -> ``airship``,
  ``distant airships`` -> ``distant airship``,
  ``factory chimneys`` -> ``factory chimney``).
* ``kept:rescued:head-noun`` — the candidate's head noun (singularised)
  resolves and no other word in the candidate names a different
  object. With the current registry's substring matching this is
  the fallback for fragment-only heads whose phrase form does not
  itself resolve; the rule is kept general, not per-word.
* ``kept:fallback-raw`` — normalize kept nothing, so the raw entry
  was declared verbatim (the R7-A empty-normalize fallback; the
  entry is in the spec, but unmapped — downstream drawing may
  still drop it, which is a different record's business).
* ``unknown-vocabulary:<query>`` — no resolving form exists and no
  covering painter is claimed: the noun is evidenced but the
  vocabulary cannot draw it (``jungle clearing``, ``fern leaves``,
  ``propellers``). The fix for these is vocabulary growth in the
  registry, never a guess here.
* ``non-focal-covered:<query>`` — the query (or its gate canonical)
  is one of the things the horizon / sky / shell painters already
  draw, so it must never become a focal prop of its own
  (``cloud``, ``river``, ``tree``, ``mountain``, ``cave``).
* ``effect-or-action:<query>`` — the candidate is a verb phrase or an
  effect description, not a drawable object (``explorer running``,
  ``lightning slashing``, ``drifting plankton``).
* ``duplicate:<canonical>`` — normalize dropped a second entry with
  the same canonical.
* ``cap:<layer>`` — normalize dropped the entry on a per-layer /
  total diagram cap.
* ``invalid-entry:<detail>`` — a diagram entry that is not a dict or
  carries no query.
* ``shadowed-by-diagram:<query>`` — a bg-extracted candidate never
  consulted because a stored diagram supplied the objects. These
  live in the record's ``shadowed`` list, not in ``entries``: the
  candidate universe of a derivation is the source it consulted.

Narration boundary: nothing here reads narration. Narration's one
use in derivation (a primary-selection vote among already-evidenced
objects) lives in ``world_composer._render_spec_pick_primary`` and
is untouched by this module.
"""

import re

COVERAGE_VERSION = 1

# Suffix rules for regular English plurals, longest first. Applied
# only to the LAST word of a candidate; a rescue still requires the
# result to resolve through canonical_query, so a wrong strip (e.g.
# "gas" -> "ga") can never reach the spec.
_PLURAL_RULES = (
    ("ies", "y"),
    ("sses", "ss"),
    ("shes", "sh"),
    ("ches", "ch"),
    ("xes", "x"),
    ("zes", "z"),
)

# Lexicalised -ing nouns: words spelled like participles that name a
# thing or a place, used only to keep the effect/action classifier
# honest ("jungle clearing" is a place, not an action; "lightning
# slashing" is an action because of "slashing").
_ING_NOUN_EXCEPTIONS = frozenset({
    "lightning", "morning", "evening", "clearing", "building", "spring",
})


def _norm(text) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


def singularize(word: str) -> str:
    """Regular-plural singular of one lowercase word (best effort).

    Returns the word unchanged when no plural rule applies. Never
    raises; never invents a stem — the caller must verify the
    result resolves before using it.
    """
    w = str(word or "").strip().lower()
    if not w:
        return w
    for suffix, replacement in _PLURAL_RULES:
        if w.endswith(suffix) and len(w) > len(suffix):
            return w[: -len(suffix)] + replacement
    if w.endswith("es") and len(w) > 2 and not w.endswith("ss"):
        return w[:-2]
    # Lone -s is not stripped from words ending in -ss/-us/-is/-as:
    # those are rarely plurals ("gas", "chaos"), and a wrong strip
    # can never reach the spec (the result must still resolve).
    if w.endswith("s") and len(w) > 1 and not w.endswith(("ss", "us", "is", "as")):
        return w[:-1]
    return w


def rescue_query(query, canonical_query):
    """Rescue an unmapped candidate query, or None.

    ``canonical_query`` is the caller's resolver (focal registry):
    it returns a non-empty canonical for a drawable query, "" when
    unrecognised. Only three grammatical moves are tried, in order,
    and ONLY a form that resolves is ever returned:

    1. The full phrase, if it already resolves — no rescue needed.
    2. ``plural``: the full phrase with its last word singularised
       (``stone towers`` -> ``stone tower``, ``airships`` ->
       ``airship``, ``distant airships`` -> ``distant airship``).
    3. ``head-noun`` (multi-word only): the last word, singularised,
       when it resolves AND no other word in the candidate resolves
       to a DIFFERENT canonical (a compound of two objects, e.g.
       ``clock tower`` phrasing, is never reduced to one part).
       This fires only when the phrase form itself does not
       resolve (fragment-only heads under a strict resolver).

    Returns ``(rescued_query, rule)`` or ``None``. Never raises:
    a failing resolver degrades to None.
    """
    q = _norm(query)
    if not q:
        return None
    try:
        if canonical_query(q):
            return None
    except Exception:
        return None
    words = q.split()

    def _resolves(form):
        try:
            return bool(form) and bool(canonical_query(form))
        except Exception:
            return False

    def _canon(form):
        try:
            return canonical_query(form) or ""
        except Exception:
            return ""

    # 2. Full-phrase singular.
    if len(words) >= 1:
        singular_phrase = " ".join(words[:-1] + [singularize(words[-1])])
        if singular_phrase != q and _resolves(singular_phrase):
            return singular_phrase, "plural"
    # 3. Head noun (multi-word candidates only).
    if len(words) >= 2:
        head = words[-1]
        for form in (singularize(head), head):
            if not _resolves(form):
                continue
            head_canon = _canon(form)
            conflict = False
            for other in words[:-1]:
                other_canon = _canon(other)
                if other_canon and other_canon != head_canon:
                    conflict = True
                    break
            if not conflict:
                return form, "head-noun"
    return None


def looks_like_action_or_effect(query, chunk_verbs=(), effect_words=()) -> bool:
    """True when the candidate reads as a verb phrase / effect.

    Any word in the caller's verb/effect sets, or a word ending in
    -ing / -ed (a participle doing the describing), marks the
    candidate — except a lone -ing noun such as "lightning". The
    caller passes its own word sets; this module owns none, so the
    classifier cannot drift from the extraction filters it mirrors.
    """
    verbs = set(chunk_verbs or ())
    effects = set(effect_words or ())
    for w in _norm(query).split():
        if w in verbs or w in effects:
            return True
        if w.endswith("ing") and len(w) > 4 and w not in _ING_NOUN_EXCEPTIONS:
            return True
        if w.endswith("ed") and len(w) > 3:
            return True
    return False


def classify_drop(query, layer, entry_canonical, normalize_reasons,
                  covered=False, is_action=False) -> str:
    """The single named reason one candidate was dropped.

    ``normalize_reasons`` are the reasons ``normalize_scene_objects``
    returned (the derivation previously discarded them). Duplicate
    and cap reasons name the entry and win over the generic
    classification; a covered / action candidate is named as such;
    everything else is an unknown-vocabulary drop. Always returns
    a non-empty reason string; never raises.
    """
    q = str(query or "").strip()
    canon = str(entry_canonical or "").strip()
    reasons = normalize_reasons or []
    for r in reasons:
        r = str(r)
        if r.startswith("scene_object_dup:") and canon and r.endswith(":" + canon):
            return f"duplicate:{canon}"
        if r.startswith("scene_object_dup:") and q and r.endswith(":" + q):
            return f"duplicate:{q}"
    for r in reasons:
        r = str(r)
        if r.startswith("scene_object_cap_diagram:") and q and r.endswith(":" + q):
            return f"cap:{layer}"
    if covered:
        return f"non-focal-covered:{q}"
    if is_action:
        return f"effect-or-action:{q}"
    return f"unknown-vocabulary:{q}"


def build_coverage_record(source, entries, fallback=False,
                          shadowed_bg_candidates=0,
                          diagram_invalid_dropped=0) -> dict:
    """Assemble the coverage record from per-candidate entries.

    ``entries`` are dicts with keys ``candidate``, ``layer``,
    ``source``, ``outcome`` (``kept``/``dropped``), ``reason``,
    ``asset`` (or None), ``primary`` (bool) and ``detail`` (or
    None). Counts are derived here, never trusted from the caller,
    so the record cannot claim a kept total its entries do not
    show. Never raises on malformed entries.
    """
    safe = []
    for e in entries or []:
        if not isinstance(e, dict):
            continue
        outcome = "kept" if e.get("outcome") == "kept" else "dropped"
        safe.append({
            "candidate": str(e.get("candidate") or ""),
            "layer": str(e.get("layer") or ""),
            "source": str(e.get("source") or source),
            "outcome": outcome,
            "reason": str(e.get("reason") or ("kept" if outcome == "kept" else "unknown-vocabulary:")),
            "asset": (str(e.get("asset")) if e.get("asset") else None),
            "primary": bool(e.get("primary")),
            "detail": (str(e.get("detail")) if e.get("detail") else None),
        })
    kept = sum(1 for e in safe if e["outcome"] == "kept")
    return {
        "version": COVERAGE_VERSION,
        "source": source,
        "candidates": len(safe),
        "kept": kept,
        "dropped": len(safe) - kept,
        "primary": next((e["asset"] for e in safe if e["primary"] and e["asset"]), None),
        "entries": safe,
        "fallback": bool(fallback),
        "shadowed_bg_candidates": int(shadowed_bg_candidates or 0),
        "diagram_invalid_dropped": int(diagram_invalid_dropped or 0),
    }


def coverage_summary_reason(record) -> str | None:
    """The one review-channel reason for a record with drops.

    Compact and greppable: ``derive_coverage:<kept>/<candidates>:
    dropped=<n>``. None when the record has no drops (nothing to
    surface) or is malformed. The full per-candidate record lives
    on the render-time copy under ``_derive_coverage``; this reason
    is only the visible pointer in ``review_reasons``.
    """
    if not isinstance(record, dict):
        return None
    try:
        dropped = int(record.get("dropped") or 0)
        kept = int(record.get("kept") or 0)
        candidates = int(record.get("candidates") or 0)
    except (TypeError, ValueError):
        return None
    if dropped <= 0:
        return None
    return f"derive_coverage:{kept}/{candidates}:dropped={dropped}"
