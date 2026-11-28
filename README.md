# Signalpost — Company Intelligence Agent

**Evidence-first Norwegian company research, built for verifiable facts and reproducible batch evaluation.**

[![Live Demo](https://img.shields.io/badge/Live_Demo-Open_App-087F78?logo=render&logoColor=white)](https://signalpost-company-agent.onrender.com/)
[![API Docs](https://img.shields.io/badge/API-Documentation-2563EB?logo=fastapi&logoColor=white)](https://signalpost-company-agent.onrender.com/docs)
[![Source](https://img.shields.io/badge/GitHub-Source_Code-24292F?logo=github&logoColor=white)](https://github.com/Sraveena1992/signalpost-company-agent/tree/main)
[![Tests](https://img.shields.io/badge/Tests-Validation-20885B)](https://github.com/Sraveena1992/signalpost-company-agent/blob/main/README.md#testing-and-validation)
[![Smoke Report](https://img.shields.io/badge/100_Companies-Smoke_Report-8A4A3B)](https://github.com/Sraveena1992/signalpost-company-agent/blob/main/out/smoke-report-20261102.json)

**Repository:** https://github.com/Sraveena1992/signalpost-company-agent

> Signalpost is designed to identify Norwegian companies, collect evidence from permitted sources, preserve source provenance, and produce structured outputs that can be checked and rerun.

### Full 500-company evidence audit

Run the read-only audit against an exact 500-profile JSONL batch:

```bash
uv run python scripts/run_full_500_evidence_audit.py \
  --profiles artifacts/full-500/profiles-500.jsonl \
  --output-dir out/full-500-evidence-audit
```

Optional enrichment inputs are kept separate and never overwrite the archived profiles:
- `--nav-profiles` accepts the output of the exact-employer-org-number NAV feed pass.
- `--google-news` accepts Google News RSS discovery output. These records remain `review_required` leads and are not treated as verified articles.

The report separates verified company-owned websites, social-account ownership, dated company-site news, exact-employer active vacancies, synthesis coverage and explicit gaps. It does not invent a recall score: recall needs an independently assembled expected-facts reference for the same 500 entities. Individual social posts are a separate stream and are currently marked not collected. Browser-based UX scoring still requires human task testing.

## ✨ SIGNALPOST Web Experience — Built with JBOX

> **Know the company. Verify the evidence.** Discover Norwegian companies, compare registry facts side by side, and follow the original sources.

[![Explore JBOX Website](https://img.shields.io/badge/JBOX-Open_Interactive_Website-087F73?style=for-the-badge)](https://xoejf74ky19lkpr0t0quic93.preview.jboxai.com/)
[![Compare Companies](https://img.shields.io/badge/Compare-Two_Companies-101D32?style=for-the-badge)](https://xoejf74ky19lkpr0t0quic93.preview.jboxai.com/compare)
[![Inspect Evidence](https://img.shields.io/badge/Evidence-Inspect_Original_Sources-087F73?style=for-the-badge)](https://xoejf74ky19lkpr0t0quic93.preview.jboxai.com/explore)

**🌐 [Launch the JBOX-built SIGNALPOST website](https://xoejf74ky19lkpr0t0quic93.preview.jboxai.com/)** · **🔎 [Explore companies](https://xoejf74ky19lkpr0t0quic93.preview.jboxai.com/explore)** · **⚖️ [Compare companies](https://xoejf74ky19lkpr0t0quic93.preview.jboxai.com/compare)** · **📚 [Methodology](https://xoejf74ky19lkpr0t0quic93.preview.jboxai.com/about)**

| Explore | Compare | Verify | Research |
|:--|:--|:--|:--|
| Search Norwegian companies by name or organisation number | Contrast two real registry records; swap and replace selections | Open official Brønnøysund source records for displayed registry facts | Run the existing evidence-rich SIGNALPOST pipeline on demand |
| Read public company profiles | Share a two-company comparison link | See missing fields rather than fabricated values | Inspect returned company, terminal, profile and report sections |

**Try a real company:** [EQUINOR ASA — 923609016](https://xoejf74ky19lkpr0t0quic93.preview.jboxai.com/company/923609016) · [DNB BANK ASA — 984851006](https://xoejf74ky19lkpr0t0quic93.preview.jboxai.com/company/984851006) · [DNB evidence inspector](https://xoejf74ky19lkpr0t0quic93.preview.jboxai.com/evidence/984851006)

> **Publishing status (5 Nov 2026):** This is a **JBOX preview URL**, not a confirmed production deployment. The JBOX workspace reported a successful production build, but its **Publish** action displayed *“This part of JBOX is not available right now.”* The tested browser flows include registry lookup, company comparison, swap/replace, link copying and a completed on-demand DNB research response. This is not a claim of exhaustive accuracy testing or official Builderr judging approval.

---

## At a glance

| Capability | Current implementation |
|---|---|
| Official registry research | Brønnøysund Register Centre integration |
| Batch processing | CLI runner with expected-count validation |
| Evidence handling | Structured evidence and source metadata |
| Company identity | Conservative identity checks |
| Research modules | Registry, accounting obligations, financials, filing history, roles, group, locations, website identity and company-owned site activity |
| Batch safeguards | Duplicate-input checks, terminal-state checks and exact organisation membership validation |
| Public web interface | Company-name/number search plus on-demand single-company evidence research |
| API | JSON company lookup and health endpoint |
| Automated regression suite | Latest verified run (November 2, 2026): 143 tests and 7 subtests passed |

## Live demo

- **Public web app:** https://signalpost-company-agent.onrender.com/
- **API documentation:** https://signalpost-company-agent.onrender.com/docs
- **Health endpoint:** https://signalpost-company-agent.onrender.com/healthz
- **Example official record:** https://data.brreg.no/enhetsregisteret/api/enheter/912900584

The public interface accepts a company name or nine-digit Norwegian organisation number and requests live results from the official Brønnøysund Register API. From a selected company record, the **Run evidence research** action invokes the same batch research pipeline for that company and displays source-linked synthesis, module states, evidence, and the run report.

The public web demo supports **single-company registry search plus on-demand evidence research**. It does not provide a hosted 100-company batch dashboard, and the default pipeline still lacks a permitted external job-posting connector. It does not claim to verify every company fact, social account, news item, job posting, or financial result.

A successful health response confirms service responsiveness only; it does not establish research accuracy or an official competition score. Public hosting may be subject to cold starts or temporary availability issues.

## How it works

### 1. Establish company identity

Use the Norwegian organisation number as the primary identifier and consult official registry information before associating evidence with a company.

### 2. Collect and organise evidence

The research pipeline contains modules for registry information, accounting obligations, financial information, roles, group relationships, locations and website research.

### 3. Preserve provenance

The project structures evidence and records source information so retrieved facts can be traced and reviewed. Search results or name similarity alone should not be treated as proof of company identity.

### 4. Validate batch output

The batch workflow checks expected output counts and company membership, alongside other validation checks. Missing, duplicated or unexpected company identifiers should not silently pass validation.

### 5. Present results

The public web prototype provides official-registry search and on-demand single-company evidence research. The reproducible multi-company workflow remains available through the CLI. Public research requests may time out after 150 seconds.

## Architecture

```text
Organisation numbers
        |
        v
Input validation
        |
        v
Official registry / research modules
        |
        v
Evidence and source metadata
        |
        v
Structured company profiles
        |
        v
Batch validation and reports
```

The public web prototype is a lightweight entry point for live registry search and one-company research; the reproducible multi-company workflow remains available through the CLI. The default batch includes company-owned website activity when the bounded crawl yields dated, identity-gated evidence. A permitted, reproducible external job-posting connector is not yet integrated into the default batch runner; do not claim full jobs coverage until that connector and its source rights are verified.

## Quick start

### Requirements

- Python 3.12 or later
- [uv](https://docs.astral.sh/uv/)
- Network access for live registry lookups

### Install dependencies

```powershell
uv sync --frozen
```

### Run tests

```powershell
uv run pytest -q
```

### Start the web prototype locally

```powershell
uv run uvicorn app:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 in your browser.

### API endpoints

| Endpoint | Purpose |
|---|---|
| `GET /` | Company lookup interface |
| `GET /api/company/{orgnr}` | JSON response for an organisation number |
| `GET /docs` | Interactive API documentation |
| `GET /healthz` | Application health check |

The company lookup uses the official registry endpoint:

https://data.brreg.no/enhetsregisteret/api/enheter/

For example, the API route is `/api/company/{orgnr}`, where `{orgnr}` is a nine-digit Norwegian organisation number.

## Batch runner

The batch runner is available at [`scripts/run_competition_batch.py`](scripts/run_competition_batch.py). It accepts the evaluator-provided batch file, infers its count by default (so batches can grow beyond 100), and emits one terminal envelope for each input.

### One-command batch run

After installing locked dependencies and placing the supplied organisation-number file at `data/organisations.jsonl`, run:

```powershell
uv run python scripts/run_competition_batch.py --organisations data/organisations.jsonl --output artifacts/terminal-results.jsonl --profiles-output artifacts/profiles.jsonl --report artifacts/run-report.json --run-id signalpost-final
```

**Website discovery:** The default website module first tries a homepage derived from an official registry-listed company email domain when one is present; this is only a crawl lead and still must pass the exact-entity website identity gate. It does not call a paid search API. **Final-scorecard website discovery (optional paid search):** The default batch does not invoke Tavily. To search each company lacking a publishable verified website, configure `TAVILY_API_KEY` and run with `--tavily-discovery --workers 1`. The runner now treats `--tavily-max-requests 0` as no global cap; set a positive number to cap searches. Search API usage may incur charges. Do not enable uncapped discovery until the benchmark batch size and account budget are confirmed. A search result is only a candidate; publication still requires the independent website identity gate.

The optional `--bulk path/to/brreg-snapshot.csv` flag seeds profiles from a frozen official registry snapshot; without it, the runner starts from the live Brønnøysund API. The input file is evaluator-owned and must not be replaced with a hard-coded company list. For the required 100-company smoke test, the repository now includes `scripts/run_100_company_smoke.py`. It downloads the official Brønnøysund entity snapshot, selects a deterministic sample of 100 active organisations with 2025 annual-account records, runs the real batch CLI, and writes terminal results, profiles, and a JSON run report. GitHub Actions workflow [`100-company-smoke-test.yml`](.github/workflows/100-company-smoke-test.yml) runs this check and uploads those files as an artifact. The sample is a local smoke test only, not Builderr's official scoring batch.

The public terminal-state vocabulary is exactly: `available`, `not_available`, `blocked`, `not_applicable`, `ambiguous`, and `failed`. Internal fetch states are mapped to this vocabulary before output. The validator checks the expected count, unique IDs, exact input membership, allowed entity/module states, and source URL plus retrieval time for available evidence. A per-company exception is emitted as an explicit failed state rather than silently dropping that input.

Every profile also includes a deterministic `synthesis` object with source-linked facts and an `unsupported_or_uncertain` list. To compare against a prior profile snapshot, pass `--previous-profiles artifacts/previous-profiles.jsonl`; the run emits a `changes` list and marks the baseline honestly as `no_previous_snapshot`, `no_material_changes`, or `changes_detected`. Re-running against unchanged facts should not invent a change.

The project also includes batch utilities in [`src/norway_company_agent/batch.py`](src/norway_company_agent/batch.py) and regression tests in [`tests/test_poc.py`](tests/test_poc.py).

## Testing and validation

An earlier GitHub Actions regression run passed **123 tests and 7 subtests**:

https://github.com/Sraveena1992/signalpost-company-agent/actions/runs/39905813739

The suite includes evidence provenance, identity gates, company research modules, refresh behaviour, and the Builderr terminal-state contract. Check Actions again after later code changes.

A passing test suite is not a substitute for the required 100-company live smoke test or an official Builderr score.


## Evaluation contract mapping

| Builderr public terminal state | Signalpost mapping |
|---|---|
| `available` | Fact/evidence was retrieved and published |
| `not_available` | Explicitly checked but no matching fact was found |
| `blocked` | Source refused access or robots/policy prevented retrieval |
| `not_applicable` | The question does not apply to this company |
| `ambiguous` | Candidate/company identity could not be confirmed safely |
| `failed` | A source, module, or per-company run failed |

Each module state is mapped to this public vocabulary. Missing input companies, duplicate IDs, unexpected IDs, invalid states, and output-count mismatches are reported by the validator. The same source snapshot should not create duplicate observations or false changes; refresh comparisons require the exact same organisation number and dataset membership.

## Models, APIs, cost, and licence notes

- **Models:** no LLM/model API is used by the default competition batch command.
- **APIs/sources:** official Brønnøysund Register Centre endpoints and company public websites where available.
- **Declared direct third-party API/model cost:** USD $0.00 per default run because the default modules make no paid model/API calls. This excludes hosting, bandwidth, and general infrastructure and should be rechecked if paid connectors are added.
- **Dependencies:** pinned by `uv.lock`; review each dependency's upstream licence before redistributing a packaged build. This repository does not claim that every transitive dependency has been separately legal-audited.
- **Secrets:** the default batch runner requires no personal-account API credential. Never commit credentials or private keys.

## Data sources and evidence policy

- **Official registry:** [Brønnøysund Register Centre](https://www.brreg.no/en/)
- **Registry API:** https://data.brreg.no/enhetsregisteret/api/enheter/
- **Python:** https://www.python.org/
- **uv:** https://docs.astral.sh/uv/
- **FastAPI:** https://fastapi.tiangolo.com/

The system should distinguish verified facts from unavailable or unconfirmed information, retain source references, and avoid presenting inferred associations as confirmed facts. Source availability and completeness can vary.

## Reproducibility

The repository contains dependency configuration in `pyproject.toml` and `uv.lock`. Run the tests and inspect generated reports before submitting a revision.

Do not commit private API keys, credentials, or large local registry downloads. Optional integrations may require separate configuration.

## Scope and limitations

- The public web interface currently demonstrates a single-company official-registry lookup.
- It is not a complete hosted dashboard for every research module.
- A successful health check verifies service responsiveness, not research accuracy.
- Registry fields may be missing or change over time.
- The local smoke test is not the official competition evaluation.
- Batch research and structured reports must be verified separately from the public web demo.
- Performance, cost per official run and competition scores should be reported only when measured or confirmed.

## Project status

**Prototype in active development.** The goal is to make company research more traceable, reproducible and robust against wrong-company matches and incomplete batch outputs.

**Maintainer:** Raveena Sharma  
**Repository:** https://github.com/Sraveena1992/signalpost-company-agent

## Historical verification — 29 October 2026

**Release integration branch:** `integration/signalpost-final-20261101`

**Latest locally verified regression run:**
`uv run --frozen python -m pytest -q`

Result: **131 passed, 7 subtests passed, 11 third-party deprecation warnings**.

The GitHub Actions run linked above is earlier historical evidence and may show a lower test count.

### Public interface and API

The public dashboard supports official-registry company search and on-demand single-company evidence research, including Overview, Financials, Leadership, Locations, Website, and Evidence & audit views.

Additional API endpoints:

- `GET /api/search?q=...` — search for registered companies.
- `GET /api/research/{orgnr}` — run the evidence research pipeline for one company.

The public research endpoint invokes the actual batch runner but has a **150-second subprocess limit**. Some requests have exceeded this limit and returned HTTP 504. Successful dashboard rendering does not establish that all on-demand research requests will complete.

The hosted interface is not a substitute for the evaluator's reproducible CLI batch run.

### Local 100-company smoke test

**Run ID:** `smoke-100-20261024T024318Z`

- Input organisations: 100
- Emitted terminal envelopes: 100
- Profiles fetched: 100
- Validation: passed
- Source requests: 672
- Reported direct paid API/model cost: USD 0.00, excluding hosting and infrastructure

Evidence: [100-company smoke report](out/smoke-report.json).

The smoke test validates output contracts, exact membership and provenance requirements. It does not establish 100% factual correctness, complete coverage, or an official Builderr evaluation score.

### Known limitations

- On-demand public research can exceed the 150-second limit.
- External job-posting coverage is not integrated into the default batch.
- Website identity assessments can require human review; company-controlled content is not automatically verified.
- Registry and third-party source availability can affect completeness.
- Default-run paid API/model cost excludes hosting and infrastructure.

## November 2, 2026 — Verified 100-company smoke test

The local recovery run completed successfully.

| Metric | Result |
|---|---|
| Expected organisations | 100 |
| Input organisations | 100 |
| Terminal envelopes | 100 |
| Validation checks | 7/7 passed |
| Resumed profiles | 60 |
| Newly fetched profiles | 40 |
| Missing organisations | 0 |
| Unexpected organisations | 0 |
| Available module records | 687 / 1,000 |
| Source-error module records | 45 / 1,000 |
| Paid third-party API cost | $0.00 (hosting excluded) |

**Evidence:** [November 2 smoke report](out/smoke-report-20261102.json)

The validation establishes exact batch membership, output contracts and available-evidence provenance. It does not establish perfect research accuracy.

The reported request and latency metrics describe the resumed execution, not cumulative operations across all checkpoint sessions.
