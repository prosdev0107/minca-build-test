# MincaAI — AI Engineer Take-Home

> ⚠️ **Important:** Upon submission, you are required to delete all files related to this test from your machine and any cloud storage. See the honesty clause in `SUBMISSION.md`.

## Why we're sending this

We've talked. We think you can build. This test exists so we can see how you build LLM-backed systems that have to work on Monday morning when the data is wrong and the model is having a bad day.

It is scoped to **4–5 hours of focused work**, with a hard stop at 6 hours. If you find yourself past 6 hours, stop and submit what you have with a short note on what you'd do next. We'd rather see honest scope than a polished half.

## The problem

Insurance brokers send us spreadsheets of vehicle fleets. The spreadsheets are messy: bilingual headers, metadata blocks at the top, subtotal rows that look like data, missing fields, mixed casing, mixed units, the file is sometimes encoded as Latin-1 because someone in 2009 picked a default and nobody changed it.

Our job is to turn those files into clean, structured records a downstream system can quote against. We do this thousands of times a day, so the pipeline has to be deterministic where it can be and use an LLM where deterministic logic falls over (mostly: figuring out which row is the header when the columns are in two languages).

We want you to build a small version of that.

## What you build

A FastAPI service with one main endpoint:

```
POST /extract
  multipart/form-data: file=<csv|xlsx>
  -> 200 OK, application/json
```

The endpoint:
1. Accepts a CSV or XLSX upload.
2. Detects which row is the header. Headers may be in English, Spanish, or a mix. There may be junk rows above the header (broker name, date, "QUOTE REQUEST", etc.).
3. Maps detected columns to a fixed canonical schema (below).
4. Normalizes per-row values (years, currency amounts, casing, obvious typos).
5. Returns a structured response containing every data row, with per-row validation status and a confidence score.

We've given you three sample files in `sample_data/`. They escalate in nastiness. Your service should handle all three without crashing and produce sensible output for each.

## Canonical output schema

Every row in the input maps to one record in the output. The canonical fields:

| Field | Type | Notes |
|---|---|---|
| `vin` | string \| null | 17 chars when present, uppercase, no spaces. May be missing. |
| `plate` | string \| null | License plate. Uppercase, no spaces. May be missing. |
| `brand` | string | e.g. "TOYOTA", "NISSAN". Uppercase. |
| `model` | string | e.g. "HILUX", "VERSA". Free text but trimmed. |
| `year` | int | 4-digit year. Reject anything outside 1980–2027. |
| `value_mxn` | float \| null | Insured value in Mexican pesos. If the file gives USD, convert at 17.5 MXN/USD and flag it (see warnings). |
| `use` | string \| null | e.g. "PARTICULAR", "CARGA", "PASAJEROS". |

The endpoint response shape:

```json
{
  "header_detection": {
    "row_index": 4,
    "method": "llm" | "fallback",
    "confidence": 0.92
  },
  "records": [
    {
      "row_index": 5,
      "data": { ...canonical fields... },
      "status": "valid" | "warning" | "rejected",
      "warnings": ["usd_converted_to_mxn", "missing_vin"],
      "confidence": 0.88
    },
    ...
  ],
  "summary": {
    "total_rows": 20,
    "valid": 15,
    "warning": 3,
    "rejected": 2
  }
}
```

A row is `rejected` if it cannot produce a record (e.g. no brand and no plate and no VIN — just a subtotal masquerading as a row). A row is `warning` if it produced a record but something needed a guess or a conversion. Otherwise it is `valid`.

## Hard requirements

These are the things we will check for explicitly. If one is missing, the submission is materially weaker.

1. **FastAPI endpoint** matching the contract above. We will `curl` it.
2. **LLM-driven header detection.** Pick any LLM provider (OpenAI, Anthropic, Mistral, local — your call). Use it to identify the header row and to map ambiguous header names to canonical fields.
3. **Deterministic fallback for header detection.** If the LLM call fails, times out, returns malformed JSON, or returns nonsense (e.g. column index out of range, fields that don't exist), the service must fall back to a non-LLM path that still returns a useful response. The fallback does not have to be smart — it has to exist and it has to be exercised by the failure-mode tests we run.
4. **Output validation.** Use Pydantic (or equivalent) to validate every record before returning it. The endpoint must never return malformed JSON.
5. **Per-record confidence.** A number in [0, 1]. Document how you computed it in the README. We don't have a "right answer" for the formula — we want to see that you've thought about it.
6. **No 500s on expected failures.** Empty file, file with no data rows, file where the LLM returns garbage, file with an encoding that isn't UTF-8 — none of these should produce a 500. Surface the problem in the response body with a meaningful status code (4xx where appropriate).
7. **Tests.** At minimum: one unit test that exercises the LLM-failure → fallback path (mock the LLM), and one that exercises a normalization edge case. We don't need full coverage. We need evidence you wrote testable code.

## Explicit non-requirements

Don't spend time on these. They will not be graded.

- Frontend. JSON in, JSON out.
- Database. In-memory is fine.
- Deployment. We run it on our laptop.
- Auth, rate limiting, multi-tenancy, observability stack.
- A specific RAG / vector DB / agent framework. Use one if it's the right tool, but no points for name-dropping.
- Beating us on accuracy. Beat the obvious failure modes instead.
- Any kind of polished UI in the README. A clear README is fine; pretty isn't a goal.

## Tech

- **Python 3.11+.** That's our stack. Use it.
- **FastAPI.** Same reason.
- **Any LLM provider.** OpenAI is the most common pick. If you use a different one, say so in the README. Use your own API key or a free local model — we are not providing credits.
- **Any standard parsing libs** (pandas, openpyxl, polars, chardet, etc.). Use what you'd use at work.

## Submission

When you're done, **email harrison.jones@mincaai.com** with:

1. **A link to your GitHub repository.** If it's private, grant access to `harrison.jones@mincaai.com` (or make it public for review). Your repo should include a README at the root covering:
   - How to run the service locally (one command preferred).
   - Which LLM provider you used and which model.
   - The three biggest trade-offs you made and why.
   - What you'd build next with another day.
2. **A 5–10 minute Loom walkthrough link.** Show the service running against one of the sample files. Talk us through the architecture and the trade-offs. We watch this before we read the code, so make it count. **Do not screen-share a code tour — talk to us about decisions.**

## Time budget

Build it in 4–5 hours of focused work. Hard stop at 6 hours — if you're still going at that point, stop and ship what you have. We track honesty, not heroics.

## Questions

Email harrison.jones@mincaai.com. We'd rather you ask than guess. We won't penalize clarifying questions; we will penalize building something that ignores the brief.
