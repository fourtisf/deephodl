import os,sys,pathlib
CHROME=os.environ.get("CHROME") or None
OUT=pathlib.Path(__file__).resolve().parent/"out";OUT.mkdir(exist_ok=True)
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# Touch controls on a phone-sized landscape screen (844x390): on-screen move / jump / action buttons, a finger on the
# world digs and places, two fingers work at once, and a portrait phone is asked to rotate.
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        ctx=await b.new_context(viewport={'width':844,'height':390},has_touch=True,is_mobile=True,device_scale_factor=2)
        pg=await ctx.new_page();cdp=await ctx.new_cdp_session(pg);errs=[];fails=[]
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        pg.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
        ev=pg.evaluate
        def check(name,ok,detail=''):
            print(('ok   ' if ok else 'FAIL ')+name+(f' -> {detail}' if detail!='' else ''))
            if not ok: fails.append(name)
        async def touch(kind,pts): await cdp.send('Input.dispatchTouchEvent',{'type':kind,'touchPoints':[{'x':x,'y':y,'id':i} for (x,y,i) in pts]})
        async def center(sel,fx=.5,fy=.5):
            r=await pg.eval_on_selector(sel,"e=>{const r=e.getBoundingClientRect();return [r.left,r.top,r.width,r.height]}");return (r[0]+r[2]*fx,r[1]+r[3]*fy)
        await pg.goto(GAME);await pg.wait_for_timeout(300)
        await ev("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1')}");await pg.reload();await pg.wait_for_timeout(600)
        check('touch layer hidden before any touch',not await pg.is_visible('#touch'))
        check('no rotate hint in landscape',not await pg.is_visible('#rot'))
        await pg.tap('#startBtn');await pg.wait_for_timeout(600);await pg.tap('#mdCozy');await pg.wait_for_timeout(900)
        check('game started by tapping',await ev("()=>__DH.mode")=='play')
        check('touch layer shown in play',await pg.is_visible('#tMove') and await pg.is_visible('#tbJump'))
        await pg.screenshot(path=str(OUT/'touch_play.png'))
        # ---- move right, then slide to the left half without lifting
        x0=await ev("()=>__DH.P.x");mx,my=await center('#tMove',.75);lx,ly=await center('#tMove',.25)
        await touch('touchStart',[(mx,my,1)]);await pg.wait_for_timeout(500);x1=await ev("()=>__DH.P.x")
        await touch('touchMove',[(lx,ly,1)]);await pg.wait_for_timeout(700);x2=await ev("()=>__DH.P.x")
        await touch('touchEnd',[]);await pg.wait_for_timeout(250);x3=await ev("()=>__DH.P.x");await pg.wait_for_timeout(250)
        check('move right',x1-x0>20,round(x1-x0));check('slide to move left',x2<x1-20,round(x2-x1))
        check('stops when the finger lifts',abs(await ev("()=>__DH.P.x")-x3)<3)
        # ---- jump
        y0=await ev("()=>__DH.P.y");jx,jy=await center('#tbJump')
        await touch('touchStart',[(jx,jy,2)]);await pg.wait_for_timeout(220);y1=await ev("()=>__DH.P.y");await touch('touchEnd',[]);await pg.wait_for_timeout(900)
        check('jump button',y1<y0-4,round(y0-y1))
        # ---- hold a finger on rock to dig, while another finger holds "move"
        await ev("()=>{__DH.S.weapons=['blaster']}")
        t=await ev("()=>{const D=__DH,W=240,tx=Math.floor((D.P.x+7)/20)+1;let ty=Math.floor(D.P.y/20);while(!D.tiles[ty*W+tx])ty++;return {x:tx*20+10-D.cam.x,y:ty*20+10-D.cam.y}}")
        m0=await ev("()=>__DH.S.mined")
        await touch('touchStart',[(t['x'],t['y'],3)]);await pg.wait_for_timeout(300)
        await touch('touchStart',[(t['x'],t['y'],3),(mx,my,4)]);await pg.wait_for_timeout(200)
        both=await ev("()=>({l:__DH.mouse.l,keys:Object.keys(__DH.keys).filter(k=>__DH.keys[k]).length})")
        check('two fingers at once (dig + move)',both['l'] and both['keys']>=1,both)
        await touch('touchEnd',[(t['x'],t['y'],3)])
        for _ in range(40):   # keep holding until a tile breaks (allow for a slow machine)
            if await ev("()=>__DH.S.mined")>m0: break
            await pg.wait_for_timeout(200)
        check('touch and hold digs',await ev("()=>__DH.S.mined")>m0,await ev("()=>__DH.S.mined")-m0)
        await touch('touchEnd',[]);await pg.wait_for_timeout(200)
        check('digging stops when the finger lifts',await ev("()=>__DH.mouse.l")==False)
        # ---- shop, build, place a turret by tapping the world
        await ev("()=>{const D=__DH;D.S.ore.c=60;D.S.ore.i=20;D.P.x=D.core.x+70;D.P.y=D.core.y;D.P.vy=0;D.tick(20)}");await pg.wait_for_timeout(400)
        await pg.tap('#forgeBtn');await pg.wait_for_timeout(900)
        check('shop opens by tapping',await ev("()=>__DH.mode")=='shop')
        await pg.tap('[data-buy="t:bolt"]');await pg.wait_for_timeout(500)
        cell=await ev("()=>{const D=__DH,c=Math.floor(D.core.x/20)+5,T=D.tiles;let y=0;while(!T[y*240+c])y++;return {x:c*20+10-D.cam.x,y:(y-1)*20+10-D.cam.y}}")
        n0=await ev("()=>__DH.turrets.length");await pg.touchscreen.tap(cell['x'],cell['y']);await pg.wait_for_timeout(400)
        check('tap places the turret',await ev("()=>__DH.turrets.length")==n0+1)
        # ---- tap the turret: upgrade / sell buttons appear and work
        await pg.touchscreen.tap(cell['x'],cell['y']);await pg.wait_for_timeout(400)
        check('upgrade and sell buttons appear for a tapped turret',await pg.is_visible('#tbUp') and await pg.is_visible('#tbSell'),await pg.inner_text('#tbUp')+'/'+await pg.inner_text('#tbSell'))
        ux,uy=await center('#tbUp');await touch('touchStart',[(ux,uy,5)]);await touch('touchEnd',[]);await pg.wait_for_timeout(300)
        check('upgrade button',await ev("()=>__DH.turrets[__DH.turrets.length-1].lvl")==2)
        r=await ev("()=>{const D=__DH;D.hud();return{hid:D.ttHid(),up:!document.getElementById('tbUp').classList.contains('hidden')}}")
        check('pressing UP keeps the turret tooltip (new level and cost) shown with the buttons',not r['hid'] and r['up'],r)
        r=await ev("()=>{const D=__DH;D.mouse.mt=performance.now()-3000;D.hud();return{hid:D.ttHid(),up:!document.getElementById('tbUp').classList.contains('hidden'),sell:!document.getElementById('tbSell').classList.contains('hidden')}}")
        check('2.5 s after the last tap the tooltip and its Upgrade/Sell buttons hide together',r['hid'] and not r['up'] and not r['sell'],r)
        await pg.touchscreen.tap(cell['x'],cell['y']);await pg.wait_for_timeout(300)
        sx,sy=await center('#tbSell');await touch('touchStart',[(sx,sy,6)]);await touch('touchEnd',[]);await pg.wait_for_timeout(300)
        check('sell button',await ev("()=>__DH.turrets.length")==n0)
        # ---- pause button, then resume
        ex,ey=await center('#tbEsc');await touch('touchStart',[(ex,ey,7)]);await touch('touchEnd',[]);await pg.wait_for_timeout(500)
        check('pause button',await ev("()=>__DH.mode")=='paused' and not await pg.is_visible('#touch'))
        await pg.screenshot(path=str(OUT/'touch_pause.png'))
        await pg.tap('#resumeBtn');await pg.wait_for_timeout(400);check('resume by tapping',await ev("()=>__DH.mode")=='play')
        # ---- portrait phone: asked to rotate
        await pg.set_viewport_size({'width':390,'height':844});await pg.wait_for_timeout(400)
        check('rotate hint in portrait',await pg.is_visible('#rot') and len((await pg.inner_text('#rot')).strip())>8)
        await pg.screenshot(path=str(OUT/'touch_portrait.png'))
        if errs: print('\n'.join(errs))
        print('NO ERRORS' if not fails and not errs else f'FAILED: {fails} {len(errs)} page error(s)');await b.close()
asyncio.run(main())
