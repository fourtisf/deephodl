"""Renders the Steam store screenshots (1920x1080) from the real game into art/screenshots/.
   pip install playwright && python -m playwright install chromium
   python tools/steam_screenshots.py            # English
   python tools/steam_screenshots.py id         # another language: en, id, es, zh, pt, ru, de, ja (files get a _<lang> suffix)
Set CHROME=/path/to/chrome to use an installed Chrome, SHOTS_OUT=/some/folder to write somewhere else. Re-run it after UI changes or a rename."""
import asyncio,os,sys,pathlib
from playwright.async_api import async_playwright
ROOT=pathlib.Path(__file__).resolve().parent.parent
GAME=(ROOT/'game'/'index.html').as_uri()
OUT=pathlib.Path(os.environ.get('SHOTS_OUT') or ROOT/'art'/'screenshots')
LANG=sys.argv[1] if len(sys.argv)>1 else 'en'
SUF='' if LANG=='en' else '_'+LANG
CHROME=os.environ.get('CHROME') or None

# Shared helpers, defined in the page once per scene.
HELP="""()=>{const D=__DH,T=D.tiles,W=240,TS=20;
 window.top_=x=>{let y=0;while(!T[y*W+x])y++;return y};
 window.put=(k,tx,lvl,m)=>{D.S.ore.c=9999;D.S.ore.i=9999;D.S.ore.x=9999;D.openShop();D.buy('t:'+k);D.mouse.x=tx*TS+10-D.cam.x;D.mouse.y=(top_(tx)-1)*TS+10-D.cam.y;D.tryPlace();
   const t=D.turrets[D.turrets.length-1];if(t&&t.type===k){t.lvl=lvl||1;if(m)t.m=m;const s=D.tStat(t);t.maxHp=s.maxHp;t.hp=s.maxHp}return t};
 window.carve=(x0,y0,x1,y1)=>{for(let y=Math.min(y0,y1);y<=Math.max(y0,y1);y++)for(let x=Math.min(x0,x1);x<=Math.max(x0,x1);x++){const i=y*W+x;if(T[i]!==9&&T[i]!==7){T[i]=0;D.markDirty(x,y)}}};
 window.torch=(x,y)=>{D.torches.add(y*W+x);D.reveal(x,y,6)};
 window.goTo=(px,py)=>{D.P.x=px;D.P.y=py;D.P.vx=D.P.vy=0;D.P.inv=999;D.reveal(Math.floor(px/TS),Math.floor(py/TS),9)};
 window.calm=()=>{D.S.tip=null;D.core.hp=D.core.maxHp;D.P.hp=D.P.maxHp;D.P.inv=999};
 window.ore=(c,i,x,b)=>{D.S.placing=null;Object.assign(D.S.ore,{c,i,x,b})}}"""

