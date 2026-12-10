"""Runs the Burrowlight regression tests. Usage:
   pip install playwright && python -m playwright install chromium
   python tests/run_all.py            # fast suite (~5 min)
   python tests/run_all.py --soak     # + 13-night soak in both modes (~15 min)
Set CHROME=/path/to/chrome to use an installed Chrome instead of Playwright's Chromium.
After `npm install`, the Electron shell test (tests/electron_app.js) runs too."""
import os,shutil,subprocess,sys,pathlib
here=pathlib.Path(__file__).resolve().parent
suite=['smoke.py','tutorial.py','cozy.py','gamepad.py','flowfield.py','i18n.py','save.py','touch.py','demo.py','content.py','extras.py','combat.py','padui.py','world.py','farm.py','curses.py','build.py','shop.py','bestiary.py','monsters.py','hero.py','coop.py','music.py','access.py','achv17.py','fungal.py','regrow.py','polish.py','advisor.py','guide.py','oreleft.py','newland.py','worlds.py','worlds2.py','worlds3.py','worlds4.py','rebuild.py','sky.py','fill.py','autoplace.py','repair.py','slots.py','deck.py','netcoop.py','skinshop.py']+(['soak_challenge.py','soak_cozy.py'] if '--soak' in sys.argv else [])
failed=[]
def run(name,cmd):
    print(f'\n=== {name}',flush=True)
    try: r=subprocess.run(cmd,capture_output=True,text=True,timeout=900,cwd=str(here.parent))
    except subprocess.TimeoutExpired:
        print('timed out after 15 minutes'); failed.append(name); return
    out=(r.stdout+r.stderr).strip().splitlines()
    print('\n'.join(out[-8:]))
    # a test can print NO ERRORS for one part and FAILED for another: any FAILED line fails the file
    if r.returncode!=0 or not any('NO ERRORS' in l for l in out) or any(l.startswith('FAILED') for l in out): failed.append(name)
for t in suite: run(t,[sys.executable,str(here/t)])
node=shutil.which('node')
# Gems shop: server (mock Steam), desktop client (pinned TLS), and both together. Plain Node, no npm packages.
for t in ['shop_server.js','shop_client.js','shop_e2e.js']:
    if node: run(t,[node,str(here/t)])
    else: print(f'\n=== {t}\nNode.js not found: the shop tests need it (no npm packages)'); failed.append(t)
if node and (here.parent/'node_modules'/'electron').is_dir():
    cmd=[node,str(here/'electron_app.js')]
    if sys.platform.startswith('linux') and not os.environ.get('DISPLAY') and shutil.which('xvfb-run'):
        cmd=['xvfb-run','-a','-s','-screen 0 1920x1080x24']+cmd
    run('electron_app.js',cmd)
else:
    print('\n=== electron_app.js\nskipped (run `npm install` first)')
print('\nRESULT:', 'ALL PASSED' if not failed else 'FAILED: '+', '.join(failed))
sys.exit(1 if failed else 0)
