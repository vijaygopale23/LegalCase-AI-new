# LegalCase-AI

LegalCase-AI is an academic case management and legal technology project for citizens and advocates in India. The application includes independent citizen and advocate workspaces, permission-scoped collaboration, evidence-linked case analysis, and legal drafting. The legal corpus covers selected consumer, Maharashtra rental, and contractual provisions plus official filing and assistance guidance.

## Run on Windows

The [comprehensive QA report](FINAL_QA_REPORT.md) records the tested workflows, answer-quality limitations, and evidence locations. To install the public grievance sources in an existing development installation, run the following from the project directory.

```powershell
.\.venv\Scripts\python.exe -m scripts.ingest_legal --download --only bank-grievance --only insurance-grievance --only airtel-bank-complaints --only upi-setup --only wage-grievance
```

If Python cannot validate the SAMADHAN site's certificate on Windows, download the same registered page using Windows certificate validation and ingest the cached file.

```powershell
Invoke-WebRequest -UseBasicParsing 'https://apps.labour.gov.in/state-samadhan/' -OutFile 'data/legal-sources/labour-samadhan.html'
.\.venv\Scripts\python.exe -m scripts.ingest_legal --only wage-grievance
```

Install Python 3.11 or later and Node.js 20.19 or later with npm. From the project directory, run the following in PowerShell or Command Prompt.

```powershell
.\setup.cmd
.\.venv\Scripts\python.exe -m scripts.seed_demo
.\.venv\Scripts\python.exe -m scripts.seed_workbench_demo
.\start.cmd
```

Setup installs packages and generates a random secret in the root `.env` if the file is missing. The two optional seed commands are restricted to development mode. The application uses the existing corpus in data/legal-corpus and the local embedding files. See Official legal corpus to rebuild them. Startup runs Vite on http://127.0.0.1:5173 and FastAPI on http://127.0.0.1:8000. Open the Vite address in a browser. The startup terminal handles Ctrl+C. If the API fails to start, check `data/logs/backend-error.log` and confirm ports 8000 and 5173 are free.

If another checkout is using the default ports, launch this checkout from a PowerShell terminal with two free ports.

```powershell
$env:LEGALCASE_FRONTEND_PORT = '5181'
$env:LEGALCASE_API_PORT = '8081'
.\start.cmd
```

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

### Populated browser acceptance accounts

This local development workspace also contains populated citizen and advocate accounts from browser acceptance testing. Their sign-in details and case inventory are in the local `data/final-qa/comprehensive/local-demo-accounts.md` file. Use `.\start.cmd` to open the regular development site. On a fresh installation, the seed commands create the examples above.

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

Chrome verified the revised citizen intake with the fictional laptop and Pune rental examples, including evidence uploads, updated next actions, case management, and both portals' navigation. The earlier end-to-end checks also covered complaint and drafting exports, scoped collaboration, and administrator verification. Both synthetic DOCX exports opened in Microsoft Word. The PDF exports retained official source links.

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

Sign in as the demo citizen and find the fictional Pune rental deposit in My Cases. It contains a fictional ₹30,000 dispute and sample files from [examples/pune-rental](examples/pune-rental). Use **Analyze & Start Case** on the dashboard to start directly from a description. **New Case** also accepts an optional location, desired outcome and supporting documents. My Cases lists the preparation stage and pending action and offers archive, reopen and permanent delete from its management menu.

The citizen case tabs are Overview, Preparation, Documents, Evidence, Resolution, Drafts & Report, and Case Updates. The advocate case tabs are Overview, Documents, Evidence Analysis, Mind Map, Investigation, Reports & Drafts, and Case Updates. Client Requests contains advocate invitations and shared cases. My Advocate links citizens to invitations and conversations on their cases. Previous case links continue to open the corresponding tools.

**Preparation** shows one ranked question at a time. Citizens can answer, skip, revisit skipped questions, and correct saved answers. The checklist uses the dispute, actual answers and extracted document content. Preparation completeness counts available, relevant non-optional records. It does not estimate legal strength.

**Documents** accepts multiple files by selection or drag and drop. The library groups extracted details by document type and links them to the original passages. Compare related documents, retry incomplete extraction, and record a review from the Evidence Readiness Passport workflow. The legacy decoder URL opens the same case document tools. The app assesses extraction and relevance, without authenticating files or deciding evidentiary admissibility.

