# Submission

> Fill in every section. Empty sections will be graded as missing.

---

## 1. Implementation

> Link to your GitHub repo (or attach a zip). PR-style summary of what you built and how to run it locally.

**Repo / archive:** https://github.com/prosdev0107/minca-build-test

**One-line summary:** FastAPI service that extracts messy CSV/XLSX fleet spreadsheets into canonical JSON via a 6-stage handler pipeline, with OpenAI header detection and a deterministic synonym-scoring fallback.

**How to run locally** (commands a reviewer can copy-paste):

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS/Linux

pip install -r requirements.txt
copy .env.example .env          # Windows — add your OPENAI_API_KEY
# cp .env.example .env          # macOS/Linux

uvicorn app.main:app --reload

# In another terminal (Windows — use curl.exe, not PowerShell curl):
curl.exe -X POST http://localhost:8000/extract -F "file=@sample_data/easy.csv"
pytest tests/ -v
```

**Endpoint(s) exposed:**

- `GET /health` — liveness check (`{"status": "ok"}`)
- `POST /extract` — upload a CSV or XLSX file (`multipart/form-data`, field name `file`); returns header detection metadata, per-row records with validation status/warnings/confidence, and a summary block

---

## 2. Architecture decisions (1–2 pages)

### Pipeline overview

The service is a linear **handler pipeline** (`ExtractPipeline`) that passes a single `PipelineContext` through six stages: extract source → detect header → map columns → normalize → validate → build response. Each handler does one job and writes its output back onto the context. This keeps the flow easy to test in isolation and mirrors how I'd structure a production ingestion service (swap handlers without rewriting the orchestrator).

### Header detection (LLM primary, synonym fallback)

**Primary path — OpenAI structured output.** The LLM receives the first 30 raw rows as JSON plus a system prompt describing the seven canonical fields, bilingual header patterns, and junk-row heuristics. It returns `header_row_index`, a `columns` array (`column_index` + `canonical_field`), optional `secondary_headers` for repeated header blocks (e.g. page breaks), and a confidence score. I use `gpt-4o-mini` with `temperature=0` and Pydantic `response_format` parsing so the model must emit schema-valid JSON. Post-LLM validation rejects out-of-range indices, duplicate field mappings, unknown field names, and header blocks with no identity column (`vin`, `plate`, or `brand`).

**When the LLM fails**, `DetectHeaderHandler` catches `LLMHeaderDetectionError` (missing API key, timeout, API error, empty/unparseable output, validation failure) and automatically switches to `HeaderFallbackStrategy`. Unexpected exceptions are also routed to fallback with a logged reason code. The request still completes — fallback is not an error response.

**Fallback path — deterministic synonym scoring.** Every row is scored by matching normalized cell text against a curated English/Spanish synonym table (`column_synonyms.py`). Bilingual slash headers (`NIV / VIN`) are handled by splitting on `/` and matching each part. Rows that look like data (17-char VINs, plate patterns, numeric years) are penalized so they don't win over real headers. The highest-scoring row above a minimum threshold becomes the primary header; additional high-scoring rows become `secondary_headers` (this is how `hard.csv`'s English header on row 14 is skipped cleanly under fallback). Fallback confidence is derived from match count, capped at 0.70 — intentionally lower than LLM confidence to signal reduced certainty.

### Column mapping

Once headers are known, `MapColumnsHandler` walks every row below the primary header. It skips metadata rows, empty rows, page separators (`--- Página 2 ---`), and any row registered as a secondary header. For each data row it applies the column index → canonical field mapping from the active header block (primary mapping until a secondary header row is passed, then the secondary mapping). Unmapped columns are ignored; missing cells become `null`. The mapping itself is produced by either the LLM or the fallback scorer — downstream handlers don't care which method was used.

### Row status: `valid`, `warning`, `rejected`

Status is decided **after normalization**, in two layers:

1. **Normalization** (`normalize_record_logic.py`) cleans values and accumulates warning tags: `year_inferred` (`'20`, date strings, `2020.0`), `usd_converted_to_mxn` (× 17.5), `invalid_vin` (wrong length/charset), etc. Normalization never throws — bad values become `null` plus a warning.

