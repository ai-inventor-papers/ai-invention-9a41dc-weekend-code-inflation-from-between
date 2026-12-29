"""Deterministic Ubuntu tag taxonomy for Ask Ubuntu question tags.

Every lowercased tag belongs to exactly one class:

* release-version metadata tag: matches the numeric release regex
  ^[0-9]{2}\\.[0-9]{2}(\\.[0-9]+)?$  (e.g. 22.04, 22.04.1, 20.04, 18.04)
  OR is one of the canonical Ubuntu release codenames OR is one of the listed
  Ubuntu flavour / distribution-family names.
* topic tag: any other tag.

The two classes are disjoint by construction and exhaustive: classify_tag returns
exactly one of "metadata" / "topic".

Actual Stack Exchange dump Tags attribute values are pipe-delimited with leading
and trailing pipes (e.g. "|22.04|kubuntu|kde|").  parse_tags_attr handles that
primary format and also accepts the angle-bracket form "<22.04><kubuntu>" as a
defensive fallback.  Tags are lowercased and deduplicated preserving first
occurrence order.
"""

from __future__ import annotations

import re
from typing import Iterable

NUMERIC_RELEASE_RE = re.compile(r"^[0-9]{2}\.[0-9]{2}(\.[0-9]+)?$")

CODENAMES = frozenset(
    [
        "warty", "hoary", "breezy", "dapper", "edgy", "feisty", "gutsy",
        "hardy", "intrepid", "jaunty", "karmic", "lucid", "maverick", "natty",
        "oneiric", "precise", "quantal", "raring", "saucy", "trusty", "utopic",
        "vivid", "wily", "xenial", "yakkety", "zesty", "artful", "bionic",
        "cosmic", "disco", "eoan", "focal", "groovy", "hirsute", "impish",
        "jammy", "kinetic", "lunar", "mantic", "noble", "oracular", "plucky",
        "questing",
    ]
)

FLAVORS = frozenset(
    [
        "ubuntu", "ubuntu-server", "ubuntu-desktop", "ubuntu-mate", "ubuntu-studio",
        "ubuntu-gnome", "ubuntu-budgie", "ubuntu-kylin", "edubuntu", "kubuntu",
        "lubuntu", "xubuntu", "budgie", "kylin", "elementary-os", "ubuntu-core",
        "ubuntu-touch", "lts",
    ]
)

METADATA_TAGS = CODENAMES | FLAVORS


def parse_tags_attr(raw: str | None) -> list[str]:
    """Parse a Stack Exchange Tags attribute to a lowercased, deduplicated list."""
    if not raw:
        return []
    s = str(raw)
    if "|" in s:
        pieces: Iterable[str] = s.split("|")
    elif "<" in s:
        pieces = re.findall(r"<([^<>]+)>", s)
    else:
        pieces = [s]
    out: list[str] = []
    seen: set[str] = set()
    for piece in pieces:
        t = piece.strip().lower()
        if not t or t in seen:
            continue
        seen.add(t)
        out.append(t)
    return out


def is_metadata_tag(tag: str) -> bool:
    """True iff lowercased tag is release-version metadata (numeric/codename/flavor)."""
    t = tag.lower()
    if NUMERIC_RELEASE_RE.match(t):
        return True
    if t in METADATA_TAGS:
        return True
    return False


def classify_tag(tag: str) -> str:
    """Return exactly one of 'metadata' or 'topic' for a (lowercased) tag."""
    t = tag.lower()
    if NUMERIC_RELEASE_RE.match(t) or t in CODENAMES or t in FLAVORS:
        return "metadata"
    return "topic"


def classify_tags(tags: Iterable[str]) -> list[str]:
    return [classify_tag(t) for t in tags]


def taxonomy_audit() -> dict:
    """Self-check every canonical codename/flavor/numeric form and topic examples."""
    checks = {
        "numeric_versions_metadata": ["22.04", "22.04.1", "20.04", "18.04", "24.10"],
        "numeric_non_metadata": ["22.4", "2204", "4.04", "022.04", "22.04-beta"],
        "codenames_metadata": sorted(CODENAMES),
        "flavors_metadata": sorted(FLAVORS),
        "topic_examples": ["kde", "plasma", "networking", "network-manager", "internet", "apt", "bash"],
    }
    results = {}
    all_ok = True
    for group, tags in checks.items():
        expected_metadata = group in ("numeric_versions_metadata", "codenames_metadata", "flavors_metadata")
        classes = {t: classify_tag(t) for t in tags}
        ok = all((c == "metadata") == expected_metadata for c in classes.values())
        all_ok = all_ok and ok
        results[group] = {"ok": ok, "n": len(tags), "classes": classes}
    return {"all_ok": all_ok, "n_codenames": len(CODENAMES), "n_flavors": len(FLAVORS),
            "numeric_regex": NUMERIC_RELEASE_RE.pattern, "results": results}
