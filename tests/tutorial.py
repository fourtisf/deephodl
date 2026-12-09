import os,sys,pathlib
CHROME=os.environ.get("CHROME") or None
OUT=pathlib.Path(__file__).resolve().parent/"out";OUT.mkdir(exist_ok=True)
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
URL=GAME
async def ev(pg,js): return await pg.evaluate(js)
async def click_target(pg,button='left',hold=0):
    tg=None
    for i in range(5):
        tg=await ev(pg,"()=>{const t=__DH.tutTarget();if(!t||t.core||t.player)return null;return {x:t.tx*20+10-__DH.cam.x,y:t.ty*20+10-__DH.cam.y}}")
        if not tg: return False
        await pg.mouse.move(tg['x'],tg['y']); await pg.wait_for_timeout(120)
    if hold: await pg.mouse.down(button=button); await pg.wait_for_timeout(hold); await pg.mouse.up(button=button)
    else: await pg.mouse.click(tg['x'],tg['y'],button=button)
    return True
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        ctx=await b.new_context(viewport={'width':960,'height':740},locale='id-ID')
        pg=await ctx.new_page()
        errs=[]
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        pg.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
        await pg.goto(URL); await pg.wait_for_timeout(500)
        print('default lang',await ev(pg,"()=>document.documentElement.lang"))  # English is the main language
        await pg.click('#langSw [data-lang="id"]'); await pg.wait_for_timeout(300)
        await pg.screenshot(path=str(OUT/'v4_00_menu_id.png'))
        await pg.click('#startBtn');await pg.wait_for_timeout(150);await pg.click('#mdChal'); await pg.wait_for_timeout(500)
        print('mode after start',await ev(pg,"()=>__DH.mode"))
        await pg.screenshot(path=str(OUT/'v4_01_intro_id.png'))
        await pg.click('#introGo'); await pg.wait_for_timeout(600)
        await pg.screenshot(path=str(OUT/'v4_02_step1_id.png'))
        for i in range(10):
            if await ev(pg,"()=>__DH.S.tut")!=0: break
            await click_target(pg,'left',800)
        print('tut',await ev(pg,"()=>__DH.S.tut"))
        await pg.wait_for_timeout(300)
        await pg.screenshot(path=str(OUT/'v4_03_step2_id.png'))
        await pg.keyboard.press('b'); await pg.wait_for_timeout(300)
        await pg.screenshot(path=str(OUT/'v4_04_shop_id.png'))
        await pg.click('[data-buy="t:bolt"]'); await pg.wait_for_timeout(200)
        await click_target(pg); await pg.wait_for_timeout(200)
        await pg.keyboard.press('3')
        for i in range(4): await click_target(pg); await pg.wait_for_timeout(150)
        print('tut',await ev(pg,"()=>__DH.S.tut"))
        def check(name,ok,info=''):
            print(('PASS ' if ok else 'FAIL ')+name+('' if ok else '  '+str(info)))
            if not ok: errs.append('FAIL '+name+' '+str(info))
        # step 4 (start the night): the night button shows, the wall is not right against the turret
        r=await ev(pg,"()=>{const D=__DH;D.hud();const t=D.turrets[0],w=D.S.tw;return{tut:D.S.tut,nb:!document.getElementById('nightBtn').classList.contains('hidden'),tc:t?Math.floor((t.x+10)/20):null,wc:w?w.tx:null,tool:D.P1.tool}}")
        check('step 4: the START NIGHT button is shown (touch has no other night key)',r['tut']==4 and r['nb'],r)
        check('the tutorial wall stands at least 2 tiles from the turret',r['tc'] is not None and r['wc'] is not None and abs(r['tc']-r['wc'])>=2,r)
        # help key opens intro, Enter back
        await pg.keyboard.press('h'); await pg.wait_for_timeout(200); print('help mode',await ev(pg,"()=>__DH.mode"))
        await pg.keyboard.press('Enter'); await pg.wait_for_timeout(200); print('back mode',await ev(pg,"()=>__DH.mode"))
        await pg.keyboard.press('n'); await pg.wait_for_timeout(300)
        r=await ev(pg,"()=>({tool:__DH.P1.tool,ph:__DH.S.phase})")
        check('the night starts with the Blaster, not the Block tool of the wall step',r['ph']=='night' and r['tool']==0,r)
        await pg.keyboard.press('1')
        for i in range(60):
            await pg.mouse.move(120 if i%2 else 840,400); await pg.mouse.down(); await pg.wait_for_timeout(500); await pg.mouse.up()
            await ev(pg,"()=>{__DH.core.hp=__DH.core.maxHp}")  # this test checks the flow, not the fight
            if await ev(pg,"()=>__DH.mode")!='play': break
        # on a slow machine the night may still be running: finish it, then wait for the morning screen
        if await ev(pg,"()=>__DH.mode")=='play': await ev(pg,"()=>{const D=__DH;D.enemies.length=0;D.S.spawnQ=[]}")
        for i in range(40):
            if await ev(pg,"()=>__DH.mode")!='play': break
            await pg.wait_for_timeout(250)
        print('mode',await ev(pg,"()=>__DH.mode"))
        await pg.screenshot(path=str(OUT/'v4_05_perk_id.png'))
        await pg.keyboard.press('1')
        for i in range(20):
            if await ev(pg,"()=>__DH.mode")=='play': break
            await pg.wait_for_timeout(100)
        await pg.wait_for_timeout(200)
        # switch to english via pause
        await pg.keyboard.press('Escape'); await pg.wait_for_timeout(200)
        for _ in range(8):  # the pause button cycles through the languages
            if await ev(pg,"()=>document.documentElement.lang")=='en': break
            await pg.click('#langBtn2'); await pg.wait_for_timeout(200)
        print('lang after cycling',await ev(pg,"()=>document.documentElement.lang"))
        await pg.screenshot(path=str(OUT/'v4_06_pause_en.png'))
        await pg.keyboard.press('Escape'); await pg.wait_for_timeout(300)
        await pg.screenshot(path=str(OUT/'v4_07_day2_en.png'))
        # ---- Cozy tutorial texts (no timer), the Copper count, touch labels
        pg2=await ctx.new_page();pg2.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        await pg2.goto(URL);await pg2.wait_for_timeout(400)
        await ev(pg2,"()=>{localStorage.removeItem('deephold_tut');const D=__DH;D.setModeRaw('menu');D.META.sel.mode='cozy';D.setLang('en');D.start(777,'m')}");await pg2.wait_for_timeout(200)
        await pg2.click('#introGo');await pg2.wait_for_timeout(300)
        r=await ev(pg2,"()=>{const D=__DH;D.hud();return{txt:document.getElementById('qText').textContent,c:D.S.ore.c,n:D.TUT_C,ph:document.getElementById('phS').textContent,want:D.T('ph_ready'),hold:D.bnHold()}}")
        r2=await ev(pg2,"()=>{const D=__DH;D.S.ore.c=D.TUT_C-2;D.hud();const t=document.getElementById('qText').textContent;D.S.ore.c=6;return t}")
        check('tu_0 counts the Copper still needed (no fixed "4"), and names the key instead of "click and hold"',(f"Collect {r['n']-r['c']} more Copper" in r['txt']) and 'Collect 2 more Copper' in r2 and 'click and hold' not in r['txt'].lower(),[r,r2])
        check('Cozy: the phase panel says ready, not "timer paused"',r['ph']==r['want'],r)
        check('the day banner holds the tutorial marker and tooltip (bnHold)',r['hold']==True,r)
        r=await ev(pg2,"()=>{const D=__DH;D.S.tut=4;D.tick(1);D.S.tut=4;D.hud();return{txt:document.getElementById('qText').innerText,want:D.L.en.tu_4c.replace(/<[^>]+>/g,'').replace('{K_night}',D.KL('night')),ph:document.getElementById('phS').textContent}}")
        check('Cozy step 4 has no "wait for the timer"',r['txt']==r['want'] and 'timer' not in r['txt'],r)
        r=await ev(pg2,"()=>{const D=__DH;D.setDev('touch');D.S.tut=4;D.hud();const nb=document.getElementById('nightBtn');return{nb:nb.textContent,hid:nb.classList.contains('hidden'),txt:document.getElementById('qText').innerText,k:D.KL('night'),t3:D.KL('t3'),mk:D.tutTarget()&&D.tutTarget().label}}")
        check('touch: the night button reads START NIGHT once (no doubled key name), the step text names it',not r['hid'] and r['nb']=='START NIGHT' and 'START NIGHT' in r['txt'] and r['k']=='START NIGHT' and r['mk']=='PRESS START NIGHT WHEN READY',r)
        check('touch: slot keys read SLOT n, not a bare digit',r['t3']=='SLOT 3',r)
        r=await ev(pg2,"()=>{const D=__DH;const o={};D.S.tut=0;D.hud();o.t0=document.getElementById('qText').innerText;D.S.tut=5;D.hud();o.t5=document.getElementById('qText').innerText;D.S.tut=2;D.hud();o.t2=document.getElementById('qText').innerText;const tg=D.tutTarget();o.mk=tg&&tg.label;o.rmb=D.T(D.tchKey('mk_rmb'));D.setDev('kb');o.kmk=D.T(D.tchKey('mk_click'));o.k0=D.F(D.tchKey('tu_0'),{n:2});D.setDev('touch');D.S.tut=4;return o}")
        check('touch: tutorial steps and markers say tap / touch and hold, never "press TAP"',all(w not in r[k].upper() for k in ('t0','t2','t5','mk','rmb') for w in ('PRESS TAP','HOLD TAP')) and 'Touch and hold' in r['t0'] and r['t2'].startswith('Tap ') and (r['mk'] in (None,'TAP HERE')) and r['rmb']=='TOUCH AND HOLD HERE',r)
        check('keyboard: the marker names the key after the verb (PRESS HERE (LEFT-CLICK))',r['kmk']=='PRESS HERE (LEFT-CLICK)' and 'LEFT-CLICK' in r['k0'],r)
        r=await ev(pg2,"()=>{const D=__DH;D.setDev('kb');D.P1.tool=2;D.startNight();return{tool:D.P1.tool}}")
        check('startNight during the tutorial switches the Block tool to the Blaster',r['tool']==0,r)
        await ev(pg2,"()=>__DH.setModeRaw('menu')");await pg2.close()
        # ---- v1.8.2 (ALFA approved): no tutorial in the Daily and Weekly Challenge; they never mark it done, a new profile gets one hint toast
        pg3=await ctx.new_page();pg3.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        await pg3.goto(URL);await pg3.wait_for_timeout(400)
        HINT="()=>__DH.F('tut_new',{m:__DH.T('md_c')})"
        ST="(m)=>{const D=__DH;D.setModeRaw('menu');D.setLang('en');D.META.sel.mode=m;D.META.sel.curses=[];D.META.sel.coop=0;D.start(777,'m');const tq=D.TQ.slice();return{tut:D.S.tut,mode:D.mode,tool:D.P1.tool,daily:D.S.daily,weekly:D.S.weekly,lsTut:localStorage.getItem('deephold_tut'),tq,bn:D.bnHold(),tip:D.S.tip&&D.S.tip.k,toast:document.getElementById('toast').classList.contains('show')?document.getElementById('toast').textContent:''}}"
        hint=await ev(pg3,HINT)
        check('the hint text reads as asked (Cozy named by its mode name)',hint=='New here? Play Cozy first: it has a short tutorial.',hint)
        for m in ['daily','weekly']:
            await ev(pg3,"()=>{__DH.setModeRaw('menu');localStorage.removeItem('deephold_tut');localStorage.removeItem('deephold_save_dy');localStorage.removeItem('deephold_save_wk')}")
            r=await pg3.evaluate(ST,m)
            check(f'{m}: a new profile starts with no tutorial (S.tut -1, straight into play, Blaster, day-1 tip)',r['tut']==-1 and r['mode']=='play' and r['tool']==0 and (r['daily'] if m=='daily' else r['weekly']) and r['tip']=='tp_1',r)
            check(f'{m}: the hint is queued once and waits for the day banner (not shown under it)',r['tq'].count(hint)==1 and r['bn'] and r['toast']!=hint,r)
            await ev(pg3,"()=>__DH.tick(130)");await pg3.wait_for_timeout(50)
            t=await ev(pg3,"()=>({toast:document.getElementById('toast').textContent,show:document.getElementById('toast').classList.contains('show'),tq:__DH.TQ.slice(),bn:__DH.bnHold(),tut:__DH.S.tut})")
            check(f'{m}: after the banner the hint toast shows, and is not queued again',t['show'] and t['toast']==hint and hint not in t['tq'] and not t['bn'] and t['tut']==-1,t)
            await ev(pg3,"()=>{__DH.tick(150);__DH.save()}");await pg3.wait_for_timeout(50)
            t=await ev(pg3,"()=>({tq:__DH.TQ.slice(),lsTut:localStorage.getItem('deephold_tut'),tut:__DH.S.tut})")
            check(f'{m}: the tutorial is not marked done (deephold_tut still unset), no second hint',t['lsTut'] is None and hint not in t['tq'] and t['tut']==-1,t)
            # the profile has done the tutorial: no hint
            await ev(pg3,"()=>{__DH.setModeRaw('menu');localStorage.setItem('deephold_tut','1');document.getElementById('toast').classList.remove('show');__DH.TPEND.length=0}")  # the last game's toast is gone
            r=await pg3.evaluate(ST,m)
            await ev(pg3,"()=>__DH.tick(130)")
            t=await ev(pg3,"()=>({toast:document.getElementById('toast').classList.contains('show')?document.getElementById('toast').textContent:'',tq:__DH.TQ.slice(),pend:__DH.TPEND.slice()})")
            check(f'{m}: with the tutorial done there is no hint',r['tut']==-1 and hint not in r['tq'] and t['toast']!=hint and hint not in t['tq'] and hint not in t['pend'],[r,t])
        # Challenge and Cozy keep the tutorial for a new profile (intro screen first)
        for m in ['challenge','cozy']:
            await ev(pg3,"()=>{__DH.setModeRaw('menu');localStorage.removeItem('deephold_tut')}")
            r=await pg3.evaluate(ST,m)
            check(f'{m}: a new profile still gets the tutorial (S.tut 0, intro screen, no hint)',r['tut']==0 and r['mode']=='intro' and hint not in r['tq'],r)
        # the Tutorial button with Daily/Weekly picked starts a Cozy game with the tutorial
        for m in ['daily','weekly']:
            await pg3.evaluate("(m)=>{const D=__DH;D.setModeRaw('menu');localStorage.setItem('deephold_tut','1');localStorage.removeItem('deephold_save');D.META.sel.mode=m;document.getElementById('tutBtn').click()}",m);await pg3.wait_for_timeout(200)
            r=await ev(pg3,"()=>({tut:__DH.S.tut,mode:__DH.mode,sel:__DH.META.sel.mode,cozy:__DH.S.cozy,daily:__DH.S.daily,weekly:__DH.S.weekly})")
            check(f'the Tutorial button with {m} picked starts Cozy with the tutorial',r['tut']==0 and r['mode']=='intro' and r['sel']=='cozy' and r['cozy'] and not r['daily'] and not r['weekly'],r)
        # an old Daily save in the middle of the tutorial (S.tut 2, Block tool) loads with the tutorial ended, not marked done
        await ev(pg3,"()=>{__DH.setModeRaw('menu');localStorage.removeItem('deephold_tut')}")
        await pg3.evaluate(ST,'daily');await ev(pg3,"()=>__DH.save()")
        for how in ['loadRaw','cont']:
            await ev(pg3,"()=>{__DH.setModeRaw('menu');const k='deephold_save_dy',d=JSON.parse(localStorage.getItem(k));d.S.tut=2;localStorage.setItem(k,JSON.stringify(d));__DH.META.sel.mode='cozy'}")
            r=await pg3.evaluate("(how)=>{const D=__DH;const ok=how==='cont'?(D.cont('dy'),true):D.loadRaw('dy');if(how==='loadRaw')D.setModeRaw('play');D.tick(30);return{ok,tut:D.S.tut,daily:D.S.daily,mode:D.mode,tool:D.P1.tool,lsTut:localStorage.getItem('deephold_tut'),q:(()=>{const q=document.getElementById('quest');return !q.classList.contains('hidden')&&!q.classList.contains('tip')&&document.getElementById('qStep').textContent})()}}",how)
            check(f'old Daily save with S.tut 2 ({how}): the tutorial is ended (S.tut -1, no tutorial step box, not the Block/Torch tool), not marked done',r['ok'] and r['tut']==-1 and r['daily'] and r['mode']=='play' and r['tool'] not in (2,3) and r['lsTut'] is None and not r['q'],r)
        await ev(pg3,"()=>{__DH.setModeRaw('menu');localStorage.removeItem('deephold_save_dy');localStorage.removeItem('deephold_save_wk');localStorage.removeItem('deephold_save')}");await pg3.close()
        print('\n'.join(errs) or 'NO ERRORS')
        await b.close()
asyncio.run(main())
