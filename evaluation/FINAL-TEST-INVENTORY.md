# LegalCase-AI workflow and endpoint inventory

The expected and observed outcomes are in the [QA matrix](../FINAL_QA_REPORT.md). The operations below come from the running application's schema. An entry records an implemented operation. Only the named browser groups have browser pass evidence.

## Portal navigation

| Area | Pages and actions |
| --- | --- |
| Public and account | Home, about, how it works, citizen and advocate registration, role-specific login, admin login, sign out |
| Both portals | Dashboard, list, create, edit, archive, reopen, delete, settings, session refresh, Messages, shared invitation and evidence operations |
| Citizen case | Overview, Preparation, Documents, Evidence, Resolution, Drafts & Report, Case Updates |
| Citizen tools | Legal Aid, conversion, assistant, document decoder, advocate discovery, profile selection and legacy My Advocate link |
| Advocate case | Overview, Documents, Evidence Analysis, Mind Map, Investigation, Reports & Drafts, Case Updates |
| Advocate tools | Client Requests, Legal Research, Drafting Studio, standalone and case-linked drafts, working and approved exports |
| Administration | Advocate verification, corrections, rejection, suspension, verification material, verification audit |

## Executed browser groups

| Suite | Observable workflow | Result |
| --- | --- | --- |
| comprehensive | Discovery changes ranking and supports profile and filters | PASS |
| comprehensive | Recipient-bound request, limited preview and acceptance | PASS |
| comprehensive | Two-way messages arrive automatically in independent sessions | PASS |
| comprehensive | Attachment, structured partial submission and authorized case update | PASS |
| comprehensive | Revocation removes open conversation and file access | PASS |
| comprehensive | Studio autosave, cross-section undo and saved PDF preview | PASS |
| citizen | C1 Personalized empty dashboard and usable navigation | PASS |
| citizen | C2 Four-step wizard, validation, preview and multipart selection | PASS |
| citizen | A1 Dashboard, case summaries, original amounts and detail toggle | PASS |
| citizen | A2 Ranked clarification and actual checklist | PASS |
| citizen | A3 Original PDF, exact page, DOCX extraction and document filtering | PASS |
| citizen | A4 Evidence comparison, sources and chronological timeline | PASS |
| citizen | A5 Remedy alternatives and roadmap progress persist | PASS |
| citizen | A6 Guided draft, preview, approval, and genuine PDF/DOCX downloads | PASS |
| citizen | A7 New warranty terms and diagnostics produce meaningful updates | PASS |
| citizen | D Existing invitation, unread count, scoped files, evidence request and revocation | PASS |
| citizen | B Separate rental amounts, disputed handover and rental-specific pathway | PASS |
| citizen | E Tablet and 390px layout, keyboard, focus, reduced motion and dialog | PASS |
| citizen | Case card management persists archive, reopen and confirmed deletion | PASS |
| citizen | Desktop sidebar collapse and legacy advocate navigation | PASS |
| advocate | D1 Empty dashboard, verification, Settings and request navigation | PASS |
| advocate | D2 Independent UI intake and local classification preview | PASS |
| advocate | A1 Overview records amounts, warranty, onset and service visits from the case | PASS |
| advocate | A2 Document preview, filtering and cross-record comparison | PASS |
| advocate | A3 Issue matrix, comparison and sourced chronology | PASS |
| advocate | A4 Legal requirements and reviewed public jurisdiction | PASS |
| advocate | A5 Radial graph, minimap, semantic edges, detail panel, filter and PNG | PASS |
| advocate | A6 Professional review, case-linked Studio generation and approved exports | PASS |
| advocate | A7 New terms and diagnostics update the graph, review and report basis | PASS |
| advocate | B Rental-specific rent, deposit, timeline, review and graph | PASS |
| advocate | C Document-first official judgment with earlier orders and final disposition | PASS |
| advocate | E Authorized shared graph, unread badges, activity and revocation | PASS |
| advocate | G Empty, large and partially expanded graphs stay usable | PASS |
| advocate | F Desktop, tablet and 390 px graph and documents, keyboard and reduced motion | PASS |
| chatbot | Citizen complete contextual workflow | PASS |
| chatbot | Citizen sources, copy, rename, search, refresh and selected case conversion | PASS |
| chatbot | Citizen language settings, history toggle and mobile layout | PASS |
| chatbot | Citizen exact demo fallback, private marked-fictional input and delete | PASS |
| chatbot | Advocate precise statute, bands, limitation and technical follow-up | PASS |
| chatbot | Advocate judgments, unrelated switch and unsupported citation | PASS |
| chatbot | Advocate case research, saved finding, drafting handoff and graph refinement | PASS |
| chatbot | Role isolation | PASS |
| chatbot | Hindi, Hinglish, brief and detailed responses on separate turns | PASS |
| chatbot | Rental case research, history reload and reviewed research memorandum exports | PASS |
| drafting-regression | Template catalogue and independent rental notice | PASS |
| drafting-regression | Independent consumer complaint, calculation and separate affidavit | PASS |
| drafting-regression | Case-linked laptop notice uses current records and selected annexures | PASS |
| drafting-regression | Public judgment brief separates earlier award and operative result | PASS |
| drafting-regression | Citizen localized complaint email and approved PDF and DOCX | PASS |
| Lifecycle | Administrator signs in, verifies a fictional applicant and checks persistence on refresh | PASS |
| Lifecycle | Citizen archives, reopens and deletes a new fictional case | PASS |
| Legal Aid conversion retest | Convert the latest empty parcel matter after a warranty discussion and keep the unrelated facts and remedy out | PASS |