async def main():
    OUT.mkdir(parents=True,exist_ok=True)
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        pg=await b.new_page(viewport={'width':1920,'height':1080},device_scale_factor=1);errs=[]
        pg.on('pageerror',lambda e: errs.append(str(e)))
        ev=pg.evaluate
        await pg.goto(GAME);await pg.wait_for_timeout(300)
        langs=await ev("()=>Object.keys(__DH.L)")
        if LANG not in langs: sys.exit(f'unknown language {LANG!r}; the game has: {", ".join(langs)}')
        async def scene(mode,seed,day):
            await ev("()=>{if(window.__DH)__DH.setModeRaw('menu')}")
            await ev("(l)=>{localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_set',JSON.stringify({lang:l,gfx:'high'}));localStorage.setItem('deephold_meta',JSON.stringify({shards:0}))}",LANG)
            await pg.reload();await pg.wait_for_timeout(600)
            await ev("([m,s,d])=>{const D=__DH;D.META.sel.mode=m;D.start(s);D.S.day=d;D.S.nextWave=D.waveFor(d)}",[mode,seed,day]);await pg.wait_for_timeout(300)
            await ev(HELP)
        async def shot(name):
            await ev("()=>{for(const id of ['banner','toast','savedTag','achT'])document.getElementById(id).style.visibility='hidden';const D=__DH;D.S.placing=null;D.mouse.x=-999;D.mouse.y=-999;D.P.inv=0;D.P.hp=D.P.maxHp}")
            await pg.wait_for_timeout(150);await pg.screenshot(path=str(OUT/f'{name}{SUF}.png'));print('saved',name+SUF)

        # 1) Night defense: a ring of turrets around the Core holding off a wave.
        await scene('challenge',91731,6)
        await ev("""()=>{const D=__DH,c=Math.floor(D.core.x/20);
          put('bolt',c-4,3,'a');put('frost',c-6,2);put('flame',c+5,3);put('tesla',c+7,2);put('mortar',c-8,2);put('bolt',c+9,2);put('spike',c-11,1);put('spike',c+12,1);
          for(const dx of [-13,-14,14,15])for(let k=1;k<=2;k++){const x=c+dx;D.tiles[(top_(x)-k)*240+x]=8;D.markDirty(x,top_(x))}
          goTo(D.core.x+70,D.core.y-10);calm();ore(146,58,12,40);D.startNight(false);for(let k=0;k<46;k++){D.tick(30);calm()}}""")
        await pg.wait_for_timeout(500);await shot('01_night_defense')

        # 2) Tunnel ambush: Burrowers race through the player's tunnel toward the Core.
        await scene('challenge',55210,6)
        await ev("""()=>{const D=__DH,c=Math.floor(D.core.x/20),s=top_(c);const y=s+9;
          carve(c-34,y,c-2,y+2);carve(c-3,s+3,c-2,y);carve(c-34,y-6,c-33,y);
          for(let x=c-32;x<=c-4;x+=5)torch(x,y);put('spike',c-12,1);
          goTo((c-9)*20,(y+1)*20-34);D.buildFF();calm();ore(88,31,6,52);D.startNight(false);D.S.spawnQ=[];D.enemies.length=0;
          for(let k=0;k<4;k++){const e=D.spawnAt('burrower',(c-33+k*3)*20,(y+2)*20+18);e.trail=[]}
          D.spawnAt('crawler',(c-24)*20,(y+2)*20+18);D.spawnAt('brute',(c-29)*20,(y+2)*20+18);for(let k=0;k<4;k++){D.tick(10);calm()}}""")
        await pg.wait_for_timeout(500);await shot('02_tunnel_ambush')

        # 3) Frost Caves: a hidden treasure, ice and Frostwings.
        await scene('cozy',30117,8)
        await ev("""()=>{const D=__DH,f=D.finds.find(x=>x.id==='bloom');carve(f.tx-9,f.ty-4,f.tx+3,f.ty);for(let x=f.tx-8;x<=f.tx+3;x+=4)torch(x,f.ty-1);
          goTo((f.tx-6)*20,f.ty*20-14);calm();D.spawnAt('frostbat',(f.tx+6)*20,(f.ty-5)*20,{cave:true});D.spawnAt('frostbat',(f.tx-12)*20,(f.ty-6)*20,{cave:true});
          D.S.caveT=99;ore(64,38,17,30);for(let k=0;k<8;k++){D.tick(5);calm()}}""")
        await pg.wait_for_timeout(500);await shot('03_frost_caves')

        # 4) Magma Depths: a bomb going off next to lava, with a Cinder Shade.
        await scene('cozy',30117,8)
        await ev("""()=>{const D=__DH,f=D.finds.find(x=>x.id==='ember');carve(f.tx-8,f.ty-3,f.tx+2,f.ty);for(let x=f.tx-7;x<=f.tx+2;x+=4)torch(x,f.ty-1);
          goTo((f.tx-7)*20,f.ty*20-14);calm();ore(72,44,26,35);D.S.caveT=99;D.spawnAt('cinder',(f.tx+4)*20,(f.ty-6)*20,{cave:true});
          D.throwBomb({x:(f.tx-3)*20+10,y:(f.ty-1)*20+10});for(let k=0;k<49;k++){D.tick(1);calm()}D.tick(2)}""")
        await pg.wait_for_timeout(120);await shot('04_magma_depths')

        # 5) Cozy village: all five villagers, every decoration, a few turrets.
        await scene('cozy',77003,9)
        await ev("""()=>{const D=__DH,c=Math.floor(D.core.x/20);D.S.cMined=99;D.S.chestsOpened=2;D.S.maxD=40;
          put('bolt',c+4,2,'b');put('frost',c-4,1);put('bolt',c+6,1);D.turrets[0].lvl=3;for(let k=0;k<5;k++)D.villageDawn();
          for(const k in D.DECO_DEF)D.S.deco[k]=1;D.S.weather='clear';D.S.phase='day';D.S.t=60;D.TQ.length=0;goTo(D.core.x+54,D.core.y-10);calm();ore(186,64,21,48);for(let k=0;k<8;k++){D.tick(30);calm()}}""")
        await pg.wait_for_timeout(500);await shot('05_cozy_village')

        # 6) The big map of an explored world.
        await ev("""()=>{const D=__DH,E=D.explored;for(let y=0;y<D.H;y++)for(let x=0;x<D.W;x++){E[y*D.W+x]=1}
          for(const [x0,y0,r] of [[120,70,7],[112,84,6],[131,96,6],[124,108,7]])D.reveal(x0,y0,r)
          for(const f of D.finds)D.reveal(f.tx,f.ty,5);D.openMap()}""")
        await pg.wait_for_timeout(600);await shot('06_world_map')
        # 7) The Rift Heart at the bottom of the world (v1.5): bolts, helpers and the Rift Lance.
        await scene('cozy',30117,9)
        await ev("""()=>{const D=__DH,cx=D.W>>1,fy=D.H-7;D.S.weapons.push('lance');D.S.wi=D.S.weapons.indexOf('lance');D.P.tool=0;D.S.drill=3;D.S.maxD=D.H-8;
          for(let x=cx-11;x<=cx+11;x+=5)torch(x,fy-2);goTo((cx-7)*20,fy*20-35);calm();Object.assign(D.S.ore,{c:212,i:96,x:41,b:36,r:18});D.S.placing=null;
          D.HRT.hp=D.HRT.maxHp*.46;D.S.hhp=Math.round(D.HRT.hp);for(let k=0;k<26;k++){D.P.fireCd=9;D.tick(5);calm()}
          for(const [tp,dx,dy] of [['cinder',150,-70],['frostbat',-60,-110]]){const e=D.spawnAt(tp,D.HRT.x+30+dx,D.HRT.y+30+dy);e.cave=true;e.hsum=true}
          D.mouse.x=D.HRT.x+30-D.cam.x;D.mouse.y=D.HRT.y+30-D.cam.y;for(let k=0;k<5;k++){D.mouse.l=true;D.P.fireCd=0;D.tick(2);calm()}D.P.fireCd=0;D.tick(1);D.mouse.l=false}""")
        await pg.wait_for_timeout(300);await shot('07_rift_heart')

        if errs: print('page errors:',errs)
        await b.close()
asyncio.run(main())
