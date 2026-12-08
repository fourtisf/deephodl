import os,sys,pathlib,json
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# v1.8.2 Auto Place (ALFA: "naro senjata2 kita otomatis d setin sama blok2 yang kita punya biar pertahanan lebih kuat"):
# one action in the Storage panel places every turret from Storage (free, like Place) at the scored placement spots and uses the
# player's Blocks (one each, never more than owned) for Core walls and towers (a brick under a turret plus a parapet on the
# monster side). Day, home, not the tutorial; ask() first (Cancel default). Never on the Core, houses, plots, decorations, the
# portal or lava. Monsters still reach the Core (bricks can be dug, the flow field stays complete). Store All undoes it.
LANGS=['en','id','es','zh','pt','ru','de','ja']
NEW=['ap_btn','ap_yes','ap_tip','ap_ask_tb','ap_ask_t','ap_ask_b','ap_ask_s','ap_ask_u','ap_re_tb','ap_re_t','ap_re_s','ap_done_t','ap_done_b','ap_left','ap_none','ap_full']
MIX="['bolt','flame','tesla','frost','mortar','spike','mine','bolt','tesla','bolt']"
SETUP="""(a)=>{const [seed,sz,n,b]=a,D=__DH;D.META.sel.mode='cozy';D.start(seed,sz);D.S.tip=null;D.TQ.length=0;Object.assign(D.S.ore,{c:5000,i:5000,x:500,b});D.P.inv=1e9;
  for(const id of ['mira','brann'])D.arrive(id);D.addPlot();D.addPlot();Object.assign(D.S.deco,{fire:1,lamp:1,garden:1,well:1,statue:1});D.portalOpen(true);D.tick(10);D.setModeRaw('play');
  const M=%s;D.S.bag=[];for(let i=0;i<n;i++){const t=M[i%%M.length];D.S.bag.push({type:t,lvl:1+(i%%3),spent:Object.assign({},D.TDEF[t].base)})}return D.S.bag.length}""" % MIX
# cells that must stay free: Core box +1, house rooms, plot columns above the ground, the portal +1 (each with the air above)
BAD="""()=>{const D=__DH,W=D.W,bad=new Uint8Array(W*D.H),mk=(x0,y0,x1,y1)=>{for(let x=Math.max(0,x0);x<=Math.min(W-1,x1);x++){for(let y=Math.max(0,y0);y<=y1;y++)bad[y*W+x]=1;for(let y=y0-1;y>=0&&!D.tiles[y*W+x];y--)bad[y*W+x]=1}},
  bx=(r,m)=>mk(Math.floor(r.x/20)-m,Math.floor(r.y/20)-m,Math.floor((r.x+r.w-1)/20)+m,Math.floor((r.y+r.h-1)/20)+m);
  bx(D.core,1);for(const id in D.S.vil){const v=D.S.vil[id];mk(v.col-3,v.gy-7,v.col+3,v.gy-1)}const pb=D.ptBox();if(pb)bx(pb,1);
  for(let i=0;i<D.S.farm.length;i++){const c=Math.floor(D.plotX(i)/20),g=D.topSolid(c);mk(c,g-2,c,g-1)}window.__bad=bad;return 1}"""
