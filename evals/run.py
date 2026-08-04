import argparse
import json
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).parent


def load_dataset():
    samples = json.loads((ROOT / "dataset.json").read_text(encoding="utf-8"))
    assert len(samples) == 40 and len({item["id"] for item in samples}) == 40
    return samples


def request(url, method="GET", body=None):
    data = json.dumps(body).encode() if body is not None else None
    with urllib.request.urlopen(urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"}), timeout=30) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    samples = load_dataset()
    if args.dry_run:
        print(f"validated {len(samples)} fixed evaluation samples")
        return
    results = []
    for sample in samples:
        task = request(f"{args.base_url}/api/tasks", "POST", {"question": sample["question"], "hard_constraints": sample["must_cover"]})
        request(f"{args.base_url}/api/tasks/{task['id']}/start", "POST")
        while True:
            task = request(f"{args.base_url}/api/tasks/{task['id']}")
            if task["status"] in {"completed", "failed", "cancelled"}:
                break
            time.sleep(2)
        report = task.get("report_markdown", "")
        covered = sum(term in report for term in sample["must_cover"])
        results.append({"id": sample["id"], "status": task["status"], "constraint_coverage": covered / len(sample["must_cover"]), "evidence_count": len(task.get("evidence", []))})
    (ROOT / "report.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    completed = sum(item["status"] == "completed" for item in results)
    coverage = sum(item["constraint_coverage"] for item in results) / len(results)
    (ROOT / "report.md").write_text(f"# TechScout 评测报告\n\n- 完成率：{completed / len(results):.1%}\n- 硬约束覆盖率：{coverage:.1%}\n", encoding="utf-8")


if __name__ == "__main__":
    main()

