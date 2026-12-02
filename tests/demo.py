import os,sys,pathlib
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# Demo build (?demo): marked on the menu, stops after 3 nights with a thank-you screen, and can be replayed.
# The full game (no flag) must not show any of it. Link buttons stay hidden while no link is set.
async def night(pg):
    await pg.evaluate("()=>{const D=__DH;D.core.hp=D.core.maxHp;D.startNight(false);D.tick(30);D.enemies.length=0;D.S.spawnQ=[];D.tick(30)}");await pg.wait_for_timeout(500)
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
        # ---- full game: nothing about the demo
        await pg.goto(GAME);await pg.wait_for_timeout(300)
        await ev("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1')}");await pg.reload();await pg.wait_for_timeout(500)
        check('full game: no DEMO tag',not await pg.is_visible('#demoTag'))
        check('link buttons hidden while no link is set',not await pg.is_visible('#lnkSteam') and not await pg.is_visible('#lnkDiscord'))
        await pg.click('#startBtn');await pg.wait_for_timeout(500);await pg.click('#mdChal');await pg.wait_for_timeout(700)
        for n in (1,2,3):
            await night(pg)
            if await ev("()=>__DH.mode")=='perk': await ev("()=>__DH.pickPerk(0)");await pg.wait_for_timeout(200)
        st=await ev("()=>({mode:__DH.mode,day:__DH.S.day})");check('full game goes past night 3',st['mode']=='play' and st['day']==4,st)
        # ---- demo
        await ev("()=>{__DH.setModeRaw('menu');localStorage.clear();localStorage.setItem('deephold_tut','1')}")
        await pg.goto(GAME+'?demo');await pg.wait_for_timeout(600)
        check('demo: DEMO tag on the menu',await pg.is_visible('#demoTag'))
        check('demo: note under the menu',('3' in await pg.inner_text('#bestTxt')),await pg.inner_text('#bestTxt'))
        await pg.click('#startBtn');await pg.wait_for_timeout(500);await pg.click('#mdCozy');await pg.wait_for_timeout(700)
        for n in (1,2):
            await night(pg)
            check(f'demo: night {n} continues',await ev("()=>__DH.mode")=='perk');await ev("()=>__DH.pickPerk(0)");await pg.wait_for_timeout(300)
        await night(pg);await pg.wait_for_timeout(600)
        check('demo ends after night 3',await ev("()=>__DH.mode")=='demo' and await pg.is_visible('#demo'))
        check('thank-you text shown',len((await pg.inner_text('#demo .tagline')).strip())>30)
        check('wishlist button hidden while no link is set',not await pg.is_visible('#dmSteam'))
        check('finished demo game is not kept as a save',await ev("()=>localStorage.getItem('deephold_save')")is None)
        await pg.click('#dmAgain');await pg.wait_for_timeout(600);check('Play again opens the mode picker',await ev("()=>__DH.mode")=='modes')
        await pg.click('#mdCozy');await pg.wait_for_timeout(700);check('a new demo game starts on day 1',await ev("()=>__DH.S.day")==1 and await ev("()=>__DH.mode")=='play')
        if errs: print('\n'.join(errs))
        print('NO ERRORS' if not fails and not errs else f'FAILED: {fails} {len(errs)} page error(s)');await b.close()
asyncio.run(main())
