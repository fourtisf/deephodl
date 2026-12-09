import os,sys,pathlib,json
CHROME=os.environ.get("CHROME") or None
OUT=pathlib.Path(__file__).resolve().parent/"out";OUT.mkdir(exist_ok=True)
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# v1.8 Rift Portal and other worlds: the portal opens next to the Core when the home ore drops below PORTAL.pct of S.ore0 or
# from day PORTAL.day (not in Daily/Weekly or the tutorial); {K_talk} opens "Choose a world" (keyboard, pad, touch); travelling
# swaps every world global (the home world is stashed untouched), the return portal or {K_recall} bring you home; each world keeps
# its dug state (S.ow) across visits and save/load; a save made away loads at home; Cozy night key away = toast; Challenge pulls you
# home at nightfall before the night starts; co-op travels together; no turrets away. Note: __DH.tick(n) runs n frames of 1/30 s.
SETUP="""(a)=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode=a[1]||'cozy';D.META.sel.diff=0;D.META.sel.curses=[];D.META.sel.char='miner';D.META.sel.coop=a[3]?1:0;D.start(a[0],a[2]||'m');D.setModeRaw('play');D.S.tip=null;D.S.tut=-1;
  D.enemies.length=0;D.S.spawnQ=[];D.S.caveT=1e9;D.S.phase='day';D.TQ.length=0;D.turrets.length=0;return D.W}"""
STRIP="""(keep)=>{const D=__DH,t=D.tiles,ids=[];for(let i=0;i<t.length;i++)if(D.isOreT(t[i]))ids.push(i);const goal=Math.floor(D.S.ore0*keep);
  for(let k=0;ids.length-k>goal;k++){t[ids[k]]=3}return{left:D.oreCount(),start:D.S.ore0}}"""
# a home base with turrets, torches, blocks, two villagers and a farm plot
BUILD="""()=>{const D=__DH,W=D.W,cc=Math.floor((D.core.x+D.core.w/2)/20);
  for(const [dx,ty] of [[-4,0],[-9,0],[-20,30]]){const tx=cc+dx,y=ty?D.surf[tx]+ty:D.surf[tx]-1;D.tiles[y*W+tx]=0;D.turrets.push(D.makeTurret('bolt',tx,y))}
  for(const dx of [-12,-30,30]){const tx=cc+dx,y=D.surf[tx]-2;D.torches.add(y*W+tx)}
  for(let k=0;k<4;k++){const tx=cc-16-k;D.tiles[(D.surf[tx]-1)*W+tx]=8}D.arrive('mira');D.arrive('brann');D.S.cozy&&D.addPlot();D.core.hp=D.core.maxHp-37;return cc}"""
# everything of the home world, as hashes and lists
SNAP="""()=>{const D=__DH,h=a=>{let s=7;for(let i=0;i<a.length;i++)s=(s*31+a[i])|0;return s};
  return{W:D.W,H:D.H,t:h(D.tiles),e:h(D.explored),l:h(D.lava),s:h(D.surf),tor:[...D.torches].sort((a,b)=>a-b),tur:D.turrets.map(t=>[t.type,t.tx,t.ty,t.hp,t.lvl]),core:[D.core.x,D.core.y,D.core.hp,D.core.maxHp],
   vil:JSON.stringify(D.S.vil),npc:Object.keys(D.NPCS).sort().join(),farm:JSON.stringify(D.S.farm||[]),ch:D.chests.map(c=>[c.tx,c.ty,c.open?1:0]),portal:JSON.stringify(D.S.portal),fx:h(D.FX),away:!!D.AWAY}}"""
