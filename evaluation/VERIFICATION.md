# LegalCase-AI final verification

Run on Windows on 7 December 2026 with synthetic accounts, an isolated SQLite database, the local public corpus and Chrome. The existing workspace and user database were preserved.

## Startup and architecture

Run `start.cmd` from the project root. Open http://127.0.0.1:5173. The script checks the FastAPI service on port 8000 before starting Vite. Both portals use the same local evidence engine through viewer-scoped projections. SQLite and file storage retain case and review history outside the frontend. Account settings use additive schema 13. Public research reads the separate validated corpus. It uses BM25 and MiniLM with reciprocal rank fusion when embeddings are available. This workstation used the exact NumPy search fallback. NetworkX and React Flow provide the evidence graph. The exports use ReportLab and python-docx or the OOXML fallback.

## Citizen portal

| Area | Status | Evidence |
| --- | --- | --- |
| Public navigation, registration and login | PASS | Chrome showed both portal entries and public navigation. Synthetic accounts signed in to their own portals. The backend suite exercised role boundaries. |
| Settings | PASS | The saved location remained visible after reloading. Integration tests exercised password and email changes, session revocation, private photos and advocate reverification. |
| Overview, Preparation and Documents | PASS | Chrome opened the case summary, adaptive clarification, checklist and Readiness Passport for warranty and rental matters. Submitted mixed PDF, DOCX and TXT files through the new-case file control. |
| Evidence and Resolution | PASS | Checked purchase support, two service dates, the qualified damage allegation, the rental date conflict, and separate move-out and handover. Two simultaneous cold-start Resolution requests returned HTTP 200 after moving index loading outside the writer lock. The ₹65,000 refund preference and a reconsideration step persisted. |
| Case Updates | PASS | The diagnostic upload appeared among the changes and blocked the old citizen report export. The same record needed explicit selection before it influenced the advocate's investigation. |
| Legal Aid | PASS | Three warranty turns generated persistent, local, source-backed guidance. Chrome opened the conversion review with the extracted facts. The backend suite exercises confirmed case creation and retry behavior. |
| Drafts and report | PASS | Generated and approved the formal warranty complaint, Commission specimen, rental refund request and case preparation report. Saved an edited warranty complaint with a source-linked chronology. Downloaded PDF and DOCX for each. Evidence changes held the old report download for review. |

## Advocate portal

| Area | Status | Evidence |
| --- | --- | --- |
| Manual verification and Client Requests | PASS | A separate synthetic administrator verified the advocate. The case endpoint was unavailable before acceptance. The advocate accepted the request in Chrome. |
| Overview and Documents | PASS | The advocate saw the selected warranty documents and uploaded a separate public judgment. The judgment workspace displayed original record references. |
| Evidence Analysis and Mind Map | PASS | Checked claim verification, the argument–evidence matrix, discrepancies, chronology, gaps and stress-test sections. Chrome rendered the graph. The legacy timeline link redirected to Evidence Analysis. |
| Investigation and Legal Research | PASS | Case research responded with diagnostic evidence and consumer-law sources. The judgment workspace separated positions, prior proceedings and the operative result. Broader precedent discovery and subsequent treatment remain outside the indexed coverage. |
| Review Lock and Case Updates | PASS | The prior damage review kept its rationale and required reconsideration when the newly shared diagnostic passage changed its basis. |
| Reports & Drafts | PASS | The Studio generated, approved and exported the investigation report and a rental demand notice. The report included the argument–evidence matrix, original locations, registered sources and private review rationale. A stale approved report returned a conflict on ordinary export after the diagnostic upload changed its content. |

## Acceptance cases

**A · Fictional laptop warranty.** The purchase record supported ₹65,000 and a stated 12-month warranty. The onset was estimated from the reported 18-day interval. The file set recorded service visits on 2 and 12 October, a request for help on 20 October, the recorded warranty decision on 21 October and a request for supporting evidence on 23 October. The earlier observation of no visible external impact and the company's suspicion remained an unresolved discrepancy. The fourth record attributed the malfunction to a faulty charging controller and recorded no damage within its examination scope. It qualified the earlier allegation. Warranty terms and the written remedy decision remained open. The two roles exchanged a case message and an evidence request. The citizen attached and explicitly authorized the new document.

**B · Fictional Pune rental deposit.** The agreement and receipt referenced ₹30,000. The evidence engine identified the disagreement between 30 June and 10 July about key return, and recorded the 26 June move-out separately. The receipt and refundable clause cleared their evidence gaps. Handover and itemized deductions remained open. The advocate's scoped graph contained 85 nodes. Revocation removed access to the shared investigation, documents and conversation, while the independent judgment case stayed editable.