2. **Validation** (`validate_record_logic.py`) assigns status:
   - **`rejected`** — no identity (`vin`, `plate`, or `brand`), or missing required fields (`brand`, `model`, `year`), or Pydantic schema rejection (e.g. year outside 1980–2027). `data` is `null`, confidence is `0.0`. Junk/subtotal rows (e.g. "Trailer hitch", `TOTAL`) land here because they lack a coherent vehicle identity.
   - **`warning`** — a valid `CanonicalVehicleData` record was built, but at least one normalization warning exists (inferred year, USD conversion, missing optional VIN/plate, invalid VIN cleared to null).
   - **`valid`** — record built with zero warnings.

**Per-record confidence** = `header_confidence × (populated_fields / 7) × (1.0 if valid, 0.85 if warning)`. Rejected rows always score `0.0`. This ties row-level trust to both header certainty and field completeness.

Expected client errors (empty file, unparseable CSV, no header found) surface as **422** via `PipelineError`, never 500.

### What I intentionally did NOT build

| Skipped | Why |
|---------|-----|
| Database / persistence | Brief says in-memory is fine; records are ephemeral per request |
| Auth, rate limiting, multi-tenancy | Explicit non-requirements |
| Frontend / UI | JSON in, JSON out |
| Agent framework / RAG | Header detection is a single structured LLM call, not a retrieval problem |
| Full test coverage | Focused on failure-mode tests (LLM → fallback, normalization edges, integration on sample files) |
| Deployment / Docker | Reviewers run locally |
| LLM for row-level parsing | Deterministic normalizers handle known edge cases cheaper and more predictably |

### Trade-offs I'd revisit with more time

1. **Async ingest pipeline with caching.** Handlers are `async`, but only the OpenAI call is truly I/O-bound — CSV/XLSX parsing, normalization, and validation run synchronously inside each handler. For thousands of daily uploads I'd split CPU work into thread/process pools or a job queue, run independent stages concurrently where safe, and cache LLM header-detection results keyed by a hash of the first N rows (many broker files reuse the same layout). I kept a simple sequential pipeline here because the sample files are small and the brief optimizes for clarity over throughput.

2. **Async job endpoints instead of a single blocking upload.** Today `POST /extract` runs the full pipeline inline and holds the HTTP connection until JSON is ready. That works for the sample files, but it doesn't pair well with a real async ingest pipeline — LLM calls add seconds of latency, large XLSX files add CPU time, and clients/timeouts shouldn't depend on both finishing in one request. With more time I'd expose a job-based API: `POST /extract/jobs` (upload file → `{ job_id }`), `GET /extract/jobs/{id}/status` (`queued` / `processing` / `completed` / `failed`), and `GET /extract/jobs/{id}/result` (the `ExtractResponse` when done). The handler pipeline would run in a background worker; the synchronous endpoint would stay as a thin convenience wrapper for small files.

3. **Secondary header detection in the LLM path.** On `hard.csv`, the LLM finds the Spanish header but sometimes misses the English re-header on row 14, so that row gets rejected as data instead of skipped. Fallback handles this via `secondary_headers`. I'd tighten the prompt and add an integration test asserting LLM secondary-header detection.

4. **Header detection confidence calibration.** Fallback confidence is formula-based; LLM confidence is self-reported by the model. I'd normalize both onto a comparable scale or derive fallback-adjacent confidence from mapping quality metrics.


---

## 3. Tests

Tests live under `tests/` — unit tests per handler in `tests/handlers/`, plus end-to-end coverage in `tests/test_pipeline_integration.py`.

**What was tested:**

