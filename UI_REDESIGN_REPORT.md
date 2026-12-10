# LegalCase-AI UI redevelopment

The `ui-redesign` branch gives the public site, citizen portal, advocate portal and administration a shared navy and blue identity. The homepage uses a fictional receipt to show how a finding connects to a source. Inside the portals, users work with their existing records, review controls and permissions. The production changes are in the frontend. One backend test fixture was corrected to select the registered rental statute by key.

## Visual comparison

The four frames show the homepage, citizen dashboard, advocate dashboard and citizen registration using fictional QA records.

**Before**

![Baseline homepage, two dashboards and citizen registration](evaluation/ui-redesign/before.webp)

**After**

![Redesigned homepage, two dashboards and citizen registration](evaluation/ui-redesign/after.webp)

Full-resolution route captures and populated interaction states are available locally in [the visual QA workspace](data/ui-review/). The baseline and first comparison each cover 41 routes at 1440, 820 and 390 CSS pixels.

![Mobile evidence map and connection list, tablet Legal Aid and Drafting Studio](evaluation/ui-redesign/responsive.webp)

## Design and motion

| Role | Treatment |
| --- | --- |
| Brand | Midnight navy `#0F172A`, electric blue `#2563EB`, light blue `#60A5FA` and deep navy `#172554` |
| Surfaces and reading | Slate `#F1F5F9`, white `#FFFFFF`, ink `#0F172A`, secondary slate `#64748B`, darker body copy `#475569`, borders `#E2E8F0` and highlights `#DBEAFE` |
| Type | Local Manrope headings and Inter reading text. The hero and document previews also use a system serif. System fallbacks handle scripts outside the bundled Latin font subsets. |
| Structure | A sticky public masthead, navy portal navigation, white reading surfaces, blue active states, document-like evidence panels and restrained shadows |
| Motion | One-shot headline and paper reveals, scroll-linked hero depth, section reveals, image masking, expandable workflows, focus and press feedback, loading indicators, conversation entrances and graph viewport fitting |
| Accessibility | Native links, buttons, form validation, dialogs and disclosures. Visible focus, scrollable evidence tables and case tabs, reduced-motion overrides, graph controls and a text alternative for relationships |

Shared tokens and controls live in [design.css](frontend/src/design.css). Public compositions and the local motion rules live in [landing.css](frontend/src/landing.css). Lazy-loaded workspaces retain their component-specific layout rules.

## Public workflow follow-up

Both public guides highlight numbered stages as they cross the reading area. A reader can still open a specific stage with Enter and keep its explanation open while scrolling. Selecting a source in the evidence illustration traces its connection. Section navigation follows reading position in both directions. Feature links enter in short staggered groups. Reduced motion leaves all controls immediately usable.

Chromium exercised these changes at 1440, 820 and 390 pixels. The focused check also audited six accessibility rules on the homepage at each width. [Focused browser results](data/ui-review/completion-runs/guide-final.json)

![Citizen workflow at three widths](evaluation/ui-redesign/workflow-guides.webp)

Visitors can now switch between Preparation and Evidence in the citizen guide and between Mind Map and Evidence Matrix in the advocate guide. The four local WebP previews are cropped from browser captures of the fictional laptop case. Captions describe what the screens show, reserve enough space for either view, and remain readable at mobile widths. The combined images occupy about 142 KiB and load lazily.

Keyboard switching, stable frame height, reduced motion and mobile navigation focus passed at all applicable widths. The mobile menu moves focus to the selected section when it closes. The capture includes the second view after switching in each role. [Preview verification](data/ui-review/completion-runs/preview.json)

![Workspace previews on desktop, tablet and mobile](evaluation/ui-redesign/workspace-previews.webp)

## Page inventory

