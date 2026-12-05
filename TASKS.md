# LegalCase-AI five-phase checklist

## Phase 1 · Day 1 · Project foundation

- [x] Initialize separate React and FastAPI applications with SQLite and private storage configuration.
- [x] Build public pages, role-specific authentication pages, and both portal and case workspace layouts.
- [x] Define database models for accounts, cases, documents, claims, interviews, graphs, collaboration, drafts, and audit logs.
- [x] Implement registration, role-aware login, revocable JWT sessions, Argon2id passwords, and protected APIs.
- [x] Add restricted administrator provisioning and manual advocate verification.
- [x] Connect both portals to complete case CRUD with server-side ownership and membership checks.
- [x] Add fictional seed data, Windows setup and startup scripts, and documentation.
- [x] Verify authentication, role restrictions, CRUD, authorization, and SQLite persistence with backend tests.
- [x] Verify frontend type checking, linting, the production build, Windows startup, and the core browser workflows.

## Phase 2 · Day 2 · Document and fact intake

- [ ] Add authenticated document upload, download, and deletion with case access checks, file validation, size limits, and private paths.
- [ ] Implement PyMuPDF extraction and Tesseract OCR for scanned pages, retaining document IDs, page references, and extraction status.
- [ ] Add a non-generative guided legal interview with stored questions, answers, and user-confirmed claims.
- [ ] Surface case documents, evidence metadata, a basic evidence checklist, and extracted text in both portals.
- [ ] Test upload permissions, failed extraction recovery, provenance, and document cleanup with fictional documents.

## Phase 3 · Day 3 · Evidence-grounded case intelligence

- [ ] Assemble case-isolated BM25 and FAISS retrieval, source ranking, and citation mapping.
- [ ] Integrate Gemini for grounded legal assistance, document decoding, and structured case summaries using vetted sources.
- [ ] Build NetworkX graph construction and React Flow presentation for evidence-linked mind maps and timelines.
- [ ] Implement hybrid contradiction detection, evidence gaps, adaptive question ranking, and the argument-evidence matrix with human review.
- [ ] Verify source attribution, allegation labels, low-evidence behaviour, and case isolation.

## Phase 4 · Day 4 · Legal workflows and collaboration

- [ ] Implement expiring case invitations, acceptance by verified advocates, and membership revocation.
- [ ] Add case messages, evidence requests, and private advocate notes with role checks.
- [ ] Build citizen action roadmaps, complaint drafting, and legal aid navigation from verified sources.
- [ ] Add advocate legal research and drafting workflows, plus PDF and Word exports.
- [ ] Test collaboration access, uploaded evidence visibility, and export provenance end to end.

## Phase 5 · Day 5 · Evaluation and demonstration

- [ ] Evaluate retrieval quality, citation accuracy, contradiction and gap findings, question relevance, and privacy isolation on synthetic cases.
- [ ] Complete accessibility, responsive layout, end-to-end workflow, and restart checks.
- [ ] Document findings, limitations, demo steps, and the final delivery status.
