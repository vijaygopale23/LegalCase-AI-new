# LegalCase-AI Phase 4 chatbot verification

## Implementation and scope

The previous Legal Aid code treated a negative phrase anywhere in a report sentence as a missing report. The original research parser dropped nested subsection identifiers, and consumer topic carryover could select the same warranty precedent for unrelated follow-ups. Conversation history also held limited structured context and offered no source-linked way to select reported turns for conversion.

The current conversation planner separates an explicit topic switch from a follow-up, identifies requested answer components, and keeps a bounded record of parties, reported dates, amounts by purpose and document status. Citizen case conversion starts from selected reported statements and still requires review. The advocate service combines fixed public topics with current authorized findings and rechecks the sharing grant before publishing. Working drafts and research memoranda use the existing Drafting Studio and approval workflow.

The shared conversation layout includes a text composer with Enter and Shift+Enter, bounded message rendering, collapsible history on smaller screens and a keyboard-dismissable source panel. The evidence graph retains the existing typed relationships, adds distinct evidence and law edge colours, highlights existing cross-branch relationships and lets the reader collapse node details.

## Corpus and provider

The local corpus contains 135 validated passages. Its SHA-256 is `b8b5e34fe043e8d48be0a373d998325b0f0039b9b7d6c484da45c1d9e982d63c`. Eight additions cover BNSS sections 173, 174 and 531. The registry records the publisher, checksum, retrieved date, effective date and provision. The criminal comparison preserves the distinction between current procedure and specified proceedings already pending on commencement. [NCRB published text](https://www.ncrb.mha.gov.in/uploads/SankalanPortal/ChaptersBNSS.html) · [India Code act record](https://www.indiacode.nic.in/indiacode/handle/123456789/20099?view_type=browse) · [Gazette commencement notification](https://www.mha.gov.in/files/whats_new_documents/BharatiyaNagarikSurakshaSanhita_24022024.pdf)

One approved live test used the exact fictional Pune laptop demo question with explicit confirmation. The existing configured `gemini-3.5-flash-lite` model returned a valid option and the application reported `gemini-assisted` with four locally verified citations. Gemini selected the ordering of local guidance. Professional research and substantive legal responses came from the local services. A malformed answer, quota error, or timeout preserves local guidance. Transient service failure and connection failure can trigger one additional attempt. Logging records status and attempt without the key or request body.

## Grievance routing follow-up

The Airtel example missed the shared banking classifier, so neither chatbot selected the existing RBI complaint passage. Legal Aid fell back to generic guidance and legal aid referrals. A separate evidence rule also treated a promised delivery plus a refund request as an offer of credit. The revised routes distinguish UPI setup, a payment dispute and suspected fraud. They retain the recent relevant banking exchange for escalation and discard it for a new explicit payment dispute. Grievance searches use fixed public phrases, with an exact registered-source fallback and publisher, checksum and text checks. The fallback leaves BM25, MiniLM and RRF thresholds intact.

Chrome on the normal site submitted seven fictional questions in each portal. Both explained the Airtel complaint and the reported ₹200, used the existing complaint reference for the follow-up, gave transaction-reference steps for a pending UPI payment, preserved the Nashik rental context, addressed a consumer non-delivery complaint, pointed unpaid wages to the conditional SAMADHAN route, and surfaced immediate bank and 1930 reporting for suspected fraud. The four new passages were the bank's internal escalation guidance, BHIM setup and payment-dispute guidance, and the Ministry's wage complaint directory. The corpus SHA-256 starts with `1d1d1e2bc543`. These checks measure the tested scenarios, without establishing eligibility, entitlement or broad accuracy. [Airtel Payments Bank](https://www.airtelpayments.bank.in/static/contact-us) · [BHIM guidance](https://www.bhimupi.org.in/what-we-do) · [RBI scheme FAQ](https://rbi.org.in/commonman/English/Scripts/FAQs.aspx?Id=3407) · [SAMADHAN States](https://apps.labour.gov.in/state-samadhan/) · [Ministry of Home Affairs cybercrime reporting](https://mrm-ncrp.mha.gov.in/restoration/)

Both portals handled these questions locally. The approved fictional Legal Aid gate and the local Advocate Research policy were retained. A wider model could improve wording and follow-up selection on unfamiliar phrasing, although no comparison has established a quality gain. A future evaluation could use approved fictional cases and verified public passages. Before extending deployment, review provider terms, retention and processing arrangements, and obtain approval for the provider configuration and any billing. Add an explicit opt-in, enforce server-side data minimization and access scope, verify all cited source IDs and claims, and keep a local fallback. [Gemini API terms](https://ai.google.dev/gemini-api/terms)

## Shared safety triage and Gemini diagnostics

Both chatbots now check threats, coercion, abuse and immediate danger before ordinary domain routing. The shared check combines reported events, harm, disclosure, demands and communication channels. A short, recent safety context supports follow-up questions. Local MiniLM offers a conservative route for otherwise unresolved ordinary questions. Safety and statutory conclusions remain independent of semantic similarity. Several indirect paraphrases remained below the semantic threshold in a spot check. Exact citations still require verified public passages. The emergency directory remains available if the index is offline.

Chrome on the normal site exercised twelve fictional prompts in each portal. The answers covered UPI setup after a SIM change, a pending transfer, rental deductions, an empty parcel, delayed wages, unauthorized debit, a threat to circulate private videos, an already-paid follow-up, Hinglish and Hindi coercion, Marathi domestic violence, and a reported image upload. The browser run met all 24 action and source checks. A focused browser rerun verified the corrected banking label for fraud after a wage question and the exact WhatsApp threat in both portals. The wider backend regression passed 45 tests, and the final focused run passed 11 after the browser fixes. Frontend lint, strict TypeScript, and production build passed. These cases demonstrate selected behavior and leave other paraphrases, languages and jurisdictions unverified.

The registry added four passages for ministry cybercrime reporting, the Women Helpline, and BNS sections 308 and 351. The updated corpus SHA-256 starts with 5a22c882be38. The advocate reply distinguishes potential extortion and intimidation from a finding of guilt. When a source index is unavailable, XAI identifies the official directory links and omits semantic attribution for those links. [Ministry of Home Affairs cybercrime statement](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2287674&lang=1&reg=1) · [Women Helpline](https://wcd.gov.in/women/help) · [BNS text](https://www.ncrb.mha.gov.in/uploads/SankalanPortal/ChaptersBNS.html)

One approved Citizen Legal Aid message submitted through the website invoked the configured Gemini model and returned four verified citations. The development log recorded the eligible route, gemini-3.5-flash-lite, 205 input tokens and 10 output tokens. The provider chose from locally prepared options. Ordinary, urgent and Advocate Legal Research prompts remained local. The configured key works. The dashboard project identity was not independently verified. No other provider request or billing change was required.

## Measured answer checks

Run `python -m evaluation.chatbots` from the project root. Use `--baseline data/final-qa/ai-phase4` when the saved pre-change service copies are available. The runner compares actual answers under the same public corpus using 15 fictional turns and 43 deterministic checks. Inputs include unseen product types, technical findings, rental questions, Hindi, Marathi, Hinglish, a topic switch, and unsupported legal premises.

| Service version | Labelled checks met | Excerpts matched to registered text | Median response time |
| --- | ---: | ---: | ---: |
| Saved Phase 3 services on current corpus | 14/43 | 62/68 | 5.24 ms |
| Phase 4 | 43/43 | 29/29 | 5.75 ms |

Excerpt matching checks the registered passage ID and normalized text. It is separate from a legal relevance review. The timings are in-process on this workstation, including the first query, and exclude browser and network time. These deliberately targeted prompts provide a regression comparison. They cannot measure general legal accuracy or proficiency across languages.

| Fictional question | Phase 3 output | Phase 4 output |
| --- | --- | --- |
| The company has supplied neither the report nor photos | The reply recommended asking for the report and preserving service visit dates. | The reply recalled both visits, identified the diagnostic report and photos as missing, and requested one dated written response. |
| Explain the rights, filing route and draft a refund email | The reply returned consumer guidance. | The reply provided the filing route and a separate subject, greeting, account, remedy and sign-off for the email. |
| Explain section 39(1)(c) | The reply said it could not verify the subsection. | The reply located the refund clause, explained what the Commission can order on the requisite findings and linked the clause. |

The existing local evaluation was rerun on 135 passages using MiniLM, BM25 and exact NumPy cosine search. Across the 14 labelled retrieval queries, weighted RRF had R@5 1.000, nDCG@5 0.968 and median 6.56 ms. The ten comparison labels and seven priority-question scenarios retained their previous results. Incremental verification matched full verification in each of the three rerun cases. The benchmark output is in [research results](RESULTS.md).

## Chrome and exports

Eight grouped chatbot workflows passed in Chrome with separate synthetic accounts. The citizen checks covered the full six-message warranty conversation, language and topic switching, official citations, copying, rename, search, reload, fact selection and case creation, and the exact-demo local fallback. The advocate checks covered subsection research, statutory consideration bands and limitation, a new technical finding, registered judgments, unsupported sections and cases, scope-aware case research, saving, and the notice handoff. The role-isolation check confirmed each role was denied access to the other role's chat API. A sample of 14 answer interactions had a median of 367 ms from submission to rendered text. The Chrome check used 1440, 820 and 390 px viewports and synthetic local provider-off calls.

The citizen and advocate browser regressions each passed all 14 groups, including distinct warranty, rental and official judgment maps. A concurrent API test used independent signed-in citizen and advocate clients to revoke access during answer preparation. The endpoint returned 403 and saved no research turn. TypeScript, ESLint and the Vite production build passed.

The final complete backend suite passed all 99 tests with public judgment, precedent and historical consumer statute assertions enabled. The JUnit file is `data/final-qa/ai-phase4/backend-release.xml`.

Two supplemental Chrome groups passed. They checked Hindi and Hinglish replies, a shorter follow-up, expanded filing guidance, case-linked Pune rental research after reload, and browser downloads of the approved research PDF and DOCX. The downloaded files were 54,953 and 3,448 bytes respectively.

The research memorandum test verified that a normal export was blocked before approval, that the two-page working PDF had a visible `WORKING DRAFT` label in the extracted text, and that the approved DOCX was a readable OOXML archive containing the research objective. [Export verification code](../backend/tests/test_advocate_studio.py)

Local QA artifacts are Git-ignored under `data/final-qa/ai-phase4/`.

| Artifact | Files |
| --- | --- |
| Citizen | `citizen-landing.png`, `citizen-context.png`, `citizen-email.png`, `citizen-marathi.png`, `citizen-sources.png`, `citizen-mobile.png`, `citizen-tablet.png` |
| Advocate | `advocate-landing.png`, `advocate-legal-answer.png`, `advocate-case-research.png`, `advocate-judgment.png`, `advocate-history.png`, `advocate-mobile.png` |
| Graphs | `refined-graph.png`, `advocate-phase3/warranty-graph.png`, `advocate-phase3/rental-graph.png`, `advocate-phase3/judgment-graph.png` |
| Evidence | `browser-results.json`, `browser-supplemental.json`, `chrome-answers.jsonl`, `chatbot-evaluation.json`, `approved-browser-research.pdf`, `approved-browser-research.docx`, `exports/research-memo.pdf`, `exports/research-memo.docx` |

## Remaining limits

The local service supports selected topics, statutes and reported evidence patterns. Employment, debt recovery, most criminal procedure questions, and historical CrPC sections need additional verification. Localized replies cover specific supported workflows. Equivalent professional reasoning and drafting across languages remain limited. Judgment research does not verify subsequent treatment. Voice and live response streaming were omitted. Answers render after source and scope checks. No independent professional legal assessment, formal accessibility audit, or cross-browser certification was performed.
