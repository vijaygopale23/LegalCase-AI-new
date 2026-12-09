# LegalCase-AI citizen portal verification

## Presentation changes

| Earlier experience | Redeveloped citizen portal |
| --- | --- |
| The dashboard led with intake. Case lists emphasized internal case status. | Dashboard opens with the next action, evidence readiness, and active cases. My Cases uses searchable cards with management actions tucked into a menu. |
| Case creation placed most decisions on one screen. | Four steps cover the account, key details, files, and review. The server suggests a title, category, and reported facts before the user creates a case. |
| Case landmarks, advice, source details, and follow-up competed for attention. | A consistent case header and seven tabs keep the next action prominent. Simple View shows the first priorities. Detailed View opens further context and original sources. |
| Records, document warnings, and extraction results were scattered. | Preparation groups records by readiness. Documents combines search, type filters, extraction and review status, analysis, and original PDF or image preview. |
| Evidence read as a long list of claims. | Evidence groups findings in tables, compares related accounts with the source on each side, and labels disputed dates. Undated and approximate events have their own group. |
| Resolution used a dropdown and an accordion list. | Remedy cards show options, qualifying evidence, separate alternatives, and official citations. The roadmap keeps the next action, status, and expected result visible. |
| Draft templates and revisions were mixed with technical updates. | Drafts highlights current document recommendations, guiding review through annexures, preview, edits, approval, and export. Case Updates explains meaningful changes separately from conversations and sharing. |

Reusable pieces are in `frontend/src/citizen-ui.tsx` and `frontend/src/citizen-design.css`. They include next-action and surface layouts, status labels, readiness progress, source disclosures, and view controls. The application reuses its existing React Router, Lucide, and CSS stack.

## Data compatibility and source coverage

The authenticated intake preview is local and read-only. Case cards include readiness counts from the existing preparation checklist. The language setting has a separate update so saving it does not overwrite other profile fields. Schema 14 adds a JSON list for alternative remedies with an empty default. The new preference validates eligible options independently of the primary claimed amount.

An isolated copy of the Phase 1 test database upgraded from schema 13 to 14. The check preserved five cases, sixteen documents, seven accounts, and the existing remedy preference, and passed SQLite's foreign-key check. Existing session, authorization, draft approval, invitation, and fictional-data policies still govern the workflows.

The public corpus identified by SHA-256 `83340c2459114ad9088baa59ded834e5192cbac759d1e72377b0137622004681` contains 127 validated passages. The benchmark reran in `hybrid_numpy` mode. It measured weighted-fusion nDCG@5 of 0.968 over 14 labelled queries, eight of eight exact currency extraction labels, and three of three incremental checks matching full recomputation. The small fictional and public-source sample measures retrieval and evidence behavior. It leaves independent legal-quality and population-level benefit unverified.

## Browser and production build

The final Chrome matrix passed 14 checks on 8 December 2026.

| Scenario | Observed |
| --- | --- |
| Warranty dispute | The overview displayed the ₹65,000 purchase and 12-month warranty. Preparation saved a ranked clarification and showed checklist counts from the uploaded records. Documents displayed the original PDF page and the matching DOCX paragraph. Evidence displayed comparisons and linked timeline sources. Resolution saved an alternative refund and an action status. The approved complaint exported in both formats. New warranty terms and a diagnostic PDF produced recorded case changes. |
| Rental deposit | The overview displayed ₹18,000 monthly rent separately from the ₹30,000 deposit, with the agreement linked to the rent. Evidence retained two disputed timeline entries and linked the handover records. Resolution showed rental-specific options. |
| New citizen | The empty dashboard led to the four-step wizard. Chrome rejected an unsupported file, accepted three supported uploads, displayed the local category preview and created a single case. |
| Case management and navigation | A temporary synthetic case was archived, reopened and deleted after confirmation. The desktop sidebar collapsed and expanded. The legacy My Advocate URL redirected to Find an Advocate, and the Legal Aid conversation composer opened. |
| Connected advocate | The advocate could open the selected invoice but received 404 for a withheld file. The citizen opened the existing message and evidence-request thread. Mark as read cleared the badge. After revocation, both the case and the invoice returned 404 for the advocate. |
| Responsive and accessibility | The 1440 px desktop, 820 px tablet and 390 px mobile checks covered horizontal overflow, visible keyboard focus, touch navigation, reduced motion, dialog dismissal, language save and larger text. The sampled settings heading measured 11.10:1 against the workspace background. |

ESLint, TypeScript, and Vite passed. The initial JavaScript bundle decreased from approximately 521 kB to 379.19 kB, or 114.00 kB compressed. Citizen case tools, Legal Aid, and professional workspaces load on demand. The 260.26 kB advocate graph remains a separate lazy chunk. Vite reported no chunk-size advisory.

The complete backend run passed all 92 tests in 676.81 seconds with the public judgment, precedent and historical statute assertions enabled. Four new tests cover read-only intake previews, title and readiness persistence, separate rent and deposit amounts, profile-language updates, and validation and persistence of alternative remedies.

## Local QA artifacts

All paths in this section are relative to the ignored `data/final-qa/citizen-phase2/` directory.

- `browser-results.json`, `final-pytest.xml`, `focused-pytest.xml`, `intake-pytest.xml`, and `evaluation/` contain the browser, regression, and retrieval measurements.
- Desktop screenshots cover the empty dashboard, normal dashboard, intake review, warranty overview, Preparation, Documents, Evidence, Resolution, draft preview, Case Updates, Messages, and rental evidence.
- `tablet-documents.png`, `mobile-dashboard.png`, `mobile-navigation.png`, `mobile-keyboard-focus.png`, `mobile-evidence.png`, and `mobile-settings.png` show the responsive checks.
- `fictional-complaint.pdf` and `fictional-complaint.docx` are approved synthetic exports. The PDF text and A4 page size were checked and the first page rendered to `export-first-page.png`. The DOCX ZIP, document XML, signature text, and page-size element were inspected.

PDFs show the selected page and the exact extracted passage. Visual word-level highlighting and native Word rendering remain unverified. Intake text is saved in memory for the signed-in session. Optional voice intake, a full accessibility audit, and broader usability testing are outside this verification.
