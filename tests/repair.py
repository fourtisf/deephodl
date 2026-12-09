import os,sys,pathlib,json,re
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# v1.8.2 Repair / Perbaiki (ALFA, day 25 of his Cozy world, fortress walls cracked and partly destroyed, Core 480/660: "udh banyak
# yang hancur2 ingni perbaiki dengan murah aturan ada fitur2nya"). Prices chosen by ALFA:
#  - a built block that monsters destroyed is rebuilt in place for 1 Block, nothing else;
#  - cracks (built blocks with dmg > 0): 1 Copper per REPAIR.per (4) blocks, cost = ceil(n / 4);
#  - the Core: the Shop's Repair Core (UPS 'repair', 8 Copper, +35%) repeated until full while Copper lasts; Copper goes to the
#    Core first, then to the cracks. The No Repairs curse means no Core part.
# Remembered blocks: S.lost (saved), only built blocks broken by anything but the player, only at home. Dropped when the player
# mines or places a block there, Restore Ground / Auto Place fills it, Store All; a cell that is not AIR any more is skipped.
# By day, at home, not in the tutorial. Key V (no pad button by default, remappable), HUD chip REPAIR next to STORE ALL, a button
# in the Shop's Storage panel; ask() first (Cancel changes nothing); paid and saved in the same step.
LANGS=['en','id','es','zh','pt','ru','de','ja']
NEW=['act_repair','h_repair','c_rep','rp_tip','rp_n','rp_ask_t','rp_ask_b','rp_ask_c','rp_ask_k','rp_ask_p','rp_cost','rp_res','rp_yes','rp_done','rp_d_b','rp_d_c','rp_d_k','rp_none','rp_poor_b','rp_poor_c','rp_poor_k','rp_zero','tp_12']
# helpers in the page: the Core column, a wall of built blocks of every style east of the Core standing on the ground, and a
# monster hit that breaks a cell (damageTile with byPlayer false, as hitTileBy() and boom() do)
H="""window.__R={cc:()=>{const D=__DH;return Math.floor((D.core.x+D.core.w/2)/20)},
 gy:(x)=>{const D=__DH;let y=0;while(y<D.H-1&&!D.tiles[(y+1)*D.W+x])y++;return y},
 wall:(dx,h)=>{const D=__DH,W=D.W,x=__R.cc()+dx,y=__R.gy(x),st=[8,15,16,18,8,15],out=[];for(let k=0;k<h;k++){const i=(y-k)*W+x;D.tiles[i]=st[k%st.length];D.dmg[i]=0;D.markDirty(x,y-k);out.push([x,y-k,D.tiles[i]])}return out},
 hit:(x,y)=>__DH.damageTile(x,y,1e9,false),
 mine:(x,y)=>__DH.damageTile(x,y,1e9,true)};"""
