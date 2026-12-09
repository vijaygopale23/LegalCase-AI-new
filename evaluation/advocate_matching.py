"""Reproduce the academic advocate ranking evaluation on hand-labelled fictional cases."""

import json
from math import log2
from statistics import mean, median
from time import perf_counter

from backend.app.config import ROOT, Settings
from backend.app.intelligence.advocate_matching import PRACTICE, case_signals, rank
from scripts.seed_discovery_demo import FIXTURES


def metrics(ranked, labels):
    relevant = [labels.get(item["id"], 0) for item in ranked]
    gain = lambda rows: sum((2**value - 1) / log2(index + 2) for index, value in enumerate(rows))
    found = sum(value > 0 for value in relevant[:3])
    return {"precision_at_3": found / 3, "recall_at_3": found / len(labels),
            "mrr": next((1 / index for index, value in enumerate(relevant, 1) if value), 0),
            "ndcg_at_3": gain(relevant[:3]) / gain(sorted(labels.values(), reverse=True)[:3])}


def run():
    labels = json.loads((ROOT / "evaluation/advocate-matching-labels.json").read_text(encoding="utf-8"))
    model = Settings(jwt_secret="fictional-matching-evaluation-secret").embedding_model_path
    available = [{"id": key, "name": name, "location": city, "jurisdiction": "Maharashtra", "practice_areas": areas,
                  "expertise": expertise, "languages": languages, "available": True}
                 for key, name, city, areas, expertise, languages in FIXTURES if key not in {"ravi-naik", "jaya-rao"}]
    summary = {}
    for method in ("unranked", "category", "semantic", "weighted"):
        results, times = [], []
        for item in labels:
            signals = case_signals(item["description"], "", item["location"], item["language"])
            pool = [profile for profile in available if profile["id"] not in item.get("exclude", [])]
            ranked, mode = rank(signals, pool, model, method)
            assert not ({profile["id"] for profile in ranked} & {"ravi-naik", "jaya-rao", *item.get("exclude", [])})
            assert [profile["id"] for profile in ranked] == [profile["id"] for profile in rank(signals, list(reversed(pool)), model, method)[0]]
            for _ in range(3):
                began = perf_counter()
                rank(signals, pool, model, method)
                times.append((perf_counter() - began) * 1000)
            for profile in ranked:
                assert all(signals.area in profile["practice_areas"] and reason == f"Lists {PRACTICE[signals.area]} practice."
                           for reason in profile["reasons"] if not reason.startswith("Lists related") and reason.endswith(" practice."))
                assert all(any(t.casefold() in reason.casefold() for t in profile["expertise"]) for reason in profile["reasons"] if reason.startswith("Listed expertise"))
            row = {"case": item["id"], "top_3": [profile["id"] for profile in ranked[:3]], "mode": mode,
                   "reports_relevant": any(profile["relevant"] for profile in ranked)}
            results.append(row | (metrics(ranked, item["relevant"]) if item["relevant"] else {}))
        evaluated = [row for row in results if "mrr" in row]
        summary[method] = {key: mean(row[key] for row in evaluated) for key in ("precision_at_3", "recall_at_3", "mrr", "ndcg_at_3")} | {
            "median_warm_ms": median(times), "cases": results}
    output = ROOT / "data/final-qa/phase6/matching-results.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: {metric: value for metric, value in row.items() if metric != "cases"} for key, row in summary.items()}, indent=2))


if __name__ == "__main__":
    run()
