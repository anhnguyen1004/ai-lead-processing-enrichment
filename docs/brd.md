# Project 1 — AI Lead Processing & Enrichment
## Customer-style Business Requirements Document (BRD)

**Project type:** Self-initiated portfolio project / simulated client brief  
**Business:** NovaGrowth (fictional B2B demand-generation agency)  
**Version:** 1.0  
**Status:** Draft for discovery and implementation  
**Data:** Synthetic only

> This brief is deliberately written in the style of a realistic small-business client request. The business scenario and requirements are fictional, but the problems and workflow expectations are representative of common lead-operations automation requests. It is not based on an actual client engagement.

## 1. Client background

NovaGrowth is a small B2B demand-generation agency. The team runs marketing campaigns and helps clients generate sales opportunities. Leads arrive through several channels:
- Website contact forms.
- Campaign CSV exports.
- Partner referrals.
- Webinar/event registrations.

The team currently relies on a shared spreadsheet to collect and process leads. A coordinator manually reviews new records, fixes formatting, removes duplicates, researches companies, assigns a lead priority, and passes promising leads to the sales team.

The agency is growing, and the manual process is becoming inconsistent and time-consuming. The team wants a lightweight workflow that can be maintained without a large engineering team or expensive enterprise software.

## 2. Client request (plain-language brief)

> We receive leads from different sources, and the data is often messy. Some records are missing information, some have invalid email addresses, and we occasionally receive the same person more than once.
>
> Before our sales team works on a lead, we'd like the system to clean up the basic information, identify duplicates, check whether the lead fits our target audience, and enrich the record with a short company summary and industry classification.
>
> We don't want AI to make every decision. We want predictable rules for data quality and lead scoring, and AI to help with research and classification. If the system is unsure, we'd rather send the record for manual review than make up information.
>
> The result should be easy for our team to review in Google Sheets. We also need to know which records succeeded, which failed, and how to safely rerun the workflow without creating duplicate records or losing data.

## 3. Business goals

1. Reduce repetitive lead-preparation work.
2. Improve consistency of lead data.
3. Identify duplicate records before downstream processing.
4. Make lead qualification more transparent.
5. Provide useful company-level enrichment to support sales research.
6. Reduce avoidable errors in automated processing.
7. Make exceptions visible and manageable.
8. Allow the workflow to be rerun safely.

### Success metrics (targets to validate, not guaranteed results)

| Metric | Baseline | Proposed target / evaluation |
|---|---|---|
| Manual preparation time | Measure on a sample before automation | Aim for a reduction; report the measured result |
| Validity checking | Manual/inconsistent | Rules applied consistently to all supported records |
| Duplicate handling | Manual | Detect known duplicate patterns and flag uncertain matches |
| Enrichment output | Manual research | Structured output with source/verification limitations documented |
| Processing visibility | Limited | Every input has a traceable processing status |
| Rerun safety | Not formalized | Reruns do not create duplicate outputs or overwrite protected data |
| AI output quality | Unknown | Evaluate on a labeled sample before describing quality |
| Exceptions | Handled ad hoc | Failed and review-required records are visible |

Report actual measured results; do not present proposed targets as achieved results.

## 4. Stakeholders and users

### Primary user — Lead Operations Coordinator
- Imports leads.
- Reviews data-quality problems.
- Monitors processing.
- Reviews uncertain enrichment results.
- Corrects records and initiates reprocessing.

### Secondary user — Sales representative
- Reviews qualified leads.
- Uses company summaries and qualification reasons.
- Understands why a lead received a score.
- Requests corrections where information is incorrect.

### Project owner — Agency operations manager
- Defines target audience and scoring rules.
- Reviews workflow performance.
- Approves rule changes.
- Ensures the process is useful to the sales team.

## 5. Current workflow (AS-IS)

1. Lead records arrive from different sources.
2. A coordinator imports records into a shared spreadsheet.
3. The coordinator manually checks required fields.
4. The coordinator fixes inconsistent formatting.
5. The coordinator searches for duplicate records.
6. The coordinator researches the company.
7. The coordinator decides whether the lead fits the target audience.
8. The coordinator prioritizes the lead.
9. The coordinator passes the record to sales or leaves it in the spreadsheet.
10. When errors occur, the coordinator tries to correct and process the record again.

### Current pain points
- Different sources use different field names and formats.
- Missing or invalid data is not always noticed.
- Duplicate detection takes time and may be inconsistent.
- Company research is repetitive.
- Qualification criteria are not applied consistently.
- Failures are difficult to trace.
- Reruns risk duplicating or overwriting records.
- The team cannot easily measure how much time the process takes.

