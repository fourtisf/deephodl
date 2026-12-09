import os,sys,pathlib,json,re
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# v1.8.2 rearrange (ALFA: "reset semua senjata ... ditata ulang sama blok-bloknya"): take turrets and built blocks away to lay
# the base out again. Nothing is paid out and nothing is lost: a picked-up turret goes into the turret bag (S.bag, saved) with its
# level, mastery, spent ore (sell value) and health, and is placed again for free; a built block goes back to Blocks.
# Pick up one ({K_lift}: G, a pad button the player sets (none by default), touch button) starts placing it at once (cancel = into the bag); "Rearrange all" in the
# Shop (ask() first) bags every turret and gives every built block back. By day, at home, not in the tutorial. Re-placing never
# counts as building (t10 achievement, guide, S.blocksPlaced, META.st). The night briefing names bag turrets that are not placed.
# Player-facing words (ALFA: plain words other games use): Storage, Move, Store All, Place; counts through PN() (1 turret / 2 turrets).
LANGS=['en','id','es','zh','pt','ru','de','ja']
NEW=['act_lift','tt_lift','bg_title','bg_n','bg_bn','bg_sub','bg_empty','bg_free','rb_all','rb_ask_t','rb_ask_s','rb_ask_b','rb_ask_f','rb_yes','rb_done_t','rb_done_b','rb_none','rb_night','rb_away','rb_tut','rb_lift','rb_back','rb_place','rb_left','adv_r_bag','pad_none','hn_move','i_move','tp_11','bg_how','act_store','h_store','hn_move_p','i_move_p','hn_move_t','i_move_t']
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
        await ev("()=>{const D=__DH;D.META.sel.mode='cozy';D.start(777,'m');D.S.tip=null;D.TQ.length=0;Object.assign(D.S.ore,{c:5000,i:5000,x:500,b:40});D.P.inv=1e9}");await pg.wait_for_timeout(200)
        TOAST="()=>document.getElementById('toast').textContent"
        # place turrets on the surface next to the Core: Bolt (upgraded to 3 + mastery, damaged), Frost
        PLACE="""(dx)=>{const D=__DH,cc=Math.floor((D.core.x+D.core.w/2)/20)+dx;let ty=0;while(ty<D.H-1&&!D.tiles[(ty+1)*D.W+cc])ty++;D.mouse.x=cc*20+10-D.cam.x;D.mouse.y=ty*20+10-D.cam.y;D.mouse.mt=0;return D.tryPlace()}"""
        await ev("()=>__DH.buy('t:bolt')");await ev(PLACE,6)
        await ev("()=>__DH.buy('t:frost')");await ev(PLACE,-6)
        st=await ev("""()=>{const D=__DH,t=D.turrets.find(x=>x.type==='bolt');D.upgradeTurret(t);D.upgradeTurret(t);D.pickMast?0:0;if(D.MAST&&D.MAST.bolt){t.m='a';t.spent=D.addCost?D.addCost(t.spent,D.MAST.bolt.cost):t.spent}
          t.hp=Math.round(t.maxHp*.4);return{n:D.turrets.length,lvl:t.lvl,m:t.m||null,hp:t.hp,max:t.maxHp}}""")
        check('two turrets placed, the Bolt is level 3 and damaged',st['n']==2 and st['lvl']==3 and st['hp']<st['max'],st)

        # ---- keys: keyboard G, no pad button by default (remappable), a touch button, in the settings lists
        k=await ev("""()=>{const D=__DH;return{kb:D.KB.lift,def:D.DEF_KB.lift,dup:Object.keys(D.KB).filter(a=>a!=='lift'&&D.KB[a]===D.KB.lift),acts:D.ACTS.includes('lift'),pacts:D.PACTS.includes('lift'),pb:D.PB.lift,
          pbu:(v=>new Set(v).size===v.length)(D.PACTS.map(a=>D.PB[a]).filter(i=>i>=0)),tb:!!document.getElementById('tbLift'),tba:(document.getElementById('tbLift')||{}).dataset.a,padk:D.PADK.includes('data-bag'),kl:D.KL('lift')}}""")
        check('lift key: G by default, free, rebindable (ACTS), no pad button by default but remappable (PACTS), touch button',k['kb']=='g' and k['def']=='g' and not k['dup'] and k['acts'] and k['pacts'] and k['pb']==-1 and k['pbu'] and k['tb'] and k['tba']=='lift' and k['padk'] and k['kl']=='G',k)

        # ---- pick up one: hover + G
        snap="""()=>{const D=__DH,st=Object.assign({},D.META.st);delete st.time;return JSON.stringify({ore:D.S.ore,own:D.S.owned,st,ach:D.META.ach,bp:D.S.blocksPlaced,q:D.S.quest})}"""
        s0=await ev(snap)
        r=await ev("""()=>{const D=__DH,t=D.turrets.find(x=>x.type==='bolt');window.__sv=JSON.stringify(D.sellValue(t));window.__t={lvl:t.lvl,m:t.m||null,hp:t.hp,spent:JSON.stringify(t.spent)};
          D.setModeRaw('play');D.S.hover=t;D.onPress(D.KB.lift);return{pl:!!(D.S.placing&&D.S.placing.bag),n:D.turrets.length,lvl:D.S.placing&&D.S.placing.lvl}}""")
        t=await ev(TOAST)
        check('pointing at a turret and pressing G lifts it and starts placing it',r['pl'] and r['n']==1 and r['lvl']==3,r)
        check('the toast says how to place it and how to cancel into Storage',t.startswith('Moving Bolt') and ('Store' in t) and 'Click' not in t,t)
        r=await ev(PLACE,10)
        r=await ev("""()=>{const D=__DH,t=D.turrets.find(x=>x.type==='bolt');return{lvl:t.lvl,m:t.m||null,hp:t.hp,spent:JSON.stringify(t.spent),sv:JSON.stringify(D.sellValue(t)),pl:D.S.placing,max:t.maxHp}}""")
        o=await ev("()=>window.__t");sv=await ev("()=>window.__sv")
        check('placed again: same level, mastery, health (not repaired) and spent ore',r['lvl']==o['lvl'] and r['m']==o['m'] and r['hp']==o['hp'] and r['spent']==o['spent'] and r['pl'] is None,[r,o])
        check('the sell value is the same as before',r['sv']==sv,[r['sv'],sv])
        s1=await ev(snap)
        check('moving a turret costs nothing and counts nothing (ore, owned, META.st, achievements, blocks, quest)',s0==s1,[s0,s1])

        # ---- cancel puts it in the bag; the Shop shows the bag; one click places it for free
        r=await ev("""()=>{const D=__DH,t=D.turrets.find(x=>x.type==='frost');D.liftTurret(t);D.cancelPlace();return{bag:D.S.bag.length,n:D.turrets.length,pl:D.S.placing}}""")
        t=await ev(TOAST)
        check('cancel puts the lifted turret into the bag',r['bag']==1 and r['n']==1 and r['pl'] is None,r)
        check('the cancel toast says it is stored',t=='Turret stored',t)
        r=await ev("""()=>{const D=__DH;D.openShop();const w=document.getElementById('bagW'),bt=w.querySelector('[data-bag="s:frost:1:"]'),all=w.querySelector('[data-bag="all"]');return{txt:w.innerText,bt:!!bt,dis:bt&&bt.disabled,all:!!all,badge:document.getElementById('sbDef').textContent,mode:D.mode}}""")
        check('the Shop shows Storage with the Frost turret, a Place label, the count and the Store All button',r['bt'] and not r['dis'] and r['all'] and 'Frost' in r['txt'] and 'PLACE' in r['txt'].upper() and 'Store All' in r['txt'] and 'STORAGE' in r['txt'] and '1 turret' in r['txt'] and '1 turrets' not in r['txt'],r)
        s0=await ev(snap)
        # identical turrets stack: one cell per type + level + mastery with the count; Place takes one of that stack
        r=await ev("""()=>{const D=__DH,b0=D.S.bag.slice(),mk=(t,l,m,hp)=>{const o={type:t,lvl:l,spent:Object.assign({},D.TDEF[t].base)};if(m)o.m=m;if(hp)o.hp=hp;return o};
          D.S.bag.push(mk('spike',1),mk('spike',1,0,3),mk('spike',1),mk('bolt',2),mk('bolt',3,'a'),mk('bolt',2),mk('frost',1));D.renderShop();
          const cells=[...document.querySelectorAll('#bagW .bagi')].map(e=>({k:e.dataset.bag,t:e.innerText.replace(/\\s+/g,' ')}));const keys=cells.map(c=>c.k);
          const pick=D.S.bag[D.bagPick('s:spike:1:')];const out={cells,uniq:new Set(keys).size===keys.length,keys,pickHp:pick.hp,badge:document.getElementById('sbDef').textContent,
          title:document.querySelector('#bagW .bagh').innerText};
          D.renderShop();out.same=[...document.querySelectorAll('#bagW .bagi')].map(e=>e.dataset.bag).join()===keys.join();D.S.bag=b0;D.renderShop();return out}""")
        c={x['k']:x['t'] for x in r['cells']}
        check('Storage stacks identical turrets: one cell per type, level and mastery, unique keys that survive a re-render, in Shop order (higher level first)',
              r['uniq'] and r['same'] and r['keys']==['s:bolt:3:a','s:bolt:2:','s:frost:1:','s:spike:1:'] and '×3' in c['s:spike:1:'] and '×2' in c['s:frost:1:'] and '×2' in c['s:bolt:2:'] and '×' not in c['s:bolt:3:a'] and 'Rapid Fire' in c['s:bolt:3:a'] and '8 turrets' in r['title'],r)
        check('Place takes the healthiest turret of a stack (a damaged one stays for later)',r['pickHp'] is None,r)
        await pg.click('#bagW [data-bag="s:frost:1:"]');await pg.wait_for_timeout(150)
        r=await ev("()=>{const D=__DH;return{mode:D.mode,pl:!!(D.S.placing&&D.S.placing.bag),bag:D.S.bag.length}}")
        check('clicking a bag turret closes the Shop and starts placing it',r['mode']=='play' and r['pl'] and r['bag']==0,r)
        sp=await ev("()=>{const D=__DH;D.FF||D.buildFF();const r=D.psGet();return r.spots.length}")
        check('placement spots are offered for a bag turret',sp>0,sp)
        await ev(PLACE,-9)
        s1=await ev(snap)
        check('placing from the bag is free (ore and owned unchanged)',s0==s1 and await ev("()=>__DH.turrets.length")==2,[s0,s1])

        # ---- t10 and the guide: re-placing does not count
        r=await ev("""()=>{const D=__DH;delete D.META.ach.t10;const cc=Math.floor((D.core.x+D.core.w/2)/20);const extra=[];for(let k=0;k<9;k++){const t=D.makeTurret('bolt',cc+14+k,5,1);D.turrets.push(t);extra.push(t)}
          const n=D.turrets.length;D.liftTurret(extra[0]);let ty=4;D.mouse.x=(cc+14)*20+10-D.cam.x;D.mouse.y=5*20+10-D.cam.y;D.tiles[6*D.W+cc+14]=D.tiles[6*D.W+cc+14]||3;D.tryPlace();
          const out={n,after:D.turrets.length,t10:!!D.META.ach.t10};for(const t of extra){const i=D.turrets.indexOf(t);if(i>=0)D.turrets.splice(i,1)}const back=D.turrets.filter(t=>t.tx>=cc+14&&t.ty===5);for(const t of back)D.turrets.splice(D.turrets.indexOf(t),1);return out}""")
        check('re-placing a bag turret never unlocks the 10-turret achievement',r['n']==11 and r['after']==11 and not r['t10'],r)
        r=await ev("""()=>{const D=__DH;D.gdStart();const g=D.GD;const it=g?JSON.stringify(g.it.map(x=>x.d)):'';const t=D.turrets[0];if(D.mode==='shop')D.closeShop(true);D.liftTurret(t);const gd=D.GD;D.cancelPlace();D.bagPlace(D.S.bag.length-1);D.mouse.x=t.x+10-D.cam.x;D.mouse.y=t.y+10-D.cam.y;D.tryPlace();return{had:!!g,gd:gd,n:D.turrets.length}}""")
        check('picking up a turret ends the shopping-list guide (no guide step counted)',r['gd'] is None and r['n']==2,r)

        # ---- rearrange all
        r=await ev("""()=>{const D=__DH,W=D.W,cc=Math.floor((D.core.x+D.core.w/2)/20);const out=[];
          D.S.ore.b=40;D.P.useCd=0;const sty=[0,1,2,3,4,5,6];let y0=0;while(!D.tiles[(y0+1)*W+cc+16])y0++;
          D.P.x=(cc+17)*20;D.P.y=(y0-8)*20;
          for(let s=0;s<sty.length;s++)for(let h=0;h<2;h++){const tx=cc+12+s,ty=y0-6-h;D.S.bst=s;D.P.useCd=0;D.P.x=tx*20-60;D.placeBlock({x:tx*20+10,y:ty*20+10})}
          for(let h=0;h<4;h++){const tx=cc-14,ty=y0-h;D.tiles[ty*W+tx]=8;D.markDirty(tx,ty)}
          if(!D.torches.size){D.torches.add((y0-3)*W+cc+3)}
          return{b:D.S.ore.b,placed:D.S.blocksPlaced}}""")
        await ev("()=>{const D=__DH;if(D.S.deco&&!D.S.deco.plot&&D.addPlot)try{D.addPlot()}catch(e){}}")
        pre=await ev("""()=>{const D=__DH;let nb=0;const nat=[];for(let i=0;i<D.tiles.length;i++){if(D.isBuilt(D.tiles[i]))nb++;}
          window.__pre={tiles:Array.from(D.tiles),torches:[...D.torches].sort().join(),deco:JSON.stringify(D.S.deco),farm:JSON.stringify(D.S.farm),core:JSON.stringify({x:D.core.x,y:D.core.y,hp:D.core.hp}),portal:JSON.stringify(D.S.portal),b:D.S.ore.b,tv:D.TVER,turrets:D.turrets.map(t=>JSON.stringify({type:t.type,lvl:t.lvl,m:t.m||null,hp:t.hp,spent:t.spent}))};
          D.buildFF();window.__ff=Array.from(D.FF);return{nb,nt:D.turrets.length,b:D.S.ore.b}}""")
        check('a base with turrets and built blocks of every style',pre['nb']>=10 and pre['nt']==2,pre)
        await ev("()=>{const D=__DH;D.openShop()}")
        await pg.click('#bagW [data-bag="all"]');await pg.wait_for_timeout(150)
        a=await ev("()=>({mode:__DH.mode,t:document.getElementById('askS').textContent,no:document.activeElement&&document.activeElement.id,red:document.getElementById('askYes').classList.contains('danger')})")
        check('Store All asks first, naming the turrets and blocks in plain words, not as a danger',a['mode']=='ask' and a['t']==f"2 turrets go to Storage. You get {pre['nb']} Blocks back. Turrets keep their level and can be placed again for free." and not a['red'],a)
        await ev("()=>{document.getElementById('askNo').click()}");await pg.wait_for_timeout(100)
        check('Cancel changes nothing',await ev("()=>__DH.turrets.length")==2 and await ev("()=>__DH.mode")=='shop')
        # a JS click here: a mouse click can land late, after Store All moved the Storage panel, and hit a PLACE button
        await ev("()=>document.querySelector('#bagW [data-bag=\"all\"]').click()");await pg.wait_for_timeout(150)
        await ev("()=>{document.getElementById('askYes').click()}");await pg.wait_for_timeout(150)
        # the base was dug, so a second dialog offers Restore Ground (tests/fill.py); Cancel keeps the natural tiles as they are here
        fo=await ev("()=>({mode:__DH.mode,t:document.getElementById('askT').textContent,n:__DH.fillPlan().n})")
        check('after Store All a second dialog offers Restore Ground when ground was dug',(fo['mode']=='ask' and fo['t'].startswith('Restore ')) if fo['n'] else fo['mode']=='shop',fo)
        await ev("()=>{if(__DH.mode==='ask')document.getElementById('askNo').click()}");await pg.wait_for_timeout(100)
        r=await ev("""()=>{const D=__DH,p=window.__pre;let nat=0,left=0;for(let i=0;i<D.tiles.length;i++){if(D.isBuilt(D.tiles[i]))left++;if(!D.isBuilt(p.tiles[i])&&p.tiles[i]!==D.tiles[i])nat++;else if(D.isBuilt(p.tiles[i])&&D.tiles[i]!==0)nat++}
          return{mode:D.mode,nt:D.turrets.length,bag:D.S.bag.map(o=>JSON.stringify({type:o.type,lvl:o.lvl,m:o.m||null,hp:o.hp,spent:o.spent})),b:D.S.ore.b,left,nat,
           torches:[...D.torches].sort().join()===p.torches,deco:JSON.stringify(D.S.deco)===p.deco,farm:JSON.stringify(D.S.farm)===p.farm,core:JSON.stringify({x:D.core.x,y:D.core.y,hp:D.core.hp})===p.core,portal:JSON.stringify(D.S.portal)===p.portal,dirty:D.ffDirty,tv:D.TVER>p.tv,html:document.getElementById('bagW').innerText}}""")
        pret=await ev("()=>window.__pre.turrets")
        check('every turret is in the bag, as it was',r['nt']==0 and sorted(r['bag'])==sorted(pret),[r['bag'],pret])
        check('every built block is gone and refunded exactly',r['left']==0 and r['b']==pre['b']+pre['nb'],[r['b'],pre])
        check('natural tiles, torches, village/farm decorations, the Core and the portal are untouched',r['nat']==0 and r['torches'] and r['deco'] and r['farm'] and r['core'] and r['portal'],r)
        check('the flow field is marked for a rebuild (tiles changed)',r['dirty'] and r['tv'],r)
        ff=await ev("()=>{const D=__DH;D.buildFF();const a=window.__ff;let d=0;for(let i=0;i<a.length;i++)if(a[i]!==D.FF[i])d++;return d}")
        check('after the rebuild the flow field differs where the walls were',ff>0,ff)
        check('back in the Shop, the bag lists both turrets',r['mode']=='shop' and len(re.findall(r'\bPLACE\b',r['html']))==2 and '2 turrets' in r['html'],r['html'])
        t=await ev(TOAST)
        check('a toast says how many turrets and blocks were stored',t==f"Stored: 2 turrets · Returned: {pre['nb']} blocks",t)
        r=await ev("""()=>{const D=__DH;D.closeShop();const cc=Math.floor((D.core.x+D.core.w/2)/20);let y0=0;while(!D.tiles[(y0+1)*D.W+cc+16])y0++;const bp=D.S.blocksPlaced,b=D.S.ore.b;D.S.bst=0;D.P.useCd=0;D.P.x=(cc+16)*20-60;D.P.y=(y0-8)*20;D.placeBlock({x:(cc+16)*20+10,y:(y0-5)*20+10});return{bp:D.S.blocksPlaced-bp,b:b-D.S.ore.b}}""")
        check('a Block given back by Rearrange all counts like any Block when placed again (same as pickaxe mining)',r['bp']==1 and r['b']==1,r)
        r=await ev("()=>{const D=__DH;D.rebuildAll();const n=D.S.bag.length;D.turrets.length;return{n,none:D.rbCount()}}")
        t=await ev(TOAST)
        check('with blocks only, the toast names only the blocks (no "0 turrets")',t=="Returned: 1 block",t)
        await ev("()=>{__DH.rebuildAsk()}");t=await ev(TOAST)
        check('with nothing left, Rearrange all just says so',await ev("()=>__DH.mode")=='play' and 'Nothing' in t,t)

        # ---- save and load with the bag (and a bag turret waiting to be placed)
        r=await ev("""()=>{const D=__DH;const b0=JSON.stringify(D.S.bag);D.bagPlace(0);D.save();const raw=JSON.parse(localStorage.getItem('deephold_save'));D.setModeRaw('menu');D.load('cz');D.setModeRaw('play');
          return{saved:raw.S.bag.length,b0:JSON.parse(b0).length,now:D.S.bag.length,same:JSON.stringify(D.S.bag.slice().sort((a,b)=>a.type<b.type?-1:1))===JSON.stringify(JSON.parse(b0).sort((a,b)=>a.type<b.type?-1:1)),pl:D.S.placing}}""")
        check('a save made while placing a bag turret keeps it in the bag; load restores the bag exactly',r['saved']==r['b0'] and r['now']==r['b0'] and r['same'] and r['pl'] is None,r)
        r=await ev("""()=>{const D=__DH;D.save();const raw=JSON.parse(localStorage.getItem('deephold_save'));delete raw.S.bag;localStorage.setItem('deephold_save',JSON.stringify(raw));D.setModeRaw('menu');const ok=D.load('cz');D.setModeRaw('play');return{ok,bag:D.S.bag}}""")
        check('an old save without a bag loads with an empty bag',r['ok'] and r['bag']==[],r)
        r=await ev("""()=>{const D=__DH;return D.bagFix([{type:'bolt',lvl:9,hp:'x',m:'zz'},{type:'nope'},null,{type:'frost',lvl:2,spent:{c:30},hp:40,m:'a'}])}""")
        r2=await ev("()=>__DH.bagFix([{type:'bolt',lvl:1,spent:{},hp:70,f:1}])[0]")
        check('bagFix keeps an empty spent (the free starting Bolt still sells for nothing)',r2['spent']=={} and r2.get('f')==1,r2)
        check('bagFix repairs bad bag entries',len(r)==2 and r[0]['lvl']==3 and 'hp' not in r[0] and 'm' not in r[0] and r[1]['hp']==40,r)

        # ---- briefing: bag turrets are not defense and get a line
        r=await ev("""()=>{const D=__DH;D.S.bag=[];const t=D.makeTurret('bolt',Math.floor((D.core.x+D.core.w/2)/20)+6,D.surf[Math.floor((D.core.x+D.core.w/2)/20)+6]-1,1);D.turrets.push(t);D.ADVC=null;const a=D.advGet(true).dps;
          D.liftTurret(t);D.cancelPlace();D.ADVC=null;const ad=D.advGet(true),b=ad.dps,recs=D.advRecs(ad,D.slPlan()).map(x=>x.t);return{a,b,recs,bag:D.S.bag.length}}""")
        check('the briefing does not count bag turrets as defense',r['b']<r['a'],r)
        check('the briefing names the stored turrets and the Shop key',any(x=='Storage has 1 turret not placed yet. Open the Shop (B) to place them for free.' for x in r['recs']),r['recs'])

        # ---- the shopping list counts bag turrets as standing: it never says to buy what the bag holds
        r=await ev("""()=>{const D=__DH;D.S.bag=[];D.turrets.length=0;Object.assign(D.S.ore,{c:300,i:200,x:20});const cc=Math.floor((D.core.x+D.core.w/2)/20);
          for(const dx of [5,7,-5,-7]){D.buy('t:bolt');let ty=0;while(!D.tiles[(ty+1)*D.W+cc+dx])ty++;D.mouse.x=(cc+dx)*20+10-D.cam.x;D.mouse.y=ty*20+10-D.cam.y;D.tryPlace()}
          const g=p=>p.groups.map(x=>x.id+'x'+x.n).join(' ');const p1=g(D.advPlan());D.rebuildAll();const p2=D.advPlan(),sl=D.slPlan();
          const recs=D.advRecs(D.advGet(true),sl).map(x=>x.t);const out={bag:D.S.bag.length,p1,p2:g(p2),sl:sl?g(sl):'',recs};D.S.bag=[];return out}""")
        check('with 4 Bolts in the bag the shopping list is the same as with them placed (no extra Bolts to buy)',r['bag']==4 and r['p1']==r['p2']==r['sl'],r)
        check('the briefing names the 4 stored turrets',any(x.startswith('Storage has 4 turrets not placed') for x in r['recs']),r['recs'])
        # ---- the free starting Bolt (spent {}) still sells for nothing after the bag and a save/reload
        r=await ev("""()=>{const D=__DH;const cc=Math.floor((D.core.x+D.core.w/2)/20)+5;let ty=0;while(!D.tiles[(ty+1)*D.W+cc])ty++;const t=Object.assign(D.makeTurret('bolt',cc,ty,1,{}),{free:true});D.turrets.push(t);
          D.setModeRaw('play');D.liftTurret(t);D.cancelPlace();D.save();D.setModeRaw('menu');D.load('cz');D.setModeRaw('play');const it=JSON.stringify(D.S.bag[D.S.bag.length-1]);D.bagPlace(D.S.bag.length-1);
          D.mouse.x=cc*20+10-D.cam.x;D.mouse.y=ty*20+10-D.cam.y;D.tryPlace();const n=D.turrets[D.turrets.length-1];const ore=JSON.stringify(D.S.ore);D.S.hover=n;D.onPress(D.KB.sell);return{it,free:!!n.free,same:JSON.stringify(D.S.ore)===ore,gone:!D.turrets.includes(n)}}""")
        check('the free starting Bolt keeps spent {} through the bag and a reload, and selling it pays nothing',r['free'] and r['same'] and r['gone'] and '"spent":{}' in r['it'],r)
        await ev("()=>{const D=__DH;D.S.bag=[{type:'bolt',lvl:1,spent:{c:8},hp:70}]}")

        # ---- night: refused with a toast, the bag stays
        r=await ev("""()=>{const D=__DH;D.setModeRaw('play');D.startNight();const t=D.turrets[0]||D.makeTurret('bolt',5,5,1);if(!D.turrets.length)D.turrets.push(t);D.S.hover=t;D.onPress(D.KB.lift);const tl=document.getElementById('toast').textContent;
          const ra=D.rebuildAll();return{phase:D.S.phase,pl:D.S.placing,tl,ra,bag:D.S.bag.length,n:D.turrets.length}}""")
        check('at night pick-up is refused with a toast and Rearrange all does nothing; the bag stays',r['phase']=='night' and r['pl'] is None and r['tl']=='Only available during the day' and r['ra'] is None and r['bag']==1,r)
        r=await ev("()=>{const D=__DH;const ok=D.bagPlace(0);return{ok,pl:D.S.placing,bag:D.S.bag.length}}")
        check('at night placing from the bag is refused too (day only)',r['ok'] is False and r['pl'] is None and r['bag']==1,r)
        tip=await ev("()=>{const D=__DH;D.openShop();const s=document.getElementById('bagW').innerText,all=document.querySelector('#bagW [data-bag=\"all\"]').disabled;D.closeShop();return{s,all}}")
        check('in the Shop at night Store All is off and says why',tip['all'] and 'Only available during the day' in tip['s'],tip)

        # ---- dawn repairs bag turrets like placed ones
        r=await ev("()=>{const D=__DH;D.S.bag[0].hp=5;D.endNight();const o=D.S.bag[0];D.bagPlace(0);const cc=Math.floor((D.core.x+D.core.w/2)/20)+9;let ty=0;while(ty<D.H-1&&!D.tiles[(ty+1)*D.W+cc])ty++;D.mouse.x=cc*20+10-D.cam.x;D.mouse.y=ty*20+10-D.cam.y;D.tryPlace();const t=D.turrets[D.turrets.length-1];return{phase:D.S.phase,hp:o.hp===undefined,full:t.hp===t.maxHp}}")
        check('at dawn bag turrets are repaired like placed turrets (nothing lost by leaving them in the bag)',r['phase']=='day' and r['hp'] and r['full'],r)
        # ---- a turret held when the night starts goes back into the bag
        r=await ev("()=>{const D=__DH;D.setModeRaw('play');D.S.bag=[];const t=D.turrets[D.turrets.length-1];D.liftTurret(t);const pre=D.advRecs(D.advGet(true),null).map(x=>x.t);D.startNight();const tl=document.getElementById('toast').textContent+' '+D.TQ.map(x=>x.t||x).join(' ');return{pre,pl:D.S.placing,bag:D.S.bag.length,phase:D.S.phase,tl}}")
        check('the briefing counts a turret being placed from the bag',any(x.startswith('Storage has 1 turret not placed') for x in r['pre']),r['pre'])
        check('a turret held at night start goes back into the bag (not placed at night)',r['pl'] is None and r['bag']==1 and r['phase']=='night',r)
        await ev("()=>{const D=__DH;D.endNight();D.setModeRaw('play')}")

        # ---- tutorial refusal
        r=await ev("()=>{const D=__DH,o=D.S.tut;D.S.tut=2;const a=D.rbOk(true),w=D.rbWhy();D.S.tut=o;return{a,w}}")
        check('not in the tutorial',not r['a'] and r['w']=='rb_tut',r)

        # ---- pad (D-pad left) and touch button
        await ev("""()=>{const D=__DH;D.setModeRaw('menu');localStorage.removeItem('deephold_save');D.META.sel.mode='cozy';D.start(778,'m');D.S.tip=null;D.TQ.length=0;Object.assign(D.S.ore,{c:999,i:999,x:99})}""")
        await ev("()=>__DH.buy('t:bolt')");await ev(PLACE,6)
        await ev("""()=>{window.__gp={id:'Mock Xbox Controller',connected:true,axes:[0,0,0,0],buttons:Array.from({length:17},()=>({pressed:false,value:0}))};navigator.getGamepads=()=>[window.__gp]}""")
        r=await ev("""()=>{const D=__DH;D.setModeRaw('play');D.S.hover=null;D.pollPad();const g=window.__gp.buttons;g[14].pressed=true;g[14].value=1;D.pollPad();const l=D.PAD.ax;g[14].pressed=false;g[14].value=0;g[15].pressed=true;g[15].value=1;D.pollPad();const rr=D.PAD.ax;g[15].pressed=false;g[15].value=0;D.pollPad();
          D.S.hover=D.turrets[0];g[14].pressed=true;g[14].value=1;D.pollPad();g[14].pressed=false;g[14].value=0;D.pollPad();return{l,r:rr,n:D.turrets.length,pl:!!D.S.placing,kl:D.KL('lift'),none:D.L[D.LANG].pad_none}}""")
        check('by default the D-pad walks both ways and no pad button picks up a turret; {K_lift} names the setting',r['l']==-1 and r['r']==1 and r['n']==1 and not r['pl'] and r['kl']==r['none'],r)
        r=await ev("""()=>{const D=__DH;D.setPad('lift',3);const a={lift:D.PB.lift,shop:D.PB.shop};D.padReset();D.setModeRaw('play');return{a,lift:D.PB.lift}}""")
        check('remapping lift onto a used button gives that action a free button (never none); reset = none again',r['a']['lift']==3 and r['a']['shop']>=0 and r['a']['shop']!=3 and r['lift']==-1,r)
        r=await ev("""()=>{const D=__DH;D.setPad('lift',14);D.setModeRaw('play');D.pollPad();D.S.hover=D.turrets[0];window.__gp.buttons[14].pressed=true;window.__gp.buttons[14].value=1;D.pollPad();window.__gp.buttons[14].pressed=false;window.__gp.buttons[14].value=0;D.pollPad();
          return{pl:!!(D.S.placing&&D.S.placing.bag),n:D.turrets.length,kl:D.KL('lift')}}""")
        check('a pad button set for lift (D-pad left) picks up the pointed turret; labels follow the pad',r['pl'] and r['n']==0 and r['kl']=='D-PAD ←',r)
        await ev("()=>{__DH.padReset();__DH.setModeRaw('play')}")
        r=await ev("""()=>{const D=__DH;D.cancelPlace();D.bagPlace(0);const t=D.S.placing;return !!t}""")
        await ev(PLACE,6)
        r=await ev("""()=>{const D=__DH;D.setDev('kb');D.S.hover=D.turrets[0];D.touchLabels();const b=document.getElementById('tbLift');b.dispatchEvent(new Event('touchstart',{cancelable:true}));return{pl:!!(D.S.placing&&D.S.placing.bag),txt:b.textContent}}""")
        check('the touch button picks up the turret and shows the key',r['pl'] and r['txt']=='G',r)
        await ev("()=>{__DH.cancelPlace()}")

        # ---- away: refused
        r=await ev("""()=>{const D=__DH;D.bagPlace(0);await0=0;return 1}""".replace('await0=0;',''))
        await ev(PLACE,6)
        r=await ev("""()=>{const D=__DH;D.S.day=12;D.tick(75);D.villageDawn();const ok=D.owTravel(0);D.setModeRaw('play');const w=D.rbWhy(),ra=D.rebuildAll(),bp=D.bagPlace(0);D.S.bag.push({type:'bolt',lvl:1,spent:{c:8}});const bp2=D.bagPlace(0);const out={ok,away:!!D.AWAY,w,ra,bp2};D.S.bag.pop();D.owHome();return out}""")
        check('in another world pick-up, Rearrange all and placing from the bag are refused',(not r['ok'] and not r['away']) or (r['w']=='rb_away' and r['ra'] is None and r['bp2'] is False),r)

        # ---- old pad map that already uses D-pad left, old key map that uses G
        await ev("()=>{__DH.setModeRaw('menu');localStorage.setItem('deephold_set',JSON.stringify({pb:{jump:0,shop:3,swap:2,recall:1,map:8,night:14,talk:10,journal:11,up:13},kb:{photo:'g',map:'v'}}))}")
        await pg.reload();await pg.wait_for_timeout(500)
        r=await ev("()=>{const D=__DH;return{night:D.PB.night,lift:D.PB.lift,uniq:(v=>new Set(v).size===v.length)(D.PACTS.map(a=>D.PB[a]).filter(i=>i>=0)),kl:D.KB.lift,ph:D.KB.photo,dup:Object.keys(D.KB).filter(a=>a!=='lift'&&D.KB[a]===D.KB.lift)}}")
        check('an old pad map keeps its buttons (lift none); an old key map on G and V gets a free key for lift',r['night']==14 and r['lift']==-1 and r['uniq'] and r['kl'] not in ('g','v','') and not r['dup'] and r['ph']=='g',r)

        # ---- discoverability: one-time hint, help screen, day tip, Storage explainer
        HK="()=>__DH.S.tip&&__DH.S.tip.k"
        NEWG="""(seed)=>{const D=__DH;D.setModeRaw('menu');localStorage.removeItem('deephold_save');D.META.sel.mode='cozy';D.start(seed,'m');D.S.tip=null;D.TQ.length=0;D.S.mined=3;Object.assign(D.S.ore,{c:5000,i:5000,x:500});D.setModeRaw('play')}"""
        PUT="""(n)=>{const D=__DH,cc=Math.floor((D.core.x+D.core.w/2)/20);let k=0;for(const dx of [5,-5,7,-7,9,-9,11,-11]){if(k>=n)break;let ty=0;while(ty<D.H-1&&!D.tiles[(ty+1)*D.W+cc+dx])ty++;if(D.validTurretCell&&!D.validTurretCell(cc+dx,ty))continue;D.turrets.push(D.makeTurret('bolt',cc+dx,ty,1));k++}return D.turrets.length}"""
        # each case runs in one evaluate and leaves the game at the end (the live frame loop would run the hint check too)
        CASE="""([seed,n,pre,t,post])=>{const D=__DH;D.setModeRaw('menu');localStorage.removeItem('deephold_save');D.META.sel.mode='cozy';D.start(seed,'m');D.S.tip=null;D.TQ.length=0;D.S.mined=3;Object.assign(D.S.ore,{c:5000,i:5000,x:500});D.setModeRaw('play');
          const cc=Math.floor((D.core.x+D.core.w/2)/20);let k=0;for(const dx of [5,-5,7,-7,9,-9,11,-11]){if(k>=n)break;let ty=0;while(ty<D.H-1&&!D.tiles[(ty+1)*D.W+cc+dx])ty++;D.turrets.push(D.makeTurret('bolt',cc+dx,ty,1));k++}
          if(pre)(new Function('D',pre))(D);D.S.tip=null;D.tick(t);const o={k:D.S.tip&&D.S.tip.k,n:D.turrets.length,seen:!!D.META.hint.move,phase:D.S.phase};if(post)(new Function('D',post))(D);
          if(o.k!=='hn_move')D.setModeRaw('menu');return o}"""
        LEAVE="()=>{const t=document.getElementById('qText').textContent;__DH.setModeRaw('menu');return t}"
        await ev("()=>{const D=__DH;D.setModeRaw('menu');D.META.hint={};D.META.st.nights=0;delete D.SET.hints;D.padReset();D.setDev('kb')}")
        kl=await ev("()=>__DH.KL('lift')")
        a=await ev(CASE,[801,3,'',30*30,'']);c=await ev(CASE,[801,4,'',30*30,'']);await pg.wait_for_timeout(350);txt=await ev(LEAVE)
        saved=await ev("()=>JSON.parse(localStorage.getItem('deephold_meta')).hint||{}")
        check('move hint: not with 3 turrets, shown once the 4th stands (day, home), saved in META.hint',a['n']==3 and a['k']!='hn_move' and not a['seen'] and c['k']=='hn_move' and saved.get('move')==1,[a,c,saved])
        check('move hint text names the key, Store All and the Shop key',txt.startswith('Want a new layout?') and f' {kl} ' in txt and 'Store All' in txt and '{K_' not in txt,txt)
        e=await ev(CASE,[802,4,'',30*30,'']);early=await ev(CASE,[802,6,"D.META.hint={shop:1,dig:1,ore:1,night:1}",30*10,''])
        check('move hint: never again once META.hint has it; not before 20 s of day',e['k']!='hn_move' and early['k']!='hn_move' and not early['seen'],[e,early])
        offs={}
        base="D.META.hint={shop:1,dig:1,ore:1,night:1};"
        offs['setting']=await ev(CASE,[803,5,base+"D.SET.hints=false",30*40,"delete D.SET.hints"])
        offs['tut']=await ev(CASE,[804,5,base+"D.S.tut=2",30*40,"D.S.tut=-1"])
        offs['night']=await ev(CASE,[805,5,base+"D.startNight(false);D.enemies.length=0;D.S.spawnQ=[{type:'crawler',side:1,gap:99}];D.S.spawnT=99",30*30,''])
        offs['bag']=await ev(CASE,[806,5,base+"D.S.bag=[{type:'bolt',lvl:1,spent:{c:8}}]",30*40,"D.S.bag=[]"])
        offs['peace_ok']=await ev(CASE,[808,5,base+"D.S.peace=true",30*30,"D.S.peace=false"])
        # a shopping-list guide on a turret-upgrade line hides the tip panel (gdHud: .quest.psoff): no hint then, a shown one waits
        GDUP="D.gdStart();if(D.mode!=='play')D.closeShop(true);const g=D.GD;if(g)g.it[g.i]={id:'up:bolt',kind:'up',k:'bolt',n:2,l:2,c:{c:1},d:0};"
        gq=await ev("""([seed,pre])=>{const D=__DH;D.setModeRaw('menu');localStorage.removeItem('deephold_save');D.META.sel.mode='cozy';D.start(seed,'m');D.S.tip=null;D.TQ.length=0;D.S.mined=3;Object.assign(D.S.ore,{c:5000,i:5000,x:500});D.setModeRaw('play');
          const cc=Math.floor((D.core.x+D.core.w/2)/20);let k=0;for(const dx of [5,-5,7,-7,9,-9]){let ty=0;while(ty<D.H-1&&!D.tiles[(ty+1)*D.W+cc+dx])ty++;D.turrets.push(D.makeTurret('bolt',cc+dx,ty,1));k++}
          (new Function('D',pre))(D);D.S.tip=null;D.tick(30*30);const o={cur:D.gdCur()&&D.gdCur().kind,k:D.S.tip&&D.S.tip.k,seen:!!D.META.hint.move};
          D.S.tip={k:'hn_move',life:12,max:12,h:'move'};D.tick(30*20);o.wait=D.S.tip&&D.S.tip.k==='hn_move'?D.S.tip.life:0;D.S.tip=null;D.gdEnd();D.tick(30*2);o.after=D.S.tip&&D.S.tip.k;o.seenAfter=!!D.META.hint.move;D.setModeRaw('menu');return o}""",[810,base+GDUP])
        check('move hint: not while a guide upgrade card hides the tip panel; a shown hint waits; it comes once the guide ends',gq['cur']=='up' and gq['k']!='hn_move' and not gq['seen'] and gq['wait']==12 and gq['after']=='hn_move' and gq['seenAfter'],gq)
        check('move hint: not with Settings > Hints off, in the tutorial, at night or when Storage is already used',all(offs[x]['k']!='hn_move' and not offs[x]['seen'] for x in ['setting','tut','night','bag']) and offs['night']['phase']=='night',offs)
        await ev("()=>__DH.setModeRaw('menu')")
        check('move hint shows in Peaceful too when turrets stand',offs['peace_ok']['k']=='hn_move',offs['peace_ok'])
        v=await ev(CASE,[807,5,base+"D.META.st.nights=30",30*30,"D.META.st.nights=0"])
        await ev("()=>__DH.setModeRaw('menu')")
        check('move hint is new to everyone: shown for veterans too (other hints stay off for them)',v['k']=='hn_move',v)
        r=await ev("()=>{const D=__DH;return D.HINTS.filter(x=>x.all).map(x=>x.id)}")
        check('only the move hint ignores the veteran limit',r==['move'],r)
        await ev("()=>{const D=__DH;D.META.sel.mode='cozy';D.start(809,'m');D.S.tip=null;D.TQ.length=0;D.setModeRaw('play');const cc=Math.floor((D.core.x+D.core.w/2)/20);for(const dx of [5,-5]){let ty=0;while(ty<D.H-1&&!D.tiles[(ty+1)*D.W+cc+dx])ty++;D.turrets.push(D.makeTurret('bolt',cc+dx,ty,1))}}")
        # help screen (? / H): Move with its key, the Store All line; not on the first-game intro
        r=await ev("""()=>{const D=__DH;D.setModeRaw('play');D.onPress(D.KB.help);const ik=document.getElementById('ikeys').innerText,im=document.getElementById('iMove'),o={mode:D.mode,ik,im:im.innerText,vis:!im.classList.contains('hidden')&&im.offsetParent!==null};
          document.getElementById('introGo').click();D.setDev('pad');D.onPress(D.KB.help);o.padIk=document.getElementById('ikeys').innerText;o.padIm=document.getElementById('iMove').innerText;document.getElementById('introGo').click();D.setDev('kb');D.openIntro(false);o.introVis=!document.getElementById('iMove').classList.contains('hidden');o.introIk=document.getElementById('ikeys').innerText;D.setModeRaw('play');return o}""")
        check('help screen lists Move turret with its key and explains Store All',r['mode']=='intro' and f'{kl} Move turret' in r['ik'].replace('\n',' ') and r['vis'] and 'Store All' in r['im'] and f' {kl} ' in r['im'],r)
        check('help screen on a pad with no Move button: no chip, the line says where to set one',('Move turret' not in r['padIk']) and 'Settings > Gamepad' in r['padIm'],r)
        check('the first-game intro does not show the Move line',not r['introVis'] and 'Move turret' not in r['introIk'],r)
        # day tip about Store All
        r=await ev("()=>{const D=__DH;D.S.tip=null;D.showTip(11);const k=D.S.tip&&D.S.tip.k;return{tips:D.TIPS,k,t:D.L.en.tp_11}}")
        check('a day tip (tp_11) tells about Store All',r['k']=='tp_11' and 11 in r['tips'] and 'Store All' in r['t'],r)
        # Storage panel: empty with turrets standing -> explainer; nothing placed -> the old line
        r=await ev("""()=>{const D=__DH;D.S.bag=[];D.openShop();const a=document.querySelector('#bagW .bagn').innerText,all=!!document.querySelector('#bagW [data-bag="all"]');D.closeShop();const keep=D.turrets.splice(0);D.openShop();const b=document.querySelector('#bagW .bagn').innerText;D.closeShop();D.turrets.push(...keep);D.setModeRaw('play');return{a,b,all}}""")
        check('empty Storage with turrets standing explains Move and Store All next to the button',r['all'] and r['a']==f'Storage is empty. Point at a turret and press {kl} to move it, or use Store All.' and r['b']=='Storage is empty. Turrets you move or store will appear here.',r)
        # fit: the hint box and the help line at 844x390 in the longest languages
        await pg.set_viewport_size({'width':844,'height':390})
        for lang in ['de','ru','ja','es']:
            r=await ev("""(lang)=>{const D=__DH;D.setLang(lang);D.setModeRaw('play');D.S.tip={k:'hn_move',life:12,max:12,h:'move'};D.tick(2);return 1}""",lang);await pg.wait_for_timeout(350)
            r=await ev("""()=>{const W=innerWidth,H=innerHeight,o=[];const q=document.getElementById('quest'),b=q.getBoundingClientRect();if(q.offsetParent!==null&&(b.left<-1||b.top<-1||b.right>W+1||b.bottom>H+1))o.push('quest:'+[b.left,b.top,b.right,b.bottom].map(Math.round));
              const D=__DH;D.onPress(D.KB.help);const c=document.querySelector('#intro .mcard'),cb=c.getBoundingClientRect();if(cb.right>W+1||cb.left<-1||cb.bottom>H+1)o.push('help:'+[cb.left,cb.top,cb.right,cb.bottom].map(Math.round));
              for(const el of document.querySelectorAll('#iMove,#ikeys span')){const q2=el.getBoundingClientRect();if(q2.right>cb.right+1||q2.left<cb.left-1)o.push('wide:'+el.id)}const mv=document.getElementById('iMove').getBoundingClientRect();if(mv.top<cb.top-1||mv.bottom>Math.min(cb.bottom,H)+1)o.push('below:'+[mv.top,mv.bottom].map(Math.round));
              document.getElementById('introGo').click();return{o,sw:document.documentElement.scrollWidth<=W}}""")
            check(f'move hint and help line fit at 844x390 in {lang} (help line visible without scrolling)',r['o']==[] and r['sw'],r)
        await ev("()=>{__DH.setLang('en')}")
        await pg.set_viewport_size({'width':1280,'height':760})

        # ---- Store All right in the game (ALFA: "harusnya ada tombolnya langsung di gamenya"): key T and a HUD chip by MAP and ?
        await pg.set_viewport_size({'width':1280,'height':760})
        await ev("()=>{const D=__DH;D.setLang('en');D.setDev('kb');D.padReset();D.setModeRaw('menu');localStorage.removeItem('deephold_save');D.META.sel.mode='cozy';D.start(790,'m');D.S.tip=null;D.TQ.length=0;D.S.bag=[];D.turrets.length=0;for(let i=0;i<D.tiles.length;i++)if(D.isBuilt(D.tiles[i]))D.tiles[i]=0;D.markDirty(1,1);D.setModeRaw('play')}")
        k=await ev("""()=>{const D=__DH;return{kb:D.KB.store,def:D.DEF_KB.store,dup:Object.keys(D.KB).filter(a=>a!=='store'&&D.KB[a]===D.KB.store),acts:D.ACTS.includes('store'),pacts:D.PACTS.includes('store'),pb:D.PB.store,kl:D.KL('store'),
          pbu:(v=>new Set(v).size===v.length)(D.PACTS.map(a=>D.PB[a]).filter(i=>i>=0)),row:[...document.querySelectorAll('#kgrid [data-kb]')].length}}""")
        check('store key: T by default, free, rebindable (ACTS), no pad button by default but remappable (PACTS)',k['kb']=='t' and k['def']=='t' and not k['dup'] and k['acts'] and k['pacts'] and k['pb']==-1 and k['pbu'] and k['kl']=='T',k)
        CHIP="()=>{const c=document.getElementById('storeChip');return{vis:!c.classList.contains('hidden')&&c.offsetParent!==null,txt:c.innerText.replace(/\\s+/g,' ').trim(),mode:__DH.mode}}"
        await pg.wait_for_timeout(400);c=await ev(CHIP)
        check('Store All chip hidden when nothing is built',not c['vis'],c)
        await ev("()=>{const D=__DH,cc=Math.floor((D.core.x+D.core.w/2)/20)+6;let ty=0;while(ty<D.H-1&&!D.tiles[(ty+1)*D.W+cc])ty++;D.turrets.push(D.makeTurret('bolt',cc,ty,1))}")
        await pg.wait_for_timeout(400);c=await ev(CHIP)
        check('Store All chip shown by day at home with a turret, with its key',c['vis'] and c['txt']=='STORE ALL T',c)
        await ev("()=>{const D=__DH;D.onPress(D.KB.store)}");await pg.wait_for_timeout(100)
        a=await ev("()=>({mode:__DH.mode,t:document.getElementById('askT').textContent,s:document.getElementById('askS').textContent})")
        check('pressing T by day at home opens the Store All dialog',a['mode']=='ask' and a['t']=='Store all turrets and blocks?' and '1 turret goes to Storage' in a['s'],a)
        await ev("()=>{document.getElementById('askNo').click()}");await pg.wait_for_timeout(100)
        r=await ev("()=>({mode:__DH.mode,n:__DH.turrets.length,bag:__DH.S.bag.length})")
        check('Cancel changes nothing',r=={'mode':'play','n':1,'bag':0},r)
        await pg.click('#storeChip');await pg.wait_for_timeout(150)
        check('clicking the chip opens the Store All dialog',await ev("()=>__DH.mode")=='ask')
        await ev("()=>{document.getElementById('askYes').click()}");await pg.wait_for_timeout(450)
        r=await ev("()=>({mode:__DH.mode,n:__DH.turrets.length,bag:__DH.S.bag.length})");c=await ev(CHIP)
        check('confirming stores everything and the chip hides (nothing left to store)',r=={'mode':'play','n':0,'bag':1} and not c['vis'],[r,c])
        await ev("()=>{const D=__DH,cc=Math.floor((D.core.x+D.core.w/2)/20)+8;let ty=0;while(ty<D.H-1&&!D.tiles[(ty+1)*D.W+cc])ty++;D.tiles[ty*D.W+cc]=D.BSTYLES[0][1];D.markDirty(cc,ty)}")
        await pg.wait_for_timeout(400);c=await ev(CHIP)
        check('a built block alone shows the chip',c['vis'],c)
        await ev("()=>{const D=__DH;D.S.tut=2}");await pg.wait_for_timeout(400);c=await ev(CHIP)
        await ev("()=>{const D=__DH;D.S.tut=-1;D.onPress(D.KB.store)}");m=await ev("()=>__DH.mode")
        check('hidden in the tutorial',not c['vis'],c)
        if m=='ask': await ev("()=>{document.getElementById('askNo').click()}")
        await ev("()=>{const D=__DH;D.setModeRaw('play');D.startNight()}");await pg.wait_for_timeout(400);c=await ev(CHIP)
        await ev("()=>{const D=__DH;D.onPress(D.KB.store)}");r=await ev("()=>({mode:__DH.mode,toast:document.getElementById('toast').textContent})")
        check('hidden at night; the key only says why',not c['vis'] and r['mode']=='play' and r['toast']=='Only available during the day',[c,r])
        await ev("()=>{const D=__DH;D.endNight();D.setModeRaw('play')}");await pg.wait_for_timeout(400);c=await ev(CHIP)
        check('shown again at dawn',c['vis'],c)
        r=await ev("()=>{const D=__DH;D.S.day=12;D.tick(75);D.villageDawn();const ok=D.owTravel(0);D.setModeRaw('play');return{ok,away:!!D.AWAY}}")
        await pg.wait_for_timeout(400);c=await ev(CHIP)
        check('hidden in another world',r['away'] and not c['vis'],[r,c])
        await ev("()=>{const D=__DH;D.owHome('quiet');D.setModeRaw('menu')}")
        # touch: the chip is a tap target, the key label is empty (like MAP)
        r=await ev("()=>{const D=__DH;D.setDev('touch');const k=document.getElementById('storeKey').textContent,kl=D.KL('store');D.setDev('kb');return{k,kl}}")
        check('on touch the chip shows no key letter; {K_store} reads the chip name',r['k']=='' and r['kl']=='STORE ALL',r)
        # pad: no Store All button by default -> no key label on the chip (no long "set one in Settings" text); a bound button shows its label
        r=await ev("""()=>{const D=__DH;D.padReset();D.setDev('pad');const k0=document.getElementById('storeKey').textContent;D.setPad('store',14);const k1=document.getElementById('storeKey').textContent;D.padReset();D.setDev('kb');return{k0,k1,kb:document.getElementById('storeKey').textContent}}""")
        check('on a pad the chip has no key label unless a Store All button is set; keyboard shows T',r['k0']=='' and r['k1'] not in ('','—') and 'Settings' not in r['k1'] and r['kb']=='T',r)
        # the move hint and help line per device: keyboard key; pad without a button -> the Shop route; touch -> the button named once
        r=await ev("""()=>{const D=__DH;D.setLang('en');D.setModeRaw('menu');localStorage.removeItem('deephold_save');D.META.sel.mode='cozy';D.start(792,'m');D.TQ.length=0;D.padReset();D.setModeRaw('play');const o={};
          for(const dev of ['kb','pad','touch']){D.setDev(dev);D.S.tip={k:'hn_move',life:12,max:12,h:'move'};D.tick(2);D.hud();o[dev]=document.getElementById('qText').innerText;D.onPress(D.KB.help);o[dev+'_i']=document.getElementById('iMove').innerText;document.getElementById('introGo').click();D.setModeRaw('play')}
          D.setDev('kb');D.S.tip=null;D.setModeRaw('menu');return o}""")
        check('move hint on keyboard: press T to Store All',' T to Store All' in r['kb'].replace('\n',' ') and '(T or in the Shop)' in r['kb_i'],r)
        check('move hint on a pad with no Store All button: points to the Shop, never to Settings for Store All',('in the Shop' in r['pad']) and 'Settings' not in r['pad'].split('Store All')[-1] and 'Store All in the Shop' in r['pad_i'],r)
        check('move hint on touch: names the STORE ALL button once',r['touch'].count('STORE ALL')==1 and 'Store All' not in r['touch'] and 'tap the STORE ALL button' in r['touch'] and r['touch_i'].count('STORE ALL')==1 and 'Store All' not in r['touch_i'],r)
        # fit: the chip never overlaps the phase panel; when the row is too wide with it, it hangs under the row (inside the screen)
        for vw,vh in [(844,390),(1280,720)]:
          await pg.set_viewport_size({'width':vw,'height':vh})
          for lang in ['de','ru','ja','pt','es','en']:
            await ev("""(l)=>{const D=__DH;D.setLang(l);D.setModeRaw('menu');localStorage.removeItem('deephold_save');D.META.sel.mode='cozy';D.start(791,'m');D.S.tip=null;D.TQ.length=0;const cc=Math.floor((D.core.x+D.core.w/2)/20)+6;let ty=0;while(ty<D.H-1&&!D.tiles[(ty+1)*D.W+cc])ty++;D.turrets.push(D.makeTurret('bolt',cc,ty,1));D.setModeRaw('play')}""",lang)
            await pg.wait_for_timeout(700)
            r=await ev("""()=>{const D=__DH;D.layoutHud();const R=e=>e.getBoundingClientRect(),c=R(document.getElementById('storeChip')),ph=R(document.getElementById('phase')),tr=R(document.querySelector('.panel.tr'));
              const ov=(a,b)=>a.left<b.right&&b.left<a.right&&a.top<b.bottom&&b.top<a.bottom;const o=[];if(ov(c,ph))o.push('chip/phase');if(ov(tr,ph))o.push('row/phase');if(c.right>innerWidth+1||c.bottom>innerHeight+1||c.left<0)o.push('out');
              const tl=R(document.getElementById('tl'));if(ov(c,tl))o.push('chip/tl');if(c.width<10)o.push('hidden');const sw=document.documentElement.scrollWidth<=innerWidth;D.setModeRaw('menu');return{o,sw,hang:document.querySelector('.panel.tr').classList.contains('hang')}}""")
            check(f'Store All chip fits at {vw}x{vh} in {lang} (hangs under the row: {r["hang"]})',r['o']==[] and r['sw'],r)
        await ev("()=>{__DH.setLang('en')}");await pg.set_viewport_size({'width':1280,'height':760})
        # old key maps: one that uses T gets a free key for store; one that uses G and T keeps both free
        await ev("()=>{localStorage.setItem('deephold_set',JSON.stringify({kb:{photo:'t'}}))}");await pg.reload();await pg.wait_for_timeout(500)
        a=await ev("()=>({s:__DH.KB.store,l:__DH.KB.lift,ph:__DH.KB.photo})")
        await ev("()=>{localStorage.setItem('deephold_set',JSON.stringify({kb:{photo:'g',map:'t'}}))}");await pg.reload();await pg.wait_for_timeout(500)
        b2=await ev("()=>{const D=__DH;return{s:D.KB.store,l:D.KB.lift,dup:Object.keys(D.KB).filter(a=>Object.keys(D.KB).some(x=>x!==a&&D.KB[x]===D.KB[a]))}}")
        check('old key maps on T (and G) get free keys for store (and lift), no duplicates',a=={'s':'v','l':'g','ph':'t'} and b2['s'] not in ('t','g','','v') and b2['l']=='v' and b2['dup']==[],[a,b2])
        await ev("()=>{localStorage.removeItem('deephold_set')}");await pg.reload();await pg.wait_for_timeout(500)

        # ---- every language has the new strings with the same placeholders
        r=await ev("""(keys)=>{const D=__DH,L=D.L,out=[];const ph=s=>(String(s).match(/\\{[A-Za-z_]+\\}/g)||[]).sort().join();for(const k of keys){const e=L.en[k];for(const l of ['id','es','zh','pt','ru','de','ja']){const v=L[l][k];if(v===undefined)out.push(l+':'+k+' missing');else if(ph(v)!==ph(e))out.push(l+':'+k+' placeholders');else if(v===e)out.push(l+':'+k+' english')}}return out}""",NEW)
        check('all 8 languages have the new strings, same placeholders, translated',r==[],r)
        r=await ev("()=>{const D=__DH,o=D.LANG,out={};for(const l of ['en','ru','de','ja','id']){D.setLang(l);out[l]=[1,2,5,21].map(n=>D.PN('bg_n',n))}D.setLang(o);return out}")
        check('counts use the right word form (1 turret, 2 turrets; Russian 1/2/5/21)',r['en']==['1 turret','2 turrets','5 turrets','21 turrets'] and r['ru']==['1 турель','2 турели','5 турелей','21 турель'] and r['de'][0]=='1 Geschütz' and r['ja'][1]=='タレット2基' and r['id'][1]=='2 turret',r)

        # ---- Storage panel and the Store All dialog fit at 844x390 and 1280x800 (longest languages first)
        for vw,vh in [(844,390),(1280,800)]:
          await pg.set_viewport_size({'width':vw,'height':vh})
          for lang in ['de','ru','ja','es','pt','id','en']:
            r=await ev("""([lang,vw])=>{const D=__DH;D.setLang?D.setLang(lang):0;localStorage.removeItem('deephold_save');D.META.sel.mode='cozy';D.start(779,'m');D.S.tip=null;D.TQ.length=0;D.S.bag=[{type:'bolt',lvl:3,m:'a',spent:{c:9}},{type:'frost',lvl:1,spent:{c:9}},{type:'mortar',lvl:2,spent:{c:9}}];
              if(!D.turrets.length)D.turrets.push(D.makeTurret('bolt',5,5,1));D.openShop();
              const w=document.getElementById('bagW'),r=w.getBoundingClientRect();let over=0;const ovs=[];for(const el of w.querySelectorAll('*')){const q=el.getBoundingClientRect();if(q.right>r.right+1||q.left<r.left-1){over++;ovs.push('out:'+el.className)}if(el.scrollWidth>el.clientWidth+1&&getComputedStyle(el).overflow!=='visible'){over++;ovs.push('clip:'+el.className)}}
              const rb=w.querySelector('.rball'),rq=rb.getBoundingClientRect(),oneLine=(()=>{const g=document.createRange();g.selectNodeContents(rb);return new Set([...g.getClientRects()].map(x=>Math.round(x.top))).size===1})();
              rb.click();const am=D.mode,box=document.querySelector('#ask .panel,#ask > div')||document.getElementById('ask'),aq=box.getBoundingClientRect();
              let aover=0;for(const el of document.querySelectorAll('#ask button,#askT,#askS')){const q=el.getBoundingClientRect();if(q.right>vw+1||q.left<-1||q.bottom>innerHeight+1||q.top<-1)aover++;if(el.scrollWidth>el.clientWidth+1)aover++}
              document.getElementById('askNo').click();
              const res={lang:D.LANG,over,ovs,oneLine,am,aover,sw:document.documentElement.scrollWidth<=vw};D.closeShop();D.setModeRaw('menu');return res}""",[lang,vw])
            check(f'Storage panel and Store All dialog fit at {vw}x{vh} in {lang}',r['over']==0 and r['sw'] and r['lang']==lang and r['oneLine'] and r['am']=='ask' and r['aover']==0,r)

        # a villager moving in clears the house rectangle: built blocks come back as Blocks, a turret there goes to Storage,
        # remembered (lost) blocks inside are forgotten so Repair never builds into the house
        va=await ev("""()=>{const D=__DH;localStorage.removeItem('deephold_save');D.META.sel.mode='cozy';D.start(781,'m');D.S.tip=null;D.TQ.length=0;
          const B=D.BSTYLES[0][1],cc=Math.floor((D.core.x+D.core.w/2)/D.TS),col=cc+D.VIL.brann.dx,gy=D.topSolid(col);
          D.tiles[(gy-1)*D.W+col+1]=B;D.tiles[(gy-2)*D.W+col+1]=B;D.tiles[(gy-1)*D.W+col+3]=B;D.turrets.length=0;D.turrets.push(D.makeTurret('bolt',col-2,gy-1,1));
          D.S.bag=[];D.S.lost=[[(gy-1)*D.W+col+2,B],[(gy+30)*D.W+col,B]];const b0=D.S.ore.b;D.arrive('brann');
          return[D.S.ore.b-b0,D.turrets.length,D.S.bag.length,D.S.bag[0]&&D.S.bag[0].type,D.S.lost.length,!!D.S.vil.brann]}""")
        check('a villager moving in gives built blocks back, puts a turret there in Storage, forgets lost blocks in the house',va==[3,0,1,'bolt',1,True],va)

        # keyboard only: in an ask() dialog Tab and the arrows move between Cancel and the confirm button (Enter presses the focused one)
        await pg.set_viewport_size({'width':1280,'height':800})
        await ev("""()=>{const D=__DH;D.setLang('en');localStorage.removeItem('deephold_save');D.META.sel.mode='cozy';D.start(783,'m');D.S.tip=null;D.TQ.length=0;
          if(!D.turrets.length)D.turrets.push(D.makeTurret('bolt',5,5,1));D.openShop();document.querySelector('#bagW [data-bag="all"]').click();document.getElementById('askNo').focus()}""")
        kf=[await ev("()=>__DH.mode")]
        for key in ['Tab','Tab','ArrowRight','ArrowLeft']:
            await pg.keyboard.press(key);kf.append(await ev("()=>document.activeElement&&document.activeElement.id"))
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(100)
        kf.append(await ev("()=>__DH.mode"))
        check('ask(): Tab and the arrow keys move the focus between Cancel and confirm',kf==['ask','askYes','askNo','askYes','askNo','shop'],kf)
        await ev("()=>{const D=__DH;D.closeShop();D.setModeRaw('menu')}")

        if errs: print('\n'.join(errs[:10]))
        await b.close()
        print('\nNO ERRORS' if not fails and not errs else f'\nFAILED: {len(fails)} checks, {len(errs)} errors')
        sys.exit(1 if fails or errs else 0)
asyncio.run(main())
