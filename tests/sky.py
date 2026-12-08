import os,sys,pathlib,json
CHROME=os.environ.get("CHROME") or None
OUT=pathlib.Path(__file__).resolve().parent/"out";OUT.mkdir(exist_ok=True)
SHOTS=pathlib.Path(os.environ.get("SKY_SHOTS") or OUT)
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# Sky ceiling (bug fix): flying high with the jetpack used to take the player above the top of the world, where the camera (clamped
# to the world) no longer followed, so the character left the screen. Now a player's top never goes above SKY_CEIL (14 tiles from
# the world top); rising speed fades out over SKY_FADE under it. With the camera clamped at the world top the player then stays
# inside the view and below the top HUD panels (#tl, #phase, .panel.tr), at home, in the 3 other worlds (Crystal Wilds: low
# gravity) and with co-op player 2. Screenshots: tests/out/sky_*.png (or $SKY_SHOTS). Note: __DH.tick(n) runs n frames of 1/30 s.
SETUP="""(a)=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode='cozy';D.META.sel.diff=0;D.META.sel.curses=[];D.META.sel.char='miner';D.META.sel.coop=a[1]||0;D.start(a[0],'m');D.setModeRaw('play');D.S.tip=null;D.S.tut=-1;
  D.enemies.length=0;D.S.spawnQ=[];D.S.caveT=1e9;D.S.phase='day';D.TQ.length=0;D.turrets.length=0;return D.W}"""
GO="""(n)=>{const D=__DH;D.S.day=10;D.tick(75);D.owTravel(n);D.setModeRaw('play');D.S.caveT=1e9;D.enemies.length=0;D.OWH.l.length=0;D.TQ.length=0;return D.AWAY&&D.AWAY.n}"""
# hold jump with endless fuel for n frames; returns the highest point (smallest top y) of every player and the end state
FLY="""(n)=>{const D=__DH,ps=[D.P1,D.P2].filter(Boolean);D.keys[' ']=true;D.PIN.jump=true;D.S.fuelMax=999;const lo=ps.map(p=>p.y);
  for(const p of ps){p.fuel=999;p.vx=0}for(let i=0;i<n;i++){for(const p of ps){p.fuel=999;if(p.dead){p.dead=false;p.hp=p.maxHp}}D.tick(1);ps.forEach((p,k)=>{lo[k]=Math.min(lo[k],p.y)})}
  return{lo,y:ps.map(p=>p.y),vy:ps.map(p=>p.vy),ceil:ps.map(p=>D.skyTop(p))}}"""
MOCK="""()=>{window.__gps=[{id:'Mock Pad 0',index:0,connected:true,axes:[0,0,0,0],buttons:Array.from({length:17},(_,k)=>({pressed:k===0,value:k===0?1:0}))}];navigator.getGamepads=()=>window.__gps}"""
STOP="()=>{const D=__DH;D.keys[' ']=false;D.PIN.jump=false}"
# screen rects (CSS px) of the players and the top HUD panels
VIEW="""()=>{const D=__DH,iw=innerWidth,ih=innerHeight,GZ=Math.max(1,Math.round(Math.min(ih/800,iw/1200)*2)/2);
  const pl=[D.P1,D.P2].filter(Boolean).map(p=>({l:(p.x-D.cam.x)*GZ,t:(p.y-D.cam.y)*GZ,r:(p.x+p.w-D.cam.x)*GZ,b:(p.y+p.h-D.cam.y)*GZ}));
  const hud=[...document.querySelectorAll('#tl,#phase,.panel.tr')].filter(e=>e.offsetParent!==null||getComputedStyle(e).position==='fixed').map(e=>{const r=e.getBoundingClientRect();return{id:e.id||e.className,l:r.left,t:r.top,r:r.right,b:r.bottom}}).filter(r=>r.r-r.l>4&&r.b-r.t>4);
  const hit=(a,b)=>a.l<b.r&&a.r>b.l&&a.t<b.b&&a.b>b.t;const bad=[];
  for(const p of pl){if(p.l<0||p.t<0||p.r>iw||p.b>ih)bad.push(['out',p]);for(const h of hud)if(hit(p,h))bad.push(['hud',h.id,p])}
  return{pl,hud,bad,cam:[D.cam.x,D.cam.y],w:iw,h:ih}}"""
