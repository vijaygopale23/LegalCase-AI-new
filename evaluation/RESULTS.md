# LegalCase-AI research evaluation

Corpus contained 127 validated passages. Index mode was `hybrid_numpy`.

## Retrieval

| Method | Queries | P@5 | R@5 | MRR@5 | nDCG@5 | Median ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | 14 | 0.229 | 1.000 | 0.917 | 0.932 | 0.73 |
| MiniLM | 14 | 0.229 | 1.000 | 0.964 | 0.968 | 6.97 |
| RRF | 14 | 0.229 | 1.000 | 0.929 | 0.942 | 7.71 |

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
| Unrelated document | 4 | 0 | 0 | 4 | 0.63 | 0.28 | True |
| Handover conflict | 7 | 5 | 5 | 2 | 0.89 | 0.63 | True |
| New technical comparator | 6 | 4 | 4 | 2 | 1.05 | 0.74 | True |

No provider calls were made. Provider token usage is unavailable.

## Method and limitations

The labelled dataset uses public law and fictional cases. Relevance is binary at the source-and-section level, with duplicates removed before scoring. Unavailable targets are recorded separately in the raw results. Latency covers ranking on a warm index and excludes loading, source ingestion and operating-system startup.

Question ranking uses manually assigned scenario inputs and excludes answered questions for all baselines. It measures ordering under controlled conditions, without interviewing people. The comparison labels reflect the supplied fictional context. Incremental timings are medians across three local runs and exclude downstream projections. These small experiments cannot establish general legal accuracy, population-level benefit, or research novelty.