**Evidence** breaks the citizen’s account, answers, and available document passages into source-linked factual claims. Inspect the original passages, distinguish incompatible values from unresolved discrepancies, and review the chronological timeline or missing-information actions. Add clarifications alongside your account. Recorded document text remains available as the original source. Open Resolution from the Evidence tab even while questions remain open.

**Resolution** uses the case description, interview, evidence, and reviewed findings to recommend a next action. Review cited rights and available routes, save a preferred remedy with an optional justified monetary claim, and check off independent tasks. Supporting uploads can update preparation tasks. Record external actions and actual outcomes yourself. Copy editable requests, open private documents and existing draft tools, and choose whether to archive a resolved case. The app does not submit complaints or contact third parties.

**Drafts & Report** recommends documents for the current dispute and stage, offers only case-specific templates, and pre-fills available details while leaving placeholders for uncertain names, forum, dates, or addresses. Select actual uploads as annexures and edit individual sections. Generate a separate preparation report with the sections you want to include. The selected sections determine which changes can make a report outdated. Approve the saved version before downloading an A4 PDF or editable DOCX or printing. The export includes the annexure index and references. Attach original documents separately when preparing a filing packet.

**Case Updates** compares structured case intelligence after evidence changes, interview corrections, finding reviews, case edits, remedy changes, and resolution actions. Inspect previous and current findings, open related sources, and review proposed updates for affected documents. Cases first opened after the change start with a baseline. Older legal changes are not reconstructed from routine system audits. Existing citizen conversations, invitations, and evidence requests remain available in this tab.

**Legal Aid** answers supported Indian legal questions in a conversation independent of a case. The local assistant uses recent user messages to carry relevant facts forward, retrieves official sources, and offers English, Hindi, Marathi and Hinglish for supported topics. Recent facts, amounts, dates and parties can be reviewed and edited before converting a conversation into one case. Optional Gemini-assisted organization is available outside production only when every message in the conversation is explicitly marked fictional. Stopping a reply prevents an unfinished answer from being saved. A provider request already in flight may run until its timeout.

**My Advocate** lets a citizen select a case and send a request to a verified advocate they already know. The advocate sees only the agreed request metadata before responding in **Client Requests**. An accepted case appears in both Client Requests and the advocate’s My Cases. Open its case conversation to send messages, attach evidence, request documents or share a professional observation. A citizen can accept an attributed correction without altering their original account. Manage shared documents or revoke future access from My Advocate. Previously downloaded copies remain with the recipient.

The app stores original uploads privately and preserves extracted page, paragraph, line, or image references in SQLite. OCR runs locally and reports unavailable or partial extraction. DOCX uses python-docx where its native dependency can load. The application has a safe OOXML paragraph reader for Windows hosts that block lxml. Legal analysis shares only explicitly confirmed fictional interview text and public statutes with Gemini. The decoder shares text only from an exact bundled fictional file. Arbitrary uploaded files remain local. [Pune synthetic dataset](examples/pune-rental)

## Official legal corpus