# stand every player on the ground at column x (tile), clear of the surface feature, ready to fly
STAND="""(dx)=>{const D=__DH,x=(D.S.portal&&D.AWAY?D.S.portal.x:Math.floor((D.core.x+D.core.w/2)/20))+dx;const ps=[D.P1,D.P2].filter(Boolean);
  ps.forEach((p,k)=>{const c=x+k*2,g=D.topSolid(c);p.x=c*20+3;p.y=g*20-p.h-1;p.vx=p.vy=0;p.fuel=999});D.tick(4);return ps.map(p=>p.y)}"""

async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME);fails=[]
        def check(name,ok,detail=''):
            d=json.dumps(detail,default=str) if not isinstance(detail,str) else detail
            if len(d)>900: d=d[:900]+'...'
            print(('ok   ' if ok else 'FAIL ')+name+(f' -> {d}' if detail!='' else ''))
            if not ok: fails.append(name)
        async def page(w,h,dpr,touch=False,setv=None):
            ctx=await b.new_context(viewport={'width':w,'height':h},device_scale_factor=dpr,has_touch=touch,is_mobile=touch)
            pg=await ctx.new_page();errs=[]
            pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
            pg.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
            await pg.goto(GAME);await pg.evaluate("(s)=>{localStorage.clear();localStorage.setItem('deephold_tut','1');if(s)localStorage.setItem('deephold_set',JSON.stringify(s))}",setv);await pg.reload();await pg.wait_for_function("()=>!!window.__DH")
            return ctx,pg,errs
        async def fly_check(pg,tag,shot=None):
            ev=pg.evaluate
            r=await ev(FLY,360)
            c=r['ceil'];okc=all(c[k]>=280 and r['lo'][k]>=c[k]-.01 and abs(r['y'][k]-c[k])<1.5 for k in range(len(c))) and all(v>=-1e-9 for v in r['vy'])
            check(f'{tag}: 12 s of jetpack straight up stops at the sky ceiling (y {c}), never above it, upward speed 0 there',okc,r)
            await pg.wait_for_timeout(500)
            await ev("()=>{const D=__DH;for(const p of [D.P1,D.P2].filter(Boolean))p.fuel=999;D.tick(30);D.render()}")
            v=await ev(VIEW)
            check(f'{tag}: the player at the ceiling is drawn inside the canvas and below the top HUD panels',not v['bad'] and len(v['hud'])>=1,v)
            if shot:await pg.screenshot(path=str(SHOTS/shot))
            await ev(STOP)
            return v

        # ---- 1280x800 dpr 2: home, every other world, the fade, co-op ----
        ctx,pg,errs=await page(1280,800,2);ev=pg.evaluate
        r=await ev("()=>({c:__DH.SKY_CEIL,surf:__DH.SURF})")
        check('the lowest sky ceiling is 14 tiles under the world top (280 px), 28 tiles above the ground line',r['c']==280 and r['surf']-r['c']/20==28,r)
        await ev(SETUP,[4242]);await ev(STAND,3)
        await fly_check(pg,'home','sky_home_1280.png')
        # jumping, a Bounce Shroom launch and anything faster than the jetpack also stop softly: no overshoot, no bounce
        r=await ev("""()=>{const D=__DH,P=D.P1,c=D.SKY_CEIL,out=[];for(const v0 of [-490,-900,-1500]){P.y=c+90;P.vy=v0;P.vx=0;let lo=P.y;D.keys[' ']=false;
          for(let i=0;i<12;i++){D.tick(1);lo=Math.min(lo,P.y)}out.push({v0,lo,vy:P.vy})}
          P.y=c+40;P.vy=-300;D.skyCeil(P,0);const f=P.vy;return{out,c,fade:f}}""")
        check('a fast launch (jump, Bounce Shroom, faster) slows down under the ceiling and never passes it; no bounce back down',
              all(o['lo']>=r['c']-.01 for o in r['out']) and -300<r['fade']<0,r)
        # the camera stays in the world (no negative cam.y): sky, hills and chunks draw as before
        r=await ev("()=>{const D=__DH;D.tick(10);D.render();return D.cam.y}")
        check('the camera stays clamped at the world top',r>=0,r)
        for n,nm in [(0,'crystal'),(1,'jungle'),(2,'ember')]:
            await ev(SETUP,[4242]);a=await ev(GO,n)
            check(f'travelled to world {n} ({nm})',a==n,a)
            await ev(STAND,4);g=await ev("()=>__DH.gMul()")
            await fly_check(pg,f'{nm} (gravity x{g})',f'sky_{nm}_1280.png' if n==0 else None)
            await ev("()=>{const D=__DH;D.owHome();D.setModeRaw('play')}")
        # co-op: both players fly up; the camera midpoint keeps both in view, player 2 is not pulled back
        # (a mock pad holds player 2's jump button, so the real frames between ticks keep player 2 flying too)
        await ev(MOCK)
        await ev(SETUP,[4242,1]);r=await ev("()=>!!__DH.P2")
        check('co-op game has player 2',r,r)
        await ev(STAND,3)
        await fly_check(pg,'co-op (both players)','sky_coop_1280.png')
        r=await ev("()=>{const D=__DH;return{off:D.P2.offT||0,f:D.camFocus()!==D.P1}}")
        check('co-op: player 2 at the ceiling counts as on screen (no off-screen pull) and the camera follows the midpoint',r['off']==0 and r['f'],r)
        # player 1 at the ceiling, player 2 on the ground: the midpoint camera keeps player 1 clear of the HUD and player 2 on screen
        await ev("()=>{window.__gps[0].buttons[0].pressed=false;window.__gps[0].buttons[0].value=0;__DH.PIN.jump=false}")
        await ev(STAND,3);await ev(FLY,200)
        await ev("()=>{const D=__DH;D.PIN.jump=false;D.P2.x=D.P1.x+40;D.P2.y=D.topSolid(Math.floor(D.P2.x/20))*20-D.P2.h-1;D.P2.vy=0;D.tick(60);D.P1.fuel=999;D.tick(30)}")
        await pg.wait_for_timeout(400);await ev("()=>{const D=__DH;D.P1.fuel=999;D.tick(30);D.render()}")
        v=await ev(VIEW);r=await ev("()=>{const D=__DH;return{y1:D.P1.y,y2:D.P2.y,g2:D.P2.onGround,mid:D.camFocus()!==D.P1}}")
        check('co-op: player 1 at the ceiling and player 2 on the ground are both drawn inside the canvas, below the top HUD',not v['bad'] and r['mid'] and abs(r['y1']-280)<1.5 and r['g2'],{'v':v,'r':r})
        await ev(STOP)
        check('1280x800: no page errors',not errs,errs[:5])
        await ctx.close()

        # ---- larger text and other screens: the ceiling follows the real HUD (the day panel, the resource panel at the world edge) ----
        for (w,h,dpr,lang,sv) in [(1920,1080,1,'en',{'txt':1.3,'ui':1.15}),(1920,1080,1,'de',{'txt':1.3,'ui':1.15}),(1366,768,1,'ru',{'txt':1.3,'ui':1.15}),
                                  (1600,900,1,'en',{'txt':1.3,'ui':1.15}),(1600,900,1,'de',{'txt':1.3}),(1280,720,1,'en',{'txt':1.3,'ui':1.15})]:
            ctx,pg,errs=await page(w,h,dpr,False,dict(sv,lang=lang));ev=pg.evaluate
            await ev("(l)=>__DH.setLang(l)",lang)
            await ev(SETUP,[77]);await ev(STAND,3)
            await fly_check(pg,f'{w}x{h} {lang} {sv} middle',f'sky_{w}_{lang}.png' if (w,lang)==(1600,'en') else None)
            # the world's right edge: the camera stops, the player is under the resource / MAP panel column
            await ev("()=>{const D=__DH,P=D.P1;P.x=(D.W-4)*20+3;P.y=D.topSolid(D.W-4)*20-P.h-1;P.vy=0;D.tick(40)}")
            await fly_check(pg,f'{w}x{h} {lang} {sv} world right edge',f'sky_{w}_{lang}_edge.png' if (w,lang)==(1600,'en') else None)
            await ev("()=>{const D=__DH,P=D.P1;P.x=3*20+3;P.y=D.topSolid(3)*20-P.h-1;P.vy=0;D.tick(40)}")
            await fly_check(pg,f'{w}x{h} {lang} {sv} world left edge')
            check(f'{w}x{h} {lang}: no page errors',not errs,errs[:5])
            await ctx.close()

        # ---- phone landscape 844x390 (touch) ----
        ctx,pg,errs=await page(844,390,2,True);ev=pg.evaluate
        await ev(SETUP,[4242]);await ev(STAND,3)
        await fly_check(pg,'844x390 touch, home','sky_home_844.png')
        await ev(SETUP,[4242]);await ev(GO,0);await ev(STAND,4)
        await fly_check(pg,'844x390 touch, Crystal Wilds','sky_crystal_844.png')
        check('844x390: no page errors',not errs,errs[:5])
        await ctx.close()
        ctx,pg,errs=await page(844,390,2,True,{'txt':1.3,'ui':1.15,'lang':'ru'});ev=pg.evaluate
        await ev("()=>__DH.setLang('ru')")
        await ev(SETUP,[4242]);await ev(STAND,3)
        await fly_check(pg,'844x390 touch ru, largest text, home')
        await ev("()=>{const D=__DH,P=D.P1;P.x=(D.W-4)*20+3;P.y=D.topSolid(D.W-4)*20-P.h-1;P.vy=0;D.tick(40)}")
        await fly_check(pg,'844x390 touch ru, largest text, world right edge','sky_edge_844.png')
        check('844x390 ru: no page errors',not errs,errs[:5])
        await ctx.close()

        # ---- co-op underground: the camera stays on the midpoint (the sky rule only works in the sky) ----
        ctx,pg,errs=await page(844,390,2,True);ev=pg.evaluate
        await ev(MOCK);await ev("()=>{window.__gps[0].buttons[0].pressed=false;window.__gps[0].buttons[0].value=0}")
        await ev(SETUP,[4242,1])
        r=await ev("""()=>{const D=__DH,cx=Math.floor((D.core.x+D.core.w/2)/20)+12,y0=D.SURF+20;
          for(let y=y0-2;y<y0+12;y++)for(let x=cx-1;x<=cx+2;x++)D.tiles[y*D.W+x]=0;for(let x=cx-1;x<=cx+2;x++)D.tiles[(y0+12)*D.W+x]=3;D.markDirty&&D.markDirty(cx,y0);
          const a=D.P1,b=D.P2;a.x=b.x=cx*20+3;a.y=(y0+2)*20;b.y=(y0+10)*20;a.vy=b.vy=0;D.tick(1);a.y=(y0+2)*20;a.vy=0;a.x=cx*20+3;
          for(let i=0;i<120;i++){a.y=(y0+2)*20;a.vy=0;D.tick(1)}const GZ=Math.max(1,Math.round(Math.min(innerHeight/800,innerWidth/1200)*2)/2),m=Math.max(0,(a.y+b.y)/2+a.h/2-innerHeight/GZ/2);return{cam:D.cam.y,mid:m,y1:a.y,y2:b.y,g:b.onGround}}""")
        check('co-op underground: the camera centres on the midpoint as before (no upward shift toward the hotbar)',abs(r['cam']-r['mid'])<3,r)
        check('co-op underground 844x390: no page errors',not errs,errs[:5])
        await ctx.close()

        await b.close()
        print('\nALL PASS\nNO ERRORS' if not fails else f'\n{len(fails)} FAILED: {fails}')
        sys.exit(1 if fails else 0)
asyncio.run(main())
