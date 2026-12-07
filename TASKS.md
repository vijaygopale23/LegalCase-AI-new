# LegalCase-AI project checklist

## Phase 1 · Foundation

- [x] Public site, role-specific registration and login, independent portals, case CRUD, revocable sessions, private SQLite records, verification, and Windows launchers.
- [x] Preserve authentication, existing case records, and the additive migration path.

## Phase 2 · Citizen workflows and retrieval

- [x] Private document intake and extraction, Tesseract OCR, document decoder, and persistent citizen interview.
- [x] Evidence checklist, action roadmap, educational legal guidance, official legal-aid links, and citation validation.
- [x] Ingest the selected Maharashtra Rent Control Act provisions and use MiniLM, BM25, and reciprocal rank fusion with the working exact NumPy search.
- [x] Ingest Indian Contract Act section 73 through a High Court of Tripura scan. The registered India Code PDF timed out, leaving sections 74 and 75 outside current coverage.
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

## Citizen workspace restructuring

- [x] Finalize both portal sidebars and case tabs. Preserve previous links and the tools they opened.
- [x] Start preparation directly from the dashboard. Show recent cases and pending actions from saved case data.
- [x] Replace the citizen's administrative creation form with a description and optional location, desired outcome, and supporting uploads.
- [x] Add searchable and filterable My Cases with preparation stages, last meaningful activity, archive, reopen, and confirmed permanent deletion.
- [x] Persist a citizen overview with category-specific facts, source references, reported positions, dates, evidence gaps, and next actions. Handle fictional Gemini assistance and failures explicitly.
- [x] Verify the laptop intake and the existing Pune rental demo in Chrome. Check file association, next-action updates, archive/reopen, confirmed deletion, responsive layout, and old links.
- [x] Pass all 49 backend tests, TypeScript, ESLint, and the production build. Verify case isolation, saved analysis after restart, Gemini fallback, and the additive migration from schema 3 to 4.
- [x] Add adaptive clarification with optional skips, saved corrections, and dispute-specific checklist matching based on extracted passages.
- [x] Integrate the citizen decoder with multi-file Documents, transfer progress, private previews, source links, extraction retry and confirmed removal.
- [x] Persist document-type readings and citizen reviews, surface cross-document discrepancies, and show the Evidence Readiness Passport.
- [x] Pass all 53 backend tests, TypeScript, ESLint, and the production build. Verify schema 4 to 5 migration, restart persistence, private access, OCR failure and Gemini fallback.
- [x] Verify the laptop and Pune rental workflows in Chrome, including answer correction, drag-and-drop upload, source inspection, readiness review, document removal, and mobile layouts.
- [x] Add the citizen Evidence workspace with claim verification, comparable conflicts, unresolved discrepancies, and source-linked chronological and undated events.
- [x] Connect case-specific gaps, potential challenges, and their recommended actions to Preparation, Documents, and Resolution.
- [x] Persist source scans, per-claim results, and review notes. Recheck affected claims when comparable evidence changes and preserve unaffected findings.
- [x] Verify the citizen Evidence tab in Chrome with the fictional laptop and Pune rental cases, including source links, review reconsideration, mobile layout, and access to Resolution.
- [x] Pass 57 backend tests, TypeScript, ESLint, and the production build. Verify the additive Evidence migration, persisted findings after restart, access controls, and the fictional Gemini fallback.
- [x] Build the citizen Resolution tab with a prioritized next action, citation-checked rights, case-specific remedies and routes, official filing guidance, and editable draft handoffs.
- [x] Persist remedy, claimed amount, roadmap progress, actual outcomes, and optional archive. Refresh the roadmap when evidence, review decisions, or the legal corpus changes.
- [x] Ingest official consumer legislation, jurisdiction and fee rules, e-Jagriti instructions, NCH, legal aid, and emergency guidance alongside Maharashtra rental and contract materials.
- [x] Exercise the laptop and Pune rental Resolution workflows in Chrome. Verify official filing guidance, native clipboard copy, draft selection, persisted checklist and step progress, upload-driven recommendations, archiving, and a 390 px mobile layout.
- [x] Add case-specific citizen templates, field and annexure selection, structured preview, saved edits, reviewed section regeneration, and approval-gated PDF/DOCX exports.
- [x] Generate a selectable Case Preparation Report from the overview, case evidence, reviewed findings, verified coverage, and resolution roadmap.
- [x] Add the citizen Case Updates feed with before-and-after differences, source links, updated next actions, and affected document sections. Keep previous collaboration functions accessible.
- [x] Verify the current e-Jagriti guidance and ingest three selected Maharashtra complaint preparation passages. Keep government forms scoped and use A4 specimens for drafts.
- [x] Verify the laptop and Pune rental drafting workflows in Chrome, including case-specific recommendations, fields, annexures, saved edits, clipboard, print, report generation, diagnostic updates, stale-draft review, and a 390 px mobile layout.
- [x] Pass 63 backend tests, TypeScript, ESLint, and the Vite build. Visually inspect both generated PDFs and open both editable DOCX exports in Word through the OOXML fallback. Word's automated page rendering did not finish on this host.