## Failure paths and permission checks

| Area | Exercised behavior | Test evidence |
| --- | --- | --- |
| Accounts, roles and sessions | Registration validation, separate verification authority, session revocation and persistence | [Foundation tests](../backend/tests/test_foundation.py) and [account settings tests](../backend/tests/test_account_settings.py) |
| Document restrictions | Empty content, invalid type and name, upload limit, damaged DOCX, overlong TXT, OCR availability, duplicate bytes and independent deletion | [Document tests](../backend/tests/test_documents.py) and local `file-errors.xml` |
| Private records and generated output | Unauthorized downloads, source scoping, export approval, narrowed and revoked sharing, and withholding stale outputs | [Collaboration tests](../backend/tests/test_collaboration.py), [connection tests](../backend/tests/test_legal_aid_connections.py) and [Studio tests](../backend/tests/test_advocate_studio.py) |
| Provider and retrieval | Missing sources, rejected passages, rate limit, failed connection, timeout, server failure, invalid structured output and local fallback | [Intelligence tests](../backend/tests/test_intelligence.py), [Resolution tests](../backend/tests/test_resolution.py) and local `provider-errors.xml` |
| Concurrent actions | Research revocation during a request, cancelled replies and replayed case conversion | [Conversation regressions](../backend/tests/test_conversational_redevelopment.py) and [Legal Aid connection tests](../backend/tests/test_legal_aid_connections.py) |
| Browser control states | Initial accessible names and viewport fit, focused keyboard and reduced-motion checks, lifecycle confirmation and export review | Local `accessibility.json`, `advocate/browser-results.json`, `lifecycle/browser-results.json` and `drafting-regression/browser-results.json` |

## Registered API operations

### Account settings

| Method | Path | Operation |
| --- | --- | --- |
| PUT | `/api/account/password` | Change Password |
| DELETE | `/api/account/photo` | Remove Photo |
| GET | `/api/account/photo` | Photo |
| PUT | `/api/account/photo` | Save Photo |
| GET | `/api/account/profile` | Profile |
| PUT | `/api/account/profile` | Save Profile |
| PUT | `/api/account/profile/language` | Save Language |
| GET | `/api/account/sessions` | Sessions |
| DELETE | `/api/account/sessions/others` | Sign Out Others |

### Administration

| Method | Path | Operation |
| --- | --- | --- |
| GET | `/api/admin/advocates` | Advocates |
| POST | `/api/admin/advocates/{user_id}/reject` | Reject Advocate |
| POST | `/api/admin/advocates/{user_id}/review` | Request Review |
| GET | `/api/admin/advocates/{user_id}/verification-material` | Verification Material |
| POST | `/api/admin/advocates/{user_id}/verify` | Verify Advocate |
| GET | `/api/admin/audit` | Verification Audit |

