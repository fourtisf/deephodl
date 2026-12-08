import os,sys,pathlib,json
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# Launch polish: (A) the Text size setting, (B) first-game hints, (C) the demo's Wishlist on Steam button,
# (D) co-op join notices for a controller that connects mid-game (Steam Remote Play Together), (E) overflow sweep for long languages. __DH.tick(n) runs n frames of 1/30 s.
MOCK="""(n)=>{window.__gps=Array.from({length:n},(_,k)=>({id:'Mock Pad '+k,index:k,connected:true,axes:[0,0,0,0],buttons:Array.from({length:17},()=>({pressed:false,value:0}))}));navigator.getGamepads=()=>window.__gps}"""
START="""(a)=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode=a[0];D.META.sel.diff=0;D.META.sel.curses=[];D.META.sel.coop=a[1]||0;D.start(a[2]||11);D.setModeRaw('play');D.S.tip=null;D.enemies.length=0;D.S.spawnQ=[]}"""
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        fails=[];errs=[]
        def check(name,ok,detail=''):
            print(('ok   ' if ok else 'FAIL ')+name+(f' -> {detail}' if detail!='' else ''))
            if not ok: fails.append(name)
        async def page(w,h,url=GAME,setup="()=>{localStorage.clear();localStorage.setItem('deephold_tut','1')}"):
            pg=await b.new_page(viewport={'width':w,'height':h})
            pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
            pg.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
            await pg.goto(url);await pg.evaluate(setup);await pg.reload();await pg.wait_for_function("()=>!!window.__DH")
            return pg
        zz="()=>parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--z'))"
        # ================= A) Text size =================
        pg=await page(1280,800);ev=pg.evaluate
        z0=await ev(zz);d=await ev("()=>[__DH.TXS,JSON.parse(localStorage.getItem('deephold_set')||'{}').txt]")
        check('text size: default Normal (no saved value)',d[0]==1 and d[1] is None and abs(z0-1)<.01,[d,z0])
        await ev("()=>document.getElementById('setBtn').click()");await pg.wait_for_timeout(200)
        vis=await pg.is_visible('#tTxt');lab=await pg.inner_text('#tTxt')
        check('text size: toggle shown in Settings with its label',vis and (await ev("()=>__DH.T('g_txt')")).upper() in lab.upper(),lab)
        seq=[]
        for i in range(3):
            await pg.click('#tTxt');await pg.wait_for_timeout(80)
            seq.append([await ev("()=>__DH.TXS"),round(await ev(zz),3),await ev("()=>JSON.parse(localStorage.getItem('deephold_set')).txt")])
        check('text size: Normal -> Large -> Extra large -> Normal, saved, zoom follows',[s[0] for s in seq]==[1.15,1.3,1] and [s[2] for s in seq]==[1.15,1.3,1] and abs(seq[0][1]-1.15)<.01 and abs(seq[1][1]-1.3)<.01,seq)
        caps=await ev("()=>{const D=__DH,o=D.TXS;return[D.txtMul(1280,800),D.txtMul(844,390),D.txtMul(1024,640)]}")
        check('text size cap at Normal is 1 everywhere',caps==[1,1,1],caps)
        await pg.click('#tTxt');await pg.click('#tTxt');await pg.wait_for_timeout(80)
        caps=await ev("()=>{const D=__DH;return[D.TXS,D.txtMul(1280,800),D.txtMul(844,390),D.txtMul(1024,640),D.txtMul(1920,1080)]}")
        check('text size: Extra large is capped on small screens (phone 1.1, small window 1.2), full on Deck and 1080p',caps==[1.3,1.3,1.1,1.2,1.3],caps)
        await pg.close()
        # broken and old settings
        for bad in ['"x"','5','null']:
            pg=await page(1280,800,setup="()=>{localStorage.clear();localStorage.setItem('deephold_set','{\"txt\":"+bad+",\"vol\":0.4}')}")
            r=await pg.evaluate("()=>[__DH.TXS,Math.round(__DH.SET.vol*10)]")
            check(f'text size: a broken saved value ({bad}) falls back to Normal, other settings kept',r==[1,4],r);await pg.close()
        # layouts at Extra large: phone landscape and Steam Deck keep the HUD on the screen
        for (w,h,lang) in [(844,390,'es'),(1280,800,'de'),(1280,800,'ja')]:
            pg=await page(w,h,setup="(l)=>{localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_set',JSON.stringify({txt:1.3,lang:'%s'}))}"%lang)
            await pg.evaluate(START,['challenge'])
            await pg.evaluate("()=>{__DH.S.tip={k:'hn_shop',life:12,max:12};__DH.tick(3)}");await pg.wait_for_timeout(400)
            r=await pg.evaluate("""()=>{const W=innerWidth,H=innerHeight,out=[];for(const id of ['quest','tools','res','phaseCard','vitals']){const el=document.getElementById(id);if(!el||el.offsetParent===null)continue;const b=el.getBoundingClientRect();if(b.left<-1||b.top<-1||b.right>W+1||b.bottom>H+1)out.push(id+':'+[b.left,b.top,b.right,b.bottom].map(Math.round))}return out}""")
            check(f'text size Extra large at {w}x{h} ({lang}): HUD panels stay on the screen',r==[],r)
            await pg.evaluate("()=>{__DH.setModeRaw('menu');document.getElementById('setBtn').click()}");await pg.wait_for_timeout(300)
            r=await pg.evaluate("()=>{const s=document.querySelector('#settings .sheet');const b=s.getBoundingClientRect();return[b.left>=-1&&b.right<=innerWidth+1&&b.top>=-1&&b.bottom<=innerHeight+1,s.scrollHeight>s.clientHeight||b.bottom<=innerHeight]}")
            check(f'text size Extra large at {w}x{h}: the Settings sheet fits and scrolls',all(r),r)
            await pg.close()
        # ================= B) first-game hints =================
        pg=await page(1280,720);ev=pg.evaluate
        hk="()=>__DH.S.tip&&__DH.S.tip.k"
        await ev(START,['cozy'])
        await ev("()=>__DH.tick(30*30)");a=await ev(hk)
        await ev("()=>__DH.tick(30*15)");c=await ev(hk)
        saved=await ev("()=>JSON.parse(localStorage.getItem('deephold_meta')).hint")
        check('hint dig: no digging for 40 s of day -> dig hint (not before), saved in META',a is None and c=='hn_dig' and saved.get('dig')==1,[a,c,saved])
        await pg.wait_for_timeout(400);txt=await ev("()=>document.getElementById('qText').textContent")
        check('hint text fills the key ({K_lmb}) and shows in the tip box',('{K_' not in txt) and len(txt)>20 and await pg.is_visible('#quest'),txt)
        await ev(START,['cozy']);await ev("()=>__DH.tick(30*50)")
        check('hint dig: once per profile',await ev(hk) is None)
        # shop: Challenge, ore for a turret, no turret by half of the day
        await ev(START,['challenge']);await ev("()=>{const D=__DH;D.S.mined=3;D.S.ore.c=12;D.tick(30*20)}");a=await ev(hk)
        await ev("()=>__DH.tick(30*25)");c=await ev(hk)
        check('hint shop: Challenge, no defense at half of the day -> Shop hint',a is None and c=='hn_shop',[a,c])
        # ore: lots of copper, no Shop visit
        await ev(START,['challenge']);await ev("()=>{const D=__DH;D.S.mined=3;D.S.freeBolt=true;D.placeFreeBolt();D.openShop();D.setModeRaw('play');D.S.ore.c=60;D.tick(60)}")
        check('hint ore: no hint after a Shop visit this game',await ev(hk) is None)
        await ev(START,['challenge']);await ev("()=>{const D=__DH;D.S.mined=3;D.S.freeBolt=true;D.placeFreeBolt();D.S.ore.c=60;D.tick(30*4)}")   # hints wait while the day banner shows (bnHold, 3.4 s)
        check('hint ore: ore piling up and no Shop visit -> ore hint',await ev(hk)=='hn_ore')
        # night: Cozy, defense built, long day
        await ev(START,['cozy']);await ev("()=>{const D=__DH;D.S.mined=3;D.S.freeBolt=true;D.placeFreeBolt();D.S.ore.c=0;D.tick(30*140)}");a=await ev(hk);nt=await ev("()=>__DH.turrets.length")
        await ev("()=>__DH.tick(30*15)");c=await ev(hk)
        check('hint night: Cozy day 1 with a turret, no night started -> how to start the night',a is None and c=='hn_night' and nt>0,[a,c,nt])
        # core: night, Core hit, player far
        await ev(START,['challenge']);r=await ev("""()=>{const D=__DH;D.S.mined=3;D.S.freeBolt=true;D.placeFreeBolt();D.startNight(false);D.enemies.length=0;D.S.spawnQ=[{type:'crawler',side:1,gap:99}];D.S.spawnT=99;D.S.tip=null;
          D.damageCore(1);D.tick(2);const near=D.S.tip&&D.S.tip.k;D.P.x=D.core.x+40*20;D.damageCore(1);D.tick(2);return[near,D.S.tip&&D.S.tip.k]}""")
        check('hint core: Core attacked while the player is far -> return to Core hint (not when near)',r==[None,'hn_core'],r)
        w=await ev("""()=>{const L=__DH.L,o=[];for(const lg in L)for(const k in L[lg]){const v=String(L[lg][k]);if(/(клавиш[а-яё]*|key|Taste|tecla|キー)\\s*(<kbd>)?\\{K_/i.test(v))o.push(lg+'.'+k)}
          return[o,L.ru.hn_dig.slice(0,8),L.ru.bt_drain,L.de.sh_have,L.ru.hn_shop.indexOf('Нажмите <kbd>{K_shop}</kbd>')>=0]}""")
        check('hint texts work on every device: no "key" word in front of a {K_*} label (ru hn_shop), fixed ru/de wording',w==[[],'Наведите','Опустошает джетпак','IM BESITZ',True],w)
        # co-op: the hint looks at the player nearest the Core, not at whichever player P points to
        await ev(START,['challenge',1]);r=await ev("""()=>{const D=__DH;delete D.META.hint.core;D.S.mined=3;D.S.freeBolt=true;D.placeFreeBolt();D.startNight(false);D.enemies.length=0;D.S.spawnQ=[{type:'crawler',side:1,gap:99}];D.S.spawnT=99;D.S.tip=null;
          const far=D.core.x+40*20,o=[];const go=(x1,x2)=>{D.P1.x=x1;D.P2.x=x2;D.P1.y=D.P2.y=D.core.y-20;D.S.tip=null;D.damageCore(1);D.tick(2);o.push(D.S.tip&&D.S.tip.k)};
          go(far,D.core.x);go(D.core.x,far);go(far,far-40);return[!!D.P2,...o]}""")
        check('hint core in co-op: not while either player is by the Core, shown when both are far',r==[True,None,None,'hn_core'],r)
        await ev("()=>__DH.setModeRaw('menu')")
        # off: Daily, Weekly, Hints setting, tutorial, veterans
        offs={}
        await ev("()=>{__DH.META.hint={}}")
        for m in ['daily','weekly']:
            await ev(START,[m]);await ev("()=>__DH.tick(30*50)");offs[m]=await ev(hk)
        await ev("()=>{__DH.SET.hints=false}");await ev(START,['cozy']);await ev("()=>__DH.tick(30*50)");offs['setting']=await ev(hk);await ev("()=>{delete __DH.SET.hints}")
        await ev("()=>{__DH.META.st.nights=20}");await ev(START,['cozy']);await ev("()=>__DH.tick(30*50)");offs['veteran']=await ev(hk);await ev("()=>{__DH.META.st.nights=0}")
        await ev("()=>localStorage.removeItem('deephold_tut')");await ev(START,['cozy']);await ev("()=>{__DH.S.tip=null;__DH.tick(30*50)}");offs['tutorial']=[await ev("()=>__DH.S.tut"),await ev(hk)]
        check('hints off in Daily/Weekly, with Settings > Hints off, for veterans and during the tutorial',offs['daily'] is None and offs['weekly'] is None and offs['setting'] is None and offs['veteran'] is None and offs['tutorial'][0]>=0 and offs['tutorial'][1] is None,offs)
        await ev("()=>{__DH.setModeRaw('menu');localStorage.setItem('deephold_tut','1');document.getElementById('setBtn').click()}");await pg.wait_for_timeout(200)
        await pg.click('#tHint');h1=await ev("()=>JSON.parse(localStorage.getItem('deephold_set')).hints");await pg.click('#tHint');h2=await ev("()=>JSON.parse(localStorage.getItem('deephold_set')).hints")
        check('Settings > Hints toggles and is saved',h1 is False and h2 is True,[h1,h2])
        # old META without hint field
        await ev("()=>{__DH.setModeRaw('menu');const m=JSON.parse(localStorage.getItem('deephold_meta'));delete m.hint;localStorage.setItem('deephold_meta',JSON.stringify(m))}");await pg.reload();await pg.wait_for_function("()=>!!window.__DH")
        check('old profile without META.hint loads with an empty hint list',await ev("()=>JSON.stringify(__DH.META.hint)")=='{}')
        await pg.close()
        # ================= C) demo Wishlist =================
        URL='https://store.steampowered.com/app/480/'
        pg=await page(1280,760,GAME+'?demo');ev=pg.evaluate
        check('demo, no link: no Wishlist button',not await pg.is_visible('#dmWish') and not await pg.is_visible('#lnkSteam'))
        await ev("(u)=>{__DH.LINKS.steam=u;__DH.refreshMenu();window.__op=[];window.open=(x)=>{__op.push(x)}}",URL)
        check('demo menu: big Wishlist on Steam button, the small link is hidden',await pg.is_visible('#dmWish') and not await pg.is_visible('#lnkSteam') and await pg.is_visible('#mWish .wl'))
        await ev("()=>__DH.setDev('pad')")
        foc=await ev("()=>__DH.padItems().some(b=>b.id==='dmWish')")
        check('demo menu: the Wishlist button is reachable with the D-pad',foc)
        await pg.click('#dmWish');op=await ev("()=>__op")
        check('browser: Wishlist opens LINKS.steam in a new tab',op==[URL],op)
        await ev("()=>{window.__st=[];window.steamBridge={openStore:u=>{__st.push(u);return Promise.resolve(true)}}}")
        await pg.click('#dmWish');st=await ev("()=>[__st,__op.length]")
        check('Steam app: Wishlist goes through steamBridge.openStore (Steam overlay), not the browser',st==[[URL],1],st)
        await ev("()=>{delete window.steamBridge}")
        await ev(START,['cozy']);await ev("()=>{__DH.S.day=4;__DH.demoEnd()}");await pg.wait_for_timeout(300)
        r=[await ev("()=>__DH.mode"),await pg.is_visible('#dmSteam'),await pg.is_visible('#dmWl'),await ev("()=>__DH.padItems().some(b=>b.id==='dmSteam')")]
        check('demo end screen: Wishlist button and note visible and D-pad reachable',r==['demo',True,True,True],r)
        await ev("()=>{__DH.LINKS.steam='';__DH.refreshMenu()}")
        check('demo end screen: no link -> no Wishlist button, no note',not await pg.is_visible('#dmSteam') and not await pg.is_visible('#dmWl'))
        await pg.close()
        pg=await page(1280,760);ev=pg.evaluate
        await ev("(u)=>{__DH.LINKS.steam=u;__DH.refreshMenu()}",URL)
        check('full game: small Steam link, no demo Wishlist block',await pg.is_visible('#lnkSteam') and not await pg.is_visible('#mWish'))
        await ev("()=>{__DH.LINKS.steam='';__DH.refreshMenu()}")
        await pg.close()
        # ================= D) co-op: a controller joins mid-game =================
        pg=await page(1280,720);ev=pg.evaluate
        await ev("()=>{navigator.getGamepads=()=>[]}")
        await ev(START,['cozy',1])
        tt="()=>document.getElementById('toast').textContent"
        await ev("()=>{for(let i=0;i<120;i++)__DH.pollPad(1/144)}")
        check('the join notice counts real time: 120 frames at 144 Hz (0.8 s) show no toast yet',await ev(tt)!=await ev("()=>__DH.T('co_wait')"),await ev(tt))
        await ev("()=>{for(let i=0;i<120;i++)__DH.pollPad(1/144)}")
        check('co-op without a pad for player 2: "press a button on a controller to join"',await ev(tt)==await ev("()=>__DH.T('co_wait')"),await ev(tt))
        await ev(MOCK,[1]);await ev("()=>__DH.pollPad()")
        j=await ev(tt)
        m=await ev("""()=>{const D=__DH,a=D.P1,q=D.P2;a.vx=q.vx=0;const ax=a.x,qx=q.x;__gps[0].axes[0]=1;window.dispatchEvent(new KeyboardEvent('keydown',{key:D.KB.left}));
          for(let i=0;i<10;i++){D.pollPad();D.tick(1)}__gps[0].axes[0]=0;window.dispatchEvent(new KeyboardEvent('keyup',{key:D.KB.left}));D.pollPad();return[q.x-qx,a.x-ax]}""")
        check('a controller connected mid-game joins as player 2 (toast), keyboard player 1 and controller guest move apart',j==await ev("()=>__DH.T('co_join')") and m[0]>20 and m[1]<-20,[j,m])
        await ev("()=>{__gps.length=0;__DH.pollPad()}")
        check('player 2 controller disconnects -> toast',await ev(tt)==await ev("()=>__DH.T('co_left')"))
        h=await ev("()=>__DH.T('co_h')")
        check('the co-op hint in the mode picker tells how to join',len(h)>40 and 'Remote Play' in h,h)
        await pg.close()
        # ================= E) long languages: nothing cut off or spilling on phone and desktop screens =================
        SCAN="""()=>{const W=innerWidth,H=innerHeight,bad=[];let n=0;for(const e of document.querySelectorAll('body *')){if(e.closest('#game,canvas,svg,script,style,#banner,#toast'))continue;// the banner and toast scale in and out
          if(![...e.childNodes].some(x=>x.nodeType===3&&x.textContent.trim()))continue;const cs=getComputedStyle(e);if(cs.visibility==='hidden'||cs.display==='none'||+cs.opacity===0)continue;
          const r=e.getBoundingClientRect();if(!r.width||!r.height||r.right<0||r.left>W||r.bottom<0||r.top>H)continue;n++;const sc=e.closest('.sheet'),sr=sc?sc.getBoundingClientRect():{left:0,right:W};
          if(r.left<Math.max(-1,sr.left-1)||r.right>Math.min(W+1,sr.right+1))bad.push('outside: '+e.tagName+'.'+e.className+' '+e.textContent.trim().slice(0,30));
          else if(e.clientWidth>0&&e.scrollWidth>e.clientWidth+1)bad.push('cut: '+e.tagName+'.'+e.className+' '+e.textContent.trim().slice(0,30))}return[n,bad]}"""
        SCR={'menu':"()=>__DH.setModeRaw('menu')",'modes':"()=>__DH.openModes()",'hud+shop':"()=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode='challenge';D.start(11);D.setModeRaw('play');D.openShop()}",
             'lab':"()=>{__DH.setModeRaw('menu');__DH.openLab()}",'hero':"()=>{__DH.setModeRaw('menu');__DH.openHero()}",'mbook':"()=>{__DH.setModeRaw('menu');__DH.openMBook()}",
             'records':"()=>{__DH.setModeRaw('menu');__DH.openRecords()}",'settings':"()=>{__DH.setModeRaw('menu');__DH.openSettings()}",'credits':"()=>{__DH.setModeRaw('menu');__DH.openCredits()}"}
        for (w,h,lang) in [(844,390,'ru'),(844,390,'de'),(844,390,'ja'),(844,390,'pt'),(1280,720,'ru')]:
            pg=await page(w,h,setup="()=>{localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_set',JSON.stringify({lang:'%s'}))}"%lang)
            out={}
            for k,js in SCR.items():
                await pg.evaluate(js);await pg.wait_for_timeout(450)
                n,bad=await pg.evaluate(SCAN)
                if bad or n<3: out[k]=[n]+bad[:4]
            check(f'{lang} at {w}x{h}: no text cut off or outside its sheet on menu, modes, HUD, Shop, Lab, Hero, Monster Book, Records, Settings, Credits',out=={},out)
            if lang=='ru' and w==844:
                await pg.evaluate(SCR['settings']);await pg.wait_for_timeout(300)
                n,bad=await pg.evaluate("(s)=>{const t=document.querySelector('#settings .tgl');t.textContent='Очень длинная надпись '.repeat(12);t.style.whiteSpace='nowrap';return eval(s)()}",SCAN)
                check('the overflow scan catches a label that is too long (guard works)',len(bad)>0,bad[:2])
            await pg.close()
        await b.close()
        for e in errs: print(e)
        if errs: fails.append('errors')
        print('FAILURES:',fails) if fails else print('NO ERRORS')
        sys.exit(1 if fails else 0)
asyncio.run(main())
