import os,sys,pathlib
CHROME=os.environ.get("CHROME") or None
OUT=pathlib.Path(__file__).resolve().parent/"out";OUT.mkdir(exist_ok=True)
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
URL=GAME
async def ev(pg,js): return await pg.evaluate(js)
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        pg=await b.new_page(viewport={'width':1280,'height':760});errs=[]
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        pg.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
        await pg.goto(URL);await pg.wait_for_timeout(300)
        await ev(pg,"()=>{localStorage.clear();localStorage.setItem('deephold_tut','1')}");await pg.reload();await pg.wait_for_timeout(500)
        await pg.click('#startBtn');await pg.wait_for_timeout(300);await pg.screenshot(path=str(OUT/'c_modes.png'))
        await pg.click('#mdCozy');await pg.wait_for_timeout(500)
        print('cozy',await ev(pg,"()=>__DH.S.cozy"),'mode',await ev(pg,"()=>__DH.mode"))
        t0=await ev(pg,"()=>__DH.S.t");await ev(pg,"()=>__DH.tick(300)");print('timer frozen',t0==await ev(pg,"()=>__DH.S.t"))
        await pg.screenshot(path=str(OUT/'c_day.png'))
        # smart tool: hold LMB on a solid tile next to player
        await ev(pg,"()=>{const D=__DH;D.S.weapons=['blaster']}")
        tile=await ev(pg,"()=>{const D=__DH,W=240,tx=Math.floor((D.P.x+7)/20)+1;let ty=Math.floor(D.P.y/20);while(!D.tiles[ty*W+tx])ty++;return {x:tx*20+10-D.cam.x,y:ty*20+10-D.cam.y,t:D.tiles[ty*W+tx]}}")
        m0=await ev(pg,"()=>__DH.S.mined");await pg.mouse.move(tile['x'],tile['y']);await pg.mouse.down();await pg.wait_for_timeout(1500);await pg.mouse.up()
        print('tile',tile['t'],'smart mined',await ev(pg,"()=>__DH.S.mined")-m0,'tool',await ev(pg,"()=>__DH.P.tool"))
        # quests progress
        await ev(pg,"()=>{__DH.S.cMined=20;__DH.tick(10)}");print('quest idx',await ev(pg,"()=>__DH.S.quest"),'copper',await ev(pg,"()=>__DH.S.ore.c"))
        # night via button, auto-shoot, dormant
        await ev(pg,"()=>{__DH.S.day=2}");await pg.click('#nightBtn');await pg.wait_for_timeout(200)
        if await ev(pg,"()=>__DH.mode")=='brief': await pg.click('#brGo');await pg.wait_for_timeout(200)  # the night briefing (Risky/Danger) asks first
        print('phase',await ev(pg,"()=>__DH.S.phase"),'queued',await ev(pg,"()=>__DH.S.spawnQ.length"))
        await ev(pg,"()=>{const D=__DH;for(let k=0;k<3;k++)D.spawnAt('crawler',D.P.x+120+k*20,D.P.y+D.P.h)}")
        b0=await ev(pg,"()=>__DH.S.kills");await ev(pg,"()=>__DH.tick(120)");print('auto-shoot kills',await ev(pg,"()=>__DH.S.kills")-b0)
        c0=await ev(pg,"()=>__DH.S.ore.c");await ev(pg,"()=>{__DH.core.hp=0}");await ev(pg,"()=>__DH.tick(5)")
        print('after dormant mode',await ev(pg,"()=>__DH.mode"),'phase',await ev(pg,"()=>__DH.S.phase"),'ease',await ev(pg,"()=>__DH.S.ease"),'core',await ev(pg,"()=>Math.round(__DH.core.hp)"),'copper',c0,'->',await ev(pg,"()=>__DH.S.ore.c"))
        if await ev(pg,"()=>__DH.mode")=='perk': await pg.keyboard.press('1');await pg.wait_for_timeout(200)
        # villagers arrive
        await ev(pg,"()=>{const D=__DH;D.S.day=5;D.S.cMined=99;D.S.chestsOpened=1;for(let k=0;k<3;k++)D.villageDawn()}")
        print('vil',await ev(pg,"()=>Object.keys(__DH.S.vil).join(',')"))
        await ev(pg,"()=>{const D=__DH;D.S.ore.c=500;D.S.ore.i=200;D.S.ore.x=50;for(const k of ['fire','lamp','garden','farm','pet'])D.buy('v:'+k)}")
        print('deco',await ev(pg,"()=>Object.keys(__DH.S.deco).join(',')"),'comfort',await ev(pg,"()=>__DH.comfort()"))
        await ev(pg,"()=>{const D=__DH;D.S.phase='day';D.S.weather='clear';D.P.x=D.core.x-150;D.P.y=D.core.y-10;D.P.vy=0}")
        await ev(pg,"()=>__DH.tick(60)");await pg.wait_for_timeout(300)
        await ev(pg,"()=>{const D=__DH;D.cam.x=D.core.x-560;D.cam.y=D.core.y-330}");await pg.wait_for_timeout(200);await pg.screenshot(path=str(OUT/'c_village.png'))
        # talk to nearest NPC
        await ev(pg,"()=>{const D=__DH,n=D.S.vil.mira;D.P.x=n.col*20+10-7;D.P.y=(n.gy-3)*20;D.P.vy=0}");await ev(pg,"()=>__DH.tick(30)")
        await pg.keyboard.press('f');await pg.wait_for_timeout(300);print('npc mode',await ev(pg,"()=>__DH.mode"))
        await pg.screenshot(path=str(OUT/'c_npc.png'))
        btn=await pg.query_selector('#npcSv [data-sv="0"]')
        i0=await ev(pg,"()=>__DH.S.ore.i");await btn.click();print('trade iron',i0,'->',await ev(pg,"()=>__DH.S.ore.i"))
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(150)
        # night village shot with rain
        await ev(pg,"()=>{const D=__DH;D.S.weather='rain';D.startNight(false);D.S.spawnQ=[];D.tick(80)}")
        await ev(pg,"()=>{const D=__DH;D.cam.x=D.core.x-560;D.cam.y=D.core.y-330}");await pg.wait_for_timeout(300);await pg.screenshot(path=str(OUT/'c_night_rain.png'))
        await pg.keyboard.press('j');await pg.wait_for_timeout(300);print('journal',await ev(pg,"()=>__DH.mode"));await pg.screenshot(path=str(OUT/'c_journal.png'));await pg.keyboard.press('Escape')
        await pg.keyboard.press('b');await pg.wait_for_timeout(300);await ev(pg,"()=>{document.querySelector('#gridVil').scrollIntoView()}");await pg.wait_for_timeout(200);await pg.screenshot(path=str(OUT/'c_shop.png'));await pg.keyboard.press('Escape')
        # save/load roundtrip
        await ev(pg,"()=>__DH.save()");sv=await ev(pg,"()=>{const d=JSON.parse(localStorage.getItem('deephold_save'));return [d.S.cozy,Object.keys(d.S.vil).length,Object.keys(d.S.deco).length,d.S.quest]}");print('save',sv)
        print(errs or 'NO ERRORS');await b.close()
asyncio.run(main())
