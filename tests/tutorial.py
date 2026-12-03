import os,sys,pathlib
CHROME=os.environ.get("CHROME") or None
OUT=pathlib.Path(__file__).resolve().parent/"out";OUT.mkdir(exist_ok=True)
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
URL=GAME
async def ev(pg,js): return await pg.evaluate(js)
async def click_target(pg,button='left',hold=0):
    tg=None
    for i in range(5):
        tg=await ev(pg,"()=>{const t=__DH.tutTarget();if(!t||t.core||t.player)return null;return {x:t.tx*20+10-__DH.cam.x,y:t.ty*20+10-__DH.cam.y}}")
        if not tg: return False
        await pg.mouse.move(tg['x'],tg['y']); await pg.wait_for_timeout(120)
    if hold: await pg.mouse.down(button=button); await pg.wait_for_timeout(hold); await pg.mouse.up(button=button)
    else: await pg.mouse.click(tg['x'],tg['y'],button=button)
    return True
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        ctx=await b.new_context(viewport={'width':960,'height':740},locale='id-ID')
        pg=await ctx.new_page()
        errs=[]
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        pg.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
        await pg.goto(URL); await pg.wait_for_timeout(500)
        print('default lang',await ev(pg,"()=>document.documentElement.lang"))  # English is the main language
        await pg.click('#langSw [data-lang="id"]'); await pg.wait_for_timeout(300)
        await pg.screenshot(path=str(OUT/'v4_00_menu_id.png'))
        await pg.click('#startBtn');await pg.wait_for_timeout(150);await pg.click('#mdChal'); await pg.wait_for_timeout(500)
        print('mode after start',await ev(pg,"()=>__DH.mode"))
        await pg.screenshot(path=str(OUT/'v4_01_intro_id.png'))
        await pg.click('#introGo'); await pg.wait_for_timeout(600)
        await pg.screenshot(path=str(OUT/'v4_02_step1_id.png'))
        for i in range(10):
            if await ev(pg,"()=>__DH.S.tut")!=0: break
            await click_target(pg,'left',800)
        print('tut',await ev(pg,"()=>__DH.S.tut"))
        await pg.wait_for_timeout(300)
        await pg.screenshot(path=str(OUT/'v4_03_step2_id.png'))
        await pg.keyboard.press('b'); await pg.wait_for_timeout(300)
        await pg.screenshot(path=str(OUT/'v4_04_shop_id.png'))
        await pg.click('[data-buy="t:bolt"]'); await pg.wait_for_timeout(200)
        await click_target(pg); await pg.wait_for_timeout(200)
        await pg.keyboard.press('3')
        for i in range(4): await click_target(pg); await pg.wait_for_timeout(150)
        print('tut',await ev(pg,"()=>__DH.S.tut"))
        # help key opens intro, Enter back
        await pg.keyboard.press('h'); await pg.wait_for_timeout(200); print('help mode',await ev(pg,"()=>__DH.mode"))
        await pg.keyboard.press('Enter'); await pg.wait_for_timeout(200); print('back mode',await ev(pg,"()=>__DH.mode"))
        await pg.keyboard.press('n'); await pg.wait_for_timeout(300); await pg.keyboard.press('1')
        for i in range(60):
            await pg.mouse.move(120 if i%2 else 840,400); await pg.mouse.down(); await pg.wait_for_timeout(500); await pg.mouse.up()
            await ev(pg,"()=>{__DH.core.hp=__DH.core.maxHp}")  # this test checks the flow, not the fight
            if await ev(pg,"()=>__DH.mode")!='play': break
        # on a slow machine the night may still be running: finish it, then wait for the morning screen
        if await ev(pg,"()=>__DH.mode")=='play': await ev(pg,"()=>{const D=__DH;D.enemies.length=0;D.S.spawnQ=[]}")
        for i in range(40):
            if await ev(pg,"()=>__DH.mode")!='play': break
            await pg.wait_for_timeout(250)
        print('mode',await ev(pg,"()=>__DH.mode"))
        await pg.screenshot(path=str(OUT/'v4_05_perk_id.png'))
        await pg.keyboard.press('1')
        for i in range(20):
            if await ev(pg,"()=>__DH.mode")=='play': break
            await pg.wait_for_timeout(100)
        await pg.wait_for_timeout(200)
        # switch to english via pause
        await pg.keyboard.press('Escape'); await pg.wait_for_timeout(200)
        for _ in range(8):  # the pause button cycles through the languages
            if await ev(pg,"()=>document.documentElement.lang")=='en': break
            await pg.click('#langBtn2'); await pg.wait_for_timeout(200)
        print('lang after cycling',await ev(pg,"()=>document.documentElement.lang"))
        await pg.screenshot(path=str(OUT/'v4_06_pause_en.png'))
        await pg.keyboard.press('Escape'); await pg.wait_for_timeout(300)
        await pg.screenshot(path=str(OUT/'v4_07_day2_en.png'))
        print('\n'.join(errs) or 'NO ERRORS')
        await b.close()
asyncio.run(main())