## Advocate professional workspace

- [x] Add a record-driven dashboard, searchable and filterable My Cases, description and document-first intake, and reuse of existing shared cases.
- [x] Add source-linked professional Overview, document library, specialized local analysis and multi-document comparison with existing sharing permissions.
- [x] Persist professional review decisions and compare their evidence basis. Preserve prior decisions, flag affected findings and surface meaningful independent case updates.
- [x] Exercise the downloaded Supreme Court judgment in backend tests. Verify case identification, separate original and appellate roles, earlier monetary awards, para. 20 disposition and source page links.
- [x] Exercise the advocate workflow in Chrome with the official PDF and fictional rental records. Verify document-first and dispute intake, source inspection, case search, comparison, review reconsideration, Case Updates and a 390 px layout.
- [x] Pass all 72 backend tests with the official judgment fixture. Pass ESLint, TypeScript and the frontend production build.

## Advocate investigation

- [x] Use viewer-scoped atomic claim verification across Evidence Analysis, Mind Map and Investigation. Distinguish qualifying evidence, conflicting values, party positions and judicial findings.
- [x] Add issue-based argument and legal requirement mapping, separate chronology categories, case-linked evidence gaps and a professional stress test.
- [x] Generate a typed NetworkX graph and an expandable React Flow projection with source inspection, filtering, search, highlighting and PNG export.
- [x] Index the official Maruti Udyog and Yash Raj Films Supreme Court decisions. Retrieve applicable statutory and procedural texts from the registered corpus and disclose missing coverage and unverified precedential treatment.
- [x] Reuse private Review Lock decisions, preserve their evidence basis and record genuine source and claim cache reuse metrics.
- [x] Use the investigation in advocate briefs and reports. Keep approval-gated PDF and DOCX export and show changed findings and investigation-based stale reports in Case Updates.
- [x] Pass nine focused drafting and investigation tests with the official judgment and precedent fixtures. Verify consumer and rental comparisons, contract reference and trigger matching, court dates and a scheduled hearing, scope revocation, Review Lock after restart, and approval-gated reports and exports.
- [x] Measure a fictional rental update. An unrelated record reused all seven existing findings. A conflicting handover record left five findings reusable and required five verifications across ten current claims. Neither update called a provider.
- [x] Verify the three investigator tabs in Chrome. Check exact passage jumps, saving reviews, map layout, branch controls, source highlighting, search, filtering, zoom, pan, fit, full screen, reset and PNG export. Verify Case Updates and the 390 px layout. Pass ESLint, TypeScript and the production build.
- [x] Verify the 77 backend cases across the full suite and focused rerun. The full suite passed 76 and found a missing report section. Restoring the section passed the failing test and all eight other tests in the focused rerun.
- [x] Compare incremental verification with full recomputation for three labelled evidence updates. All three matched. The timeline, issues, gaps and graph are currently assembled from current claim results on each refresh.
- [ ] Expand beyond the registered precedent collection.

## Advocate Legal Research and Drafting Studio

