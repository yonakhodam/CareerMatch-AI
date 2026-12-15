# CareerMatch AI

**iWISE 2026 — Challenge 14 | AI-powered career recommendation and resume analysis**

CareerMatch AI is a local, bilingual career exploration system that analyzes resumes, ranks historical job roles according to their relevance, and provides explainable skill-gap information. It is designed to help users explore career opportunities and identify skills they may wish to develop, rather than make hiring decisions.

> Research prototype for educational and career exploration purposes. Never use this system for automated applicant rejection. Rankings are not probabilities of employment.

## Project objectives

- Extract and review relevant information from resumes.
- Match candidate profiles with historical job roles using machine learning and semantic matching.
- Provide ranked recommendations and explainable skill gaps.
- Evaluate recommendation quality using reproducible ranking metrics.
- Deliver a usable web interface with local inference and English/Persian controls.

## Main features

- Resume upload: text-based PDF (up to 30 pages), DOCX and UTF-8 TXT.
- Direct resume text entry; limits shown by the application are 4 MiB for uploads and 30,000 characters for text.
- Resume review before generating recommendations.
- Ranked career matches and explainable skill gaps.
- English and Persian interface controls, theme controls and model-performance view.
- Local model inference without an external model service, account or database.
- Offline inference after dependencies and runtime artifacts have been installed.

## System architecture

The frontend is a Next.js static export served by the backend, which also hosts the API. The integration layer checks dependencies and invokes the frozen Python recommendation engine. Model code and configuration are bound to the corresponding runtime artifacts.

```mermaid
flowchart TD
    A[Resume file or text] --> B[Web interface - Next.js]
    B --> C[Backend API and resume processing]
    C --> D[Resume review]
    D --> E[Integration layer]
    E --> F[Frozen Python matching engine]
    G[Local runtime artifacts] --> F
    F --> H[Ranked historical roles and skill gaps]
    H --> B
    I[Aggregate research metrics] --> B
```

This diagram describes the logical application flow, not an exact module-level call graph.

## Team and responsibilities

| Member | Workstream | Task IDs |
| --- | --- | --- |
| Delsa | Data preparation and resume/profile processing | D01–D07 |
| Youna | Machine learning and recommendation modeling | M01–M07 |
| Sana | Research, evaluation and validation | R01–R07 |
| Sina | Application, user interface and integration | A01–A07 |

The release acceptance report records 27 of 28 tasks as ready. R01 remains conditionally ready because independent human annotation is incomplete. These are internal team acceptance results, not official competition approval.

## Recommendation methodology

The system combines resume processing, text representations and recommendation ranking. The release includes TF-IDF matrices and neural model weights, with a frozen inference pipeline that reuses trained artifacts rather than retraining at startup.

| Work package | Role |
| --- | --- |
| WP1 | Upstream processing component, bundled under WP2/vendor |
| WP2 v3 | Reference recommendation model used in the reported comparison |
| WP3 v1 | Hybrid recommendation model evaluated against WP2 |
| WP4 | Application integration, interface and release verification |

See [Scientific report](SCIENTIFIC_REPORT.md) and [Scientific limitations](SCIENTIFIC_LIMITATIONS.md) for further research documentation.

## Scientific evaluation

The following historical evaluation results were reported for the final release and recalculated from saved predictions during release verification.

| Metric | WP2 v3 | WP3 v1 |
| --- | ---: | ---: |
| Validation NDCG@10 | 0.123187 | 0.131383 |
| Test NDCG@10 | 0.123219 | 0.123933 |
| Test Hit@10 | 0.599576 | 0.593220 |

NDCG@10 measures ranking quality within the first ten recommendations. Hit@10 measures whether at least one relevant item appears among the first ten under the evaluation protocol. Neither metric is classification accuracy or a probability of employment.

WP3 improved validation NDCG@10 by approximately 6.65% relative to WP2. The absolute test NDCG@10 difference was only 0.000714, and the paired confidence interval includes zero. Test Hit@10 decreased. Therefore, statistically established superiority of WP3 over WP2 cannot be claimed.

### Engineering verification

| Test group | Passed |
| --- | ---: |
| WP1 | 140 |
| WP2 | 114 |
| WP3 | 82 |
| Existing API and integration | 27 |
| New release tests | 7 |
| **Total** | **370** |

The release report records zero failures, errors or skips within the selected suite, two warnings and seven additional research tests outside that suite. Two Chrome test rounds, offline inference, restoration of 40 runtime files and corruption detection were also reported. Four comparison scenarios produced identical outputs before and after repackaging.

### Reported local performance

| Metric | Run 1 | Run 2 |
| --- | ---: | ---: |
| Startup | 24.29 s | 48.97 s |
| Median recommendation latency | 2.44 s | 0.99 s |
| P95 recommendation latency | 2.69 s | 1.08 s |
| PDF processing | 1.11 s | 1.43 s |
| DOCX processing | 1.24 s | 1.39 s |
| TXT processing | 0.91 s | 1.09 s |
| UI loading | 1.51 s | 1.03 s |
| Reported RSS | 335 MB | 343 MB |

