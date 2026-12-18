# Questions and assumptions

## Questions submitted to SmartDocs on 16 December

The team has not responded yet. The questions below are the original submitted wording.

1. Does the council receive invoices in a single currency and tax format, or should the tool support multiple currencies and formats?
2. What information should determine whether an invoice is a duplicate? Would the combination of supplier and invoice number be sufficient, or should we also compare amounts, dates and previous payment records?
3. Should the clerk be able to correct extracted fields before approval, and should those corrections be recorded for auditing?
4. Are there any restrictions on sending invoice documents to external AI services, considering that they may contain sensitive supplier and financial information?
5. Should approval in this prototype mean marking an invoice as verified for further processing, rather than initiating an actual payment?

## Additional working questions

- Which invoice formats, languages, currencies, and maximum page counts must be supported?
- What fields and evidence must a clerk verify before approval?
- What retention, access control, audit, and privacy requirements apply to invoices?
- What does “duplicate” mean operationally, and how should suspected matches be reviewed?
- What deployment environment and PostgreSQL service will be used?
- Should partially extracted invoices remain available for manual review?
- May clerks complete unreadable fields, and which fields require explicit human confirmation?
- Do unresolved financial fields prevent approval?
- How should incomplete line-item collections be handled?
- May omitted tax, discount, or additional charges be confirmed as not applicable?
- Which currencies and monetary precision are supported?
- Are fractional quantities and high-precision unit prices expected?
- Which supplier date formats should be accepted?
- How should tax-exempt and tax-inclusive invoices be represented?
- Is supplier name sufficient for duplicate identification, or is an authoritative supplier identifier available?
- Can invoice numbers be reused across accounting periods?
- Can revised invoices or credit notes reuse invoice identities?
- Should duplicate submissions be retained for investigation?
- What invoice evidence retention periods are required?
- May approved invoices ever be reopened or amended?
- Can existing council payment history be integrated?
- Is SQL-based financial reporting or aggregation required?
- Is database-level immutable evidence enforcement required?
- Which mandatory invoice fields and currencies does the council require?
- What currency rounding rules apply?
- Are tax-inclusive invoices, line discounts or line charges supported?
- Are invoices without line items, credit notes, refunds, negative amounts or zero-value invoices acceptable?
- What rules apply to future invoice dates and due dates?
- Which warnings require acknowledgement or escalation?
- Must every financially relevant field be explicitly confirmed by a clerk?
- Are authoritative purchase orders or supplier records available?
- How should clerk corrections be checked against original supplier evidence?

## Unanswered requirements

These questions have not been answered; none of the following are confirmed council policies.

## Working assumptions

- A 10 MB upload limit is provisional for development only.
- SQLite is for local development; PostgreSQL is intended for deployment.
- Human approval before any approval workflow is our workflow interpretation and prototype design decision; it is not a confirmed council policy absent a customer answer.
- No payment initiation is an explicit prototype scope decision; it is not represented as a confirmed council policy.
- Phase 2 keeps partial extraction available as data for review, but no application workflow is implemented.
- Missing/unreadable fields map to unresolved review status. Successful extraction maps to unreviewed, never confirmed.
- Incomplete line-item collections remain visibly partial and retain malformed item placeholders.
- A clerk may only mark a missing charge not applicable with an explicit reason; no default zero is implied.
- Decimal representation preserves supplied precision; no currency-specific rounding policy is assumed.
- ISO date strings are used by the prototype; supplier locale formats are not inferred.
- Tax treatment is recorded as extracted data only; no tax-exemption or tax-inclusive calculation policy is assumed.
- Use synthetic invoice information only in this prototype. Production retention of raw AI responses requires an approved privacy and retention policy.
- Conservative supplier-name normalization is an MVP assumption, not an authoritative supplier identity policy.
- Duplicate submissions are retained as records for investigation; only duplicate approvals within InvoiceGuard are constrained. External payment history is not connected.
- SQLite timestamps may be returned without timezone information; naive persisted timestamps are interpreted as UTC.
- Canonical total text is intended for exact equality and search only, not database financial aggregation or range ordering.
- Phase 4 assumes ordinary tax-exclusive invoices in INR, USD, EUR or GBP, with absolute tolerance 0.01. These are provisional MVP choices pending council confirmation.
- Financial readiness requires reviewed mandatory values and resolved financial components. Optional charges may be explicitly confirmed non-applicable with a reason.
- Unsupported structures cannot always be identified from current fields. No currency conversion, credit note handling or automatic correction is implemented.

