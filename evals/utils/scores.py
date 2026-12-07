"""Per-case score log and the regression gate."""

import json
import os
import re
from datetime import datetime, timezone

from evals.config import BASELINE_PATH, LATEST_PATH, REPORTS_DIR, SCORE_DROP

_REPORT_NAME = re.compile(r"^\d{8}T\d{6}Z\.jsonl$")

_run_id: str | None = None
_report_path: str | None = None


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _now() -> str:
    return _utc_now().isoformat()


def _report_filename(when: datetime) -> str:
    return when.strftime("%Y%m%dT%H%M%SZ") + ".jsonl"


def begin_run() -> str:
    """Open a new timestamped report. Earlier report files stay put."""
    global _run_id, _report_path
    os.makedirs(REPORTS_DIR, exist_ok=True)
    when = _utc_now()
    _run_id = when.strftime("%Y%m%dT%H%M%SZ")
    _report_path = os.path.join(REPORTS_DIR, _report_filename(when))
    return _report_path


def _stamp(row: dict) -> dict:
    stamped = dict(row)
    stamped["timestamp"] = _now()
    stamped["run"] = _run_id or stamped["timestamp"]
    return stamped


def _append(rows: list[dict]) -> list[dict]:
    if _report_path is None:
        begin_run()
    stamped = [_stamp(row) for row in rows]
    with open(_report_path, "a", encoding="utf-8") as handle:
        for row in stamped:
            handle.write(json.dumps(row) + "\n")
    return stamped


def rows_from_result(case_id: str, group: str, result) -> list[dict]:
    rows = []
    for test in result.test_results:
        for metric in test.metrics_data or []:
            rows.append({
                "id": case_id,
                "group": group,
                "metric": metric.name,
                "score": metric.score,
                "success": bool(metric.success),
            })
    return rows


def record_result(case_id: str, group: str, result) -> list[dict]:
    return _append(rows_from_result(case_id, group, result))


def record_row(case_id: str, group: str, metric: str, score: float | None, success: bool) -> dict:
    row = {
        "id": case_id,
        "group": group,
        "metric": metric,
        "score": score,
        "success": success,
    }
    return _append([row])[0]


def _load(path: str) -> dict[tuple, dict]:
    found = {}
    if not os.path.exists(path):
        return found
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            found[(row["id"], row["group"], row["metric"])] = row
    return found


def regressions(rows: list[dict]) -> list[str]:
    baseline = _load(BASELINE_PATH)
    if not baseline:
        return []
    problems = []
    for row in rows:
        previous = baseline.get((row["id"], row["group"], row["metric"]))
        if previous is None:
            continue
        if previous.get("success") and not row["success"]:
            problems.append(
                f"{row['id']}::{row['group']} {row['metric']} flipped from pass to fail"
            )
        old_score = previous.get("score")
        new_score = row.get("score")
        if old_score is not None and new_score is not None and old_score - new_score > SCORE_DROP:
            problems.append(
                f"{row['id']}::{row['group']} {row['metric']} "
                f"dropped from {old_score:.2f} to {new_score:.2f}"
            )
    return problems


def gate(case_id: str, group: str, result) -> None:
    """Record scores and fail the test on a miss or a regression."""
    rows = record_result(case_id, group, result)
    problems = regressions(rows)
    if not result.test_results:
        problems.append(f"{case_id}::{group} produced no test results")
    elif any(not test.success for test in result.test_results):
        problems.append(f"{case_id}::{group} failed")
    if problems:
        raise AssertionError("\n".join(problems))


def _read_rows(path: str) -> list[dict]:
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return []
    rows = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def newest_report() -> str | None:
    """Path of the latest timestamped report, or latest.jsonl when that is all that exists."""
    if not os.path.isdir(REPORTS_DIR):
        return None
    names = sorted(name for name in os.listdir(REPORTS_DIR) if _REPORT_NAME.match(name))
    if names:
        return os.path.join(REPORTS_DIR, names[-1])
    if os.path.exists(LATEST_PATH) and os.path.getsize(LATEST_PATH) > 0:
        return LATEST_PATH
    return None


def accept_baseline() -> str:
    """Copy the newest timestamped report onto baseline.jsonl. Other reports stay put."""
    source = newest_report()
    rows = _read_rows(source) if source else []
    if not rows:
        raise FileNotFoundError(
            "No report in evals/reports. Run a suite before accepting a baseline."
        )
    os.makedirs(REPORTS_DIR, exist_ok=True)
    with open(BASELINE_PATH, "w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row) + "\n")
    return BASELINE_PATH
