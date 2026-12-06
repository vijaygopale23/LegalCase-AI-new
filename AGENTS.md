# LegalCase-AI development guide

LegalCase-AI is a five-day academic project for citizens and advocates in India. The research contribution is a centralized evidence-grounded case intelligence engine that combines hybrid RAG, knowledge graphs, hybrid contradiction detection, information gap analysis, and adaptive question ranking. Both portals must work independently. Collaboration is optional and requires a secure case invitation.

## Project requirements

- Public website. Show the LegalCase-AI logo, Home, About Us, How It Works, citizen and advocate login, distinct portal entry points, key features, and a footer with privacy information and a legal disclaimer. Give citizens and advocates separate login and registration pages.
- Citizen portal. Include Dashboard, AI Legal Assistant, My Cases, Document Decoder, Legal Aid, and Profile & Settings. Give the dashboard a prominent problem intake, case creation, recent cases, and next actions. Keep the case overview, adaptive legal interview, evidence checklist, action roadmap, documents, complaint generator, advocate invitations, and messaging inside individual case workspaces.
- Advocate portal. Include Dashboard, My Cases, Shared Cases, Legal Research, Drafting Studio, and Profile & Settings. Give the dashboard case creation, recent cases, pending invitations, recent drafts, and next actions. Keep the overview with a structured summary, documents and multi-document analysis, evidence-linked mind map, timeline, contradictions, evidence gaps, argument-evidence matrix, and private notes inside case workspaces. Provide contextual actions for drafting, requesting evidence, and messaging citizens.
- UI. Use a consistent light theme, restrained colours and typography, accessible controls, subtle borders, and generous whitespace. Minimise decoration, animation, cards, repeated headings, and duplicate navigation.
- Phase 1. Implement the foundation, public and portal layouts, accounts and role protection, manual advocate verification, case creation/listing/viewing/editing/deletion, persistent SQLite, clearly labelled placeholders, fictional seeds, and Windows scripts. Defer advanced AI, RAG, collaboration workflows, and graph algorithms.

## Architecture

- `frontend/src/` holds React and TypeScript routes, session and request state, portal components, case workspaces, and styles. Vite serves the frontend, Tailwind and CSS provide the styling, React Router handles navigation, and Lucide provides icons.
- `backend/app/api/` contains FastAPI routes for accounts, cases, and verification. Shared session logic lives in `security.py`, with input and output schemas in `schemas.py`. Load configuration from the root `.env` and use `db.py` for SQLAlchemy engine setup and request sessions.
- `backend/app/models/` defines users, advocate profiles, case records, case memberships, documents, claims, interview answers, graph nodes and edges, contradictions, evidence gaps, invitations, messages, evidence requests, drafts, audit logs, and authenticated sessions. SQLite enforces foreign keys. Startup applies additive SQLite migrations under a writer lock. Keep Phase 1 tables and existing records intact.
- Passwords use Argon2id. Signed JWTs use database-backed session IDs in HttpOnly cookies. Role checks and case permissions are server-side. Registration can only create citizen and advocate roles. Provision administrator accounts from a local CLI. Only a separate administrator can approve a pending advocate. The administrator has no case access.
- Case owners have write access. A verified advocate with an explicit membership can read the case. An invitation must be verified and accepted before creating a membership in the collaboration phase. Store the database and uploaded files outside served frontend paths.
- Phase 2 uses PyMuPDF, python-docx, Tesseract, MiniLM embeddings, BM25, FAISS with an exact NumPy fallback, and Gemini structured output. Phase 3 uses NetworkX and React Flow for evidence-linked visuals and advanced analysis. Phase 4 uses ReportLab and python-docx for exports.

## Phase 2 implementation

- Keep public statutes in a separate corpus built from verified publishers. Preserve Act names, section numbers, jurisdiction, PDF page, source URL, publication version, and file checksum. Keep private uploads out of the legal index.
- Use the existing case authorization for protected document operations. A verified advocate with a membership can read shared documents. Case owners manage files. Validate names, bytes, file sizes, extraction limits and storage keys. Persist original bytes and page, paragraph, line or image references.
- Raw document content is untrusted. Gemini decoding accepts uploads only when the content hash matches a bundled fictional Pune document. For citizen analysis, require explicit confirmation that every submitted message is fictional. Send only the bounded interview text and retrieved public passages. Keep Gemini unavailable for production data. Never log the key or provider request bodies.
- Verify quotation text, retrieved passage IDs, and cited section numbers before presenting generated legal information. Keep source excerpts and preparation steps available when generation fails. Show scope, uncertainty, and official escalation resources.
- Preserve user-reported facts and alleged claims. Record evidence references and owner review status separately. Build future diagrams, timelines, contradiction and gap analysis, adaptive question ranking, and argument-evidence matrices from this case data.

## Case intelligence, collaboration and drafting

- Reuse workbench modules for parsing, normalization, comparison, gaps, question ranking and NetworkX graphs. Keep graph snapshots scoped to the current case and reader. Match relevant entity, event and attribute before comparing claims. Preserve the original quote and disposition of each human review.
- Use the same configurable P(q) = 0.35R + 0.30G + 0.15U + 0.20C scoring in both portals. Treat weights as experimental and handle urgent escalation before scoring. Keep existing official Maharashtra coverage and abstain when it is insufficient.
- Store hashed invitation tokens, bind access to a verified recipient, enforce expiry and single use, and check the current selection on every protected operation. Separate message and evidence threads by invitation. Record owner-authorized attachments explicitly. Preserve independent case ownership and keep advocate notes private.
- Generate drafts from source-linked records and accessible official references. Preserve revision history and require explicit human approval for export. Use ReportLab and python-docx where available, and maintain the safe OOXML fallback. The application does not send or file documents.
- Keep Windows compatibility. MiniLM, BM25 and NumPy remain available when native FAISS is blocked. Private or edited texts must not enter advocate Gemini analysis. Allow only exact bundled fictional uploads for that workflow.

## Development rules

- Use the exact project name LegalCase-AI in user-facing content. Keep modules readable and reuse existing application logic.
- Keep production credentials, secrets, private uploads, and databases out of version control. Use local filesystem storage and SQLite for the academic project. Avoid unnecessary dependencies and cloud services.
- Enforce access on every protected API endpoint. Keep privileged roles and verification state outside public request schemas. Audit material account, verification, and case actions. Use synthetic data in development and tests.
- Preserve the source, document location, and review status of future evidence-derived findings. Keep allegations distinct from verified information. Use actual legal sources and citations. Express uncertainty and missing evidence explicitly.
- Label functionality that is still planned. Avoid simulated AI answers, invented citations, fabricated facts, and fake collaboration results.
- Run backend tests, frontend type checks, linting, and the production build before reporting changes as verified. Exercise changed workflows in the app when possible. See [README.md](README.md) and [TASKS.md](TASKS.md).