- **LLM failure → fallback** (`test_detect_header.py`) — mocked LLM errors, garbage output, empty columns; verifies `DetectHeaderHandler` switches to `HeaderFallbackStrategy` and still returns a header result
- **Normalization edge cases** (`test_normalize_record.py`) — `'20` year inference, date strings, `2020.0`, USD → MXN conversion, plate dash stripping, missing-VIN warnings, confidence scoring
- **Fallback header scoring** (`test_header_fallback.py`) — easy/hard/medium sample files, bilingual slash headers, metadata skipping, 422 when no header found
- **Source parsing** (`test_extract_source.py`) — CSV variable-width rows, Latin-1 encoding, empty/invalid files return 422
- **Column mapping** (`test_map_columns.py`) — header row skipping, page-2 sections, junk rows mapped before rejection
- **Integration** (`test_pipeline_integration.py`) — full pipeline on sample files, `/health`, 422 on empty/unsupported/whitespace uploads

**Test command:**

```bash
pytest tests/ -v
```

**Result:** **49 passed**, 0 failed (0.74s on Python 3.12.7)

---

## 4. AI tool usage log

| # | Tool | Prompt (verbatim or close paraphrase) | What you did with the response |
|---|------|---------------------------------------|--------------------------------|
| 1 | Cursor | Read README.md. Investigate the task first. | Reviewed the take-home brief, canonical schema, hard requirements, and sample files before writing any code |
| 2 | Cursor | Build ingest as a pipeline with handlers (extract source, detect header, normalize record, etc.) | Adopted a handler-based pipeline architecture with a shared `PipelineContext` passed stage to stage |
| 3 | Cursor | Build the skeleton first. | Created FastAPI app, pipeline base, handler stubs, context models, and factory wiring |
| 4 | Cursor | Is ExtractSourceHandler already done? | Confirmed it was still a stub; implemented CSV/XLSX parsing with chardet, variable-width CSV rows, and 422 errors |
| 5 | Cursor | Implement DetectHeaderHandler — OpenAI primary, manual fallback. Build OpenAI part first; generate a system prompt. | Built `HeaderLLMStrategy`, Pydantic response models, and `HEADER_DETECTION_SYSTEM_PROMPT` for structured header detection |
| 6 | Cursor | Plan the fallback logic first. | Produced a scoring plan: synonym matching, data-row penalties, secondary headers, skip heuristics |
| 7 | Cursor | Implement the fallback plan (attached). Complete all to-dos. | Implemented `header_fallback_scoring.py`, `HeaderFallbackStrategy`, handler wiring, and fallback tests |
| 8 | Cursor | What is the next handler? | Identified `MapColumnsHandler` as next; explained its role after header detection |
| 9 | Cursor | Implement this handler. | Built `map_columns_logic.py` and `MapColumnsHandler` with header/secondary mapping and row skip rules |
| 10 | Cursor | Implement other handlers. | Implemented `NormalizeRecordHandler`, `ValidateRecordHandler`, and `BuildResponseHandler` with Pydantic output |
| 11 | Cursor | What is still missing? | Audited against the brief: README, SUBMISSION.md, confidence docs, integration tests still open |
| 12 | Cursor | Fix all code bugs. | Fixed CSV irregular rows, Latin-1 encoding, LLM garbage → fallback, error wrapping; got tests passing |
| 13 | Cursor | Add a logger class with `[HandlerName]` prefixes at success/fail/fallback points. | Added `PipelineLogger`, logging config, and structured logs across handlers and strategies |
| 14 | Cursor | What is still missing? | Re-audited; flagged README/SUBMISSION/Loom and medium.xlsx coverage as remaining |
| 15 | Cursor | medium.xlsx is in sample_data/. | Located the file and confirmed bilingual slash headers and metadata rows in the spreadsheet |
| 16 | Cursor | Enhance fallback matching for `/` headers or add medium.xlsx pipeline test and fix failures. | Added slash-header splitting in `match_cell_to_field`, integration test for medium.xlsx, verified 15 rows extracted |
| 17 | Cursor | In codebase, no missing features and logic, right? | Confirmed core brief requirements were implemented; noted submission/docs as the main gap |
| 18 | Cursor | Gimme curl script for testing. | Added `scripts/test_extract.sh` and `scripts/test_extract.ps1` for all sample files and error cases |
| 19 | Cursor | Shared terminal output from curl on Windows (Invoke-WebRequest error). | Diagnosed PowerShell `curl` alias issue; updated script/docs to use `curl.exe` |
| 20 | Cursor | Why no log for reason why it goes to fallback? | Reviewed logging gaps in `DetectHeaderHandler` |
| 21 | Cursor | Primary failed or empty output should go to fallback — add log with reason. | Added `LLMHeaderDetectionError.reason` codes and fallback logs with `reason=` / `detail=` |
| 22 | Cursor | Shared OpenAI 400 error: invalid schema for `column_mapping` dict in response_format. | Replaced `column_mapping` dict with `columns: list[{column_index, canonical_field}]` for strict JSON schema; updated tests |
| 23 | Cursor | Is medium.xlsx extract output correct? (shared JSON response) | Verified row counts, header row 4, missing-VIN warnings, TOTAL row rejected against source file |
| 24 | Cursor | Shared hard.csv extract output — is it correct? | Verified 19 rows, junk/page-break handling, year/USD warnings; noted LLM misses secondary header on row 14 |
| 25 | Cursor | Add .gitignore file. | Created `.gitignore` covering `.env`, Python artifacts, venv, pytest cache, IDE files |
| 26 | Cursor | Shared `git add` failure: unable to write new index file on D: drive. | Diagnosed Windows index-write issue; suggested re-init, antivirus exclusion, or `GIT_INDEX_FILE` workaround |
| 27 | Cursor | Complete SUBMISSION.md section 1 with repo link https://github.com/prosdev0107/minca-build-test | Filled repo URL, one-line summary, run commands, and endpoint list |
| 28 | Cursor | Complete SUBMISSION.md section 2 (architecture decisions). | Wrote pipeline overview, header detection, mapping, validation status rules, skipped scope, trade-offs |
| 29 | Cursor | Complete trade-off item 1 (async ingest pipeline with caching). | Documented sequential async vs true I/O parallelism and LLM result caching at scale |
| 30 | Cursor | Complete SUBMISSION.md section 3 (tests). | Listed test coverage by file, added `pytest tests/ -v`, recorded 49 passed |
| 31 | Cursor | Complete SUBMISSION.md section 4 (AI tool usage log). | Compiled this chronological log from the build session |

