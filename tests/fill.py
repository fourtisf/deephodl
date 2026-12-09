import os,sys,pathlib,json
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# v1.8.2 Restore Ground / Pulihkan Tanah (was "Fill Holes"; ALFA: "saya sudah store all banyak tanah yang bolong ... buatkan
# fiturnya dan tidak free ... biaya murah aja", later "mengapa namanya masih holes" and "masih banyak yg bolong").
# After Store All the home world is full of dug ground. Restore Ground puts the natural ground back near the surface, for Copper:
# FILL.per (4) tiles per Copper, cost = ceil(tiles / 4); area = rows from the original surface line down to FILL.depth (15) under
# it, whole home world; deeper tunnels stay. Ore never comes back (host rock instead). A column whose original cannot be read from
# the regenerated world (old worlds) is rebuilt from its saved surface, never skipped. Never filled: the Core box, turrets (and
# one being placed), village house rooms and the Rift Portal (each with the open air above it), chests, finds, Glowcaps, flying
# monsters. Farm plots, decorations and villagers stand on the new ground; players, drops and walking monsters in a filled cell
# are lifted onto it; torches on filled cells are taken away. By day, at home, not in the tutorial. Short of Copper: nearest the
# Core first. Paid and saved in the same step. After a confirmed Store All a second dialog offers it; the Shop's Storage panel has
# a button with the count and the price.
LANGS=['en','id','es','zh','pt','ru','de','ja']
NEW=['fl_btn','fl_yes','fl_n','fl_zero','fl_rate','fl_ask_t','fl_ask_s','fl_ask_p','fl_done','fl_left','fl_none','fl_poor']
ORE=[4,5,6,13,21]   # Copper, Iron, Crystal, Rift Ore, Spore Ore
# helpers in the page: dig a list of cells, read cells, the column of the Core, the top solid row of a column
H="""window.__F={cc:()=>{const D=__DH;return Math.floor((D.core.x+D.core.w/2)/20)},
 dig:(cells)=>{const D=__DH;for(const [x,y] of cells){const i=y*D.W+x;D.tiles[i]=0;D.markDirty(x,y)}},
 get:(cells)=>cells.map(([x,y])=>__DH.tiles[y*__DH.W+x]),
 top:(x)=>{const D=__DH;for(let y=0;y<D.H;y++)if(D.tiles[y*D.W+x])return y;return D.H-1},
 away:()=>{const D=__DH,c=__F.cc();D.P.x=(c-60)*20;D.P.y=(D.surf[c-60]-2)*20-4;D.P.vx=0;D.P.vy=0}};"""

# ALFA's screenshot (a day-23 Cozy world made by an old version): after Store All + Fill only 11 cells were filled; 1-2 wide shafts
# from the grass line down 20 tiles, pits and dug steps between the village houses, a big dug-out area around the Core stayed open.
# BUILD makes that world (all villagers, farm plots, every decoration, villagers walking, torches in shafts, the player standing
# in a shaft); OLD saves it and loads it back as a world whose regenerated original does not match (another seed in the save, like
# a world from an older generator) with one broken saved surface value.
BUILD="""()=>{const D=__DH,W=D.W,cc=__F.cc();for(const id in D.VIL)D.arrive(id);for(let i=0;i<3;i++)D.addPlot();
  Object.assign(D.S.deco,{fire:1,lamp:1,garden:1,well:1,statue:1,mill:1,farm:1});D.tick(40);D.setModeRaw('play');
  const orig=Array.from(D.tiles),s=Array.from(D.surf),dug=[];
  const dig=(x,y)=>{if(x<1||x>=W-1||y<1||y>=D.H-4)return;const i=y*W+x;if(D.tiles[i]&&!D.isBuilt(D.tiles[i])&&D.tiles[i]!==9){D.tiles[i]=0;D.markDirty(x,y);dug.push(i)}};
  let sh2=-1,sh1=-1;for(let x=cc-62,k=0;x<=cc+62;x+=4,k++){for(let d=0;d<20;d++)dig(x,s[x]+d);if(x<cc-40)sh1=x;if(k%2===0){for(let d=0;d<14;d++)dig(x+1,s[x+1]+d);if(sh2<0&&x>cc+15)sh2=x}}
  const vs=Object.values(D.S.vil).sort((a,b)=>a.col-b.col);for(let k=0;k+1<vs.length;k++){const a=vs[k].col+4,b=vs[k+1].col-4;for(let x=a;x<=b;x++)for(let d=0;d<2+((x-a)%4);d++)dig(x,s[x]+d)}
  for(let x=cc-10;x<=cc+10;x++)for(let d=2;d<9;d++)dig(x,s[x]+d);for(let x=cc-10;x<=cc-4;x++)for(let d=0;d<2;d++)dig(x,s[x]+d);
  const tor=[];for(const x of [cc-30,cc+18,cc+42]){const i=(s[x]+6)*W+x;if(!D.tiles[i]){D.torches.add(i);tor.push(i)}}
  window.__S={orig,s,dug,tor,cc,sh1,sh2,vil:vs.length};return{dug:dug.length,vil:vs.length,npcs:Object.keys(D.NPCS).filter(k=>D.NPCS[k]).length,tor:tor.length}}"""
