# Local HTTP contract

GET /live returns {"live":true}. GET /ready requires verified artifacts and returns configuration, versions and job count. A failed initialization returns 503. GET /openapi.json describes response schemas. Raw body types are specified here.

POST /parse/{ext} with X-Local: 1 and raw bytes. ext is txt, docx or pdf. Use text/plain UTF-8, application/vnd.openxmlformats-officedocument.wordprocessingml.document or application/pdf respectively. Generic application/octet-stream requires the same file validation. The URL extension is derived from the browser filename. No original name is submitted. The WP1 object carries resume_text, processed_text, skills, evidence, education_level, years_experience, provenance and warnings. Review locally and send processed_text for the same analysis.

POST /recommend accepts raw UTF-8 text/plain with X-Local: 1. Example from the root in PowerShell

```powershell
curl.exe -H "X-Local: 1" -H "Content-Type: text/plain" --data-binary "@demo/resume.txt" http://127.0.0.1:8765/recommend
```

Selected response fields from the synthetic example

```json
{"status":"MATCH","n_returned":5,"n_jobs_scored":1167,"configuration_id":"dbb920c2de4b68651006"}
```

The private baseline demo/sample_output.json contains the full upstream example. The API adds descriptions keyed by string job IDs and input_warnings. latency_sec varies. job_index is the catalog position, rank the upstream returned order. WP2 standalone ok/partial/no_match is separate. WP3 returns HTTP 200 for MATCH, LOW_CONFIDENCE (under five passed), NO_MATCH (none passed) and INSUFFICIENT_INFORMATION (no usable skills). No result padding. Null means unavailable. Inspect X-Request-ID and Server-Timing on processed requests. Error statuses include 403 origin, 413 bytes, 415 type, 422 empty/unreadable/length, 429 busy, 500 internal, 503 readiness and 504 parser timeout.
