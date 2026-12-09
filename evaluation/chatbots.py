import argparse
import importlib.util
import json
import statistics
import sys
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace

from backend.app.config import load_settings
from backend.app.intelligence import legal_aid
from backend.app.legal import advocate_research
from backend.app.legal.retrieval import PublicRetrieval
from backend.app.legal.sources import checked_passage


def baseline(path, package):
    name = package + ".phase3_baseline"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module.respond


def evaluate(groups, retrieval, settings, citizen, advocate):
    no_provider = SimpleNamespace(available=False)
    service = SimpleNamespace(retrieval=retrieval, settings=settings)
    stats, rows = [], []
    for group in groups:
        history = []
        for turn in group["turns"]:
            question = turn["question"]
            start = perf_counter()
            if group["role"] == "citizen":
                history.append({"question": question, "response": {}, "fictional": False})
                answer = citizen(retrieval, no_provider, settings, history, "auto")
                history[-1]["response"] = answer
                text = answer["text"]
            else:
                answer = advocate(question, turn.get("mode", "general"), history, None, service)
                history.append(answer | {"question": question})
                text = "\n\n".join(section["heading"] + "\n" + section["text"] for section in answer["sections"])
            elapsed = round((perf_counter() - start) * 1000, 2)
            stats.append(elapsed)
            checks = {part: part.casefold() in text.casefold() for part in turn.get("contains", [])}
            checks.update({"exclude " + part: part.casefold() not in text.casefold() for part in turn.get("excludes", [])})
            if turn.get("language"):
                checks["language"] = answer.get("language") == turn["language"]
            cited = []
            for source in answer["sources"]:
                passage = retrieval.passage(source.get("passage_id") or source["id"])
                cited.append(bool(passage and checked_passage(passage) and source["excerpt"] in " ".join(passage.text.split())))
            rows.append({"group": group["name"], "question": question, "checks": checks, "latency_ms": elapsed,
                         "verified_excerpts": cited, "answer": text})
    return {"turns": len(rows), "checks_met": sum(sum(row["checks"].values()) for row in rows),
            "checks_total": sum(len(row["checks"]) for row in rows),
            "median_ms": round(statistics.median(stats), 2), "excerpts_verified": sum(sum(row["verified_excerpts"]) for row in rows),
            "excerpts_total": sum(len(row["verified_excerpts"]) for row in rows), "rows": rows}


def main():
    parser = argparse.ArgumentParser(description="Evaluate actual locally generated answers on labelled fictional turns.")
    parser.add_argument("--output", type=Path, default=Path("data/final-qa/ai-phase4/chatbot-evaluation.json"))
    parser.add_argument("--baseline", type=Path, help="Optional folder containing the two pre-change service copies")
    args = parser.parse_args()
    settings = load_settings()
    retrieval = PublicRetrieval(settings.legal_corpus_path, settings.embedding_model_path)
    labels = json.loads(Path(__file__).with_name("chatbot-labels.json").read_text(encoding="utf-8-sig"))
    data = {"corpus_sha256": sha256((settings.legal_corpus_path / "corpus.json").read_bytes()).hexdigest(),
            "current": evaluate(labels, retrieval, settings, legal_aid.respond, advocate_research.respond)}
    if args.baseline:
        data["phase3_services_current_corpus"] = evaluate(labels, retrieval, settings,
            baseline(args.baseline / "legal_aid_baseline.py", "backend.app.intelligence"),
            baseline(args.baseline / "advocate_research_baseline.py", "backend.app.legal"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for name, result in data.items():
        if isinstance(result, dict):
            print(name, {key: value for key, value in result.items() if key != "rows"})


if __name__ == "__main__":
    main()