## 6. Proposed workflow (TO-BE)

1. Coordinator provides new leads using a supported input format.
2. System assigns a stable identifier to each input record.
3. System validates required fields and supported formats.
4. System normalizes fields without discarding the original input.
5. System detects duplicates using defined rules.
6. System calculates a deterministic lead score for eligible records.
7. System performs AI-assisted company classification/enrichment where applicable.
8. System validates the AI output structure and flags unsupported/low-confidence results.
9. System determines the next status: Ready for sales review, Review required, Invalid, Duplicate, or Failed processing.
10. System writes the processed result to an output sheet.
11. System logs the processing result.
12. Coordinator reviews exceptions and can safely reprocess corrected records.

### Proposed workflow diagram

```mermaid
flowchart TD
    A[Input: CSV or Google Sheets] --> B[Import and assign stable ID]
    B --> C[Validate and normalize]
    C --> D{Validation result}
    D -->|Invalid| X[Invalid / Review queue]
    D -->|Valid| E[Duplicate detection]
    E --> F{Duplicate?}
    F -->|Confirmed duplicate| Y[Duplicate record]
    F -->|Possible match| Z[Human review]
    F -->|No duplicate| G[Deterministic scoring]
    G --> H[AI company enrichment]
    H --> I[Validate AI response]
    I --> J{Output acceptable?}
    J -->|Yes| K[Write result to output]
    J -->|No / uncertain| Z
    K --> L[Sales review]
    X --> M[Log status]
    Y --> M
    Z --> M
    K --> M
```

## 7. Scope

### In scope (Phase 1)
- CSV and/or Google Sheets input.
- Mapping supported input columns to a canonical schema.
- Stable record IDs.
- Input validation.
- Field normalization.
- Duplicate detection using transparent rules.
- Rule-based lead scoring.
- AI-assisted company classification and summarization.
- Structured AI output validation.
- Review queue for uncertain cases.
- Output to a Google Sheet or CSV.
- Processing status and error reporting.
- Basic logging.
- Safe reruns and duplicate-output prevention.
- Basic automated tests.
- Basic evaluation of AI quality.
- Documentation and demonstration.

### Out of scope (Phase 1)
- Sending emails or marketing messages.
- Automatic outreach or campaign execution.
- Autonomous purchasing of data or enrichment services.
- Paid third-party data-provider integration.
- Scraping websites at scale or bypassing access controls.
- Automatic merging of ambiguous duplicate records.
- Complex fuzzy matching or entity resolution.
- Predictive-machine-learning lead scoring trained on historical sales outcomes.
- Fully autonomous sales decisions.
- Full CRM synchronization or bidirectional CRM integration (reserved for Project 2).
- Multi-user permissions, enterprise security architecture, or a production SLA.
- Processing real customer data in this portfolio demonstration.

## 8. Functional requirements

### FR-01 — Input ingestion
**Description:** Accept lead records from a supported CSV file or designated Google Sheet.

**Acceptance criteria:**
- Demo processes at least 100 synthetic records.
- Recognizes agreed input fields.
- Reports unsupported or missing columns clearly.
- Does not silently discard input records.
- Input data is retained or represented for traceability.

### FR-02 — Canonical field mapping
**Description:** Map input fields into a consistent internal representation.

**Example mappings:**
- `First Name`, `first_name`, `fname` → `first_name`
- `Last Name`, `last_name`, `lname` → `last_name`
- `Email`, `email_address` → `email`
- `Company`, `organization` → `company_name`
- `Website`, `company_url` → `website`
- `Country`, `location_country` → `country`

**Acceptance criteria:**
- Mapping rules are documented.
- Known aliases can be mapped.
- Unknown fields are not silently treated as known fields.
- Missing required fields are identified.
- Normalized schema is documented.

### FR-03 — Stable record identification
**Description:** Assign a stable ID to each input record.

**Acceptance criteria:**
- Each record has a stable identifier.
- Identifier does not change during normal reprocessing.
- Output and logs can trace to the input record.
- ID collision handling is defined.

### FR-04 — Data validation
**Description:** Validate supported fields and flag data-quality issues.

Initial rules:
- Email format is checked pragmatically.
- Required fields are checked.
- Website is normalized and checked where provided.
- Country is normalized against a supported mapping where possible.
- Company-size value is checked against supported categories.
- Empty optional fields are allowed.
- Validation does not claim email deliverability.