START="""(seed)=>{const D=__DH;D.setModeRaw('menu');localStorage.removeItem('deephold_save');D.META.sel.mode='cozy';D.start(seed,'m');D.S.tip=null;D.TQ.length=0;D.S.bag=[];D.turrets.length=0;
  for(let i=0;i<D.tiles.length;i++)if(D.isBuilt(D.tiles[i]))D.tiles[i]=0;D.markDirty(1,1);D.S.lost=[];D.enemies.length=0;D.P.inv=1e9;D.setModeRaw('play');return D.W}"""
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
        await ev(H)
        TOAST="()=>document.getElementById('toast').textContent"
        await ev(START,801)

        # ---- the table, the key, the pad and touch labels
        r=await ev("""()=>{const D=__DH;return{rep:JSON.stringify(D.REPAIR),fill:JSON.stringify(D.FILL),kb:D.KB.repair,def:D.DEF_KB.repair,dup:Object.keys(D.KB).filter(a=>a!=='repair'&&D.KB[a]===D.KB.repair),acts:D.ACTS.includes('repair'),pacts:D.PACTS.includes('repair'),
          pb:D.PB.repair,pbu:(v=>new Set(v).size===v.length)(D.PACTS.map(a=>D.PB[a]).filter(i=>i>=0)),kl:D.KL('repair'),up:(u=>({c:JSON.stringify(u.cost(0)),max:u.max}))(D.UPS.find(u=>u.id==='repair')),
          row:[...document.querySelectorAll('#kgrid [data-kb]')].length}}""")
        check('REPAIR = {per:4} (chosen by ALFA), FILL and Repair Core unchanged',r['rep']=='{"per":4}' and r['fill']=='{"per":4,"depth":15}' and r['up']['c']=='{"c":8}' and r['up']['max']==999,r)
        check('repair key: V by default, free, rebindable (ACTS), no pad button by default but remappable (PACTS)',r['kb']=='v' and r['def']=='v' and not r['dup'] and r['acts'] and r['pacts'] and r['pb']==-1 and r['pbu'] and r['kl']=='V',r)

        # ---- remembering: monsters break -> recorded; the player mines -> not
        r=await ev("""()=>{const D=__DH,w=__R.wall(9,6),W=D.W;__R.hit(w[0][0],w[0][1]);__R.hit(w[1][0],w[1][1]);__R.mine(w[5][0],w[5][1]);
          const nat=__R.cc()-20,ny=__R.gy(nat)+1;__R.hit(nat,ny);
          return{lost:D.S.lost,want:[[w[0][1]*W+w[0][0],w[0][2]],[w[1][1]*W+w[1][0],w[1][2]]],air:[0,1,5].map(k=>D.tiles[w[k][1]*W+w[k][0]])}}""")
        check('built blocks broken by monsters are remembered with their style; the player\'s mining and natural ground are not',r['lost']==r['want'] and r['air']==[0,0,0],r)
        r=await ev("""()=>{const D=__DH,W=D.W,i=D.S.lost[0][0],x=i%W,y=(i/W)|0;__R.hit(x,y);const n=D.S.lost.length;D.tiles[i]=8;D.markDirty(x,y);__R.hit(x,y);return{n,after:D.S.lost.length,last:D.S.lost[D.S.lost.length-1][0]===i}}""")
        check('a cell broken twice is remembered once (the newest style)',r['n']==2 and r['after']==2 and r['last'],r)

        # ---- the plan and the dialog
        r=await ev("""()=>{const D=__DH;D.S.ore.b=50;D.S.ore.c=0;D.core.hp=D.core.maxHp;const p=D.repairPlan();return{rbN:p.rbN,rbK:p.rbK,crN:p.crN,kN:p.kN}}""")
        check('the plan: 2 blocks to rebuild, no cracks, Core full',r=={'rbN':2,'rbK':2,'crN':0,'kN':0},r)
        await pg.wait_for_timeout(400)
        CHIP="()=>{const c=document.getElementById('repChip');return{vis:!c.classList.contains('hidden')&&c.offsetParent!==null,txt:c.innerText.replace(/\\s+/g,' ').trim()}}"
        c=await ev(CHIP)
        check('REPAIR chip shown by day at home when something is broken, with its key',c['vis'] and c['txt']=='REPAIR V',c)
        s0=await ev("()=>JSON.stringify({t:Array.from(__DH.tiles).join(),o:__DH.S.ore,l:__DH.S.lost,h:__DH.core.hp})")
        await ev("()=>{const D=__DH;D.onPress(D.KB.repair)}");await pg.wait_for_timeout(100)
        a=await ev("()=>({mode:__DH.mode,t:document.getElementById('askT').textContent,s:document.getElementById('askS').textContent,red:document.getElementById('askYes').classList.contains('danger'),no:document.activeElement&&document.activeElement.id})")
        check('pressing V asks first with the real numbers (Cancel is the default, not a danger button)',a['mode']=='ask' and a['t']=='Repair the base?' and a['s']=='Rebuild 2 blocks · Cost: Blocks ×2' and not a['red'] and a['no']=='askNo',a)
        await ev("()=>document.getElementById('askNo').click()");await pg.wait_for_timeout(100)
        s1=await ev("()=>JSON.stringify({t:Array.from(__DH.tiles).join(),o:__DH.S.ore,l:__DH.S.lost,h:__DH.core.hp})")
        check('Cancel changes nothing',s0==s1 and await ev("()=>__DH.mode")=='play')

        # ---- a full repair: rebuilt in place (same style, 1 Block each), cracks ceil(n/4) Copper, Core in 8-Copper steps until full
        r=await ev("""()=>{const D=__DH,W=D.W;D.S.lost=[];const w=__R.wall(12,6).concat(__R.wall(-12,5));const gone=[w[0],w[2],w[3],w[6],w[8]];for(const q of gone)__R.hit(q[0],q[1]);
          const cr=[w[1],w[4],w[5],w[7],w[9],w[10]];D.core.hp=Math.round(D.core.maxHp*.4);D.S.ore.b=100;D.S.ore.c=100;D.S.repair=0;
          window.__w={gone,cr,hp:D.core.hp,max:D.core.maxHp};const sv=D.S.blocksPlaced;D.save();const raw=JSON.parse(localStorage.getItem('deephold_save'));
          return{lost:D.S.lost.length,saved:raw.S.lost.length,sv}}""")
        check('5 blocks broken by monsters are remembered and saved',r['lost']==5 and r['saved']==5,r)
        w0=await ev("()=>window.__w")
        r=await ev("""()=>{const D=__DH;D.setModeRaw('menu');const ok=D.load('cz');D.setModeRaw('play');const W=D.W;for(const q of window.__w.cr)D.dmg[q[1]*W+q[0]]=5;return{ok,lost:D.S.lost.length,hp:D.core.hp,b:D.S.ore.b,c:D.S.ore.c}}""")
        check('load keeps the list',r['ok'] and r['lost']==5 and r['hp']==w0['hp'] and r['b']==100 and r['c']==100,r)
        await ev("()=>{__DH.repairAsk()}");await pg.wait_for_timeout(100)
        a=await ev("()=>({mode:__DH.mode,s:document.getElementById('askS').textContent})")
        w=await ev("()=>window.__w")
        steps=0;hp=w['hp']
        while hp<w['max']: hp=min(w['max'],hp+w['max']*.35);steps+=1
        check('the dialog lists the blocks, the cracks and the Core with real numbers, then the cost',a['mode']=='ask' and a['s']==f"Rebuild 5 blocks · Fix 6 cracks · Repair Core: {w['hp']} → {w['max']} · Cost: Blocks ×5 + Copper ×{2+steps*8}",[a,steps])
        await ev("()=>document.getElementById('askYes').click()");await pg.wait_for_timeout(100)
        r=await ev("""()=>{const D=__DH,W=D.W,w=window.__w;return{back:w.gone.map(q=>D.tiles[q[1]*W+q[0]]===q[2]),dmg:w.cr.map(q=>D.dmg[q[1]*W+q[0]]),b:D.S.ore.b,c:D.S.ore.c,hp:D.core.hp,max:D.core.maxHp,lost:D.S.lost.length,
          rep:D.S.repair,saved:JSON.parse(localStorage.getItem('deephold_save')).S.lost.length,sc:JSON.parse(localStorage.getItem('deephold_save')).S.ore.c,dirty:D.ffDirty}}""")
        t=await ev(TOAST)
        check('every remembered block is back in its cell with its style, for exactly 1 Block each',all(r['back']) and r['b']==95,r)
        check('cracks fixed for ceil(6/4) = 2 Copper, the Core repaired to full in 8-Copper Repair Core steps',r['dmg']==[0]*6 and r['c']==100-2-8*steps and r['hp']==r['max'] and r['rep']==steps,r)
        check('the list is empty, the flow field marked for a rebuild, the game saved in the same step',r['lost']==0 and r['dirty'] and r['saved']==0 and r['sc']==r['c'],r)
        check('the toast says what was done and what it cost',t==f"Repaired: 5 blocks rebuilt · 6 cracks fixed · Core {w['hp']} → {w['max']} · Paid: Blocks ×5 + Copper ×{2+8*steps}",t)
        r=await ev("""()=>{const D=__DH,W=D.W;D.buildFF();const F=D.FF;let inf=0;for(let x=1;x<W-1;x++){const y=D.topSolid(x)-1;if(y>0&&!(F[y*W+x]<1e8))inf++}return inf}""")
        check('the flow field still reaches the Core from every surface cell',r==0,r)
        await pg.wait_for_timeout(400);c=await ev(CHIP)
        check('nothing left to repair: the chip hides; the key says so',not c['vis'],c)
        await ev("()=>{__DH.repairAsk()}");t=await ev(TOAST)
        check('"Nothing to repair"',t=='Nothing to repair' and await ev("()=>__DH.mode")=='play',t)

        # ---- short of Copper: the Core first, then the cracks
        r=await ev("""()=>{const D=__DH,W=D.W;D.S.lost=[];const w=__R.wall(14,8);for(const q of w)D.dmg[q[1]*W+q[0]]=3;D.core.hp=Math.round(D.core.maxHp*.5);D.S.ore.c=9;const h0=D.core.hp;const o=D.repairDo();
          return{o,c:D.S.ore.c,hp:D.core.hp,h0,max:D.core.maxHp,cr:w.filter(q=>D.dmg[q[1]*W+q[0]]>0).length}}""")
        check('9 Copper with the Core at half and 8 cracks: one Repair Core (8), then 1 Copper fixes 4 cracks nearest the Core',r['o']['k']==1 and r['o']['c']==4 and r['c']==0 and r['hp']==min(r['max'],r['h0']+r['max']*.35) and r['cr']==4,r)
        r=await ev("()=>{const D=__DH;D.S.ore.c=0;D.S.ore.b=0;D.repairAsk();return{m:D.mode,t:document.getElementById('toast').textContent}}")
        check('no Copper: a toast says why, no dialog',r['m']=='play' and r['t'].startswith('Not enough Copper'),r)
        r=await ev("""()=>{const D=__DH;D.core.hp=D.core.maxHp;for(let i=0;i<D.dmg.length;i++)if(D.isBuilt(D.tiles[i]))D.dmg[i]=0;const w=__R.wall(16,1);__R.hit(w[0][0],w[0][1]);D.S.ore.b=0;D.repairAsk();return{m:D.mode,t:document.getElementById('toast').textContent,n:D.S.lost.length}}""")
        check('no Blocks: a toast says why, no dialog, the block stays remembered',r['m']=='play' and r['t'].startswith('Not enough Blocks') and r['n']==1,r)
        r=await ev("""()=>{const D=__DH,W=D.W;D.S.lost=[];const w=__R.wall(18,4);for(const q of w)__R.hit(q[0],q[1]);D.S.ore.b=2;const o=D.repairDo();return{o,b:D.S.ore.b,lost:D.S.lost.length,back:w.filter(q=>D.tiles[q[1]*W+q[0]]).map(q=>q[1])}}""")
        check('2 Blocks for 4 broken blocks: the bottom 2 come back, 2 stay remembered',r['o']['b']==2 and r['b']==0 and r['lost']==2 and len(r['back'])==2 and max(r['back'])-min(r['back'])==1,r)

        # ---- the No Repairs curse: no Core part
        r=await ev("""()=>{const D=__DH;D.S.lost=[];D.S.curses=['norep'];D.core.hp=Math.round(D.core.maxHp*.5);D.S.ore.c=100;const p=D.repairPlan();const o=D.repairDo();const out={kN:p.kN,o,hp:D.core.hp,half:Math.round(D.core.maxHp*.5),c:D.S.ore.c};D.S.curses=[];return out}""")
        check('No Repairs curse: the Core is never repaired (nothing else to do -> nothing paid)',r['kN']==0 and r['hp']==r['half'] and r['c']==100,r)
        await ev("()=>{__DH.core.hp=__DH.core.maxHp}")

        # ---- skipped cells: not AIR any more, a walking monster, a player lifted
        r=await ev("""()=>{const D=__DH,W=D.W;D.S.lost=[];const w=__R.wall(10,1).concat(__R.wall(13,1)).concat(__R.wall(-15,1));for(const q of w)__R.hit(q[0],q[1]);
          const a=w[0],e=w[1],pl=w[2];D.tiles[a[1]*W+a[0]]=3;D.markDirty(a[0],a[1]);
          D.spawnAt('crawler',e[0]*20+10,e[1]*20+20);const m=D.enemies[D.enemies.length-1];m.x=e[0]*20+2;m.y=e[1]*20+20-m.h;m.vx=0;
          D.P.x=pl[0]*20+3;D.P.y=pl[1]*20+20-D.P.h;D.P.vx=D.P.vy=0;D.S.ore.b=10;const p=D.repairPlan();const o=D.repairDo();
          const out={rbN:p.rbN,o,a:D.tiles[a[1]*W+a[0]],e:D.tiles[e[1]*W+e[0]],pl:D.tiles[pl[1]*W+pl[0]],py:D.P.y+D.P.h<=pl[1]*20+.5,lost:D.S.lost.map(x=>x[0]),ei:e[1]*W+e[0]};D.enemies.length=0;return out}""")
        check('a cell that is not AIR any more is skipped (and forgotten), a walking monster keeps its cell, a player in a cell is lifted onto the block',
              r['rbN']==1 and r['o']['b']==1 and r['a']==3 and r['e']==0 and r['pl']==8 and r['py'] and r['lost']==[r['ei']],r)

        # ---- walls touching the Core and a roof over it are rebuilt (only the Core box itself is never a block); a flyer keeps its cell
        r=await ev("""()=>{const D=__DH,W=D.W,c=D.core,x0=Math.floor(c.x/20),x1=Math.floor((c.x+c.w-1)/20),cb=Math.floor((c.y+c.h-1)/20);
          const nx=x1+1,ny=cb,lx=x0-1,ry=Math.floor(c.y/20)-1,rx=Math.floor((c.x+c.w/2)/20);const cells=[[nx,ny],[lx,cb],[rx,ry]];
          D.S.lost=[];for(const q of cells){const i=q[1]*W+q[0];D.tiles[i]=8;D.dmg[i]=0;D.markDirty(q[0],q[1]);__R.hit(q[0],q[1])}
          const fl=__R.wall(-18,3);for(const q of fl)__R.hit(q[0],q[1]);const top=fl[2];D.spawnAt('frostbat',top[0]*20+10,top[1]*20+10);const m=D.enemies[D.enemies.length-1];m.x=top[0]*20+2;m.y=top[1]*20+2;m.vx=m.vy=0;
          D.S.ore.b=20;D.S.ore.c=0;D.core.hp=D.core.maxHp;const n0=D.S.lost.length,p=D.repairPlan(),o=D.repairDo();
          const out={n0,fly:!!m.fly,rbN:p.rbN,o,core:cells.map(q=>D.tiles[q[1]*W+q[0]]),fl:fl.map(q=>D.tiles[q[1]*W+q[0]]),lost:D.S.lost.map(e=>e[0]),ti:top[1]*W+top[0]};D.enemies.length=0;return out}""")
        check('blocks right next to the Core and a roof over it are rebuilt',r['n0']==6 and r['core']==[8,8,8],r)
        check('a flying monster in a remembered cell keeps it (the cell stays remembered)',r['fly'] and r['fl'][2]==0 and r['fl'][0]!=0 and r['lost']==[r['ti']] and r['o']['b']==5,r)

        # ---- the chip uses a cheap check: shown for a crack, hidden once nothing is left, no full plan per frame
        r=await ev("""()=>{const D=__DH,W=D.W;D.S.lost=[];for(let i=0;i<D.dmg.length;i++)if(D.isBuilt(D.tiles[i]))D.dmg[i]=0;D.core.hp=D.core.maxHp;const w=__R.wall(11,1);D.dmg[w[0][1]*W+w[0][0]]=4;D.markDirty(w[0][0],w[0][1]);return 1}""")
        await pg.wait_for_timeout(400);c=await ev(CHIP)
        check('a cracked block alone shows the chip',c['vis'],c)
        await ev("()=>{const D=__DH;for(let i=0;i<D.dmg.length;i++)if(D.isBuilt(D.tiles[i]))D.dmg[i]=0;D.markDirty(1,1)}");await pg.wait_for_timeout(400);c=await ev(CHIP)
        check('no crack, nothing lost, Core full: the chip hides',not c['vis'],c)

        # ---- Russian: costs keep the resource name in its label form (no "18 Блоки")
        r=await ev("""()=>{const D=__DH;D.setLang('ru');D.S.lost=[];const w=__R.wall(10,2);for(const q of w)__R.hit(q[0],q[1]);D.core.hp=Math.round(D.core.maxHp*.6);D.S.ore.b=20;D.S.ore.c=50;D.repairAsk();
          const s=document.getElementById('askS').textContent;document.getElementById('askNo').click();D.setLang('en');D.core.hp=D.core.maxHp;return s}""")
        check('Russian dialog: "Блоки ×2", "Медь ×16", no number before a resource name',('Блоки ×2' in r) and ('Медь ×16' in r) and not re.search(r'\d (Блоки|Медь)',r),r)

        # ---- forgetting: placing a block, Restore Ground, Store All
        r=await ev("""()=>{const D=__DH,W=D.W;D.S.lost=[];const w=__R.wall(20,1);__R.hit(w[0][0],w[0][1]);const n0=D.S.lost.length;D.S.bst=0;D.P.useCd=0;D.P.x=w[0][0]*20-60;D.P.y=(w[0][1]-3)*20;D.placeBlock({x:w[0][0]*20+10,y:w[0][1]*20+10});
          return{n0,n1:D.S.lost.length,t:D.tiles[w[0][1]*W+w[0][0]]}}""")
        check('placing a block in a remembered cell forgets it',r['n0']==1 and r['n1']==0 and r['t']==8,r)
        r=await ev("""()=>{const D=__DH;D.S.lost=[];const w=__R.wall(22,2);__R.hit(w[0][0],w[0][1]);__R.hit(w[1][0],w[1][1]);const n0=D.S.lost.length;D.rebuildAll();if(D.mode==='ask')D.setModeRaw('play');return{n0,n1:D.S.lost.length}}""")
        check('Store All forgets every remembered block (the base was cleared on purpose)',r['n0']==2 and r['n1']==0,r)
        r=await ev("""()=>{const D=__DH,W=D.W;D.S.lost=[];const x=__R.cc()+24,y=__R.gy(x)+1;const i=y*W+x;D.tiles[i]=0;D.markDirty(x,y);D.S.lost=[[i,8]];D.S.ore.c=1000;D.FILLC=null;const f=D.fillDo();return{f:f&&f.n,t:D.tiles[i],n:D.S.lost.length}}""")
        check('Restore Ground filling a remembered cell forgets it',r['f']>0 and r['t']!=0 and r['n']==0,r)

        # ---- lostFix: bad entries dropped; an old save without the list loads with an empty one
        r=await ev("()=>{const D=__DH,n=D.W*D.H;return D.lostFix([[5,8],[5,15],[-1,8],[n,8],[7,3],'x',[8.5,8],[9,16],null])}")
        check('lostFix keeps good entries once and drops bad ones',r==[[5,8],[9,16]],r)
        r=await ev("()=>{const D=__DH;return[D.lostFix(undefined),D.lostFix({a:1}),D.lostFix(Array.from({length:2500},(_,k)=>[k,8])).length]}")
        check('lostFix of nothing is an empty list; at most LOST_MAX (2000) entries',r[0]==[] and r[1]==[] and r[2]==2000,r)
        r=await ev("""()=>{const D=__DH;D.S.lost=[[123,8]];D.save();const raw=JSON.parse(localStorage.getItem('deephold_save'));delete raw.S.lost;localStorage.setItem('deephold_save',JSON.stringify(raw));D.setModeRaw('menu');const ok=D.load('cz');D.setModeRaw('play');return{ok,lost:D.S.lost}}""")
        check('an old save without the list loads with an empty list',r['ok'] and r['lost']==[],r)

        # ---- not at night, not in the tutorial, not away (and away nothing is remembered)
        r=await ev("""()=>{const D=__DH;D.S.lost=[];const w=__R.wall(10,1);__R.hit(w[0][0],w[0][1]);D.S.ore.b=10;D.startNight(false);const o=D.repairDo();const t=document.getElementById('toast').textContent;D.onPress(D.KB.repair);
          const out={o,t,m:D.mode,lost:D.S.lost.length,tile:D.tiles[w[0][1]*D.W+w[0][0]]};D.enemies.length=0;D.S.spawnQ=[];D.endNight();D.setModeRaw('play');return out}""")
        check('at night repair is refused with a toast (no dialog), nothing changes',r['o'] is None and r['t']=='Only available during the day' and r['m']=='play' and r['lost']==1 and r['tile']==0,r)
        await pg.wait_for_timeout(400);c=await ev(CHIP)
        check('the chip is back at dawn',c['vis'],c)
        r=await ev("()=>{const D=__DH,o=D.S.tut;D.S.tut=2;const a=D.repairDo(),w=D.rbWhy();D.S.tut=o;return{a,w}}")
        check('not in the tutorial',r['a'] is None and r['w']=='rb_tut',r)
        r=await ev("""()=>{const D=__DH;D.S.day=12;D.tick(75);D.villageDawn();const ok=D.owTravel(0);D.setModeRaw('play');const n0=D.S.lost.length;
          const x=Math.floor((D.core.x+D.core.w/2)/20)+5;let y=0;while(y<D.H-1&&!D.tiles[(y+1)*D.W+x])y++;D.tiles[y*D.W+x]=8;D.markDirty(x,y);D.damageTile(x,y,1e9,false);
          const o=D.repairDo();return{ok,away:!!D.AWAY,n0,n1:D.S.lost.length,o}}""")
        await pg.wait_for_timeout(400);c=await ev(CHIP)
        check('away: a block broken in another world is not remembered, repair is refused and the chip hidden',r['away'] and r['n1']==r['n0'] and r['o'] is None and not c['vis'],[r,c])
        await ev("()=>{const D=__DH;D.owHome('quiet');D.setModeRaw('play')}")

        # ---- the Shop's Storage button
        r=await ev("""()=>{const D=__DH;D.S.ore.b=10;D.openShop();const bt=document.querySelector('#bagW [data-bag="repair"]');return{bt:!!bt,dis:bt&&bt.disabled,txt:bt&&bt.innerText.replace(/\\s+/g,' '),ti:bt?[...bt.querySelectorAll('em span')].map(e=>e.title):[],padk:D.PADK.includes('data-bag')}}""")
        check('the Storage panel has a Repair button with the cost (icon and number, the name in the tooltip: no "1 Blocks")',r['bt'] and not r['dis'] and r['txt'].startswith('Repair') and 'Blocks' not in r['txt'] and r['ti']==['Blocks ×1'] and r['padk'],r)
        await pg.click('#bagW [data-bag="repair"]');await pg.wait_for_timeout(150)
        a=await ev("()=>({mode:__DH.mode,t:document.getElementById('askT').textContent})")
        check('the Storage button asks first',a['mode']=='ask' and a['t']=='Repair the base?',a)
        await ev("()=>document.getElementById('askYes').click()");await pg.wait_for_timeout(150)
        r=await ev("""()=>{const D=__DH;const bt=document.querySelector('#bagW [data-bag="repair"]');const o={mode:D.mode,lost:D.S.lost.length,dis:bt&&bt.disabled,txt:bt&&bt.innerText.replace(/\\s+/g,' ')};D.closeShop();return o}""")
        check('confirmed from the Shop: repaired, back in the Shop, the button is off and says nothing is broken',r['mode']=='shop' and r['lost']==0 and r['dis'] and 'Nothing broken' in r['txt'],r)

        # ---- the chip: a click asks; pad button and touch label
        await ev("()=>{const D=__DH;const w=__R.wall(10,1);__R.hit(w[0][0],w[0][1]);D.S.ore.b=5;D.setModeRaw('play')}");await pg.wait_for_timeout(400)
        await pg.click('#repChip');await pg.wait_for_timeout(150)
        check('clicking (tapping) the chip opens the Repair dialog',await ev("()=>__DH.mode")=='ask')
        await ev("()=>document.getElementById('askNo').click()");await pg.wait_for_timeout(100)
        await ev("""()=>{window.__gp={id:'Mock Xbox Controller',connected:true,axes:[0,0,0,0],buttons:Array.from({length:17},()=>({pressed:false,value:0}))};navigator.getGamepads=()=>[window.__gp]}""")
        r=await ev("""()=>{const D=__DH;D.padReset();D.setModeRaw('play');D.setDev('pad');const k0=document.getElementById('repKey').textContent,kl0=D.KL('repair');D.setPad('repair',14);const k1=document.getElementById('repKey').textContent;
          D.pollPad();const g=window.__gp.buttons;g[14].pressed=true;g[14].value=1;D.pollPad();g[14].pressed=false;g[14].value=0;D.pollPad();const m=D.mode;if(m==='ask')document.getElementById('askNo').click();
          D.padReset();D.setDev('touch');const kt=document.getElementById('repKey').textContent,klt=D.KL('repair');D.setDev('kb');return{k0,kl0,k1,m,kt,klt,none:D.L[D.LANG].pad_none,kb:document.getElementById('repKey').textContent}}""")
        check('pad: no button by default (no key label on the chip), a remapped button opens the dialog',r['k0']=='' and r['kl0']==r['none'] and r['k1'] not in ('','—') and r['m']=='ask',r)
        check('touch: no key letter on the chip, {K_repair} reads the chip name; keyboard shows V',r['kt']=='' and r['klt']=='REPAIR' and r['kb']=='V',r)
        r=await ev("""()=>{const D=__DH;D.onPress(D.KB.help);const ik=document.getElementById('ikeys').innerText,ch=!!document.querySelector('#ikeys [data-k="repair"]');document.getElementById('introGo').click();D.setModeRaw('play');
          const ctl=[...document.querySelectorAll('#pause .ctrl div')].map(e=>e.innerText).join('|');D.openSettings();const kg=[...document.querySelectorAll('#kgrid .krow')].map(e=>e.innerText).join('|'),pg=[...document.querySelectorAll('#pbgrid .krow')].map(e=>e.innerText).join('|');D.closeSettings();D.setModeRaw('play');
          return{ch,ik,ctl,kg,pg,tip:D.TIPS?D.TIPS.includes(12):null}}""")
        check('help screen chip, pause controls line, key list and pad list name Repair',r['ch'] and 'Repair' in r['ik'] and 'Repair the base' in r['ctl'] and 'Repair' in r['kg'] and 'Repair' in r['pg'],r)

        # ---- old key maps: the default V moves aside when it is taken; lift and store keep their old picks
        await ev("()=>{__DH.setModeRaw('menu');localStorage.removeItem('deephold_save');localStorage.setItem('deephold_set',JSON.stringify({kb:{photo:'t'}}))}");await pg.reload();await pg.wait_for_timeout(500)
        a=await ev("()=>{const D=__DH;return{s:D.KB.store,l:D.KB.lift,r:D.KB.repair,dup:Object.keys(D.KB).filter(a=>Object.keys(D.KB).some(x=>x!==a&&D.KB[x]===D.KB[a]))}}")
        check('an old key map on T: Store All keeps V as before, Repair takes the next free key, no duplicates',a['s']=='v' and a['l']=='g' and a['r'] not in ('','v','t','g') and a['dup']==[],a)
        await ev("()=>{localStorage.setItem('deephold_set',JSON.stringify({kb:{photo:'k'}}))}");await pg.reload();await pg.wait_for_timeout(500)
        a=await ev("()=>({r:__DH.KB.repair})")
        check('an old key map that does not use V keeps V for Repair',a['r']=='v',a)
        await ev("()=>{localStorage.removeItem('deephold_set')}");await pg.reload();await pg.wait_for_timeout(500);await ev(H)

        # ---- the chips fit: Store All and Repair together on a phone and a laptop screen, longest languages
        for vw,vh in [(844,390),(1280,720),(1920,1080)]:
          await pg.set_viewport_size({'width':vw,'height':vh})
          for lang in ['de','ru','ja','en']:
            await ev("(l)=>{__DH.setLang(l)}",lang);await ev(START,803)
            await ev("()=>{const D=__DH;const w=__R.wall(10,2);__R.hit(w[0][0],w[0][1]);D.turrets.push(D.makeTurret('bolt',__R.cc()+6,__R.gy(__R.cc()+6),1))}")
            await pg.wait_for_timeout(700)
            r=await ev("""()=>{const D=__DH;D.layoutHud();const R=e=>e.getBoundingClientRect(),ph=R(document.getElementById('phase')),tl=R(document.getElementById('tl')),tr=R(document.querySelector('.panel.tr'));const ov=(a,b)=>a.left<b.right&&b.left<a.right&&a.top<b.bottom&&b.top<a.bottom;const o=[];
              const cs=['storeChip','repChip'].map(id=>R(document.getElementById(id)));for(const c of cs){if(ov(c,ph))o.push('chip/phase');if(ov(c,tl))o.push('chip/tl');if(c.right>innerWidth+1||c.bottom>innerHeight+1||c.left<0)o.push('out');if(c.width<10)o.push('hidden')}
              if(ov(cs[0],cs[1]))o.push('chip/chip');const ac=document.getElementById('achT'),at=parseFloat(getComputedStyle(ac).top);for(const c of cs)if(c.right>innerWidth-320&&c.bottom>at)o.push('chip/achievement');if(ov(tr,ph))o.push('row/phase');const sw=document.documentElement.scrollWidth<=innerWidth;D.setModeRaw('menu');return{o,sw,hang:document.querySelector('.panel.tr').classList.contains('hang')}}""")
            check(f'Store All and Repair chips fit at {vw}x{vh} in {lang} (hang: {r["hang"]})',r['o']==[] and r['sw'],r)
        await pg.set_viewport_size({'width':1280,'height':760});await ev("()=>{__DH.setLang('en')}")

        # ---- languages: every new text in every language, translated (Indonesian: "Perbaiki")
        r=await ev("""(keys)=>{const D=__DH,bad=[];for(const lg of Object.keys(D.L))for(const k of keys){const v=D.L[lg][k];if(typeof v!=='string'||!v.trim())bad.push(lg+':'+k)}return bad}""",NEW)
        check('every new text exists in all 8 languages',r==[],r)
        r=await ev("""()=>{const D=__DH,o={};for(const lg of ['id','es','zh','pt','ru','de','ja']){D.setLang(lg);o[lg]=[D.T('act_repair'),D.T('rp_ask_t'),D.PN('rp_n',3)]}D.setLang('en');return o}""")
        check('translated in every language',all(v[0]!='Repair' and v[1]!='Repair the base?' and 'crack' not in v[2] for v in r.values()) and r['id'][0]=='Perbaiki',r)
        r=await ev("()=>{const D=__DH;D.setLang('ru');const a=[1,2,5].map(n=>D.PN('rp_n',n));D.setLang('en');return a}")
        check('Russian plural forms',r==['1 трещина','2 трещины','5 трещин'],r)

        # ---- a turret that fell into the hole when the block under it broke: the block comes back and the turret goes back on top
        await ev(START,805)
        r=await ev("""()=>{const D=__DH,W=D.W,x=__R.cc()+12,g=__R.gy(x),i1=g*W+x,i2=(g-1)*W+x;D.tiles[i1]=8;D.tiles[i2]=8;D.markDirty(x,g);D.markDirty(x,g-1);
          const t=D.makeTurret('bolt',x,g-2);D.turrets.push(t);__R.hit(x,g-1);__R.hit(x,g);D.tick(3);const fell=t.ty;D.S.ore.b=10;D.S.ore.c=0;D.core.hp=D.core.maxHp;
          const p=D.repairPlan();const res=D.repairDo();return{fell,g,rbN:p.rbN,b:res&&res.b,t1:D.tiles[i1],t2:D.tiles[i2],ty:t.ty,lost:D.S.lost.length,nt:D.turrets.length}}""")
        check('a turret that fell into the hole: both blocks come back and the turret stands on top again',r['fell']==r['g'] and r['rbN']==2 and r['b']==2 and r['t1']==8 and r['t2']==8 and r['ty']==r['g']-2 and r['lost']==0 and r['nt']==1,r)
        await ev("()=>{__DH.setModeRaw('menu')}")
        print(errs or 'NO PAGE ERRORS')
        if errs: fails.append('page errors')
        print('FAILED: '+', '.join(fails) if fails else 'NO ERRORS')
        await b.close()
if __name__=='__main__':
    asyncio.run(main())
