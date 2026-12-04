import os,sys,pathlib,json
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# Version 1.5 world features: world size (Small / Medium / Large), size in the world code and the save,
# saves from before v1.5 (240x130) still load.
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        pg=await b.new_page(viewport={'width':1280,'height':760});errs=[];fails=[]
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        pg.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
        ev=pg.evaluate
        def check(name,ok,detail=''):
            print(('ok   ' if ok else 'FAIL ')+name+(f' -> {detail}' if detail!='' else ''))
            if not ok: fails.append(name)
        async def fresh(meta=None):
            await ev("()=>{if(window.__DH)__DH.setModeRaw('menu')}")
            await ev("(m)=>{localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_meta',JSON.stringify(m))}",meta or {'shards':300})
            await pg.reload();await pg.wait_for_timeout(500)
        DIM="()=>[__DH.W,__DH.H,__DH.WSZ,__DH.tiles.length,__DH.explored.length,__DH.surf.length]"
        await pg.goto(GAME);await pg.wait_for_timeout(300);await fresh()

        # ---- world size picker
        check('menu world is Medium 240x160',await ev(DIM)==[240,160,'m',240*160,240*160,240])
        await pg.click('#startBtn');await pg.wait_for_timeout(500)
        check('Medium is picked by default',await ev("()=>document.querySelector('#sizeSeg .on').dataset.sz")=='m')
        await pg.click('#sizeSeg [data-sz="l"]');await pg.wait_for_timeout(100)
        check('the size choice is remembered',await ev("()=>__DH.META.sel.size")=='l' and '320' in await pg.inner_text('#sizeH'))
        await pg.click('#mdChal');await pg.wait_for_timeout(700)
        check('a Large world is 320x160',await ev(DIM)==[320,160,'l',320*160,320*160,320])
        check('minimap and big map canvases follow the size',await ev("()=>{const m=__DH.mini,b=document.getElementById('bigmap');return m.width===320&&m.height===160&&b.width===1280&&b.height===640}"))
        check('ore and chests scale with the width',await ev("()=>__DH.chests.length")>18,await ev("()=>__DH.chests.length"))
        code=await ev("()=>__DH.worldCode()")
        check('world code of a Large world ends in -L',code.endswith('-L'),code)
        await ev("()=>{__DH.buildFF();__DH.tick(60)}")
        check('flow field covers the whole Large world',await ev("()=>__DH.FF.length")==320*160)
        await ev("()=>__DH.save()")
        sv=await ev("()=>JSON.parse(localStorage.getItem('deephold_save_ch'))")
        check('the save keeps the size',sv.get('sz')=='l')
        # Play again keeps the size of the world just played
        await ev("()=>{__DH.setModeRaw('menu');__DH.start()}");await pg.wait_for_timeout(300)
        check('Play again keeps the world size',(await ev(DIM))[2]=='l')
        # load the saved Large world after the menu world is Medium again
        await ev("()=>{__DH.setModeRaw('menu');__DH.newRun()}")
        check('a fresh newRun is Medium',(await ev(DIM))[:3]==[240,160,'m'])
        await ev("(d)=>localStorage.setItem('deephold_save_ch',JSON.stringify(d))",sv)
        ok=await ev("()=>__DH.load('ch')")
        check('a Large save loads at 320x160',ok and await ev(DIM)==[320,160,'l',320*160,320*160,320])

        # ---- world code with a size suffix
        await ev("()=>__DH.setModeRaw('menu')")
        check('parseSize reads -S/-L',await ev("()=>[__DH.parseSize('k3j9a-s'),__DH.parseSize('K3J9A-L'),__DH.parseSize('k3j9a'),__DH.parseSize('my world')].join(',')")=='s,l,,')
        check('the seed ignores the size suffix',await ev("()=>__DH.parseSeed('ABC12-L')===__DH.parseSeed('abc12')"))
        await ev("()=>{__DH.META.sel.size='m';document.getElementById('startBtn').click()}");await pg.wait_for_timeout(400)
        await pg.fill('#seedIn','abc12-s');await pg.click('#mdCozy');await pg.wait_for_timeout(700)
        d=await ev(DIM)
        check('a code with -S makes a Small world',d[:3]==[180,160,'s'],d)
        check('the code is shown with its suffix',await ev("()=>__DH.worldCode()")=='ABC12-S')
        check('the code does not change the picked size',await ev("()=>__DH.META.sel.size")=='m')
        # Daily Challenge is always Medium
        await ev("()=>{__DH.setModeRaw('menu');__DH.META.sel.size='s';__DH.META.sel.mode='daily';__DH.start(undefined,'s')}");await pg.wait_for_timeout(300)
        check('Daily Challenge is always Medium',(await ev(DIM))[:3]==[240,160,'m'])

        # ---- a save from before v1.5 (240x130, no size field) still loads
        await fresh()
        await ev("()=>{__DH.META.sel.mode='cozy';__DH.newRun(undefined,'o');__DH.S.day=4;__DH.save()}")
        sv=await ev("()=>{const d=JSON.parse(localStorage.getItem('deephold_save'));delete d.sz;localStorage.setItem('deephold_save',JSON.stringify(d));return d}")
        check('old save has 240x130 tiles',len(sv['surf'])==240)
        await ev("()=>{__DH.setModeRaw('menu');__DH.newRun()}")
        ok=await ev("()=>__DH.load('cz')")
        check('old save loads at 240x130',ok and await ev(DIM)==[240,130,'o',240*130,240*130,240] and await ev("()=>__DH.S.day")==4)
        check('old world code has no suffix',await ev("()=>/^[0-9A-Z]+$/.test(__DH.worldCode())"))
        await ev("()=>__DH.setModeRaw('play')")
        await ev("()=>{__DH.buildFF();__DH.tick(90)}")
        check('old world plays (flow field 240x130)',await ev("()=>__DH.FF.length")==240*130)
        # continue from the menu button too
        await ev("()=>{__DH.save();__DH.setModeRaw('menu');__DH.newRun()}")
        await pg.reload();await pg.wait_for_timeout(500)
        await pg.click('#contBtn');await pg.wait_for_timeout(600)
        check('Continue loads the old world',await ev(DIM)==[240,130,'o',240*130,240*130,240] and await ev("()=>__DH.mode")=='play')
        # a broken size is refused
        await ev("()=>{__DH.setModeRaw('menu');const d=JSON.parse(localStorage.getItem('deephold_save'));d.sz='zz';localStorage.setItem('deephold_save',JSON.stringify(d))}")
        check('a save with an unknown size is ignored',await ev("()=>__DH.readSave('cz')")is None)

        await b.close()
        print('\nERRORS:',errs if errs else 'NO ERRORS' if not fails else '')
        if fails: print('FAILED:',fails);sys.exit(1)
        if errs: sys.exit(1)
asyncio.run(main())
