# LegalCase-AI research evaluation

Corpus contained 138 validated passages. Index mode was `hybrid_numpy`.

## Retrieval

| Method | Queries | P@5 | R@5 | MRR@5 | nDCG@5 | Median ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | 14 | 0.229 | 1.000 | 0.917 | 0.932 | 2.71 |
| MiniLM | 14 | 0.229 | 1.000 | 0.964 | 0.968 | 29.26 |
| RRF | 14 | 0.229 | 1.000 | 0.929 | 0.942 | 31.47 |
| Weighted RRF | 14 | 0.229 | 1.000 | 0.964 | 0.968 | 31.45 |

Hybrid was below BM25 on nDCG@5 for 0 labelled queries.

## Contradiction detection

Direct-conflict precision 1.000, recall 1.000, F1 1.000.

| Expected / observed | compatible_or_unresolved | direct_conflict | unresolved_discrepancy | unsupported_allegation |
| --- | ---: | ---: | ---: | ---: |
| compatible_or_unresolved | 5 | 0 | 0 | 0 |
| direct_conflict | 0 | 3 | 0 | 0 |
| unresolved_discrepancy | 0 | 0 | 1 | 0 |
| unsupported_allegation | 0 | 0 | 0 | 1 |

## Question ranking

| Method | Important gaps in top two | Irrelevant | Repeated | Mean questions to first priority |
| --- | ---: | ---: | ---: | ---: |
| fixed | 3/7 | 0 | 0 | 2.25 |
| relevance | 4/7 | 0 | 0 | 2.00 |
| multifactor | 7/7 | 0 | 0 | 1.00 |

## Incremental evidence verification

| Update | Claims | Affected | Reprocessed | Reused | Full ms | Incremental ms | Same as full |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Unrelated document | 4 | 0 | 0 | 4 | 4.08 | 0.91 | True |
| Handover conflict | 7 | 5 | 5 | 2 | 6.82 | 3.95 | True |
| New technical comparator | 6 | 4 | 4 | 2 | 4.53 | 3.85 | True |

No provider calls were made. Provider token usage is unavailable.

## Numeric facts and request coverage

Exact monetary-set matches across 8 labelled passages were 8 for the typed parser and 4 for the previous currency-prefix pattern.
The intent selector matched all labelled request components without additional components in 5/5 prompts. This measures routing rather than factual or legal quality of the resulting answer.

## Method and limitations

The labelled dataset uses public law and fictional cases. Relevance is binary at the source-and-section level, with duplicates removed before scoring. Unavailable targets are recorded separately in the raw results. Latency covers ranking on a warm index and excludes loading, source ingestion and operating-system startup.

Question ranking uses manually assigned scenario inputs and excludes answered questions for all baselines. It measures ordering under controlled conditions, without interviewing people. The comparison labels reflect the supplied fictional context. Incremental timings are medians across three local runs and exclude downstream projections. These small experiments cannot establish general legal accuracy, population-level benefit, or research novelty.
