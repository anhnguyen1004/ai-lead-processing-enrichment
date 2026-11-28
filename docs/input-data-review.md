# Review of Project 1 Input Datasets

## Overall Assessment

The current input datasets are strong enough to begin MVP implementation. They cover a useful mix of normal records, data-quality problems, duplicate scenarios, schema variations, parsing issues, recovery cases, and AI-related edge cases.

**Overall assessment: 8.5/10 for an initial portfolio MVP dataset.**

No additional data generation is necessary right now. The priority should be to refine the business rules and define expected outcomes for each scenario before implementation.

---

## 1. Dataset Inventory and Intended Use

| Dataset | Purpose | Recommended Layer |
|---|---|---|
| `leads.csv` | Main dataset containing normal records and edge cases | Integration |
| `leads_labels.csv` | Separate ground-truth/scenario reference for evaluation | Evaluation only |
| `leads_alias_headers.csv` | Header aliases, casing/spacing/BOM variations, and unexpected columns | Ingestion |
| `leads_missing_email_column.csv` | File-level schema failure: required column is absent | Ingestion |
| `leads_malformed_rows.csv` | Malformed rows, blank rows, and mixed valid/invalid parsing cases | Parsing resilience |
| `leads_corrected.csv` | Corrected records used to test recovery and reprocessing | Integration/recovery |

### Important separation

`leads_labels.csv` should **not** be supplied to the processing pipeline or LLM. It is an independent evaluation reference used after processing:

1. Process the input dataset.
2. Compare actual output with expected labels.
3. Calculate evaluation metrics.
4. Review discrepancies and adjust business rules or implementation.

This separation helps avoid evaluation leakage.

---

## 2. Review of `leads.csv`

The main dataset provides a good foundation for the MVP.

Documented scenario distribution:

| Scenario | Records |
|---|---:|
| Clean records | 53 |
| Missing fields | 15 |
| Invalid/blank email | 9 |
| Exact email duplicates | 8 |
| Possible duplicates & negative controls | 8 |
| Website variations | 9 |
| Country/company-size variations | 12 |
| AI edge cases | 8 |
| **Total** | **122** |

These categories may overlap; the distribution is based on the dataset documentation.

### Strengths

- Clean leads for baseline processing.
- Missing-field scenarios.
- Invalid or blank email scenarios.
- Exact duplicate cases, including variations in casing and whitespace.
- Possible duplicates and negative controls.
- Website normalization cases.
- Country and company-size variations.
- AI edge cases, including prompt injection, formula injection, long notes, Unicode, non-English content, ambiguous company names, and messy industry descriptions.

### Recommended refinement: missing fields

Do not treat every missing field as an automatic `INVALID` record.

Instead, classify fields according to business impact:

- **Blocking fields:** missing values prevent processing.
- **Non-blocking fields:** missing values are permitted.
- **Scoring-impacting fields:** missing values reduce confidence or score, but do not necessarily block processing.

### Missing Fields Policy

The system shall classify missing fields into three categories: Blocking, Non-blocking, and Scoring-impacting.

**1. Blocking fields**

- `email` is required for the initial email-based lead-processing workflow.
- A record with missing, blank, whitespace-only, or syntactically invalid email shall be marked as `INVALID`.
- Invalid records shall not proceed through downstream lead scoring or AI enrichment steps unless explicitly permitted by a future business rule.
- Record-level validation failures shall not prevent processing other valid records in the same batch.
- Missing required input columns, such as the email column, shall be handled as file-level schema errors.

**2. Non-blocking fields**

- `first_name`
- `last_name`
- `notes`
- `lead_source`

Missing non-blocking fields shall not prevent processing. The system shall preserve missing values as null or an equivalent representation and shall not fabricate data.

**3. Scoring-impacting fields**

- `company`
- `job_title`
- `website`
- `country`
- `industry`
- `company_size`

Missing scoring-impacting fields shall not automatically invalidate a lead. The system shall evaluate lead qualification using available information and identify when qualification is incomplete due to insufficient data.

**4. Unknown versus disqualified**

Insufficient information shall not automatically be interpreted as a negative ICP match. The system shall distinguish between qualified, disqualified, and unknown/incomplete qualification outcomes.

**5. AI enrichment**

AI or external data enrichment may be used to fill missing scoring-impacting fields when approved data sources are available. Enriched values must be distinguishable from original input values. The system shall not fabricate missing information and shall retain appropriate provenance or enrichment status.

**6. Processing transparency**

The system shall record missing-field information and relevant processing or qualification statuses so users can understand why a lead was processed, rejected, or marked for review.

