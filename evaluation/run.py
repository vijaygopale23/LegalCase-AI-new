import csv
import json
import re
from collections import Counter
from math import log2
from pathlib import Path
from statistics import mean, median
from time import perf_counter
from types import SimpleNamespace

from backend.app.config import load_settings
from backend.app.intelligence.investigation.extract import Origin
from backend.app.intelligence.investigation.presentation import discrepancies
from backend.app.intelligence.legal_intent import intents
from backend.app.intelligence.numbers import monetary_facts, normalize_money
from backend.app.intelligence.schemas import Question
from backend.app.legal.retrieval import PublicIndex
from backend.app.workbench.inquiry import verification
from backend.app.workbench.priority import rank
from backend.app.workbench.types import Source

HERE = Path(__file__).resolve().parent


def stopped(wrapped, *args):
    start = perf_counter()
    value = wrapped(*args)
    return value, (perf_counter() - start) * 1000


def retrieve(index, dataset):
    available = list(range(len(index.passages)))
    groups = {f"{item.source_key}:{item.section}" for item in index.passages}
    rows = []
    for item in dataset:
        query, expected = item["query"], set(item["relevant"]) & groups
        lexical, keyword_ms = stopped(index.lexical, query, available)
        semantic, semantic_ms = stopped(index.semantic, query, available)
        combined, fuse_ms = stopped(index.fuse, lexical, semantic)
        weighted, weighted_ms = stopped(lambda: index.fuse(lexical, semantic, semantic_weight=2.0))
        variants = [("BM25", lexical, keyword_ms)]
        if index.encoder is not None and index.vectors is not None:
            variants += [("MiniLM", semantic, semantic_ms), ("RRF", combined, keyword_ms + semantic_ms + fuse_ms),
                         ("Weighted RRF", weighted, keyword_ms + semantic_ms + weighted_ms)]
        for method, order, time_ms in variants:
            matches = list(dict.fromkeys(f"{index.passages[i].source_key}:{index.passages[i].section}" for i in order))[:5]
            scores = [int(group in expected) for group in matches]
            dcg = sum(score / log2(i + 2) for i, score in enumerate(scores))
            ideal = sum(1 / log2(i + 2) for i in range(min(5, len(expected))))
            rows.append({"query": query, "method": method, "expected": sorted(expected), "ranked": matches,
                         "missing_labels": sorted(set(item["relevant"]) - expected),
                         "precision": sum(scores) / 5 if expected else None,
                         "recall": sum(scores) / len(expected) if expected else None,
                         "rr": next((1 / (i + 1) for i, score in enumerate(scores) if score), 0) if expected else None,
                         "ndcg": dcg / ideal if ideal else None, "ms": round(time_ms, 3)})
    return rows


def synthetic_origins(domain, texts, reference=""):
    entity = {"rental": "deposit", "warranty": "product:laptop", "contract": "case"}[domain]
    subject = {"rental": "rental deposit", "warranty": "laptop", "contract": "recorded contract"}[domain]
    origin = {"rental": "deposit", "warranty": "job", "contract": "professional-contract"}[domain]
    return [Origin(Source(id=f"doc-{index}", kind="document", document_id=f"doc-{index}", title=f"Synthetic record {index + 1}",
                          quote=text, locator="Line 1"), entity, subject, f"Author {index + 1}", origin, reference=reference)
            for index, text in enumerate(texts)]


def classify(items):
    differences = discrepancies(items)
    if any(item.kind == "direct_conflict" for item in differences):
        return "direct_conflict"
    if any(item.kind == "unresolved_discrepancy" for item in differences):
        return "unresolved_discrepancy"
    if any(item.claim.atom.attribute == "damage" and item.status == "unverified" for item in items):
        return "unsupported_allegation"
    return "compatible_or_unresolved"


