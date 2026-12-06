# LegalCase-AI five-phase checklist

## Phase 1 · Day 1 · Project foundation

- [x] Initialize React and FastAPI with SQLite and private storage configuration.
- [x] Build public pages, role-specific authentication, both portals, and case workspaces.
- [x] Define accounts, cases, documents, claims, interviews, graphs, collaboration, drafts, and audit logs.
- [x] Implement registration, role-aware login, revocable JWT sessions, Argon2id passwords, protected APIs, manual advocate verification, and case CRUD.
- [x] Add fictional seeds, Windows scripts, and documentation. Verify authentication, authorization, case CRUD, persistence, and frontend builds.

## Phase 2 · Day 2 · Citizen AI, document intake, and hybrid retrieval

- [x] Add additive SQLite migrations that preserve Phase 1 records and sessions.
- [x] Add protected PDF, DOCX, TXT, JPG, and PNG upload, download, deletion, extraction and source references. Run Tesseract for scans and images with an unavailable state.
- [x] Surface documents in both portals. Add a citizen decoder with local findings and optional Gemini explanations for hash-matched fictional demo uploads.
- [x] Add configurable Gemini structured output, error handling, Pydantic validation, citation checks, persistent case reports and caching.
- [x] Ingest the Maharashtra Law and Judiciary Department version of the Rent Control Act with section, PDF page, jurisdiction, source and version metadata.
- [ ] Obtain India Code's Indian Contract Act PDF and verify ingestion of sections 73–75. The official download timed out. The manual workflow is in README.md.
- [x] Combine local MiniLM embeddings and BM25 through reciprocal rank fusion. Keep the public corpus separate from private files and records.
- [x] Implement FAISS indexing and an exact NumPy cosine fallback.
- [ ] Verify native FAISS execution on a supported host. Windows Application Control blocked its extension locally.
- [x] Connect citizen intake, scope classification, adaptive questions, history, claims, structured facts and educational explanations.
- [x] Add evidence statuses, updates from documents and interviews, owner reviews, preparation and source-linked roadmap steps, and official Legal Aid resources.
- [x] Add the fictional Pune ₹30,000 deposit dataset and a seed script.
- [x] Verify permissions, OCR, citation rejection, insufficient coverage, timeouts, rate limits, case isolation, cache reuse, and persistence with backend tests.
- [x] Pass frontend type checking, linting and production build, plus the live Chrome workflow with Gemini on the fictional Pune case.

## Phase 3 · Day 3 · Evidence-grounded advocate case intelligence

- [ ] Reuse Phase 2 provenance, review status, retrieval, and structured fields for advocate case summaries and permission-scoped multi-document analysis.
- [ ] Build NetworkX graph construction and React Flow presentation for evidence-linked mind maps and timelines.
- [ ] Implement hybrid contradiction detection, missing evidence analysis, adaptive question ranking, and the argument-evidence matrix with human review.
- [ ] Extend hybrid retrieval and case-specific analysis evaluation. Verify attribution, allegation labels, low-evidence behaviour, and case isolation.

## Phase 4 · Day 4 · Legal workflows and collaboration

- [ ] Implement expiring case invitations, acceptance by verified advocates, and membership revocation.
- [ ] Add case messages, evidence requests, and private advocate notes with role checks.
- [ ] Extend citizen roadmaps and legal aid navigation across new covered topics. Add the complaint generator with grounded drafting.
- [ ] Build advocate legal research and drafting workflows, plus PDF and Word exports.
- [ ] Test collaboration access, uploaded evidence visibility, and export provenance end to end.

## Phase 5 · Day 5 · Evaluation and demonstration

- [ ] Evaluate retrieval, citations, contradictions, gaps, question relevance, and privacy isolation on synthetic cases.
- [ ] Complete accessibility, responsive layout, end-to-end workflow, and restart checks.
- [ ] Document findings, limitations, demo steps, and final delivery status.
