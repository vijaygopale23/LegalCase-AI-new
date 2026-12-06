# LegalCase-AI project checklist

## Phase 1 · Foundation

- [x] Public site, role-specific registration and login, independent portals, case CRUD, revocable sessions, private SQLite records, verification, and Windows launchers.
- [x] Preserve authentication, existing case records, and the additive migration path.

## Phase 2 · Citizen workflows and retrieval

- [x] Private document intake and extraction, Tesseract OCR, document decoder, and persistent citizen interview.
- [x] Evidence checklist, action roadmap, educational legal guidance, official legal-aid links, and citation validation.
- [x] Ingest the selected Maharashtra Rent Control Act provisions and use MiniLM, BM25, and reciprocal rank fusion with the working exact NumPy search.
- [ ] Optional corpus expansion. Ingest the Indian Contract Act and verify further coverage when the official PDF is available.
- [ ] Optional portability evaluation. Verify native FAISS on a supported host. Windows Application Control blocks the extension here.

## Phase 3 · Case intelligence

- [x] Advocate multi-document summary with original source references, reported facts, review, and correction.
- [x] Persist viewer-scoped NetworkX graph snapshots and display an interactive React Flow mind map.
- [x] Timeline with source-linked events, including general reported dates, month-only dates, uncertain ranges and relative dates, and separate disputed accounts.
- [x] Deterministic and optional semantic contradiction detection with human review.
- [x] Schema-driven evidence gaps, configurable adaptive question ranking and argument-evidence matrix.
- [x] Advocate research with routed topics, official passages, limited coverage, and validated grounded explanations.
- [x] Detect changes to permitted documents, interviews, and reviews when rebuilding the shared intelligence view.
- [x] Recheck case access and rebuild the local view if sharing changes while a Gemini request is in progress, including when Gemini fails.

## Phase 4 · Collaboration and drafting

- [x] Issue recipient-bound, expiring, single-use invitations. Select shared records, accept or decline, and revoke.
- [x] Scope messages and evidence requests to active participants. Accept citizen responses and scoped evidence uploads.
- [x] Private advocate notes and role-specific drafting with revision history and explicit approval.
- [x] Citizen complaints and refund requests, advocate notices and analysis reports, and PDF/DOCX exports.
- [x] Administrator approval, rejection and verification audit.
- [x] Connect existing routes, case tabs, and dashboard activity to persistent data.
- [x] Pass all 46 backend regression and integration tests, TypeScript, ESLint, and the Vite production build.
- [x] Pass the full fictional Chrome workflow for citizen, advocate and administrator roles. Open the DOCX exports in Word and inspect rendered PDFs and their source links.
- [x] In Chrome, verify that the timeline displays a general dated event, an uncertain date range and both disputed dates, and that event sources open the exact document passage.

## Phase 5 · Evaluation and deployment

- [ ] Build an annotated synthetic evaluation set for retrieval, attribution, contradiction precision, evidence gaps, and question relevance.
- [ ] Measure latency and compare the experimental ranking weights and retrieval variants. Measure accessibility and usability across the full site.
- [ ] Document research results and limitations without simulated metrics. Finalize deployment, differential backups, HTTPS configuration, and operational documentation.
