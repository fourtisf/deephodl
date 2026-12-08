"""Renders the Steam store screenshots (1920x1080) from the real game into art/screenshots/.
   pip install playwright && python -m playwright install chromium
   python tools/steam_screenshots.py            # English
   python tools/steam_screenshots.py id         # another language: en, id, es, zh, pt, ru, de, ja (files get a _<lang> suffix)
   python tools/steam_screenshots.py --only 08,11   # only some shots (by number)
Set CHROME=/path/to/chrome to use an installed Chrome, SHOTS_OUT=/some/folder to write somewhere else. Re-run it after UI changes or a rename."""
import asyncio,os,sys,pathlib
from playwright.async_api import async_playwright
ROOT=pathlib.Path(__file__).resolve().parent.parent
GAME=(ROOT/'game'/'index.html').as_uri()
OUT=pathlib.Path(os.environ.get('SHOTS_OUT') or ROOT/'art'/'screenshots')
ARGS=sys.argv[1:]
ONLY=set(ARGS[ARGS.index('--only')+1].split(',')) if '--only' in ARGS else None
if '--only' in ARGS: del ARGS[ARGS.index('--only'):ARGS.index('--only')+2]
LANG=ARGS[0] if ARGS else 'en'
def want(n): return ONLY is None or n in ONLY or (n=='06' and '05' in ONLY)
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

