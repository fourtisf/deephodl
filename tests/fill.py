import os,sys,pathlib,json
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# v1.8.2 Fill Holes (ALFA: "saya sudah store all banyak tanah yang bolong ... buatkan fiturnya dan tidak free ... biaya murah aja").
# After Store All the home world is full of dug holes. Fill Holes puts the natural ground back near the surface, for Copper:
# FILL.per (4) holes per Copper, cost = ceil(holes / 4); area = rows from the original surface line down to FILL.depth (15) under
# it, whole home world; deeper tunnels stay. Ore never comes back (host rock instead). Never filled: the Core box, turrets, torches,
# village houses, farm plots, decorations, NPCs, the Rift Portal, chests, finds, Glowcaps, monsters, pets, drops, players (with a
# tile around them) and the open air above each of those. By day, at home, not in the tutorial. Short of Copper: nearest the Core
# first. Paid and saved in the same step. After a confirmed Store All a second dialog offers it; the Shop's Storage panel has a
# button with the count and the price.
LANGS=['en','id','es','zh','pt','ru','de','ja']
NEW=['fl_btn','fl_yes','fl_n','fl_zero','fl_rate','fl_ask_t','fl_ask_s','fl_ask_p','fl_done','fl_left','fl_none','fl_poor']
ORE=[4,5,6,13,21]   # Copper, Iron, Crystal, Rift Ore, Spore Ore
# helpers in the page: dig a list of cells, read cells, the column of the Core, the top solid row of a column
H="""window.__F={cc:()=>{const D=__DH;return Math.floor((D.core.x+D.core.w/2)/20)},
 dig:(cells)=>{const D=__DH;for(const [x,y] of cells){const i=y*D.W+x;D.tiles[i]=0;D.markDirty(x,y)}},
 get:(cells)=>cells.map(([x,y])=>__DH.tiles[y*__DH.W+x]),
 top:(x)=>{const D=__DH;for(let y=0;y<D.H;y++)if(D.tiles[y*D.W+x])return y;return D.H-1},
 away:()=>{const D=__DH,c=__F.cc();D.P.x=(c-60)*20;D.P.y=(D.surf[c-60]-2)*20-4;D.P.vx=0;D.P.vy=0}};"""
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
        check('the Shop Storage panel has a Fill Holes button with the hole count and the Copper price',sh and not sh['dis'] and sh['txt'].startswith('Fill Holes') and sh['want'] in sh['txt'] and str(p0['c']) in sh['txt'] and 'g-c' in sh['cost'],sh)
        await ev("()=>{__DH.closeShop?__DH.closeShop():0;__DH.setModeRaw('play')}")
        # Store All, confirm -> the second dialog offers the fill; Cancel is the default (soft style)
        # confirmed by keyboard (focus on Yes, Enter): the second dialog must start on Cancel, so a second Enter pays nothing
        await ev("()=>{__DH.setDev('kb');__DH.setModeRaw('play');__DH.rebuildAsk()}");await pg.wait_for_timeout(200)
        f0=await ev("()=>document.activeElement&&document.activeElement.id")
        check('a dialog opens with Cancel focused for the keyboard',f0=='askNo',f0)
        await ev("()=>document.getElementById('askYes').focus()");await pg.keyboard.press('Enter');await pg.wait_for_timeout(250)
        d=await ev("""()=>{const D=__DH;return{mode:D.mode,act:document.activeElement&&document.activeElement.id,pc:D.PAD.cur&&D.PAD.cur.id,t:document.getElementById('askT').textContent,s:document.getElementById('askS').textContent,y:document.getElementById('askYes').textContent,danger:document.getElementById('askYes').classList.contains('danger'),turrets:D.turrets.length,bag:D.S.bag.length,
          want:D.F('fl_ask_t',{n:D.PN('fl_n',D.fillPlan().n),c:Math.ceil(D.fillPlan().n/4)+' '+D.T('r_c')})}}""")
        check('after a confirmed Store All a second dialog asks "Fill N holes for X Copper?" (soft, Fill Holes / Cancel)',d['mode']=='ask' and d['t']==d['want'] and d['y']=='Fill Holes' and not d['danger'] and d['turrets']==0 and d['bag']==1,d)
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
        check('toast says how many were filled and what it cost',('Filled '+str(p0['n'])+' holes') in r['toast'] and ('−'+str(p0['c'])) in r['toast'],r['toast'])
        # reload the page: the fill stays and Copper is not refunded
        await pg.reload();await pg.wait_for_timeout(500)
        r=await ev("()=>{const D=__DH;D.META.sel.mode='cozy';const ok=D.load('cz');D.setModeRaw('play');"+H+"const T=null;return{ok,c:D.S.ore.c,n:D.fillPlan().n}}")
        check('after a reload the holes stay filled and Copper stays paid',r['ok'] and r['c']==p0['c0']-p0['c'] and r['n']==0,r)

        # ---- partial fill when short of Copper: nearest the Core first, says how many are left
        await ev(START,[778,'m'])
        r=await ev("""()=>{const D=__DH,cc=__F.cc(),cells=[];for(let x=cc+20;x<cc+30;x++)for(let d=0;d<2;d++)cells.push([x,D.surf[x]+d]);for(let x=cc-34;x>cc-39;x--)cells.push([x,D.surf[x]+1]);
          __F.dig(cells);D.S.ore.c=2;D.TQ.length=0;D.setModeRaw('play');D.fillAsk();const at=document.getElementById('askT').textContent,am=D.mode;D.setModeRaw('play');const h=D.fillHoles(),want=h.slice(0,8).map(q=>q.i),rest=h.slice(8).map(q=>q.i);const o=D.fillDo();
          return{at,am,wantT:D.F('fl_ask_t',{n:D.PN('fl_n',8),c:'2 '+D.T('r_c')}),n:h.length,o,c:D.S.ore.c,okW:want.every(i=>D.tiles[i]),okR:rest.every(i=>!D.tiles[i]),left:D.fillPlan().n,toast:document.getElementById('toast').textContent,wantLeft:D.PN('fl_left',h.length-8)}}""")
        check('short of Copper the dialog title shows what Yes really does ("Fill 8 holes for 2 Copper?")',r['am']=='ask' and r['at']==r['wantT'],[r['at'],r['wantT']])
        check('2 Copper fill 8 holes, the 8 nearest the Core, and the rest stay open',r['o'] and r['o']['n']==8 and r['o']['c']==2 and r['c']==0 and r['okW'] and r['okR'] and r['left']==r['n']-8,r)
        check('the toast says how many were filled and how many are left',r['wantLeft'] in r['toast'] and 'Filled 8 holes' in r['toast'],r['toast'])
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

        # ---- protected cells: Core box, turret (and one being placed), torch, village house, farm plot, decorations, portal, player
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
          // the portal, the Core, the player in a pit
          D.portalOpen(true);const pb=D.ptBox(),pc=[];for(let x=Math.floor(pb.x/20);x<Math.ceil((pb.x+pb.w)/20);x++)for(let y=Math.floor(pb.y/20);y<Math.ceil((pb.y+pb.h)/20);y++)pc.push([x,y]);
          const xq=cc-40,pq=[];for(let x=xq-2;x<=xq+2;x++)for(let d=0;d<4;d++)pq.push([x,D.surf[x]+d]);__F.dig(pq);D.P.x=xq*20+10-D.P.w/2;D.P.y=(D.surf[xq]+4)*20-D.P.h-1;D.P.vx=D.P.vy=0;
          const cb=[];for(let x=Math.floor(D.core.x/20);x<Math.ceil((D.core.x+D.core.w)/20);x++)for(let y=Math.floor(D.core.y/20);y<Math.ceil((D.core.y+D.core.h)/20);y++)cb.push([x,y]);
          const pr=D.fillProt(),P=c=>c.every(([x,y])=>pr[y*W+x]);
          const prot={turret:P([pit[0],pit[1],pit[2]]),torch:P([tr]),plot:P([pp[0],pp[1]]),statue:P(sp),house:P(hc),portal:P(pc),core:P(cb),player:pr[(D.surf[xq]+3)*W+xq]&&pr[(D.surf[xq]+2)*W+xq]};
          const pt=[xq,Math.floor((D.P.y+D.P.h/2)/20)];D.S.ore.c=1000;const o=D.fillDo();
          const open={turret:__F.get(pit).every(t=>!t),torch:__F.get([tr]).every(t=>!t),plot:__F.get([pp[1]]).every(t=>!t)&&__F.get([pp[0]]).every(t=>!t),statue:__F.get(sp).every(t=>!t),
           house:__F.get(hc).every(t=>!t||t===9),portal:__F.get(pc).every(t=>!t),core:__F.get(cb).every(t=>!t),player:__F.get([pt,[xq,pt[1]-1]]).every(t=>!t)};
          let stuck=false;for(let x=Math.floor(D.P.x/20);x<=Math.floor((D.P.x+D.P.w-1)/20);x++)for(let y=Math.floor(D.P.y/20);y<=Math.floor((D.P.y+D.P.h-1)/20);y++)if(D.tiles[y*W+x])stuck=true;
          return{prot,open,o,stuck,torchCellUp:!!D.tiles[(D.surf[xr])*W+xr]}}""")
        check('protected cells are in the mask: turret pit, torch, plot, decoration, house room, portal, Core box, player',all(r['prot'].values()),r['prot'])
        check('after a fill those cells are still open (nothing buried) and the player is not stuck',all(r['open'].values()) and not r['stuck'] and r['o'] and r['o']['n']>0,r)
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

        # ---- languages: the dialog and the button in every language, no hard-coded English
        for lg in LANGS:
            t=await ev("""(lg)=>{const D=__DH;D.setLang(lg);return{b:D.T('fl_btn'),n:D.PN('fl_n',5),t:D.F('fl_ask_t',{n:D.PN('fl_n',5),c:'2 '+D.T('r_c')})}}""",lg)
            if lg!='en' and (t['b']=='Fill Holes' or 'hole' in t['n']): check(f'{lg}: translated',False,t)
        r=await ev("()=>{const D=__DH;D.setLang('id');return [D.T('fl_btn'),D.PN('fl_n',3)]}")
        check('Indonesian: "Tutup Lubang"',r[0]=='Tutup Lubang' and r[1]=='3 lubang',r)
        await ev("()=>{__DH.setLang('en');__DH.setModeRaw('menu')}")
        print(errs or 'NO PAGE ERRORS')
        if errs: fails.append('page errors')
        print('FAILED: '+', '.join(fails) if fails else 'NO ERRORS')
        await b.close()
asyncio.run(main())