| Audience | Pages and interactions |
| --- | --- |
| Public | Sticky navigation, role-specific login choices, mobile menu, illustrated hero, interactive evidence map, six feature links, separate eight-stage citizen and nine-stage advocate guides with switchable screenshots, privacy questions, registration actions and footer |
| Authentication | Citizen and advocate login and registration, administrator login, split-screen composition, password visibility, required fields, validation feedback and verification information |
| Citizen | Dashboard, My Cases, four-step New Case, edit case, Legal Aid, Find an Advocate, Messages, Settings, the legacy assistant and the document decoder |
| Citizen case | Overview, Preparation, Documents, Evidence, Resolution, Drafts & Report and Case Updates. The design covers the readiness meter, uploads, source readings, evidence tables, milestones, document review and invitation threads. |
| Advocate | Dashboard and case counts, My Cases, New Case, edit case, Client Requests, Messages, Legal Research, Drafting Studio and Settings |
| Advocate case | Overview, Documents, Evidence Analysis, Mind Map, Investigation, Reports & Drafts and Case Updates. The map uses a navy root, category rails, typed relationships, source details, filtering, fullscreen controls and scoped PNG export. |
| Conversations and drafting | Conversation history, suggestions, transcripts, cited-source drawers, composers, attachments, template search, editing, autosave, approval, PDF preview and export |
| Administration and shared states | Verification queue and decisions, account navigation, unavailable route, confirmations, errors, loading, notices and empty states |

![Populated chatbot sources, research answer, message attachment and draft editor](evaluation/ui-redesign/workflows.webp)

## References and asset rights

