import os,sys,pathlib,json
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# Player-safety checks: autosave (pause, night start, timer, closing the tab), day timer kept on reload, old saves still load,
# confirm before a game is deleted, main menu button, leaving at night, refund of a turret being placed, error box.
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        pg=await b.new_page(viewport={'width':1280,'height':760});errs=[];fails=[]
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        pg.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' and 'boom-test' not in m.text else None)
        ev=pg.evaluate
        def check(name,ok,detail=''):
            print(('ok   ' if ok else 'FAIL ')+name+(f' -> {detail}' if detail!='' else ''))
            if not ok: fails.append(name)
        sv=lambda: ev("()=>JSON.parse(localStorage.getItem('deephold_save_ch')||'null')")   # this test plays Challenge, which has its own slot
        await pg.goto(GAME);await pg.wait_for_timeout(300)
        await ev("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1')}");await pg.reload();await pg.wait_for_timeout(500)
        # ---- start a Challenge game: no confirm on a fresh install
        await pg.click('#startBtn');await pg.wait_for_timeout(500)
        check('no confirm without a saved game',await ev("()=>__DH.mode")=='modes')
        await pg.click('#mdChal');await pg.wait_for_timeout(700)
        check('nothing saved yet',await sv() is None)
        # ---- pause saves, including the day timer
        await ev("()=>{const D=__DH;D.S.ore.c=77;D.S.t=40}")
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(300)
        d=await sv();check('pause saves the game',bool(d) and d['S']['ore']['c']==77,d and d['S']['ore'])
        check('day timer is in the save',bool(d) and 30<d['S'].get('t',-1)<=40,d and d['S'].get('t'))
        check('"Game saved" tag shown',await ev("()=>document.getElementById('savedTag').classList.contains('show')"))
        await pg.reload();await pg.wait_for_timeout(600)
        check('Continue offered after closing the tab',await pg.is_visible('#contBtn'))
        await pg.click('#contBtn');await pg.wait_for_timeout(500)
        st=await ev("()=>({c:__DH.S.ore.c,t:__DH.S.t,day:__DH.S.day,mode:__DH.mode})")
        check('ore kept',st['c']==77,st);check('day timer continues instead of resetting',25<st['t']<=40,st['t'])
        # ---- New Game asks first
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(300)
        await pg.click('#restartBtn');await pg.wait_for_timeout(500)
        check('New Game asks for confirmation',await ev("()=>__DH.mode")=='ask' and await pg.is_visible('#ask'))
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(300)
        check('Esc cancels, still paused',await ev("()=>__DH.mode")=='paused')
        check('game still saved after cancel',(await sv() or {}).get('S',{}).get('ore',{}).get('c')==77)
        await pg.click('#restartBtn');await pg.wait_for_timeout(500);await pg.click('#askNo');await pg.wait_for_timeout(300)
        check('Cancel button keeps the game',await ev("()=>__DH.mode")=='paused' and await ev("()=>__DH.S.ore.c")==77)
        await pg.click('#restartBtn');await pg.wait_for_timeout(500);await pg.click('#askYes');await pg.wait_for_timeout(700)
        st=await ev("()=>({c:__DH.S.ore.c,day:__DH.S.day,mode:__DH.mode})")
        check('confirming starts a fresh game',st['mode']=='play' and st['c']!=77 and st['day']==1,st)
        # ---- main menu button saves and the menu asks before overwriting
        await ev("()=>{__DH.S.ore.c=55}")
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(300);await pg.click('#pMenuBtn');await pg.wait_for_timeout(600)
        check('Main menu button works',await ev("()=>__DH.mode")=='menu' and await pg.is_visible('#contBtn'))
        check('game saved on the way out',(await sv() or {}).get('S',{}).get('ore',{}).get('c')==55)
        await pg.click('#startBtn');await pg.wait_for_timeout(600)
        check('mode picker offers Continue and Start over for the saved mode',await ev("()=>__DH.mode")=='modes' and await pg.is_visible('#mdChalS') and await pg.is_visible('#mdChalNew') and not await pg.is_visible('#mdCozyNew'),await pg.inner_text('#mdChalS'))
        await pg.click('#mdChalNew');await pg.wait_for_timeout(500)
        check('Start over asks first',await ev("()=>__DH.mode")=='ask');await pg.click('#askNo');await pg.wait_for_timeout(300)
        check('cancel returns to the mode picker',await ev("()=>__DH.mode")=='modes');await pg.click('#mdBack');await pg.wait_for_timeout(300)
        await pg.click('#tutBtn');await pg.wait_for_timeout(500)
        check('Tutorial button asks when a game exists',await ev("()=>__DH.mode")=='ask');await pg.click('#askNo');await pg.wait_for_timeout(300)
        check('quit buttons hidden in the browser',not await pg.is_visible('#mQuitBtn'))
        # ---- leaving at night: warned, and the night is replayed from its start
        await pg.click('#contBtn');await pg.wait_for_timeout(500)
        await ev("()=>{const D=__DH;D.S.ore.c=61;D.startNight(false);D.tick(40)}")
        d=await sv();check('night start saves',bool(d) and d['S']['ore']['c']>=61,d and d['S']['ore']['c'])
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(300);await pg.click('#pMenuBtn');await pg.wait_for_timeout(500)
        check('leaving at night asks first',await ev("()=>__DH.mode")=='ask');await pg.click('#askYes');await pg.wait_for_timeout(500)
        await pg.click('#contBtn');await pg.wait_for_timeout(500)
        st=await ev("()=>({ph:__DH.S.phase,day:__DH.S.day,n:__DH.enemies.length,t:__DH.S.t})")
        check('night is replayed from the day',st['ph']=='day' and st['day']==1 and st['n']==0 and st['t']>=3,st)
        # ---- a turret being placed is refunded when the tab closes
        await ev("()=>{const D=__DH;D.S.ore.c=50;D.openShop();D.buy('t:bolt')}");await pg.wait_for_timeout(200)
        mid=await ev("()=>({c:__DH.S.ore.c,placing:!!__DH.S.placing,n:__DH.turrets.length})")
        await pg.reload();await pg.wait_for_timeout(600);await pg.click('#contBtn');await pg.wait_for_timeout(500)
        st=await ev("()=>({c:__DH.S.ore.c,n:__DH.turrets.length})")
        check('unplaced turret refunded on close',mid['placing'] and mid['c']==40 and st['c']==50 and st['n']==mid['n'],[mid,st])
        # ---- timed autosave (every 20 s by day)
        await ev("()=>{__DH.S.ore.c=91}");await pg.wait_for_timeout(21500)
        check('timed autosave',(await sv() or {}).get('S',{}).get('ore',{}).get('c')==91)
        # ---- saves made before this version (no timer field) still load
        await ev("()=>{const d=JSON.parse(localStorage.getItem('deephold_save_ch'));delete d.S.t;__DH.setModeRaw('menu');localStorage.setItem('deephold_save_ch',JSON.stringify(d))}")
        await pg.reload();await pg.wait_for_timeout(600);await pg.click('#contBtn');await pg.wait_for_timeout(500)
        st=await ev("()=>({t:__DH.S.t,c:__DH.S.ore.c,mode:__DH.mode})");check('old save loads with a full day',st['mode']=='play' and st['c']==91 and st['t']>70,st)
        # ---- one save per mode: starting Cozy keeps the Challenge game, and the other way round
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(300);await pg.click('#pMenuBtn');await pg.wait_for_timeout(600)
        await pg.click('#startBtn');await pg.wait_for_timeout(600);await pg.click('#mdCozy');await pg.wait_for_timeout(800)
        st=await ev("()=>({cozy:__DH.S.cozy,day:__DH.S.day,c:__DH.S.ore.c,mode:__DH.mode})");check('Cozy starts fresh without asking',st['mode']=='play' and st['cozy'] and st['c']!=91,st)
        await ev("()=>{__DH.S.ore.c=33}");await pg.keyboard.press('Escape');await pg.wait_for_timeout(300);await pg.click('#pMenuBtn');await pg.wait_for_timeout(600)
        keys=await ev("()=>Object.keys(localStorage).filter(k=>k.startsWith('deephold_save')).sort()");check('two save slots',keys==['deephold_save','deephold_save_ch'],keys)
        check('Continue names the last played mode',await ev("()=>document.getElementById('contBtn').textContent.includes(document.querySelector('#mdCozy b').textContent)"),await pg.inner_text('#contBtn'))
        await pg.click('#startBtn');await pg.wait_for_timeout(600);await pg.click('#mdChal');await pg.wait_for_timeout(700)
        st=await ev("()=>({cozy:__DH.S.cozy,c:__DH.S.ore.c})");check('Challenge card continues the Challenge game',st['cozy']==False and st['c']==91,st)
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(300);await pg.click('#pMenuBtn');await pg.wait_for_timeout(600)
        await pg.click('#startBtn');await pg.wait_for_timeout(600);await pg.click('#mdCozy');await pg.wait_for_timeout(700)
        st=await ev("()=>({cozy:__DH.S.cozy,c:__DH.S.ore.c})");check('Cozy card continues the Cozy game',st['cozy'] and st['c']==33,st)
        # an old Challenge save under the original key moves to its own slot
        await ev("()=>{__DH.setModeRaw('menu');const ch=localStorage.getItem('deephold_save_ch');localStorage.removeItem('deephold_save_ch');localStorage.setItem('deephold_save',ch)}")
        await pg.reload();await pg.wait_for_timeout(600)
        keys=await ev("()=>Object.keys(localStorage).filter(k=>k.startsWith('deephold_save')).sort()");check('old Challenge save moved to its slot',keys==['deephold_save_ch'],keys)
        await pg.click('#contBtn');await pg.wait_for_timeout(600)
        # ---- error box
        await ev("()=>window.dispatchEvent(new ErrorEvent('error',{message:'boom-test',error:new Error('boom-test')}))");await pg.wait_for_timeout(300)
        check('error box shown',await pg.is_visible('#errBox'))
        log=await ev("()=>JSON.parse(localStorage.getItem('dh_errlog')||'[]')")
        check('error kept for the report',len(log)==1 and 'boom-test' in log[0]['m'] and 'day' in log[0]['w'],log and log[0]['w'])
        check('game keeps running after an error',await ev("()=>__DH.mode")=='play')
        await pg.click('#errBox [data-e="copy"]');await pg.wait_for_timeout(200)
        check('copy button answers',len(await pg.inner_text('#errBox [data-e="copy"]'))>12)
        await pg.click('#errBox [data-e="hide"]');await pg.wait_for_timeout(200);check('error box can be hidden',not await pg.is_visible('#errBox'))
        check('error log is not part of the cloud save keys',await ev("()=>!Object.keys(localStorage).some(k=>k.startsWith('deephold_')&&k.includes('err'))"))
        if errs: print('\n'.join(errs))
        print('NO ERRORS' if not fails and not errs else f'FAILED: {fails} {len(errs)} page error(s)');await b.close()
asyncio.run(main())