def compare_rows(settings, dataset):
    results = []
    for row in dataset:
        origins = synthetic_origins(row["domain"], row["texts"], row.get("reference", ""))
        items, _, _, _, _ = verification(origins, None, settings, row["domain"])
        results.append({"scenario": row["name"], "expected": row["expected"], "actual": classify(items),
                        "claims": len(items), "differences": [item.title for item in discrepancies(items)]})
    return results


def rank_questions(items):
    rows = []
    for item in items:
        eligible = [key for key in item["pool"] if key not in item["answered"]]
        questions = [Question(key=key, text=key) for key in eligible]
        args = (questions, item["gaps"], set(item["conflicts"]))
        for name, order in (
            ("fixed", eligible),
            ("relevance", [question.key for question in rank(*args, weights=(1.0, 0, 0, 0))]),
            ("multifactor", [question.key for question in rank(*args, urgency=item["urgency"])]),
        ):
            selected = order[:2]
            important = set(item["important"])
            rows.append({"scenario": item["name"], "method": name, "top_2": selected,
                         "important_covered": len(set(selected) & important), "important": len(important),
                         "irrelevant": len(set(selected) & set(item["irrelevant"])),
                         "repeated": len(set(selected) & set(item["answered"])),
                         "questions_to_first_priority": next((i for i, key in enumerate(order, 1) if key in important), None)})
    return rows


def increments(settings):
    rental = synthetic_origins("rental", ["The keys were returned on 15 March 2026.", "The tenant paid an INR 24,000 security deposit."])
    warranty = synthetic_origins("warranty", ["The manufacturer suspected possible physical damage.",
                         "The laptop was purchased for INR 72,000.", "No visible external impact damage was recorded."])
    scenarios = [
        ("Unrelated document", rental, Origin(Source(id="irrelevant", kind="document", title="Delivery note",
                 quote="This package contains unrelated printer paper."), "deposit", "rental deposit", "Author")),
        ("Handover conflict", rental, synthetic_origins("rental", ["", "", "The keys were returned on 21 March 2026."])[2]),
        ("New technical comparator", warranty, Origin(Source(id="diagnostic", kind="document", document_id="diagnostic", title="Diagnostic report",
                 quote="No internal or external physical damage was detected. The charging malfunction was attributed to a faulty charging controller."),
                 "product:laptop", "laptop", "Technician", "diagnosis")),
    ]
    results = []
    for name, initial, update in scenarios:
        _, scans, findings, _, _ = verification(initial, None, settings, "eval")
        saved = SimpleNamespace(scope="eval", scans=scans, findings=findings)
        truth_scan = []
        cache_scan = []
        for _ in range(3):
            _, _, truth, full, _ = verification([*initial, update], None, settings, "eval")
            _, _, cache, incremental, _ = verification([*initial, update], saved, settings, "eval")
            truth_scan.append(full["verification_ms"])
            cache_scan.append(incremental["verification_ms"])
        expected = {key for key, value in truth.items() if key not in findings or findings[key] != value}
        updated = {key for key, value in cache.items() if key not in findings or findings[key] != value}
        results.append({"scenario": name, **incremental, "full_ms_median": median(truth_scan),
                        "incremental_ms_median": median(cache_scan), "full_reprocessed": full["reprocessed"],
                        "equal_to_full": truth == cache, "missed_affected": len(expected - updated),
                        "qualified_damage": any(row["qualifying"] for row in cache.values())})
    return results


