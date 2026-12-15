# Windows installation

Extract to a short path such as E:\CM. In cmd.exe, from the folder containing README.md

```bat
py -3.12 -V
node -v
npm -v
restore_runtime.bat
py -3.12 verify_runtime.py
setup.bat
run.bat
```

Install 64-bit Python 3.12 and Node 22 first. Place the authentic runtime ZIP beside restore_runtime.bat. A successful check prints VERIFIED dbb920c2de4b68651006. Setup creates .venv, uses the Python pins, checks loading, installs the npm lock and rebuilds frontend/out. It needs registry access or matching local caches. It never trains or downloads weights. Use http://127.0.0.1:8765/ready to confirm 1167 jobs. Stop with Ctrl+C. Keep that port free. Run run_tests.bat for the API suite and run_tests.bat browser for the same suite plus installed Google Chrome. The optional recording flag for tests/browser.py requires Playwright FFmpeg and imageio-ffmpeg. Do not copy environments to another laptop.

Try demo/resume.pdf for five HR jobs, low.txt for three matches, out_of_domain_resume.txt for abstention, and manual Welcome for insufficient claims. DOCX, TXT and PDF examples are synthetic.
