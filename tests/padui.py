# Gamepad menus: focus stays on the bought item after a list re-renders, screens open with a button focused,
# long screens scroll, View/R3 close what they opened, B leaves Game Over and the Credits, hold D-pad down sells,
# and prompts name controller buttons while the controller is in use.
import os,sys,pathlib,asyncio
from playwright.async_api import async_playwright
CHROME=os.environ.get("CHROME") or None
URL=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
MOCK="""()=>{window.__gp={id:'Mock Xbox Controller',connected:true,axes:[0,0,0,0],buttons:Array.from({length:17},()=>({pressed:false,value:0}))};navigator.getGamepads=()=>[window.__gp]}"""
async def main():
    errs=[];ok=[]
    def check(name,cond,info=''):
        (ok if cond else errs).append(name+('' if cond else f' -- {info}'))
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        pg=await b.new_page(viewport={'width':1280,'height':800})
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        ev=pg.evaluate
        async def btn(i,on): await ev(f"()=>{{__gp.buttons[{i}].pressed={str(on).lower()};__gp.buttons[{i}].value={1 if on else 0}}}")
        async def tap(i,hold=90):
            await btn(i,True);await pg.wait_for_timeout(hold);await btn(i,False);await pg.wait_for_timeout(110)
        A,B,X,Y,LB,RB,VIEW,START,L3,R3,UP,DOWN,LEFT,RIGHT=0,1,2,3,4,5,8,9,10,11,12,13,14,15
        await pg.goto(URL);await pg.wait_for_timeout(300)
        await ev("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_set',JSON.stringify({lang:'en'}))}");await pg.reload();await pg.wait_for_timeout(500)
        await ev(MOCK);await pg.wait_for_timeout(100)
        # the first press switches the prompts to controller buttons and focuses the default button
        await tap(DOWN);await pg.wait_for_timeout(100)
        check('prompts switch to the controller',await ev("()=>__DH.INDEV")=='pad' and 'Y' in await ev("()=>__DH.T('tu_1')"),await ev("()=>__DH.T('tu_1')"))
        check('menu has a focused button',await ev("()=>document.activeElement&&document.activeElement.closest('#menu')!==null"))
        # Rift Lab: buying keeps focus on the same button
        await ev("()=>{__DH.META.shards=500;__DH.openLab()}");await pg.wait_for_timeout(250)
        foc=await ev("()=>document.activeElement.className+' '+(document.activeElement.dataset.lab||'')")
        check('Rift Lab opens with a button focused','buy' in foc or 'btn' in foc or 'x' in foc,foc)
        r=await ev("""()=>{const bs=[...document.querySelectorAll('#lab [data-lab^="m:"]:not([disabled]),#lab [data-lab^="p:"]:not([disabled])')];return bs.map(x=>x.dataset.lab)}""")
        if not r: r=await ev("""()=>[...document.querySelectorAll('#lab [data-lab]:not([disabled])')].map(x=>x.dataset.lab)""")
        if r:
            key=r[0]
            await ev(f"""()=>{{const x=document.querySelector('#lab [data-lab="{key}"]');x.focus();x.classList.add('pf')}}""")
            s0=await ev("()=>__DH.META.shards")
            await tap(A);await pg.wait_for_timeout(150)
            s1=await ev("()=>__DH.META.shards");k1=await ev("()=>{const a=document.activeElement;return a&&a.dataset?a.dataset.lab||a.id:''}")
            pf=await ev("()=>{const a=document.querySelector('#lab .pf');return a?a.dataset.lab||a.id:''}")
            check('Rift Lab purchase spends shards',s1<s0,[s0,s1])
            check('Rift Lab keeps focus on the bought item',pf==key,[key,k1,pf])
            await tap(A);await pg.wait_for_timeout(150)
            s2=await ev("()=>__DH.META.shards");pf2=await ev("()=>{const a=document.querySelector('#lab .pf');return a?a.dataset.lab||a.id:''}")
            check('second A acts on the same item only',pf2==key and (s2==s1 or s2<s1),[key,pf2,s1,s2])
            st0=await ev("()=>document.querySelector('#lab .sheet').scrollTop")
            for i in range(30): await tap(DOWN,60)
            st1=await ev("()=>document.querySelector('#lab .sheet').scrollTop")
            check('D-pad scrolls the long Rift Lab screen',st1>st0+300,[st0,st1])
        else: errs.append('no lab button found')
        await tap(B);await pg.wait_for_timeout(150);check('B closes the Rift Lab',await ev("()=>__DH.mode")=='menu')
        # start a game; the shop keeps focus on the bought upgrade
        await ev("()=>{__DH.start(12345)}");await pg.wait_for_timeout(300)
        if await ev("()=>__DH.mode")=='intro':
            await tap(A);await pg.wait_for_timeout(200)
        for _ in range(3):
            if await ev("()=>__DH.mode")=='play': break
            await tap(A);await pg.wait_for_timeout(250)
        check('game started',await ev("()=>__DH.mode")=='play',await ev("()=>__DH.mode"))
        await ev("()=>{const S=__DH.S;S.ore.c=5000;S.ore.i=5000;S.ore.x=5000;S.ore.b=500}")
        await tap(Y);await pg.wait_for_timeout(200)
        check('shop opens with a buy button focused',await ev("()=>{const a=document.activeElement;return __DH.mode==='shop'&&a&&a.classList.contains('buy')}"),await ev("()=>document.activeElement.outerHTML.slice(0,80)"))
        await tap(RB);await tap(RB);await pg.wait_for_timeout(100)
        await tap(DOWN);await tap(RIGHT);await pg.wait_for_timeout(100)
        key=await ev("()=>{const a=document.querySelector('#shop .pf');return a&&a.dataset.buy||''}")
        lv0=await ev("()=>JSON.stringify(__DH.S.up||{})")
        await tap(A);await pg.wait_for_timeout(150)
        k1=await ev("()=>{const a=document.querySelector('#shop .pf');return a&&a.dataset.buy||''}")
        await tap(A);await pg.wait_for_timeout(150)
        k2=await ev("()=>{const a=document.querySelector('#shop .pf');return a&&a.dataset.buy||''}")
        check('shop keeps focus on the bought upgrade',key and k1==key and k2==key,[key,k1,k2,lv0,await ev("()=>JSON.stringify(__DH.S.up||{})")])
        await tap(Y);await pg.wait_for_timeout(150);check('Y closes the shop',await ev("()=>__DH.mode")=='play')
        # View / R3 toggle the map and the journal
        await tap(VIEW);await pg.wait_for_timeout(200);m1=await ev("()=>__DH.mode")
        await tap(VIEW);await pg.wait_for_timeout(200);m2=await ev("()=>__DH.mode")
        check('View opens and closes the map',m1=='map' and m2=='play',[m1,m2])
        await tap(R3);await pg.wait_for_timeout(250);j1=await ev("()=>__DH.mode")
        st0=await ev("()=>document.querySelector('#journal .sheet').scrollTop")
        for i in range(6): await tap(DOWN,60)
        st1=await ev("()=>document.querySelector('#journal .sheet').scrollTop")
        await tap(R3);await pg.wait_for_timeout(200);j2=await ev("()=>__DH.mode")
        check('R3 opens and closes the journal',j1=='journal' and j2=='play',[j1,j2])
        check('D-pad scrolls the journal',st1>st0,[st0,st1])
        # hold D-pad down on a turret sells it, a short press upgrades it
        r=await ev("""()=>{const D=__DH,T=D.tiles,c=Math.floor(D.core.x/20),top=x=>{let y=0;while(!T[y*240+x])y++;return y};const tx=c+4;
          D.openShop();D.buy('t:bolt');D.mouse.x=tx*20+10-D.cam.x;D.mouse.y=(top(tx)-1)*20+10-D.cam.y;D.tryPlace();D.setModeRaw('play');
          const t=D.turrets.find(q=>q.tx===tx);if(!t)return null;D.P.x=t.x;D.P.y=t.y-10;D.tick(2);D.mouse.x=t.x+10-D.cam.x;D.mouse.y=t.y+10-D.cam.y;D.tick(1);return {lvl:t.lvl,n:D.turrets.length}}""")
        if r:
            await tap(DOWN,90);await ev("()=>{const D=__DH,t=D.turrets[D.turrets.length-1];D.mouse.x=t.x+10-D.cam.x;D.mouse.y=t.y+10-D.cam.y}")
            lv=await ev("()=>__DH.turrets[__DH.turrets.length-1].lvl")
            check('short D-pad down upgrades the turret',lv==r['lvl']+1,[r,lv])
            await btn(DOWN,True);await pg.wait_for_timeout(1000);await btn(DOWN,False);await pg.wait_for_timeout(150)
            check('holding D-pad down sells the turret',await ev("()=>__DH.turrets.length")==r['n']-1,[r,await ev("()=>__DH.turrets.length")])
        else: errs.append('could not place a turret')
        # Game Over: B goes to the main menu
        await ev("()=>{__DH.S.cozy=false;__DH.gameOver()}");await pg.wait_for_timeout(300)
        check('Game Over opens with a button focused',await ev("()=>__DH.mode==='over'&&document.activeElement&&document.activeElement.closest('#over')!==null"),await ev("()=>__DH.mode"))
        await tap(B);await pg.wait_for_timeout(200)
        check('B on Game Over goes to the main menu',await ev("()=>__DH.mode")=='menu',await ev("()=>__DH.mode"))
        # Credits: opens with its close button focused, B goes back to the main menu
        await ev("()=>__DH.openCredits()");await pg.wait_for_timeout(250)
        check('Credits opens with a button focused',await ev("()=>__DH.mode==='cred'&&document.activeElement&&document.activeElement.closest('#cred')!==null"),await ev("()=>__DH.mode"))
        await tap(B);await pg.wait_for_timeout(200)
        check('B closes the Credits',await ev("()=>__DH.mode")=='menu',await ev("()=>__DH.mode"))
        # Photo mode names the controller (stick, A/B) while the controller is in use, the drag/tap text on touch
        ph=await ev("""()=>{const D=__DH;localStorage.removeItem('deephold_save');D.META.sel.mode='cozy';D.start(4242,'m');D.setModeRaw('play');D.openPhoto();const a=document.getElementById('photoTip').textContent;D.closePhoto();
          D.setDev('touch');D.openPhoto();const t=document.getElementById('photoTip').textContent;D.closePhoto();D.setDev('pad');D.setModeRaw('menu');return[a,t,D.F('pm_tip_p',{s:'LS',a:'A',b:'B'}),D.T('pm_tip_t')]}""")
        check('Photo mode tip names the controller on a pad and the drag/tap text on touch',ph[0]==ph[2] and ph[1]==ph[3],ph)
        # keyboard brings keyboard prompts back
        await pg.keyboard.press('Shift');await pg.wait_for_timeout(100)
        check('keyboard switches the prompts back',await ev("()=>__DH.INDEV")=='kb' and '<kbd>B</kbd>' in await ev("()=>__DH.T('tu_1')"))
        await b.close()
    for o in ok: print('  ok  ',o)
    for e in errs: print('  FAIL',e)
    print(errs and f'{len(errs)} FAILED' or 'NO ERRORS');sys.exit(1 if errs else 0)
asyncio.run(main())
