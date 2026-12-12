# LegalCase-AI examiner demo

Run `.\start.cmd` from the project directory and open `http://127.0.0.1:5173`. These are fictional local development accounts in the normal startup database. Use separate browser profiles to keep both accounts signed in.

| Portal | Account | Password |
| --- | --- | --- |
| Citizen | `citizen.presentation@example.com` | `WrrOmGw1D6wOTEknQJWKtmDe9nM` |
| Advocate | `advocate.presentation@example.com` | `3Ow_F37wRceScJ5RC_K2l2dNd9o` |

Arjun Mehta and verified Adv. Riya Sharma are based in fictional Pune records. The advocate can access the rental and laptop cases through accepted invitations, including the 12 selected documents. The citizen’s furniture case is unshared. The advocate has a separate furniture case under My Cases. Look in Client Requests for the two shared cases.

## Cases and documents

| Case | Uploaded records | Saved work |
| --- | --- | --- |
| Rental Security Deposit Recovery Dispute | Rental agreement, deposit receipt, bank transfer record, tenant handover message, refund request, landlord handover statement | Citizen refund request and preparation report. Advocate rental deposit notice. |
| Laptop Warranty Service Denial | Laptop invoice, warranty terms, service centre job sheet, warranty rejection, support correspondence, independent diagnostic report | Citizen warranty complaint, Commission complaint and preparation report. Advocate warranty consumer complaint. |
| Furniture Non-Delivery and Refund Dispute | Purchase order, payment receipt, purchase invoice, WhatsApp delivery correspondence, refund request. Both copies have their own uploaded records. | Citizen seller complaint, Commission complaint and preparation report. Advocate demand notice and case analysis report. |

Open **Messages** for the six-message rental conversation and the four-message laptop conversation. The laptop thread includes an accepted diagnostic report and a pending request for original inspection photographs. Citizen documents appear under **Drafts & Report**. Advocate documents appear in **Drafting Studio** and the corresponding **Reports & Drafts** tab. Saved reports have approved demo revisions for PDF and DOCX. Other drafts are working documents.

## Saved conversations

| Citizen Legal Aid | Advocate Legal Research |
| --- | --- |
| Demo · Rental deposit and refund request, including a follow-up | Demo · Consumer Protection Act Section 39 |
| Demo · Laptop warranty (approved fictional question), the one Gemini-assisted answer | Demo · Pune rental handover research |
| Demo · Airtel Payments Bank UPI setup | Demo · Yash Raj Films judgment |

Open **Explain this answer** on the saved laptop answer to see its recorded Gemini processing and verified source excerpts. The rental and UPI answers and all three advocate research answers use local analysis. The UPI answer addresses the ₹200 payment, failed setup and escalation using the existing grievance directory.

## 10–15 minute walkthrough

1. **Citizen, 3 minutes.** Open the rental case from **My Cases**. Use **Why this classification?**, then show Preparation and Documents. In Evidence, expand **Why this finding?** for the INR 30,000 deposit and the disputed key handover. Compare the tenant’s 30 June and landlord’s 10 July statements with the separate 26 June move-out event. In Resolution, open **Why this law?**. Open an approved report under **Drafts & Report** to show the exports.
2. **Citizen, 2 minutes.** Open the rental or laptop thread in **Messages** and show the evidence request. In **Legal Aid**, choose the approved laptop question and open **Explain this answer**. The UPI conversation is ready as a second example.
3. **Advocate, 3 minutes.** Under **Client Requests**, open the rental case. In **Evidence Analysis → Professional review**, show the handover review marked **Reconsideration requested**. Open **Case Updates** for **Changes to evidence and legal findings**. In **Mind Map**, expand **Browse branches and findings as a list**, select **Key handover date: 30 June 2026**, then open **Why are these connected?** to see the conflicting 10 July finding. In the laptop graph, open the physical damage allegation to see how the diagnostic report qualifies it. In the furniture graph, open the INR 25,000 purchase-price finding to see its invoice and receipt sources.
4. **Advocate, 2 minutes.** In **My Cases**, open the independent furniture case and choose **Investigation → What-if Analysis**. Select `The furniture was never delivered.` Paste `The furniture was delivered, but the bed and wardrobe were damaged when they arrived.` Click **Run comparison**. The observed category stays *Consumer* and the subtype changes from *Order fulfilment dispute* to *Purchase or service dispute*. The case stays intact.
5. **Advocate, 2–4 minutes.** Open **Legal Research → Demo · Consumer Protection Act Section 39 → Explain this answer → Technical details · Why this source?**. Choose the cited Section 39 passage and click **Calculate attribution**. Open **Method and ranking details** for MiniLM cosine similarity, BM25, and Weighted RRF details. Open the saved Yash Raj Films conversation for an example of judgment research.

## Optional live evidence and limitations

- `data/presentation/Optional handover scheduling email.txt` is a fictional proposed appointment. Upload it to the citizen rental case only if you want to demonstrate a new revision. It corroborates the plan and leaves the actual handover date disputed. Add the document to the existing grant if the advocate needs to see it.
- Attribution runs on demand. After restarting, calculate it again. It explains local query-to-passage similarity. The ranking details describe the attribution request’s search and may differ from those used to generate the saved answer.
- Use **Evidence** or the advocate **Evidence Analysis** for the rental dates. The citizen Overview uses an older summary that can group the 26 June move-out date with the disputed key handover. The evidence comparison correctly identifies 30 June and 10 July as the conflicting handover dates.
- The furniture payment is documented in the invoice and receipt. The existing evidence engine reports the consumer’s payment claim as unverified, so use this example to show the source records and the finding’s uncertainty.
- In the rental Legal Aid conversation, the follow-up repeats the local rental guidance. The saved refund request in **Drafts & Report** is the prepared letter to show.
- A saved report or draft is a working academic document and can contain fields requiring human review. The current What-if tool compares the actual classifier and extracted indicators. Further legal assessment still needs review.
- For development only, `.\.venv\Scripts\python.exe -m scripts.seed_presentation` can recreate the fixtures using the existing development demo administrator and academic discovery setting. The normal startup command uses the saved data without reseeding.
