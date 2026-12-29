"""Load and validate the staged dependency art_yKVwfj3GK0je (inputs only).

The experiment reads five staged files copied from the iter-2 pinned-dump
artifact into dep/results/.  Nothing is downloaded here; every assertion in
the protocol's INPUT VALIDATION block is checked and any failure makes the
dependency-integrity gate fail (verdict cannot_tell, no API calls made).
"""
from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from loguru import logger

import config


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def epoch_to_utc(epoch: int) -> str:
    return datetime.fromtimestamp(int(epoch), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _load_json(path: Path) -> tuple[Any, str | None]:
    try:
        return json.loads(path.read_text(encoding="utf-8")), None
    except FileNotFoundError:
        return None, "missing_file"
    except (json.JSONDecodeError, UnicodeDecodeError, OSError) as exc:
        return None, f"{type(exc).__name__}: {exc}"


@dataclass
class DependencyBundle:
    ok: bool = False
    problems: list[str] = field(default_factory=list)
    checks: dict[str, dict[str, Any]] = field(default_factory=dict)

    D: int | None = None
    weekday_count: int | None = None
    weekend_count: int | None = None
    E0: int | None = None
    C: int | None = None
    E1: int | None = None
    E2: int | None = None
    max_creationdate: str | None = None
    snapshot_utc: str | None = None
    qid_max: int | None = None

    archive: dict[str, Any] = field(default_factory=dict)
    calibration: dict[str, Any] = field(default_factory=dict)
    ids: list[int] = field(default_factory=list)
    id_keys: list[str] = field(default_factory=list)
    fingerprint: str | None = None
    agree_count: int | None = None
    audit_summary: dict[str, Any] = field(default_factory=dict)

    file_hashes: dict[str, str] = field(default_factory=dict)
    file_sizes: dict[str, int] = field(default_factory=dict)
    dep_dir: str = config.DEP_SUBDIR

    # ---- serialisation helpers -------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "problems": list(self.problems),
            "checks": self.checks,
            "D": self.D,
            "weekday_count": self.weekday_count,
            "weekend_count": self.weekend_count,
            "E0": self.E0,
            "C": self.C,
            "E1": self.E1,
            "E2": self.E2,
            "max_creationdate": self.max_creationdate,
            "snapshot_utc": self.snapshot_utc,
            "qid_max": self.qid_max,
            "archive": dict(self.archive),
            "calibration": self.calibration,
            "ids_count": len(self.ids),
            "ids_first": self.ids[:5],
            "ids_last": self.ids[-5:],
            "fingerprint": self.fingerprint,
            "agree_count": self.agree_count,
            "audit_summary": self.audit_summary,
            "file_hashes": self.file_hashes,
            "file_sizes": self.file_sizes,
            "dep_dir": self.dep_dir,
        }

    def provenance(self) -> dict[str, Any]:
        cal_items = self.calibration.get("fetched_items", {}) if isinstance(self.calibration, dict) else {}
        calibration_summary = {
            "source": self.calibration.get("source") if isinstance(self.calibration, dict) else None,
            "convention": self.calibration.get("convention") if isinstance(self.calibration, dict) else None,
            "both_reproduce_expected": self.calibration.get("both_reproduce_expected") if isinstance(self.calibration, dict) else None,
            "fetched_items_epochs": {
                key: {
                    "question_id": cal_items.get(key, {}).get("question_id"),
                    "creation_date_epoch": cal_items.get(key, {}).get("creation_date_epoch"),
                    "creation_date_utc": cal_items.get(key, {}).get("creation_date_utc"),
                    "utc_date": cal_items.get(key, {}).get("utc_date"),
                    "weekday_or_weekend": cal_items.get(key, {}).get("weekday_or_weekend"),
                    "owner_user_id": cal_items.get(key, {}).get("owner_user_id"),
                    "tags": cal_items.get(key, {}).get("tags"),
                    "reproduces_expected": cal_items.get(key, {}).get("reproduces_expected"),
                }
                for key in ("1509657", "1509701")
            },
        }
        return {
            "dependency_artifact": config.DEPENDENCY_ARTIFACT,
            "dependency_title": config.DEPENDENCY_TITLE,
            "staged_files": {
                rel: {"sha256": self.file_hashes.get(rel), "bytes": self.file_sizes.get(rel)}
                for rel in config.EXPECTED_DEP_FILES
            },
            "expected_staged_sha256": dict(config.EXPECTED_DEP_SHA256),
            "archive_identity": {
                "identifier": self.archive.get("identifier"),
                "name": self.archive.get("name"),
                "size_bytes": self.archive.get("size"),
                "sha1": self.archive.get("sha1"),
                "mtime": self.archive.get("mtime"),
                "mtime_utc": epoch_to_utc(int(self.archive["mtime"])) if str(self.archive.get("mtime", "")).isdigit() else None,
                "url": self.archive.get("url"),
            },
            "dump_counts": {
                "eligible_question_count": self.D,
                "weekday_count": self.weekday_count,
                "weekend_count": self.weekend_count,
                "sum": (self.weekday_count + self.weekend_count)
                if _is_int(self.weekday_count) and _is_int(self.weekend_count) else None,
                "max_epoch": self.E0,
                "max_creationdate": self.max_creationdate,
                "snapshot_epoch": self.C,
                "snapshot_utc": self.snapshot_utc,
                "qid_max": self.qid_max,
            },
            "calibration_probe": calibration_summary,
            "parser_audit": {
                "requested": self.audit_summary.get("audit_n_requested"),
                "audited_count": self.audit_summary.get("audited_count"),
                "agree_count": self.agree_count,
                "agree_fraction": self.audit_summary.get("agree_fraction"),
                "min_agree_required": self.audit_summary.get("min_agree_required"),
                "audit_gate_passed": self.audit_summary.get("audit_gate_passed"),
                "seed": config.SEED,
                "audit_order_rule": self.audit_summary.get("audit_order_rule"),
                "audit_ids_generated_matches_csv": self.audit_summary.get("audit_ids_generated_matches_csv"),
                "audit_ids_fingerprint": self.fingerprint,
                "missing_posts_ids": self.audit_summary.get("missing_posts_ids"),
                "mismatch_ids": self.audit_summary.get("mismatch_ids"),
                "mismatch_count": self.audit_summary.get("mismatch_ids_count"),
            },
        }