TOAST="()=>document.getElementById('toast').textContent"
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        pg=await b.new_page(viewport={'width':1280,'height':720});errs=[];fails=[]
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        pg.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
        ev=pg.evaluate
        def check(name,ok,detail=''):
            d=json.dumps(detail,default=str) if not isinstance(detail,str) else detail
            if len(d)>700: d=d[:700]+'...'
            print(('ok   ' if ok else 'FAIL ')+name+(f' -> {d}' if detail!='' else ''))
            if not ok: fails.append(name)
        await pg.goto(GAME);await ev("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1')}");await pg.reload();await pg.wait_for_function("()=>!!window.__DH")

        # ---- numbers, New Lands off ----
        await ev(SETUP,[777,'cozy','m'])
        r=await ev("()=>{const D=__DH;D.save();const s=JSON.parse(localStorage.getItem('deephold_save')).S;return{P:D.PORTAL,O:D.OTHERW.map(w=>[w.id,w.theme,!!D.THEMES[w.theme]]),k:'portal' in s&&'ow' in s,portal:D.S.portal,ow:D.S.ow,exp:D.expandOn()}}")
        check('PORTAL {pct .55, day 10}; 3 worlds in OTHERW with a THEMES look each; the save keeps portal and ow; New Lands never grows',r['P']=={'pct':.55,'day':10} and len(r['O'])==3 and all(o[2] for o in r['O']) and r['k'] and r['portal'] is None and r['ow']=={} and not r['exp'],r)

        # ---- the trigger: ore ----
        await ev(STRIP,.6)
        r=await ev("()=>{const D=__DH;D.S.day=4;D.tick(75);return D.S.portal}")
        check('ore at 60% on day 4: no portal',r is None,r)
        await ev(STRIP,.5)
        r=await ev("()=>{const D=__DH;D.TQ.length=0;D.tick(75);const cc=Math.floor((D.core.x+D.core.w/2)/20),p=D.S.portal,W=D.W;let air=true;for(const c of [p.x,p.x+1])for(let y=p.y-3;y<p.y;y++)if(D.tiles[y*W+c])air=false;"
                   "return{p,cc,air,ground:!!D.tiles[p.y*W+p.x]&&!!D.tiles[p.y*W+p.x+1],msg:[...D.TQ,document.getElementById('toast').textContent].includes(D.T('pt_open'))}}")
        check('ore below 55%: the Rift Portal opens a few tiles from the Core on open surface ground, with a message',r['p'] is not None and 4<=abs(r['p']['x']-r['cc'])<=27 and r['air'] and r['ground'] and r['msg'],r)
        # ---- the trigger: day ----
        await ev(SETUP,[778,'cozy','m'])
        r=await ev("()=>{const D=__DH;D.S.day=9;D.tick(75);const a=D.S.portal;D.S.day=10;D.tick(75);return{a,b:D.S.portal}}")
        check('full ore: no portal on day 9, the portal opens on day 10',r['a'] is None and r['b'] is not None,r)
        await ev(SETUP,[779,'cozy','m'])
        r=await ev("()=>{const D=__DH;D.S.day=9;D.villageDawn();const a=D.S.portal;D.S.day=10;D.villageDawn();return{a,b:D.S.portal}}")
        check('a dawn checks too (day 10)',r['a'] is None and r['b'] is not None,r)
        # ---- never in Daily / Weekly / tutorial ----
        for m in ['daily','weekly']:
            await ev(SETUP,[0,m,'m'])
            await ev(STRIP,.1)
            r=await ev("()=>{const D=__DH;D.S.day=12;D.tick(75);D.villageDawn();return{p:D.S.portal,on:D.owOn(),t:D.owTravel(0),away:!!D.AWAY}}")
            check(f'{m}: no portal, no travel',r['p'] is None and not r['on'] and not r['t'] and not r['away'],r)
        await ev(SETUP,[5,'cozy','m'])
        r=await ev("()=>{const D=__DH;D.S.tut=0;D.S.day=12;D.portalTick(9);D.villageDawn();const a=D.S.portal;D.S.tut=-1;return{a,on:D.owOn()}}")
        check('tutorial: no portal',r['a'] is None,r)

        # ---- the screen: keyboard ----
        await ev(SETUP,[4242,'cozy','m'])
        await ev(BUILD)
        await ev("()=>{const D=__DH;D.S.day=10;D.tick(75);const b=D.ptBox();D.P1.x=b.x+b.w/2-7;D.P1.y=b.y+b.h-D.P1.h-2;D.P1.vx=0;D.tick(3)}")
        r=await ev("async()=>{const D=__DH;const near=D.nearPortal(),tp=D.talkPick(),t0=performance.now();D.onPress(D.KB.talk);const ms=performance.now()-t0,m=D.mode,ph0=document.querySelectorAll('#ptList img.ph').length;"
                   "for(let i=0;i<200&&document.querySelector('#ptList img.ph');i++)await new Promise(r=>setTimeout(r,25));const c=[...document.querySelectorAll('#ptList .owc')],img=c.map(x=>x.querySelector('img').src.slice(0,22)),ph=document.querySelectorAll('#ptList img.ph').length;"
                   "const btn=[...document.querySelectorAll('#ptList [data-ow]')].map(x=>x.dataset.ow);D.onPress('escape');return{near,tp,m,ms:Math.round(ms),ph0,ph,n:c.length,img,btn,after:D.mode}}")
        check('{K_talk} at the portal opens "Choose a world" with 3 worlds (thumbnails from the world art, Travel buttons); Esc closes',r['near'] and r['tp']=={'po':1} and r['m']=='portal' and r['n']==3 and all(i.startswith('data:image/png') for i in r['img']) and r['btn']==['0','1','2'] and r['after']=='play',r)
        check('first open shows placeholders at once and generates the worlds afterwards, one per step (no 3-world stall in the click)',r['ph0']==3 and r['ph']==0,r)
        await ev("()=>{__DH.openPortal()}")
        await pg.wait_for_timeout(450)
        await pg.screenshot(path=str(OUT/'worlds_portal_screen.png'))
        await ev("()=>__DH.closePortal()")
        # ---- the screen: pad (B closes, A on a Travel button travels) ----
        await ev("""()=>{window.__gps=[{id:'Mock Pad 0',index:0,connected:true,axes:[0,0,0,0],buttons:Array.from({length:17},()=>({pressed:false,value:0}))}];navigator.getGamepads=()=>window.__gps}""")
        PRESS="""(i)=>{const D=__DH,g=window.__gps[0];g.buttons[i].pressed=true;g.buttons[i].value=1;D.pollPad(1/60);g.buttons[i].pressed=false;g.buttons[i].value=0;D.pollPad(1/60);return D.mode}"""
        await ev("()=>{__DH.setModeRaw('play');__DH.pollPad(1/60)}")
        r1=await ev(PRESS,await ev("()=>__DH.PB.talk"))
        await pg.wait_for_timeout(50)
        r2=await ev(PRESS,1)
        await ev(PRESS,await ev("()=>__DH.PB.talk"))
        await pg.wait_for_timeout(50)
        hops=[]
        for k in range(8):
            f=await ev("()=>{const e=document.querySelector('#portal .pf');return e?(e.dataset.ow||e.id||e.textContent):null}")
            hops.append(f)
            if f in ('0','1','2'): break
            await ev(PRESS,13)
        r3=await ev(PRESS,0)
        away=await ev("()=>({away:__DH.AWAY&&__DH.AWAY.n,mode:__DH.mode})")
        check('pad: the talk button opens the screen, B closes it, the D-pad reaches a Travel button and A travels',r1=='portal' and r2=='play' and away['away'] is not None and away['mode']=='play',{'r1':r1,'r2':r2,'hops':hops,'away':away})
        await ev("()=>{delete navigator.getGamepads;delete window.__gps;__DH.setDev('kb');__DH.owHome('quiet');__DH.setModeRaw('play')}")

        # ---- travel to each world and back; the home world is restored exactly ----
        await ev("()=>{const D=__DH;D.setModeRaw('paused')}")
        home=await ev(SNAP)
        await ev("()=>{window.__homeT=__DH.tiles}")
        hc=await ev("()=>{const D=__DH;let c=0,i=0,x=0;for(const v of D.tiles){if(v===4)c++;else if(v===5)i++;else if(v===6)x++}return{c,i,x}}")
        for n in range(3):
            r=await ev("""(n)=>{const D=__DH,hW=D.W,hH=D.H,hT=D.tiles;const ok=D.owTravel(n);D.setModeRaw('play');const W=D.W;let diff=0;for(let i=0;i<D.tiles.length;i++)if(D.tiles[i]!==hT[i])diff++;
              let c=0,ir=0,x=0;for(const v of D.tiles){if(v===4)c++;else if(v===5)ir++;else if(v===6)x++}
              return{ok,n:D.AWAY&&D.AWAY.n,W,H:D.H,hW,hH,diff,theme:D.OTHERW[n].theme,th:D.owTheme()===D.THEMES[D.OTHERW[n].theme],tur:D.turrets.length,core:D.core.away===1,coreHp:D.core.hp,ore:{c,i:ir,x},rich:D.OTHERW[n].rich,
               p1:Math.abs(D.P1.x-D.core.x)<80,mini:D.mini.width,t:!(document.getElementById('toast').textContent||'').includes(D.owName(n))&&(document.getElementById('banner').textContent||'').includes(D.owName(n))}}""",n)
            want={'c':'c','i':'i','x':'x'}
            rich_ok=all(r['ore'][k]>hc[k]*1.15 for k in r['rich'])
            check(f'travel to world {n} ({r["theme"]}): own tiles (another world), same size as home, theme look on, no turrets, stand-in Core at the return portal (home Core health), welcome banner (no repeated toast on top of it), its rich ores above home',r['ok'] and r['n']==n and r['W']==r['hW'] and r['H']==r['hH'] and r['diff']>3000 and r['th'] and r['tur']==0 and r['core'] and r['coreHp']==home['core'][2] and r['p1'] and r['mini']==r['W'] and r['t'] and rich_ok,{**r,'home':hc})
            # a few hundred ticks with mining and cave monsters
            r=await ev("""(n)=>{const D=__DH,W=D.W,o0=Object.assign({},D.S.ore),cx=W>>1;let mined=0;
              let tx=cx+14,ty=D.surf[tx]+32;D.P1.x=tx*20;D.P1.y=(ty-1)*20-D.P1.h;for(let y=ty-2;y<=ty;y++)for(let x=tx-1;x<=tx+1;x++){D.tiles[y*W+x]=0;D.markDirty(x,y)}
              // a tunnel 17 tiles to each side so the world's monsters have open floor to come out on whatever the caves look like
              {const fl=D.tiles[(ty+1)*W+tx]||2;for(let x=tx-17;x<=tx+17;x++){for(let y=ty-2;y<=ty;y++){D.tiles[y*W+x]=0;D.lava[y*W+x]=0;D.markDirty(x,y)}if(!D.tiles[(ty+1)*W+x]||D.lava[(ty+1)*W+x]){D.tiles[(ty+1)*W+x]=fl;D.lava[(ty+1)*W+x]=0}}}
              D.P1.inv=1e9;D.S.caveT=0;let seen=0,maxE=0;const h0=D.core.hp;
              for(let f=0;f<360;f++){D.P1.inv=1e9;if(f%12===0){for(let y=ty-6;y<ty+6;y++)for(let x=tx-6;x<tx+6;x++){const t=D.tiles[y*W+x];if(D.isOreT(t)){D.breakTile(x,y,true);mined++;break}}}
               if(f===120)D.S.caveT=0;D.tick(1);seen=Math.max(seen,D.enemies.filter(e=>e.cave).length);maxE=Math.max(maxE,D.enemies.length)}
              D.render();const o1=D.S.ore;return{mined,seen,ore:['c','i','x'].reduce((a,k)=>a+(o1[k]-o0[k]),0),core:D.core.hp===h0,mode:D.mode,away:!!D.AWAY,max:D.OTHERW[n].max,maxE}}""",n)
            check(f'world {n}: 360 ticks deep in the caves with mining and cave monsters, no errors; mined ore goes to S.ore; the home Core is never hurt',r['away'] and r['seen']>0 and r['maxE']<=r['max']+3 and r['ore']>0 and r['core'] and not errs,r)
            await ev("()=>__DH.setModeRaw('paused')")
            await pg.wait_for_timeout(120)
            await ev("()=>{const D=__DH;D.P1.x=D.core.x+60;D.P1.y=D.core.y+D.core.h-D.P1.h-2;D.cam.x=D.P1.x-640;D.cam.y=D.P1.y-420;D.enemies.length=0;D.setModeRaw('play');D.tick(2);D.setModeRaw('paused')}")
            await pg.wait_for_timeout(250)
            wid=await ev("(n)=>__DH.OTHERW[n].id",n)
            await pg.screenshot(path=str(OUT/f'worlds_{n}_{wid}.png'))
            # home: via the return portal for 0 and 2, via recall for 1
            if n==1:
                r=await ev("""()=>{const D=__DH;D.setModeRaw('play');D.onPress(D.KB.recall);let f=0;for(;f<80&&D.AWAY;f++)D.tick(1);D.setModeRaw('paused');return{f,away:!!D.AWAY,t:document.getElementById('toast').textContent===D.T('ow_home')}}""")
                check('{K_recall} away: after the recall bar you are home, with a toast',not r['away'] and 30<=r['f']<=60 and r['t'],r)
            else:
                r=await ev("""()=>{const D=__DH;D.setModeRaw('play');const b=D.ptBox();D.P1.x=b.x+b.w/2-7;D.P1.y=b.y+b.h-D.P1.h-2;D.tick(2);const near=D.nearPortal();D.onPress(D.KB.talk);D.setModeRaw('paused');return{near,away:!!D.AWAY}}""")
                check('{K_talk} at the return portal brings you home',r['near'] and not r['away'],r)
            r=await ev(SNAP)
            same=await ev("()=>__DH.tiles===window.__homeT")
            diff=[k for k in home if home[k]!=r[k]]
            pl=await ev("()=>{const D=__DH;return Math.abs(D.P1.x-D.core.x)<80&&Math.abs(D.P1.y-D.core.y)<80}")
            check(f'home again after world {n}: tiles, explored, lava, turrets, Core health, village, NPCs, farm, torches, chests, portal exactly as before; player at the Core',not diff and same and pl,{'diff':diff})
        r=await ev("()=>{const D=__DH;return{drop:D.OWC[0].live.chunks.every(c=>!c.cv),n:Object.keys(D.OWC).length}}")
        check('a world that was left keeps no rendered chunk canvases (memory)',r['drop'] and r['n']==3,r)

        # ---- dug state persists across visits and save/load ----
        r=await ev("""()=>{const D=__DH;D.setModeRaw('play');D.owTravel(1);const W=D.W,cx=W>>1,ids=[];for(let k=0;k<40;k++){const x=cx+20+k%10,y=D.surf[cx+20+k%10]+3+Math.floor(k/10);ids.push(y*W+x);D.tiles[y*W+x]=0}
          const bi=(D.surf[cx-25]-1)*W+cx-25;D.tiles[bi]=8;D.torches.add((D.surf[cx-26]-2)*W+cx-26);D.explored.fill(1,(D.H-10)*W,(D.H-9)*W);D.chests[0].open=true;window.__ids=ids;window.__bi=bi;D.owHome();
          D.owTravel(1);const a=ids.every(i=>D.tiles[i]===0)&&D.tiles[bi]===8&&D.torches.size===1&&D.chests[0].open;D.owHome();const ow=D.S.ow[1];return{a,v:ow.v,c:ow.c,h:ow.h.length,t:ow.t.length}}""")
        check('world 1 keeps its dug tiles, a block, a torch and an opened chest between visits (S.ow: visits counted)',r['a'] and r['v']>=3 and r['c']==[0] and r['h']==1 and r['t']>0,r)
        r=await ev("""()=>{const D=__DH;D.save();const raw=localStorage.getItem('deephold_save');D.setModeRaw('menu');D.newRun(5,'s');const ok=D.load('cz');D.setModeRaw('play');
          const st=JSON.parse(JSON.stringify(D.S.ow[1]));D.owTravel(1);const W=D.W;const a=window.__ids.every(i=>D.tiles[i]===0)&&D.tiles[window.__bi]===8&&D.torches.size===1&&D.chests[0].open;let e=0;for(let i=(D.H-10)*W;i<(D.H-9)*W;i++)e+=D.explored[i];
          D.owHome();return{ok,a,e,W,portal:!!D.S.portal,st:Object.keys(st)}}""")
        check('after save and load: world 1 still has its dug tiles, block, torch, opened chest and explored rows',r['ok'] and r['a'] and r['e']==r['W'] and r['portal'],r)

        # ---- a save made away loads at home; ore is kept ----
        await ev("()=>__DH.setModeRaw('paused')")
        home=await ev(SNAP)
        r=await ev("""()=>{const D=__DH;D.setModeRaw('play');D.owTravel(2);D.S.ore.x+=7;D.drops.push({x:D.P1.x,y:D.P1.y,vx:0,vy:0,k:'i',t:0});const oo=Object.assign({},D.S.ore);oo.i++;const ore=JSON.stringify(oo);D.save();D.setModeRaw('menu');D.newRun(9,'m');const ok=D.load('cz');D.setModeRaw('paused');
          return{ok,away:!!D.AWAY,ore,ore2:JSON.stringify(D.S.ore),pl:Math.abs(D.P1.x-D.core.x)<130}}""")
        r2=await ev(SNAP)
        diff=[k for k in home if home[k]!=r2[k] and k!='npc']  # villagers walk in again from S.vil (NPCS is never saved)
        check('a game saved in another world loads at home at the Core with every ore and the home world exactly as it was',r['ok'] and not r['away'] and r['ore']==r['ore2'] and r['pl'] and not diff,{**r,'diff':diff})

        # ---- save size: home + 3 worlds after heavy digging ----
        r=await ev("""()=>{const D=__DH;D.setModeRaw('play');let dug=0;for(let n=0;n<3;n++){D.owTravel(n);const W=D.W;for(let y=45;y<D.H-6;y++)for(let x=4;x<W-4;x++){if((x*7+y*13)%5<3&&D.tiles[y*W+x]&&D.tiles[y*W+x]!==7){D.tiles[y*W+x]=0;dug++}}D.explored.fill(1);D.owHome()}
          D.save();const n=localStorage.getItem('deephold_save').length;const ow=JSON.stringify(D.S.ow).length;let tot=0;for(let i=0;i<localStorage.length;i++){const k=localStorage.key(i);tot+=k.length+localStorage.getItem(k).length}return{save:n,ow,tot,dug}}""")
        print(f"     save size: {r['save']/1024:.0f} KB (other worlds: {r['ow']/1024:.0f} KB after {r['dug']} dug tiles in 3 worlds); all localStorage {r['tot']/1024:.0f} KB")
        check('save with home + 3 heavily dug worlds stays well under 2 MB',r['save']<2*1024*1024 and r['tot']<2*1024*1024,r)
        r=await ev("()=>{const D=__DH;D.setModeRaw('menu');D.newRun(3,'m');const ok=D.load('cz');D.setModeRaw('play');D.owTravel(0);let z=0;const W=D.W;for(let y=45;y<D.H-6;y++)for(let x=4;x<W-4;x++)if((x*7+y*13)%5<3&&!D.tiles[y*W+x])z++;D.owHome();return{ok,z}}")
        check('the heavy digging comes back after load',r['ok'] and r['z']>10000,r)

        # ---- an old save without the fields ----
        r=await ev("""()=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode='cozy';D.newRun(4321,'m');D.S.day=10;D.save();const t=D.tiles.slice();
          const d=JSON.parse(localStorage.getItem('deephold_save'));delete d.S.portal;delete d.S.ow;localStorage.setItem('deephold_save',JSON.stringify(d));D.newRun(1,'l');const ok=D.load('cz');D.setModeRaw('play');
          let same=t.length===D.tiles.length;for(let i=0;same&&i<t.length;i++)if(t[i]!==D.tiles[i])same=false;const p0=D.S.portal,ow=D.S.ow;D.S.tip=null;D.tick(75);return{ok,same,p0,ow,p1:!!D.S.portal}}""")
        check('an old save without portal fields loads exactly; no portal at first, then it opens (day 10)',r['ok'] and r['same'] and r['p0'] is None and r['ow']=={} and r['p1'],r)

        # ---- Cozy: the night key away ----
        r=await ev("""()=>{const D=__DH;D.setModeRaw('play');D.owTravel(0);D.onPress(D.KB.night);const t=document.getElementById('toast').textContent;const nb=document.getElementById('nightBtn');D.hud();
          return{t,want:D.T('ow_nightkey'),phase:D.S.phase,away:!!D.AWAY,mode:D.mode,nb:nb.classList.contains('hidden'),ph:document.getElementById('phS').textContent}}""")
        check('Cozy away: the night key only shows "Go back home first" (no night, no briefing); the night button is hidden; the day panel names the world',r['t']==r['want'] and r['phase']=='day' and r['away'] and r['mode']=='play' and r['nb'] and 'Crystal Wilds' in r['ph'],r)
        r=await ev("""()=>{const D=__DH;D.owHome('quiet');D.hud();D.setLang('de');D.layoutHud();D.setLang('en');D.hud();D.layoutHud();D.owTravel(0);D.setModeRaw('play');D.hud();D.layoutHud();const l=document.getElementById('coreLbl'),b=l.nextElementSibling.getBoundingClientRect(),r=l.getBoundingClientRect();return{w:l.style.width,t:l.textContent,want:D.T('h_corehome'),fit:l.scrollWidth<=l.clientWidth+1,clear:r.right<=b.left+1}}""")
        check('away: the HUD label "Home Core" is measured again and is not covered by its bar',r['t']==r['want'] and r['fit'] and r['clear'],r)
        # ---- no turrets away; Shop says why ----
        r=await ev("""()=>{const D=__DH;const o=D.S.owned.bolt,c=JSON.stringify(D.S.ore);D.S.ore.c+=500;D.S.ore.i+=500;D.S.ore.x+=500;D.openShop();const btn=[...document.querySelectorAll('#gridDef [data-buy]')],vb=[...document.querySelectorAll('#gridVil [data-buy]')];
          const why=document.querySelector('#gridDef .owno');D.buy('t:bolt');const pl=D.S.placing;const wb=[...document.querySelectorAll('#gridArm [data-buy]')].some(b=>!b.disabled);D.closeShop();D.S.ore.c-=500;D.S.ore.i-=500;D.S.ore.x-=500;
          return{dis:btn.every(b=>b.disabled),vdis:vb.every(b=>b.disabled),why:why&&why.textContent,want:D.T('ow_shop'),pl,o,o2:D.S.owned.bolt,wb}}""")
        check('away: every turret and village button in the Shop is off with a reason line; buying a turret does nothing; weapons can still be bought',r['dis'] and r['vdis'] and r['why']==r['want'] and r['pl'] is None and r['o']==r['o2'] and r['wb'],r)
        r=await ev("()=>{const D=__DH;D.openMap();const t=document.querySelector('#map header h2').textContent;const w=D.mini.width;D.setModeRaw('play');D.owHome('quiet');D.openMap();const t2=document.querySelector('#map header h2').textContent;D.setModeRaw('play');return{t,w,t2,W:D.W}}")
        check('the map shows the other world with its name; at home the normal title',r['t']=='MAP · Crystal Wilds' and r['w']==240 and r['t2']=='MAP',r)

        # ---- Challenge: dusk warning and pulled home before the night ----
        await ev(SETUP,[606,'challenge','m'])
        r=await ev("""()=>{const D=__DH;D.S.day=10;D.tick(75);const p=!!D.S.portal;D.S.t=40;D.owTravel(1);D.S.t=20.5;D.tick(30);const w=document.getElementById('toast').textContent;const hT=D.AWAY.home.tiles;D.S.t=.5;D.tick(30);
          return{p,w,want:D.T('ow_dusk'),away:!!D.AWAY,phase:D.S.phase,home:D.tiles===hT,core:D.core.away===undefined,q:D.S.spawnQ.length+D.enemies.length}}""")
        check('Challenge away: the timer runs, a warning at 20 s, at nightfall everyone is pulled home before the night starts',r['p'] and r['w']==r['want'] and not r['away'] and r['phase']=='night' and r['home'] and r['core'] and r['q']>0,r)
        r=await ev("()=>{const D=__DH;D.S.phase='day';D.S.t=30;D.S.spawnQ=[];D.enemies.length=0;D.owTravel(0);D.startNight();return{away:!!D.AWAY,phase:D.S.phase}}")
        check('startNight() while away always goes home first',not r['away'] and r['phase']=='night',r)

        # ---- co-op: both travel ----
        await ev(SETUP,[31,'cozy','m',1])
        r=await ev("""()=>{const D=__DH;D.S.day=10;D.tick(75);const has=!!D.P2;D.P2.x=40;D.owTravel(2);const a=[Math.abs(D.P1.x-D.core.x)<80,Math.abs(D.P2.x-D.core.x)<80];D.tick(30);D.owHome();const b=[Math.abs(D.P1.x-D.core.x)<80,Math.abs(D.P2.x-D.core.x)<80];return{has,a,b}}""")
        check('co-op: player 2 travels with player 1 and comes home too',r['has'] and all(r['a']) and all(r['b']),r)
        r=await ev("""()=>{const D=__DH;D.P2.dead=true;D.P2.respawnT=5;D.P2.hp=0;D.owTravel(0);const a={dead:D.P2.dead,hp:D.P2.hp,rt:D.P2.respawnT};D.owHome('quiet');return{a,dead:D.P2.dead,hp:D.P2.hp}}""")
        check('travelling never revives a dead player (the respawn timer keeps running)',r['a']['dead'] and r['a']['hp']==0 and r['a']['rt']==5 and r['dead'] and r['hp']==0,r)
        r=await ev("""()=>{const D=__DH;D.P2.dead=false;D.P2.hp=D.P2.maxHp;D.S.weather='rain';D.S.olDay=0;D.owTravel(1);D.setModeRaw('play');const a={w:D.S.weather,hint:D.olHintOn()};
          D.renderMapUI();const lg=document.getElementById('mapLg').textContent,ol=document.getElementById('mapOre').textContent,lbl=document.getElementById('coreLbl');D.hud();const lt=lbl.textContent;
          D.owHome('quiet');D.setModeRaw('play');D.renderMapUI();const lg2=document.getElementById('mapLg').textContent;D.hud();return{a,lg,ol,lbl:lt,w:D.S.weather,hint:D.olHintOn(),lg2,lbl2:lbl.textContent,olDay:D.S.olDay}}""")
        check('away: no home weather (rain stays at home), no home ore hint; map legend shows the return portal (no Core, no Rift Heart); ore-left panel names the portal and says ore does not grow back; HUD says HOME CORE; all back at home',
          r['a']['w']=='clear' and not r['a']['hint'] and 'Return portal' in r['lg'] and 'Rift Heart' not in r['lg'] and 'Core' not in r['lg'] and 'Left of the portal' in r['ol'] and 'does not grow back' in r['ol'] and 'Core' not in r['ol']
          and r['lbl']=='HOME CORE' and r['lbl2']=='CORE' and r['w']=='rain' and r['hint'] and 'Core' in r['lg2'] and r['olDay']==0,r)
        r=await ev("""()=>{const D=__DH,got=[];D.owTravel(0);D.setModeRaw('play');const c=document.getElementById('bigmap').getContext('2d'),f=c.fillText;c.fillText=function(t,...a){got.push(t);return f.call(this,t,...a)};
          try{D.renderMapUI();D.drawBigMap()}finally{c.fillText=f}D.owHome('quiet');const h=[];c.fillText=function(t,...a){h.push(t);return f.call(this,t,...a)};try{D.drawBigMap()}finally{c.fillText=f}return{got,h}}""")
        check('big map away names the world\'s own layers (Prism Fields, Geode Caves...), never the home ones; home keeps Surface/Caves',any('PRISM FIELDS' in t.upper() for t in r['got']) and not any(('FROST' in t.upper() or 'MAGMA' in t.upper() or 'SURFACE' in t.upper()) for t in r['got']) and any('SURFACE' in t.upper() for t in r['h']),r)
        # ---- Peaceful: travel works, no monsters ----
        await ev(SETUP,[32,'peace','m'])
        r=await ev("""()=>{const D=__DH;D.S.day=10;D.tick(75);const ok=D.owTravel(0);const W=D.W,tx=(W>>1)+14;D.P1.x=tx*20;D.P1.y=(D.surf[tx]+30)*20;D.S.caveT=0;D.tick(200);const e=D.enemies.length;D.owHome();return{ok,e}}""")
        check('Peaceful: the portal works, no cave monsters away',r['ok'] and r['e']==0,r)

        # ---- texts fit: every language at 844x390 and 1280x800 (portal screen, toasts, banner) ----
        FIT="""(lg)=>{const D=__DH;D.setLang(lg);D.setModeRaw('play');if(D.AWAY)D.owHome('quiet');D.openPortal();const sh=document.querySelector('#portal .sheet'),W=innerWidth,H=innerHeight,bad=[];
          const r=sh.getBoundingClientRect();if(r.right>W+1||r.left<-1)bad.push('sheet');if(sh.scrollWidth>sh.clientWidth+1)bad.push('sheet-x');
          for(const e of sh.querySelectorAll('.owc,.owc *,header *')){if(e.scrollWidth>e.clientWidth+2&&getComputedStyle(e).overflowX!=='visible')bad.push(e.className||e.tagName);const q=e.getBoundingClientRect();if(q.width&&(q.right>r.right+1||q.left<r.left-1))bad.push('out:'+(e.className||e.tagName))}
          const keys=[];for(const k of ['pt_open','ow_home','ow_dusk','ow_pulled','ow_nightkey','pt_night'])keys.push(D.T(k));for(const k of ['ow_ol_note','h_corehome'])keys.push(D.T(k));
          D.closePortal();const t=document.getElementById('toast');let tw=0;for(const s of keys){t.textContent=s;const q=t.getBoundingClientRect();tw=Math.max(tw,q.width);if(q.right>W+1||q.left<-1)bad.push('toast:'+s)}
          D.banner(D.owName(1),D.T('ow_wel_s'),'teal');const bn=document.getElementById('banner').getBoundingClientRect();if(bn.right>W+1||bn.left<-1)bad.push('banner');return{bad,tw:Math.round(tw)}}"""
        await ev(SETUP,[44,'cozy','m'])
        await ev("()=>{const D=__DH;D.S.day=10;D.tick(75)}")
        for vp in [(844,390),(1280,800)]:
            await pg.set_viewport_size({'width':vp[0],'height':vp[1]});await pg.wait_for_timeout(200)
            res={}
            for lg in ['en','id','es','zh','pt','ru','de','ja']:
                res[lg]=await ev(FIT,lg)
                if lg in ('de','ja') and vp[0]==844:
                    await ev("()=>__DH.openPortal()");await pg.wait_for_timeout(450);await pg.screenshot(path=str(OUT/f'worlds_screen_{lg}_844.png'));await ev("()=>__DH.closePortal()")
            check(f'portal screen, toasts and banner fit in every language at {vp[0]}x{vp[1]}',all(not v['bad'] for v in res.values()),{k:v for k,v in res.items() if v['bad']} or res)
        await ev("()=>__DH.setLang('en')")
        await pg.set_viewport_size({'width':1280,'height':720})

        # ---- the three worlds' own look (THEMES, WART): tiles, surface, decorations, thumbnails, music ----
        r=await ev("""()=>{const D=__DH,out=[],OWN={crystal:[41,42,43,44,46,38],jungle:[27,28,29,30,36,39],ember:[31,32,33,34,37,40]},LAY=[1,2,3,10,11,12];
          const tiles=Object.values(OWN).flat().map((t,k)=>({t,hp:D.THP[t]===D.THP[LAY[k%6]],tex:!!D.TEX[t]&&D.TEX[t].length===4,mm:!!D.MM[t],pal:!!D.PAL[t]}));
          for(let n=0;n<3;n++){const o=D.owGet(n).live,th=D.OTHERW[n].theme,own=OWN[th],T=D.THEMES[th],wa=D.WART[T.art];let home=0,mine=0,fz=0;for(const v of o.tiles){if(v===1||v===2||v===3||v===10||v===11||v===12||v===14)home++;if(v===20||v===21)fz++;if(own.includes(v))mine++}
           let step=0;for(let x=1;x<o.W;x++)step=Math.max(step,Math.abs(o.surf[x]-o.surf[x-1]));let slava=0;for(let x=0;x<o.W;x++)if(o.lava[o.surf[x]*o.W+x])slava++;let sore=0,deep=0;for(let x=0;x<o.W;x++){let y=0;while(y<o.H-1&&!o.tiles[y*o.W+x]&&!o.lava[y*o.W+x])y++;if(D.isOreT(o.tiles[y*o.W+x])&&o.tiles[(y+1)*o.W+x]!==44&&o.tiles[(y+1)*o.W+x]!==47)sore++}for(let i=(D.SURF+80)*o.W;i<o.tiles.length;i++)if(o.tiles[i]===own[4])deep++;let rift=0,rore=0;for(let i=(D.SURF+90)*o.W;i<o.tiles.length;i++){if(o.tiles[i]===own[5])rift++;if(o.tiles[i]===13)rore++}
           const kinds=[...new Set(o.deco.map(d=>d.k))];out.push({th,home,fz,mine,step,slava,sore,deep,rift,rore,dart:!!wa.odeep&&[4,5,6,13].every(t=>wa.odeep[t]&&wa.odeep[t].length===4)&&wa.back.k.length===4,kinds,dk:kinds.length>=4&&kinds.every(k=>D.DECO[k]&&D.DECO[k].length),fung:o.FUNGW,
            art:!!wa&&[4,5,6].every(t=>wa.otex[t]&&wa.otop[t])&&wa.back.d.length===4&&wa.back.s.length===4,trk:!!D.TRK[T.track],sky:T.sky.length===3})}
          const th=[0,1,2].map(n=>D.owThumb(n));return{tiles,out,thumbs:th.map(u=>u.length),same:new Set(th).size}}""")
        check('world tiles appended (jungle/ember 27-40, Crystal Wilds 41-47): each has the tile health of the home layer it stands in for (deep rock = Basalt, Rift-layer rock = Rift Rock), 4 art variants, map and particle colours',all(t['hp'] and t['tex'] and t['mm'] and t['pal'] for t in r['tiles']),r['tiles'])
        for o in r['out']:
            okw=o['home']==0 and o['sore']==0 and o['deep']>2000 and o['rift']>2000 and o['rore']>50 and o['dart'] and o['mine']>10000 and o['dk'] and o['art'] and o['trk'] and o['sky']
            if o['th']=='crystal': okw=okw and o['step']<=2 and not o['fung'] and o['fz']==0
            if o['th']=='jungle': okw=okw and o['step']<=2 and not o['fung'] and o['fz']==0
            if o['th']=='ember': okw=okw and o['slava']>=6 and not o['fung'] and o['fz']==0
            check(f"{o['th']}: only its own tiles (no home grass, dirt, stone, ice, Basalt or Rift Rock; its own deep rock below 80 m and its own Rift-layer rock below 90 m with Rift Ore drawn on it, deep ore drawn on the deep rock, no ore on the surface line (Crystal Wilds: only the crystal tips of its spires and shrine); no Fungal Caves away (the jungle has its own glow grottos)), its decorations, ore drawn on its rock, cave walls, sky and music; smooth crystal plains / jungle hills / surface lava pools",okw,o)
        check('portal screen thumbnails: three different pictures drawn from the worlds',r['same']==3 and all(n>5000 for n in r['thumbs']),r['thumbs'])
        r=await ev("""()=>{const D=__DH,o={};D.setModeRaw('play');for(let n=0;n<3;n++){D.owTravel(n);D.setModeRaw('play');const W=D.W,rk=D.THEMES[D.OTHERW[n].theme].rift;let i=-1;for(let k=(D.SURF+100)*W;k<D.tiles.length;k++)if(D.tiles[k]===rk){i=k;break}
          const x=i%W,y=(i/W)|0,d0=D.S.drill;D.S.drill=0;const no=D.damageTile(x,y,1e6,false),kept=D.tiles[i]===rk;D.S.drill=1;const yes=D.damageTile(x,y,1e6,false);D.S.drill=d0;o[n]={i,no,kept,yes,gone:D.tiles[i]===0};D.owHome('quiet')}return o}""")
        check('the Rift-layer rock of each world needs the Rift Drill, like home Rift Rock',all(v['i']>0 and not v['no'] and v['kept'] and v['yes'] and v['gone'] for v in r.values()),r)
        r=await ev("""()=>{const D=__DH,o={};D.setModeRaw('play');for(let n=0;n<3;n++){D.owTravel(n);D.setModeRaw('play');D.P1.x=(D.W>>1)*20+60;D.P1.y=(D.surf[(D.W>>1)+3]-2)*20;D.MUSIC.deep=false;D.MUSIC.fung=false;o[D.OTHERW[n].theme]=D.wantTrack();
           const W=D.W,x=(W>>1)+3,y=D.surf[x]+4,b0=D.S.ore.b,t=D.tiles[y*W+x];D.breakTile(x,y,true);o['b'+n]=D.isOreT(t)||D.S.ore.b===Math.min(999,b0+1);D.render();D.owHome('quiet')}
          o.home=D.wantTrack();D.setModeRaw('paused');return o}""")
        check("each world plays its own day music near the surface (crystal, jungle, ember) and home plays the home music again; world rock mined gives a Block",r['crystal']=='crystal' and r['jungle']=='jungle' and r['ember']=='ember' and r['home'] in ('cozyDay','day') and r['b0'] and r['b1'] and r['b2'],r)
        st=await ev("""async()=>{const D=__DH,out={};for(const k of ['crystal','jungle','ember']){const tr=D.TRK[k];D.mprep(tr);const bad=[];for(const n of tr.form)if(!tr.S[n])bad.push('form '+n);
           for(const n in tr.S){const s=tr.S[n];if(s.h.length!==16)bad.push(n+' bars');if(s.h.some(c=>!c))bad.push(n+' chord');if(s.m&&s.m.length!==64)bad.push(n+' melody');for(const q of ['b','a','d','cp'])if(s[q]&&!tr.P[s[q]])bad.push(n+' '+q);
            for(const q of ['b','a'])if(s[q]&&tr.P[s[q]].length!==16)bad.push(n+' '+q+' length');if(s.l&&!tr.v[s.l])bad.push(n+' lead')}out[k]=bad}
          D.ensureAC();let pl='no audio';if(D.AC){try{await D.AC.resume()}catch(e){}let t=D.AC.currentTime+.1;for(const k of ['crystal','jungle','ember']){const sp=60/D.TRK[k].bpm/4;for(let s=0;s<64*4;s++){D.mstep(k,s%64,t,sp);t+=sp*.02}}pl='ok'}return{out,pl}}""")
        check('the world tracks are complete and play through all their sections',st['out']=={'crystal':[],'jungle':[],'ember':[]} and st['pl'] in ('ok','no audio'),st)

        # ---- touch: the talk button opens the screen, a tap on Travel travels ----
        tctx=await b.new_context(viewport={'width':844,'height':390},has_touch=True,is_mobile=True,device_scale_factor=1)
        tp=await tctx.new_page();tp.on('pageerror',lambda e: errs.append('PAGEERROR (touch): '+str(e)))
        await tp.goto(GAME);await tp.evaluate("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1')}");await tp.reload();await tp.wait_for_function("()=>!!window.__DH")
        await tp.evaluate(SETUP,[45,'cozy','m'])
        await tp.evaluate("()=>{const D=__DH;D.S.day=10;D.tick(75);const b=D.ptBox();D.P1.x=b.x+b.w/2-7;D.P1.y=b.y+b.h-D.P1.h-2;D.P1.vx=0;D.tick(2)}")
        await tp.evaluate("()=>window.dispatchEvent(new Event('touchstart'))");await tp.evaluate("()=>{const D=__DH;D.setModeRaw('play');D.S.placing=null;const b=D.ptBox();D.P1.x=b.x+b.w/2-7;D.P1.y=b.y+b.h-D.P1.h-2;D.hud()}")
        await tp.wait_for_timeout(150)
        vis=await tp.evaluate("()=>!document.getElementById('tbTalk').classList.contains('hidden')")
        await tp.tap('#tbTalk');await tp.wait_for_timeout(250)
        m=await tp.evaluate("()=>__DH.mode")
        await tp.tap('#ptList [data-ow="1"]');await tp.wait_for_timeout(250)
        a=await tp.evaluate("()=>({away:__DH.AWAY&&__DH.AWAY.n,mode:__DH.mode})")
        check('touch: the talk button shows at the portal, opens the screen, a tap on Travel travels',vis and m=='portal' and a['away']==1 and a['mode']=='play',{'vis':vis,'m':m,**a})
        await tp.evaluate("()=>{__DH.setModeRaw('menu');localStorage.clear()}");await tctx.close()

        await ev("()=>{__DH.setModeRaw('menu');localStorage.removeItem('deephold_save');localStorage.removeItem('deephold_save_ch');localStorage.removeItem('deephold_save_pc')}")
        await pg.wait_for_timeout(300);await b.close()
        print(len(errs),'page error(s)');[print(e) for e in errs[:10]]
        print('NO ERRORS' if not fails and not errs else 'FAILED: '+str(fails))
        if fails or errs: sys.exit(1)
asyncio.run(main())
