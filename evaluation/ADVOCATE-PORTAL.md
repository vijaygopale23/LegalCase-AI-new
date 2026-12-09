# LegalCase-AI advocate portal verification

## What changed

| Before | Phase 3 implementation |
| --- | --- |
| The dashboard showed long lists with similar visual weight. | A compact work queue links to current discrepancies, affected reviews and drafts, and pending requests. Case load and recent records are separate. |
| The same account and broad status appeared across multiple sections. | The seven tabs separate the executive assessment, source material, factual verification, relationships, application of law, drafting, and activity. Overview has a separate original account and a judicial variant. |
| Documents were one long library and analysis column. | Search and type filters sit beside the original preview and structured analysis. The comparison view places actual quotes side by side. |
| The warranty Argument–Evidence Matrix repeated the same legal question across individual claims. | The browser fixture produced three material issue rows. Individual propositions remain available from each row. The purchase price is kept out of the defect issue. |
| The mind map displayed a tall tree and primarily drew the grouping edges. | A radial canvas draws typed relationships between currently visible findings. Progressive expansion and relationship focus expose connected sources without opening the entire graph. |
| Conversations occupied the Case Updates landing view. | Intelligence activity opens first. Messages uses the authorized invitation threads. A narrowed scope clears history derived from previously available records. |
| Investigation reports repeated each claim and issue. | The report prioritizes material and adverse evidence and groups propositions by issue. Advocates can omit optional sections before generation. Approval and stale checks use the same selected sections. |

The portal shell shares Phase 2 tokens, surfaces, status labels, menus, and keyboard controls. Citizen dashboard cards use content-driven height and tighter headings. Citizen intake continues saving text in memory for the signed-in session.

## Graph and data integrity

NetworkX builds a viewer-scoped multigraph from the existing investigation, with stable claim and source identifiers. Edges preserve provenance and distinguish support, qualification, and contradiction. React Flow places branches around the case, assigns handles according to direction, and expands a subset of findings with collision checks. Relationship focus uses a separate radial view of the selected node and up to eight connected findings. The structured list and detail panel expose sources and review controls.

The export button rereads the authorized graph and compares its current revision and contents before producing a local PNG. Withheld files remain outside the graph, and revoked access returns 404. The scoped activity feed retains earlier updates only while the evidence behind that history remains available. Reports continue to use the existing approval, stale-section, and invitation checks.

Phase 3 uses the existing SQLite schema 14. Startup preserved five cases, two drafts, one professional review, sixteen documents, and eight accounts when it upgraded a schema 13 synthetic copy. It also preserved the case and account rows on a schema 14 Phase 2 copy. Both passed SQLite's foreign-key check. The project database was left untouched.

## Browser scenarios

All 14 advocate checks passed on 8 December 2026. The acceptance suite runs Chrome at 1440, 820, and 390 px against a separate synthetic database and browser profile. The Phase 2 citizen suite also passed all 14 regression checks on the shared layout changes.

| Scenario | Observed |
| --- | --- |
| Laptop warranty | The overview displayed ₹65,000, 12 months, the reported onset, two service visits, and the requested outcome. Chrome inspected the original invoice PDF and a DOCX paragraph, ran a multi-document comparison, and displayed the three-issue matrix, timeline, conditional forum, professional review, and approved report. Adding the warranty and diagnostic documents increased the graph from 124 to 141 nodes, displayed a qualifying relationship, and affected the earlier report. |
| Rental deposit | The assessment kept ₹18,000 monthly rent separate from a ₹30,000 deposit. The timeline showed two disputed handover entries and the separate 26 June move-out. The graph and report used rental-specific material. |
| Public judgment | The case identified *Yash Raj Films Private Limited v. Afreen Fatima Zaidi & Anr.*, 2024 INSC 328. The locally registered Supreme Court PDF has 14 pages. Paragraph 20 on page 14 sets aside the findings of deficiency of service and unfair trade practice and allows the appeal. The judicial graph separates procedural history, submissions, legislation, reasoning, and operative result. [Supreme Court PDF](https://api.sci.gov.in/supremecourt/2021/21136/21136_2021_4_1501_52425_Judgement_22-Apr-2024.pdf#page=14) |
| New advocate | The empty queue offered intake. Chrome exercised verified profile status, independent case creation, document-first case creation, classification preview, Settings, and Client Requests. |
| Shared case | Before acceptance the case returned 404. The accepted advocate saw the selected invoice and the real unread message. Withheld content stayed out of the graph and document API. After revocation the graph route showed case unavailable. A focused backend test checks removal of earlier shared history when the scope narrows. |
| Graph and responsive controls | The initial warranty view measured 17 visible nodes, four directions from the case, and no node overlap. A larger fixture contained 141 nodes and 360 typed edges. Chrome expanded a branch, selected a finding, filtered and searched, used fit and fullscreen, displayed the minimap, exported a PNG, and opened the structured list at 390 px. The empty graph showed an explanatory state. Desktop, tablet, and mobile checks covered overflow, focus, and reduced motion. |

## Evaluation and remaining limits

The local public-law evaluation reran against 127 validated passages, corpus SHA-256 `83340c2459114ad9088baa59ded834e5192cbac759d1e72377b0137622004681`. MiniLM used exact NumPy fallback. Weighted fusion measured nDCG@5 of 0.968 on 14 labelled queries. All three incremental comparisons matched full recomputation. These measurements use a limited public-source and fictional sample.

ESLint, TypeScript, and Vite passed. The production entry is 382.20 kB, compared with 379.19 kB in Phase 2. React Flow and the graph renderer remain in a separate lazy chunk of approximately 269 kB. Evidence Analysis and Investigation request the investigation without graph data.

The full backend regression run passed 94 tests in 402.97 seconds with the registered public judgment, precedent, and historical statute assertions enabled. Three focused scope tests passed after adding the invitation narrowing counter to activity and review validation. The approved report test rechecked PDF and DOCX export with an omitted optional section.

The graph shows a subset at readable scales. The full fitted graph can require zoom on narrow screens. The tests measure representative layouts. Source inspection opens the exact page, passage, paragraph, or line. Word-level coordinates and native Word rendering were outside the verification. The corpus limits the jurisdictions and provisions that can be verified. Independent legal-quality and assistive-technology audits remain open.

## Local artifacts

The Git-ignored directory `data/final-qa/advocate-phase3/` contains the raw test results, synthetic test DB, and screenshots.

- `warranty-graph.png`, `warranty-graph-connections.png`, `warranty-graph-updated.png`, `rental-graph.png`, `judgment-graph.png`, `large-graph-expanded.png`, `empty-graph.png`, and `mobile-graph.png`
- `warranty-overview.png`, `warranty-documents.png`, `warranty-comparison.png`, `warranty-matrix.png`, `warranty-updates.png`, `dashboard-active.png`, and `advocate-messages.png`
- `legalcase-evidence-map.png`, `warranty-investigation.pdf`, `warranty-investigation.docx`, and `warranty-report-pdf.png`
- `browser-results.json`, `citizen-regression-results.json`, `verified-pytest.xml`, `scope-pytest.xml`, `export-pytest.xml`, and `evaluation/`