**Acceptance criteria:**
- Validation results recorded per record.
- Errors identify affected field and reason.
- Invalid records are not scored as though fully valid.
- Records can be routed to review where fixable.
- Validation behavior is covered by tests.

### FR-05 — Data normalization
**Description:** Normalize selected fields while preserving original data.

Initial rules:
- Trim whitespace.
- Normalize email casing for comparison/storage conventions.
- Normalize website representation.
- Normalize country names using an agreed mapping.
- Normalize text fields carefully without changing meaning.

**Acceptance criteria:**
- Original values preserved or recoverable.
- Normalized values are separate from originals where appropriate.
- Normalization is deterministic.
- Tests cover normal and edge cases.

### FR-06 — Duplicate detection
**Description:** Identify likely duplicate lead records.

Phase 1 rules:
1. Exact match on normalized email → duplicate candidate.
2. Matching normalized email across records → duplicate group.
3. Company and name combination → possible duplicate, subject to defined limitations.
4. Missing email or uncertain matching → review rather than automatic merge.

**Acceptance criteria:**
- Rules documented.
- Duplicates identified in test dataset.
- Records are not silently deleted.
- Related record/group is recorded where possible.
- Uncertain matches flagged for review.
- No automatic merging of ambiguous records.

### FR-07 — Lead qualification / deterministic scoring
**Description:** Calculate a transparent score based on configurable business rules.

Illustrative factors:
- Target job role.
- Target company size.
- Target industry.
- Geographic fit.
- Valid contact information.
- Company website present.
- Other agreed indicators.

**Acceptance criteria:**
- Each scored record has a score or defined representation.
- Score can be explained by contributing factors.
- Weights and bands are documented and configurable.
- Scoring is deterministic for the same input and rule version.
- Invalid or incomplete records are not given misleading qualification status.
- Score bands (e.g. high, medium, low) are documented and revisable.
- Boundary cases are tested.

This is a rule-based system, not a predictive model or conversion-probability estimate.

### FR-08 — AI-assisted enrichment
**Description:** Use an LLM to help produce structured company-level enrichment for supported records.

Initial fields:
- `industry_category`
- `company_summary`
- `business_relevance`
- `potential_use_case`
- `confidence_signal`
- `research_notes` or `limitations`

AI may use only information supplied to it or information retrieved through a permitted, explicitly implemented source. It must not imply external verification when none occurred.

**Acceptance criteria:**
- Prompt and schema are versioned.
- Output is structured and validated.
- Invalid output is handled without crashing the whole batch.
- Unsupported claims are not presented as verified facts.
- Unavailable, uncertain, or review-required states are possible.
- AI output is evaluated on a labeled sample.
- Prompt and model limitations documented.

### FR-09 — AI output validation
**Description:** Validate AI output before accepting it.

**Acceptance criteria:**
- Required fields and types checked.
- Unexpected or malformed output handled.
- Values constrained where practical (e.g., allowed categories).
- Missing/invalid output flagged.
- Model-provided confidence is not blindly trusted.
- Failed validation is traceable and not silently considered successful.

### FR-10 — Review queue
**Description:** Route records requiring human attention into a visible review queue.

Possible reasons:
- Missing required data.
- Possible duplicate.
- Uncertain classification.
- Invalid AI response.
- Unclear target fit.
- Processing failure.
- Other exception conditions.

**Acceptance criteria:**
- Review records have a reason.
- Review status visible in output.
- Review records are not silently passed as fully qualified.
- Reviewer can identify what needs correction.
- For the demo, correction and reprocessing have a defined workflow.

### FR-11 — Output
**Description:** Write processed records to Google Sheets or CSV.

**Proposed output columns:**

| Field | Purpose |
|---|---|
| `lead_id` | Stable record identifier |
| `first_name` | Normalized first name |
| `last_name` | Normalized last name |
| `email_original` | Original email |
| `email_normalized` | Normalized email |
| `company_name` | Company |
| `website_original` | Original website |
| `website_normalized` | Normalized website |
| `country_normalized` | Normalized country |
| `validation_status` | Validation result |
| `validation_errors` | Field-level errors |
| `duplicate_status` | Duplicate result |
| `duplicate_of` | Related record ID, if available |
| `score` | Deterministic lead score |
| `score_band` | High/medium/low or agreed bands |
| `score_reasons` | Explanation of score |
| `industry_category` | AI-assisted industry |
| `company_summary` | Short AI summary |
| `business_relevance` | Relevance assessment |
| `potential_use_case` | Suggested use case |
| `ai_status` | Success, uncertain, failed, skipped |
| `review_status` | Review status |
| `processing_status` | Overall status |
| `rule_version` | Scoring/processing version |
| `prompt_version` | AI prompt version |
| `processed_at` | Timestamp |
| `error_message` | Safe error summary |