def load_dependencies(dep_dir: Path) -> DependencyBundle:
    """Read all five staged files and apply the protocol's INPUT VALIDATION."""
    bundle = DependencyBundle(dep_dir=str(dep_dir))
    dep_dir = Path(dep_dir)
    files_ok = True

    # ---- 1. presence + frozen SHA-256 digests ---------------------------------
    for rel in config.EXPECTED_DEP_FILES:
        path = dep_dir / rel
        if not path.is_file():
            bundle.problems.append(f"missing_dependency_file:{rel}")
            files_ok = False
            continue
        digest = sha256_file(path)
        bundle.file_hashes[rel] = digest
        bundle.file_sizes[rel] = path.stat().st_size
        expected = config.EXPECTED_DEP_SHA256.get(rel)
        if expected and digest != expected:
            bundle.problems.append(f"dependency_sha256_mismatch:{rel}:got={digest}:expected={expected}")
            files_ok = False
    bundle.checks["dependency_files"] = {
        "value": {"files_present": sum(1 for r in config.EXPECTED_DEP_FILES if r in bundle.file_hashes),
                  "sha256": bundle.file_hashes},
        "limit": {"files": list(config.EXPECTED_DEP_FILES), "sha256": config.EXPECTED_DEP_SHA256},
        "pass": files_ok,
    }

    # ---- 2. data_summary.json --------------------------------------------------
    summary_obj: Any = None
    summary_err: str | None = None
    if "data_summary.json" in bundle.file_hashes:
        summary_obj, summary_err = _load_json(dep_dir / "data_summary.json")
    summary_pass = False
    if isinstance(summary_obj, dict):
        D_raw = summary_obj.get("eligible_question_count")
        D_ok = _is_int(D_raw) and D_raw == config.EXPECTED_D
        if not D_ok:
            bundle.problems.append(f"data_summary.eligible_question_count:{D_raw}")
        bundle.D = D_raw if _is_int(D_raw) else None

        rows_total = summary_obj.get("question_rows_total")
        if _is_int(rows_total) and _is_int(D_raw) and rows_total != D_raw:
            bundle.problems.append(f"data_summary.question_rows_total:{rows_total}!=eligible:{D_raw}")

        wc = summary_obj.get("weekday_count")
        wk = summary_obj.get("weekend_count")
        sum_ok = _is_int(wc) and _is_int(wk) and _is_int(D_raw) and wc + wk == D_raw
        if not sum_ok:
            bundle.problems.append(f"data_summary.weekday_plus_weekend:{wc}+{wk}!=D:{D_raw}")
        bundle.weekday_count = wc if _is_int(wc) else None
        bundle.weekend_count = wk if _is_int(wk) else None

        e0 = summary_obj.get("max_epoch")
        if _is_int(e0) and e0 == config.EXPECTED_E0:
            bundle.E0 = e0
        else:
            bundle.problems.append(f"data_summary.max_epoch:{e0}")
            bundle.E0 = e0 if _is_int(e0) else None

        c = summary_obj.get("snapshot_epoch")
        if _is_int(c) and c == config.EXPECTED_C:
            bundle.C = c
        else:
            bundle.problems.append(f"data_summary.snapshot_epoch:{c}")
            bundle.C = c if _is_int(c) else None

        max_cd = summary_obj.get("max_creationdate")
        if max_cd != config.EXPECTED_MAX_CREATIONDATE:
            bundle.problems.append(f"data_summary.max_creationdate:{max_cd}")
        bundle.max_creationdate = max_cd

        snap_utc = summary_obj.get("snapshot_utc")
        if snap_utc != config.EXPECTED_SNAPSHOT_UTC:
            bundle.problems.append(f"data_summary.snapshot_utc:{snap_utc}")
        bundle.snapshot_utc = snap_utc

        qmax = summary_obj.get("qid_max")
        bundle.qid_max = qmax if _is_int(qmax) else None

        summary_pass = (D_ok and sum_ok
                        and _is_int(e0) and e0 == config.EXPECTED_E0
                        and _is_int(c) and c == config.EXPECTED_C
                        and max_cd == config.EXPECTED_MAX_CREATIONDATE
                        and snap_utc == config.EXPECTED_SNAPSHOT_UTC)
    elif summary_err is not None:
        bundle.problems.append(f"data_summary_load_error:{summary_err}")
    else:
        bundle.problems.append("data_summary_unavailable")
    bundle.checks["data_summary"] = {
        "value": {
            "eligible_question_count": bundle.D,
            "weekday_count": bundle.weekday_count,
            "weekend_count": bundle.weekend_count,
            "weekday_plus_weekend": (bundle.weekday_count + bundle.weekend_count)
            if _is_int(bundle.weekday_count) and _is_int(bundle.weekend_count) else None,
            "max_epoch": bundle.E0,
            "max_creationdate": bundle.max_creationdate,
            "snapshot_epoch": bundle.C,
            "snapshot_utc": bundle.snapshot_utc,
        },
        "limit": {
            "eligible_question_count": config.EXPECTED_D,
            "weekday_plus_weekend": config.EXPECTED_D,
            "weekday_count": config.EXPECTED_WEEKDAY_COUNT,
            "weekend_count": config.EXPECTED_WEEKEND_COUNT,
            "max_epoch": config.EXPECTED_E0,
            "max_creationdate": config.EXPECTED_MAX_CREATIONDATE,
            "snapshot_epoch": config.EXPECTED_C,
            "snapshot_utc": config.EXPECTED_SNAPSHOT_UTC,
        },
        "pass": summary_pass,
    }

    # ---- 3. archive_identity.json ---------------------------------------------
    arch_obj: Any = None
    arch_err: str | None = None
    if "archive_identity.json" in bundle.file_hashes:
        arch_obj, arch_err = _load_json(dep_dir / "archive_identity.json")
    archive_pass = False
    if isinstance(arch_obj, dict):
        bundle.archive = dict(arch_obj)
        size = arch_obj.get("size")
        sha1 = str(arch_obj.get("sha1", "")).strip().lower()
        mtime = str(arch_obj.get("mtime"))
        name = arch_obj.get("name")
        ident = arch_obj.get("identifier")
        if size != config.EXPECTED_ARCHIVE_SIZE:
            bundle.problems.append(f"archive_identity.size:{size}")
        if sha1 != config.EXPECTED_ARCHIVE_SHA1:
            bundle.problems.append(f"archive_identity.sha1:{sha1}")
        if mtime != config.EXPECTED_ARCHIVE_MTIME:
            bundle.problems.append(f"archive_identity.mtime:{mtime}")
        archive_pass = (size == config.EXPECTED_ARCHIVE_SIZE
                        and sha1 == config.EXPECTED_ARCHIVE_SHA1
                        and mtime == config.EXPECTED_ARCHIVE_MTIME)
        # identifier/name are provenance, not count assertions.
        if ident is not None and ident != "stackexchange":
            bundle.problems.append(f"archive_identity.identifier:{ident}")
            archive_pass = False
        if name is not None and name != config.EXPECTED_ARCHIVE_NAME:
            bundle.problems.append(f"archive_identity.name:{name}")
            archive_pass = False
    elif arch_err is not None:
        bundle.problems.append(f"archive_identity_load_error:{arch_err}")
    else:
        bundle.problems.append("archive_identity_unavailable")
    bundle.checks["archive_identity"] = {
        "value": {"name": bundle.archive.get("name"), "size": bundle.archive.get("size"),
                  "sha1": bundle.archive.get("sha1"), "mtime": str(bundle.archive.get("mtime")),
                  "identifier": bundle.archive.get("identifier")},
        "limit": {"name": config.EXPECTED_ARCHIVE_NAME, "size": config.EXPECTED_ARCHIVE_SIZE,
                  "sha1": config.EXPECTED_ARCHIVE_SHA1, "mtime": config.EXPECTED_ARCHIVE_MTIME,
                  "identifier": "stackexchange"},
        "pass": archive_pass,
    }

    # ---- 4. calibration_live_api_probe.json -----------------------------------
    cal_obj: Any = None
    cal_err: str | None = None
    if "calibration_live_api_probe.json" in bundle.file_hashes:
        cal_obj, cal_err = _load_json(dep_dir / "calibration_live_api_probe.json")
    cal_pass = False
    if isinstance(cal_obj, dict):
        bundle.calibration = dict(cal_obj)
        items = cal_obj.get("fetched_items", {})
        both_flag = cal_obj.get("both_reproduce_expected") is True
        convention_ok = cal_obj.get("convention") == "block_only"
        if not both_flag:
            bundle.problems.append("calibration.both_reproduce_expected_not_true")
        if not convention_ok:
            bundle.problems.append(f"calibration.convention:{cal_obj.get('convention')}")
        item_ok = True
        for id_str, epoch in config.CALIBRATION_EPOCH_BY_ID.items():
            rec = items.get(id_str)
            if not isinstance(rec, dict):
                bundle.problems.append(f"calibration.missing_item:{id_str}")
                item_ok = False
                continue
            checks_local = [
                rec.get("question_id") == int(id_str),
                rec.get("creation_date_epoch") == epoch,
                rec.get("creation_date_utc") == config.CALIBRATION_UTC_BY_ID[id_str],
                rec.get("reproduces_expected") is True,
            ]
            # Store truncated records (no bodies; probe has none) for provenance.
            if checks_local[0] is not True:
                bundle.problems.append(f"calibration.question_id:{id_str}:{rec.get('question_id')}")
            if not checks_local[1]:
                bundle.problems.append(f"calibration.creation_date_epoch:{id_str}:{rec.get('creation_date_epoch')}")
                bundle.E1 = rec.get("creation_date_epoch") if id_str == "1509657" and _is_int(rec.get("creation_date_epoch")) else bundle.E1
                bundle.E2 = rec.get("creation_date_epoch") if id_str == "1509701" and _is_int(rec.get("creation_date_epoch")) else bundle.E2
            else:
                if id_str == "1509657":
                    bundle.E1 = epoch
                else:
                    bundle.E2 = epoch
            if not checks_local[2]:
                bundle.problems.append(f"calibration.creation_date_utc:{id_str}:{rec.get('creation_date_utc')}")
            if not checks_local[3]:
                bundle.problems.append(f"calibration.reproduces_expected:{id_str}")
            item_ok = item_ok and all(checks_local)
        cal_pass = both_flag and convention_ok and item_ok
    elif cal_err is not None:
        bundle.problems.append(f"calibration_load_error:{cal_err}")
    else:
        bundle.problems.append("calibration_unavailable")
    bundle.checks["calibration_probe"] = {
        "value": {
            "convention": cal_obj.get("convention") if isinstance(cal_obj, dict) else None,
            "both_reproduce_expected": cal_obj.get("both_reproduce_expected") if isinstance(cal_obj, dict) else None,
            "creation_expectations": {
                "1509657": {"epoch": config.EXPECTED_E1, "utc": config.CALIBRATION_UTC_BY_ID["1509657"]},
                "1509701": {"epoch": config.EXPECTED_E2, "utc": config.CALIBRATION_UTC_BY_ID["1509701"]},
            },
        },
        "limit": "both items reproduce the expected block_only measures and have creation epochs E1/E2",
        "pass": cal_pass,
    }

    # ---- 5. parser_audit.csv --------------------------------------------------
    csv_ok = False
    csv_err: str | None = None
    raw_rows: list[dict[str, str]] = []
    csv_path = dep_dir / "parser_audit.csv"
    if "parser_audit.csv" in bundle.file_hashes:
        try:
            with csv_path.open("r", encoding="utf-8", newline="") as fh:
                reader = csv.DictReader(fh)
                fieldnames = reader.fieldnames or []
                if "question_id" not in fieldnames or "sha256_order_key" not in fieldnames:
                    csv_err = f"missing_columns:{fieldnames}"
                else:
                    raw_rows = list(reader)
        except (OSError, csv.Error, UnicodeDecodeError) as exc:
            csv_err = f"{type(exc).__name__}: {exc}"
    else:
        csv_err = "file_absent"

    if csv_err is not None:
        bundle.problems.append(f"parser_audit_csv:{csv_err}")
    if raw_rows:
        ids: list[int] = []
        keys: list[str] = []
        parse_ok = True
        for row in raw_rows:
            q_raw = (row.get("question_id") or "").strip()
            k_raw = (row.get("sha256_order_key") or "").strip()
            try:
                qid = int(q_raw)
            except ValueError:
                bundle.problems.append(f"parser_audit_csv.bad_question_id:{q_raw}")
                parse_ok = False
                continue
            if qid <= 0:
                bundle.problems.append(f"parser_audit_csv.nonpositive_id:{qid}")
                parse_ok = False
                continue
            ids.append(qid)
            keys.append(k_raw)
        bundle.ids = ids
        bundle.id_keys = keys

        if len(ids) != len(set(ids)):
            bundle.problems.append("parser_audit_csv.duplicate_ids")
            parse_ok = False
        if len(keys) != len(set(keys)):
            bundle.problems.append("parser_audit_csv.duplicate_keys")
            parse_ok = False
        if keys != sorted(keys):
            bundle.problems.append("parser_audit_csv.keys_not_ascending")
            parse_ok = False
        bad_keys = []
        for qid, key in zip(ids, keys):
            expected_key = sha256_text(f"{config.SEED}:{qid}")
            if key != expected_key:
                bad_keys.append(qid)
        if bad_keys:
            bundle.problems.append(f"parser_audit_csv.order_key_mismatch:{len(bad_keys)} ids e.g. {bad_keys[:5]}")
            parse_ok = False
        csv_ok = parse_ok and len(raw_rows) == config.AUDIT_N
    bundle.checks["parser_audit_csv"] = {
        "value": {"rows": len(raw_rows), "unique_ids": len(set(bundle.ids)),
                  "keys_ascending": bundle.id_keys == sorted(bundle.id_keys) if bundle.id_keys else False,
                  "ids_first": bundle.ids[:5], "ids_last": bundle.ids[-5:]},
        "limit": {"rows": config.AUDIT_N, "unique_ids": config.AUDIT_N,
                  "key_rule": f"sha256('{config.SEED}:<question_id>').hexdigest(), ascending"},
        "pass": csv_ok,
    }
    if len(raw_rows) != config.AUDIT_N:
        bundle.problems.append(f"parser_audit_csv.row_count:{len(raw_rows)}")

    # ---- 6. parser_audit.json -------------------------------------------------
    audit_obj: Any = None
    audit_err: str | None = None
    if "parser_audit.json" in bundle.file_hashes:
        audit_obj, audit_err = _load_json(dep_dir / "parser_audit.json")
    audit_pass = False
    if isinstance(audit_obj, dict):
        gen_raw = audit_obj.get("audit_ids_generated")
        gen_ids = [int(x) for x in gen_raw] if isinstance(gen_raw, list) else None
        ids_match = gen_ids == bundle.ids if gen_ids is not None else False
        if not ids_match:
            bundle.problems.append("parser_audit.json.audit_ids_generated_mismatch_csv_order")
        fp_rec = audit_obj.get("audit_ids_fingerprint")
        fp_calc = sha256_text("\n".join(str(i) for i in sorted(bundle.ids))) if bundle.ids else None
        bundle.fingerprint = fp_calc
        if fp_rec != fp_calc:
            bundle.problems.append(f"parser_audit.json.fingerprint_mismatch:{fp_rec}!=recomputed:{fp_calc}")
        if fp_calc != config.EXPECTED_FINGERPRINT:
            bundle.problems.append(f"parser_audit.json.fingerprint_constant:{fp_calc}")
        agree = audit_obj.get("agree_count")
        agree_ok = _is_int(agree) and agree >= config.EXPECTED_AGREE_MIN
        if not agree_ok:
            bundle.problems.append(f"parser_audit.json.agree_count_below_gate:{agree}")
        bundle.agree_count = agree if _is_int(agree) else None
        gate_flag = audit_obj.get("audit_gate_passed")
        if gate_flag is not True:
            bundle.problems.append(f"parser_audit.json.audit_gate_passed:{gate_flag}")
        req_n = audit_obj.get("audit_n_requested")
        aud_n = audit_obj.get("audited_count")
        rows_count = len(audit_obj.get("rows") or [])
        if req_n != config.AUDIT_N or aud_n != config.AUDIT_N or rows_count != config.AUDIT_N:
            bundle.problems.append(f"parser_audit.json.counts:requested={req_n},audited={aud_n},rows={rows_count}")
        mismatch_ids = audit_obj.get("mismatch_ids")
        missing_ids = audit_obj.get("missing_posts_ids")
        bundle.audit_summary = {
            "cache_key": audit_obj.get("cache_key"),
            "convention": audit_obj.get("convention"),
            "seed": audit_obj.get("seed"),
            "audit_n_requested": req_n,
            "audited_count": aud_n,
            "agree_count": agree,
            "agree_fraction": audit_obj.get("agree_fraction"),
            "min_agree_required": audit_obj.get("min_agree_required"),
            "audit_gate_passed": gate_flag,
            "audit_order_rule": audit_obj.get("audit_order_rule"),
            "audit_ids_generated_matches_csv": ids_match,
            "audit_ids_fingerprint": fp_rec,
            "audit_ids_fingerprint_recomputed": fp_calc,
            "missing_posts_ids": missing_ids,
            "mismatch_ids": mismatch_ids,
            "mismatch_count": len(mismatch_ids) if isinstance(mismatch_ids, list) else None,
            "tolerances": audit_obj.get("tolerances"),
            "rows": rows_count,
            "elapsed_s": audit_obj.get("elapsed_s"),
        }
        audit_pass = (ids_match and fp_rec == fp_calc == config.EXPECTED_FINGERPRINT
                      and agree_ok and gate_flag is True
                      and req_n == config.AUDIT_N and aud_n == config.AUDIT_N
                      and rows_count == config.AUDIT_N)
    elif audit_err is not None:
        bundle.problems.append(f"parser_audit_json_load_error:{audit_err}")
    else:
        bundle.problems.append("parser_audit_json_unavailable")
    bundle.checks["parser_audit_json"] = {
        "value": {
            "audit_ids_generated_matches_csv": bundle.audit_summary.get("audit_ids_generated_matches_csv"),
            "fingerprint_recorded": bundle.audit_summary.get("audit_ids_fingerprint"),
            "fingerprint_recomputed": bundle.fingerprint,
            "agree_count": bundle.agree_count,
            "audit_gate_passed": bundle.audit_summary.get("audit_gate_passed"),
            "audited_count": bundle.audit_summary.get("audited_count"),
            "audit_n_requested": bundle.audit_summary.get("audit_n_requested"),
        },
        "limit": {
            "audit_ids_generated": "equals parser_audit.csv question_id column in file order",
            "fingerprint": config.EXPECTED_FINGERPRINT,
            "agree_count_at_least": config.EXPECTED_AGREE_MIN,
            "audited_count": config.AUDIT_N,
        },
        "pass": audit_pass,
    }

    # ---- 7. epoch/UTC constant self-check -------------------------------------
    epoch_checks = []
    epoch_pass = True
    for epoch, expected_utc in config.EPOCH_UTC.items():
        got = epoch_to_utc(epoch)
        epoch_checks.append({"epoch": epoch, "got": got, "expected": expected_utc, "pass": got == expected_utc})
        if got != expected_utc:
            epoch_pass = False
            bundle.problems.append(f"epoch_utc_mismatch:{epoch}:{got}")
    bundle.checks["epoch_utc_constants"] = {
        "value": epoch_checks,
        "limit": "epoch_to_utc must equal the protocol's recorded UTC dates",
        "pass": epoch_pass,
    }

    bundle.ok = len(bundle.problems) == 0
    bundle.checks["dependency_integrity_gate"] = {
        "value": {
            "problems": list(bundle.problems),
            "D": bundle.D,
            "E0": bundle.E0,
            "E1": bundle.E1,
            "E2": bundle.E2,
            "C": bundle.C,
            "ids_count": len(bundle.ids),
            "fingerprint": bundle.fingerprint,
            "agree_count": bundle.agree_count,
        },
        "limit": "every INPUT VALIDATION assertion of the protocol holds on the staged dependency files",
        "pass": bundle.ok,
    }
    logger.info("dependency integrity: ok={} problems={}", bundle.ok, bundle.problems)
    return bundle