### Recommended refinement: email validation

Initially, validate email syntax and basic structure only.

Do not claim that an email is deliverable, belongs to the lead, or has been verified unless the system performs a separate verification process.

---

## 3. Duplicate Detection

### Existing coverage

The dataset appears to cover useful duplicate scenarios:

- Exact duplicate email.
- Email casing variations.
- Whitespace variations.
- Same name/company with different email addresses (possible duplicate).
- Negative controls (similar names but different companies, or same company but different people).
- Multiple records in a duplicate group.

### Recommended status model

Keep duplicate outcomes separate:

- `CONFIRMED_DUPLICATE` — meets the agreed deterministic duplicate rule.
- `POSSIBLE_DUPLICATE` — suspicious similarity that requires review.
- `NEGATIVE_CONTROL` — a scenario label used in testing; it is not a runtime status.

### Initial duplicate policy

- Normalized email is the strongest initial deterministic signal.
- Do not automatically merge ambiguous records.
- Flag possible duplicates for review.
- Preserve all input records.
- Define later which record, if any, is considered the primary record in a duplicate group.

Duplicate detection and record merging should be treated as separate capabilities.

---

## 4. Website Normalization

The existing website variation scenarios are useful. Define the expected normalized representation for each supported case before coding.

### Suggested approach

- Preserve the original website value.
- Store a separate normalized value, such as `website_normalized`.
- Store a separate status, such as `website_validation_status`.
- Define how to handle scheme, casing, trailing slashes, `www`, paths, query parameters, placeholders, and malformed input.
- Do not automatically claim a website is reachable based solely on normalization.
- Avoid silently changing `http` to `https` unless an explicit policy defines this behavior.

Normalization and reachability checking are different functions.

---

## 5. Country and Company-Size Normalization

The existing variation cases are useful, but mapping rules should be explicit.

### Country

Examples of possible mappings:

| Input | Possible normalized value |
|---|---|
| `UK` | `United Kingdom` |
| `USA` / `U.S.` | `United States` |
| `England` | `United Kingdom` (subject to the business's policy) |
| `Canada` | `Canada` |
| `Atlantis` | `UNKNOWN` or unmapped |

Country normalization is not necessarily the same as sales-territory eligibility. Define territory rules separately if the business needs them.

### Company size

Define boundaries and parsing rules for values such as:

- `50`
- `500+`
- `10-50`
- `11 to 50`
- `approx. 200 employees`
- `huge`

Questions to resolve:

- Does `50` mean exactly 50 employees or a size band?
- How should overlapping or inconsistent ranges be handled?
- Should approximate values be accepted, or flagged for review?
- What should happen to unrecognized text such as `huge`?

Unrecognized or ambiguous values should not be silently converted to a fabricated numeric value.

---

## 6. AI Edge Cases and Safety

The current AI edge cases are valuable for an initial implementation.

### Prompt injection

Example: notes that instruct the model to ignore previous instructions or manipulate the output.

Recommended behavior:

- Treat lead notes as untrusted data, not instructions.
- Keep the task instructions separate from the lead content.
- Validate the model's output independently.
- Do not trust a model-generated confidence signal as proof of correctness.
- Keep review and deterministic rules outside the model's control.

Prompting alone is not a security boundary. Do not claim the pipeline is prompt-injection-proof.

### Formula injection

Test formula-injection risks at the export/output boundary, especially when CSV files or spreadsheets are opened in spreadsheet software.

Input detection alone is not sufficient. Define and test how potentially dangerous cell values are escaped or neutralized in exported files.

### Long notes

A note of around 900 characters is useful for the MVP.

Additional stress tests (for later, not required now) could include:

- Very long text (e.g. 10,000 characters).
- Unicode-heavy content.
- URLs and email addresses.
- JSON-like text.
- Repeated or conflicting instructions.

### Multilingual and ambiguous content

Unicode, Spanish, ambiguous company names (such as `Apex`), and messy industry descriptions are useful test cases.

The system should avoid inventing facts when information is ambiguous or missing.

---

## 7. Review of the Other Input Files

### `leads_alias_headers.csv`

Good ingestion-compatibility test coverage.

Define:

- Which header aliases are supported.
- How case, spaces, punctuation, and BOM are handled.
- What happens to unknown columns (preserve, report, or warn).
- What happens when optional columns are missing.
- What happens when a required column is missing.

Do not silently map unknown headers based on guesses.

### `leads_missing_email_column.csv`

This represents a file-level schema failure, which is different from an individual record with a blank email.

Define whether the entire file should be rejected or whether partial processing is permitted. For the initial MVP, a clear file-level error and actionable report may be the simplest and safest behavior.

### `leads_malformed_rows.csv`

Useful for parsing resilience.

Recommended behavior:

- Separate parsing/ingestion errors from business-rule validation errors.
- Skip fully empty rows while recording a count, if policy permits.
- Quarantine malformed rows or report their row numbers and reasons.
- Continue processing valid rows only when safe to do so.
- Never silently discard malformed data.

### `leads_corrected.csv`

A useful recovery and reprocessing dataset.

Define a stable record identifier and a reprocessing policy so corrected records can be linked to previous records without creating unintended duplicate output rows.

---

## 8. Recommended Processing Status Model

Avoid using a single `SUCCESS` or `FAIL` status to describe the entire pipeline.

Consider keeping separate statuses for:

- **Validation status:** valid, invalid, or review-required.
- **Duplicate status:** unique, confirmed duplicate, possible duplicate.
- **AI enrichment status:** success, failed, skipped, or review-required.
- **Overall processing status:** processed, processed-with-review, invalid, failed, or another clearly defined outcome.

Example outcomes:

| Scenario | Possible outcome |
|---|---|
| Valid lead, enrichment successful | Processed |
| Valid lead, enrichment failed | Processed with review / partial failure |
| Lead missing a blocking field | Invalid |
| Possible duplicate | Review required |
| Valid lead, enrichment skipped by policy | Processed without enrichment |

The exact statuses and transitions should be agreed upon before implementation.

---

## 9. Recommended Dataset Architecture

| Dataset | Role | Should the pipeline consume it? |
|---|---|---|
| `leads.csv` | Main integration dataset | Yes |
| `leads_labels.csv` | Independent evaluation reference | No; evaluation only |
| `leads_alias_headers.csv` | Ingestion compatibility test | Yes, as a separate test input |
| `leads_missing_email_column.csv` | Schema-failure test | Yes, as a separate test input |
| `leads_malformed_rows.csv` | Parsing-resilience test | Yes, as a separate test input |
| `leads_corrected.csv` | Recovery/reprocessing test | Yes, as a separate test input |

### Potential future label structure

Do not need to add this immediately, but labels could eventually include:

- `record_id`
- `scenario_tags`
- `expected_validation_status`
- `expected_duplicate_status`
- `expected_score_band`
- `expected_review_status`
- `expected_processing_status`
- `acceptance_test_ids`

This would make automated evaluation more systematic.

---

## 10. Business Rules to Refine Before Implementation

The next task is a requirements refinement workshop, not coding or generating more data.

Resolve these questions:

1. **Lead validity:** What makes a lead valid for processing?
2. **Required fields:** Which missing fields block processing?
3. **Duplicate detection:** What rules identify confirmed and possible duplicates?
4. **Country normalization:** Which mappings are supported?
5. **Website normalization:** What is the canonical representation and what must be preserved?
6. **Company size:** What bands, parsing rules, and unknown-value policies are required?
7. **Lead scoring:** Which attributes contribute to score and how are bands determined?
8. **AI enrichment:** What fields may the AI enrich, and what evidence/source limitations apply?
9. **AI failure:** What happens if the AI returns invalid, incomplete, unsafe, or unavailable output?
10. **Processing outcome:** What does processed, invalid, failed, and review-required mean?
11. **Reruns:** What makes a rerun safe, and how are corrected records handled?
12. **Evaluation:** How will we demonstrate that the system works, beyond showing a successful run?

---

## 11. Portfolio Value

The current dataset and refinement work can demonstrate more than Python automation.

It can support portfolio evidence for:

- Business analysis and requirements refinement.
- Data ingestion and data quality.
- Data normalization and validation.
- Duplicate detection.
- Workflow automation.
- AI integration and structured-output validation.
- AI evaluation using independent reference labels.
- Security awareness, including prompt and formula injection.
- Reliability, recovery, and safe reruns.
- Decision-making about when automation should defer to human review.

These are useful capabilities to demonstrate for AI Automation and GTM Engineering freelance projects.

---

## 12. Final Recommendation

**Do not add more data or start implementation yet.**

The existing datasets are sufficient for the MVP. Use them to refine and agree on business rules, expected outcomes, processing statuses, and acceptance criteria first.

Once the rules are clear, the next step should be to translate them into:

1. A refined requirements document.
2. A mapping of each requirement to relevant dataset scenarios.
3. Acceptance tests with explicit expected outcomes.
4. A minimal implementation plan.

This will reduce unnecessary coding, prevent assumptions from becoming implementation behavior, and make the project easier to demonstrate and evaluate.