OLD="""()=>{const D=__DH;D.save();const d=JSON.parse(localStorage.getItem('deephold_save'));d.WS=(d.WS^0x2468ace)|0;const bad=window.__S.cc+37;d.surf[bad]=null;
  localStorage.setItem('deephold_save',JSON.stringify(d));D.setModeRaw('menu');D.META.sel.mode='cozy';const ok=D.load('cz');D.setModeRaw('play');D.S.tip=null;D.TQ.length=0;D.S.ore.c=10000;D.FILLC=null;
  window.__S.bad=bad;return{ok,ws:D.WS===d.WS}}"""
# put the player at the bottom of a 2-wide shaft and an ore drop in another shaft
PLACE="""()=>{const D=__DH,S=window.__S,cc=S.cc,W=D.W;const x=S.sh2,y=S.s[x]+14;D.P.x=x*20+20-D.P.w/2;D.P.y=y*20-D.P.h-1;D.P.vx=D.P.vy=0;
  const xd=S.sh1;D.drops.push({x:xd*20+10,y:(S.s[xd]+8)*20+10,vx:0,vy:0,k:'c',t:0});return{px:x}}"""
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
        TOAST="()=>document.getElementById('toast').textContent"
        START="""([seed,sz])=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode='cozy';D.start(seed,sz);D.setModeRaw('play');D.S.tip=null;D.TQ.length=0;Object.assign(D.S.ore,{c:1000,i:500,x:50,b:40});"""+H+"""__F.away();return{W:D.W,H:D.H}}"""

        # ---- the table, strings
        r=await ev("""(keys)=>{const D=__DH;return{F:D.FILL,miss:keys.filter(k=>D.T(k)===k)}}""",NEW)
        check('FILL holds the numbers ALFA chose (4 holes per Copper, 15 rows) and every new string exists',r['F']=={'per':4,'depth':15} and not r['miss'],r)
        for lg in LANGS:
            m=await ev("""([lg,keys])=>{const D=__DH;D.setLang?D.setLang(lg):0;return keys.filter(k=>D.T(k)===k)}""",[lg,NEW])
            if m: check(f'{lg}: strings',False,m)
        await ev("()=>{__DH.setLang&&__DH.setLang('en')}")

        # ---- a fresh world has no holes, for every size (the original ground matches the generated world exactly)
        for sz in ['s','m','l']:
            await ev(START,[777,sz])
            r=await ev("""()=>{const D=__DH;D.FILLC=null;const t=performance.now();const o=D.fillOrig();const ms=performance.now()-t;let sk=0,bad=0;
              for(let x=0;x<D.W;x++){if(o.s0[x]<0){sk++;continue}if(o.s0[x]!==D.surf[x])bad++;for(let d=0;d<=15;d++){const i=(o.s0[x]+d)*D.W+x,a=D.tiles[i],f=o.ft[i];if((a===0)!==(f===0))bad++;else if(a&&![4,5,6,13,21].includes(a)&&a!==f)bad++;if([4,5,6,13,21].includes(f)||[12,14].includes(f))bad++}}
              const c1=D.fillOrig()===o;return{ms,sk,bad,holes:D.fillHoles().length,cached:c1}}""")
            check(f'{sz}: fresh world: original ground = the generated world (no ore, no Rift), no holes, computed once and cached',r['sk']==0 and r['bad']==0 and r['holes']==0 and r['cached'],r)

        # ---- dig holes near the surface (with ore cells), a deep tunnel, and cells at depth 15 and 16
        await ev(START,[777,'m'])
        r=await ev("""()=>{const D=__DH,cc=__F.cc(),W=D.W,hole=[],orig={};
          for(let x=cc+30;x<cc+38;x++)for(let d=0;d<5;d++){const y=D.surf[x]+d;if(D.tiles[y*W+x]){hole.push([x,y]);orig[x+','+y]=D.tiles[y*W+x]}}
          const ore=[];for(let x=cc+20;x<cc+90&&ore.length<3;x++)for(let d=1;d<=15;d++){const y=D.surf[x]+d,t=D.tiles[y*W+x];if([4,5,6].includes(t)&&!hole.some(h=>h[0]===x&&h[1]===y)){ore.push([x,y,t]);break}}
          for(const o of ore){hole.push([o[0],o[1]]);orig[o[0]+','+o[1]]=o[2]}
          const xd=cc+44,deep=[];for(let d=20;d<=24;d++)deep.push([xd,D.surf[xd]+d]);
          const x15=cc+48,c15=[x15,D.surf[x15]+15],c16=[x15,D.surf[x15]+16];const s15=D.tiles[c15[1]*W+c15[0]],s16=D.tiles[c16[1]*W+c16[0]];
          // a turret on the surface so Store All has something to store
          D.buy('t:bolt');const tx=cc-8,ty=__F.top(tx)-1;D.mouse.x=tx*20+10-D.cam.x;D.mouse.y=ty*20+10-D.cam.y;D.mouse.mt=0;D.tryPlace();
          __F.dig(hole);__F.dig(deep);__F.dig([c15,c16]);window.__T={hole,orig,ore,deep,c15,c16,s15,s16};
          return{n:hole.length,ore:ore.length,turrets:D.turrets.length,s15,s16}}""")
        check('dug: holes near the surface (ore cells among them), a deep tunnel, cells at depth 15 and 16; a turret placed',r['n']>=40 and r['ore']>=1 and r['turrets']==1 and r['s15'] and r['s16'],r)
        p0=await ev("()=>{const D=__DH,p=D.fillPlan();return{n:p.n,k:p.k,c:p.c,c0:D.S.ore.c}}")
        exp=await ev("()=>window.__T.hole.length+(window.__T.s15?1:0)")
        check('the plan counts exactly the dug cells near the surface (depth 15 counts, 16 and the deep tunnel do not)',p0['n']==exp and p0['k']==p0['n'] and p0['c']==-(-p0['n']//4),[p0,exp])
        # Shop: the Storage panel shows the button with the count and the price
        await ev("()=>{__DH.openShop()}");await pg.wait_for_timeout(300)
        sh=await ev("""()=>{const D=__DH,b=document.querySelector('#bagW [data-bag="fill"]');return b?{dis:b.disabled,txt:b.textContent,cost:(b.querySelector('.gem')||{}).className||'',want:D.PN('fl_n',D.fillPlan().n)}:null}""")
        check('the Shop Storage panel has a Restore Ground button with the tile count and the Copper price',sh and not sh['dis'] and sh['txt'].startswith('Restore Ground') and sh['want'] in sh['txt'] and str(p0['c']) in sh['txt'] and 'g-c' in sh['cost'],sh)
        await ev("()=>{__DH.closeShop?__DH.closeShop():0;__DH.setModeRaw('play')}")
        # Store All, confirm -> the second dialog offers the fill; Cancel is the default (soft style)
        # confirmed by keyboard (focus on Yes, Enter): the second dialog must start on Cancel, so a second Enter pays nothing
        await ev("()=>{__DH.setDev('kb');__DH.setModeRaw('play');__DH.rebuildAsk()}");await pg.wait_for_timeout(200)
        f0=await ev("()=>document.activeElement&&document.activeElement.id")
        check('a dialog opens with Cancel focused for the keyboard',f0=='askNo',f0)
        await ev("()=>document.getElementById('askYes').focus()");await pg.keyboard.press('Enter');await pg.wait_for_timeout(250)
        d=await ev("""()=>{const D=__DH;return{mode:D.mode,act:document.activeElement&&document.activeElement.id,pc:D.PAD.cur&&D.PAD.cur.id,t:document.getElementById('askT').textContent,s:document.getElementById('askS').textContent,y:document.getElementById('askYes').textContent,danger:document.getElementById('askYes').classList.contains('danger'),turrets:D.turrets.length,bag:D.S.bag.length,
          want:D.F('fl_ask_t',{n:D.PN('fl_n',D.fillPlan().n),c:Math.ceil(D.fillPlan().n/4)+' '+D.T('r_c')})}}""")
        check('after a confirmed Store All a second dialog asks "Restore N tiles for X Copper?" (soft, Restore Ground / Cancel)',d['mode']=='ask' and d['t']==d['want'] and d['t']==f"Restore {p0['n']} tiles for {p0['c']} Copper?" and d['y']=='Restore Ground' and not d['danger'] and d['turrets']==0 and d['bag']==1,d)
        check('the chained Fill dialog starts on Cancel (keyboard focus on Cancel, pad cursor not on Yes)',d['act']=='askNo' and d['pc']!='askYes',d)
        await pg.keyboard.press('Enter');await pg.wait_for_timeout(200)
        r=await ev("()=>{const D=__DH;return{mode:D.mode,n:D.fillPlan().n,c:D.S.ore.c}}")
        check('a second Enter (Cancel) fills nothing and pays nothing',r['mode']=='play' and r['n']==p0['n'] and r['c']==p0['c0'],r)
        # the button / ask flow, then Yes
        await ev("()=>{__DH.openShop()}");await pg.wait_for_timeout(300)
        await pg.click('#bagW [data-bag="fill"]');await pg.wait_for_timeout(500)
        m=await ev("()=>__DH.mode")
        check('the Shop button opens the same dialog',m=='ask',m)
        await pg.click('#askYes');await pg.wait_for_timeout(250)
        r=await ev("""()=>{const D=__DH,T=window.__T,W=D.W,o=D.fillOrig();const got=__F.get(T.hole),bad=[],ore=[];
          T.hole.forEach(([x,y],k)=>{const g=got[k],w=T.orig[x+','+y];if(!g||[4,5,6,13,21,12,14].includes(g))bad.push([x,y,g]);else if(![4,5,6,21].includes(w)&&g!==w)bad.push([x,y,g,w]);if([4,5,6].includes(w))ore.push([x,y,w,g,y-D.surf[x]])});
          return{bad,ore,deep:__F.get(T.deep),c15:__F.get([T.c15])[0],c16:__F.get([T.c16])[0],c:D.S.ore.c,left:D.fillPlan().n,mode:D.mode,toast:document.getElementById('toast').textContent,
           saved:JSON.parse(localStorage.getItem('deephold_save')).S.ore.c,ff:D.ffDirty}}""")
        check('every hole near the surface has its natural ground back; ore cells get host rock (dirt/stone/grass), no ore, no Rift',not r['bad'] and r['ore'] and all(o[3] in (1,2,3) for o in r['ore']),[r['bad'][:6],r['ore']])
        check('the deep tunnel and the cell at depth 16 stay open; depth 15 is filled',all(t==0 for t in r['deep']) and r['c16']==0 and r['c15']!=0,r)
        check('cost is exactly ceil(n/4) Copper and nothing is left',r['c']==p0['c0']-p0['c'] and r['left']==0,[r['c'],p0])
        check('the game is saved in the same step (no refund on reload)',r['saved']==r['c'],r)
        check('toast says how many were filled and what it cost',('Ground restored: '+str(p0['n'])+' tiles') in r['toast'] and ('−'+str(p0['c'])) in r['toast'],r['toast'])
        # reload the page: the fill stays and Copper is not refunded
        await pg.reload();await pg.wait_for_timeout(500)
        r=await ev("()=>{const D=__DH;D.META.sel.mode='cozy';const ok=D.load('cz');D.setModeRaw('play');"+H+"const T=null;return{ok,c:D.S.ore.c,n:D.fillPlan().n}}")
        check('after a reload the holes stay filled and Copper stays paid',r['ok'] and r['c']==p0['c0']-p0['c'] and r['n']==0,r)

        # ---- partial fill when short of Copper: nearest the Core first, says how many are left
        await ev(START,[778,'m'])
        r=await ev("""()=>{const D=__DH,cc=__F.cc(),cells=[];for(let x=cc+20;x<cc+30;x++)for(let d=0;d<2;d++)cells.push([x,D.surf[x]+d]);for(let x=cc-34;x>cc-39;x--)cells.push([x,D.surf[x]+1]);
          __F.dig(cells);D.S.ore.c=2;D.TQ.length=0;D.setModeRaw('play');D.fillAsk();const at=document.getElementById('askT').textContent,am=D.mode;D.setModeRaw('play');const h=D.fillHoles(),want=h.slice(0,8).map(q=>q.i),rest=h.slice(8).map(q=>q.i);const o=D.fillDo();
          return{at,am,wantT:D.F('fl_ask_t',{n:D.PN('fl_n',8),c:'2 '+D.T('r_c')}),n:h.length,o,c:D.S.ore.c,okW:want.every(i=>D.tiles[i]),okR:rest.every(i=>!D.tiles[i]),left:D.fillPlan().n,toast:document.getElementById('toast').textContent,wantLeft:D.PN('fl_left',h.length-8)}}""")
        check('short of Copper the dialog title shows what Yes really does ("Restore 8 tiles for 2 Copper?")',r['am']=='ask' and r['at']==r['wantT'],[r['at'],r['wantT']])
        check('2 Copper fill 8 holes, the 8 nearest the Core, and the rest stay open',r['o'] and r['o']['n']==8 and r['o']['c']==2 and r['c']==0 and r['okW'] and r['okR'] and r['left']==r['n']-8,r)
        check('the toast says how many were filled and how many are left',r['wantLeft'] in r['toast'] and 'Ground restored: 8 tiles' in r['toast'],r['toast'])
        r=await ev("""()=>{const D=__DH,n=D.fillPlan().n,o=D.fillDo();return{o,n,after:D.fillPlan().n,toast:document.getElementById('toast').textContent,want:D.F('fl_poor',{n:4,r:D.T('r_c')})}}""")
        check('with no Copper nothing is filled and a toast says why',r['o']['n']==0 and r['after']==r['n'] and r['toast']==r['want'],r)
        r=await ev("""()=>{const D=__DH;D.S.ore.c=1;D.fillDo();D.S.ore.c=100;const a=D.fillDo();const b=D.fillDo();return{b,toast:document.getElementById('toast').textContent,want:D.T('fl_none')}}""")
        check('with no holes nothing is paid and a toast says why',r['b']['n']==0 and r['b']['c']==0 and r['toast']==r['want'],r)
        r=await ev("""()=>{const D=__DH;D.setModeRaw('play');D.fillAsk();return{mode:D.mode,toast:document.getElementById('toast').textContent}}""")
        check('the button with no holes does not open a dialog',r['mode']=='play' and r['toast']==await ev("()=>__DH.T('fl_none')"),r)

        # ---- never at night, away or in the tutorial
        await ev(START,[779,'m'])
        await ev("()=>{const D=__DH,cc=__F.cc(),c=[];for(let x=cc+20;x<cc+26;x++)c.push([x,D.surf[x]+1]);__F.dig(c);window.__C=c}")
        r=await ev("""()=>{const D=__DH,c0=D.S.ore.c;const o=[];D.S.phase='night';o.push(D.fillDo());o.push(D.rbWhy());D.S.phase='day';D.S.tut=0;o.push(D.fillDo());D.S.tut=-1;
          return{o,c:D.S.ore.c===c0,open:__F.get(window.__C).every(t=>!t)}}""")
        check('nothing is filled at night or in the tutorial',r['o'][0] is None and r['o'][1]=='rb_night' and r['o'][2] is None and r['c'] and r['open'],r)
        r=await ev("""()=>{const D=__DH;D.portalOpen(true);D.owTravel(0);D.setModeRaw('play');const away=!!D.AWAY,W=D.W,t0=D.tiles.slice(),c0=D.S.ore.c;const o=D.fillDo(),h=D.fillHoles().length;let diff=0;for(let i=0;i<t0.length;i++)if(t0[i]!==D.tiles[i])diff++;
          D.owHome('quiet');D.setModeRaw('play');return{away,o,h,diff,c:D.S.ore.c===c0,home:!D.AWAY,open:__F.get(window.__C).every(t=>!t),n:D.fillPlan().n}}""")
        check('nothing is filled in another world (and the home holes are still there after coming home)',r['away'] and r['o'] is None and r['h']==0 and r['diff']==0 and r['c'] and r['home'] and r['open'] and r['n']>=6,r)

        # ---- protected cells: Core box, turret (and one being placed), village house, portal. Not protected (they move onto the new
        # ground): farm plot, decoration, the player (lifted, never trapped); a torch on a filled cell is taken away
        await ev(START,[780,'m'])
        r=await ev("""()=>{const D=__DH,cc=__F.cc(),W=D.W,cell=[];
          // a pit with a turret at the bottom (the pit above it must stay open)
          const xt=cc+22;const pit=[];for(let d=0;d<3;d++)pit.push([xt,D.surf[xt]+d]);__F.dig(pit);D.turrets.push(D.makeTurret('bolt',xt,D.surf[xt]+2));
          // a torch in a dug cell
          const xr=cc+26,tr=[xr,D.surf[xr]+1];__F.dig([tr,[xr,D.surf[xr]]]);D.torches.add(tr[1]*W+tr[0]);
          // a farm plot standing in a pit, decorations, a villager house (arrive() clears its own room)
          D.addPlot();const xp=Math.floor(D.plotX(0)/20),pp=[[xp,D.surf[xp]],[xp,D.surf[xp]+1]];__F.dig(pp);
          D.S.deco.statue=1;const xs=cc+5,sp=[[xs,D.surf[xs]],[xs,D.surf[xs]+1]];__F.dig(sp);
          D.arrive('brann');const v=D.S.vil.brann,hc=[];for(let x=v.col-3;x<=v.col+3;x++)for(let y=v.gy-7;y<v.gy;y++)hc.push([x,y]);
          // the portal, the Core, the player at the bottom of a 4-deep pit
          D.portalOpen(true);const pb=D.ptBox(),pc=[];for(let x=Math.floor(pb.x/20);x<Math.ceil((pb.x+pb.w)/20);x++)for(let y=Math.floor(pb.y/20);y<Math.ceil((pb.y+pb.h)/20);y++)pc.push([x,y]);
          const xq=cc-40,pq=[];for(let x=xq-2;x<=xq+2;x++)for(let d=0;d<4;d++)pq.push([x,D.surf[x]+d]);__F.dig(pq);D.P.x=xq*20+10-D.P.w/2;D.P.y=(D.surf[xq]+4)*20-D.P.h-1;D.P.vx=D.P.vy=0;
          const cb=[];for(let x=Math.floor(D.core.x/20);x<Math.ceil((D.core.x+D.core.w)/20);x++)for(let y=Math.floor(D.core.y/20);y<Math.ceil((D.core.y+D.core.h)/20);y++)cb.push([x,y]);
          const pr=D.fillProt(),P=c=>c.every(([x,y])=>pr[y*W+x]),N=c=>c.every(([x,y])=>!pr[y*W+x]);
          const prot={turret:P([pit[0],pit[1],pit[2]]),house:P(hc),portal:P(pc),core:P(cb)};
          const free={torch:N([tr]),plot:N(pp),statue:N(sp),player:N(pq)};
          D.S.ore.c=1000;const o=D.fillDo();
          const open={turret:__F.get(pit).every(t=>!t),house:__F.get(hc).every(t=>!t||t===9),portal:__F.get(pc).every(t=>!t),core:__F.get(cb).every(t=>!t)};
          const filled={torch:!!__F.get([tr])[0]&&!D.torches.has(tr[1]*W+tr[0]),plot:__F.get(pp).every(t=>t)&&D.plotGY(0)===D.surf[xp]*20,statue:__F.get(sp).every(t=>t),pit:__F.get(pq).every(t=>t)};
          let stuck=false;for(let x=Math.floor(D.P.x/20);x<=Math.floor((D.P.x+D.P.w-1)/20);x++)for(let y=Math.floor(D.P.y/20);y<=Math.floor((D.P.y+D.P.h-1)/20);y++)if(D.tiles[y*W+x])stuck=true;
          const feet=D.P.y+D.P.h,top=D.surf[xq]*20;
          return{prot,free,open,filled,o,stuck,feet,top}}""")
        check('protected cells are in the mask: turret pit, house room, portal, Core box',all(r['prot'].values()),r['prot'])
        check('not protected: torch, farm plot, decoration and the cells of the player\'s pit',all(r['free'].values()),r['free'])
        check('after a restore the protected cells are still open (nothing buried)',all(r['open'].values()) and r['o'] and r['o']['n']>0,r)
        check('the plot, the decoration and the player\'s pit get their ground back; the plot stands on the original surface; the torch there is taken away',all(r['filled'].values()),r['filled'])
        check('the player is lifted onto the new ground, not stuck inside it',not r['stuck'] and abs(r['feet']-r['top'])<2,r)
        # a turret being placed: its cell is not filled
        r=await ev("""()=>{const D=__DH,cc=__F.cc(),W=D.W,x=cc+30,y=D.surf[x]+1;__F.dig([[x,y-1],[x,y]]);D.buy('t:frost');D.mouse.x=x*20+10-D.cam.x;D.mouse.y=y*20+10-D.cam.y;D.mouse.mt=1;const pl=!!D.S.placing;const c=D.plCell();
          const pr=D.fillProt();D.fillDo();const r={pl,c,prot:!!pr[c[1]*W+c[0]],open:!D.tiles[c[1]*W+c[0]]};D.cancelPlace();return r}""")
        check('the cell of a turret being placed is not filled',r['pl'] and r['prot'] and r['open'],r)

        # ---- an old 240x130 save and a New Lands world: no crash, holes filled with their natural ground
        r=await ev("""()=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode='cozy';D.newRun(4321,'o');D.S.day=4;"""+H+"""const cc=__F.cc(),W=D.W,cells=[],orig=[];for(let x=cc+25;x<cc+31;x++)for(let d=0;d<3;d++){const y=D.surf[x]+d;cells.push([x,y]);orig.push(D.tiles[y*W+x])}
          __F.dig(cells);D.save();const d=JSON.parse(localStorage.getItem('deephold_save'));delete d.sz;delete d.S.drill;delete d.S.heart;delete d.S.hhp;delete d.S.ore.r;delete d.S.ore0;localStorage.setItem('deephold_save',JSON.stringify(d));
          const ok=D.load('cz');D.setModeRaw('play');__F.away();D.S.ore.c=100;const n=D.fillPlan().n;const o=D.fillDo();const got=__F.get(cells);
          return{ok,W:D.W,H:D.H,n,o,good:got.every((g,k)=>g&&(![4,5,6,21].includes(orig[k])?g===orig[k]:[1,2,3].includes(g)))}}""")
        check('an old 240x130 save grows, then its holes are filled with the natural ground',r['ok'] and r['H']==160 and r['n']==18 and r['o']['n']==18 and r['good'],r)
        r=await ev("""()=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode='cozy';D.start(4400,'m');D.setModeRaw('play');"""+H+"""D.addLand('r');D.addLand('l');__F.away();const W=D.W,cc=__F.cc();
          const h0=D.fillPlan().n,o0=D.fillOrig();let sk=0;for(let x=0;x<W;x++)if(o0.s0[x]<0)sk++;
          const cells=[],orig=[];for(const x0 of [5,30,cc+30,W-30,W-5])for(let d=0;d<3;d++){const y=D.surf[x0]+d;if(D.tiles[y*W+x0]){cells.push([x0,y]);orig.push(D.tiles[y*W+x0])}}
          __F.dig(cells);D.S.ore.c=100;const n=D.fillPlan().n;const o=D.fillDo();const got=__F.get(cells);
          return{W,h0,sk,n,cells:cells.length,o,good:got.every((g,k)=>g&&(![4,5,6,21].includes(orig[k])?g===orig[k]:[1,2,3].includes(g)))}}""")
        check('a New Lands world (strips on both sides): no false holes, dug cells in the strips and at home are filled with their ground',r['W']==360 and r['h0']==0 and r['sk']==0 and r['n']==r['cells'] and r['o']['n']==r['cells'] and r['good'],r)


        # ---- ALFA's screenshot: an old world, shafts, pits between houses, dug area around the Core (see BUILD/OLD above)
        await ev(START,[781,'m'])
        b0=await ev(BUILD)
        check('screenshot world: a full village with shafts, pits between houses and a dug area around the Core',b0['dug']>600 and b0['vil']>=4 and b0['tor']>=2,b0)
        r=await ev(OLD)
        check('saved and loaded back as an old world whose regenerated original does not match',r['ok'] and r['ws'],r)
        await ev(PLACE)
        r=await ev("""()=>{const D=__DH,S=window.__S,W=D.W,o=D.fillOrig();let fb=0,s0bad=0;for(let x=0;x<W;x++){if(o.fb[x])fb++;if(x!==S.bad&&o.s0[x]!==S.s[x])s0bad++}
          const p=D.fillPlan(),c0=D.S.ore.c,res=D.fillDo(),pr=D.fillProt();
          // every cell in rows origSurf..origSurf+15 that was solid ground before digging is solid again, unless it is a protected object cell
          let left=0,leftP=0,air=0;const where=[];for(let x=1;x<W-1;x++){for(let d=0;d<=15;d++){const y=S.s[x]+d,i=y*W+x;if(y>=D.H-3)break;if(D.tiles[i]||D.lava[i])continue;
            if(S.orig[i]&&S.orig[i]!==9){if(pr[i])leftP++;else{left++;if(where.length<8)where.push([x,d])}}else if(!pr[i]&&o.fb[x])air++}}
          let stuck=false;for(let x=Math.floor(D.P.x/20);x<=Math.floor((D.P.x+D.P.w-1)/20);x++)for(let y=Math.floor(D.P.y/20);y<=Math.floor((D.P.y+D.P.h-1)/20);y++)if(D.tiles[y*W+x])stuck=true;
          const px=Math.floor((D.P.x+D.P.w/2)/20),dr=D.drops[D.drops.length-1],drx=Math.floor(dr.x/20),dry=Math.floor(dr.y/20);
          return{fb,s0bad,sBad:[o.s0[S.bad],S.s[S.bad]],n:p.n,k:p.k,cost:c0-D.S.ore.c,res,left,leftP,air,where,stuck,feet:D.P.y+D.P.h,top:S.s[px]*20,
            tor:S.tor.filter(i=>D.torches.has(i)).length,drop:!D.tiles[dry*W+drx]&&dry<S.s[drx]+1,after:D.fillPlan().n}}""")
        check('old world: columns that do not match are rebuilt, not skipped; the original surface is the saved one (a broken value comes from its neighbours)',r['fb']>100 and r['s0bad']==0 and abs(r['sBad'][0]-r['sBad'][1])<=1,r)
        check('old world: every dug cell from the original surface down 15 rows has ground again (only protected object cells stay open)',r['left']==0 and r['leftP']<60 and r['n']>500,r)
        check('old world: cost is still ceil(n/4) Copper and nothing is left to restore',r['cost']==-(-r['n']//4) and r['res']['n']==r['n'] and r['after']==0,r)
        check('old world: the player who stood in a shaft stands on the new ground; the drop in a shaft is on top; torches in filled shafts are taken away',not r['stuck'] and abs(r['feet']-r['top'])<2 and r['drop'] and r['tor']==0,r)
        # ---- reviewer: rebuilt columns never fill natural caves (never charged, never wall in a chest or a treasure). An undug world
        # loaded as an old world whose regenerated original does not match: nothing to restore
        MISM="D.save();const d=JSON.parse(localStorage.getItem('deephold_save'));d.WS=(d.WS^0x2468ace)|0;localStorage.setItem('deephold_save',JSON.stringify(d));D.setModeRaw('menu');D.META.sel.mode='cozy';const ok=D.load('cz');D.setModeRaw('play');D.S.ore.c=10000;D.FILLC=null;"+H+"__F.away();"
        for seed in [777,12345,999]:
            await ev(START,[seed,'m'])
            r=await ev("""()=>{const D=__DH;const n0=D.fillPlan().n;"""+MISM+"""const o=D.fillOrig();let fb=0;for(let x=0;x<D.W;x++)if(o.fb[x])fb++;
              const W=D.W,open=(x,y)=>!D.tiles[y*W+x];const nb=c=>[[1,0],[-1,0],[0,1],[0,-1]].filter(([a,b])=>open(c[0]+a,c[1]+b)).length;
              const ob=[...D.chests.filter(c=>!c.open).map(c=>[c.tx,c.ty]),...D.finds.filter(f=>!f.got).map(f=>[f.tx,f.ty])].map(c=>[c,nb(c)]);
              const n=D.fillPlan().n;D.fillDo();const shut=ob.filter(([c,k])=>k>0&&nb(c)===0).map(q=>q[0]);
              return{ok,n0,fb,n,shut,c:D.S.ore.c}}""")
            check(f'seed {seed}: an undug world loaded as a mismatched old world rebuilds its columns but has nothing to restore (natural caves stay, no Copper)',r['ok'] and r['n0']==0 and r['fb']>100 and r['n']==0 and r['c']==10000 and not r['shut'],r)
        # in a rebuilt column a dug shaft is filled to depth 15 even through a natural cave under it; chest neighbours are protected
        await ev(START,[12345,'m'])
        r=await ev("""()=>{const D=__DH;"""+MISM+"""const W=D.W,cc=__F.cc();
          // xa: natural cave air right under depth 9 (joins a shaft dug to depth 9); xb: solid at depth 10, cave air below it
          const top9=x=>{const h=D.surf[x];for(let d=0;d<=9;d++)if(!D.tiles[(h+d)*W+x])return false;return true},air=(x,d)=>!D.tiles[(D.surf[x]+d)*W+x];
          let xa=-1,xb=-1,ca=[],cb=[];for(let x=5;x<W-5;x++){if(Math.abs(x-cc)<12||!top9(x))continue;
            if(xa<0&&air(x,10)){xa=x;for(let d=10;d<=15&&air(x,d);d++)ca.push([x,D.surf[x]+d])}
            else if(xb<0&&!air(x,10)){const c=[];for(let d=11;d<=15;d++)if(air(x,d))c.push([x,D.surf[x]+d]);if(c.length){xb=x;cb=c}}}
          const sh=[];for(const x of [xa,xb])for(let d=0;d<=9;d++)sh.push([x,D.surf[x]+d]);const n0=D.fillPlan().n;__F.dig(sh);const o=D.fillOrig(),n1=D.fillPlan().n;
          const nc=D.chests.filter(c=>!c.open).map(c=>[c.tx,c.ty]);D.fillDo();
          const pr=D.fillProt(),bad=nc.filter(([x,y])=>[[x+1,y],[x-1,y],[x,y+1],[x,y-1]].some(([a,b])=>!pr[b*W+a]));
          return{xa,xb,ca:ca.length,cb:cb.length,rebuilt:o.fb[xa]&&o.fb[xb],n0,n1,sh:__F.get(sh).every(t=>t),fa:__F.get(ca).every(t=>t),ob:__F.get(cb).every(t=>!t),bad:bad.length,nc:nc.length}}""")
        check('rebuilt columns: dug shafts are filled; the natural cave right under a shaft too (one unbroken run of air); a cave behind solid rock stays open',r['xa']>=0 and r['xb']>=0 and r['rebuilt'] and r['n0']==0 and r['sh'] and r['fa'] and r['ob'] and r['n1']==20+r['ca'],r)
        check('the cells around an unopened chest are protected',r['bad']==0 and r['nc']>0,r)
        # ---- reviewer: short of Copper a column is filled from the bottom up, so the top of a shaft is never roofed over an open pocket
        await ev(START,[782,'m'])
        r=await ev("""()=>{const D=__DH,W=D.W,cc=__F.cc(),xs=cc+20,sh=[];for(let d=0;d<=14;d++)sh.push([xs,D.surf[xs]+d]);__F.dig(sh);
          const dr={x:xs*20+10,y:(D.surf[xs]+14)*20+10,vx:0,vy:0,k:'c',t:0};D.drops.push(dr);D.S.ore.c=2;const n=D.fillPlan().n;const o=D.fillDo();const g=__F.get(sh);
          const fs=g.findIndex(t=>t),below=fs>=0&&g.slice(fs).every(t=>t);
          return{n,o,fs,below,top:g[0],drY:Math.floor(dr.y/20),open:!D.tiles[Math.floor(dr.y/20)*W+xs],ground:D.surf[xs]+fs}}""")
        check('2 Copper restore the bottom 8 cells of a 15-deep shaft: the filled cells are one block at the bottom, the top stays open',r['n']==15 and r['o']['n']==8 and r['fs']==7 and r['below'] and r['top']==0,r)
        check('the drop at the bottom of the shaft ends up on the new ground, in the open shaft',r['open'] and r['drY']<r['ground'],r)

        # ---- audit R1: a body moved up out of a roofed pocket (fillOut) checks every column its box covers, not only the centre one
        await ev(START,[782,'m'])
        r=await ev("""()=>{const D=__DH,W=D.W,cc=__F.cc(),xs=cc+20,h=D.surf[xs],sh=[];for(let d=0;d<=14;d++)sh.push([xs,h+d]);__F.dig(sh);
          for(const x of [xs,xs+1])for(let d=15;d<=17;d++){D.tiles[(h+d)*W+x]=3;D.markDirty(x,h+d)}
          const tn=[];for(let x=xs-1;x<=xs+1;x++)for(let d=18;d<=19;d++)tn.push([x,h+d]);__F.dig(tn);for(const x of [xs,xs+1]){D.tiles[(h+20)*W+x]=3;D.markDirty(x,h+20)}
          D.tiles[(h-1)*W+xs+1]=3;D.markDirty(xs+1,h-1);
          const P=D.P1;P.x=xs*20+10;P.y=(h+20)*20-P.h-.01;P.vx=P.vy=0;D.S.ore.c=1000;const o=D.fillDo();
          const x0=Math.floor(P.x/20),x1=Math.floor((P.x+P.w-1)/20),y0=Math.floor(P.y/20),y1=Math.floor((P.y+P.h-1)/20);let emb=[];
          for(let y=y0;y<=y1;y++)for(let x=x0;x<=x1;x++)if(D.solid(x,y))emb.push([x,y]);return{n:o&&o.n,x0,x1,row:Math.floor((P.y+P.h)/20)-h,emb}}""")
        check('Restore Ground: a player straddling two columns, lifted out of a roofed tunnel, never ends up inside the rock of the other column',r['x1']>r['x0'] and r['row']<0 and not r['emb'],r)

        # ---- languages: the dialog and the button in every language, no hard-coded English
        for lg in LANGS:
            t=await ev("""(lg)=>{const D=__DH;D.setLang(lg);return{b:D.T('fl_btn'),n:D.PN('fl_n',5),t:D.F('fl_ask_t',{n:D.PN('fl_n',5),c:'2 '+D.T('r_c')})}}""",lg)
            if lg!='en' and (t['b']=='Restore Ground' or 'tile' in t['n']): check(f'{lg}: translated',False,t)
        r=await ev("(keys)=>{const D=__DH;D.setLang('en');return keys.filter(k=>/hole/i.test(D.T(k)))}",NEW)
        check('English: no text says "holes" (ALFA: professional words)',not r,r)
        r=await ev("()=>{const D=__DH;D.setLang('id');return [D.T('fl_btn'),D.PN('fl_n',3)]}")
        check('Indonesian: "Pulihkan Tanah", "3 petak"',r[0]=='Pulihkan Tanah' and r[1]=='3 petak',r)
        await ev("()=>{__DH.setLang('en');__DH.setModeRaw('menu')}")
        print(errs or 'NO PAGE ERRORS')
        if errs: fails.append('page errors')
        print('FAILED: '+', '.join(fails) if fails else 'NO ERRORS')
        await b.close()
if __name__=='__main__':
    asyncio.run(main())
