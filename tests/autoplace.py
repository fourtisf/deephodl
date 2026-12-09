import os,sys,pathlib,json
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# v1.8.2 Auto Place, reworked into a fortress builder (ALFA: "I chose Auto Place thinking it would BUILD a strategic defense, but it
# only arranged the turrets"). One action in the Storage panel shows the plan as a ghost over the world with a bar (Build / Cancel;
# Enter / Esc, pad A / B), then builds a fortress from the player's Blocks (one each, never more than owned) and puts every Storage
# turret on it (free, like Place). Each side, from the Core outward: yard, a stepped keep (each column 2 blocks higher
# toward its peak, Doors in its lowest 2 rows), a low curtain wall, a moat with traps, an outer wall. Day, home, not the tutorial.
# Never on the Core, houses, plots, the portal or lava. Monsters still reach the Core (bricks can be dug, the flow field stays
# complete). Store All undoes it. A boss-night simulation (day 23 Cozy, 40 turrets, 273 Blocks, like ALFA's world) compares the
# fortress (273 and 40 Blocks) with the same turrets on the scored placement spots and no blocks, on 4 worlds of every size.
LANGS=['en','id','es','zh','pt','ru','de','ja']
NEW=['ap_btn','ap_tip','ap_build','ap_pv_tb','ap_pv_t','ap_pv_b','ap_pv_mv','ap_pv_more','ap_ask_u','ap_done_t','ap_done_b','ap_left','ap_none','ap_full']
MIX="['bolt','flame','tesla','frost','mortar','spike','mine','bolt','tesla','bolt']"
SETUP="""(a)=>{const [seed,sz,n,b]=a,D=__DH;D.META.sel.mode='cozy';D.start(seed,sz);D.S.tip=null;D.TQ.length=0;Object.assign(D.S.ore,{c:5000,i:5000,x:500,b});D.P.inv=1e9;
  for(const id of ['mira','brann'])D.arrive(id);D.addPlot();D.addPlot();Object.assign(D.S.deco,{fire:1,lamp:1,garden:1,well:1,statue:1});D.portalOpen(true);D.tick(10);D.setModeRaw('play');
  const M=%s;D.S.bag=[];for(let i=0;i<n;i++){const t=M[i%%M.length];D.S.bag.push({type:t,lvl:1+(i%%3),spent:Object.assign({},D.TDEF[t].base)})}return D.S.bag.length}""" % MIX
# ALFA's night: day 23 (a Frost Warden boss night), Cozy, 40 turrets of every kind, 273 Blocks
MIX23="['bolt','bolt','tesla','frost','mortar','flame','bolt','tesla','bolt','mortar','spike','mine','bolt','frost','tesla','bolt','flame','mortar','bolt','tesla']"
SETUP23="""(a)=>{const [seed,sz,n,b]=a,D=__DH;D.META.sel.mode='cozy';D.start(seed,sz);D.S.tip=null;D.TQ.length=0;Object.assign(D.S.ore,{c:5000,i:5000,x:500,b});D.P.inv=1e9;
  for(const id of ['mira','brann'])D.arrive(id);D.addPlot();D.addPlot();Object.assign(D.S.deco,{fire:1,lamp:1,garden:1,well:1,statue:1});D.portalOpen(true);D.tick(10);D.setModeRaw('play');
  D.S.day=23;const M=%s;D.S.bag=[];for(let i=0;i<n;i++){const t=M[i%%M.length];D.S.bag.push({type:t,lvl:1,spent:Object.assign({},D.TDEF[t].base)})}return D.S.bag.length}""" % MIX23
# the whole night with __DH.tick (30 steps a second, at most `cap` seconds), Math.random seeded; the player stays far away and cannot
# be hurt. Core health is made huge so every hit is counted (damage summed step by step: the dawn heals the Core).
NIGHT="""(a)=>{const [rs,cap]=a,D=__DH;let s=rs>>>0;Math.random=()=>{s=(s+0x6D2B79F5)>>>0;let t=s;t=Math.imul(t^t>>>15,t|1);t^=t+Math.imul(t^t>>>7,t|61);return((t^t>>>14)>>>0)/4294967296};
 D.setModeRaw('play');D.P.x=3*20;D.P.y=(D.topSolid(3)-2)*20;D.P.inv=1e9;D.core.maxHp=D.core.hp=1e7;D.startNight(false);const t0=D.turrets.length,near=new Set();let i=0,dmg=0,lh=1e7,total=D.S.nightTotal;
 for(;i<30*cap&&D.S.phase==='night';i++){D.P.inv=1e9;D.P.x=3*20;D.tick(1);if(D.core.hp<lh)dmg+=lh-D.core.hp;lh=D.core.hp;if(D.mode!=='play')D.setModeRaw('play');
  for(const e of D.enemies)if(!e.fly&&Math.abs(e.x+e.w/2-D.core.x-D.core.w/2)<D.core.w/2+e.w/2+12&&Math.abs(e.y+e.h/2-D.core.y-D.core.h/2)<60)near.add(e)}
 return{dmg:Math.round(dmg),reached:near.size,secs:Math.round(i/30),left:D.enemies.filter(e=>!e.cave).length+D.S.spawnQ.length,total,lost:t0-D.turrets.length,done:D.S.phase!=='night'}}"""
