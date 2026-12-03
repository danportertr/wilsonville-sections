"""Run the whole pipeline: raw data in data/raw -> sections.json (website) and pdfs/.

Usage (from the project root):  python pipeline/build.py           # full build
                                 python pipeline/build.py --from 4  # rerun from step 4
                                 python pipeline/build.py --reassign  # recompute ALL sections (reshuffles!)
Intermediate files (pickles) go in build/.
"""
import subprocess, sys, pathlib, time

ROOT = pathlib.Path(__file__).resolve().parent.parent
STEPS = ['step1_load.py', 'step2_neighborhoods.py', 'step3_blocks.py',
         'step4_sections.py', 'step5_finalize.py', 'step6_pdfs.py']
start = 1
if '--from' in sys.argv:
    start = int(sys.argv[sys.argv.index('--from') + 1])
(ROOT / 'build').mkdir(exist_ok=True)
for n, s in enumerate(STEPS, 1):
    if n < start:
        continue
    t = time.time()
    print(f'== step {n}: {s}', flush=True)
    extra = ['--reassign'] if ('--reassign' in sys.argv and s == 'step4_sections.py') else []
    r = subprocess.run([sys.executable, str(ROOT / 'pipeline' / s)] + extra, cwd=ROOT / 'build')
    if r.returncode:
        sys.exit(f'step {s} failed')
    print(f'   ({time.time() - t:.0f}s)')
# zip the per-section PDFs for emailing
import zipfile
with zipfile.ZipFile(ROOT / 'pdfs' / 'Wilsonville_section_PDFs.zip', 'w', zipfile.ZIP_DEFLATED) as z:
    for p in sorted((ROOT / 'pdfs' / 'sections').glob('*.pdf')):
        z.write(p, p.name)
print('done: sections.json, pdfs/')
