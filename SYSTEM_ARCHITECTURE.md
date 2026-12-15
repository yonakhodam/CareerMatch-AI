# One local origin

```text
Chrome / tab memory
  | static HTML, JS, CSS from frontend/out
  | X-Local + raw POST on 127.0.0.1:8765
FastAPI / backend/main.py
  | parse -> bounded temp directory -> integration/parse.py -> WP1 parser -> review
  | recommend(reviewed processed_text)
  v
integration/runtime.py -> WP3 CareerMatch.recommend
  | WP2Adapter -> WP1 parser and standardization, WP2 retrieval and gate
  | WP3 normalized components, ranked results, gaps and evidence
  + WP2 catalog descriptions by exact ID -> same tab
```

One Uvicorn process loads one verified engine. Next is a build tool. Static export avoids a second server, an internet font provider, network model calls and cross-origin configuration. No client scoring. The gateway, admin, login, owner cookies, Prisma, saved submissions, uploaded assets and contact workflow were retired. No migration of old records. No server resume store or retrieval by guessed ID. Clear discards the tab state after confirmation. A review request runs the file parser in a disposable child. Analysis calls WP3 once on reviewed text, preserving its own standardization and provenance. WP1 review vocabulary may differ from the WP2 corpus-restricted features. Technical details use the source language.

Body size is bounded while streaming. One CPU task at a time, concurrent scoring returns 429. Loopback host allowlist, same-origin check, custom POST header, no CORS, no-store, no raw request access logs. Local users sharing a Windows session are trusted. Stop before leaving the machine.
