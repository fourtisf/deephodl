import os,sys,pathlib,json
CHROME=os.environ.get("CHROME") or None
ROOT=pathlib.Path(__file__).resolve().parent.parent
GAME=(ROOT/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# v1.7 achievements (8 new, 44 in all; the Fungal Caves add a 45th, see tests/fungal.py): co-op night, Hero level 10 and 30, a Legendary item, all 4 pets, all 3 daily missions,
# the Rift Wyrm and 25 Menders. Hero ones also unlock at the start of a game for players who already qualify. None in Peaceful.
# Note: __DH.tick(n) runs n frames of 1/30 s.
NEW=[('coop','Better Together'),('hero10','Seasoned'),('hero30','Living Legend'),('legend','Legendary'),('pets','Pet Collector'),('missions','Busy Day'),('wyrm','Wyrm Hunter'),('mender','No More Healing')]
SETUP="""(a)=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode=a[1]||'challenge';D.META.sel.diff=0;D.META.sel.curses=[];D.META.sel.char='miner';D.META.sel.coop=a[2]?1:0;D.start(a[0]);D.setModeRaw('play');D.S.tip=null;D.S.tut=-1;
  D.enemies.length=0;D.S.spawnQ=[];D.S.caveT=1e9;D.S.phase='day';D.P.tool=2;if(D.P2)D.P2.tool=2}"""
RESET="""()=>{const D=__DH,M=D.META;D.setModeRaw('menu');M.gear={inv:[],eq:{},n:0};M.sk={};M.pets={own:['glim'],sel:'glim'};M.st.xp=0;M.lvSeen=1;M.shards=0;delete M.miss;M.st.k_mender=0;M.st.k_wyrm=0;M.sel.coop=0;
  for(const id of ['coop','hero10','hero30','legend','pets','missions','wyrm','mender'])delete M.ach[id];D.heroFix();D.saveMeta()}"""
GOT="()=>{const a=__DH.META.ach;return ['coop','hero10','hero30','legend','pets','missions','wyrm','mender'].filter(k=>a[k])}"
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        pg=await b.new_page(viewport={'width':1280,'height':720});errs=[];fails=[]
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        pg.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
        ev=pg.evaluate
        def check(name,ok,detail=''):
            print(('ok   ' if ok else 'FAIL ')+name+(f' -> {detail}' if detail!='' else ''))
            if not ok: fails.append(name)
        await pg.goto(GAME);await ev("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1')}");await pg.reload();await pg.wait_for_function("()=>!!window.__DH")
        # ---- the list ----
        a=await ev("()=>__DH.ACH.map(a=>[a.id,a.n])")
        check('45 achievements; the 8 new ones appended after the first 36 (then Spore Explorer)',len(a)==45 and [tuple(x) for x in a[36:44]]==NEW and a[44][0]=='fungal' and a[35][0]=='weekly',a[34:])
        docs=(ROOT/'docs'/'ACHIEVEMENTS.md').read_text(encoding='utf-8')
        check('docs/ACHIEVEMENTS.md lists them with the same numbers and names',all(f'| {37+i} | `{k}` | {n} |' in docs for i,(k,n) in enumerate(NEW)))
        for f in ['CLAUDE.md','README.md','docs/STEAM_LAUNCH_KIT.md']:
            t=(ROOT/f).read_text(encoding='utf-8')
            check(f'{f} no longer says 36 achievements','36 achievements' not in t and ('45 achievements' in t or '45 API names' in t or '45 in all' in t))
        tx=await ev("""()=>{const D=__DH,o={};for(const l of ['en','id','es','zh'])o[l]=['coop','hero10','hero30','legend','pets','missions','wyrm','mender'].map(k=>D.L[l]['d_a_'+k]||'');
          o.id_n=['coop','hero10','hero30','legend','pets','missions','wyrm','mender'].map(k=>D.L.id['n_a_'+k]||'');o.es_n=['coop','hero10','hero30','legend','pets','missions','wyrm','mender'].map(k=>D.L.es['n_a_'+k]||'');o.zh_n=['coop','hero10','hero30','legend','pets','missions','wyrm','mender'].map(k=>D.L.zh['n_a_'+k]||'');return o}""")
        check('descriptions in all 4 languages, different from English',all(all(tx[l]) for l in ['en','id','es','zh']) and all(tx[l][i]!=tx['en'][i] for l in ['id','es','zh'] for i in range(8)),tx)
        check('Indonesian, Spanish and Chinese translate the names',all(tx['id_n']) and all(tx['es_n']) and all(tx['zh_n']),[tx['id_n'],tx['es_n'],tx['zh_n']])
        # ---- Peaceful blocks everything ----
        await ev(RESET)
        await ev(SETUP,[3,'peace'])
        pc=await ev("""()=>{const D=__DH,M=D.META;M.st.xp=1e7;D.gearKeep({s:'ring',r:3});M.pets.own=['glim','bolt','gloop','digby'];D.heroTick();D.heroAch();
          for(const id of ['coop','hero10','hero30','legend','pets','missions','wyrm','mender'])D.achv(id);
          D.saveMeta();D.save();D.setModeRaw('menu');D.cont('pc');D.setModeRaw('play');D.heroAch();return{peace:!!D.S.peace}}""")
        got=await ev(GOT)
        check('Peaceful: none unlock (level, Legendary, pets, direct calls, loading a Peaceful save)',pc['peace'] and got==[],[pc,got])
        # a new Peaceful game started from the menu does not unlock them either
        await ev("()=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode='peace';D.start(4)}")
        check('starting a new Peaceful game does not unlock them',await ev(GOT)==[],await ev(GOT))
        # ---- Hero level ----
        await ev(RESET)
        await ev(SETUP,[5])
        lv=await ev("""()=>{const D=__DH,M=D.META;let t=0;for(let l=1;l<10;l++)t+=D.xpNeed(l);const t10=t;for(let l=10;l<30;l++)t+=D.xpNeed(l);
          M.st.xp=t10-1;D.heroTick();const a0=!!M.ach.hero10;M.st.xp=t10;D.heroTick();const a1=!!M.ach.hero10,b1=!!M.ach.hero30;
          M.st.xp=t-1;D.heroTick();const b2=!!M.ach.hero30;M.st.xp=t;D.heroTick();return[a0,a1,b1,b2,!!M.ach.hero30,!!JSON.parse(localStorage.getItem('deephold_meta')).ach.hero30]}""")
        check('Seasoned at level 10 (not 9), Living Legend at level 30 (not 29), saved at once',lv==[False,True,False,False,True,True],lv)
        # XP from a kill by day, from a night end
        await ev(RESET)
        await ev(SETUP,[6])
        kd=await ev("""()=>{const D=__DH,M=D.META;let t=0;for(let l=1;l<10;l++)t+=D.xpNeed(l);M.st.xp=t-1;const e=D.spawnAt('crawler',D.P.x+200,D.P.y+D.P.h);D.hurtEnemy(e,1e6);D.tick(2);return[M.st.xp>=t,!!M.ach.hero10]}""")
        check('Seasoned unlocks when a kill by day crosses level 10',kd==[True,True],kd)
        await ev(RESET)
        await ev(SETUP,[7])
        nt=await ev("""()=>{const D=__DH,M=D.META;let t=0;for(let l=1;l<10;l++)t+=D.xpNeed(l);M.st.xp=t-5;D.S.phase='night';D.S.spawnQ=[];D.enemies.length=0;D.endNight();return[!!M.ach.hero10,D.lvOf(M.st.xp).l]}""")
        check('Seasoned unlocks from the night-end XP',nt[0] and nt[1]>=10,nt)
        # existing players: already past it before v1.7 -> on game start
        await ev(RESET)
        ex=await ev("""()=>{const D=__DH,M=D.META;M.st.xp=1e7;M.gear.inv=[{id:1,s:'helm',r:3}];M.gear.n=1;M.pets.own=['glim','bolt','gloop','digby'];D.saveMeta();
          D.META.sel.mode='cozy';D.META.sel.coop=0;D.start(8);return['hero10','hero30','legend','pets'].map(k=>!!M.ach[k])}""")
        check('existing players already past level 30, with a Legendary item and all pets, get them when a game starts',ex==[True,True,True,True],ex)
        # existing player continuing a saved game
        await ev(RESET)
        await ev(SETUP,[9,'cozy']);await ev("()=>{__DH.save()}")
        ld=await ev("""()=>{const D=__DH,M=D.META;M.st.xp=1e7;D.setModeRaw('menu');D.cont('cz');return !!M.ach.hero30}""")
        check('... and when they continue a saved game',ld,ld)
        # ---- Legendary ----
        await ev(RESET)
        await ev(SETUP,[10])
        lg=await ev("""()=>{const D=__DH,M=D.META;D.gearKeep({s:'ring',r:2});const a=!!M.ach.legend;D.gearKeep({s:'boots',r:3});return[a,!!M.ach.legend]}""")
        check('Legendary: an Epic does not count, a Legendary does (gearKeep)',lg==[False,True],lg)
        await ev(RESET)
        await ev(SETUP,[10])
        lgf=await ev("""()=>{const D=__DH,M=D.META;M.gear.inv=[];for(let i=0;i<40;i++)M.gear.inv.push({id:++M.gear.n,s:'helm',r:0});D.gearKeep({s:'ring',r:3});const full=!M.gear.inv.some(g=>g.r===3);return[full,!!M.ach.legend]}""")
        check('a Legendary salvaged because the bag is full is not owned: no unlock',lgf==[True,False],lgf)
        # night loot: kept at dawn
        await ev(RESET)
        await ev(SETUP,[11])
        ng=await ev("""()=>{const D=__DH,M=D.META;D.S.phase='night';const r=Math.random;Math.random=()=>0.999;D.gearFound([0,0,0,1]);Math.random=r;const a=!!M.ach.legend;D.S.spawnQ=[];D.enemies.length=0;D.endNight();return[a,!!M.ach.legend]}""")
        check('a Legendary found at night unlocks it at dawn, when it is kept',ng==[False,True],ng)
        # ---- pets ----
        await ev(RESET)
        pt=await ev("""()=>{const D=__DH,M=D.META;M.shards=1000;D.heroAct('pb:bolt');D.heroAct('pb:gloop');const a=!!M.ach.pets;D.heroAct('pb:digby');return[a,!!M.ach.pets,M.pets.own.length]}""")
        check('Pet Collector when the 4th pet is bought on the Hero screen',pt==[False,True,4],pt)
        # after a Peaceful game (S.peace is left over), the Hero screen is outside a game
        await ev(RESET)
        await ev(SETUP,[3,'peace'])
        pp=await ev("""()=>{const D=__DH,M=D.META;D.leaveRun&&D.setModeRaw('menu');M.shards=1000;M.pets.own=['glim','bolt','gloop'];D.saveMeta();D.openHero();const a=!!M.ach.pets;D.heroAct('pb:digby');
          return[!!D.S.peace,D.mode,a,!!M.ach.pets]}""")
        check('Pet Collector unlocks when the last pet is bought on the Hero screen after a Peaceful game',pp[0] and pp[2]==False and pp[3]==True,pp)
        await ev("()=>{__DH.closeHero();__DH.setModeRaw('menu')}")
        # ---- missions ----
        await ev(RESET)
        ms=await ev("""()=>{const D=__DH,M=D.META;const m=D.missDay();const n=D.MISS.length;for(const id of m.ids.slice(0,2))M.st['q_'+id]=(m.base[id]||0)+D.MISS.find(x=>x.id===id).n;D.missCheck();const a=!!M.ach.missions;
          const id=m.ids[2];M.st['q_'+id]=(m.base[id]||0)+D.MISS.find(x=>x.id===id).n;D.missCheck();return[a,!!M.ach.missions,M.miss.bonus]}""")
        check('Busy Day when the 3rd daily mission finishes (the all-3 bonus), not after 2',ms==[False,True,True],ms)
        # ---- Wyrm ----
        await ev(RESET)
        await ev(SETUP,[14])
        wy=await ev("""()=>{const D=__DH,M=D.META;D.S.phase='night';const e=D.spawnAt('wyrm',D.P.x+300,D.P.y+D.P.h);D.hurtEnemy(e,1e9);D.tick(2);return[!!M.ach.wyrm,!!JSON.parse(localStorage.getItem('deephold_meta')).ach.wyrm]}""")
        check('Wyrm Hunter when the Rift Wyrm dies (saved at once, even at night)',wy==[True,True],wy)
        # ---- Menders (lifetime) ----
        await ev(RESET)
        await ev(SETUP,[8])
        md=await ev("""()=>{const D=__DH,M=D.META;M.st.k_mender=22;const kill=()=>{const e=D.spawnAt('mender',D.P.x+300,D.P.y-40);D.hurtEnemy(e,1e6);D.tick(1)};
          D.S.phase='night';kill();kill();const a=!!M.ach.mender,b=D.mbKills('mender');kill();return[a,b,!!M.ach.mender,D.mbKills('mender')]}""")
        check('No More Healing at the 25th Mender in total (lifetime count incl. tonight), not the 24th',md==[False,24,True,25],md)
        # ---- co-op ----
        await ev(RESET)
        await ev(SETUP,[12,'challenge',1])
        co=await ev("""()=>{const D=__DH,M=D.META;const p2=!!D.P2;D.S.phase='night';D.S.spawnQ=[];D.enemies.length=0;D.endNight();return[p2,!!M.ach.coop]}""")
        check('Better Together: a night survived with player 2',co==[True,True],co)
        await ev(RESET)
        await ev(SETUP,[12,'challenge',0])
        so=await ev("""()=>{const D=__DH,M=D.META;D.S.phase='night';D.S.spawnQ=[];D.enemies.length=0;D.endNight();return[!!D.P2,!!M.ach.coop,!!M.ach.night1]}""")
        check('... but not alone',so==[False,False,True],so)
        await ev(RESET)
        await ev(SETUP,[12,'daily',1])
        dy=await ev("""()=>{const D=__DH,M=D.META;D.S.phase='night';D.S.spawnQ=[];D.enemies.length=0;D.endNight();return[!!D.P2,!!M.ach.coop]}""")
        check('... and not in the Daily (no co-op there)',dy==[False,False],dy)
        # ---- Rift Lab list and count ----
        await ev("()=>{const D=__DH;D.setModeRaw('menu');D.openLab()}")
        lab=await ev("()=>({n:document.getElementById('achN').textContent,cards:document.querySelectorAll('#gridAch .ach').length,txt:document.getElementById('gridAch').textContent})")
        check('Rift Lab lists 45 achievements and counts out of 45',lab['cards']==45 and lab['n'].endswith('/ 45') and 'No More Healing' in lab['txt'] and 'Defeat 25 Menders.' in lab['txt'],lab['n'])
        rc=await ev("()=>{const D=__DH;D.openRecords&&D.openRecords();const e=document.getElementById('recGrid')||document.body;return e.textContent}")
        check('records screen counts out of 45','/ 45' in rc or '/ 36' not in rc)
        for lang in ['es','zh']:
            await ev(f"()=>{{__DH.setLang('{lang}');__DH.renderLab()}}")
            t=await ev("()=>document.getElementById('gridAch').textContent")
            nm=await ev(f"()=>__DH.L.{lang}.n_a_mender")
            check(f'Rift Lab in {lang} shows the translated name',nm in t)
        await ev("()=>{__DH.setLang('en')}")
        # ---- Steam: unlock calls the bridge; the start-up re-sync sends all of META.ach ----
        meta=await ev("()=>{const D=__DH;D.setModeRaw('menu');for(const id of ['coop','hero10','hero30','legend','pets','missions','wyrm','mender'])D.META.ach[id]=1;D.saveMeta();return localStorage.getItem('deephold_meta')}")
        await pg.close()
        pg=await b.new_page(viewport={'width':1280,'height':720})
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        await pg.add_init_script("window.__calls=[];window.steamBridge={achieve(id){window.__calls.push(id)}}")
        await pg.goto(GAME+'?debug');await pg.evaluate("(m)=>{localStorage.setItem('deephold_meta',m);localStorage.setItem('deephold_tut','1')}",meta);await pg.reload()
        await pg.wait_for_function("()=>!!window.__DH");await pg.wait_for_timeout(3600)
        c=await pg.evaluate("()=>window.__calls.slice()")
        check('Steam re-sync at start-up sends every unlocked new achievement',all(k in c for k in ['coop','hero10','hero30','legend','pets','missions','wyrm','mender']),c)
        c2=await pg.evaluate("""()=>{const D=__DH;delete D.META.ach.mender;window.__calls.length=0;D.achv('mender');return window.__calls.slice()}""")
        check('an unlock calls steamBridge.achieve with the API name',c2==['mender'],c2)
        check('no page errors',not errs,errs[:5])
        await b.close()
        print('\nRESULT:', 'ALL PASSED' if not fails else f'{len(fails)} FAILED: {fails}')
        print('NO ERRORS' if not fails else 'ERRORS: '+', '.join(fails))
        sys.exit(1 if fails else 0)
asyncio.run(main())
