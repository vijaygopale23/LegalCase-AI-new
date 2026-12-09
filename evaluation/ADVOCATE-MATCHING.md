# LegalCase-AI academic advocate matching

## Regulatory review

Sources were checked on 9 December 2026. Section 49(1)(c) of the Advocates Act authorizes professional-conduct rules. Section 35 addresses disciplinary proceedings for misconduct. BCI Rule 36 restricts direct and indirect advertising and solicitation. Rule 37 restricts allowing one's professional name or services to enable unauthorized practice by a lay agency. The website-information exception covers a limited schedule of particulars, with conditions. It does not establish permission to rank practitioners or operate a referral platform. [Advocates Act](https://www.indiacode.nic.in/indiacode/handle/123456789/1631?view_type=browse) · [BCI professional standards](https://www.barcouncilofindia.org/info/rules-on-professional-standards) · [Delhi High Court publication of the BCI conduct rules](https://delhihighcourt.nic.in/files/2024-04/courtrulefile_x09d4f6e.pdf#page=1)

The Madras High Court considered online solicitation and intermediaries in *P. N. Vignesh*, 2024:MHC:2515, on 3 July 2024. The Ministry's parliamentary reply described the BCI directives of 8 July 2024 and reaffirmed the Rule 36 restriction on online solicitation. The Supreme Court listed the Justdial challenge on 14 August 2024. The recorded order issued notice in SLP(C) No. 17844/2024. The legal status of a particular real-world intermediary still requires independent review, including any subsequent orders. [Madras High Court judgment copy](https://www.verdictum.in/pdf_upload/mrpnvignesh-v-the-chairman-and-members-of-the-bar-council-1635736.pdf) · [Lok Sabha response](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2043470&lang=2&reg=48) · [Supreme Court cause list](https://api.sci.gov.in/jonew/cl/2024-08-14/M_J_2.pdf#page=34) · [Supreme Court order copy](https://www.casemine.com/judgement/in/66c427e2a1e6a064f4ef403d)

The Himachal Pradesh State Bar Council also publishes the 2026 BCI circular and forwarding materials on digital conduct, confidentiality and professional responsibility. LegalCase-AI keeps the directory disabled by default, hard-disables it in production, requires a seeded fictional citizen and includes only seeded fictional advocates. Private invitations to known participants and Legal Aid remain available. [State Bar Council bulletin](https://hpbarcouncil.in/announcements)

## Matching and eligibility

A citizen chooses an owned case. The existing matter classifier identifies a primary and, where supported, related area. Only bounded local topic labels go to the MiniLM encoder. The score uses practice-area fit at 0.40, issue similarity at 0.25, location or jurisdiction at 0.15, language at 0.10 and declared availability at 0.10. The taxonomy and terms provide a deterministic local fallback. Availability is an eligibility gate, so its contribution is constant among ranked profiles. Equal scores use professional name and fixture ID. Explanations name exact or related practice, listed expertise, and known location or language matches. Missing signals receive zero contribution.

The demo roster covers consumer, rental, contract, employment, property, recovery, family and civil practice. A pending fictional profile is excluded, and an unavailable profile can appear in the separate availability filter without an enabled Connect control. Ordinary accounts and production profiles are omitted by server-side checks. Directory responses omit contact, enrolment and verification material. Profile qualifications and expertise are declarations. Local review does not represent Bar Council verification. [Matching code](../backend/app/intelligence/advocate_matching.py) · [API](../backend/app/api/discovery.py)

## Reproducible evaluation

Run `python -m evaluation.advocate_matching`. Eight labelled case descriptions use the same fictional roster, with six cases containing relevant profiles and two testing ambiguous or unavailable coverage. Metrics below average the six scored cases. The two empty-label cases are checked separately. The evaluator checks tie stability with reversed input and excludes pending and unavailable fixtures. It checks selected explanations against profile fields. Latency is warm local scoring, excluding HTTP, SQLite and model initialization.

| Method | P@3 | R@3 | MRR | nDCG@3 | Median ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Unranked eligible profiles | 0.333 | 0.472 | 0.486 | 0.384 | 0.21 |
| Category only | 0.556 | 0.861 | 0.917 | 0.788 | 0.21 |
| MiniLM similarity only | 0.611 | 0.944 | 0.917 | 0.889 | 14.92 |
| Multifactor | 0.667 | 1.000 | 1.000 | 0.995 | 12.90 |

These hand-labelled fictional cases measure relevance to stated practice and expertise. They cannot estimate advocate quality, case outcomes, or real-world population performance. The test roster is shared across methods, and a separate held-out advocate roster and an independent reviewer remain open. [Labels](advocate-matching-labels.json) · [Evaluator](advocate_matching.py)

Chrome verification used independent signed-in sessions on the production bundle. The laptop case led with consumer and warranty expertise, switching to the rental case changed the top result, and the profile, filter and unavailable results were exercised. The fictional directory response was separately tested with discovery disabled. Local captures and raw output are under `data/final-qa/phase6/`, including `discovery.png`, `profile.png`, `mobile-discovery.png` and `matching-results.json`.