### Advocate Drafting Studio

| Method | Path | Operation |
| --- | --- | --- |
| POST | `/api/advocate/studio/drafts` | Create |
| GET | `/api/advocate/studio/drafts/{draft_id}` | Read |
| PUT | `/api/advocate/studio/drafts/{draft_id}` | Update |
| POST | `/api/advocate/studio/drafts/{draft_id}/link` | Link |
| POST | `/api/advocate/studio/drafts/{draft_id}/regenerate` | Regenerate |
| POST | `/api/advocate/studio/prepare` | Prepare |
| GET | `/api/advocate/studio/templates` | Templates |

### Advocate professional workspace

| Method | Path | Operation |
| --- | --- | --- |
| POST | `/api/advocate/cases` | Create |
| POST | `/api/advocate/cases/preview` | Preview |
| GET | `/api/advocate/workspace` | Index |
| GET | `/api/cases/{case_id}/professional` | Read |
| PUT | `/api/cases/{case_id}/professional/details` | Update Details |
| POST | `/api/cases/{case_id}/professional/identify` | Identify |
| GET | `/api/cases/{case_id}/professional/investigation` | Investigation |
| PUT | `/api/cases/{case_id}/professional/investigation/reviews/{finding_id}` | Investigation Review |
| PUT | `/api/cases/{case_id}/professional/reviews/{finding_id}` | Review |

### Advocate research conversations

| Method | Path | Operation |
| --- | --- | --- |
| GET | `/api/advocate/research/cases/{case_id}/findings` | Findings |
| POST | `/api/advocate/research/cases/{case_id}/findings` | Save |
| PUT | `/api/advocate/research/cases/{case_id}/findings/{identifier}/review` | Review |
| GET | `/api/advocate/research/conversations` | Conversations |
| POST | `/api/advocate/research/conversations` | Create |
| DELETE | `/api/advocate/research/conversations/{identifier}` | Delete |
| GET | `/api/advocate/research/conversations/{identifier}` | Read |
| PATCH | `/api/advocate/research/conversations/{identifier}` | Rename |
| POST | `/api/advocate/research/conversations/{identifier}/turns` | Send |
| POST | `/api/advocate/research/memorandum` | Memorandum |

### Authentication

| Method | Path | Operation |
| --- | --- | --- |
| POST | `/api/auth/login/{role}` | Login |
| POST | `/api/auth/logout` | Logout |
| GET | `/api/auth/me` | Me |
| POST | `/api/auth/register/advocate` | Register Advocate |
| POST | `/api/auth/register/citizen` | Register Citizen |

### Case connections

| Method | Path | Operation |
| --- | --- | --- |
| GET | `/api/cases/{case_id}/sharing/choices` | Share Choices |
| PUT | `/api/cases/{case_id}/sharing/{invitation_id}/documents` | Manage Documents |
| PUT | `/api/cases/{case_id}/sharing/{invitation_id}/permissions` | Change Permissions |
| GET | `/api/cases/{case_id}/threads/{invitation_id}/observations` | Observations |
| POST | `/api/cases/{case_id}/threads/{invitation_id}/observations` | Suggest |
| PUT | `/api/cases/{case_id}/threads/{invitation_id}/observations/{item_id}` | Decide Correction |
| PUT | `/api/cases/{case_id}/threads/{invitation_id}/read` | Mark Read |
| GET | `/api/cases/{case_id}/threads/{invitation_id}/shared` | Shared Material |
| GET | `/api/connections` | Connections |

### Case conversations

| Method | Path | Operation |
| --- | --- | --- |
| GET | `/api/case-conversations` | Conversation List |
| DELETE | `/api/cases/{case_id}/threads/{invitation_id}` | Disconnect |
| POST | `/api/cases/{case_id}/threads/{invitation_id}/files` | Send File |
| GET | `/api/cases/{case_id}/threads/{invitation_id}/files/{file_id}` | Download File |
| POST | `/api/cases/{case_id}/threads/{invitation_id}/files/{file_id}/case-evidence` | Add Case Evidence |
| GET | `/api/cases/{case_id}/threads/{invitation_id}/recent` | Recent |

