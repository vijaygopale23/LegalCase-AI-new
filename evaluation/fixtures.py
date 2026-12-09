from pathlib import Path

from backend.app.drafting.exports import docx_file, pdf_file

WARRANTY_ACCOUNT = """I purchased a Northstar N14 Pro laptop for ₹65,000 from MetroByte Electronics in Pune on 10 September 2026. The laptop had a stated 12-month limited warranty. Within 18 days, it started shutting down unexpectedly and experiencing charging problems.

I visited the authorized service centre on 2 October 2026 and again on 12 October 2026, but the problems remained unresolved. The initial service centre job sheet did not record visible external impact damage.

On 20 October 2026, I contacted customer support requesting proper inspection and warranty repair. On 21 October 2026, the company informed me that complimentary warranty service had not been approved because the service centre suspected possible physical damage.

On 23 October 2026, I requested the complete diagnostic report, photographs of alleged damage, the relevant warranty exclusion and a final written decision. I have not received sufficient technical evidence supporting the allegation. I want a replacement laptop or a full refund."""

RENTAL_ACCOUNT = ("I paid a rental security deposit of ₹30,000 in Pune. I moved out on 26 June 2026 and returned the keys on 30 June 2026. "
                  "The landlord retained the deposit citing painting and alleged damage. I have asked for a dated condition report and itemized invoices. "
                  "I want my security deposit returned.")

MARKER = "FICTIONAL DEMONSTRATION RECORD · FOR TESTING ONLY\n\n"
DOCUMENTS = {
    "Purchase Invoice.pdf": ("invoice", "Purchase Invoice", """Customer: Arjun Mehta (fictional)
Seller: MetroByte Electronics (fictional)
Invoice number: MB-FIC-0910
Product: Northstar N14 Pro laptop
Serial number: NS-FICTIONAL-N14-26
Purchase date: 10 September 2026
Total purchase amount: ₹65,000
The laptop has a stated 12-month limited warranty, subject to applicable terms."""),
    "Service Job Sheet.docx": ("other", "Service Job Sheet", """Device: Northstar N14 Pro laptop
Serial number: NS-FICTIONAL-N14-26
First service visit on 2 October 2026. Client reported charging problems and unexpected shutdown. No visible external impact damage was recorded.
Second service visit on 12 October 2026. Charging problems and unexpected shutdown continued. Further technical examination required.
The complete diagnostic report is not attached."""),
    "Email Conversation.txt": ("communication", "Email Conversation", """From: Arjun Mehta (fictional)
On 20 October 2026 I contacted customer support requesting warranty repair and inspection.
From: MetroByte warranty team (fictional)
On 21 October 2026 we informed the customer that complimentary warranty service was not approved because the service centre suspected possible physical damage.
From: Arjun Mehta (fictional)
On 23 October 2026 I requested the complete diagnostic report, photographs of any damage, the relevant warranty exclusion and final written decision."""),
    "Technical Diagnostic Report.pdf": ("other", "Technical Diagnostic Report", """Device: Northstar N14 Pro laptop
Serial number: NS-FICTIONAL-N14-26
A technical examination of the laptop was performed on 4 November 2026.
The reported charging malfunction was attributed to a faulty charging controller.
No internal or external physical damage was detected within the stated inspection scope.
These findings are limited to the examination performed."""),
    "Warranty Terms.txt": ("other", "Manufacturer warranty terms", """Manufacturer warranty terms (fictional)
Product: Northstar N14 Pro laptop
Serial number: NS-FICTIONAL-N14-26
The warranty lasts 12 months from the date shown on the purchase invoice.
The limited warranty covers faults in materials or manufacture.
The warranty excludes faults caused by accidental physical damage.
The provider shall repair a covered fault after inspecting the device.
Replacement may be offered if the covered defect cannot reasonably be repaired."""),
    "Rental Agreement.txt": ("agreement", "Rental Agreement", """Pune rental agreement
Landlord: Fictional Owner
Tenant: Fictional Occupant
Address: 14 Fictional Lane, Pune
The tenant shall pay a security deposit of INR 30,000.
The deposit is refundable within 20 days of key handover subject to documented repair deductions."""),
    "Deposit Receipt.txt": ("payment", "Deposit Receipt", """Deposit receipt
Property: 14 Fictional Lane, Pune
The tenant paid a security deposit of INR 30,000 on 1 March 2026.
Transaction reference: FIC-100929"""),
    "Landlord Message.txt": ("communication", "Landlord Message", """From: Fictional Owner
The landlord states the keys for 14 Fictional Lane, Pune were returned on 10 July 2026.
The landlord retained INR 8,000 for painting. The landlord claims the tenant damaged the walls."""),
    "Key Receipt.txt": ("handover", "Key Receipt", """Fictional property handover acknowledgement
Property address: 14 Fictional Lane, Pune
The keys were returned on 30 June 2026."""),
}


def generate(destination: Path):
    destination.mkdir(parents=True, exist_ok=True)
    for filename, (_, title, content) in DOCUMENTS.items():
        body = MARKER + content
        target = destination / filename
        if target.suffix == ".pdf":
            target.write_bytes(pdf_file(title, body))
        elif target.suffix == ".docx":
            target.write_bytes(docx_file(title, body))
        else:
            target.write_text(body, encoding="utf-8")
    (destination / "laptop-account.txt").write_text(WARRANTY_ACCOUNT, encoding="utf-8")
    (destination / "rental-account.txt").write_text(RENTAL_ACCOUNT, encoding="utf-8")


if __name__ == "__main__":
    generate(Path("data/final-qa/fixtures"))