STATE="""()=>{const D=__DH,W=D.W;let br=0;for(let i=0;i<D.tiles.length;i++)if(D.tiles[i]===8)br++;
  const cells=D.turrets.map(t=>t.ty*W+t.tx),bad=window.__bad;
  return{n:D.turrets.length,bag:D.S.bag.length,b:D.S.ore.b,br,uniq:new Set(cells).size===cells.length,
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
        r=await ev("(a)=>{const [K,LG]=a,L=__DH.L,miss=[];for(const lg of LG)for(const k of K)if(!L[lg]||!L[lg][k])miss.push(lg+':'+k);return{miss,id:L.id.ap_btn,en:L.en.ap_btn}}",[NEW,LANGS])
        check('Auto Place texts exist in all 8 languages (English "Auto Place", Indonesian "Pasang Otomatis")',not r['miss'] and r['en']=='Auto Place' and r['id']=='Pasang Otomatis',r)

        n=await ev(SETUP,[777,'m',40,150])
        await ev(BAD)
        s0=await ev(STATE)
        check('setup: 40 turrets in Storage, 150 Blocks, nothing placed',n==40 and s0['n']==0 and s0['b']==150,s0)

        # ---- the Storage panel button, pad key, ask() with Cancel focused
        r=await ev("""()=>{const D=__DH;D.openShop();const bt=document.querySelector('#bagW [data-bag="auto"]');return{bt:!!bt,dis:bt&&bt.disabled,txt:bt&&bt.innerText,padk:D.PADK.includes('data-bag'),all:!!document.querySelector('#bagW [data-bag="all"]'),fill:!!document.querySelector('#bagW [data-bag="fill"]')}}""")
        check('the Storage panel has an Auto Place button next to Store All and Restore Ground (data-bag key for the pad)',r['bt'] and not r['dis'] and r['txt']=='Auto Place' and r['padk'] and r['all'] and r['fill'],r)
        await pg.click('#bagW [data-bag="auto"]');await pg.wait_for_timeout(200)
        d=await ev("()=>({mode:__DH.mode,t:document.getElementById('askT').textContent,s:document.getElementById('askS').textContent,y:document.getElementById('askYes').textContent,act:document.activeElement&&document.activeElement.id})")
        check('a confirm dialog asks "Place 40 turrets and use up to N blocks for walls?" with Cancel focused',d['mode']=='ask' and d['t'].startswith('Place 40 turrets and use up to ') and d['t'].endswith(' blocks for walls?') and d['y']=='Auto Place' and d['act']=='askNo' and 'Store All' in d['s'],d)
        await pg.click('#askNo');await pg.wait_for_timeout(200)
        s1=await ev(STATE)
        check('Cancel changes nothing',s1['n']==0 and s1['bag']==40 and s1['b']==150,s1)
        await pg.click('#bagW [data-bag="auto"]');await pg.wait_for_timeout(200)
        await pg.click('#askYes');await pg.wait_for_timeout(250)
        s=await ev(STATE);t=await ev("()=>document.getElementById('toast').textContent")
        check('every Storage turret is placed (Storage empty)',s['n']==40 and s['bag']==0,s)
        check('turrets stand on valid cells (empty, no lava, solid ground under), none sharing a cell, none in the Core',s['valid'] and s['uniq'] and not s['inCore'],s)
        check('no turret on the Core area, a house, a farm plot or the portal',not s['bad'],s['bad'])
        used=150-s['b']
        check('Blocks used = Brick tiles added, never more than owned, some walls built',used>0 and used<=150 and s['br']-s0['br']==used,{'used':used,'br':s['br']-s0['br']})
        check('the toast sums it up',t.startswith('Placed: 40 turrets') and ('Walls: %d blocks'%used) in t,t)
        r=await ev("""()=>{const D=__DH,W=D.W,cc=Math.floor((D.core.x+D.core.w/2)/20),bad=window.__bad;let onB=0,bi=0;for(const t of D.turrets)if(D.tiles[(t.ty+1)*W+t.tx]===8)onB++;
          for(let i=0;i<D.tiles.length;i++)if(D.tiles[i]===8&&bad[i])bi++;const wc=D.apWallCols(),r1=D.apCoreRow();
          return{onB,bi,walls:wc.map(x=>[r1,r1-1].map(y=>D.tiles[y*W+x]===8?1:0).join('')),trapsUp:D.turrets.filter(t=>D.TDEF[t.type].trap&&D.tiles[(t.ty+1)*W+t.tx]===8).length}}""")
        check('towers: turrets stand on bricks, traps never do; Core walls on both sides; no brick on the Core area, houses, plots or portal',r['onB']>=8 and r['trapsUp']==0 and r['walls']==['11','11'] and r['bi']==0,r)

        # ---- the Core is still reachable through the flow field (bricks can be dug), a night works
        r=await ev("""()=>{const D=__DH,W=D.W;D.buildFF();const F=D.FF,ed=[2,W-3].map(x=>F[(D.topSolid(x)-1)*W+x]);let inf=0;for(let x=1;x<W-1;x++){const y=D.topSolid(x)-1;if(y>0&&!(F[y*W+x]<1e8))inf++}return{ed,inf}}""")
        check('the flow field reaches the Core from both world edges and every surface cell (nothing sealed off)',all(v<1e8 for v in r['ed']) and r['inf']==0,r)
        # tough monsters (health 1e5) so they live long enough to meet the defense: they reach turrets or the Core area
        r=await ev("""()=>{const D=__DH;D.setModeRaw('play');D.core.maxHp=D.core.hp=1e9;D.startNight(false);const seen=new Set();let near=0,hit=0;
          for(let i=0;i<30*120&&D.S.phase==='night';i++){D.P.inv=1e9;D.tick(1);for(const e of D.enemies){if(!seen.has(e)){seen.add(e);e.hp=e.maxHp=1e5}
            if(Math.abs(e.x+e.w/2-D.core.x-D.core.w/2)<10*20||D.turrets.some(t=>Math.abs(t.x-e.x)<3*20&&Math.abs(t.y-e.y)<3*20))near++;if(e.hp<1e5)hit=1}if(near>30&&hit)break}
          return{seen:seen.size,near,hit,core:D.core.hp<1e9}}""")
        check('a night with monsters runs: monsters come, reach the turrets or the Core area and get shot',r['seen']>0 and r['near']>0 and r['hit'],r)
        await ev("()=>{const D=__DH;if(D.S.phase!=='day'){D.enemies.length=0;D.S.spawnQ=[];D.endNight&&D.endNight()}}")
        await ev("()=>{const D=__DH;D.setModeRaw('play');if(D.mode==='perk'||D.S.perkDue){try{D.pickPerk(0)}catch(e){}}D.setModeRaw('play')}")
        ph=await ev("()=>__DH.S.phase")
        check('back to day after the night',ph=='day',ph)

        # ---- Store All gives everything back
        r=await ev("""()=>{const D=__DH;D.setModeRaw('play');const n=D.turrets.length,b0=D.S.ore.b;let br=0;for(let i=0;i<D.tiles.length;i++)if(D.tiles[i]===8)br++;D.rebuildAll();let br2=0;for(let i=0;i<D.tiles.length;i++)if(D.tiles[i]===8)br2++;return{n,bag:D.S.bag.length,t:D.turrets.length,b:D.S.ore.b,back:D.S.ore.b-b0,br,br2}}""")
        check('Store All afterwards: every turret back in Storage, every brick back to Blocks',r['t']==0 and r['bag']==r['n'] and r['back']==r['br'] and r['br2']==0,r)

        # ---- few Blocks: never more than owned; no Blocks: turrets only
        r=await ev("""()=>{const D=__DH;D.S.ore.b=3;const x=D.autoPlace();return{x,b:D.S.ore.b,bag:D.S.bag.length}}""")
        check('with 3 Blocks it uses at most 3 and never goes below zero',r['b']>=0 and r['x']['b']==3-r['b'] and r['x']['b']<=3 and r['bag']==0,r)
        r=await ev("""()=>{const D=__DH;D.rebuildAll();D.S.ore.b=0;const x=D.autoPlace();let br=0;for(let i=0;i<D.tiles.length;i++)if(D.tiles[i]===8)br++;return{x,b:D.S.ore.b,br}}""")
        check('with no Blocks it places turrets only',r['x']['t']>0 and r['x']['b']==0 and r['br']==0 and r['b']==0,r)
        r=await ev("""()=>{const D=__DH;const x=D.autoPlace();return{x,t:document.getElementById('toast').textContent}}""")
        check('nothing to place: a short message, nothing changes',r['x']['t']==0 and r['x']['b']==0 and r['t'].startswith('Nothing to place'),r)
        r=await ev("()=>{const D=__DH;D.openShop();const on=!!document.querySelector('#bagW [data-bag=\"auto\"]');const keep=D.turrets.splice(0);D.renderShop();const off=!document.querySelector('#bagW [data-bag=\"auto\"]');D.turrets.push(...keep);D.closeShop&&D.closeShop();return{on,off}}")
        check('the button shows while turrets stand (to move them) and hides with empty Storage, no Blocks and no turrets',r['on'] and r['off'],r)

        # ---- blocks only: towers under the placed turrets (Storage empty)
        r=await ev("""()=>{const D=__DH;D.S.ore.b=40;const ys=D.turrets.map(t=>t.ty);const x=D.autoPlace();let up=0;D.turrets.forEach((t,i)=>{if(t.ty===ys[i]-1)up++});return{x,up,b:D.S.ore.b}}""")
        check('Blocks only (Storage empty): towers under the placed turrets, Blocks reduced by the same count',r['x']['b']>0 and r['up']>0 and r['b']==40-r['x']['b'],r)
        r=await ev("()=>{const D=__DH;const x=D.autoPlace();return x}")
        check('pressing it again with nothing left to build does nothing more',r['t']==0 and r['b']==0,r)

        # ---- night, away, tutorial: nothing
        r=await ev("""()=>{const D=__DH;D.rebuildAll();const bag=D.S.bag.length,b=D.S.ore.b;D.startNight(false);const x=D.autoPlace();D.openShop();const bt=document.querySelector('#bagW [data-bag="auto"]');const o={x,bag:D.S.bag.length==bag,b:D.S.ore.b==b,t:D.turrets.length,dis:bt?bt.disabled:null};D.setModeRaw('play');D.enemies.length=0;D.S.spawnQ=[];return o}""")
        check('at night: nothing happens and the button is disabled',r['x'] is None and r['bag'] and r['b'] and r['t']==0 and r['dis'] is True,r)
        n=await ev(SETUP,[778,'m',10,50])
        r=await ev("""()=>{const D=__DH;D.S.day=12;D.tick(75);D.villageDawn();const ok=D.owTravel(0);D.setModeRaw('play');const x=D.autoPlace();const o={ok,away:!!D.AWAY,x,bag:D.S.bag.length,b:D.S.ore.b};D.owHome();return o}""")
        check('away in another world: nothing happens',r['x'] is None and r['bag']==10 and r['b']==50,r)
        r=await ev("""()=>{const D=__DH;D.setModeRaw('play');const tut=D.S.tut;D.S.tut=0;const x=D.autoPlace();D.S.tut=tut;return{x,bag:D.S.bag.length}}""")
        check('in the tutorial: nothing happens',r['x'] is None and r['bag']==10,r)

        # ---- speed: Large world, 60 turrets
        n=await ev(SETUP,[779,'l',60,200])
        await ev(BAD)
        r=await ev("()=>{const D=__DH;D.buildFF();const x=D.autoPlace();return x}")
        s=await ev(STATE)
        check('Large world, 60 turrets: all placed on valid, separate, allowed cells',s['n']==60 and s['bag']==0 and s['valid'] and s['uniq'] and not s['bad'],s)
        check('Large world, 60 turrets: done within 200 ms',r['ms']<200,round(r['ms'],1))

        # ---- ALFA's case: an old world full of 1-wide shafts and small pits. No damage turret at the bottom of a shaft
        # (boxed in: no 3 open tiles sideways on its row or the two rows above, so it only sees straight up)
        DIG="""()=>{const D=__DH,W=D.W,bad=window.__bad,cc=Math.floor((D.core.x+D.core.w/2)/20);let n=0;const dig=(x,y)=>{const i=y*W+x;if(x<1||x>=W-1||bad[i]||!D.tiles[i])return;D.tiles[i]=0;D.markDirty(x,y);n++};
          for(let x=cc-45;x<=cc+45;x++){if(Math.abs(x-cc)<4)continue;const g=D.topSolid(x);if(x%4===0)for(let y=g;y<g+15;y++)dig(x,y);else if(x%9===2)for(let k=0;k<3;k++)for(let y=0;y<3;y++)dig(x+k,D.topSolid(x+k)+0*y)}
          D.buildFF();return n}"""
        BOX="""()=>{const D=__DH,W=D.W,op=(x,y)=>x>=0&&x<W&&y>=0&&!D.tiles[y*W+x],side=t=>{for(let dy=0;dy<3;dy++)for(const d of [-1,1]){let k=1;while(k<=3&&op(t.tx+d*k,t.ty-dy))k++;if(k>3)return true}return false};
          const dmg=D.turrets.filter(t=>!D.TDEF[t.type].trap);return{n:D.turrets.length,dmg:dmg.length,boxed:dmg.filter(t=>!side(t)).map(t=>[t.type,t.tx,t.ty,t.ty-D.surf[t.tx]]),deep:dmg.filter(t=>t.ty-D.surf[t.tx]>3).length}}"""
        n=await ev(SETUP,[777,'m',40,150]);await ev(BAD)
        dug=await ev(DIG)
        await ev("()=>__DH.autoPlace()")
        r=await ev(BOX)
        check('dug world (%d tiles of shafts and pits): every turret placed, no damage turret boxed in at a shaft bottom'%dug,dug>100 and r['n']==40 and not r['boxed'],r)

        # ---- few Blocks: towers are built from the Core outward, so a tower brick never stands beside a turret left on the
        # ground on its monster side (it would block that turret's line along its row)
        SHADOW="""()=>{const D=__DH,W=D.W,cc=Math.floor((D.core.x+D.core.w/2)/20),out=[];let up=0;
          for(const t of D.turrets){if(D.TDEF[t.type].trap)continue;if(D.tiles[(t.ty+1)*W+t.tx]===8){up++;continue}const s=t.tx<cc?-1:1;if(D.tiles[t.ty*W+t.tx+s]===8)out.push([t.type,t.tx,t.ty])}return{up,out}}"""
        for nb in (9,12,15,20):
            await ev(SETUP,[777,'m',40,nb])
            x=await ev("()=>__DH.autoPlace()")
            r=await ev(SHADOW)
            check('%d Blocks: some towers, no brick beside a ground turret on its monster side'%nb,x['b']<=nb and r['up']>0 and not r['out'],dict(r,used=x['b']))

        # ---- Storage empty, turrets standing (ALFA: day 23, everything placed): the dialog offers to move them all
        await ev(SETUP,[777,'m',40,0])
        await ev("()=>__DH.autoPlace()")
        before=await ev("()=>__DH.turrets.map(t=>t.type+t.lvl).sort().join()")
        await ev("()=>{const D=__DH;D.S.ore.b=60;D.openShop()}");await pg.wait_for_timeout(200)
        await pg.click('#bagW [data-bag="auto"]');await pg.wait_for_timeout(200)
        d=await ev("()=>({mode:__DH.mode,t:document.getElementById('askT').textContent,s:document.getElementById('askS').textContent,y:document.getElementById('askYes').textContent,act:document.activeElement&&document.activeElement.id})")
        check('empty Storage, turrets standing: the dialog asks "Move 40 turrets to the best spots and use up to N blocks for walls?" (Cancel focused)',d['mode']=='ask' and d['t'].startswith('Move 40 turrets to the best spots and use up to ') and d['act']=='askNo' and 'already placed' in d['s'] and 'blocks still standing' in d['s'],d)
        await pg.click('#askNo');await pg.wait_for_timeout(150)
        r=await ev("()=>({n:__DH.turrets.length,bag:__DH.S.bag.length,b:__DH.S.ore.b})")
        check('Cancel leaves the turrets where they are',r=={'n':40,'bag':0,'b':60},r)
        await pg.click('#bagW [data-bag="auto"]');await pg.wait_for_timeout(200)
        await pg.click('#askYes');await pg.wait_for_timeout(250)
        r=await ev("()=>{const D=__DH,W=D.W;let onB=0;for(const t of D.turrets)if(D.tiles[(t.ty+1)*W+t.tx]===8)onB++;return{n:D.turrets.length,bag:D.S.bag.length,b:D.S.ore.b,onB,kinds:D.turrets.map(t=>t.type+t.lvl).sort().join(),toast:document.getElementById('toast').textContent}}")
        check('Yes: all 40 turrets placed again (same kinds and levels), raised on towers with the Blocks',r['n']==40 and r['bag']==0 and r['kinds']==before and r['onB']>0 and r['b']<60 and r['toast'].startswith('Placed: 40 turrets'),dict(r,kinds=None))
        await ev("()=>{__DH.closeShop&&__DH.closeShop();__DH.setModeRaw('play')}")

        # ---- German Storage panel fits (no overflow of the button row)
        await ev("()=>{const D=__DH;D.rebuildAll();D.setLang('de');D.openShop()}");await pg.wait_for_timeout(250)
        r=await ev("""()=>{const h=document.querySelector('#bagW .bagh'),bt=h.querySelector('[data-bag="auto"]');const hr=h.getBoundingClientRect(),br=bt.getBoundingClientRect();return{txt:bt.innerText,fit:br.right<=hr.right+1&&br.left>=hr.left-1,sw:bt.scrollWidth<=bt.clientWidth+1}}""")
        check('German: the button reads "Automatisch aufstellen" and fits the Storage panel',r['txt']=='Automatisch aufstellen' and r['fit'] and r['sw'],r)
        await ev("()=>{const D=__DH;D.setLang('en');D.setModeRaw('menu')}")

        check('no page errors',not errs,errs[:5])
        await b.close()
        if fails: print('FAILED:',fails);sys.exit(1)
        print('NO ERRORS')
asyncio.run(main())
