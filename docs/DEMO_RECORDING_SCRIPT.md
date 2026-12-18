# InvoiceGuard demo recording guide

Aim for 4–5 minutes. Use the wording as a guide and speak naturally.

## Before recording

- Open [InvoiceGuard](https://invoice-guard-lac.vercel.app/) and sign in privately. Start recording after sign-in so the access code never appears.
- Keep this browser tab open without refreshing. A refresh requires another login and creates a separate workspace.
- Open [the saved live SYN-007 screenshot](phase10a/SYN-007-review-before.png) in a separate image preview, plus [the live report](PHASE10A_LIVE_REPORT.md) for reference. Close any files or notifications containing private information.
- Use **prepared synthetic examples** in the hosted app. No upload or live Gemini request is needed. Rehearse the field confirmations and allow time to expand both line items. If you prepare a partially reviewed draft beforehand, reopen it from **All invoices** in the same session and say you prepared those confirmations earlier.

## 0:00–0:40 — The council's problem

**Screen:** Hosted Overview.

**Say:** “A council might receive an invoice with a wrong total, or the same invoice twice. A clerk needs to catch that before approving it. I built InvoiceGuard to bring the document and the review together, and to make the reasons for blocking approval clear. Approval here records a decision. It never sends a payment.”

## 0:40–1:10 — Design in one sentence

**Screen:** Choose **Upload invoice**. Point to **Prepared synthetic examples**.

**Say:** “I separated three jobs. AI can suggest what the document says. The application checks the amounts and duplicate signals consistently. A person verifies the evidence and makes the approval decision. These buttons use prepared data for a reliable demo; they do not call Gemini.”

## 1:10–2:35 — Review and approve

**Screen and actions:** Select **Valid invoice**. In the review workspace, show the original document and supplier and invoice number. Compare a field with the original and select **Confirm**. Expand both line items, compare quantity, price and printed amount, and confirm the remaining fields individually. Select **Save & validate**. When **Ready for approval** appears, select **Approve invoice**, read and check the document-verification statement, then select **Confirm approval**. Show the approved state.

**Say:** “This is the clean example. I can compare the original with the proposed values before confirming them. The lines add to 500, tax is 100, and the total is 600 pounds. I’m confirming the printed values here. The server decides whether the record is ready, and I still have to confirm that the document is an invoice before approval.”

If using a prepared draft, say which fields were confirmed during rehearsal. Do not imply that the app automatically confirms them.

## 2:35–3:15 — Incorrect arithmetic

**Screen and actions:** Choose **Upload invoice** → **Incorrect calculation**. Show **Incorrect line item amount**, expected GBP 750 and actual GBP 700. Select **Validate** and show **Blocked** and the disabled approval button.

**Say:** “Here the supplier printed 700 for three items at 250 each. The calculation gives 750. We keep the printed 700 as evidence and flag the difference. I wouldn’t change the supplier’s amount just to make the numbers work.”

## 3:15–3:50 — Duplicate prevention

**Screen and actions:** In the same session choose **Upload invoice** → **Duplicate invoice**. Show **Invoice already approved**, select **Validate**, and point to **Blocked**. Optionally open **Missing information** and show its blocked readiness if time allows.

**Say:** “I approved the valid example earlier in this session. Loading its duplicate now shows the existing approval and blocks another one. The demo history is scoped to this session, so this does not yet check every invoice across the council. Missing information also needs a person to resolve it.”

## 3:50–4:25 — Actual AI evidence

**Screen:** Switch to the saved SYN-007 live screenshot in the image preview. Refer to the saved [field audit](phase10a/FIELD_AUDIT.md) if useful. Return to the hosted app afterward.

**Say:** “This screenshot is from a real earlier Gemini upload, using a synthetic invoice. The saved comparison matched 22 fields and three line items against the prepared ground truth. That’s one tested example. The screens I just used were prepared demonstrations, and I haven’t made a live request during this recording.”

## 4:25–4:55 — Limitations and close

**Screen:** Return to the approved or blocked review screen.

**Say:** “The live tests also had two provider failures. On a blurred document the model supplied a number and total that should have remained unreadable. We left them unconfirmed. A quotation also produced invoice-shaped data, so document-type confirmation matters. Next I’d improve classification and connect a council-wide supplier and duplicate history. The prototype shows where human review and predictable checks help, while keeping payment outside its scope.”

## Recording reminders

- Keep the explanation focused on the decision the clerk can make. Skip technical codes unless asked.
- Never show the access code, API key, private environment files or real invoices.
- If a free service is cold-starting, wait before recording. Keep the final recording within 3–5 minutes.