| Reference or asset | Use in the implementation |
| --- | --- |
| [React Bits Blur Text](https://reactbits.dev/text-animations/blur-text) | Inspired the independently written blur-to-clear heading and intersection-triggered reveal. The catalogue source uses [MIT with Commons Clause](https://github.com/DavidHDev/react-bits/blob/main/LICENSE.md). |
| [Watermelon UI dashboards](https://ui.watermelon.sh/dashboards) | The responsive sidebar, work queue and summary arrangement informed the portal layout. The catalogue identifies its dashboard templates as MIT licensed. |
| [MotionSite](https://motionsite.ai/) | Reviewed the public motion gallery for hero sequencing. The local composition uses the case receipt and retained courthouse asset. |
| [Animmaster scroll gallery](https://animmasterlib.dev/scroll) | Reviewed scroll and reveal techniques. Scroll-linked CSS and the still reduced-motion presentation were implemented locally. |
| [GetLayers Relay](https://www.getlayers.ai/layer/relay) | The public workflow-preview composition informed the document-to-finding illustration. |
| Typography | Inter and Manrope ship locally under the SIL Open Font License. Notices accompany the binaries. [Inter notice](frontend/public/fonts/inter-OFL.txt) · [Manrope notice](frontend/public/fonts/manrope-OFL.txt) |
| Illustrations and photography | Project-authored receipt, evidence diagram and favicon. The project’s existing generated fictional courthouse and a new generated fictional consultation photograph are served locally as WebP. |
| Existing components | Lucide React uses ISC with the included Feather MIT attribution. React Flow uses MIT. Their installed notices remain in the respective packages. |

All catalogue adaptations use project-authored React and CSS. The design uses the existing dependencies and local assets.

## Validation and measurements

- **111 backend tests passed again**, with zero failures, errors or skips. The earlier run exposed an order-dependent citation fixture and a cancellation timeout under load. The fixture now identifies the rental statute explicitly. The cancellation test passed in isolation and in both full verification runs. TypeScript, ESLint and the Vite production build passed. [Final backend test results](data/ui-review/preview-backend.xml)

- After visual review, 21 focused viewport checks covered the compressed connection row, graph centering after resize, tablet chat width and updated drafting and dashboard layouts. Both tablet chat stages used over 90% of their available conversation workspace. [Focused measurements](data/ui-review/final-views/views.json)
- A first axe-core pass found blue text on a pale blue selection at 4.23:1. The selected and informational text now uses a darker blue. Nine targeted rules for text contrast, names, labels, ARIA, images, page titles and nested controls reported zero violations on 41 desktop and 41 mobile route states. The mobile sweep also recorded zero console errors or uncaught exceptions. [Desktop audit](data/ui-review/axe.json) · [Mobile audit](data/ui-review/axe-mobile.json)

- Each of the 123 initial redesigned views passed the checks for page-level horizontal overflow, failed image loads and unnamed controls of the audited types. The original 820-pixel Evidence Analysis view had an 81-pixel overflow. Desktop, tablet and phone contact sheets were inspected, together with selected populated workflow screenshots. [Baseline measurements](data/ui-review/before/views.json) · [Redesigned measurements](data/ui-review/after/views.json)
- The final build repeated the 123-view sweep at 1440, 820 and 390 pixels. All views passed the overflow, image and control-name checks. The repeated nine-rule desktop and mobile audits reported zero violations across 82 route states. The final mobile sweep recorded zero console errors or uncaught exceptions. [Final route captures](data/ui-review/completion-runs/screens/) · [Desktop audit](data/ui-review/completion-runs/axe.json) · [Mobile audit](data/ui-review/completion-runs/axe-mobile.json)
- Chromium exercised both workflow guides, evidence-node selection, privacy disclosure, mobile navigation, role-specific login, password visibility and native form validation. The hero changed scale at scroll offsets of 0, 240 and 510 pixels. With reduced motion enabled, the hero had no transform and the page reported zero running animations. [Interaction records](data/ui-review/completion-runs/interactions.json)
- A cold-cache local production-preview sample measured first contentful paint and largest contentful paint at **0.82 s**, cumulative layout shift at **0.0045**, and **788,349 bytes** in encoded subresources. The test proxy served local files without transport compression. The observed page made zero external resource requests and reported zero uncaught page errors. This is one desktop lab sample. [Measurement](data/ui-review/completion-runs/interactions.json)
- Three additional cold-cache loads at each of 1440 and 390 pixels measured median largest contentful paint at **540 ms** and **464 ms** respectively. The initial view made zero requests for preview images and zero external resource requests in all six runs. These are local Chromium measurements with an emulated mobile viewport. [Performance runs](data/ui-review/completion-runs/performance.json)
- All 52 established workflow groups passed again. They include 14 citizen, 14 advocate, 10 conversation, 6 discovery and collaboration, 5 drafting, 2 administration and lifecycle, and 1 case-conversion group. They exercise uploads, source references, scoped sharing, revocation, graph export, approved PDF/DOCX downloads and paginated preview. [Local workflow evidence](data/ui-review/completion-runs/)
- The public retrieval benchmark ran again against 138 registered passages with exact NumPy search. Weighted hybrid retrieval returned recall@5 of 1.000 and nDCG@5 of 0.968 across 14 labelled queries. [Evaluation results](evaluation/RESULTS.md)

## Running locally

The Windows launcher served this checkout on port 5181 with its API on port 8081 during the final run. Another checkout occupied the default ports. Chromium used each role’s normal sign-in form and confirmed three accessible cases for the populated citizen account and six for the populated advocate account. Mutating browser acceptance runs used a separate QA database. [Local sign-in verification](data/ui-review/completion-runs/normal-site.json)

From the project root on Windows, run `.\start.cmd` and open the URL printed in the terminal. The default website port is 5173. When the ports are occupied, set `LEGALCASE_FRONTEND_PORT` and `LEGALCASE_API_PORT` before launching. A fresh checkout first needs `.\setup.cmd`. [Windows instructions](README.md) · [Local demo accounts](data/final-qa/comprehensive/local-demo-accounts.md)

## Remaining limits

The visual audit covers Chromium on Windows with emulated viewport widths. Independent assistive-technology testing, physical-device and other-browser evaluation, and independent legal and language review remain open. The earlier findings on answer specificity and document layout remain recorded in [the comprehensive QA report](FINAL_QA_REPORT.md).

