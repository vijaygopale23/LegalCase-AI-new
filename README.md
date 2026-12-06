# LegalCase-AI

LegalCase-AI is an academic case management and legal technology project for citizens and advocates in India. The application includes independent citizen and advocate workspaces, permission-scoped collaboration, evidence-linked case analysis, and legal drafting. The legal corpus covers selected Maharashtra rental provisions.

## Run on Windows

Install Python 3.11 or later and Node.js 20.19 or later with npm. From the project directory, run the following in PowerShell or Command Prompt.

```powershell
.\setup.cmd
.\.venv\Scripts\python.exe -m scripts.seed_demo
.\.venv\Scripts\python.exe -m scripts.seed_workbench_demo
.\start.cmd
```

Setup installs packages and generates a random secret in the root `.env` if the file is missing. The two optional seed commands are restricted to development mode. The application uses the existing corpus in data/legal-corpus and the local embedding files. See Official legal corpus to rebuild them. Startup runs Vite on http://127.0.0.1:5173 and FastAPI on http://127.0.0.1:8000. Open the Vite address in a browser. The startup terminal handles Ctrl+C. If the API fails to start, check `data/logs/backend-error.log` and confirm ports 8000 and 5173 are free.

To run each service in its own terminal after setup, use these commands from the project directory.

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8000
```

```powershell
Set-Location frontend
npm.cmd run dev
```

Vite proxies `/api` to FastAPI, so the browser uses a single origin. During development, API health and reference docs are available at http://127.0.0.1:8000/api/health and http://127.0.0.1:8000/api/docs. Non-read API requests require the `X-LegalCase-Request: 1` header. Authenticated requests use the session cookie set by login.

## Fictional demo accounts

| Portal | Email | Password |
| --- | --- | --- |
| Citizen at `/citizen/login` | `citizen.demo@example.com` | `LCAI-Demo-2026!` |
| Verified advocate at `/advocate/login` | `advocate.demo@example.com` | `LCAI-Demo-2026!` |
| Pending advocate at `/advocate/login` | `advocate.pending@example.com` | `LCAI-Demo-2026!` |
| Administrator at `/admin/login` | `admin.demo@example.com` | `LCAI-Admin-Demo-2026!` |

The sample cases, names and enrolment details are fictional. Use the pending demo account to try the verification workflow with the demo administrator.

## Provision a separate administrator

```powershell
.\.venv\Scripts\python.exe -m scripts.create_admin --name "Local Administrator" --email admin@example.com
```

The script prompts for a password and creates a dedicated administrator account. Sign in at http://127.0.0.1:5173/admin/login. Review submitted enrolment details against the relevant Bar Council record before approving an account. The application records who approved the profile and when. Pending advocates can already work on their own cases.

## Configuration and data

Root `.env` values follow [.env.example](.env.example). Environment variables set by the process take precedence.

| Variable | Use |
| --- | --- |
| `APP_ENV` | Defaults to `development`. Production mode disables development API docs and requires secure cookies. |
| `JWT_SECRET` | Random signing secret of at least 32 bytes. Keep the same value across restarts to retain existing sessions. |
| `SESSION_MINUTES` | Session lifetime between 5 and 480 minutes, default 120. |
| `COOKIE_SECURE` | Use `false` for local HTTP and `true` with HTTPS. |
| `DATABASE_PATH` | SQLite file, default `data/legalcase.sqlite3`. |
| `PRIVATE_STORAGE_PATH` | Private document storage, default `data/private`. |

Relative paths resolve from the project root. The API applies additive migrations and creates the private directory on startup. Preserve the SQLite file and private document directory together. The frontend serves its own files only.

JWTs live in HttpOnly, SameSite=Strict cookies. Logout revokes the corresponding database-backed session. The API checks current database permissions for every protected resource. Owners can read and change their own cases. Verified advocates with a case membership have read-only access. The administrator role can review advocate accounts and has no case access. Citizens can choose the description, interview, individual files, messaging, and evidence-request permissions to share. An invite is single-use, expires, and requires a verified advocate signed in as the named recipient. Revocation ends access through that grant.

## Checks and production assets

From the project directory:

```powershell
.\.venv\Scripts\python.exe -m pytest -q backend/tests
Set-Location frontend
npm.cmd run typecheck
npm.cmd run lint
npm.cmd run build
```

The build writes static files to `frontend/dist/`. For a local production-build preview, run `npm.cmd run preview` in `frontend` with the API running. The preview address is http://127.0.0.1:4173. Any deployment needs a separate HTTPS server or reverse proxy with SPA fallback and same-origin routing for `/api`. The Windows launcher is for local development. Rollup uses its published WebAssembly build for compatibility with Windows Application Control. [Rollup architecture](https://github.com/rollup/rollup/blob/master/ARCHITECTURE.md)

The final implementation passed 46 backend tests, ESLint, TypeScript, and the Vite production build. Chrome exercised a fictional citizen case, approved complaint exports, scoped sharing and revocation, evidence requests, advocate analysis and drafting, and administrator approval and rejection. The follow-up Chrome check covered timeline uncertainty, disputes, and exact source navigation. Both synthetic DOCX exports opened in Microsoft Word. The PDF exports retained official source links.

## Phase 2 configuration and demo

Set your own Gemini key in the existing root .env file. Keep the key out of version control. Google documents structured output for the default model, gemini-3.5-flash-lite. Set GEMINI_MODEL to a compatible model if your project uses a different one. [Gemini model documentation](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite)

| Variable | Use |
| --- | --- |
| GEMINI_API_KEY | Optional server-side key. Without it, uploads, local document scans, interviews, evidence and official source excerpts work locally. |
| GEMINI_MODEL | Defaults to gemini-3.5-flash-lite. |
| GEMINI_TIMEOUT_SECONDS | Defaults to 25 seconds. |
| TESSERACT_PATH | Optional path to the executable. The backend checks PATH and the standard Windows installation location. Install the English Tesseract language data for OCR. |
| MAX_UPLOAD_BYTES | Maximum raw upload size, default 12 MiB. |
| LEGAL_CORPUS_PATH | Public legal corpus, default data/legal-corpus. |
| EMBEDDING_MODEL_PATH | Local tokenizer and quantized MiniLM ONNX graph, default data/embedding-model. |

Sign in as the demo citizen and open **Fictional Pune rental deposit** in My Cases. It contains a fictional ₹30,000 dispute and sample files from [examples/pune-rental](examples/pune-rental). Try the interview, Documents, Evidence checklist and Action roadmap tabs. The dashboard also starts a new guided interview using its problem input.

The app stores original uploads privately and preserves extracted page, paragraph, line, or image references in SQLite. OCR runs locally and reports unavailable or partial extraction. DOCX uses python-docx where its native dependency can load. The application has a safe OOXML paragraph reader for Windows hosts that block lxml. Legal analysis shares only explicitly confirmed fictional interview text and public statutes with Gemini. The decoder shares text only from an exact bundled fictional file. Arbitrary uploaded files remain local. [Pune synthetic dataset](examples/pune-rental)

## Official legal corpus

The initial scope is Maharashtra residential rental and security-deposit disputes. The ingested Rent Control Act contains selected sections 29, 31, 33, 55 and 56 from the department's text as on 7 March 2025. Each passage includes the source and the original PDF page. Keyword and local MiniLM semantic results are fused with reciprocal rank fusion. The Windows host blocked the native FAISS extension, so the app used exact NumPy cosine search here. [Maharashtra Law and Judiciary Department](https://lj.maharashtra.gov.in/en/document/the-maharashtra-rent-control-act-1999-text-as-on-7th-march-2025-2/) · [MiniLM model files](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/5641a7880f40ebf4035d05e60c5f9b7a9c272c84/onnx)

The India Code download for the Indian Contract Act, 1872 timed out. To add sections 73–75, download the official PDF in your browser, place it at data/legal-sources/contract.pdf, and run the ingestion command again. If you are rebuilding with manually downloaded inputs, save the department's official Rent Control Act PDF as rent.pdf in the same directory. The command reports any missing or unreadable statute and exits with code 2 for partial ingestion. [India Code Contract Act PDF](https://www.indiacode.nic.in/bitstream/123456789/2187/2/A187209.pdf) · [Maharashtra Rent Control Act PDF](https://cdnbbsr.s3waas.gov.in/s36a4cbdaedcbda0fa8ddc7ea32073c475/uploads/2025/09/202509291118283885.pdf)

```powershell
.\.venv\Scripts\python.exe -m scripts.ingest_legal --embeddings
```

## Demonstration workflows

1. Sign in as the demo citizen and open **Fictional Pune rental deposit**. The case includes a fictional deposit of ₹30,000, conflicting accounts, and a missing signed condition report. Start an interview, scan the files, and use **Complaint generator** to edit a refund request. Approve a saved revision before exporting.
2. In **Share with Advocate**, enter advocate.demo@example.com and select the information, individual documents, and actions to share. Copy the single-use link. Open it in a separate browser profile signed in as the verified demo advocate. Accept the invitation and use the case messages and evidence request actions. The citizen can respond and attach a case file. The citizen can revoke access from the original case.
3. In the advocate portal, open **Fictional Pune deposit evidence review** as an independent case. Inspect extracted claims and passages, the Mind Map, Timeline, contradictions, gaps, and matrix. Review the handover or payment conflict. Search legal research for Maharashtra rental agreement registration. Create a brief in Drafting Studio, save a revision, review it, and export PDF and DOCX.
4. Sign in as the demo administrator to approve or reject a pending fictional advocate and inspect verification audit records.

## Analysis and data contracts

- **Source records.** A source includes its origin, original quotation, document and passage IDs when applicable, and page, paragraph, line, image, or interview location. Reported claims remain allegations or unreviewed records unless a human records a review. A correction preserves the original quotation. Claim review records belong to their reviewer.
- **Case intelligence.** GET /api/cases/{id}/workbench recomputes a viewer-scoped SQLite snapshot when permitted inputs, review decisions, model configuration, or legal source data change. The snapshot includes the summary, dated events, potential conflicts, gaps, questions, matrix, legal citations, and graph. NetworkX constructs typed edges and a layered layout. React Flow renders the saved positions and supports inspecting sources. The engine analyses up to 400 extracted passages, 240 statements, and 32 graph claims per view.
- **Timeline.** Dated statements can appear even when they do not match a rental event used by the contradiction engine. Exact dates and month-only dates are ordered. Ranges, relative dates and ambiguous dates keep their original wording and are marked uncertain. Each event retains the review state and source passage.
- **Contradictions.** Entity grouping, event and attribute matching, exact dates and currency-normalized amounts govern deterministic comparisons. Approximate and ambiguous dates stay labelled. Unrelated charges and distinct currencies stay separate. Gemini can suggest comparisons and highlight source-linked details only from exact bundled fictional documents. The same local analysis is available when Gemini is disabled or fails. Human reviews can confirm a conflict, dismiss it, or leave it unresolved.
- **Evidence and questions.** Category requirements include evidence records, incomplete extraction, unreconciled conflicts and statements awaiting review. P(q) = 0.35R + 0.30G + 0.15U + 0.20C. R is the schema relevance score for the question. G is the evidence or information importance, with available facts scored zero. U is a question-specific time-sensitivity score when the account mentions a deadline or imminent procedural event. C is one for a question connected to an unresolved contradiction and zero otherwise. Values are bounded to [0,1]. Immediate danger overrides the ranking, and previously answered questions are excluded. These are initial experimental parameters. Override them with QUESTION_WEIGHTS as four comma-separated values totalling 1.
- **Collaboration.** The server stores a SHA-256 digest of an unpredictable invitation token, the intended email, expiry and scope. Each accepted invitation has its own conversation and evidence request history. A response can explicitly share a new or existing document with the recipient. The workbench rechecks permissions after a Gemini call returns or fails. Drafts created under a shared grant become inaccessible after revocation. Private advocate notes and reviews are scoped by advocate account.
- **Drafting.** Both portals save editable, versioned drafts grounded in case records and available official source references. Approval creates an auditable revision. PDF and DOCX downloads require the current saved revision to be approved. ReportLab uses an available Unicode font for PDF. DRAFT_FONT_PATH can point to a TrueType font that includes the rupee symbol. If Windows blocks lxml, exports use the standard OOXML document parts. The app performs no external sending or filing.
- **Research coverage.** The research page abstains outside the available Maharashtra rental topics. Optional research generation sends public topic labels and official passages only. The typed query stays local. Links point to the PDF page used by the analysis. An educational explanation cannot establish how a court would decide a specific case.

## Scope

This academic prototype is for educational use. Use fictional information in development and consult a qualified advocate for legal advice. Corpus expansion, research evaluation, deployment, and additional production hardening are tracked in TASKS.md.

The built-in image generation tool created the cover photograph in `frontend/public/courthouse.webp` from this prompt.

> Photorealistic editorial website hero photograph for a restrained, modern Indian legal technology platform. Landscape 4:3 crop. Close view of a historic Indian civic courthouse facade in warm pale sandstone, with three monumental fluted or Ashokan-inspired stone columns, deep recessed shadow behind the columns on the right, subtle ornamental horizontal stone frieze, bright natural daylight from upper left. Angle from below across the colonnade, architectural detail fills the frame, slight atmospheric warmth, desaturated natural ivory, taupe and olive-brown palette. Fine texture and beautiful craftsmanship, crisp but subtle editorial color grading. No people, no signs, no lettering, no logos, no text, no graphic overlays. This is a generic fictional civic building photographed realistically.
