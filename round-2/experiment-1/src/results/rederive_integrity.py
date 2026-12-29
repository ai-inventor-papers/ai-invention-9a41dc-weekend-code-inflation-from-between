#!/usr/bin/env python3
"""Independent integrity recount: route/mask counts, zero/share counts and extracted XML hashes."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    stage3 = np.load(ROOT / "checkpoints/stage3_final.npz")
    route = stage3["route"].astype(np.uint8)
    has_type2 = stage3["has_type2"].astype(bool)
    has_edit = stage3["has_edit"].astype(bool)
    has5 = stage3["has5"].astype(bool)
    has8 = stage3["has8"].astype(bool)
    has24 = stage3["has24"].astype(bool)
    repeated_type2 = int((stage3["n_type2"] > 1).sum())
    route_counts = {
        "fallback_no_type2": int((route == 0).sum()),
        "posts_body_single_body_revision": int((route == 1).sum()),
        "rendered_initial_markdown": int((route == 2).sum()),
    }
    route_single_mask = (route == 1) & (~has_edit)
    literal_single_mask = has_type2 & (~has5)
    out = {
        "route_counts": route_counts,
        "audit_single_mask_route_consistent": int(route_single_mask.sum()),
        "audit_literal_type2_no_type5_mask": int(literal_single_mask.sum()),
        "audit_masks_identical": bool(np.array_equal(route_single_mask, literal_single_mask)),
        "flags": {
            "has_type2": int(has_type2.sum()),
            "has_edit": int(has_edit.sum()),
            "has_type5": int(has5.sum()),
            "has_type8": int(has8.sum()),
            "has_type24": int(has24.sum()),
            "repeated_type2_questions": repeated_type2,
        },
        "raw_zero": int((stage3["raw"] == 0).sum()),
        "share_defined": int(np.isfinite(stage3["share"]).sum()),
        "extracted_sha256": {
            "Posts.xml": sha256_file(ROOT / "scratch/extracted/Posts.xml") if (ROOT / "scratch/extracted/Posts.xml").exists() else None,
            "PostHistory.xml": sha256_file(ROOT / "scratch/extracted/PostHistory.xml") if (ROOT / "scratch/extracted/PostHistory.xml").exists() else None,
        },
    }
    target = ROOT / "results/rederive_integrity.json"
    target.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