# Other worlds (v1.8): open the portal (day 10) and travel; no hazards or monsters until the scene adds its own.
TRAVEL="""(n)=>{const D=__DH;D.S.day=10;D.tick(75);if(!D.S.portal)D.portalOpen(true);D.owTravel(n);D.setModeRaw('play');D.S.caveT=1e9;D.enemies.length=0;D.eshots.length=0;D.OWH.l.length=0;D.TQ.length=0;D.S.tip=null;
 window.stand=x=>{const g=D.topSolid(x);D.P.x=x*20+3;D.P.y=g*20-D.P.h-1;D.P.vx=D.P.vy=0;D.reveal(x,g,9);return g};return D.AWAY&&D.AWAY.n}"""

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
        async def scene(mode,seed,day,coop=0,hints=True):
            await ev("()=>{if(window.__DH)__DH.setModeRaw('menu')}")
            await ev("([l,h])=>{localStorage.clear();localStorage.setItem('deephold_tut','1');const s={lang:l,gfx:'high'};if(!h)s.hints=false;localStorage.setItem('deephold_set',JSON.stringify(s));localStorage.setItem('deephold_meta',JSON.stringify({shards:0}))}",[LANG,hints])
            await pg.reload();await pg.wait_for_timeout(600)
            await ev("([m,s,d,co])=>{const D=__DH;D.META.sel.mode=m;if(co)D.META.sel.coop=1;D.start(s);D.S.day=d;D.S.nextWave=D.waveFor(d)}",[mode,seed,day,coop]);await pg.wait_for_timeout(300)
            await ev(HELP)
        async def shot(name,freeze=False,cam=None):
            # freeze: draw this exact moment and stop the game (no hits or blinking in the last real-time frames)
            # cam: [x,y] camera top-left in world units for a frozen shot (or window.__cam set by the scene): frames a landmark the follow camera would cut off
            # The stats panel sizes its label column once per language; away the Core label becomes the longer "HOME CORE",
            # so measure the labels again here (the game does not, which cut it to "HOME C"; reported, game not edited).
            await ev("""([fz,cm])=>{for(const id of ['banner','toast','savedTag','achT'].concat(fz?['hurt']:[]))document.getElementById(id).style.visibility='hidden';const D=__DH;D.S.placing=null;D.mouse.x=-999;D.mouse.y=-999;D.P.inv=0;D.P.hp=D.P.maxHp;
              const fit=()=>{const ls=[...document.querySelectorAll('#tl .lbl')];ls.forEach(e=>{e.style.width='auto'});const w=Math.max(40,...ls.map(e=>Math.ceil(e.scrollWidth)));ls.forEach(e=>{e.style.width=w+'px'})};
              if(fz){for(const e of D.enemies)e.flash=0;if(D.P2){D.P2.inv=0;D.P2.hp=D.P2.maxHp}D.hud&&D.hud();fit();const cc=cm||window.__cam;if(cc){D.S.shake=0;D.cam.x=cc[0];D.cam.y=cc[1]}D.render();D.setModeRaw('paused')}else{D.hud&&D.hud();fit()}}""",[freeze,cam])
            await pg.wait_for_timeout(150);await pg.screenshot(path=str(OUT/f'{name}{SUF}.png'));print('saved',name+SUF)

        if want('01'):
            # 1) Night defense: a ring of turrets around the Core holding off a wave.
            await scene('challenge',91731,6)
            await ev("""()=>{const D=__DH,c=Math.floor(D.core.x/20);
              put('bolt',c-4,3,'a');put('frost',c-6,2);put('flame',c+5,3);put('tesla',c+7,2);put('mortar',c-8,2);put('bolt',c+9,2);put('spike',c-11,1);put('spike',c+12,1);
              for(const dx of [-13,-14,14,15])for(let k=1;k<=2;k++){const x=c+dx;D.tiles[(top_(x)-k)*240+x]=8;D.markDirty(x,top_(x))}
              goTo(D.core.x+70,D.core.y-10);calm();ore(146,58,12,40);D.startNight(false);for(let k=0;k<46;k++){D.tick(30);calm()}}""")
            await pg.wait_for_timeout(500);await shot('01_night_defense')

        if want('02'):
            # 2) Tunnel ambush: Burrowers race through the player's tunnel toward the Core.
            await scene('challenge',55210,6)
            await ev("""()=>{const D=__DH,c=Math.floor(D.core.x/20),s=top_(c);const y=s+9;
              carve(c-34,y,c-2,y+2);carve(c-3,s+3,c-2,y);carve(c-34,y-6,c-33,y);
              for(let x=c-32;x<=c-4;x+=5)torch(x,y);put('spike',c-12,1);
              goTo((c-9)*20,(y+1)*20-34);D.buildFF();calm();ore(88,31,6,52);D.startNight(false);D.S.spawnQ=[];D.enemies.length=0;
              for(let k=0;k<4;k++){const e=D.spawnAt('burrower',(c-33+k*3)*20,(y+2)*20+18);e.trail=[]}
              D.spawnAt('crawler',(c-24)*20,(y+2)*20+18);D.spawnAt('brute',(c-29)*20,(y+2)*20+18);for(let k=0;k<4;k++){D.tick(10);calm()}}""")
            await pg.wait_for_timeout(500);await shot('02_tunnel_ambush')

        if want('03'):
            # 3) Frost Caves: a hidden treasure, ice and Frostwings.
            await scene('cozy',30117,8)
            await ev("""()=>{const D=__DH,f=D.finds.find(x=>x.id==='bloom');carve(f.tx-9,f.ty-4,f.tx+3,f.ty);for(let x=f.tx-8;x<=f.tx+3;x+=4)torch(x,f.ty-1);
              goTo((f.tx-6)*20,f.ty*20-14);calm();D.spawnAt('frostbat',(f.tx+6)*20,(f.ty-5)*20,{cave:true});D.spawnAt('frostbat',(f.tx-12)*20,(f.ty-6)*20,{cave:true});
              D.S.caveT=99;ore(64,38,17,30);for(let k=0;k<8;k++){D.tick(5);calm()}}""")
            await pg.wait_for_timeout(500);await shot('03_frost_caves')

        if want('04'):
            # 4) Magma Depths: a bomb going off next to lava, with a Cinder Shade.
            await scene('cozy',30117,8)
            await ev("""()=>{const D=__DH,f=D.finds.find(x=>x.id==='ember');carve(f.tx-8,f.ty-3,f.tx+2,f.ty);for(let x=f.tx-7;x<=f.tx+2;x+=4)torch(x,f.ty-1);
              goTo((f.tx-7)*20,f.ty*20-14);calm();ore(72,44,26,35);D.S.caveT=99;D.spawnAt('cinder',(f.tx+4)*20,(f.ty-6)*20,{cave:true});
              D.throwBomb({x:(f.tx-3)*20+10,y:(f.ty-1)*20+10});for(let k=0;k<49;k++){D.tick(1);calm()}D.tick(2)}""")
            await pg.wait_for_timeout(120);await shot('04_magma_depths')

        if want('05'):
            # 5) Cozy village: all five villagers, every decoration, a few turrets.
            await scene('cozy',77003,9)
            await ev("""()=>{const D=__DH,c=Math.floor(D.core.x/20);D.S.cMined=99;D.S.chestsOpened=2;D.S.maxD=40;
              put('bolt',c+4,2,'b');put('frost',c-4,1);put('bolt',c+6,1);D.turrets[0].lvl=3;for(let k=0;k<5;k++)D.villageDawn();
              for(const k in D.DECO_DEF)D.S.deco[k]=1;D.S.weather='clear';D.S.phase='day';D.S.t=60;D.TQ.length=0;goTo(D.core.x+54,D.core.y-10);calm();ore(186,64,21,48);for(let k=0;k<8;k++){D.tick(30);calm()}}""")
            await pg.wait_for_timeout(500);await shot('05_cozy_village')

        if want('06'):
            # 6) The big map of an explored world.
            await ev("""()=>{const D=__DH,E=D.explored;for(let y=0;y<D.H;y++)for(let x=0;x<D.W;x++){E[y*D.W+x]=1}
              for(const [x0,y0,r] of [[120,70,7],[112,84,6],[131,96,6],[124,108,7]])D.reveal(x0,y0,r)
              for(const f of D.finds)D.reveal(f.tx,f.ty,5);D.openMap()}""")
            await pg.wait_for_timeout(600);await shot('06_world_map')
        if want('07'):
            # 7) The Rift Heart at the bottom of the world (v1.5): bolts, helpers and the Rift Lance.
            await scene('cozy',30117,9)
            await ev("""()=>{const D=__DH,cx=D.W>>1,fy=D.H-7;D.S.weapons.push('lance');D.S.wi=D.S.weapons.indexOf('lance');D.P.tool=0;D.S.drill=3;D.S.maxD=D.H-8;
              for(let x=cx-11;x<=cx+11;x+=5)torch(x,fy-2);goTo((cx-7)*20,fy*20-35);calm();Object.assign(D.S.ore,{c:212,i:96,x:41,b:36,r:18});D.S.placing=null;
              D.HRT.hp=D.HRT.maxHp*.46;D.S.hhp=Math.round(D.HRT.hp);for(let k=0;k<26;k++){D.P.fireCd=9;D.tick(5);calm()}
              for(const [tp,dx,dy] of [['cinder',150,-70],['frostbat',-60,-110]]){const e=D.spawnAt(tp,D.HRT.x+30+dx,D.HRT.y+30+dy);e.cave=true;e.hsum=true}
              D.mouse.x=D.HRT.x+30-D.cam.x;D.mouse.y=D.HRT.y+30-D.cam.y;for(let k=0;k<5;k++){D.mouse.l=true;D.P.fireCd=0;D.tick(2);calm()}D.P.fireCd=0;D.tick(1);D.mouse.l=false}""")
            await pg.wait_for_timeout(300);await shot('07_rift_heart')

        if want('08'):
            # 8) Crystal Wilds (v1.8.1): spires, floating islands and twin moons; shard rain, Prism Wisps and Shard Mites.
            await scene('cozy',4242,10,hints=False);await ev(TRAVEL,0)
            await ev("""()=>{const D=__DH,W=D.W,T=D.tiles;let x=D.S.portal.x+18;for(;x<W-10;x++){const t=D.topSolid(x);if(T[t*W+x]===44&&D.surf[x]-t>8)break}
              let px=x-7;while(px>x-16&&D.topSolid(px)!==D.surf[px])px--;const g=stand(px);D.P.face=1;calm();ore(38,22,64,30);D.owHazForce('shards');
              window.hov=()=>{D.keys[D.KB.jump]=true;D.P.fuel=D.S.fuelMax||3;D.P.y=(g-10)*20;D.P.vy=0;D.P.x=px*20+3;D.P.vx=0;D.P.onGround=false};for(let k=0;k<30;k++){hov();D.tick(2);calm()}
              const w1=D.spawnAt('prismwisp',D.P.x+230,D.P.y-170,{cave:true}),w2=D.spawnAt('prismwisp',D.P.x-260,D.P.y-230,{cave:true});w1.atk=w2.atk=9;w1.maxHp*=6;w1.hp=w1.maxHp;
              for(const dx of [120,150,178])D.spawnAt('shardmite',D.P.x+dx,D.P.y+D.P.h-1,{cave:true});
              for(let k=0;k<10;k++){hov();D.mouse.x=w1.x+8-D.cam.x;D.mouse.y=w1.y+8-D.cam.y;D.mouse.l=k<6;D.P.fireCd=k<6?0:9;D.tick(2);calm();D.drops.length=0}D.mouse.l=false;for(let k=0;k<36;k++){hov();D.tick(1);calm();D.drops.length=0}D.keys[D.KB.jump]=false}""")
            await pg.wait_for_timeout(250);await shot('08_crystal_wilds',True)

        if want('09'):
            # 9) Glowmoss Jungle (v1.8.1): a giant tree, the canopy and the Overgrown Temple; a Vine Lurker lashes at the player, a Spore Beetle hovers.
            await scene('cozy',4242,10,hints=False);await ev(TRAVEL,1)
            await ev("""()=>{const D=__DH,W=D.W,c=D.chests.find(c=>c.lm);D.explored.fill(1);D.P.x=(c.tx-2)*20+3;D.P.y=c.ty*20-D.P.h+19;D.P.vx=D.P.vy=0;D.P.face=-1;
              torch(c.tx-1,c.ty-1);torch(c.tx+6,c.ty-1);calm();ore(52,40,9,30);for(let k=0;k<12;k++){D.tick(2);calm()}
              // the lurker hangs from the room's ceiling 4 tiles from the player (range 4.5); stop when its vine is almost fully out (lash state 2)
              const e=D.spawnAt('vinelurker',(c.tx-6)*20+10,(c.ty+1)*20-.5,{cave:true});e.atk=0;D.SET.auto=false;for(let k=0;k<300&&!(e.st===2&&e.lt<.035);k++){e.atk=Math.min(e.atk,.2);D.tick(1);calm()}
              const b=D.spawnAt('sporebeetle',D.P.x+200,D.P.y-150,{cave:true});b.atk=9;e.flash=0;
              // camera: the temple room in the lower half, the giant tree and the canopy above (less plain rock below)
              window.__cam=[(c.tx-42)*20,(c.ty-27)*20]}""")
            await pg.wait_for_timeout(250);await shot('09_glowmoss_jungle',True)

        if want('10'):
            # 10) Ember Wastes (v1.8.1): the whole volcano with its crater lake erupting, lava bombs in flight, Magma Imps on the slope.
            await scene('cozy',4242,10,hints=False);await ev(TRAVEL,2)
            await ev("""()=>{const D=__DH,v=D.OWX[2].vol[0],x=v.x+v.hw+8;stand(x);D.P.face=-1;calm();ore(44,61,27,30);
              const h=D.owHazForce('erupt');for(let k=0;k<60;k++){D.tick(3);calm()}
              D.SET.auto=false;const im=[];for(const dx of [-150,-210]){const e=D.spawnAt('magmaimp',D.P.x+dx,D.topSolid(Math.floor((D.P.x+dx)/20))*20-.5,{cave:true});e.atk=dx<-180?.3:9;e.maxHp*=5;e.hp=e.maxHp;im.push(e)}
              // staging only: a volley of extra lava bombs from the crater (the game's own launch formula), caught at different points of their arcs
              const gB=520,sx=v.x*20+10,sy=v.top*20;for(let i=0;i<9;i++){const tx=v.x+8+i*3.3+(i%2)*1.5,lx=tx*20,ly=D.topSolid(Math.floor(tx))*20,T=Math.min(Math.max(Math.hypot(lx-sx,ly-sy)/320,1.1),2.4);
                const b={x:sx,y:sy,px:sx,py:sy,vx:(lx-sx)/T,vy:(ly-sy-.5*gB*T*T)/T,t:0},a=T*(.12+.09*i);b.t=a;b.x=sx+b.vx*a;b.y=sy+b.vy*a+.5*gB*a*a;b.vy+=gB*a;b.px=b.x;b.py=b.y;h.b.push(b)}
              const w=im[0];for(let k=0;k<6;k++){D.mouse.x=w.x+8-D.cam.x;D.mouse.y=w.y+8-D.cam.y;D.mouse.l=k<4;D.P.fireCd=k<4?0:9;D.tick(1);calm();D.drops.length=0}D.mouse.l=false;
              // camera: the volcano fully in the frame (left foot to the player on the flat ground right of it), clear of the stats panel
              window.__cam=[(v.x+9)*20-640,v.top*20-230]}""")
            await pg.wait_for_timeout(250);await shot('10_ember_wastes',True)

        if want('11'):
            # 11) The Auto Place fortress (v1.8.2) at night: Storage turrets and Blocks placed by the game's autoPlace(), monsters at both outer walls.
            await scene('challenge',91731,8,hints=False)
            await ev("""()=>{const D=__DH;ore(9999,9999,9999,140);const M=['bolt','flame','tesla','frost','mortar','spike','mine','bolt','tesla','bolt','frost','mortar','bolt','flame'];
              D.S.bag=M.map((t,i)=>({type:t,lvl:2+(i%2),spent:Object.assign({},D.TDEF[t].base)}));D.buildFF();const r=D.autoPlace();window.__ap=r;
              // the player stands a few tiles right of the Core (not in front of it); the night's own wave is held back, the scene places its monsters
              goTo(D.core.x+90,D.core.y-10);calm();ore(212,88,31,6);D.startNight(false);D.S.duskT=0;const hold=()=>{D.S.spawnQ=[{type:'crawler',side:-1,gap:99}];D.S.spawnT=999};hold();D.enemies.length=0;
              for(let k=0;k<20;k++){D.tick(30);calm();hold();D.drops.length=0}D.enemies.length=0;
              // walkers on the surface just outside the outer walls (the fortress spans about 17 tiles each side), then tick until both fronts reach the walls
              const c=Math.floor(D.core.x/20),L=[],R=[];
              for(const [k,dx] of [['brute',-20],['crawler',-22],['spitter',-25],['crawler',-27],['crawler',21],['brute',23],['bomber',26],['crawler',28]]){const x=c+dx,e=D.spawnAt(k,x*20+10,top_(x)*20-.5);e.maxHp*=4;e.hp=e.maxHp;(dx<0?L:R).push(e)}
              for(const [dx,dy] of [[-15,-9],[16,-10]]){const e=D.spawnAt('flyer',(c+dx)*20,(top_(c)+dy)*20);e.maxHp*=3;e.hp=e.maxHp}
              const at=()=>{const l=L.filter(e=>e.hp>0).map(e=>e.x/20-c),q=R.filter(e=>e.hp>0).map(e=>e.x/20-c);return l.length&&Math.max(...l)>-19.5&&q.length&&Math.min(...q)<19.5};
              for(let k=0;k<400&&!at();k++){D.tick(1);calm();hold();D.drops.length=0}for(let k=0;k<25;k++){D.tick(1);calm();hold();D.drops.length=0}}""")
            await pg.wait_for_timeout(500);print('  autoPlace',await ev("()=>window.__ap"));await shot('11_fortress',True)

        if want('12'):
            # 12) Local co-op (v1.7): two players on one screen, both firing at monsters close in front of them (night 4: no boss).
            await scene('challenge',91731,4,coop=1,hints=False)
            await ev("""()=>{const D=__DH,c=Math.floor(D.core.x/20),s=top_(c);
              put('bolt',c-4,2);put('frost',c+4,2);put('flame',c+6,2);
              goTo(D.core.x+130,D.core.y-10);const q=D.P2;q.x=D.core.x-130;q.y=D.core.y;q.vx=q.vy=0;calm();ore(96,40,12,30);
              D.startNight(false);D.S.duskT=0;const hold=()=>{D.S.spawnQ=[{type:'crawler',side:-1,gap:99}];D.S.spawnT=999};hold();D.enemies.length=0;
              for(let k=0;k<26;k++){D.tick(30);calm();hold();q.hp=q.maxHp;D.drops.length=0}D.enemies.length=0;
              q.tool=0;D.P.tool=0;q.face=-1;D.P.face=1;
              for(const [x,k] of [[q.x-80,'crawler'],[q.x-120,'brute'],[D.P.x+D.P.w+70,'crawler'],[D.P.x+D.P.w+110,'spitter']]){const e=D.spawnAt(k,x,top_(Math.floor(x/20))*20-.5);e.maxHp*=8;e.hp=e.maxHp}
              const fire=()=>{D.PIN.mt=0;D.PIN.l=true;q.face=-1;D.mouse.x=D.P.x+D.P.w+90-D.cam.x;D.mouse.y=D.P.y+12-D.cam.y;D.mouse.l=true;D.tick(1);calm();hold();q.hp=q.maxHp;D.drops.length=0};
              for(let k=0;k<9;k++)fire();
              // both shoot on the same last frame, so both shots are in the air in the picture
              q.fireCd=0;D.P.fireCd=0;fire();window.__b=D.bullets.length;D.PIN.l=false;D.mouse.l=false}""")
            await pg.wait_for_timeout(400);print('  shots in the air',await ev("()=>window.__b"));await shot('12_coop',True)

        if want('13'):
            # 13) The Rift Portal (v1.8) by day: the player at the glowing portal next to the Core, the village and a few turrets around.
            await scene('cozy',77003,12,hints=False)
            await ev("""()=>{const D=__DH;for(let k=0;k<3;k++)D.villageDawn();D.S.weather='clear';D.S.t=60;D.tick(75);if(!D.S.portal)D.portalOpen(true);
              const pt=D.S.portal,c=Math.floor(D.core.x/20);put('bolt',c-4,2,'b');put('frost',c-6,2);put('mortar',c-9,2);put('tesla',c+12,2);put('flame',c+14,2);
              goTo(pt.x*20+34,(pt.y-2)*20);D.P.face=-1;calm();ore(120,60,30,40);for(let k=0;k<8;k++){D.tick(30);calm()}D.TQ.length=0;D.P.face=-1}""")
            await pg.wait_for_timeout(700);await shot('13_rift_portal')

        if errs: print('page errors:',errs)
        await b.close()
asyncio.run(main())