### Case intelligence

| Method | Path | Operation |
| --- | --- | --- |
| POST | `/api/assistant/cases` | Start Case |
| GET | `/api/cases/{case_id}/intelligence` | Read Case |
| POST | `/api/cases/{case_id}/intelligence/analyze` | Analyze Case |
| POST | `/api/cases/{case_id}/intelligence/answers` | Save Answer |
| PUT | `/api/cases/{case_id}/intelligence/evidence/{kind}` | Review Evidence |

### Case workbench

| Method | Path | Operation |
| --- | --- | --- |
| GET | `/api/cases/{case_id}/workbench` | View |
| POST | `/api/cases/{case_id}/workbench/assist` | Assist |
| PUT | `/api/cases/{case_id}/workbench/reviews/{item_id}` | Review |

### Cases

| Method | Path | Operation |
| --- | --- | --- |
| GET | `/api/cases` | List Cases |
| POST | `/api/cases` | Create Case |
| DELETE | `/api/cases/{case_id}` | Delete Case |
| GET | `/api/cases/{case_id}` | Get Case |
| PATCH | `/api/cases/{case_id}` | Edit Case |

### Citizen Legal Aid

| Method | Path | Operation |
| --- | --- | --- |
| GET | `/api/legal-aid/conversations` | Conversations |
| POST | `/api/legal-aid/conversations` | Create |
| DELETE | `/api/legal-aid/conversations/{identifier}` | Delete |
| GET | `/api/legal-aid/conversations/{identifier}` | Detail |
| PATCH | `/api/legal-aid/conversations/{identifier}` | Settings |
| GET | `/api/legal-aid/conversations/{identifier}/case-review` | Review |
| POST | `/api/legal-aid/conversations/{identifier}/case-review` | Convert |
| POST | `/api/legal-aid/conversations/{identifier}/turns` | Send |
| PUT | `/api/legal-aid/conversations/{identifier}/turns/{request_id}/stop` | Stop |

### Citizen case preparation

| Method | Path | Operation |
| --- | --- | --- |
| GET | `/api/assistant/preparation` | Case List |
| POST | `/api/assistant/preparation` | Start |
| POST | `/api/assistant/preparation/preview` | Preview |
| GET | `/api/cases/{case_id}/document-intelligence` | Document Workspace |
| GET | `/api/cases/{case_id}/preparation` | Overview |
| PUT | `/api/cases/{case_id}/preparation/answers/{question_key}` | Record Clarification |
| POST | `/api/cases/{case_id}/preparation/assist` | Assist |
| DELETE | `/api/cases/{case_id}/preparation/skips` | Restore Questions |
| GET | `/api/cases/{case_id}/preparation/workspace` | Preparation Workspace |

### Citizen documents and case updates

| Method | Path | Operation |
| --- | --- | --- |
| GET | `/api/cases/{case_id}/draft-workspace` | List Documents |
| POST | `/api/cases/{case_id}/draft-workspace` | Generate |
| GET | `/api/cases/{case_id}/draft-workspace/{document_id}` | Detail |
| PUT | `/api/cases/{case_id}/draft-workspace/{document_id}` | Save |
| PUT | `/api/cases/{case_id}/draft-workspace/{document_id}/approve` | Approve |
| GET | `/api/cases/{case_id}/draft-workspace/{document_id}/export/{format}` | Export |
| POST | `/api/cases/{case_id}/draft-workspace/{document_id}/preview-configuration` | Preview Configuration |
| PUT | `/api/cases/{case_id}/draft-workspace/{document_id}/refresh` | Refresh Document |
| GET | `/api/cases/{case_id}/living-updates` | Living Updates |

### Citizen evidence

| Method | Path | Operation |
| --- | --- | --- |
| GET | `/api/cases/{case_id}/investigation` | View |
| POST | `/api/cases/{case_id}/investigation/assist` | Assist |
| PUT | `/api/cases/{case_id}/investigation/reviews/{claim_id}` | Review |

