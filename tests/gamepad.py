import os,sys,pathlib
CHROME=os.environ.get("CHROME") or None
OUT=pathlib.Path(__file__).resolve().parent/"out";OUT.mkdir(exist_ok=True)
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
URL=GAME
MOCK="""()=>{window.__gp={id:'Mock Xbox Controller',connected:true,axes:[0,0,0,0],buttons:Array.from({length:17},()=>({pressed:false,value:0}))};navigator.getGamepads=()=>[window.__gp]}"""
async def ev(pg,js): return await pg.evaluate(js)
async def btn(pg,i,on): await ev(pg,f"()=>{{__gp.buttons[{i}].pressed={str(on).lower()};__gp.buttons[{i}].value={1 if on else 0}}}")
async def tap(pg,i):
    # held for 150 ms: right after a screen opens, a headless frame can take over 100 ms and a shorter press may fall between frames
    await btn(pg,i,True);await pg.wait_for_timeout(150);await btn(pg,i,False);await pg.wait_for_timeout(80)
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        pg=await b.new_page(viewport={'width':1280,'height':760});errs=[]
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        await pg.goto(URL);await pg.wait_for_timeout(300)
        await ev(pg,"()=>{localStorage.clear();localStorage.setItem('deephold_tut','1')}");await pg.reload();await pg.wait_for_timeout(400)
        await ev(pg,MOCK);await pg.wait_for_timeout(100)
        for k in range(4):
            await tap(pg,0);await pg.wait_for_timeout(200)
            print(' A ->',await ev(pg,"()=>__DH.mode"),await ev(pg,"()=>document.activeElement.id"))
            if await ev(pg,"()=>__DH.mode")=='play':break
        if await ev(pg,"()=>__DH.mode")=='intro':
            await tap(pg,0);await pg.wait_for_timeout(200);await tap(pg,0);await pg.wait_for_timeout(300)
        print('mode',await ev(pg,"()=>__DH.mode"),'cozy',await ev(pg,"()=>__DH.S.cozy"))
        x0=await ev(pg,"()=>__DH.P.x")
        await ev(pg,"()=>{__gp.axes[0]=1}");await pg.wait_for_timeout(500);await ev(pg,"()=>{__gp.axes[0]=0}")
        print('moved',round(await ev(pg,"()=>__DH.P.x")-x0))
        await ev(pg,"()=>{__gp.axes[2]=1;__gp.axes[3]=-.2}");await pg.wait_for_timeout(100)
        await btn(pg,7,True);await pg.wait_for_timeout(300);await btn(pg,7,False)
        print('aim',round(await ev(pg,"()=>__DH.P.aim"),2))
        await tap(pg,5);print('tool after RB',await ev(pg,"()=>__DH.P.tool"))
        await tap(pg,3);await pg.wait_for_timeout(150);print('mode after Y',await ev(pg,"()=>__DH.mode"))
        await tap(pg,1);await pg.wait_for_timeout(150);print('mode after B',await ev(pg,"()=>__DH.mode"))
        await tap(pg,9);await pg.wait_for_timeout(150);print('mode after Start',await ev(pg,"()=>__DH.mode"))
        await tap(pg,9);await pg.wait_for_timeout(150);print('mode after Start2',await ev(pg,"()=>__DH.mode"))
        await tap(pg,8);await pg.wait_for_timeout(200);mm=await ev(pg,"()=>__DH.mode");print('mode after Back',mm)
        await tap(pg,1);await pg.wait_for_timeout(200);mb=await ev(pg,"()=>__DH.mode");print('mode after B on the map',mb)
        if mm!='map' or mb!='play': errs.append('Back should open the big map and B close it')
        print(errs or 'NO ERRORS');await b.close()
asyncio.run(main())