**Acceptance criteria:**
- Output mapping documented.
- Every input record has an outcome or documented exclusion.
- Existing output is not overwritten in a way that loses history or input data.
- Status is consistent with processing results.

### FR-12 — Processing status
**Description:** Maintain processing status per record.

Suggested statuses:
- `NEW`
- `PROCESSING`
- `PROCESSED`
- `REVIEW_REQUIRED`
- `INVALID`
- `DUPLICATE`
- `FAILED`

**Acceptance criteria:**
- Status transitions documented.
- Status reflects actual outcome.
- Status changes traceable where practical.
- Failed and review-required records are identifiable.

### FR-13 — Safe rerun / idempotency
**Description:** Support rerunning a batch or selected records safely.

**Acceptance criteria:**
- Reprocessing does not create duplicate output rows for the same stable ID.
- Rerun does not unintentionally overwrite original input.
- System defines what happens when rules or prompt versions change.
- Failed records can be retried.
- Rerun behavior is tested.

### FR-14 — Error handling and retry
**Description:** Handle expected operational failures.

Expected failures:
- Input file/Sheet unavailable.
- API timeout.
- API rate limit.
- API authentication failure.
- Invalid AI response.
- Python processing exception.
- Unexpected data shape.

**Acceptance criteria:**
- Failures categorized.
- Retries bounded and used only where appropriate.
- Permanent failures do not loop endlessly.
- Record or batch has visible status.
- Workflow continues with unrelated records where safe.
- Recovery behavior documented and tested.

### FR-15 — Logging
**Description:** Provide logs sufficient to understand processing.

Minimum information:
- Run ID.
- Record ID.
- Processing stage.
- Timestamp.
- Status.
- Error category, if applicable.
- Retry count, if applicable.

**Acceptance criteria:**
- Logs trace a record through the workflow.
- Logs avoid exposing secrets.
- Sensitive personal data is not unnecessarily copied into logs.
- Logging behavior is documented.

### FR-16 — Batch processing
**Description:** Support a reasonable portfolio demo batch.

**Acceptance criteria:**
- Demo batch contains at least 100 synthetic records.
- Batch can be processed without manual execution for every row.
- Batch results can be summarized.
- Failed records do not necessarily block unrelated records where safe.
- Batch size and limitations documented.

### FR-17 — Configuration
**Description:** Allow selected business rules and integration settings to be configured.

Initial configurable items:
- Target industry categories.
- Target company-size ranges.
- Geography.
- Scoring weights and bands.
- AI prompt version.
- Input/output settings.
- Retry limits.

**Acceptance criteria:**
- Configuration documented.
- Secrets are not stored in committed source code.
- Configuration changes have predictable effects.
- Configuration validation implemented where appropriate.

## 9. Non-functional requirements

### NFR-01 — Usability
- Output is understandable to a non-developer operations user.
- Review reasons are actionable.
- Demonstration requires minimal setup.

### NFR-02 — Reliability
- Processing does not silently lose records.
- Expected failures result in visible statuses.
- Safe reruns supported.
- Automated tests cover core rules.

### NFR-03 — Maintainability
- Business rules documented and separated from orchestration where practical.
- Functions have clear responsibilities.
- Workflow understandable by another developer.
- Avoid unnecessary complexity.

### NFR-04 — Performance
- Establish performance using a defined batch and environment.
- Record batch size, elapsed time, and relevant external API latency.
- Avoid unsupported production-scale throughput claims.

### NFR-05 — Security and privacy
- Use synthetic data for the public portfolio demonstration.
- Secrets stored outside source code.
- No secrets committed to GitHub.
- Do not use real customer data without authorization and safeguards.
- Avoid unnecessary personal data in logs.
- Document demo limitations.

### NFR-06 — Cost awareness
- Prefer low-cost tools during development.
- Track AI/API calls and estimated costs.
- Avoid repeated unnecessary enrichment calls.
- Provide a way to skip AI enrichment.

### NFR-07 — Transparency
- Explain why a lead was scored.
- Distinguish deterministic results from AI suggestions.
- Mark unverified information and uncertainty.
- Document limitations.