These are measurements reported on the release laptop, not guaranteed performance on other devices. A fresh environment on the same laptop was tested; a second physical device was not verified in the release report.

## Repository structure

```text
CareerMatch-AI/
├── .github/
├── backend/                 # API and UI hosting
├── frontend/                # Next.js static export source
├── integration/             # Dependency checks and inference integration
├── models/                  # Bound model code and configuration
├── research/                # Aggregate dashboard tables
├── demo/                    # Demonstration inputs
├── tests/                   # Acceptance and Chrome checks
├── README.md
├── requirements.txt
├── restore_runtime.bat
├── restore_runtime.py
├── verify_runtime.py
├── setup.bat
├── run.bat
└── run_tests.bat
```

## Installation and execution (Windows)

### Prerequisites

- Python 3.12 (64-bit), with the Windows `py` launcher.
- Node.js 22 and npm.
- Internet access or a complete dependency cache for initial setup.
- Authorized access to the matching runtime archive.

Check your environment in PowerShell:

```powershell
py -3.12 --version
node --version
npm --version
```

### 1. Obtain the source and runtime artifacts

Clone the authorized private repository or extract `CareerMatch_AI_GitHub_Ready.zip` into a short path such as `C:\CareerMatch`.

Obtain `CareerMatch_AI_Runtime_Artifacts.zip` (204,544,747 bytes in Release v1) from the authorized team distribution channel.


### 2. Restore the runtime artifacts

Place the runtime ZIP **without extracting it manually** in the project root, next to `restore_runtime.bat`:

```text
C:\CareerMatch\
    restore_runtime.bat
    restore_runtime.py
    verify_runtime.py
    CareerMatch_AI_Runtime_Artifacts.zip
```

Run the following commands from the actual project root:

```powershell
cd C:\CareerMatch
.\restore_runtime.bat
py -3.12 verify_runtime.py
```

Stop if restoration or verification fails. Do not bypass integrity checks. See [Artifact reconstruction guide](ARTIFACT_RECONSTRUCTION_GUIDE.md) for details.

### 3. Install dependencies

```powershell
.\setup.bat
```

### 4. Start the application

```powershell
.\run.bat
```

Allow approximately one minute for startup, then open [http://127.0.0.1:8765](http://127.0.0.1:8765). Keep the terminal open. Stop the application with `Ctrl+C`.

For subsequent launches, normally only `run.bat` is required unless dependencies or runtime artifacts have changed.

### 5. Try the application

1. Upload `demo/resume.pdf` or enter an English resume directly.
2. Select **Review** and inspect the extracted information.
3. Continue to **Matches** to inspect recommendations and skill gaps.
4. Open **Model performance** to explore the reported evaluation results.

Use synthetic or anonymized resumes for demonstrations.

### 6. Run tests

```powershell
.\run_tests.bat
```

## Scientific and practical limitations

- Recommendations describe agreement with historical associations, not verified suitability for every individual or future hiring outcomes.
- Independent human annotation remains incomplete (R01).
- The test confidence interval includes zero; hybrid-model superiority is not established.
- English skill descriptions work best; bilingual interface controls do not establish equal model performance across languages.
- Scanned/image-only PDFs are not supported through OCR.
- Historical roles should not be interpreted as verified live vacancies.
- Performance and compatibility on other physical devices require additional testing.
- Security of every dependency has not been independently guaranteed.

## Privacy, licensing and distribution

The application processes resumes locally according to the release design. Omit personal identifiers and use anonymized demonstration data. Do not use recommendations for automated rejection or other high-stakes hiring decisions.

The repository is intended for authorized private team use. Keep runtime artifacts, private research archives, raw datasets, model weights, recovered runtime files, `.venv` and `node_modules` out of Git. Do not publish the scientific package or runtime assets publicly without permission and a review of third-party licenses and competition rules.

Read [Third-party licenses](THIRD_PARTY_LICENSES.md) before sharing. Private evidence is restricted to authorized reviewers. Local inference does not by itself establish comprehensive privacy or security compliance.

## Additional documentation

- [Installation guide](INSTALLATION_GUIDE.md)
- [API documentation](API_DOCUMENTATION.md)
- [Artifact reconstruction guide](ARTIFACT_RECONSTRUCTION_GUIDE.md)
- [Scientific report](SCIENTIFIC_REPORT.md)
- [Scientific limitations](SCIENTIFIC_LIMITATIONS.md)
- [Third-party licenses](THIRD_PARTY_LICENSES.md)

The separately delivered scientific documentation and release reports contain additional evaluation evidence and acceptance records. Access is subject to team authorization.

---

**CareerMatch AI — iWISE 2026, Challenge 14**  
Release v1 · Educational research prototype
