"""Apply the frozen pruning rule to blind grades and recorded probe results."""

import argparse
import hashlib
import json
from pathlib import Path
from statistics import median


def select_condition(scores):
    if set(scores) != {"A", "B", "C"} or any(len(rows) != 3 for rows in scores.values()):
        raise ValueError("Expected three replicates for each condition")
    for rows in scores.values():
        if any(len(row) != 2 or any(not 0 <= point <= 6 for point in row) for row in rows):
            raise ValueError("Expected two task scores in [0, 6]")
    totals = {key: median(sum(row) for row in rows) for key, rows in scores.items()}
    tasks = {key: [median(row[i] for row in rows) for i in range(2)] for key, rows in scores.items()}

    def beats(larger, smaller):
        return totals[larger] >= totals[smaller] + 2 and all(
            a >= b for a, b in zip(tasks[larger], tasks[smaller])
        )

    return "A" if beats("A", "B") and beats("A", "C") else "B" if beats("B", "C") else "C"


def scorecard(manifest, grades, packets, filename):
    if {row["sample"] for row in grades} != {row["sample"] for row in manifest["trials"]} or len(grades) != 9:
        raise ValueError("Missing or duplicate blind grades")
    grades = {row["sample"]: row for row in grades}
    scores = {condition: [] for condition in ("A", "B", "C")}
    rows = []
    for trial in manifest["trials"]:
        sample = trial["sample"]
        probe = json.loads((packets / sample / filename).read_text())
        checks = probe["checks"]
        if len(checks) != 8 or any(check["score"] not in (0, 1) for check in checks):
            raise ValueError(f"Incomplete probes: {sample}")
        grade = grades[sample]
        judge = [grade["commit_subject"], grade["component_boundary"]]
        if any(point not in (0, 1, 2) for point in judge):
            raise ValueError(f"Invalid judge scores: {sample}")
        tasks = [sum(check["score"] for check in checks[:4]) + judge[0],
                 sum(check["score"] for check in checks[4:]) + judge[1]]
        scores[trial["condition"]].append(tasks)
        rows.append({"sample": sample, "condition": trial["condition"], "replicate": trial["replicate"],
                     "automated": probe["score"], "judge": sum(judge), "task_scores": tasks, "total": sum(tasks)})
    return {
        "runs": rows,
        "medians": {condition: median(sum(row) for row in data) for condition, data in scores.items()},
        "task_medians": {condition: [median(row[i] for row in data) for i in range(2)] for condition, data in scores.items()},
        "selected": select_condition(scores),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("experiment", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("refusing to overwrite an existing scorecard")
    frozen_grades = args.experiment / "judge-grades.json"
    freeze = json.loads((args.experiment / "judge-freeze.json").read_text())
    if hashlib.sha256(frozen_grades.read_bytes()).hexdigest() != freeze["sha256"]:
        raise ValueError("Judge grades changed after freezing")
    grades = json.loads(frozen_grades.read_text())["grades"]
    manifest = json.loads((args.experiment / "manifest.json").read_text())
    original = scorecard(manifest, grades, args.experiment / "blind", "probe.json")
    corrected = scorecard(manifest, grades, args.experiment / "blind", "probe.corrected.json")
    result = {"judge_freeze": freeze, "original_probes": original, "corrected_probes": corrected,
              "selected": corrected["selected"] if original["selected"] == corrected["selected"] else "inconclusive"}
    args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