- [x] Add private general, case and judgment research modes with bounded scoped follow-ups, searchable history, source inspection, comparison, selected case findings and editable memoranda.
- [x] Index the Delhi State Consumer Commission’s historical 1986 Act. Retrieve the registered Supreme Court decisions and check supporting passages. Attempt bounded refreshes for missing registered sources in development.
- [x] Use an extensible advocate template registry for independent and case-linked drafting. Reuse authorized facts, evidence, and saved research. Add confirmed draft linking, annexure selection, section editing, selective regeneration, and review.
- [x] Preserve the existing ReportLab and DOCX services and add a labelled working-draft export. Use the current sharing scope to authorize research, documents, and exports.
- [x] Pass 19 focused backend checks across advocate research, drafting, investigation and collaboration. Rerun the four Studio tests and the updated notice test after follow-up fixes. Pass ESLint, TypeScript and the Vite production build.
- [x] Verify independent and case-specific research, a contextual follow-up, source inspection, saved findings, judgment comparison, memorandum handoff, section edits, approval, export links and case recommendations in Chrome. Check both pages at 390 px.
- [x] Inspect rendered PDF samples for a deposit notice, research memorandum and consumer complaint. Parse all three DOCX samples and check the A4 page settings, page-number fields and complaint annexure table.
- [ ] Complete native Word visual rendering verification. LibreOffice is unavailable on this workstation and Word's automation did not finish.
- [ ] Expand public legal coverage, evaluate research answer quality, and verify additional authority-specific forms and multilingual export fonts.

## Phase 5 · Evaluation and deployment

- [x] Add standalone Legal Aid conversations, searchable history, localized guidance for supported topics, verified urgent resources, and reviewed case conversion.
- [x] Add verified advocate connection requests, recipient-bound inbox decisions, case conversations with evidence requests and attachments, unread indicators, and permission-aware case and document access.
- [x] Keep private advocate notes separate. Allow citizens to accept a shared correction as an attributed input for Living Case Intelligence.
- [x] Verify Legal Aid and case connection in separate Chrome sessions. Check contextual replies, case conversion, inbox acceptance, message and evidence exchange, selective chat excerpts, direct API revocation, and a 390 px Legal Aid viewport.
- [x] Pass the 67-test full backend run and the final six legal aid and connection tests. Pass ESLint, TypeScript and the Vite production build.

- [x] Add synthetic warranty and rental fixtures and a labelled public-law retrieval, evidence comparison, and question-ranking evaluation.
- [x] Compare BM25, MiniLM and RRF on the same source-and-section labels. Compare fixed, relevance-only and multifactor question ordering and check incremental results against full recomputation.
- [x] Implement persistent account Settings, private profile photos, session controls and advocate reverification.
- [x] Link technical findings to relevant physical damage allegations, preserve inspection limits and reuse the professional investigation in the Studio evidence report.
- [x] Run all 85 backend tests with official judgment, historical statute and precedent assertions enabled. Rerun affected preparation, investigation, drafting and account tests after the walkthrough fixes.
- [x] Run the fictional warranty and rental matters and the official Yash Raj Films judgment in Chrome. Verify scope selection, messages, evidence requests, diagnostic reanalysis, Review Lock, stale-report protection, the argument–evidence matrix and separate rental handover and move-out dates.
- [x] Generate the citizen warranty letter, Commission specimen, rental refund request and case report. Generate the advocate warranty investigation report and rental demand notice. Verify saved-revision approval and PDF/DOCX payloads.
- [x] Verify live Gemini with confirmed fictional input. Check the same action without confirmation remains local.
- [x] Verify two concurrent cold-start Resolution requests, the saved refund preference and the light-theme graph canvas after the walkthrough fixes.
- [x] Retest the final formal-letter changes in Chrome and pass the six affected citizen document and advocate Studio tests. Verify the rendered PDFs and inspect the DOCX packages.
- [x] Record actual outcomes and artifact paths in [the verification report](evaluation/VERIFICATION.md).
- [ ] Complete a full accessibility and usability evaluation with representative users and broader document samples.
- [ ] Measure attribution and evidence-gap precision on additional independently reviewed examples. Expand public coverage and representative human evaluation.
- [ ] Verify production HTTPS, backup restoration and deployment when a target and authorization are provided.
