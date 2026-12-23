# Finance rules and their sources

InvoiceMatch works on simulated data and is a learning project. It is not tax advice.

Every rule the engine uses is listed here with its source. Official pages were read on 24 December 2026.
"Confirmed" means the rule was read in the official text itself, not in a blog.

## 1. The four documents

| Document | Who creates it | The question it answers |
|---|---|---|
| Purchase order (PO) | The buyer | What did we agree to buy, and at what price? |
| Goods receipt (GRN) | The buyer's warehouse | What actually arrived? |
| Invoice | The supplier | What are we being asked to pay? |
| GSTR-2B | The GST portal, from supplier filings | Has the supplier reported this invoice, so that we can claim the tax back? |

Three-way matching compares the first three. It protects the payment.
The GSTR-2B check is separate. It protects the tax credit.

## 2. Confirmed rules

| Rule | How InvoiceMatch uses it | Source |
|---|---|---|
| An invoice number has at most 16 characters, uses letters, digits, `-` and `/`, and is unique for a financial year | Number validation. A duplicate means the same supplier, same number and same financial year | [CGST Rule 46(b)][rule46] |
| A tax invoice shows HSN code, quantity, taxable value, tax rate, tax amount, place of supply (for inter-State supply) and whether reverse charge applies | The invoice schema | [CGST Rule 46][rule46] |
| A GSTIN is 2 characters for the State, 10 for the PAN or TAN, 2 for the entity and 1 checksum | GSTIN format validation | [CGST Rule 10(1)][rule10] |
| Goods supplied where the supplier and the place of supply are in the same State are an intra-State supply, with listed exceptions such as SEZ supplies | Decides which tax heads to expect | [IGST Act, section 8][igst8] |
| Central tax is charged on intra-State supplies. Integrated tax is charged on inter-State supplies | Same State: CGST + SGST. Different State: IGST | [CGST Act, section 9][cgst9], [IGST Act, section 5][igst5] |
| Input tax credit needs the invoice, receipt of the goods, and the supplier having reported the invoice, among other conditions | The reason for checking receipts and GSTR-2B | [CGST Act, section 16(2)][sec16] |
| No credit unless the supplier furnished the invoice in GSTR-1 or IFF **and** it was communicated to the buyer in GSTR-2B | The "missing from GSTR-2B" exception | [CGST Rule 36(4)][rule36] |
| GSTR-2B for a month is generated on the 14th of the next month and is a static statement | Decides whether an invoice is missing or simply not due yet | [GSTR-2B FAQ][faq2b], [GSTR-2B advisory][advisory] |
| For monthly filers it covers documents filed from the 12th of the month to the 11th of the next month. For quarterly filers and IFF, the 14th to the 13th | Same as above | [GSTR-2B FAQ][faq2b] |
| An invoice appears in the next open GSTR-2B after the supplier files, whatever the invoice date | A late filing appears in a later month, so "missing" can fix itself | [GSTR-2B FAQ][faq2b] |
| ITC is shown as "not available" when the section 16(4) time limit has passed, or when supplier and place of supply share a State and the buyer is in another | A matched GSTR-2B row can still mean no credit | [GSTR-2B FAQ][faq2b], [Notification 82/2020][n82] |
| Buyers should reconcile GSTR-2B with their own books and must not claim credit twice for one document | The purpose of the app | [GSTR-2B FAQ][faq2b] |
| Credit cannot be taken after 30 November following the end of the financial year, or after the annual return if that is earlier | Used in explanations only | [CGST Act, section 16(4)][sec16] |
| Since October 2024 buyers can accept, reject or keep invoices pending in the Invoice Management System. No action counts as accepted | Background only. Version 1 does not model it | [IMS FAQ][ims] |
| Amounts payable under the Act are rounded to the nearest rupee | Explains why small rounding differences are normal | [CGST Act, section 170][sec170] |
| The main GST rates are 5% (merit), 18% (standard) and 40% (special de-merit) | The allowed-rate list in configuration | [PIB release on the 56th GST Council meeting][pib56], [PIB FAQ naming Notification 9/2025][pibfaq] |

The State codes used in the simulated data and in `config/states.toml` come from the
[e-invoice portal master codes][states]. The codes for other countries (96 and 99) are left out.
The items, HSN codes and the rate given to each item are illustrative, not classification advice.

## 3. How the government's own tool matches

GSTN publishes an offline tool that matches GSTR-2B against a purchase register. Its manual defines the
categories below, and our GSTR-2B check follows the same idea.
Source: [GSTN Matching Offline Tool manual][mtool], FAQ 23 to 26.