# cells that must stay free: Core box +1, house rooms, plot columns above the ground, the portal +1 (each with the air above)
BAD="""()=>{const D=__DH,W=D.W,bad=new Uint8Array(W*D.H),mk=(x0,y0,x1,y1)=>{for(let x=Math.max(0,x0);x<=Math.min(W-1,x1);x++){for(let y=Math.max(0,y0);y<=y1;y++)bad[y*W+x]=1;for(let y=y0-1;y>=0&&!D.tiles[y*W+x];y--)bad[y*W+x]=1}},
  bx=(r,m)=>mk(Math.floor(r.x/20)-m,Math.floor(r.y/20)-m,Math.floor((r.x+r.w-1)/20)+m,Math.floor((r.y+r.h-1)/20)+m);
  bx(D.core,1);for(const id in D.S.vil){const v=D.S.vil[id];mk(v.col-3,v.gy-7,v.col+3,v.gy-1)}const pb=D.ptBox();if(pb)bx(pb,1);
  for(let i=0;i<D.S.farm.length;i++){const c=Math.floor(D.plotX(i)/20),g=D.topSolid(c);mk(c,g-2,c,g-1)}window.__bad=bad;return 1}"""
BUILT="(()=>{const D=__DH;let n=0;for(let i=0;i<D.tiles.length;i++)if(D.isBuilt(D.tiles[i]))n++;return n})()"
STATE="""()=>{const D=__DH,W=D.W;let br=0,dr=0;for(let i=0;i<D.tiles.length;i++){if(D.isBuilt(D.tiles[i]))br++;if(D.tiles[i]===18)dr++}
  const cells=D.turrets.map(t=>t.ty*W+t.tx),bad=window.__bad;
  return{n:D.turrets.length,bag:D.S.bag.length,b:D.S.ore.b,br,dr,uniq:new Set(cells).size===cells.length,
   valid:D.turrets.every(t=>!D.tiles[t.ty*W+t.tx]&&!D.lava[t.ty*W+t.tx]&&D.solid(t.tx,t.ty+1)&&t.tx>=1&&t.tx<W-1),
   bad:D.turrets.filter(t=>bad&&bad[t.ty*W+t.tx]).map(t=>[t.type,t.tx,t.ty]),
   inCore:D.turrets.some(t=>t.x<D.core.x+D.core.w&&t.x+20>D.core.x&&t.y<D.core.y+D.core.h&&t.y+20>D.core.y)}}"""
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
        await pg.goto(GAME);await pg.wait_for_timeout(300)
        await ev("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_meta',JSON.stringify({shards:0}))}")
        await pg.reload();await pg.wait_for_timeout(500)

        # ---- texts in every language
        r=await ev("(a)=>{const [K,LG]=a,L=__DH.L,miss=[];for(const lg of LG)for(const k of K)if(!L[lg]||!L[lg][k])miss.push(lg+':'+k);return{miss,id:L.id.ap_btn,en:L.en.ap_btn,b:L.en.ap_build}}",[NEW,LANGS])
        check('Auto Place texts exist in all 8 languages (English "Auto Place" / "Build", Indonesian "Pasang Otomatis")',not r['miss'] and r['en']=='Auto Place' and r['id']=='Pasang Otomatis' and r['b']=='Build',r)

        n=await ev(SETUP,[777,'m',40,150])
        await ev(BAD)
        s0=await ev(STATE)
        check('setup: 40 turrets in Storage, 150 Blocks, nothing placed',n==40 and s0['n']==0 and s0['b']==150,s0)

        # ---- the Storage panel button opens the preview: the plan drawn over the world, a bar with Build / Cancel
        r=await ev("""()=>{const D=__DH;D.openShop();const bt=document.querySelector('#bagW [data-bag="auto"]');return{bt:!!bt,dis:bt&&bt.disabled,txt:bt&&bt.innerText,padk:D.PADK.includes('data-bag'),all:!!document.querySelector('#bagW [data-bag="all"]'),fill:!!document.querySelector('#bagW [data-bag="fill"]')}}""")
        check('the Storage panel has an Auto Place button next to Store All and Restore Ground (data-bag key for the pad)',r['bt'] and not r['dis'] and r['txt']=='Auto Place' and r['padk'] and r['all'] and r['fill'],r)
        await pg.click('#bagW [data-bag="auto"]');await pg.wait_for_timeout(200)
        PV="""()=>{const D=__DH,A=D.APV,el=document.getElementById('apv'),it=D.padItems();return{mode:D.mode,show:!el.classList.contains('hidden'),t:document.getElementById('apvT').textContent,s:document.getElementById('apvS').textContent,
          y:document.getElementById('apvYes').textContent,no:document.getElementById('apvNo').textContent,prim:document.getElementById('apvYes').classList.contains('primary'),pad:it.map(x=>x.id),hud:document.getElementById('hud').classList.contains('hidden'),
          cells:A?A.plan.cells.length:-1,spots:A?A.plan.spots.length:-1,doors:A?A.plan.cells.filter(q=>q.t===18).length:-1,bag:D.S.bag.length,b:D.S.ore.b,built:"""+BUILT+"""}}"""
        d=await ev(PV)
        check('the preview opens: mode apv, bar "Build a fortress: 40 turrets · N blocks", Build (pad default) and Cancel, HUD hidden',d['mode']=='apv' and d['show'] and d['t']=='Build a fortress: 40 turrets · %d blocks'%d['cells'] and d['y']=='Build' and d['no']=='Cancel' and d['prim'] and d['pad']==['apvYes','apvNo'] and d['hud'] and 'Store All' in d['s'],d)
        check('the plan uses 80 of the 150 Blocks owned (the fortress is at most 80 blocks: more defended worse), some Doors, and has a cell for all 40 turrets',d['cells']==80 and d['doors']>0 and d['spots']==40,d)
        check('nothing changes while the preview is shown',d['bag']==40 and d['b']==150 and d['built']==s0['br'],d)
        r=await ev("()=>{const D=__DH;try{D.render();return 'ok'}catch(e){return String(e)}}")
        check('the ghost of the plan draws without errors',r=='ok',r)
        await pg.click('#apvNo');await pg.wait_for_timeout(200)
        s1=await ev(STATE);m=await ev("()=>__DH.mode")
        check('Cancel changes nothing and goes back to the Shop',s1['n']==0 and s1['bag']==40 and s1['b']==150 and s1['br']==s0['br'] and m=='shop',dict(s1,mode=m))
        await pg.click('#bagW [data-bag="auto"]');await pg.wait_for_timeout(200)
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(200)
        s1=await ev(STATE);m=await ev("()=>__DH.mode")
        check('Esc cancels the preview too',s1['n']==0 and s1['b']==150 and m=='shop',dict(s1,mode=m))
        await pg.click('#bagW [data-bag="auto"]');await pg.wait_for_timeout(200)
        await pg.focus('#apvNo');await pg.keyboard.press('Enter');await pg.wait_for_timeout(200)
        s1=await ev(STATE);m=await ev("()=>__DH.mode")
        check('Enter with Cancel focused (Tab, the D-pad, Steam Input) cancels: nothing built, back to the Shop',s1['n']==0 and s1['bag']==40 and s1['b']==150 and s1['br']==s0['br'] and m=='shop',dict(s1,mode=m))
        await pg.click('#bagW [data-bag="auto"]');await pg.wait_for_timeout(200)
        asked=(await ev(PV))['cells']
        await pg.keyboard.press('Enter');await pg.wait_for_timeout(300)
        s=await ev(STATE);t=await ev("()=>({t:document.getElementById('toast').textContent,m:__DH.mode})")
        check('Enter builds: back in the game, every Storage turret placed (Storage empty)',t['m']=='play' and s['n']==40 and s['bag']==0,dict(s,mode=t['m']))
        check('turrets stand on valid cells (empty, no lava, solid ground under), none sharing a cell, none in the Core',s['valid'] and s['uniq'] and not s['inCore'],s)
        check('no turret on the Core area, a house, a farm plot or the portal',not s['bad'],s['bad'])
        used=150-s['b']
        check('Blocks used = the amount shown in the preview = blocks added (Bricks and Doors), never more than owned',used==asked and s['br']-s0['br']==used and s['b']>=0,{'used':used,'asked':asked,'added':s['br']-s0['br']})
        check('the toast sums it up',t['t'].startswith('Placed: 40 turrets') and ('Walls: %d blocks'%used) in t['t'],t['t'])

        # ---- the shape: a stepped keep on each side of the Core (peak 8+ blocks, outer step 4+), turrets on it, traps outside
        SHAPE="""()=>{const D=__DH,W=D.W,cc=Math.floor((D.core.x+D.core.w/2)/20),nat=x=>{for(let y=0;y<D.H;y++){const t=D.tiles[y*W+x];if(t&&!D.isBuilt(t))return y}return D.H},
          col=x=>{let n=0;for(let y=0;y<D.H;y++)if(D.isBuilt(D.tiles[y*W+x])&&y<nat(x))n++;return n},side=s=>{const h=[];for(let k=2;k<=24;k++)h.push(col(cc+s*k));return h};
          const L=side(-1),R=side(1),on=t=>D.isBuilt(D.tiles[(t.ty+1)*W+t.tx]),hi=t=>{let y=t.ty+1,n=0;while(y<D.H&&D.isBuilt(D.tiles[y*W+t.tx])){n++;y++}return n};
          const dmgT=D.turrets.filter(t=>!D.TDEF[t.type].trap);
          return{L,R,peakL:Math.max(...L),peakR:Math.max(...R),onB:dmgT.filter(on).length,dmgN:dmgT.length,trapsOnB:D.turrets.filter(t=>D.TDEF[t.type].trap&&hi(t)>=2).length,
            mortHi:D.turrets.filter(t=>t.type==='mortar'&&hi(t)>=8).length,sides:[D.turrets.filter(t=>t.tx<cc).length,D.turrets.filter(t=>t.tx>=cc).length],
            doorsLow:(()=>{let n=0;for(let x=cc-24;x<=cc+24;x++)for(let y=0;y<D.H;y++)if(D.tiles[y*W+x]===18&&y>=nat(x)-2)n++;return n})(),
            brickBad:(()=>{let n=0;for(let i=0;i<D.tiles.length;i++)if(D.isBuilt(D.tiles[i])&&window.__bad[i])n++;return n})()}}"""
        r=await ev(SHAPE)
        check('a stepped keep stands on both sides of the Core (columns up to 8+ blocks high)',r['peakL']>=8 and r['peakR']>=8,r)
        check('many damage turrets stand on the fortress (on built blocks; the rest go where they reach the ground), traps on the ground (never on a wall), Mortars on the keep tops, both sides used',r['onB']>=0.3*r['dmgN'] and r['trapsOnB']==0 and r['mortHi']>=2 and min(r['sides'])>=15,r)
        check('Doors in the lowest rows of the keeps (the player walks out), no block on the Core area, houses, plots or portal',r['doorsLow']>0 and r['brickBad']==0,r)

        # ---- the Core is still reachable through the flow field (bricks can be dug), a night works
        r=await ev("""()=>{const D=__DH,W=D.W;D.buildFF();const F=D.FF,ed=[2,W-3].map(x=>F[(D.topSolid(x)-1)*W+x]);let inf=0;for(let x=1;x<W-1;x++){const y=D.topSolid(x)-1;if(y>0&&!(F[y*W+x]<1e8))inf++}return{ed,inf}}""")
        check('the flow field reaches the Core from both world edges and every surface cell (nothing sealed off)',all(v<1e8 for v in r['ed']) and r['inf']==0,r)
        # no villager moves in at this dawn (a new house clears its rectangle and would hand blocks/turrets back: tests/rebuild.py)
        await ev("()=>{const D=__DH;window.__vc={};for(const id in D.VIL){window.__vc[id]=D.VIL[id].cond;D.VIL[id].cond=()=>false}}")
        r=await ev("""()=>{const D=__DH;D.setModeRaw('play');D.core.maxHp=D.core.hp=1e9;D.startNight(false);const seen=new Set();let near=0,hit=0;
          for(let i=0;i<30*120&&D.S.phase==='night';i++){D.P.inv=1e9;D.tick(1);for(const e of D.enemies){if(!seen.has(e)){seen.add(e);e.hp=e.maxHp=1e5}
            if(Math.abs(e.x+e.w/2-D.core.x-D.core.w/2)<16*20||D.turrets.some(t=>Math.abs(t.x-e.x)<3*20&&Math.abs(t.y-e.y)<3*20))near++;if(e.hp<1e5)hit=1}if(near>30&&hit)break}
          return{seen:seen.size,near,hit}}""")
        check('a night with monsters runs: monsters come, reach the fortress and get shot',r['seen']>0 and r['near']>0 and r['hit'],r)
        await ev("()=>{const D=__DH;if(D.S.phase!=='day'){D.enemies.length=0;D.S.spawnQ=[];D.endNight&&D.endNight()}}")
        await ev("()=>{const D=__DH;D.setModeRaw('play');if(D.mode==='perk'||D.S.perkDue){try{D.pickPerk(0)}catch(e){}}D.setModeRaw('play')}")
        ph=await ev("()=>__DH.S.phase")
        check('back to day after the night',ph=='day',ph)
        await ev("()=>{const D=__DH;for(const id in window.__vc)D.VIL[id].cond=window.__vc[id]}")

        # ---- pressing it again adds nothing; Store All gives everything back
        r=await ev("()=>{const D=__DH;D.setModeRaw('play');const b=D.S.ore.b;const x=D.autoPlace();return{x,b:D.S.ore.b-b}}")
        check('Auto Place again on a finished fortress adds no blocks (built blocks count as already there)',r['x']['b']==0 and r['b']==0 and r['x']['t']==40,r)
        r=await ev("""()=>{const D=__DH;D.setModeRaw('play');const n=D.turrets.length,b0=D.S.ore.b,br="""+BUILT+""";D.rebuildAll();return{n,bag:D.S.bag.length,t:D.turrets.length,back:D.S.ore.b-b0,br,br2:"""+BUILT+"""}}""")
        check('Store All afterwards: every turret back in Storage, every block still standing back to Blocks',r['t']==0 and r['bag']==r['n'] and r['back']==r['br'] and r['br2']==0,r)

        # ---- few Blocks: never more than owned, the keep walls first; no Blocks: turrets only
        r=await ev("""()=>{const D=__DH;D.S.ore.b=6;const x=D.autoPlace();return{x,b:D.S.ore.b,bag:D.S.bag.length}}""")
        check('with 6 Blocks it uses at most 6 and never goes below zero',r['b']>=0 and r['x']['b']==6-r['b'] and r['x']['b']<=6 and r['bag']==0,r)
        r=await ev("""()=>{const D=__DH;D.rebuildAll();D.S.ore.b=0;const x=D.autoPlace();return{x,b:D.S.ore.b,br:"""+BUILT+"""}}""")
        check('with no Blocks it places turrets only',r['x']['t']>0 and r['x']['b']==0 and r['br']==0 and r['b']==0,r)
        r=await ev("""()=>{const D=__DH;const keep=D.turrets.splice(0);const x=D.autoPlace();D.turrets.push(...keep);return{x,t:document.getElementById('toast').textContent}}""")
        check('nothing to place (Storage empty, no Blocks, no turrets): a short message, nothing changes',r['x']['t']==0 and r['x']['b']==0 and r['t'].startswith('Nothing to place'),r)
        r=await ev("()=>{const D=__DH;D.openShop();const on=!!document.querySelector('#bagW [data-bag=\"auto\"]');const keep=D.turrets.splice(0);D.renderShop();const off=!document.querySelector('#bagW [data-bag=\"auto\"]');D.turrets.push(...keep);D.closeShop&&D.closeShop();return{on,off}}")
        check('the button shows while turrets stand (to move them) and hides with empty Storage, no Blocks and no turrets',r['on'] and r['off'],r)
        r=await ev("""()=>{const D=__DH;D.S.ore.b=300;const x=D.autoPlace();return{x,b:D.S.ore.b,n:D.turrets.length,bag:D.S.bag.length}}""")
        check('Blocks only (Storage empty, turrets standing): the fortress is built and the standing turrets move onto it',r['x']['b']==80 and r['x']['t']==40 and r['n']==40 and r['bag']==0 and r['b']==300-r['x']['b'],r)

        # ---- night, away, tutorial: nothing
        r=await ev("""()=>{const D=__DH;D.rebuildAll();const bag=D.S.bag.length,b=D.S.ore.b;D.startNight(false);const x=D.autoPlace();D.autoAsk();const m=D.mode;D.openShop();const bt=document.querySelector('#bagW [data-bag="auto"]');const o={x,m,bag:D.S.bag.length==bag,b:D.S.ore.b==b,t:D.turrets.length,dis:bt?bt.disabled:null};D.setModeRaw('play');D.enemies.length=0;D.S.spawnQ=[];return o}""")
        check('at night: nothing happens (no preview) and the button is disabled',r['x'] is None and r['m']!='apv' and r['bag'] and r['b'] and r['t']==0 and r['dis'] is True,r)
        n=await ev(SETUP,[778,'m',10,50])
        r=await ev("""()=>{const D=__DH;D.S.day=12;D.tick(75);D.villageDawn();const ok=D.owTravel(0);D.setModeRaw('play');const x=D.autoPlace();D.autoAsk();const o={ok,away:!!D.AWAY,x,m:D.mode,bag:D.S.bag.length,b:D.S.ore.b};D.owHome();return o}""")
        check('away in another world: nothing happens',r['x'] is None and r['m']!='apv' and r['bag']==10 and r['b']==50,r)
        r=await ev("""()=>{const D=__DH;D.setModeRaw('play');const tut=D.S.tut;D.S.tut=0;const x=D.autoPlace();D.S.tut=tut;return{x,bag:D.S.bag.length}}""")
        check('in the tutorial: nothing happens',r['x'] is None and r['bag']==10,r)

        # ---- a player down a shaft is never walled in: one shaft 2 tiles beside the Core (the yard), one where a keep goes; a room at
        # the bottom with the player in it. Afterwards the player still has an open way up to the surface and the shaft stays open.
        SHAFT="""(off)=>{const D=__DH,W=D.W,x=off>0?Math.floor((D.core.x+D.core.w)/20)+off:Math.floor(D.core.x/20)+off-1;const g=D.topSolid(x);
          for(let y=g;y<g+14;y++)for(const xx of [x,x+1]){D.tiles[y*W+xx]=0;D.markDirty(xx,y)}
          for(let xx=x;xx<x+6;xx++)for(const y of [g+12,g+13]){D.tiles[y*W+xx]=0;D.markDirty(xx,y)}
          D.P.x=(x+3)*20;D.P.y=(g+14)*20-D.P.h-1;D.P.vy=0;D.buildFF();const r=D.autoPlace();
          const sx=Math.floor((D.P.x+D.P.w/2)/20),sy=Math.floor((D.P.y+D.P.h/2)/20),seen=new Uint8Array(W*D.H),q=[[sx,sy]];seen[sy*W+sx]=1;let out=false,n=0;
          while(q.length&&n<20000){const [a,b]=q.pop();n++;if(b<D.surf[a]){out=true;break}for(const [dx,dy] of [[1,0],[-1,0],[0,1],[0,-1]]){const c=a+dx,d=b+dy;if(c<0||c>=W||d<0||d>=D.H)continue;const i=d*W+c;if(seen[i]||D.tiles[i])continue;seen[i]=1;q.push([c,d])}}
          let shut=0;for(let y=g;y<g+12;y++)for(const xx of [x,x+1])if(D.tiles[y*W+xx])shut++;return{b:r&&r.b,t:r&&r.t,x,up:out,shut}}"""
        for off in (2,-10):
            await ev(SETUP,[777,'m',20,273])
            r=await ev(SHAFT,off)
            check('player at the bottom of a shaft (%s): still an open way up to the surface, no block put in the shaft'%('beside the Core' if off>0 else 'where the left keep goes'),r['up'] and r['shut']==0 and r['b']>40,r)

        # ---- every Bolt, Tesla, Flame and Frost can hit open ground (in range; in a clear line except the Frost pulse). With 40 Blocks
        # the keep stands without its curtain, and Frost Pylons used to go on 6-10 high columns from where no walking monster was in range
        REACH="""()=>{const D=__DH,W=D.W,nat=x=>{for(let y=0;y<D.H;y++){const t=D.tiles[y*W+x];if(t&&!D.isBuilt(t))return y}return D.H};const bad=[];
          for(const t of D.turrets){const st=D.TDEF[t.type];if(st.trap||t.type==='mortar')continue;const R=st.range*20,ox=t.x+10,oy=t.y+(t.type==='flame'?8:3);let ok=false;
           for(let x=t.tx-Math.ceil(st.range);x<=t.tx+Math.ceil(st.range)&&!ok;x++){if(x<1||x>=W-1||x===t.tx)continue;const g=D.topSolid(x);if(g!==nat(x))continue;const ex=x*20+10,ey=g*20-10;
            if(Math.hypot(ex-ox,ey-oy)<=R&&(t.type==='frost'||D.los(ox,oy,ex,ey)))ok=true}
           if(!ok)bad.push(t.type+'@'+t.tx+','+t.ty)}return{n:D.turrets.length,bad}}"""
        for seed,sz,n,bl in ((303,'l',50,40),(13,'l',50,40),(777,'m',40,273),(101,'s',30,273)):
            await ev(SETUP,[seed,sz,n,bl]);x=await ev("()=>__DH.autoPlace()")
            r=await ev(REACH)
            check('seed %d %s, %d Blocks: every Bolt, Tesla, Flame and Frost can reach open ground'%(seed,sz,bl),r['n']==n and not r['bad'],dict(r,b=x['b']))

        # ---- speed: Large world, 60 turrets, 400 Blocks
        n=await ev(SETUP,[779,'l',60,400])
        await ev(BAD)
        r=await ev("()=>{const D=__DH;D.buildFF();const t0=performance.now();const p=D.apMake(D.S.ore.b,false);const t1=performance.now();const x=D.autoPlace(p);return{x,plan:Math.round(t1-t0),all:Math.round(performance.now()-t0)}}")
        s=await ev(STATE)
        check('Large world, 60 turrets: all placed on valid, separate, allowed cells',s['n']==60 and s['bag']==0 and s['valid'] and s['uniq'] and not s['bad'],s)
        check('Large world, 60 turrets, 400 Blocks: plan and build within 300 ms',r['all']<300,r)

        # ---- an old world full of 1-wide shafts and small pits. No damage turret at the bottom of a shaft (boxed in: no 3 open
        # tiles sideways on its row or the two rows above, so it only sees straight up)
        DIG="""()=>{const D=__DH,W=D.W,bad=window.__bad,cc=Math.floor((D.core.x+D.core.w/2)/20);let n=0;const dig=(x,y)=>{const i=y*W+x;if(x<1||x>=W-1||bad[i]||!D.tiles[i])return;D.tiles[i]=0;D.markDirty(x,y);n++};
          for(let x=cc-45;x<=cc+45;x++){if(Math.abs(x-cc)<4)continue;const g=D.topSolid(x);if(x%4===0)for(let y=g;y<g+15;y++)dig(x,y);else if(x%9===2)for(let k=0;k<3;k++)for(let y=0;y<3;y++)dig(x+k,D.topSolid(x+k)+0*y)}
          D.buildFF();return n}"""
        BOX="""()=>{const D=__DH,W=D.W,op=(x,y)=>x>=0&&x<W&&y>=0&&!D.tiles[y*W+x],side=t=>{for(let dy=0;dy<3;dy++)for(const d of [-1,1]){let k=1;while(k<=3&&op(t.tx+d*k,t.ty-dy))k++;if(k>3)return true}return false};
          const dmg=D.turrets.filter(t=>!D.TDEF[t.type].trap);return{n:D.turrets.length,dmg:dmg.length,boxed:dmg.filter(t=>!side(t)).map(t=>[t.type,t.tx,t.ty])}}"""
        n=await ev(SETUP,[777,'m',40,150]);await ev(BAD)
        dug=await ev(DIG)
        x=await ev("()=>__DH.autoPlace()")
        r=await ev(BOX)
        check('dug world (%d tiles of shafts and pits): every turret placed, no damage turret boxed in at a shaft bottom'%dug,dug>100 and r['n']==40 and not r['boxed'],dict(r,b=x['b']))
        r=await ev(SHAPE)
        check('dug world: both keeps still stand (shafts under the walls are filled, the player\'s tunnels do not move the fortress away)',r['peakL']>=8 and r['peakR']>=8 and x['b']==80,dict(L=r['L'],R=r['R'],b=x['b']))
        r=await ev("""()=>{const D=__DH,W=D.W;D.buildFF();const F=D.FF;let inf=0;for(let x=1;x<W-1;x++){const y=D.topSolid(x)-1;if(y>0&&!(F[y*W+x]<1e8))inf++}return inf}""")
        check('dug world: the flow field still reaches the Core from every surface cell',r==0,r)

        # ---- Storage empty, turrets standing (ALFA: day 23, everything placed): the preview offers to move them all
        await ev(SETUP,[777,'m',40,0])
        await ev("()=>__DH.autoPlace()")
        before=await ev("()=>__DH.turrets.map(t=>t.type+t.lvl).sort().join()")
        await ev("()=>{const D=__DH;D.S.ore.b=273;D.openShop()}");await pg.wait_for_timeout(200)
        await pg.click('#bagW [data-bag="auto"]');await pg.wait_for_timeout(250)
        d=await ev(PV)
        check('empty Storage, turrets standing: the preview says the placed turrets move onto the fortress (levels stay)',d['mode']=='apv' and d['t'].startswith('Build a fortress: 40 turrets · ') and 'move onto the fortress' in d['s'] and d['spots']==40,d)
        await pg.click('#apvNo');await pg.wait_for_timeout(150)
        r=await ev("()=>({n:__DH.turrets.length,bag:__DH.S.bag.length,b:__DH.S.ore.b})")
        check('Cancel leaves the turrets where they are',r=={'n':40,'bag':0,'b':273},r)
        await pg.click('#bagW [data-bag="auto"]');await pg.wait_for_timeout(250)
        await pg.click('#apvYes');await pg.wait_for_timeout(250)
        r=await ev("()=>{const D=__DH,W=D.W;let onB=0;for(const t of D.turrets)if(D.isBuilt(D.tiles[(t.ty+1)*W+t.tx]))onB++;return{n:D.turrets.length,bag:D.S.bag.length,b:D.S.ore.b,onB,kinds:D.turrets.map(t=>t.type+t.lvl).sort().join(),toast:document.getElementById('toast').textContent}}")
        check('Build: all 40 turrets placed again (same kinds and levels), most on the fortress, Blocks used',r['n']==40 and r['bag']==0 and r['kinds']==before and r['onB']>=10 and r['b']==273-80 and r['toast'].startswith('Placed: 40 turrets'),dict(r,kinds=None))
        await ev("()=>{__DH.closeShop&&__DH.closeShop();__DH.setModeRaw('play')}")

        # ---- German: the Storage button and the preview bar fit (phone landscape for the bar)
        await ev("()=>{const D=__DH;D.rebuildAll();D.setLang('de');D.openShop()}");await pg.wait_for_timeout(250)
        r=await ev("""()=>{const h=document.querySelector('#bagW .bagh'),bt=h.querySelector('[data-bag="auto"]');const hr=h.getBoundingClientRect(),br=bt.getBoundingClientRect();return{txt:bt.innerText,fit:br.right<=hr.right+1&&br.left>=hr.left-1,sw:bt.scrollWidth<=bt.clientWidth+1}}""")
        check('German: the button reads "Automatisch aufstellen" and fits the Storage panel',r['txt']=='Automatisch aufstellen' and r['fit'] and r['sw'],r)
        await pg.set_viewport_size({'width':844,'height':390});await pg.wait_for_timeout(200)
        await ev("()=>__DH.autoAsk()");await pg.wait_for_timeout(250)
        r=await ev("""()=>{const c=document.querySelector('#apv .apvc'),r=c.getBoundingClientRect(),bs=[...c.querySelectorAll('button')].map(b=>b.scrollWidth<=b.clientWidth+1&&b.getBoundingClientRect().right<=innerWidth);return{mode:__DH.mode,t:document.getElementById('apvT').textContent,y:document.getElementById('apvYes').textContent,in:r.left>=0&&r.right<=innerWidth&&r.bottom<=innerHeight&&r.top>=0,bs,h:Math.round(r.height)}}""")
        check('German preview bar on a phone (844x390): "Festung bauen", "Bauen", inside the screen, buttons not cut',r['mode']=='apv' and r['t'].startswith('Festung bauen') and r['y']=='Bauen' and r['in'] and all(r['bs']) and r['h']<200,r)
        await ev("()=>{const D=__DH;D.apvClose(false);D.setLang('en');D.setModeRaw('menu')}")
        await pg.set_viewport_size({'width':1280,'height':760})

        # ---- does it defend better? ALFA's boss night (day 23 Cozy, Frost Warden, 273 Blocks) on 4 worlds of every size, 2 seeded
        # nights each: the same turrets on the scored placement spots with no blocks, the fortress with 40 Blocks and with 273. Level 1
        # turrets so the night is hard. One night differs a lot from the next (sometimes the defense breaks), so nights are summed
        # over several worlds; a single world says little.
        res={'spots':[],'f40':[],'fort':[]}
        for seed,sz,n in ((777,'m',40),(12,'m',40),(13,'l',50),(16,'s',30)):
            for rs in (1,2):
                for k,bl in (('spots',0),('f40',40),('fort',273)):
                    await ev(SETUP23,[seed,sz,n,bl])
                    x=await ev("()=>__DH.autoPlace()")
                    m=await ev(NIGHT,[rs,300])
                    m['blocks']=x['b'];res[k].append(m)
                    print('     night %s %d%s run %d: %s'%(k,seed,sz,rs,m))
        S_=lambda k,f:sum(m[f] for m in res[k])
        check('boss night: the fortress takes far less Core damage (under 60%) than the same turrets on the spots without blocks',S_('fort','dmg')<0.6*S_('spots','dmg'),{'spots':S_('spots','dmg'),'f40':S_('f40','dmg'),'fort':S_('fort','dmg')})
        check('boss night: with only 40 Blocks it still does better than with none',S_('f40','dmg')<S_('spots','dmg'),{'spots':S_('spots','dmg'),'f40':S_('f40','dmg')})
        check('boss night: the fortress kills more of the night (fewer monsters left after 5 minutes) and loses fewer turrets',S_('fort','left')<S_('spots','left') and S_('fort','lost')<=S_('spots','lost'),{'left':[S_('spots','left'),S_('fort','left')],'lost':[S_('spots','lost'),S_('fort','lost')]})
        check('boss night: the fortress is built in full (80 blocks, the most it uses)',all(m['blocks']==80 for m in res['fort']),[m['blocks'] for m in res['fort']])

        check('no page errors',not errs,errs[:5])
        await b.close()
        if fails: print('FAILED:',fails);sys.exit(1)
        print('NO ERRORS')
asyncio.run(main())
