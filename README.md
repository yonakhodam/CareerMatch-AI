# CareerMatch AI

Private team source for iWISE 2026 Challenge 14. Explore historical roles with local matching, resume review and explainable skill gaps. English and Persian controls. Never use for automated rejection.

## Windows quick start

Extract this source, place CareerMatch_AI_Runtime_Artifacts.zip beside restore_runtime.bat and run restore_runtime.bat, setup.bat, then run.bat in that order. Use Python 3.12 x64 with py launcher and Node 22 with npm. Internet may be required for dependencies. The archive is private and is never part of Git. No external model, account or database. Open http://127.0.0.1:8765 and upload demo/resume.pdf. Stop with Ctrl+C.

## Evidence

WP2 v3 and WP3 v1 achieved historical validation NDCG@10 of 0.123187 and 0.131383. Test values were 0.123219 and 0.123933. The paired Test interval includes zero. Rankings describe agreement with observed associations, never a probability of employment. Independent annotations remain incomplete. See SCIENTIFIC_REPORT.md and SCIENTIFIC_LIMITATIONS.md.

## Layout

frontend/ is the Next static export source. backend/ hosts the API and UI. integration/ checks dependencies and invokes the frozen Python engine. models/ holds bound code and configuration, including WP1 under WP2/vendor. research/ contains aggregate dashboard tables. tests/ includes local acceptance and Chrome checks. See INSTALLATION_GUIDE.md, API_DOCUMENTATION.md and ARTIFACT_RECONSTRUCTION_GUIDE.md. Read THIRD_PARTY_LICENSES.md before sharing. The private evidence archive is only for authorized reviewers.
