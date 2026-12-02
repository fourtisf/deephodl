"""Runs the DEEPHOLD regression tests. Usage:
   pip install playwright && python -m playwright install chromium
   python tests/run_all.py            # fast suite (~3 min)
   python tests/run_all.py --soak     # + 13-night soak in both modes (~15 min)
Set CHROME=/path/to/chrome to use an installed Chrome instead of Playwright's Chromium."""
import subprocess,sys,pathlib
here=pathlib.Path(__file__).resolve().parent
suite=['smoke.py','tutorial.py','cozy.py','gamepad.py']+(['soak_challenge.py','soak_cozy.py'] if '--soak' in sys.argv else [])
failed=[]
for t in suite:
    print(f'\n=== {t}',flush=True)
    r=subprocess.run([sys.executable,str(here/t)],capture_output=True,text=True,timeout=900)
    out=(r.stdout+r.stderr).strip().splitlines()
    print('\n'.join(out[-8:]))
    if r.returncode!=0 or not any('NO ERRORS' in l for l in out): failed.append(t)
print('\nRESULT:', 'ALL PASSED' if not failed else 'FAILED: '+', '.join(failed))
sys.exit(1 if failed else 0)
