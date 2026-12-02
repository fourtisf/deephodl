import os,sys,pathlib
CHROME=os.environ.get("CHROME") or None
OUT=pathlib.Path(__file__).resolve().parent/"out";OUT.mkdir(exist_ok=True)
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio, json, sys
from playwright.async_api import async_playwright
URL=GAME
async def ev(pg,js): return await pg.evaluate(js)
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        pg=await b.new_page(viewport={'width':1280,'height':800})
        errs=[]
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        pg.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
        await pg.goto(URL); await pg.wait_for_timeout(300)
        await ev(pg,"()=>localStorage.clear()"); await pg.reload(); await pg.wait_for_timeout(300)
        await pg.click('#startBtn');await pg.wait_for_timeout(150);await pg.click('#mdChal'); await pg.wait_for_timeout(200)
        await pg.click('#introSkip'); await pg.wait_for_timeout(200)
        await ev(pg,"""()=>{const D=__DH;D.S.ore.c=999;D.S.ore.i=999;D.S.ore.x=999;D.core.maxHp=50000;D.core.hp=50000;const c=Math.floor(D.core.x/20);
          const T=D.tiles;const top=x=>{for(let y=0;y<130;y++)if(T[y*240+x])return y;return 129};
          const place=(k,tx)=>{D.openShop();D.buy('t:'+k);D.mouse.x=tx*20+10-D.cam.x;D.mouse.y=(top(tx)-1)*20+10-D.cam.y;D.tryPlace();};
          [[-3,'bolt'],[3,'bolt'],[-5,'frost'],[5,'frost'],[-7,'bolt'],[7,'bolt'],[-9,'mortar'],[9,'mortar'],[-11,'bolt'],[11,'bolt'],[-13,'flame'],[13,'tesla'],[-6,'spike'],[6,'spike'],[-15,'mine'],[15,'mine'],[-17,'tesla'],[17,'flame']].forEach(a=>place(a[1],c+a[0]));
          D.turrets.forEach(t=>{D.upgradeTurret(t);D.upgradeTurret(t)});}""")
        print('turrets',await ev(pg,"()=>__DH.turrets.length"),'mode',await ev(pg,"()=>__DH.mode"))
        night=0; simt=0; log=[]
        for it in range(4000):
            m=await ev(pg,"()=>__DH.mode")
            if m=='perk': await ev(pg,"()=>__DH.pickPerk(0)"); continue
            if m=='win': await pg.click('#endlessBtn'); await ev(pg,"()=>__DH.pickPerk(0)"); continue
            if m=='over': log.append('GAME OVER'); break
            if m!='play': log.append('mode '+m); break
            st=await ev(pg,"()=>({ph:__DH.S.phase,day:__DH.S.day})")
            if st['ph']=='day':
                if st['day']>13: break
                await ev(pg,"()=>{__DH.P.x=__DH.core.x+70;__DH.P.y=__DH.core.y;__DH.startNight(false)}"); night=st['day']; simt=0; continue
            await ev(pg,"()=>__DH.tick(60)"); simt+=2
            bad=await ev(pg,"()=>__DH.enemies.filter(e=>!isFinite(e.x)||!isFinite(e.y)).length+(!isFinite(__DH.P.x)?100:0)")
            if bad: log.append(f'NaN at night {night}'); break
            if simt%60==0:
                info=await ev(pg,"()=>({n:__DH.enemies.length,q:__DH.S.spawnQ.length,core:Math.round(__DH.core.hp),types:__DH.enemies.map(e=>e.type.slice(0,2)+':'+Math.round(e.x/20)+','+Math.round(e.y/20)+(e.warped?'w':'')).slice(0,12).join(' ')})")
                log.append(f'night {night} t={simt}s {info}')
            if simt>240:
                info=await ev(pg,"()=>__DH.enemies.map(e=>e.type+'@'+Math.round(e.x/20)+','+Math.round(e.y/20)+' age'+Math.round(e.age||0)+' np'+(e.noProg||0)).join(' | ')")
                log.append(f'STUCK night {night}: '+info); break
            if night and st['ph']=='night':
                pass
        for l in log[-40:]: print(l)
        print('final day',await ev(pg,"()=>__DH.S.day"),'kills',await ev(pg,"()=>__DH.S.kills"))
        print('\n'.join(errs[:20]) or 'NO ERRORS')
        await b.close()
asyncio.run(main())