def summary(data):
    out = ["# LegalCase-AI research evaluation", "",
           f"Corpus contained {data['passages']} validated passages. Index mode was `{data['mode']}`.", "",
           "## Retrieval", "", "| Method | Queries | P@5 | R@5 | MRR@5 | nDCG@5 | Median ms |",
           "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for method in sorted({row["method"] for row in data["retrieval"]}):
        cohort = [row for row in data["retrieval"] if row["method"] == method and row["precision"] is not None]
        if cohort:
            values = [mean(row[key] for row in cohort) for key in ("precision", "recall", "rr", "ndcg")]
            out.append(f"| {method} | {len(cohort)} | " + " | ".join(f"{value:.3f}" for value in values)
                       + f" | {median(row['ms'] for row in cohort):.2f} |")
    by_query = {row["query"]: row for row in data["retrieval"] if row["method"] == "BM25"}
    worse = [row["query"] for row in data["retrieval"] if row["method"] == "Weighted RRF" and row["ndcg"] is not None and
             row["ndcg"] < by_query[row["query"]]["ndcg"]]
    out += ["", f"Hybrid was below BM25 on nDCG@5 for {len(worse)} labelled queries."] + [f"- {query}" for query in worse]
    records = data["comparisons"]
    confusion = Counter((row["expected"], row["actual"]) for row in records)
    categories = sorted({label for item in confusion for label in item})
    direct = "direct_conflict"
    tp = confusion[direct, direct]
    fp = sum(count for (expected, predicted), count in confusion.items() if predicted == direct and expected != direct)
    fn = sum(count for (expected, predicted), count in confusion.items() if expected == direct and predicted != direct)
    p = tp / (tp + fp) if tp + fp else 0
    r = tp / (tp + fn) if tp + fn else 0
    f = 2*p*r/(p+r) if p+r else 0
    out += ["", "## Contradiction detection", "",
            f"Direct-conflict precision {p:.3f}, recall {r:.3f}, F1 {f:.3f}.",
            "", "| Expected / observed | " + " | ".join(categories) + " |", "| --- | " + " | ".join("---:" for _ in categories) + " |"]
    out += ["| " + expected + " | " + " | ".join(str(confusion[expected, actual]) for actual in categories) + " |" for expected in categories]
    out += ["", "## Question ranking", "", "| Method | Important gaps in top two | Irrelevant | Repeated | Mean questions to first priority |",
            "| --- | ---: | ---: | ---: | ---: |"]
    for name in ("fixed", "relevance", "multifactor"):
        rows = [row for row in data["questions"] if row["method"] == name]
        out.append(f"| {name} | {sum(row['important_covered'] for row in rows)}/{sum(row['important'] for row in rows)} | "
                   f"{sum(row['irrelevant'] for row in rows)} | {sum(row['repeated'] for row in rows)} | "
                   f"{mean(row['questions_to_first_priority'] for row in rows if row['questions_to_first_priority']):.2f} |")
    out += ["", "## Incremental evidence verification", "",
            "| Update | Claims | Affected | Reprocessed | Reused | Full ms | Incremental ms | Same as full |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |"]
    for row in data["incremental"]:
        out.append(f"| {row['scenario']} | {row['after']} | {row['affected']} | {row['reprocessed']} | {row['reused']} | "
                   f"{row['full_ms_median']:.2f} | {row['incremental_ms_median']:.2f} | {row['equal_to_full']} |")
    out += ["", "No provider calls were made. Provider token usage is unavailable.",
            "", "## Numeric facts and request coverage", "",
            f"Exact monetary-set matches across {len(data['numeric_facts'])} labelled passages were "
            f"{sum(row['expected'] == row['typed'] for row in data['numeric_facts'])} for the typed parser and "
            f"{sum(row['expected'] == row['baseline'] for row in data['numeric_facts'])} for the previous currency-prefix pattern.",
            f"The intent selector matched all labelled request components without additional components in "
            f"{sum(row['expected'] == row['observed'] for row in data['intent'])}/{len(data['intent'])} prompts. "
            "This measures routing rather than factual or legal quality of the resulting answer.",
            "", "## Method and limitations", "",
            "The labelled dataset uses public law and fictional cases. Relevance is binary at the source-and-section level, with duplicates removed before scoring. Unavailable targets are recorded separately in the raw results. Latency covers ranking on a warm index and excludes loading, source ingestion and operating-system startup.",
            "",
            "Question ranking uses manually assigned scenario inputs and excludes answered questions for all baselines. It measures ordering under controlled conditions, without interviewing people. The comparison labels reflect the supplied fictional context. Incremental timings are medians across three local runs and exclude downstream projections. These small experiments cannot establish general legal accuracy, population-level benefit, or research novelty."]
    return "\n".join(out) + "\n"


def retrieval_chart(rows):
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 780 345" role="img" aria-labelledby="title description">',
             '<title id="title">LegalCase-AI retrieval comparison</title>',
             '<desc id="description">Mean reciprocal rank and normalized discounted cumulative gain at five, '
             'shown on a zero-to-one scale for the available retrieval methods.</desc>',
             '<rect width="780" height="345" fill="white"/>',
             '<g font-family="system-ui,sans-serif" fill="#142c43">',
             '<text x="30" y="35" font-size="22" font-weight="650">Public legal retrieval at rank 5</text>',
             '<text x="30" y="61" font-size="14">Mean scores across labelled queries</text>']
    for i in range(6):
        x = 155 + i * 108
        parts += [f'<line x1="{x}" y1="83" x2="{x}" y2="290" stroke="#dae2ea"/>',
                  f'<text x="{x}" y="307" text-anchor="middle" font-size="12">{i / 5:.1f}</text>']
    metrics = (("rr", "MRR", "#326999"), ("ndcg", "nDCG", "#2f8273"))
    for index, name in enumerate(dict.fromkeys(item["method"] for item in rows)):
        values = [item for item in rows if item["method"] == name and item["rr"] is not None]
        y = 95 + index * 50
        parts.append(f'<text x="30" y="{y + 19}" font-size="14">{name}</text>')
        for offset, (key, _, color) in enumerate(metrics):
            score = mean(item[key] for item in values)
            top = y + 17 * offset
            width = score * 540
            parts += [f'<rect x="155" y="{top}" width="{width:.2f}" height="14" fill="{color}"/>',
                      f'<text x="{161 + width:.2f}" y="{top + 11}" font-size="11">{score:.3f}</text>']
    for index, (_, label, color) in enumerate(metrics):
        x = 225 + index * 125
        parts += [f'<rect x="{x}" y="324" width="12" height="12" fill="{color}"/>',
                  f'<text x="{x + 18}" y="334" font-size="12">{label}@5</text>']
    return "\n".join([*parts, "</g>", "</svg>", ""])


