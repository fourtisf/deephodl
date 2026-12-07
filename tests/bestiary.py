import os,sys,pathlib,json
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# Monster Book: opens from the main menu and from the Journal, every monster stays "???" until the player has defeated
# one (lifetime kills in META.st 'k_<type>', night kills in NST until dawn, this game's S.kt, the old Burrower record),
# the numbers are the real base numbers from EDEF / HEART, traits/lines/tips exist in every language, Escape and the
# controller go back to where it was opened, and nothing is cut off on a desktop or a phone in any language.
TR=['fly','dig','ranged','bomb','boss','freeze','fire','drain','cave','endless','final','summon','breaks','fast','tank','split','drill','heal','spores','pull','slam']
SETUP="""(seed)=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode='challenge';D.start(seed);D.setModeRaw('play');D.S.tip=null;D.S.tut=-1;
  D.enemies.length=0;D.S.spawnQ=[];D.P.inv=1e9}"""
DET="()=>({mode:__DH.mode,sub:document.getElementById('mbSub').textContent,names:[...document.querySelectorAll('#mbGrid .mbi span')].map(e=>e.textContent),unk:[...document.querySelectorAll('#mbGrid .mbi')].map(e=>e.classList.contains('unk')),stats:Object.fromEntries([...document.querySelectorAll('#mbDet .tstats span')].map(s=>[s.dataset.st,s.querySelector('b').textContent])),h:(document.querySelector('#mbDet h3')||{}).textContent,lock:!!document.querySelector('#mbDet .mblock'),tags:[...document.querySelectorAll('#mbDet .tags span')].map(e=>e.textContent),d:(document.querySelector('#mbDet .mbd:not(.mblock)')||{}).textContent||'',tip:(document.querySelector('#mbDet .mbtip span')||{}).textContent||''})"
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        pg=await b.new_page(viewport={'width':1280,'height':800});errs=[];fails=[]
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        pg.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
        ev=pg.evaluate
        def check(name,ok,detail=''):
            print(('ok   ' if ok else 'FAIL ')+name+(f' -> {detail}' if detail!='' else ''))
            if not ok: fails.append(name)
        await pg.goto(GAME);await ev("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1')}");await pg.reload();await pg.wait_for_function("()=>!!window.__DH")
        # a new player: the button on the menu, 0 of 26, everything locked
        check('menu: Monster Book button',await ev("()=>{const b=document.getElementById('mbBtn');return b.offsetParent!==null&&b.textContent===__DH.T('m_mb')&&b.textContent==='Monster Book'}"))
        await pg.click('#mbBtn');await pg.wait_for_timeout(300);r=await ev(DET)
        n=await ev("()=>__DH.MB_ORDER.length")
        check('new player: 0 of 26 discovered, every entry ???, the detail says how to unlock it',r['mode']=='mbook' and n==26 and r['sub']=='0 of 26 monsters discovered' and all(r['unk']) and set(r['names'])=={'???'} and r['lock'] and not r['stats'] and r['h']=='???',r)
        check('Monster Book is a .sheet screen with data-mb keys for the controller',await ev("()=>!!document.querySelector('#mbook > .sheet')&&[...document.querySelectorAll('#mbGrid .mbi')].every(b=>b.tagName==='BUTTON'&&b.dataset.mb)"))
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(200)
        check('Escape goes back to the menu',await ev("()=>__DH.mode")=='menu')
        # kill a Crawler by day: counted for life at once
        await ev(SETUP,4242)
        k=await ev("""()=>{const D=__DH;D.S.phase='day';const e=D.spawnAt('crawler',D.P.x+200,D.P.y);D.hurtEnemy(e,1e6);D.tick(3);return {st:D.META.st.k_crawler||0,kt:D.S.kt.crawler||0,n:D.mbKills('crawler')}}""")
        check('a Crawler killed by day counts for life (META.st.k_crawler) and in this game',k['st']==1 and k['kt']==1 and k['n']==1,k)
        await ev("()=>{__DH.setModeRaw('menu');__DH.openMBook('menu')}");await pg.click('[data-mb="crawler"]');await pg.wait_for_timeout(200);r=await ev(DET)
        ed=await ev("()=>{const d=__DH.EDEF.crawler;return [d.hp,d.dmg,d.spd]}")
        check('Crawler entry: name, HEALTH, DAMAGE, SPEED (tiles/s) from EDEF and 1 defeated',r['h']=='Crawler' and r['stats']=={'hp':str(ed[0]),'dmg':str(ed[1]),'spd':('%.1f'%(ed[2]/20)).rstrip('0').rstrip('.')+' tiles/s','kills':'1'} and r['sub']=='1 of 26 monsters discovered' and not r['lock'],[r,ed])
        check('Crawler entry: traits, a line and a tip',r['d']!='' and r['tip']!='',r)
        # a kill at night shows at once (NST) but is only kept for life at dawn, like every record
        await ev(SETUP,4243)
        nk=await ev("""()=>{const D=__DH;D.S.phase='night';D.S.t=999;const keep=D.spawnAt('crawler',D.P.x+900,D.P.y);keep.hp=keep.maxHp=1e9;const e=D.spawnAt('brute',D.P.x+200,D.P.y);D.hurtEnemy(e,1e6);D.tick(3);return {st:D.META.st.k_brute||0,nst:D.NST.k_brute||0,n:D.mbKills('brute')}}""")
        check('a Brute killed at night: in the book at once (NST), not in the lifetime record yet',nk['st']==0 and nk['nst']==1 and nk['n']==1,nk)
        # the old Burrower record and the Rift Heart
        await ev("()=>{const D=__DH;D.setModeRaw('menu');D.META.st.bur=5}")
        check('an old player with 5 Burrowers in the records sees the Burrower (5 defeated)',await ev("()=>__DH.mbKills('burrower')")==5)
        await ev(SETUP,4244)
        hk=await ev("()=>{const D=__DH;D.S.phase='day';const h={x:D.P.x,y:D.P.y,w:40,h:40,heart:true};try{D.heartDie(h)}catch(e){}return D.META.st.k_heart||0}")
        check('destroying the Rift Heart counts it in the book',hk==1,hk)
        await ev("()=>{__DH.setModeRaw('menu');__DH.openMBook('menu')}");await pg.click('[data-mb="heart"]');await pg.wait_for_timeout(200);r=await ev(DET)
        hh=await ev("()=>[__DH.HEART.hp,__DH.HEART.dmg]")
        check('Rift Heart entry: Boss, its health and damage from HEART, "Stays put"',r['h']=='Rift Heart' and r['stats']['hp']=='{:,}'.format(hh[0]) and r['stats']['dmg']==str(hh[1]) and r['stats']['spd']=='Stays put',[r,hh])
        await ev("()=>__DH.setModeRaw('menu')")
        # from the Journal and back
        await ev(SETUP,4245)
        await ev("()=>__DH.openJournal()");await pg.wait_for_timeout(200)
        check('Journal: a Monster Book button next to the monster list',await ev("()=>{const b=document.getElementById('jMB');return b.offsetParent!==null&&b.textContent===__DH.T('mb_open')}"))
        await pg.click('#jMB');await pg.wait_for_timeout(200)
        a=await ev("()=>__DH.mode");await pg.keyboard.press('Escape');await pg.wait_for_timeout(200);bk=await ev("()=>__DH.mode")
        check('Journal -> Monster Book -> Escape -> Journal',a=='mbook' and bk=='journal',[a,bk])
        await ev("()=>__DH.setModeRaw('menu')")
        # every entry has traits from the list, a line and a tip in every language
        c=await ev("""(TR)=>{const D=__DH,L=D.L,bad=[];for(const t of D.MB_ORDER){const tr=D.MB_TR[t];if(!Array.isArray(tr)||!tr.length||tr.some(k=>!TR.includes(k)))bad.push(t+' traits');
          for(const lg of Object.keys(L)){for(const k of ['d_e_'+t,'te_'+t])if(!L[lg][k])bad.push(lg+' '+k);for(const k of (tr||[]))if(!L[lg]['bt_'+k])bad.push(lg+' bt_'+k)}}return bad}""",TR)
        check('every monster: traits from the list, a line and a tip in every language',c==[],c)
        # layout: everything unlocked, all entries, 6 languages, desktop and phone
        lay={}
        for vw,vh in [(1280,720),(844,390)]:
            for lg in ['en','id','es','zh','de','ja']:
                q=await b.new_page(viewport={'width':vw,'height':vh});q.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
                await q.goto(GAME);await q.wait_for_function("()=>!!window.__DH")
                await q.evaluate("(lg)=>{__DH.setModeRaw('menu');localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_set',JSON.stringify({lang:lg}))}",lg);await q.reload();await q.wait_for_function("()=>!!window.__DH")
                r=await q.evaluate("""()=>{const D=__DH,bad=[];for(const t of D.MB_ORDER)D.META.st['k_'+t]=123456;D.openMBook('menu');
                  const sh=document.querySelector('#mbook .sheet').getBoundingClientRect();
                  for(const t of D.MB_ORDER){document.querySelector('[data-mb="'+t+'"]').click();
                    for(const e of document.querySelectorAll('#mbook .mbi, #mbook .mbi span, #mbDet .tstats span, #mbDet .tstats b, #mbDet .tstats i, #mbDet h3, #mbDet .tags span, #mbDet .mbrole, #mbDet .mbtip')){const r=e.getBoundingClientRect();
                      if(r.width&&(r.left<sh.left-1||r.right>sh.right+1))bad.push(t+' outside: '+e.className+' '+e.textContent.slice(0,20));if(e.scrollWidth>e.clientWidth+1)bad.push(t+' cut off: '+e.tagName+' '+e.textContent.slice(0,24))}}
                  D.setModeRaw('menu');return bad}""")
                if r: lay[f'{lg} {vw}x{vh}']=r[:6]
                await q.close()
        check('layout: all 26 entries fit in 6 languages at 1280x720 and 844x390 (6-digit kill counts)',not lay,lay)
        print(len(errs),'page error(s)');[print(e) for e in errs[:10]]
        await b.close()
        print('NO ERRORS' if not fails and not errs else 'FAILED: '+str(fails))
        if fails or errs: sys.exit(1)
asyncio.run(main())
