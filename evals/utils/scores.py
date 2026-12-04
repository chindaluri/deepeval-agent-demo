"""Per-case score log and the regression gate."""

import json
import os
import shutil

from evals.config import BASELINE_PATH, LATEST_PATH, REPORTS_DIR, SCORE_DROP


def begin_run() -> None:
    os.makedirs(REPORTS_DIR, exist_ok=True)
    with open(LATEST_PATH, "w", encoding="utf-8"):
        pass


def _append(rows: list[dict]) -> None:
    os.makedirs(REPORTS_DIR, exist_ok=True)
    with open(LATEST_PATH, "a", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row) + "\n")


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
    rows = rows_from_result(case_id, group, result)
    _append(rows)
    return rows


def record_row(case_id: str, group: str, metric: str, score: float | None, success: bool) -> dict:
    row = {
        "id": case_id,
        "group": group,
        "metric": metric,
        "score": score,
        "success": success,
    }
    _append([row])
    return row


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


def accept_baseline() -> str:
    if not os.path.exists(LATEST_PATH) or os.path.getsize(LATEST_PATH) == 0:
        raise FileNotFoundError(
            "No latest scores in evals/reports. Run a suite before accepting a baseline."
        )
    os.makedirs(REPORTS_DIR, exist_ok=True)
    shutil.copyfile(LATEST_PATH, BASELINE_PATH)
    return BASELINE_PATH