## Phase 5 unanswered questions

- Are authoritative supplier IDs or tax registration identifiers available?
- Can suppliers reuse invoice numbers across accounting periods?
- How should revised invoices and credit notes be identified?
- Can legitimate invoices share supplier, date, currency and total?
- How should matching drafts be resolved, and who may acknowledge possible duplicates?
- What acknowledgement reasons and audit records are required?
- Can existing approved invoice history or actual payment history be integrated?
- May approved records be reopened or superseded?
- How long should duplicate and failed submissions be retained?

The MVP uses supplier names and exact normalized invoice numbers. Identity matches across accounting years require investigation. Possible matches can be false positives and cannot establish whether a payment occurred. These are working assumptions pending council answers.

## Phase 6 questions for the council

- May invoices be sent to an external AI provider? Which providers and service plans are acceptable?
- What data residency, retention and deletion requirements apply to documents, responses and provider processing?
- Which invoice languages, document formats, sizes and page counts must be supported?
- How should multiple invoices in one file and password-protected documents be handled?
- What extraction accuracy, evidence excerpts and page references are required?
- What should staff do with unreadable or ambiguous fields, and which fields require independent human verification?
- What extraction latency and provider availability are acceptable?

The prototype assumes PDF, PNG and JPEG, a provisional 10 MiB limit and human verification of extracted evidence. These are working assumptions pending council confirmation. Live testing uses synthetic invoices only. Provider-generated evidence is unverified.

## Phase 7 questions for the council

- Who may review, approve, discard and acknowledge possible duplicates? Must reviewers and approvers be different people?
- What investigation evidence and acknowledgement retention are required?
- May any financial warnings be acknowledged under council policy, including a missing due date?
- May approved invoices be reopened or superseded? How should supplier corrections and credit notes be handled?
- How long must original documents and review records be retained?
- Can supplier identities and external payment history be integrated?
- What concurrent editing behavior is expected for multiple clerks?
- What authentication, role authorization, upload limits and quota controls are required?

The prototype allows only heuristic duplicate acknowledgements, treats financial warnings conservatively and retains no uploaded document bytes. These are provisional choices pending council answers. A reselected document must match the stored hash before being shown as original evidence. Public uploads could exhaust provider quota, so production access and rate controls are required.

## Phase 9 usability questions

- Which discard categories and supporting evidence should the council require?
- What evidence is sufficient to confirm non-applicability with a supplier, particularly for tax?
- Which invoice layouts and multi-page extraction quality targets should be supported?

The reason options are prototype review aids pending council confirmation. A missing printed tax value does not establish tax exemption. The clerk must explicitly decide after examining the original and any supporting information.

## Extended verification questions

- What independent document-type evidence is required before approval, and how should quotations, delivery notes and credit notes be routed?
- What source evidence resolves ambiguous dates and unreadable fields?
- What precision and rounding rules should apply to fractional quantities and non-GBP invoices?
- What provider quota and test budget are authorized for live layout verification?

The prototype relies on truthful human confirmation of document type. It has no independent document classifier. The existing tolerance and supported currencies remain provisional.

## Phase 10A follow-up questions

- What independent document-type verification should be required for quotations and credit notes?
- How should clerks obtain reliable evidence for fields that appear blurred or unreadable?
- What provider availability and retry policy should apply after repeated 503 responses?

These remain open requirements. The live quotation produced partial invoice-shaped data, and the blurred image produced two overconfident values. Human verification prevented approval in these tests. Current project quota was not independently available.
## Phase 10B — Open release decisions

- Confirm Vercel Hobby eligibility for this personal take-home demonstration and approve the proposed reviewer invitation/session design.
- Confirm whether the demo should use labelled offline synthetic examples exclusively. No further live Gemini requests are authorized.
- Confirm retention and reviewer isolation requirements before hosting any records. PostgreSQL runtime verification and a migration plan remain pending.
## Phase 10B security follow-up

- Who should own a production invoice workspace and how should council-wide duplicate detection be authorized?
- What retention and deletion policy should apply to expired demo workspaces?
- Should reviewer access eventually require individual identities and revocation?
- Confirm hosted PostgreSQL runtime, ingress TLS configuration and upstream traffic limits before release. Live extraction remains disabled until separately authorized.