## 10. Business rules (initial proposal)

These are portfolio defaults, not real client-approved decisions.

### Data rules
- Preserve original input values.
- Normalization is deterministic.
- Missing required fields are flagged.
- A valid-looking email is not proof of deliverability.
- Invalid records should not proceed as fully valid.

### Duplicate rules
- Exact normalized email is the strongest initial signal.
- Company/name matching is a possible duplicate signal, not definitive identity proof.
- Do not automatically merge uncertain matches.
- Preserve record traceability.

### Qualification rules
- Qualification is rule-based initially.
- Each score has an explanation.
- Rule weights and bands configurable.
- AI classification is supplementary and does not override deterministic validation.

### AI rules
- Enrichment optional and separately status-tracked.
- Output schema validated.
- AI is not treated as a factual source without appropriate verification.
- Low-confidence or unsupported output goes to review.
- Evaluation results and limitations disclosed.

### Processing rules
- A record has one stable ID.
- Reruns update the same record's outcome rather than create duplicate output.
- Failure and review states remain visible.
- Retry behavior is bounded.

## 11. Proposed data schema

### Input schema (minimum viable)

| Field | Type | Required? | Notes |
|---|---|---|---|
| `first_name` | String | No | Normalize whitespace |
| `last_name` | String | No | Normalize whitespace |
| `email` | String | Recommended | Validation only; no deliverability guarantee |
| `company_name` | String | Recommended | Used for research/qualification |
| `website` | String | No | Normalize when provided |
| `job_title` | String | No | May contribute to scoring |
| `country` | String | No | Normalize where possible |
| `company_size` | String | No | Map to supported categories |
| `industry` | String | No | Source value; AI may suggest category |
| `source` | String | No | Website, event, referral, etc. |
| `notes` | String | No | Treat as untrusted input |

Example company-size categories:
- `1-10`
- `11-50`
- `51-200`
- `201-500`
- `501-1000`
- `1000+`
- `UNKNOWN`

Document and configure the mapping from source values.

## 12. AI enrichment design constraints

### Example output schema (illustrative)

```json
{
  "industry_category": "Software / SaaS",
  "company_summary": "A short summary based only on supplied information or permitted research.",
  "business_relevance": "Potential fit based on the configured target profile.",
  "potential_use_case": "A concise, tentative use-case suggestion.",
  "confidence_signal": "MEDIUM",
  "research_notes": "The company description is inferred from limited input and has not been independently verified."
}
```

### AI acceptance checklist
- [ ] Response parses into the required schema.
- [ ] Category values follow the allowed format.
- [ ] Missing/invalid fields are handled.
- [ ] Prompt version is recorded.
- [ ] Model/API failure is handled.
- [ ] Unsupported claims are flagged.
- [ ] Evaluation results are documented.
- [ ] AI-generated suggestions are distinguishable from verified data.

## 13. Acceptance test scenarios

| ID | Scenario | Expected result |
|---|---|---|
| AT-01 | Input contains a valid record | Record passes supported validation checks |
| AT-02 | Email field is blank | Record is flagged according to required-field policy |
| AT-03 | Email format is invalid | Validation error recorded; record is not fully valid |
| AT-04 | Website contains spaces or inconsistent casing | Normalized representation produced; original retained |
| AT-05 | Two records have same normalized email | Duplicate group/candidate identified |
| AT-06 | Two records share company and name but different emails | Possible match flagged; no unsafe merge |
| AT-07 | Company size is outside supported values | Mapping or review outcome recorded |
| AT-08 | Lead matches target profile | Scoring reasons recorded and score band assigned |
| AT-09 | Lead lacks target-profile data | Score/qualification reflects missing information |
| AT-10 | AI returns valid structured output | Output validated and accepted |
| AT-11 | AI returns malformed output | Enrichment fails safely and is flagged |
| AT-12 | AI response contains uncertain information | Uncertainty recorded and review triggered where appropriate |
| AT-13 | AI API times out | Bounded retry/failure status; batch remains safe |
| AT-14 | Input contains unexpected column | Mapping reports issue; data not silently lost |
| AT-15 | Same batch processed twice | No duplicate output rows for stable IDs |
| AT-16 | Failed record corrected and reprocessed | Record reprocessed without losing traceability |
| AT-17 | One record fails in a batch | Other records continue where safe; failed record traceable |
| AT-18 | Score weight changes in configuration | Scoring changes predictably and version is traceable |
| AT-19 | Record enters review queue | Reason and relevant context are visible |
| AT-20 | Logs reviewed | Run/record/stage/status traceable without exposing secrets |