def main():
    settings = load_settings()
    raw = (settings.legal_corpus_path / "corpus.json").read_bytes()
    labels = json.loads((HERE / "labels.json").read_text(encoding="utf-8"))
    phase = json.loads((HERE / "redevelopment-labels.json").read_text(encoding="utf-8"))
    old_pattern = re.compile(r"(?:₹|Rs\.?\s*|INR\s*)\s*\d[\d,]*(?:\.\d{1,2})?", re.I)
    index = PublicIndex(settings.embedding_model_path, raw)
    data = {"corpus_sha256": index.version, "mode": index.mode, "passages": len(index.passages),
            "retrieval": retrieve(index, labels["retrieval"]), "comparisons": compare_rows(settings, labels["comparisons"]),
            "questions": rank_questions(labels["questions"]), "incremental": increments(settings),
            "numeric_facts": [{"text": row["text"], "expected": row["amounts"],
                "typed": [amount for _, amount, _ in monetary_facts(row["text"])],
                "baseline": [normalize_money(match[0].rstrip(",")) for match in old_pattern.finditer(row["text"])]}
                for row in phase["numeric_facts"]],
            "intent": [{"text": row["text"], "expected": sorted(row["expected"]), "observed": sorted(intents(row["text"]))}
                for row in phase["intent"]]}
    (HERE / "results.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (HERE / "RESULTS.md").write_text(summary(data), encoding="utf-8")
    (HERE / "retrieval.svg").write_text(retrieval_chart(data["retrieval"]), encoding="utf-8")
    with (HERE / "retrieval.csv").open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=list(data["retrieval"][0]))
        writer.writeheader()
        writer.writerows(data["retrieval"])
    print(summary(data))


if __name__ == "__main__":
    main()