---

## 5. Screen recording (Loom walkthrough)

> Public or shared link. Walk a reviewer through your repo: how the code is organized, what happens when the LLM fails, and how you'd extend it. ~10 minutes is enough.

**Link:** https://www.loom.com/share/b460100cd0064f8bb9840b996a902d5b

**Recording tool used:** Loom / OBS / QuickTime / other: Loom

---

## 6. Self-reported timing

| | Time |
|---|---|
| Start (when you opened the brief) | |
| End (when you stopped editing) | |
| Total elapsed | |
| Did you go over the 4–5h target? | yes / no — by how much? |
| Did you hit the 6h hard stop? | yes / no |
Start: 05:50 PM
End: 07:20 PM
Total elapse: 1h 30m
Did you go over the 4–5h target?: yes
---

## 7. Honesty clause

By signing below I confirm:

- No human other than me assisted with this exercise.
- The AI tool usage log above is complete — every prompt I sent is included.
- The screen recording is unedited.
- I did not search for, copy from, or adapt a publicly posted MincaAI take-home solution.
- **File deletion:** Upon submitting this assessment, I confirm that I will immediately delete all files related to this test from my machine — including the zip, all extracted files, any local git repositories, screen recordings stored locally, and any copies in cloud storage (Google Drive, Dropbox, iCloud, etc.). The only copy that should exist after submission is the one I sent to MincaAI. By submitting, I agree to this deletion. MincaAI reserves the right to ask me to confirm deletion at any point during or after the recruitment process.

**Name:** Martin Murcia

**Date:** 06/02/2026

**Signature (typed name is fine):** Martin Murcia