## 14. Suggested test data distribution

Suggested distribution for 100–150 synthetic records (conditions may overlap):

| Data condition | Suggested proportion |
|---|---:|
| Clean records | 40–50% |
| Missing optional or recommended fields | 10–15% |
| Invalid emails | 5–10% |
| Exact email duplicates | 5–10% |
| Possible duplicates | 5–10% |
| Website inconsistencies | 5–10% |
| Country/company-size variations | 5–10% |
| AI enrichment edge cases | 5–10% |

Design test cases deliberately so each acceptance scenario can be verified.

## 15. Deliverables

1. Business requirements document.
2. Workflow diagram.
3. Synthetic input dataset.
4. Data quality report.
5. Processing rules document.
6. Python processing code.
7. Automated tests.
8. n8n workflow.
9. AI enrichment prompt and schema.
10. AI evaluation report.
11. Output sheet or output sample.
12. Logging and error-handling notes.
13. Performance/cost report.
14. Case study.
15. Portfolio screenshots and demo walkthrough.

## 16. Risks and mitigations

| Risk | Mitigation |
|---|---|
| AI invents or misclassifies information | Constrain inputs/outputs, evaluate, label unverified results, route uncertainty to review |
| Duplicate logic misidentifies distinct people | Start with exact normalized email; flag ambiguous matches; no automatic merging |
| API costs grow unexpectedly | Track usage, cap batch size, skip unnecessary calls, use lower-cost options |
| Workflow fails partway through a batch | Per-record statuses, bounded retries, logging, safe reruns |
| Input formats change | Mapping/configuration validation and clear error reporting |
| Automation hides mistakes | Preserve originals, show score reasons, maintain review queue |
| Demo mistaken for production experience | Clearly label self-initiated project and synthetic data |
| Scope expands too far | Defer CRM sync, outreach, advanced matching, and production infrastructure |

## 17. Discovery questions

A real freelancer should confirm these rather than assume them.

### Input and process
1. Where do leads currently come from?
2. What input formats and column names are used?
3. How many leads are processed daily or weekly?
4. Who is responsible for reviewing and correcting data?
5. What is the current workflow and biggest bottleneck?

### Data and duplicates
6. Which fields are required before a lead can be processed?
7. What makes two records a duplicate in your business?
8. Should duplicates be flagged, merged, or prevented from being processed twice?
9. Which data must be preserved exactly as received?

### Qualification and AI
10. What is your ideal customer profile (ICP)?
11. What industries, company sizes, geographies, and roles are in scope?
12. What scoring rules are currently used?
13. What should AI research, and which sources are permitted?
14. What information must be verified rather than inferred?
15. What should happen when AI is uncertain or fails?

### Output and integrations
16. Where should processed records be written?
17. Should existing records be updated or new rows created?
18. Who will use the output?
19. Is CRM integration required now or later?

### Reliability and constraints
20. What happens if processing fails?
21. Should failed records be retried automatically, manually, or both?
22. How often should the workflow run?
23. What are budget, security, privacy, and access constraints?
24. How will success be measured?

## 18. Definition of Done (portfolio version)

- [ ] Requirements and business rules documented.
- [ ] Synthetic dataset of at least 100 records exists.
- [ ] Input mapping and validation implemented.
- [ ] Normalization implemented and tested.
- [ ] Duplicate detection implemented and tested.
- [ ] Deterministic scoring implemented and explained.
- [ ] AI enrichment produces validated output or a safe failure.
- [ ] AI evaluation on a labeled sample documented.
- [ ] Review-required records are visible.
- [ ] Output generated in the chosen destination.
- [ ] Safe reruns tested.
- [ ] Expected failures and recovery tested.
- [ ] Logs trace runs and records.
- [ ] Performance/cost measurements documented.
- [ ] Case study and visuals published.
- [ ] Developer can explain workflow, implementation, tradeoffs, test results, and limitations.

## 19. Implementation note

This is a realistic starting brief, not a final specification. During Day 1–2 of the learning plan, treat yourself as the freelancer in discovery:

- Identify ambiguities.
- Separate business needs from proposed solutions.
- Ask which requirements are essential for the first release.
- Challenge requirements that create unnecessary complexity.
- Confirm a small Phase 1 scope.
- Update this document before coding.

A successful freelancer does not simply implement every request as written. They clarify the problem, agree on scope and acceptance criteria, and deliver a solution that the business can understand and verify.