### Citizen resolution

| Method | Path | Operation |
| --- | --- | --- |
| GET | `/api/cases/{case_id}/resolution` | View |
| PUT | `/api/cases/{case_id}/resolution/outcome` | Record Outcome |
| PUT | `/api/cases/{case_id}/resolution/remedy` | Set Remedy |
| PUT | `/api/cases/{case_id}/resolution/steps/{step_key}` | Update Step |

### Collaboration

| Method | Path | Operation |
| --- | --- | --- |
| GET | `/api/cases/{case_id}/private-note` | Private Note |
| PUT | `/api/cases/{case_id}/private-note` | Save Private Note |
| GET | `/api/cases/{case_id}/sharing` | Sent Invitations |
| POST | `/api/cases/{case_id}/sharing` | Create Invitation |
| DELETE | `/api/cases/{case_id}/sharing/{invitation_id}` | Revoke Invitation |
| GET | `/api/cases/{case_id}/threads` | Threads |
| GET | `/api/cases/{case_id}/threads/{invitation_id}/messages` | Messages |
| POST | `/api/cases/{case_id}/threads/{invitation_id}/messages` | Post Message |
| GET | `/api/cases/{case_id}/threads/{invitation_id}/requests` | Evidence Requests |
| POST | `/api/cases/{case_id}/threads/{invitation_id}/requests` | Post Request |
| POST | `/api/cases/{case_id}/threads/{invitation_id}/requests/{request_id}/response` | Respond |
| POST | `/api/sharing/decision` | Decide Invitation |
| GET | `/api/sharing/inbox` | Inbox |
| POST | `/api/sharing/inbox/{invitation_id}/decision` | Decide From Inbox |

### Documents

| Method | Path | Operation |
| --- | --- | --- |
| GET | `/api/cases/{case_id}/documents` | List Documents |
| POST | `/api/cases/{case_id}/documents` | Upload Document |
| DELETE | `/api/cases/{case_id}/documents/{document_id}` | Delete Document |
| GET | `/api/cases/{case_id}/documents/{document_id}` | Document Detail |
| POST | `/api/cases/{case_id}/documents/{document_id}/decode` | Decode Document |
| GET | `/api/cases/{case_id}/documents/{document_id}/download` | Download Document |
| POST | `/api/cases/{case_id}/documents/{document_id}/extract` | Retry Extraction |
| PUT | `/api/cases/{case_id}/documents/{document_id}/reading-review` | Review Reading |

### Drafting

| Method | Path | Operation |
| --- | --- | --- |
| GET | `/api/drafts` | List Drafts |
| POST | `/api/drafts` | Create Draft |
| GET | `/api/drafts/{draft_id}` | Read |
| PUT | `/api/drafts/{draft_id}` | Update |
| POST | `/api/drafts/{draft_id}/approve` | Approve |
| GET | `/api/drafts/{draft_id}/export/{format}` | Export |

### Evidence checklists

| Method | Path | Operation |
| --- | --- | --- |
| GET | `/api/cases/{case_id}/threads/{invitation_id}/checklists` | List Checklists |
| POST | `/api/cases/{case_id}/threads/{invitation_id}/checklists` | Create Checklist |
| DELETE | `/api/cases/{case_id}/threads/{invitation_id}/checklists/{request_id}` | Cancel |
| POST | `/api/cases/{case_id}/threads/{invitation_id}/checklists/{request_id}/items/{item_id}` | Update Item |

### Legal research

| Method | Path | Operation |
| --- | --- | --- |
| POST | `/api/research` | Search |

### Professional profiles and academic discovery

| Method | Path | Operation |
| --- | --- | --- |
| GET | `/api/account/professional-profile` | Professional Profile |
| PUT | `/api/account/professional-profile` | Save Professional |
| PUT | `/api/account/professional-profile/verification-material` | Upload Verification |
| GET | `/api/advocate-directory` | Directory |
| POST | `/api/advocate-directory/{advocate_id}/requests/{case_id}` | Request Connection |

### System

| Method | Path | Operation |
| --- | --- | --- |
| GET | `/api/health` | Health |