**C · Public Supreme Court judgment.** The advocate uploaded the official PDF for *Yash Raj Films Pvt. Ltd. v. Afreen Fatima Zaidi & Anr.*, 2024 INSC 328. The app linked the recorded appellate outcome to page 14, paragraph 20, and displayed earlier proceedings and monetary figures separately. [Supreme Court judgment](https://api.sci.gov.in/supremecourt/2021/21136/21136_2021_4_1501_52425_Judgement_22-Apr-2024.pdf#page=14)

## AI, research and legal source coverage

- Live Gemini preparation used the explicitly confirmed fictional warranty account and returned three validated, source-linked highlights. The same call without fictional confirmation stayed in local mode. The benchmark itself made zero provider calls.
- On 14 labelled public-law queries, nDCG@5 was 0.932 for BM25, 0.968 for MiniLM and 0.942 for fused search. The multifactor question ranker put seven of seven labelled priorities in the top two across four controlled scenarios. Incremental verification matched full recomputation on three updates. These experiments used synthetic inputs and a small corpus. [Detailed results](RESULTS.md)
- The verified collection includes selected national consumer provisions and procedural guidance, Maharashtra rental materials and selected judgments. It cannot establish that a local registry will accept a specimen or that a judgment retains its precedential status. [Consumer Protection Act and rules](https://consumeraffairs.gov.in/pages/consumer-protection-acts) · [Maharashtra Rent Control Act](https://lj.maharashtra.gov.in/en/document/the-maharashtra-rent-control-act-1999-text-as-on-7th-march-2025-2/) · [e-Jagriti filing guidance](https://e-jagriti.gov.in/help-docs)

## Artifacts and remaining verification

Final redevelopment Phase 4 uses 135 validated passages, including eight BNSS passages from official NCRB text. The repeated 14-query retrieval benchmark used `hybrid_numpy`. All 99 backend tests, ten grouped Chrome chatbot checks and 14 Chrome regression groups in each portal passed. See [Phase 4 chatbot verification](AI-CHATBOTS.md) for the corpus hash, baseline comparison, graphs and export checks.

- Reproducible inputs and labels are in [fixtures.py](fixtures.py) and [labels.json](labels.json). [run.py](run.py) generates [raw metrics](results.json), [retrieval results by query](retrieval.csv) and the [retrieval chart](retrieval.svg).
- Local Chrome results and the QA harness are in `data/final-qa/browser-results.json` and `data/final-qa/browser.cjs`. The mind-map capture is `data/final-qa/warranty-mind-map.png`. The fictional inputs are in `data/final-qa/fixtures/` and the six PDF/DOCX pairs are in `data/final-qa/exports/`. Export verification covered the rendered PDFs and the editable DOCX XML packages. These directories are Git-ignored.
- The complete backend run passed 85 tests. Post-walkthrough reruns passed 20 preparation, investigation, studio and account tests, 16 investigation, readability, drafting and resolution tests, 26 Resolution, authentication and intelligence tests, and six final drafting tests. ESLint, TypeScript and the Vite production build passed. The build reports its existing chunk-size advisory.
- The retained Chrome log records 72 passing checks and one failed first attempt at cold Resolution. The corrected cold-start requests and remedy workflow passed the later retest in the same log.
- Full manual coverage of every control, independent human relevance judgments, accessibility auditing across the whole site and production deployment are **NOT TESTED**. Native Word visual rendering is **BLOCKED** by the local renderer. Installation of an alternate renderer was outside the verification performed.

See [Citizen Portal verification](CITIZEN-PORTAL.md) for the final redevelopment Phase 2 browser, migration, accessibility, and export results.

See [Advocate Portal verification](ADVOCATE-PORTAL.md) for the final redevelopment Phase 3 workspaces, radial graph, scoped review, browser captures, and export results.

Final redevelopment Phase 5 exercised 41 template types, passed all 102 backend tests and passed five grouped drafting flows in Chrome. The reruns passed 14 citizen, 14 advocate and ten chatbot groups. The retrieval benchmark used 135 validated passages, the exact NumPy fallback and the same corpus SHA-256 listed in the drafting verification. Representative PDFs were visually inspected and DOCX packages were validated structurally. Native Word rendering remains open. [Drafting Studio verification](DRAFTING-STUDIO.md) · [Template audit](TEMPLATE-AUDIT.md)

Final redevelopment Phase 6 adds an isolated academic discovery roster and a dedicated permission-aware Messages workspace. All 104 backend tests passed. Chrome passed six Phase 6 workflow groups, five drafting regression groups, 14 citizen scenarios, 14 advocate scenarios and 10 chatbot scenarios. The public retrieval rerun used 135 validated passages and the exact NumPy fallback, with corpus SHA-256 `b8b5e34fe043e8d48be0a373d998325b0f0039b9b7d6c484da45c1d9e982d63c`. The matching benchmark uses a separate fictional roster and measures local case relevance. [Advocate matching](ADVOCATE-MATCHING.md) · [Collaboration](COLLABORATION.md)

## Comprehensive redevelopment verification

See the [current test matrix and readiness decision](../FINAL_QA_REPORT.md) for the rerun on the 138-passage public corpus, the browser and export evidence, and the limits of the small labelled benchmarks.

The corpus SHA-256 was `b535f12c1e09bceb4568675381affe67f6f87c7a67efb63cfe2f494c1cad1b76`. The local NumPy index served the final retrieval benchmark. The portal accessibility pass covered 58 initial views, and the browser regression inventory records 52 workflow groups. The [holdout review and retest](../FINAL_QA_REPORT.md#holdout-review-and-retest) records the remaining semantic failures.

## UI redevelopment verification

The redesigned frontend was exercised against an isolated fictional database, including all 52 established browser groups, PDF and DOCX downloads, graph PNG export and saved PDF preview. The retrieval rerun used the same 138-passage corpus and exact NumPy fallback. The [UI report](../UI_REDESIGN_REPORT.md) includes the responsive screenshot comparisons, measurement conditions and remaining review limits.
