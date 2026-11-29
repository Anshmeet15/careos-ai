# Local performance rehearsal

Measured on 28 November 2026 on Windows with Docker Desktop Linux containers, an Intel Core i5-11400H and approximately 16.8 GB physical RAM. Docker reported 12 logical CPUs and 8.14 GB RAM. The isolated stack contained one synthetic patient, one completed visit, and one original image at the start of the HTTP benchmark. These numbers describe a development rehearsal with Django runserver.

The internal LAN client made 50 requests per operation with four concurrent client threads, after five warm-up requests. HTTP time covers the client round trip and body read. Django timing covers request handling. SQL time aggregates database cursor execution per request and includes Docker-side scheduling overhead. All durations are in milliseconds.

| Metric | Baseline p50 | Baseline p95 | Updated p50 | Updated p95 |
| --- | ---: | ---: | ---: | ---: |
| Dashboard HTTP | 104.314 | 149.939 | 99.164 | 139.664 |
| Dashboard Django | 89.859 | 129.574 | 82.566 | 132.804 |
| Dashboard SQL | 41.098 | 75.654 | 34.465 | 61.772 |
| Dashboard query count | 9 | 9 | 6 | 6 |
| Patient search HTTP | 67.400 | 109.788 | 68.476 | 128.700 |
| Patient search Django | 55.162 | 87.199 | 58.338 | 96.353 |
| Patient search SQL | 22.279 | 44.528 | 17.807 | 41.101 |
| Patient search query count | 5 | 5 | 5 | 5 |

Four dashboard counts were separate SQL statements. A PostgreSQL filtered aggregate now returns them together and leaves the role-filtered queue query intact. The query count and SQL percentiles decreased. Dashboard Django p95 and search HTTP p95 rose in this run. Production capacity and behaviour with a populated clinic database are unverified.

## OCR workload

Twenty English 1300 × 450 synthetic PNG submissions at four concurrent clients completed with one Celery worker process. Queue time runs from before message publication to worker task entry. Runtime includes loading the original, Tesseract, and persisting the result.

| Metric | p50 ms | p95 ms |
| --- | ---: | ---: |
| Queue time | 596.076 | 978.822 |
| Worker runtime | 267.892 | 443.581 |

Instrumentation is opt-in for the isolated rehearsal. HTTP timing emits timings and query counts only. Worker timing emits outcome and durations. Local Docker JSON logs rotate at 10 MB with up to three files per service. Routine Django and gateway request-path logs are suppressed.

## Desktop action to render

Headless Microsoft Edge at 1440 × 900 measured the time from the Dashboard button click to KPI insertion plus two animation frames. The browser used the separate localhost stack, a single authenticated tab and 30 measured clicks after five warm-ups.

| Metric | Baseline p50 | Baseline p95 | Updated p50 | Updated p95 |
| --- | ---: | ---: | ---: | ---: |
| Dashboard click to render | 130.6 ms | 170.2 ms | 125.1 ms | 225.0 ms |

The updated run overlapped the restore rehearsal on the same host. These two samples do not establish a browser-tail latency improvement.