Resolution covers selected sections 2, 34, 35, 37, 39 and 69 of the Consumer Protection Act, the Consumer Commission jurisdiction rules, and the 2023 complaint fee schedule. Official procedural sources include the e-Jagriti filing guide, the National Consumer Helpline, and the Consumer Protection Unit. For a Maharashtra rental case, Resolution uses relevant excerpts from sections 31, 33 and 55 of the Maharashtra Rent Control Act and section 73 of the Indian Contract Act where relevant. Separate government sources cover legal aid and emergency help. [Consumer Affairs statutory sources](https://consumeraffairs.gov.in/pages/consumer-protection-acts) · [e-Jagriti filing guide](https://e-jagriti.gov.in/static/media/CC_Filing.34e0fc5dd03b1d864cab.pdf) · [National Consumer Helpline](https://www.consumerhelpline.gov.in/public/about) · [Consumer Protection Unit](https://consumeraffairs.gov.in/pages/consumer-protection-unit) · [Maharashtra Rent Control Act](https://lj.maharashtra.gov.in/en/document/the-maharashtra-rent-control-act-1999-text-as-on-7th-march-2025-2/) · [Indian Contract Act, page 47](https://thc.nic.in/Central%20Governmental%20Acts/Contract%20Act%2C%201872.pdf#page=47) · [NALSA](https://nalsa.gov.in/legal-aid/) · [Emergency Response Support System](https://www.mha.gov.in/emergency-response-support-system-erss)

The downloader ingests registered official HTML and PDF sources. Each passage records the publisher, jurisdiction, version, retrieval date, effective date where available, section or paragraph, PDF page where relevant, and file checksum. MiniLM and BM25 results use reciprocal rank fusion. This Windows installation used exact NumPy cosine search. Section 73 comes from the High Court of Tripura’s scanned Act using local Tesseract OCR. The India Code PDF timed out, so sections 74 and 75 were unavailable. Cases outside verified coverage still get practical preparation. The app leaves case-specific filing dates, local registry requirements and final jurisdiction for confirmation.

```powershell
.\.venv\Scripts\python.exe -m scripts.ingest_legal --download --embeddings `
  --only consumer-act --only consumer-jurisdiction --only consumer-fees --only consumer-filing `
  --only nch --only consumer-unit --only mh-rent --only contract-court --only nalsa --only emergency `
  --only mh-consumer-preparation --only financial-fraud --only sci-maruti --only sci-yash-raj --only consumer-1986 --only bnss
```

Add `--refresh` to retrieve fresh copies. The command keeps previously validated passages if a source fails to refresh and returns exit code 2 for partial ingestion.

Case Investigation can retrieve selected pages from two registered Supreme Court decisions where the case issues match. The index verifies registered judgment identity and records the PDF checksum and page links. Research runs against the local corpus and checks the stored source metadata and text before displaying a decision. Subsequent treatment and precedential status require separate professional verification. [Maruti Udyog Ltd. v. Susheel Kumar Gabgotra & Anr.](https://api.sci.gov.in/jonew/judis/27602.pdf) · [Yash Raj Films Pvt. Ltd. v. Afreen Fatima Zaidi & Anr.](https://api.sci.gov.in/supremecourt/2021/21136/21136_2021_4_1501_52425_Judgement_22-Apr-2024.pdf)

Legal Research distinguishes the 2019 Consumer Protection Act from the selected sections 2, 11, 12, 14 and 24A of the historical 1986 Act. The current question still needs review for dates, transitions and forum. Development mode can attempt a bounded background refresh of missing registered sources, based on the legal topic alone. Failed refreshes leave prior verified material available. Production uses a prebuilt local collection. [Delhi State Commission historical Act](https://scdrc.delhi.gov.in/scdrc/consumer-protection-act-1986)

Legal Aid uses the same local corpus. Verified urgent guidance includes emergency assistance and financial fraud reporting. The application provides a user-operated contact route. [Emergency Response Support System](https://www.mha.gov.in/emergency-response-support-system-erss) · [National Cybercrime Reporting Portal](https://mrm-ncrp.mha.gov.in/restoration/) · [NALSA](https://nalsa.gov.in/legal-aid/)

The consumer complaint specimen uses the Act and e-Jagriti’s filing guide. The Maharashtra Commission’s published complaint preparation instructions are linked if retrieved for a Maharashtra case. The separate National Commission proforma only applies within its stated scope. The Maharashtra government’s posted Marathi sample references the earlier Act and is not used as a current prescribed district form. Exports use a professional default layout. Confirm exact registry requirements, pagination, signatures and verification before filing. [e-Jagriti filing guide](https://e-jagriti.gov.in/static/media/CC_Filing.34e0fc5dd03b1d864cab.pdf) · [National Commission proforma](https://e-jagriti.gov.in/help-docs/cc) · [Maharashtra complaint guidance](https://grahak.maharashtra.gov.in/en/grievance-redressal-2/) · [Maharashtra published sample](https://grahak.maharashtra.gov.in/en/document/complaint-form/)

## Demonstration workflows

1. Sign in as the demo citizen and open the Pune rental deposit case. The case includes a fictional deposit of ₹30,000, conflicting accounts, and a missing signed condition report. Use Preparation for the interview, Documents for the files, and Drafts & Report to edit a refund request. Approve a saved revision before exporting.
2. Open **My Advocate** or use **Connect with Advocate** in the case header. Enter advocate.demo@example.com, choose the sharing scope, and send the request. In a separate browser profile signed in as the verified demo advocate, review and accept the request in **Client Requests**. Open the shared case from My Cases. Use its conversation for messages and evidence requests, and revoke access from My Advocate when needed.
3. In the advocate portal, open **Fictional Pune deposit evidence review**. Compare the accounts, check disputed dates, and record a professional review in Evidence Analysis. Expand a Mind Map branch to navigate to the original evidence. Open Investigation to see requirements and verified sources linked to the legal issues. Generate a brief in Reports & Drafts, save a revision, approve it, and export PDF and DOCX.
4. Sign in as the demo administrator to approve or reject a pending fictional advocate and inspect verification audit records.

## Analysis and data contracts

- **Advocate professional workspace.** The dashboard and My Cases use actual accessible records. The intake starts from a description, supporting documents alone, or an existing shared case. The Overview and Documents tabs organize facts, source-linked findings, financial entries and professional priorities. Document comparison uses the existing scoped workbench and displays a qualified relationship between an agreement and a matching deposit payment. No private case text or uploaded judgment is sent to a provider through this workspace.
- **Advocate investigation.** `/api/cases/{id}/professional/investigation` provides authorized atomic findings, issue-based argument rows, qualifying records, comparable discrepancies, factual and procedural events, legal requirement mapping and case-specific gaps. NetworkX assembles the typed graph. React Flow projects it as a searchable hierarchy with branch expansion, evidence links and PNG export. Litigation material separates court reasoning and operative directions from party submissions and earlier decisions.
- **Review Lock and investigation history.** Reviews retain the reviewer, original passage, reasoning, selected references and correction. Review Lock compares the current evidence basis, preserves the prior decision and asks for reconsideration when a comparator changes. SQLite schema 11 adds reader-scoped scans, claim findings, case comparisons, internal measurements and report dependencies. Case Updates shows before and after values for independent cases. New professional reports use the current investigation and retain the existing approval and exports. Older draft reminders use case update times.
- **Incremental scope.** Source scans and claim verification reuse saved results when their inputs match. The timeline, gaps, issues, graph projection and report context are assembled again from the current verified findings. Internal measurements include counts before and after an update, reprocessed and reused claims, cache hits, elapsed verification time, local model calls and provider calls. The workspace runs locally with zero provider calls, so provider token counts are unavailable. Review details and cached outputs remain scoped to the current reader and authorized inputs.
- **Investigation coverage.** The strongest local extraction and comparison coverage is for consumer warranties and rental deposits. Contract analysis covers explicit clause language and performance statements. Case-specific research uses a selected public corpus. Check authenticity, completeness, applicability, subsequent treatment, local jurisdiction and filing periods against the original records and current authorities.
- **Citizen preparation.** Intake creates a case and a SQLite preparation snapshot. The snapshot contains case classification, reported and document-linked details, related parties, desired outcome, important dates, unresolved questions and a next action. Local extraction has focused rules for product warranty and rental deposit matters. Other issues get limited factual preparation. An explicit fictional-data confirmation enables Gemini to prioritize existing source excerpts. Private attachments stay local.
- **Citizen resolution.** `/api/cases/{id}/resolution` is available to the citizen owner. SQLite stores the preferred remedy, actual outcome, individual action states, and a plan snapshot keyed by case inputs, reviews, public sources, and progress. The module queries the local public index with fixed legal topics and validates passage provenance before showing guidance. The selected remedy and claimed amount are available to new citizen drafts.
- **Citizen drafts and case changes.** `/api/cases/{id}/draft-workspace` stores the document’s generated basis, editable sections, chosen fields and annexures, revision, and approval. `/api/cases/{id}/living-updates` records meaningful differences against the previous structured state. Evidence parsing and claim verification reuse persisted results when each source or dependency set is unchanged. The timeline, gaps, recommendation summaries, and compared draft sections can still be rebuilt from the current state. Citizen templates and report generation run locally.
- **Citizen document readings.** The app caches source-linked readings by extraction revision in SQLite. An extraction retry keeps unchanged passages and preserves earlier usable passages when the retry is incomplete. New uploads, removals, corrections, and review decisions invalidate dependent preparation. Cross-document findings distinguish compared values from uncertainty, including whether visible and internal damage observations could be compatible.
- **Citizen evidence verification.** SQLite stores per-source scans and per-claim findings. Cache revisions include the claim and eligible source dependencies. Adding an unrelated file leaves existing finding revisions unchanged. A changed or removed comparator triggers verification of affected claims and flags prior reviews for reconsideration while keeping their notes. The app reassembles timeline events, discrepancies, gaps, and next actions from the current results. Matching checks entity, event and comparable values. BM25 and local MiniLM with NumPy order relevant sources without deciding their evidence status. An optional Gemini comparison accepts only pairs from exact bundled fictional files in development and returns source-indexed suggestions. Arbitrary case text and uploads stay local.
- **Source records.** A source includes its origin, original quotation, document and passage IDs when applicable, and page, paragraph, line, image, or interview location. Reported claims remain allegations or unreviewed records unless a human records a review. A correction preserves the original quotation. Claim review records belong to their reviewer.
- **Case intelligence.** GET /api/cases/{id}/workbench recomputes a viewer-scoped SQLite snapshot when permitted inputs, review decisions, model configuration, or legal source data change. The snapshot includes the summary, dated events, potential conflicts, gaps, questions, matrix, legal citations, and graph. NetworkX constructs typed edges and a layered layout. React Flow renders the saved positions and supports inspecting sources. The engine analyses up to 400 extracted passages, 240 statements, and 32 graph claims per view.
- **Timeline.** Dated statements can appear even when they do not match a rental event used by the contradiction engine. Exact dates and month-only dates are ordered. Ranges, relative dates and ambiguous dates keep their original wording and are marked uncertain. Each event retains the review state and source passage.
- **Contradictions.** Entity grouping, event and attribute matching, exact dates and currency-normalized amounts govern deterministic comparisons. Approximate and ambiguous dates stay labelled. Unrelated charges and distinct currencies stay separate. Gemini can suggest comparisons and highlight source-linked details only from exact bundled fictional documents. The same local analysis is available when Gemini is disabled or fails. Human reviews can confirm a conflict, dismiss it, or leave it unresolved.
- **Evidence and questions.** Category requirements include evidence records, incomplete extraction, unreconciled conflicts and statements awaiting review. P(q) = 0.35R + 0.30G + 0.15U + 0.20C. R is the schema relevance score for the question. G is the evidence or information importance, with available facts scored zero. U is a question-specific time-sensitivity score when the account mentions a deadline or imminent procedural event. C is one for a question connected to an unresolved contradiction and zero otherwise. Values are bounded to [0,1]. Immediate danger overrides the ranking, and previously answered questions are excluded. These are initial experimental parameters. Override them with QUESTION_WEIGHTS as four comma-separated values totalling 1.
- **Collaboration.** The server stores a SHA-256 digest of an unpredictable invitation token, the intended verified account, expiry, and scope. The token route still supports older private invitation links. New inbox requests use the signed-in recipient account. Each accepted invitation has its own conversation, evidence requests, unread state and shared observations. Evidence and timeline views derive from authorized inputs. Full Resolution and reviewed draft previews are withheld until the relevant scope and current saved basis are available. Downloaded or copied material remains outside app control.
- **Drafting.** Both portals save editable, versioned drafts grounded in case records and available official source references. Approval creates an auditable revision. PDF and DOCX downloads require the current saved revision to be approved. ReportLab uses an available Unicode font for PDF. DRAFT_FONT_PATH can point to a TrueType font that includes the rupee symbol. If Windows blocks lxml, exports use the standard OOXML document parts. The app performs no external sending or filing.
- **Advocate Legal Research.** Start independent, authorized case, or judgment research in one conversation. Follow-ups use bounded history within the same case scope. Research can distinguish supported consumer subsections, calculate the original monetary band from the verified rules when consideration is known, and discuss technical evidence and opposing positions. Select supporting sources to see original passages and versions. Save a finding to Investigation or transfer an answer to an editable memorandum or drafting template.
- **Citizen Legal Aid.** Follow up on a dispute, keep independently reported documents separate from missing company records, and prepare working correspondence from reported facts. Switch topics or request a reply in English, Hindi, Marathi or Hinglish where supported. Select facts for a reviewed case conversion. This workflow keeps case information private and uses local guidance by default. Gemini can organize verified guidance for exact preapproved fictional prompts when every submitted message has explicit confirmation and the environment allows it.
- **Criminal procedure coverage.** The registered corpus contains selected BNSS passages on FIR and non-cognizable complaint records, and the transition for specified proceedings already pending at commencement. The application leaves historical CrPC recording provisions and other criminal procedure questions for source verification.
- **Advocate Drafting Studio.** Use the same workspace independently or from Reports & Drafts. The registry contains notices, correspondence, consumer complaint and grievance specimens, an affidavit specimen, professional reports and supporting schedules. The Commission complaint uses verified content and guidance where available. It is a review-required document and uses the default A4 layout. Use the official portal for the applicable prescribed form. [Consumer complaint filing guide](https://e-jagriti.gov.in/help-docs) · [National Commission proforma](https://e-jagriti.gov.in/help-docs/cc)
- **Studio persistence and exports.** SQLite schema 12 adds private research and Studio metadata while retaining saved draft revisions. Save user edits, review changed generated sections, selectively regenerate, and approve a saved revision before standard download. The Studio also supports labelled working drafts. Annexure references come from selected, authorized records. Shared documents remain subject to invitation scope and export validation. The PDF font can be configured with `DRAFT_FONT_PATH`. Check the rendered output for script-specific glyph and layout support.

## Citizen portal

Start at the Dashboard to see your next recommended action, open an active case, or create a case in four steps. New Case saves intake text in the signed-in browser session. You can review the suggested title and extracted details before creating the record. My Cases supports search, category and archive filters, and sorting.

Each case has seven sections. Overview summarizes the case and next action. Preparation asks one question at a time and groups the document checklist by readiness. Documents opens the original PDF or image and shows the exact PDF pages, DOCX paragraphs, or TXT lines used in the reading. Evidence compares records, distinguishes uncertain dates from dated events, and links to original passages.

Resolution saves a primary remedy and alternatives, lists the practical actions and applicable filing information, and records what actually happened. Drafts & Report uses case details and the profile name, asks before adding profile contact information, and requires approval of the saved revision for PDF and DOCX export. Case Updates separates meaningful changes from the scoped conversation and sharing controls.

Use Find an Advocate to invite a verified advocate by email and Messages to open existing conversations and evidence requests. Settings manages profile details, the Legal Aid conversation language, a device-level larger-text preference, password, and active sessions. SQLite schema 14 adds alternative remedies through the normal startup migration.

## Advocate portal

The dashboard shows a work queue, current case load, and recent authorized evidence and drafting activity. My Cases supports search, scope and category filters, sorting, and case-owner archive and reopen controls. New Case supports an independent dispute, a document-first investigation, or an existing citizen connection.

Overview presents the executive assessment or judicial disposition. Documents pairs the record library, original preview, and structured reading. Evidence Analysis groups claims, discrepancies, timeline events, reviews, and the issue-oriented Argument–Evidence Matrix. Investigation applies verified legal material to the current record and records uncertainties about forum, applicability, and timing.

The Mind Map draws source-linked NetworkX relationships in a radial React Flow canvas. Expand a branch to inspect findings and use the detail panel or list to trace evidence and record a professional review. PNG export validates the current graph and scope. Reports & Drafts uses the existing Studio service, including optional investigation report sections, approved exports, and stale-draft checks. Case Updates opens on intelligence changes. Messages opens the existing invitation-scoped conversations.

## Reproduce the final verification

### Redevelopment Phase 6

The fictional directory is off by default and unavailable in production. To run it with an isolated local database, set `APP_ENV=development`, `ACADEMIC_DISCOVERY=true`, `DATABASE_PATH=data/academic-demo/legalcase.sqlite3` and `PRIVATE_STORAGE_PATH=data/academic-demo/private`. With those settings applied to the Python backend, run `python -m scripts.seed_discovery_demo`. Sign in as `academic-citizen@example.com` or `academic-sana-kulkarni@example.com` with `LCAI-Academic-2026!`. Use separate browser profiles to sign in to both roles. These accounts and qualifications are fictional fixtures.

Choose **Find an Advocate** from a citizen case, review the sharing selection, and send a request. In the advocate portal, accept it in **Client Requests** and open **Messages**. A private message attachment becomes case evidence only after the citizen adds it explicitly. Run `python -m evaluation.advocate_matching` for the labelled comparison. [Advocate matching verification](evaluation/ADVOCATE-MATCHING.md) · [Collaboration verification](evaluation/COLLABORATION.md)

### Redevelopment Phase 5

Advocates can prepare an independent or case-linked draft from instructions, search the template catalogue, review extracted fields, select supporting records and edit individual sections. The consumer complaint review separates consideration from requested relief and uses the registered sources for conditional forum and limitation information. The unsigned working PDF packet includes a running index of the generated components. Original supporting records are selected separately. Citizen complaint emails offer English and localized Hindi and Marathi wording, with the reported case facts and requested outcome kept in their original language.

Run `python -m evaluation.fixtures` followed by `python -m evaluation.drafting` with the repository’s Python environment. The evaluator creates synthetic accounts and cases under `data/final-qa/drafting-phase5/`, and uses the registered Yash Raj Films PDF from `data/legal-sources/`. See [Drafting Studio verification](evaluation/DRAFTING-STUDIO.md) and the [template audit](evaluation/TEMPLATE-AUDIT.md).

### Redevelopment Phase 1

The evidence engine uses exact source passages with stable claim IDs. Explicit currency is normalized before amounts are compared. Amount purpose, transaction reference, event, date precision, and observation scope determine comparability. Warranty duration and product identifiers are separate fields. Case-specific Legal Research retrieves approved public topics, connects relevant authorized evidence, and reports requested provisions it cannot verify. Legal Aid uses bounded conversation context. Gemini remains limited to the existing confirmed fictional workflows.

The document checklist distinguishes available, missing, partial, and review-required readings. Case Updates includes changes to the applicability of uploaded warranty terms and related evidence. The engine keeps existing records and reviews and recomputes the affected derived results after changes. View the [Phase 1 verification](evaluation/REDEVELOPMENT.md) for baseline comparisons, tested cases, and coverage limits.

From the project root on Windows, run the following with the existing environment and verified public corpus. The first command writes fictional inputs to the ignored `data/final-qa/fixtures` directory. The second writes a summary, per-query rankings, raw measurements and a chart to `evaluation/`. The evaluation uses the local production retrieval and evidence code. It makes no provider calls.

```powershell
.\.venv\Scripts\python.exe -m evaluation.fixtures
.\.venv\Scripts\python.exe -m evaluation.run
.\start.cmd
```

See [verification results](evaluation/VERIFICATION.md) for browser and export coverage, and [research results](evaluation/RESULTS.md) for measured outcomes and limits. The public-law index can run BM25 alone when embeddings are absent and uses exact NumPy cosine search when FAISS is unavailable. Reported timings depend on the workstation and corpus version.

Run `python -m evaluation.chatbots` to check actual responses in fictional conversations. The evaluation writes prompt-level checks, citations and timings to `data/final-qa/ai-phase4/chatbot-evaluation.json`. See [Phase 4 chatbot results](evaluation/AI-CHATBOTS.md).

Settings stores profile and language preferences on the account. Login email updates require the current password and rotate sessions. A change to an advocate's identifying registration details triggers manual reverification and pauses access to shared cases while approval is pending. Account profile photos are private.

### Redevelopment Phase 2

See the [Citizen Portal verification](evaluation/CITIZEN-PORTAL.md) for the browser matrix, viewport and accessibility spot checks, export files, migration results, and the production bundle comparison. Browser evidence and synthetic accounts are stored separately under the ignored `data/final-qa/citizen-phase2/` directory.

### Redevelopment Phase 3

See the [Advocate Portal verification](evaluation/ADVOCATE-PORTAL.md) for the graph architecture, browser scenarios, coverage limits, and artifacts. The ignored `data/final-qa/advocate-phase3/` directory contains the synthetic browser evidence and exports.

## Scope

This academic prototype is for educational use. Use fictional information in development and consult a qualified advocate for legal advice. Corpus expansion, research evaluation, deployment, and additional production hardening are tracked in TASKS.md.

The built-in image generation tool created the cover photograph in `frontend/public/courthouse.webp` from this prompt.

> Photorealistic editorial website hero photograph for a restrained, modern Indian legal technology platform. Landscape 4:3 crop. Close view of a historic Indian civic courthouse facade in warm pale sandstone, with three monumental fluted or Ashokan-inspired stone columns, deep recessed shadow behind the columns on the right, subtle ornamental horizontal stone frieze, bright natural daylight from upper left. Angle from below across the colonnade, architectural detail fills the frame, slight atmospheric warmth, desaturated natural ivory, taupe and olive-brown palette. Fine texture and beautiful craftsmanship, crisp but subtle editorial color grading. No people, no signs, no lettering, no logos, no text, no graphic overlays. This is a generic fictional civic building photographed realistically.
