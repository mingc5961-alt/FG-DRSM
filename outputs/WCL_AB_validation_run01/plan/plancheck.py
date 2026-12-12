"""Check the WCL experiment manifest or expand its cells into server task keys."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path


def read_plan(directory):
    with (directory / "preregister.json").open(encoding="utf-8-sig") as stream:
        config = json.load(stream)
    with (directory / "matrix.csv").open(encoding="utf-8-sig", newline="") as stream:
        cells = list(csv.DictReader(stream))
    if not cells:
        raise ValueError("Empty experiment matrix")
    return config, cells


def validate(config, cells):
    seeds = config["开发与盲测"]["新种子"]
    for name, segment in seeds.items():
        if segment["末"] - segment["首"] + 1 != segment["数量"]:
            raise ValueError(f"Wrong seed count: {name}")
    segments = [seeds[name] for name in ("fit", "tune", "calcheck", "test")]
    for i, first in enumerate(segments):
        for other in segments[i + 1:]:
            if max(first["首"], other["首"]) <= min(first["末"], other["末"]):
                raise ValueError("Two independent seed splits overlap")
    test = seeds["test"]
    nested = seeds["nested_diagnostics"]
    if not (test["首"] == nested["首"] and nested["末"] <= test["末"]):
        raise ValueError("Stress cases must use the first confirmatory seeds")
    ignored = {"cell_id", "block", "tags_at_n", "n_units", "split", "unit"}
    keys = [key for key in cells[0] if key not in ignored]
    seen_ids, seen_conditions = set(), set()
    for cell in cells:
        task = cell["cell_id"]
        condition = tuple(cell[k] for k in keys)
        if task in seen_ids or condition in seen_conditions or not all(cell.values()):
            raise ValueError(f"Duplicate identifier, duplicate configuration or empty field: {task}")
        seen_ids.add(task)
        seen_conditions.add(condition)
        n = int(cell["n_units"])
        if cell["panel"] in ("R16", "M8"):
            if cell["split"] not in ("NEW192", "NEW192_FIRST48"):
                raise ValueError(f"Unknown simulation split: {task}")
            expected = test["数量"] if cell["split"] == "NEW192" else nested["数量"]
        else:
            if cell["split"] != "ARCHIVED_DAYS":
                raise ValueError(f"Unknown replay split: {task}")
            expected = {"AMOV": 17, "IDF": 8}[cell["panel"]]
        group_sizes = [int(tag.rsplit("@", 1)[1]) for tag in cell["tags_at_n"].split("|")]
        if n != expected or max(group_sizes) != n or min(group_sizes) <= 0:
            raise ValueError(f"Incorrect unit count or analysis tag: {task}")
    core = Counter(c["block"] for c in cells)
    if core["OPEN"] != 16 or core["DEPLOY"] != 36 or core["RR_CONTROL"] != 6:
        raise ValueError("Incomplete primary matrix")
    return test["首"]


def expand(cells, start_seed, destination):
    fields = ["task_id", "cluster_key", "included_analyses", *cells[0].keys()]
    with destination.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for cell in cells:
            tags = [tag.rsplit("@", 1) for tag in cell["tags_at_n"].split("|")]
            for i in range(int(cell["n_units"])):
                if cell["unit"] == "logged_day_nominal":
                    cluster = f'{cell["panel"]}-day-slot-{i + 1:02d}'
                else:
                    cluster = str(start_seed + i)
                included = [name for name, limit in tags if i < int(limit)]
                writer.writerow(dict(cell, task_id=f'{cell["cell_id"]}_{cluster}',
                                     cluster_key=cluster, included_analyses="|".join(included)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan-dir", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--emit-tasks", type=Path,
                        help="Write a new CSV containing one task per cell and cluster.")
    args = parser.parse_args()
    config, cells = read_plan(args.plan_dir)
    start_seed = validate(config, cells)
    units = Counter()
    blocks = Counter()
    for cell in cells:
        blocks[cell["block"]] += 1
        units[cell["unit"]] += int(cell["n_units"])
    print(json.dumps(dict(cells=len(cells), unique_tasks=sum(units.values()),
                          units=units, blocks=blocks), indent=2))
    if args.emit_tasks:
        expand(cells, start_seed, args.emit_tasks)
        print(f"Saved task keys to {args.emit_tasks}")


if __name__ == "__main__":
    main()
