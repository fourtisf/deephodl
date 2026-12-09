import os,sys,pathlib,json
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# Version 1.3 features: world code, Peaceful mode, big map, photo mode, records, low graphics, costumes, bombs,
# treasures, turret mastery, Endless bosses, cave monsters of the deep biomes, 11 more achievements,
# and the save/reward fixes from the code audit.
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
        async def fresh(meta=None):
            await ev("()=>{if(window.__DH)__DH.setModeRaw('menu')}")
            await ev("(m)=>{localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_meta',JSON.stringify(m))}",meta or {'shards':300})
            await pg.reload();await pg.wait_for_timeout(500)
        SUM="()=>{let s=0;const T=__DH.tiles;for(let i=0;i<T.length;i++)s=(s*31+T[i])|0;return s}"
        await pg.goto(GAME);await pg.wait_for_timeout(300);await fresh()

        # ---- world code: typed in the mode picker, shown on the pause screen, same code = same world
        await pg.click('#startBtn');await pg.wait_for_timeout(500)
        await pg.fill('#seedIn','abc12');await pg.click('#mdCozy');await pg.wait_for_timeout(800)
        code=await ev("()=>__DH.seedCode(__DH.WS)");s1=await ev(SUM)
        check('world code from the mode picker is used',code=='ABC12' and await ev("()=>__DH.mode")=='play',code)
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(300)
        check('pause screen shows the world code','ABC12' in await pg.inner_text('#seedTxt'))
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(200)
        await ev("()=>{__DH.setModeRaw('menu');__DH.start(__DH.parseSeed('ABC12'))}");await pg.wait_for_timeout(300)
        check('the same code makes the same world',await ev(SUM)==s1)
        await ev("()=>{__DH.setModeRaw('menu');__DH.start()}");await pg.wait_for_timeout(300)
        check('no code gives another world',await ev(SUM)!=s1)
        check('a word also works as a code',await ev("()=>typeof __DH.parseSeed('my world')==='number'&&__DH.parseSeed('my world')===__DH.parseSeed(' My World ')"))

        # ---- big map and photo mode
        await pg.keyboard.press('m');await pg.wait_for_timeout(300)
        check('M opens the big map',await ev("()=>__DH.mode")=='map' and await pg.is_visible('#bigmap'))
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(200)
        check('Esc closes the map',await ev("()=>__DH.mode")=='play')
        await pg.keyboard.press('c');await pg.wait_for_timeout(300)
        hud=await ev("()=>getComputedStyle(document.getElementById('hud')||document.body).display")
        check('C opens photo mode',await ev("()=>__DH.mode")=='photo')
        await pg.keyboard.press('c');await pg.wait_for_timeout(200)
        check('C leaves photo mode',await ev("()=>__DH.mode")=='play')

        # ---- treasures
        f=await ev("""()=>{const D=__DH,F=D.finds,o={n:F.length,ids:new Set(F.map(x=>x.id)).size,bad:0};
          for(const x of F){const d=D.FINDS.find(q=>q.id===x.id),T=D.tiles;if(T[x.ty*240+x.tx]||!T[(x.ty+1)*240+x.tx])o.bad++}
          return o}""")
        check('8 different treasures are hidden in the world, each in an open cell on the ground',f['n']==8 and f['ids']==8 and f['bad']==0,f)
        t=await ev("()=>{const D=__DH,x=D.finds[0];D.takeFind(x);return {got:x.got,meta:D.META.finds[x.id]||0}}")
        check('picking up a treasure is remembered',t['got'] and t['meta']==1,t)

        # ---- bombs
        bm=await ev("""()=>{const D=__DH,T=D.tiles,P=D.P,o={start:D.S.bombs};
          D.P.x=D.core.x+260;{const x0=Math.floor((P.x+P.w/2)/20);let y=0;while(!T[y*240+x0])y++;P.y=y*20-P.h-1}D.P.vy=0;D.tick(40);const cx=Math.floor((P.x+P.w/2)/20),cy=Math.floor((P.y+P.h-4)/20);
          const count=()=>{let n=0,br=0;for(let y=cy-2;y<=cy+4;y++)for(let x=cx-3;x<=cx+3;x++){const t=T[y*240+x];if(t)n++;if(t===8)br++}return [n,br]};
          T[(cy+1)*240+cx+1]=8;D.markDirty(cx+1,cy+1);const before=count(),hp=P.hp,core=D.core.hp;
          D.throwBomb({x:cx*20+10,y:cy*20+10});o.left=D.S.bombs;o.live=D.bombs.length;D.tick(60);const after=count();
          o.broke=before[0]-after[0];o.brick=[before[1],after[1]];o.hurt=hp-P.hp;o.core=core-D.core.hp;o.live2=D.bombs.length;return o}""")
        check('a new game starts with 3 bombs',bm['start']==3,bm)
        check('a thrown bomb explodes and breaks the rock around it',bm['left']==2 and bm['live']==1 and bm['live2']==0 and bm['broke']>=3,bm)
        check('bombs never break your own Blocks or hurt you or the Core',bm['brick'][0]==bm['brick'][1]==1 and bm['hurt']==0 and bm['core']==0,bm)
        rk=await ev("""()=>{const D=__DH,T=D.tiles,P=D.P;D.S.bombs=3;P.x=D.core.x-260;{const x0=Math.floor((P.x+P.w/2)/20);let y=0;while(!T[y*240+x0])y++;P.y=y*20-P.h-1}P.vy=0;D.tick(40);
          const cx=Math.floor((P.x+P.w/2)/20),cy=Math.floor((P.y+P.h-4)/20);let gy=cy+1;while(!T[gy*240+cx])gy++;const below=T[gy*240+cx];P.useCd=0;
          D.throwBomb({x:cx*20+10,y:(gy+1)*20+10});const b=D.bombs[0]||{},o={thrown:D.bombs.length,left:D.S.bombs,stuck:!!b.st,cell:[Math.floor(b.x/20),Math.floor(b.y/20)],want:[cx,gy-1],below};
          D.tick(60);o.broke=!T[gy*240+cx];P.useCd=0;D.throwBomb({x:P.x+40*20,y:P.y-30*20});o.far=D.bombs.length;D.tick(60);return o}""")
        check('aiming at rock plants the bomb on it and blows the rock up',rk['thrown']==1 and rk['left']==2 and rk['stuck'] and rk['cell']==rk['want'] and rk['broke'],rk)
        check('aiming too far still throws the bomb as far as it reaches',rk['far']==1,rk)
        await ev("()=>{__DH.S.bombs=2}")
        sh=await ev("()=>{const D=__DH;D.S.ore.c=99;D.S.ore.i=99;D.openShop();D.buy('u:bomb');const o={b:D.S.bombs,c:D.S.ore.c,i:D.S.ore.i};return o}")
        check('the Shop sells bombs (3 for 9 Copper + 3 Iron)',sh=={'b':5,'c':90,'i':96},sh)
        tb=await ev("""()=>{const D=__DH,vis=()=>[...document.querySelectorAll('#shop [data-pane]')].filter(p=>p.offsetParent!==null).map(p=>p.dataset.pane);
          const o={start:vis()};document.querySelector('#shopTabs [data-stab="up"]').click();o.click=vis();o.badgeUp=document.getElementById('sbUp').textContent;
          o.canUp=document.querySelectorAll('#gridUp .card.can .buy:not([disabled])').length;return o}""")
        await pg.keyboard.press('e');await pg.wait_for_timeout(80);tb['e']=await ev("()=>document.querySelector('#shopTabs .on').dataset.stab")
        await pg.keyboard.press('q');await pg.keyboard.press('q');await pg.wait_for_timeout(80);tb['qq']=await ev("()=>document.querySelector('#shopTabs .on').dataset.stab")
        check('shop tabs: one section at a time, Q / E switch, badge counts what can be bought',len(tb['start'])==1 and tb['click']==['up'] and tb['e']=='vil' and tb['qq']=='arm' and tb['badgeUp']==(str(tb['canUp']) if tb['canUp'] else ''),tb)
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(200)
        await pg.keyboard.press('5');await pg.wait_for_timeout(100)
        check('key 5 selects the bomb',await ev("()=>__DH.P.tool")==4 and (await pg.inner_text('#bmbCnt')).strip()=='5')
        await pg.keyboard.press('1');await pg.wait_for_timeout(100)

        # ---- turret mastery
        ms=await ev("""()=>{const D=__DH,T=D.tiles;D.S.ore.c=999;D.S.ore.i=999;D.S.ore.x=999;const c=Math.floor(D.core.x/20),top=x=>{let y=0;while(!T[y*240+x])y++;return y};
          D.openShop();D.buy('t:bolt');const tx=c+5;D.mouse.x=tx*20+10-D.cam.x;D.mouse.y=(top(tx)-1)*20+10-D.cam.y;D.tryPlace();
          const t=D.turrets.find(q=>q.type==='bolt');D.upgradeTurret(t);D.upgradeTurret(t);const r0=D.tStat(t).rate;D.upgradeTurret(t);return {lvl:t.lvl,mode:D.mode,r0}}""")
        check('upgrading a Lv 3 turret opens the mastery choice',ms['lvl']==3 and ms['mode']=='mast' and await pg.is_visible('#mast'),ms)
        await pg.keyboard.press('1');await pg.wait_for_timeout(200)
        m2=await ev("()=>{const D=__DH,t=D.turrets.find(q=>q.type==='bolt');return {m:t.m,r:D.tStat(t).rate,mode:D.mode,ach:!!D.META.ach.master}}")
        check('mastery 1 (Rapid Fire) raises the fire rate and gives an achievement',m2['m']=='a' and abs(m2['r']/ms['r0']-1.35)<.01 and m2['mode']=='play' and m2['ach'],m2)
        again=await ev("()=>{const D=__DH,t=D.turrets.find(q=>q.type==='bolt');D.upgradeTurret(t);return D.mode}")
        check('a turret takes only one mastery',again=='play')
        await ev("()=>__DH.save()")
        await ev("()=>__DH.setModeRaw('menu')");await pg.reload();await pg.wait_for_timeout(500);await ev("()=>__DH.cont('cz')");await pg.wait_for_timeout(300)
        r=await ev("()=>{const D=__DH;return {m:(D.turrets.find(q=>q.type==='bolt')||{}).m,got:D.finds.filter(x=>x.got).length,bombs:D.S.bombs,code:D.seedCode(D.WS)}}")
        check('mastery, treasures and bombs survive a reload',r['m']=='a' and r['got']==1 and r['bombs']==5,r)
        old=await ev("""()=>{const D=__DH,raw=JSON.parse(localStorage.getItem('deephold_save')),pos=raw.finds.map(x=>x.id+x.tx+','+x.ty).join();delete raw.finds;delete raw.S.bombs;
          raw.turrets.forEach(t=>delete t.m);localStorage.setItem('deephold_save',JSON.stringify(raw));D.setModeRaw('menu');D.cont('cz');
          return {same:D.finds.map(x=>x.id+x.tx+','+x.ty).join()===pos,bombs:D.S.bombs}}""")
        check('an older save gets the same treasures and 3 bombs',old['same'] and old['bombs']==3,old)

        # ---- Endless bosses and cave monsters
        w=await ev("()=>{const D=__DH;return [D.waveFor(3).warden,D.waveFor(8).tyrant,D.waveFor(13).warden,D.waveFor(18).tyrant,D.waveFor(23).warden]}")
        check('Frost Warden and Magma Tyrant come only in Endless (nights 13, 18, 23 ...)',w==[None,None,1,1,1],w)
        bs=await ev("""()=>{const D=__DH,t=D.turrets.find(q=>q.type==='bolt');D.S.phase='night';D.S.spawnQ=[];
          const wd=D.spawnAt('warden',t.x+40,t.y+20);D.frostPulse(wd);const frz=t.frz||0;
          const ty=D.spawnAt('tyrant',t.x+60,t.y+20);const n0=D.eshots.length;D.lobFire(ty);const n1=D.eshots.length;
          const fb=D.spawnAt('frostbat',t.x,t.y-100,{cave:true}),cs=D.spawnAt('cinder',t.x,t.y-120,{cave:true});D.tick(30);
          const o={frz,shot:n1-n0,boss:[wd.boss,ty.boss],fly:[fb.fly,cs.fly]};D.enemies.length=0;D.S.spawnQ=[];D.S.phase='day';return o}""")
        check('Frost Warden freezes turrets near it',bs['frz']==3,bs)
        check('Magma Tyrant throws a fireball',bs['shot']==1 and bs['boss']==[True,True],bs)
        check('Frostwing and Cinder Shade fly and draw without errors',bs['fly']==[True,True] and not errs,bs)
        await ev("()=>{const D=__DH;D.S.kt.warden=1;D.S.kt.cinder=2;D.openJournal()}");await pg.wait_for_timeout(300)
        jt=await pg.inner_text('#journal')
        check('journal lists the new monsters and the treasures','Frost Warden' in jt and 'Cinder Shade' in jt and ' / 8' in jt)
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(200)

        # ---- costumes, records, low graphics, achievements
        await ev("()=>{__DH.setModeRaw('menu');__DH.openLab()}");await pg.wait_for_timeout(500)
        s0=await ev("()=>__DH.META.shards")
        await pg.click('[data-lab="s:ember"]');await pg.wait_for_timeout(200)
        sk=await ev("()=>({sh:__DH.META.shards,skins:__DH.META.skins,sel:__DH.META.sel.skin,ach:!!__DH.META.ach.skin})")
        check('a costume costs shards, is worn and gives an achievement',sk['sh']==s0-15 and 'ember' in sk['skins'] and sk['sel']=='ember' and sk['ach'],sk)
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(300)
        await ev("()=>__DH.openRecords()");await pg.wait_for_timeout(300)
        check('records screen shows the lifetime numbers',await ev("()=>__DH.mode")=='rec' and await pg.locator('#recGrid .rc').count()>=16)
        tu=await ev("()=>{const D=__DH,l=D.LANG,st=D.META.st,t0=st.time,d0=st.depth;st.time=3*3600+7*60;st.depth=42;D.setLang('ja');D.openRecords();const ja=document.getElementById('recGrid').textContent;D.setLang('de');D.openRecords();const de=document.getElementById('recGrid').textContent;st.time=t0;st.depth=d0;D.setLang(l);D.openRecords();return[ja.includes('3時間07分'),de.includes('3 Std. 07 Min.'),ja.includes('42 m'),!/\\dh 07m/.test(ja+de)]}")
        check('records time played uses the language\'s own units (no hard-coded h/m)',all(tu),tu)
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(200)
        g=await ev("()=>{document.getElementById('tGfx').click();const a=__DH.LOWG,s=JSON.parse(localStorage.getItem('deephold_set')).gfx;document.getElementById('tGfx').click();return [a,s,__DH.LOWG]}")
        check('low graphics can be switched on and off and is remembered',g==[True,'low',False],g)
        a=await ev("()=>__DH.ACH.map(a=>a.id)")
        docs=(pathlib.Path(__file__).resolve().parent.parent/'docs'/'ACHIEVEMENTS.md').read_text(encoding='utf-8')
        check('45 achievements, all listed in docs/ACHIEVEMENTS.md',len(a)==45 and all(f'`{x}`' in docs for x in a),len(a))

        # ---- Peaceful mode
        await fresh()
        await pg.click('#startBtn');await pg.wait_for_timeout(500);await pg.click('#mdPeace');await pg.wait_for_timeout(800)
        pc=await ev("""()=>{const D=__DH;const o={peace:D.S.peace,cozy:D.S.cozy,tut:D.S.tut};D.startNight(false);o.phase=D.S.phase;o.day=D.S.day;o.q=D.S.spawnQ.length;D.tick(60);o.en=D.enemies.length;D.save();
          o.keys=Object.keys(localStorage).filter(k=>k.startsWith('deephold_save'));return o}""")
        check('Peaceful mode: no night, the next day starts at once and no monsters come',pc['peace'] and pc['phase']=='day' and pc['day']==2 and pc['q']==0 and pc['en']==0,pc)
        check('Peaceful mode has its own save',pc['keys']==['deephold_save_pc'],pc['keys'])

        # ---- audit fixes
        await fresh()
        await ev("()=>{const D=__DH;D.META.sel.mode='challenge';D.start()}");await pg.wait_for_timeout(300)
        win=await ev("""()=>{const D=__DH;D.S.day=10;D.S.kills=120;D.S.phase='night';D.S.spawnQ=[];D.enemies.length=0;D.endNight();const a=D.META.shards,s=D.readSave('ch');
          return {mode:D.mode,shards:a,day:s&&s.S.day,endless:s&&s.S.endless,awN:s&&s.S.awN}}""")
        check('winning saves at once, so a reload cannot pay the reward again',win['mode']=='win' and win['day']==11 and win['endless'] and win['awN']==10,win)
        await ev("()=>__DH.setModeRaw('menu')");await pg.reload();await pg.wait_for_timeout(500)
        rl=await ev("()=>{const D=__DH,s0=D.META.shards;D.cont('ch');return {day:D.S.day,endless:D.S.endless,same:D.META.shards===s0}}")
        check('after a reload the game goes on as Endless',rl['day']==11 and rl['endless'] and rl['same'],rl)
        await fresh()
        await ev("()=>{const D=__DH;D.META.sel.mode='cozy';D.start()}");await pg.wait_for_timeout(300)
        gh=await ev("""()=>{const D=__DH;D.S.vil.mira={col:Math.floor(D.core.x/20)-6,gy:40};D.tick(5);const had=!!D.NPCS.mira;D.TQ.push('old message');
          D.setModeRaw('menu');D.start();return {had,left:Object.keys(D.NPCS).length,tq:D.TQ.length}}""")
        check('a new game does not keep villagers or messages from the last one',gh['had'] and gh['left']==0 and gh['tq']==0,gh)
        cz=await ev("""()=>{const D=__DH;D.S.phase='night';D.S.spawnQ=[];D.enemies.length=0;D.S.kills=25;const s0=D.META.shards;D.endNight();const perk=D.mode,s1=D.META.shards;
          D.pickPerk(0);return {perk,before:s1-s0,after:D.META.shards-s0,awK:D.S.awK,saved:D.readSave('cz').S.awN}}""")
        check('Cozy: night shards are paid with the save when the perk is picked',cz['perk']=='perk' and cz['before']==0 and cz['after']==5 and cz['saved']==1,cz)
        check('Cozy: kills below 10 carry over to the next night',cz['awK']==20,cz)
        # ---- recommended perk: one card is marked, with a reason from the night that just ended
        rc=await ev("""()=>{const D=__DH,P=id=>D.PERKS.find(p=>p.id===id),pick=ids=>{const o=ids.map(P),r=D.perkRec(o);return o[r.k].id+':'+r.why};D.turrets.length=0;
          D.S.coreStart=D.core.maxHp;D.core.hp=D.core.maxHp*.4;D.S.phase='night';D.S.spawnQ=[];D.enemies.length=0;D.endNight();
          const dom={screen:D.mode,marked:document.querySelectorAll('#pgrid .pcard.rec').length,badge:(document.querySelector('#pgrid .rec .prb')||{}).textContent||'',why:(document.querySelector('#pgrid .rec .pw')||{}).textContent||''};
          const core=pick(['rapid','thorns','supply']);D.S.nLost=0;Object.assign(D.S.ore,{c:200,i:80,x:20});D.S.nHurt=D.P.maxHp*1.5;const hp=pick(['rapid','leech','drill']);D.S.nHurt=0;
          Object.assign(D.S.ore,{c:5,i:0,x:0});const ore=pick(['power','supply','regen']);Object.assign(D.S.ore,{c:200,i:80,x:20});D.S.nextWave=D.waveFor(5);const boss=pick(['regen','power','drill']);
          D.pickPerk(0);return {dom,core,hp,ore,boss}}""")
        check('perk screen marks exactly one recommended card with a reason',rc['dom']['screen']=='perk' and rc['dom']['marked']==1 and 'RECOMMENDED' in rc['dom']['badge'] and len(rc['dom']['why'])>5,rc['dom'])
        check('recommendation follows the night: Core hit, player hurt, low ore, boss next',
              rc['core']=='thorns:pr_core' and rc['hp']=='leech:pr_hp' and rc['ore']=='supply:pr_ore' and rc['boss']=='power:pr_boss',[rc['core'],rc['hp'],rc['ore'],rc['boss']])
        np=await ev("""()=>{const D=__DH,d0=D.S.day;for(const p of D.PERKS)D.S.perks[p.id]=p.max;D.S.phase='night';D.S.spawnQ=[];D.enemies.length=0;D.endNight();return {mode:D.mode,day:D.S.day-d0}}""")
        check('with every perk at its max the dawn skips the perk screen',np['mode']=='play' and np['day']==1,np)
        eng=await ev("()=>{const D=__DH,o0=D.S.owned.bolt,m0=D.S.mods.tcost;D.S.owned.bolt=2;D.S.mods.tcost=.8;const c=D.tCost('bolt').c;D.S.owned.bolt=o0;D.S.mods.tcost=m0;return c}")
        check('Engineer prices are not rounded up by float error',eng==12,eng)
        await fresh({'shards':300,'chars':['miner','engineer'],'sel':{'char':'engineer','diff':0,'skin':'classic','mode':'cozy'}})
        fb=await ev("""()=>{const D=__DH;D.META.sel.mode='cozy';D.start();const t=D.turrets.find(q=>q.free);if(!t)return {free:false};const c0=D.S.ore.c,o0=D.S.owned.bolt||0;D.sellTurret(t);
          return {free:true,copper:D.S.ore.c-c0,owned:(D.S.owned.bolt||0)-o0}}""")
        check("Engineer's free Bolt: selling it gives nothing and keeps Bolt prices",fb=={'free':True,'copper':0,'owned':0},fb)
        mm=await ev("""()=>{const D=__DH;D.save();const raw=JSON.parse(localStorage.getItem('deephold_save'));raw.S.cozy=false;localStorage.setItem('deephold_save',JSON.stringify(raw));
          const r=D.readSave('cz');raw.S.cozy=true;localStorage.setItem('deephold_save',JSON.stringify(raw));return {wrong:r===null,right:!!D.readSave('cz')}}""")
        check("a save is only read from its own mode's slot",mm['wrong'] and mm['right'],mm)
        pl=await ev("""()=>{const D=__DH;D.S.ore.c=50;const o0=D.S.owned.bolt||0;D.openShop();D.buy('t:bolt');const c1=D.S.ore.c;D.save();const s=D.readSave('cz').S;
          return {inHand:!!D.S.placing,paid:50-c1,savedC:s.ore.c,savedOwned:s.owned.bolt||0,o0}}""")
        check('a save made with a turret in hand keeps its price',pl['inHand'] and pl['paid']>0 and pl['savedC']==50 and pl['savedOwned']==pl['o0'],pl)
        # ---- save audit (v1.3.5)
        # an old Cozy save without the 'peace' field stays Cozy even when Peaceful was picked last, and saves into its own slot
        await fresh()
        await ev("()=>{const D=__DH;D.META.sel.mode='cozy';D.start();D.S.ore.c=77;D.S.day=4;D.save();const d=JSON.parse(localStorage.getItem('deephold_save'));delete d.S.peace;localStorage.setItem('deephold_save',JSON.stringify(d));D.setModeRaw('menu');D.META.sel.mode='peace';D.start();D.S.ore.c=11;D.S.day=9;D.save();D.setModeRaw('menu')}")
        os_=await ev("()=>{const D=__DH;D.cont('cz');const o={peace:D.S.peace,cozy:D.S.cozy,c:D.S.ore.c};D.save();o.pc=D.readSave('pc').S.ore.c;o.cz=D.readSave('cz').S.ore.c;D.setModeRaw('menu');return o}")
        check('an old save keeps its own mode and does not overwrite another mode\'s save',os_=={'peace':False,'cozy':True,'c':77,'pc':11,'cz':77},os_)
        # a daily played past midnight is not paid from the pause screen and then paid again when leaving
        await fresh()
        await pg.click('#startBtn');await pg.wait_for_timeout(400);await pg.click('#mdDaily');await pg.wait_for_timeout(800)
        await ev("()=>{const S=__DH.S;S.daily='2000-01-01';S.day=6;S.kills=50}")
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(300);s0=await ev("()=>__DH.META.shards")
        await pg.click('#langBtn2');await pg.wait_for_timeout(300);s1=await ev("()=>__DH.META.shards")
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(200);await pg.keyboard.press('Escape');await pg.wait_for_timeout(300)
        await pg.click('#pMenuBtn');await pg.wait_for_timeout(500);s2=await ev("()=>__DH.META.shards")
        dy={'pause':s1-s0,'leave':s2-s0,'save':await ev("()=>!!localStorage.getItem('deephold_save_dy')")}
        check("yesterday's daily is paid once, when it is left, not from the pause screen",dy['pause']==0 and dy['leave']>0 and not dy['save'],dy)
        # Tutorial with Peaceful picked runs in Cozy and keeps the Peaceful game
        await fresh()
        await ev("()=>{const D=__DH;D.META.sel.mode='peace';D.start();D.S.day=5;D.save();D.setModeRaw('menu')}");await pg.reload();await pg.wait_for_timeout(500)
        await ev("()=>{__DH.META.sel.mode='peace'}");await pg.click('#tutBtn');await pg.wait_for_timeout(600)
        tu=await ev("()=>({mode:__DH.mode,tut:__DH.S.tut,peace:__DH.S.peace,pc:!!__DH.readSave('pc')})")
        check('Tutorial with Peaceful picked starts a Cozy tutorial and keeps the Peaceful game',tu['tut']>=0 and not tu['peace'] and tu['pc'],tu)
        # closing the game on the win screen keeps the night-10 perk
        await fresh()
        await ev("()=>{const D=__DH;D.META.sel.mode='challenge';D.start();D.S.day=10;D.S.phase='night';D.S.spawnQ=[];D.enemies.length=0;D.endNight()}");await pg.wait_for_timeout(200)
        await ev("()=>__DH.setModeRaw('menu')");await pg.reload();await pg.wait_for_timeout(500)
        wp=await ev("()=>{const D=__DH;D.cont('ch');const m=D.mode;if(m==='perk')D.pickPerk(0);const s=D.readSave('ch');return {first:m,then:D.mode,perks:Object.values(D.S.perks).reduce((a,b)=>a+b,0),due:s&&s.S.perkDue}}")
        check('closing the game on the win screen keeps the night-10 perk',wp['first']=='perk' and wp['then']=='play' and wp['perks']==1 and not wp['due'],wp)
        # a night that is left and replayed is not counted twice in the lifetime records; Peaceful bombs do not count
        await fresh()
        await ev("()=>{const D=__DH;D.META.sel.mode='challenge';D.start();D.save();D.startNight(false);D.S.spawnQ=[];D.enemies.length=0;for(let k=0;k<3;k++)D.spawnEdge('crawler',1,false);const e0=D.enemies[0];D.P.x=e0.x-40;D.P.y=e0.y-20;D.mouse.x=e0.x+8-D.cam.x;D.mouse.y=e0.y+8-D.cam.y;for(const e of D.enemies)e.hp=.01;const g=D.spawnEdge('brute',1,false);g.x=e0.x<D.core.x?D.core.x+2000:D.core.x-2000;g.hp=g.maxHp=1e9;D.tick(120)}")
        rp=await ev("()=>({phase:__DH.S.phase,kills:__DH.S.kills,meta:__DH.META.st.kills||0})")
        await ev("()=>{const D=__DH;D.setModeRaw('menu');D.cont('ch')}")
        rp2=await ev("()=>({phase:__DH.S.phase,meta:__DH.META.st.kills||0})")
        rp3=await ev("()=>{const D=__DH;D.startNight(false);D.S.spawnQ=[];D.enemies.length=0;for(let k=0;k<2;k++)D.spawnEdge('crawler',1,false);const e0=D.enemies[0];D.P.x=e0.x-40;D.P.y=e0.y-20;D.mouse.x=e0.x+8-D.cam.x;D.mouse.y=e0.y+8-D.cam.y;for(const e of D.enemies)e.hp=.01;D.tick(120);for(const e of D.enemies.slice())if(!e.dead)D.hurtEnemy(e,99);D.tick(5);D.enemies.length=0;D.S.spawnQ=[];D.tick(30);return {kills:D.S.kills,meta:D.META.st.kills||0,phase:D.S.phase}}")
        check('kills from a night that is left are not counted; a finished night adds its own',rp['kills']>=1 and rp['meta']==0 and rp2['meta']==0 and rp3['kills']>=1 and rp3['meta']==rp3['kills'],[rp,rp2,rp3])
        await fresh()
        bt=await ev("()=>{const D=__DH;D.META.sel.mode='peace';D.start();const x=Math.floor(D.core.x/20)+8;let y=0;while(!D.tiles[y*240+x])y++;D.bombs.push({x:x*20+10,y:(y+3)*20+10,vy:0,t:.01,st:true});D.tick(10);return D.META.st.bombT||0}")
        check('bombs in Peaceful do not count toward Demolition Crew',bt==0,bt)
        await ev("()=>__DH.setModeRaw('menu')")
        # ---- facing: walking faces the walking direction, shooting faces the aim
        await ev("()=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode='cozy';D.start();D.S.tip=null;D.S.placing=null;D.enemies.length=0}")
        await pg.mouse.move(60,380);await pg.wait_for_timeout(150);fc={}
        await pg.keyboard.down('ArrowRight');await pg.wait_for_timeout(450);fc['walk']=await ev("()=>__DH.P.face")
        await pg.keyboard.up('ArrowRight');await pg.wait_for_timeout(400);fc['stop']=await ev("()=>__DH.P.face")
        await pg.mouse.move(50,380);await pg.wait_for_timeout(120);fc['mouse']=await ev("()=>__DH.P.face")
        await pg.keyboard.down('ArrowLeft');await pg.mouse.move(1200,380);await pg.mouse.down();await pg.wait_for_timeout(300);fc['shoot']=await ev("()=>__DH.P.face")
        await pg.mouse.up();await pg.keyboard.up('ArrowLeft')
        check('walking faces the walking side; stopping keeps it until the mouse moves; shooting faces the aim',fc=={'walk':1,'stop':1,'mouse':-1,'shoot':1},fc)
        await ev("()=>__DH.setModeRaw('menu')")
        print(len(errs),'page error(s)');[print(e) for e in errs[:10]]
        await b.close()
        print('NO ERRORS' if not fails and not errs else 'FAILED: '+str(fails))
asyncio.run(main())
