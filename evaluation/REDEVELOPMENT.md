# LegalCase-AI final redevelopment phase 1

## Root causes and corrections

| Earlier behavior | Changed behavior |
| --- | --- |
| First-match money extraction could assign the same currency mention to rent, deposit or a repair amount. The professional overview also included legacy rental analysis outside its domain. | Shared explicit-currency parsing uses amount purpose and normalized currency. The professional overview limits legacy rental comparisons to rental and housing matters. |
| Case documents were compared mainly on identical values. A document classified as a decision could lose its connection to a separate technical report. | The citizen and professional views share complementary document pairings. Available identifiers rule out incompatible records. Comparison passages explain which facts each record can support. |
| Partial readings used generic upload instructions. Warranty denials and evidence requests could be confused with the records they mention. | Checklist instructions explain what to inspect or recover. Separate terms, warranty decisions and technical readings capture the conditions and observations actually present. |
| Case research appended the reported narrative and fixed topics even on narrow questions. A requested section could receive generic background. | Research selects relevant case claims and topics, reports unavailable provisions, and uses the consideration paid when stating a conditional Commission tier. Legal Aid tracks explicit changes to reported diagnostic availability. |
| Professional drafting recognized a limited set of line-start labels. Case Updates omitted qualifying sources. | Drafting accepts supported field labels inline and across lines. Qualifying evidence and newly recorded warranty conditions reach the change history through the existing case scope. |
| Ranking could exclude an exact statutory or judgment passage from the returned results. | For known provisions and decisions, validation can check the registered source and section for the required text. Unavailable or unverified material stays out of the answer. |

## Browser acceptance

- **Fictional warranty:** The invoice and account produced ₹65,000 as purchase consideration and 12 months as a duration, with two dated service visits. The case qualified the damage allegation after a diagnostic PDF was uploaded. The existing professional rationale was preserved and marked for reconsideration, and the previous approved report export was blocked after the change.
- **Warranty terms update:** Chrome captured the warranty requirement changing to available and the update being recorded. The advocate could see the exclusion only after the citizen added the file to the grant. The document comparison connected the exclusion and technical findings. Case research cited the exclusion on line 8 and included a conditional Commission tier. The first automated submission reached the research page before the case selector was ready. The retest selected the loaded case and submitted the question in Chrome.
- **Fictional rental:** The two dates for key return were flagged as conflicting. The move-out date remained a separate event. The regression suite also exercises an older receipt that records an amount on one line and the deposit purpose on another, and a document-only sharing scope.
- **Public judgment:** Chrome uploaded the official Yash Raj Films judgment and displayed the earlier awards separately from the final disposition at page 14, paragraph 20. [Supreme Court PDF](https://api.sci.gov.in/supremecourt/2021/21136/21136_2021_4_1501_52425_Judgement_22-Apr-2024.pdf#page=14)
- **Gemini:** Live preparation returned three validated highlights with explicit fictional confirmation. The unconfirmed request stayed local. The regression suite exercises failure and privacy behavior; no real records were sent.

The raw browser record and six approved PDF/DOCX pairs are under the ignored `data/final-qa/` directory in `redevelopment-browser-results.json` and `redevelopment-exports/`. The browser matrix records 69 passing checks across pages and outputs. Two initial harness checks waited for the case selector or the Resolution form and are retained as failures. The focused reruns passed, including two simultaneous Resolution requests and saving a ₹65,000 refund preference.

| Verification area | Status | Scope |
| --- | --- | --- |
| Evidence extraction, document comparison and updates | Passed in the acceptance cases | The ₹65,000 purchase and the 12-month warranty remained separate. The uploaded warranty exclusion cleared the missing-terms requirement and appeared in case research after sharing. The rental handover conflict remained visible. |
| Covered research and drafting workflows | Passed in the acceptance cases | Verified the source-linked warranty and forum question in the advocate portal, three related Legal Aid turns, and the existing draft approval and download workflow. |
| Generalization and source coverage | Partial | Added categories aid organization. Automatic entity resolution and case-specific legal guidance remain strongest for warranty, consumer, rental and selected contractual matters. Broader registered law, legal applicability over time and independent evaluation of substantive answers remain open. |
| Question and answer coverage | Partial | The shared intent selector is bounded. Local follow-up improvements are concentrated on English warranty questions. A single composite choice can record both a diagnostic report and photographs. General multi-select clarification, arbitrary chat-to-draft generation and full multilingual equivalence remain unverified. |

## Research measurements

The 127-passage index ran with MiniLM and exact NumPy. On 14 labelled queries, nDCG@5 was 0.932 for BM25, 0.942 for equal-weight fusion, and 0.968 for both MiniLM and weighted fusion. The application uses a 2:1 semantic-to-keyword fusion weight. That experiment does not establish general superiority. Direct conflict classification matched the three positive and seven other synthetic comparison labels. Incremental verification matched full recomputation on all three update scenarios. Exact numeric extraction matched eight of eight labelled passages, compared with four for the earlier prefix-only parser. Intent selection exactly matched four of five requests. These counts measure routing and extraction and leave independent legal-quality evaluation open. [Raw results and methods](RESULTS.md)

## Automated checks

All 88 backend tests passed on the final rerun with the official judgment, registered precedents and historical Act assertions enabled. ESLint, TypeScript and the Vite production build passed. The build retained the existing bundle-size advisory. The local backend result is saved at `data/final-qa/redevelopment-pytest.xml`.

## Scope and startup

Run `start.cmd` from the project root. The Windows startup uses ports 5173 and 8000. Browser QA uses a separate synthetic database and an isolated local browser. The existing SQLite schema, professional reviews, authorization, and Gemini sharing restrictions remain in effect.

Supported statutory research remains limited to the registered collection. Questions about local civil procedure, precedent treatment, unindexed provisions, ambiguous multi-transaction matters and wider language coverage can require further verification. No additional provider or model is needed. [Consumer Protection Act](https://www.indiacode.nic.in/indiacode/handle/123456789/15256) · [Consumer Commission jurisdiction rules](https://consumeraffairs.gov.in/public/upload/files/232278_1732705029.pdf#page=2) · [Maharashtra Rent Control Act](https://www.indiacode.nic.in/bitstream/123456789/15817/1/the_maharashtra_rent_control_act_1999.pdf)

## Main implementation files

- [Monetary normalization](../backend/app/intelligence/numbers.py), [case fact extraction](../backend/app/intelligence/investigation/extract.py), [document readings](../backend/app/documents/reading.py), and [readiness and document comparison](../backend/app/intelligence/readiness.py).
- [Intent selection](../backend/app/intelligence/legal_intent.py), [Legal Aid](../backend/app/intelligence/legal_aid.py), [advocate research](../backend/app/legal/advocate_research.py), [retrieval](../backend/app/legal/retrieval.py), and [professional legal assessment](../backend/app/workbench/inquiry_research.py).
- [Studio drafting instructions](../backend/app/drafting/advocate_studio.py), [Case Updates](../backend/app/intelligence/case_diff.py), and [professional evidence projections](../backend/app/workbench/inquiry.py).
- [Regression tests](../backend/tests/test_redevelopment.py), [synthetic fixtures](fixtures.py), [additional labels](redevelopment-labels.json), and [evaluation runner](run.py).

## Comprehensive rerun

The [latest QA report](../FINAL_QA_REPORT.md) records the 104-test backend rerun, subsequent focused regressions, registered-source retrieval, graph and export checks, and qualitative holdout results for both the original implementation and the subsequent repairs.