| Category | Meaning |
|---|---|
| Exact | All 7 agree: GSTIN, document type, document number, document date, taxable value, total tax, tax by head |
| Partial | GSTIN and document type agree, and exactly one of the other five differs |
| Probable | Only the GSTIN or the document type differs |
| Unmatched | GSTIN, type, number and date agree, but values differ by more than the tolerance |
| In GSTR-2B only, or in the purchase register only | No counterpart found |

Two details matter for our design:

- The tolerance can be set from 0 to 10 and applies to **each tax head separately**, not to the total.
- "Approximation logic" on document numbers is an **optional** step. It is not the default.

## 4. Choices that are ours, not law

These live in configuration and can be changed without touching code.

| Setting | Starting value | Why |
|---|---|---|
| Tax tolerance, per head | ₹1.00 | Covers rounding. Well inside the 0 to 10 range of the GSTN tool |
| Unit price tolerance | 0.5%, and at most ₹100 per invoice in total | The cap stops many small overcharges from slipping through together |
| Quantity tolerance | 0 | Goods are counted, not estimated |
| Invoice total tolerance | ₹1.00 | Suppliers often round the final total |

The starting values are estimates. Phase 2 tunes them on development seeds only.

## 5. Not confirmed

The proposals below were accepted on 24 December 2026.

| Item | What was found | Proposal |
|---|---|---|
| Exact column headings in the GSTR-2B Excel download | The file needs a GST portal login. Official pages confirm the fields we need (GSTIN, document type, number, date, taxable value, tax by head, reverse charge, filing date, ITC availability) but not the exact headings | Use our own headings and label the layout "simulated". Replace them if someone supplies a real header row |
| GSTIN checksum calculation | Rule 10 says a checksum exists. No official page found gives the formula, and unofficial sources disagree with each other | Check the format only. Do not reject a GSTIN because of its checksum |
| The letter `Z` in position 14 | Common in practice, but Rule 10 only says "two characters for the entity code" | Do not enforce it |
| Changes to rate schedules after September 2025 | Secondary sources report 2026 amendments. The notifications themselves were not read | Never decide which rate a product should carry. Only compare the invoice with the purchase order and with the allowed-rate list |

## 6. Left out of version 1

Credit and debit notes, reverse charge, imports, input service distributors, e-commerce operators, SEZ supplies,
TDS, the 180-day payment rule and IMS actions. A row marked reverse charge goes to a person and is never
cleared automatically. A GSTR-2B row whose document type is not an invoice is set aside when the file is read.

Section 16(2) also says that when goods on one invoice arrive in lots, credit is available only on the last lot.
Version 1 checks quantities against receipts but does not decide when credit may be claimed.

[states]: https://einvoice1.gst.gov.in/Others/MasterCodes
[rule46]: https://taxinformation.cbic.gov.in/content/html/tax_repository/gst/rules/cgst_rules/active/chapter6/rule46_v1.00.html
[rule10]: https://taxinformation.cbic.gov.in/content/html/tax_repository/gst/rules/cgst_rules/active/chapter3/rule10_v1.00.html
[rule36]: https://taxinformation.cbic.gov.in/content/html/tax_repository/gst/rules/cgst_rules/active/chapter5/rule36_v1.00.html
[sec16]: https://taxinformation.cbic.gov.in/content/html/tax_repository/gst/acts/2017_CGST_act/active/chapter5/section16_v1.00.html
[sec170]: https://taxinformation.cbic.gov.in/content/html/tax_repository/gst/acts/2017_CGST_act/active/chapter21/section170_v1.00.html
[cgst9]: https://taxinformation.cbic.gov.in/content/html/tax_repository/gst/acts/2017_CGST_act/active/chapter3/section9_v1.00.html
[igst5]: https://taxinformation.cbic.gov.in/content/html/tax_repository/gst/acts/2017_IGST_Act/active/chapteriii/section5_v1.00.html
[igst8]: https://taxinformation.cbic.gov.in/content/html/tax_repository/gst/acts/2017_IGST_Act/active/chapteriv/section8_v1.00.html
[faq2b]: https://tutorial.gst.gov.in/userguide/returns/FAQ_gstr2b.htm
[advisory]: https://tutorial.gst.gov.in/offlineutilities/returns/GSTR2B/GSTR-2B_Advisory.pdf
[n82]: https://gstcouncil.gov.in/sites/default/files/2024-05/notfctn-82-central-tax-english-2020.pdf
[ims]: https://tutorial.gst.gov.in/userguide/returns/FAQ_IMS_Dashboard.htm
[mtool]: https://tutorial.gst.gov.in/downloads/matchingtool.pdf
[pib56]: https://www.pib.gov.in/PressReleasePage.aspx?PRID=2163555
[pibfaq]: https://www.pib.gov.in/PressReleasePage.aspx?PRID=2168426
