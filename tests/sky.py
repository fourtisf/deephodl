import os,sys,pathlib,json
CHROME=os.environ.get("CHROME") or None
OUT=pathlib.Path(__file__).resolve().parent/"out";OUT.mkdir(exist_ok=True)
SHOTS=pathlib.Path(os.environ.get("SKY_SHOTS") or OUT)
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# Sky ceiling (bug fix, reworked): flying high with the jetpack once took the player above the top of the world, out of the view.
# The first fix stopped the player 14 tiles under the world top (lower under a big HUD) with the camera clamped at the world top, so
# the player could no longer fly high. Now a player's top stops at SKY_CEIL (2 tiles under the world top, 40 tiles above the ground
# line); rising speed fades out over SKY_FADE under it. In the sky the camera may rise above the world top (negative cam.y, only sky
# is drawn there) so the player stays inside the view and below the top HUD panels (#tl, #phase, .panel.tr), at home, in the 3 other
# worlds (Crystal Wilds: low gravity), at every screen / language / text size and with co-op player 2. Back on the ground the camera
# eases back to the world (cam.y >= 0) with the normal lerp, no snap. Screenshots: tests/out/sky_*.png and sky2_*.png (or $SKY_SHOTS).
# Note: __DH.tick(n) runs n frames of 1/30 s.
SETUP="""(a)=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode='cozy';D.META.sel.diff=0;D.META.sel.curses=[];D.META.sel.char='miner';D.META.sel.coop=a[1]||0;D.start(a[0],'m');D.setModeRaw('play');D.S.tip=null;D.S.tut=-1;
  D.enemies.length=0;D.S.spawnQ=[];D.S.caveT=1e9;D.S.phase='day';D.TQ.length=0;D.turrets.length=0;return D.W}"""
GO="""(n)=>{const D=__DH;D.S.day=10;D.tick(75);D.owTravel(n);D.setModeRaw('play');D.S.caveT=1e9;D.enemies.length=0;D.OWH.l.length=0;D.TQ.length=0;return D.AWAY&&D.AWAY.n}"""
# hold jump with endless fuel for n frames; returns the highest point (smallest top y) of every player and the end state
FLY="""(n)=>{const D=__DH,ps=[D.P1,D.P2].filter(Boolean);D.keys[' ']=true;D.PIN.jump=true;D.S.fuelMax=999;const lo=ps.map(p=>p.y);
  for(const p of ps){p.fuel=999;p.vx=0}for(let i=0;i<n;i++){for(const p of ps){p.fuel=999;if(p.dead){p.dead=false;p.hp=p.maxHp}}D.tick(1);ps.forEach((p,k)=>{lo[k]=Math.min(lo[k],p.y)})}
  return{lo,y:ps.map(p=>p.y),vy:ps.map(p=>p.vy),ceil:ps.map(p=>D.skyTop(p))}}"""
MOCK="""()=>{window.__gps=[{id:'Mock Pad 0',index:0,connected:true,axes:[0,0,0,0],buttons:Array.from({length:17},(_,k)=>({pressed:k===0,value:k===0?1:0}))}];navigator.getGamepads=()=>window.__gps}"""
STOP="()=>{const D=__DH;D.keys[' ']=false;D.PIN.jump=false}"
# let go of jump at the ceiling and fall to the ground; every frame the camera step must be the lerp toward the target of update()
LAND="""()=>{const D=__DH,P=D.P1;D.keys[' ']=false;D.PIN.jump=false;const c0=D.cam.y,seq=[],bad=[];let maxd=0,maxok=0;
  for(let i=0;i<300;i++){const a=D.cam.y;D.tick(1);const b=D.cam.y,VH=D.VH;let ty=P.y+P.h/2-VH/2;if(P.y<D.SURF*20)ty=Math.min(ty,P.y-D.skyHud(P));
    const want=(ty-a)*7/30,d=b-a;seq.push([+a.toFixed(1),+b.toFixed(1),+P.y.toFixed(1)]);maxd=Math.max(maxd,Math.abs(d));maxok=Math.max(maxok,Math.abs(want)+2);
    if(Math.abs(d-want)>1.5&&!(b===Math.max(0,D.H*20-VH)))bad.push({i,a,b,ty,want,d,y:P.y});if(i>40&&P.onGround&&D.cam.y>=0&&Math.abs(d)<.3)break}
  return{c0,end:D.cam.y,g:P.onGround,seq,bad,maxd,maxok}}"""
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
            c=r['ceil'];okc=all(c[k]==40 and r['lo'][k]>=c[k]-.01 and c[k]-.01<=r['y'][k]<=c[k]+1 for k in range(len(c))) and all(v>=-1e-9 for v in r['vy'])
            check(f'{tag}: 12 s of jetpack straight up stops at the sky ceiling (y {c}), never above it, upward speed 0 there',okc,r)
            await pg.wait_for_timeout(500)
            await ev("()=>{const D=__DH;for(const p of [D.P1,D.P2].filter(Boolean))p.fuel=999;D.tick(30);D.render()}")
            v=await ev(VIEW)
            check(f'{tag}: the player at the ceiling is drawn inside the canvas and below the top HUD panels',not v['bad'] and len(v['hud'])>=1,v)
            check(f'{tag}: the camera rises above the world top to show the player at the ceiling (cam.y < 0)',v['cam'][1]<0,v['cam'])
            if shot:await pg.screenshot(path=str(SHOTS/shot))
            if tag=='home':
                r=await ev("""()=>{const D=__DH,c0=D.cam.y;D.openPhoto();const m=D.mode;for(let i=0;i<5;i++)D.photoPan(1/30);const c1=D.cam.y;D.keys[D.KB.jump]=true;D.photoPan(1/30);D.keys[D.KB.jump]=false;const c2=D.cam.y;
                  D.keys.s=true;D.photoPan(.5);D.keys.s=false;D.keys[D.KB.jump]=true;for(let i=0;i<30;i++)D.photoPan(1/30);D.keys[D.KB.jump]=false;const c3=D.cam.y;D.closePhoto();D.keys[' ']=true;return{m,c0,c1,c2,c3}}""")
                check('photo mode opened at the ceiling keeps the camera where it was (cam.y < 0, no snap to the world top) and pans back up to it',
                      r['m']=='photo' and r['c0']<0 and abs(r['c1']-r['c0'])<.01 and abs(r['c2']-r['c0'])<.01 and abs(r['c3']-r['c0'])<.01,r)
            await ev(STOP)
            return v

        # ---- 1280x800 dpr 2: home, every other world, the fade, co-op ----
        ctx,pg,errs=await page(1280,800,2);ev=pg.evaluate
        r=await ev("()=>({c:__DH.SKY_CEIL,surf:__DH.SURF})")
        check('the sky ceiling is 2 tiles under the world top (40 px), 40 tiles above the ground line',r['c']==40 and r['surf']-r['c']/20==40,r)
        await ev(SETUP,[4242]);await ev(STAND,3)
        await fly_check(pg,'home','sky_home_1280.png')
        # jumping, a Bounce Shroom launch and anything faster than the jetpack also stop softly: no overshoot, no bounce
        r=await ev("""()=>{const D=__DH,P=D.P1,c=D.SKY_CEIL,out=[];for(const v0 of [-490,-900,-1500]){P.y=c+90;P.vy=v0;P.vx=0;let lo=P.y;D.keys[' ']=false;
          for(let i=0;i<12;i++){D.tick(1);lo=Math.min(lo,P.y)}out.push({v0,lo,vy:P.vy})}
          P.y=c+40;P.vy=-300;D.skyCeil(P,0);const f=P.vy;return{out,c,fade:f}}""")
        check('a fast launch (jump, Bounce Shroom, faster) slows down under the ceiling and never passes it; no bounce back down',
              all(o['lo']>=r['c']-.01 for o in r['out']) and -300<r['fade']<0,r)
        # fly back down: the camera eases back into the world with the normal lerp (no snap), the landed player is fine
        r=await ev(LAND)
        check('flying back down: the camera returns to the world (cam.y >= 0) after landing',r['c0']<0 and r['end']>=0 and r['g'],{k:r[k] for k in r if k!='seq'})
        check('flying back down: every camera step is a normal lerp step toward the player (no jump)',r['bad']==[] and r['maxd']<r['maxok'],{'bad':r['bad'][:5],'maxd':r['maxd'],'maxok':r['maxok']})
        await pg.wait_for_timeout(300);await ev("()=>{__DH.tick(10);__DH.render()}")
        v=await ev(VIEW);r=await ev("()=>{const D=__DH,P=D.P1;return{g:P.onGround,dead:P.dead,hp:P.hp,max:P.maxHp,y:P.y,top:D.topSolid(Math.floor((P.x+P.w/2)/20))*20,cam:D.cam.y,vy:P.vy}}")
        check('a player flown up and landed again stands on the ground, alive and unhurt, drawn on screen clear of the HUD',
              r['g'] and not r['dead'] and r['hp']==r['max'] and abs(r['y']+24-r['top'])<30 and r['cam']>=0 and not v['bad'],{'r':r,'v':v})
        await ev("()=>{const D=__DH;D.keys[' ']=true;D.P1.fuel=999;D.tick(60);D.keys[' ']=false}")
        r=await ev("()=>{const D=__DH;return{y:D.P1.y,vy:D.P1.vy}}")
        check('after landing the jetpack still lifts the player again',r['y']<700,r)
        for n,nm in [(0,'crystal'),(1,'jungle'),(2,'ember')]:
            await ev(SETUP,[4242]);a=await ev(GO,n)
            check(f'travelled to world {n} ({nm})',a==n,a)
            await ev(STAND,4);g=await ev("()=>__DH.gMul()")
            await fly_check(pg,f'{nm} (gravity x{g})',f'sky_{nm}_1280.png' if n==0 else None)
            if n==0:
                # shard rain with the camera above the world top: the shards start above the view (no rain popping up mid-screen)
                r=await ev("""()=>{const D=__DH,P=D.P1;D.keys[' ']=true;P.inv=1e9;D.owHazForce('shards');const h=D.OWH.l.find(q=>q.k==='shards');let lo=1e9,cy=0,on=0;
                  for(let i=0;i<150;i++){P.fuel=999;D.tick(1);if(h.on){on++;cy=D.cam.y;for(const s of h.sh||[])if(s.f)lo=Math.min(lo,s.y-D.cam.y)}}D.keys[' ']=false;h.on=false;h.t=0;return{lo,cy,on}}""")
                check('Crystal Wilds shard rain at the ceiling (cam.y < 0): the shards start above the top of the view',r['on']>0 and r['cy']<0 and r['lo']<0,r)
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
        # player 1 at the ceiling, player 2 lower down. Fitting in one view (player 2 on a ledge 20 tiles down): the midpoint camera keeps
        # both inside the canvas, player 1 clear of the HUD. Player 2 on the ground (40 tiles down, more than a view): the camera follows
        # player 1 (inside the canvas, under the HUD) and player 2 is pulled back to player 1 after 4 s off screen, as on the ground.
        await ev("()=>{window.__gps[0].buttons[0].pressed=false;window.__gps[0].buttons[0].value=0;__DH.PIN.jump=false}")
        await ev(STAND,3);await ev(FLY,200)
        HB="()=>{const D=__DH;return{hud:D.skyHud(D.P1),hot:(()=>{const e=document.getElementById('hotbar'),r=e.getBoundingClientRect(),GZ=innerWidth/D.VW;return r.height>4?Math.max(0,innerHeight-r.top)/GZ:0})(),VH:D.VH}}"
        ST="()=>{const D=__DH;return{y1:D.P1.y,y2:D.P2.y,g2:D.P2.onGround,mid:D.camFocus()!==D.P1,off:D.P2.offT||0}}"
        for case in ('ledge','ground'):
            await ev("""(c)=>{const D=__DH;D.PIN.jump=false;const x=Math.floor((D.P1.x+40)/20);let g;
              if(c==='ledge'){g=22;for(let k=-1;k<=1;k++){D.tiles[g*D.W+x+k]=3;D.markDirty&&D.markDirty(x+k,g)}}else{for(let k=-1;k<=1;k++){D.tiles[22*D.W+x+k]=0;D.markDirty&&D.markDirty(x+k,22)}g=D.topSolid(x)}
              D.P2.x=x*20+3;D.P2.y=g*20-D.P2.h-1;D.P2.vy=0;D.P2.offT=0;for(let i=0;i<45;i++){D.P1.fuel=999;D.tick(1)}D.render()}""",case)
            v=await ev(VIEW);r=await ev(ST);hb=await ev(HB)
            fits=(r['y2']+24-r['y1'])+hb['hud']+hb['hot']+8<=hb['VH'] and r['mid']
            p1=v['pl'][0];p1ok=p1['l']>=0 and p1['t']>=0 and p1['r']<=v['w'] and p1['b']<=v['h'] and not [b for b in v['bad'] if b[0]=='hud' and b[2]==p1]
            if case=='ledge':
                check('co-op: player 1 at the ceiling, player 2 on a ledge 20 tiles down (fits one view): both inside the canvas, player 1 below the top HUD',
                      fits and abs(r['y1']-40)<=1 and r['g2'] and not v['bad'],{'fits':fits,'v':v,'r':r,'hb':hb})
            else:
                check('co-op: player 1 at the ceiling, player 2 on the ground '+('(fits one view): both inside the canvas, player 1 below the top HUD' if fits else '(too far apart for one view): the camera follows player 1, inside the canvas below the top HUD'),
                      abs(r['y1']-40)<=1 and r['g2'] and (not v['bad'] if fits else (p1ok and not r['mid'])),{'fits':fits,'v':v,'r':r,'hb':hb})
                if not fits:
                    r=await ev("()=>{const D=__DH;for(let i=0;i<150;i++){D.P1.fuel=999;D.tick(1);if(Math.abs(D.P2.y-D.P1.y)<8&&Math.abs(D.P2.x-D.P1.x)<8){D.P2.vy=0;D.render();return{i,y1:D.P1.y,y2:D.P2.y}}}return{i:-1,y1:D.P1.y,y2:D.P2.y}}")
                    v=await ev(VIEW)
                    check('co-op: player 2 left off screen below is pulled back to player 1 within 5 s; both then drawn inside the canvas below the top HUD',r['i']>=0 and not v['bad'],{'v':v,'r':r})
        await ev(STOP)
        # co-op: player 1 stays on the ground, player 2 flies alone to the ceiling (too far apart for one view): player 2 may stay up there,
        # it is not pulled back to player 1, and an edge pointer shows where it is
        await ev(STAND,3);await pg.wait_for_timeout(200)
        await ev("()=>{window.__gps[0].buttons[0].pressed=true;window.__gps[0].buttons[0].value=1}");await pg.wait_for_timeout(300)
        r=await ev("""()=>{const D=__DH,a=D.P1,b=D.P2;D.keys[' ']=false;let lo=b.y;for(let i=0;i<240;i++){b.fuel=999;D.PIN.jump=true;D.tick(1);lo=Math.min(lo,b.y)}
          D.render();const p=D.P2PT;return{y1:a.y,g1:a.onGround,y2:b.y,lo,off:b.offT||0,mid:D.camFocus()!==a,p,VW:D.VW,VH:D.VH,cam:D.cam.y}}""")
        check('co-op: player 2 flies alone to the ceiling while player 1 stays on the ground; player 2 stays up (no pull back) and has an on-screen pointer',
              r['g1'] and abs(r['y2']-40)<=1 and not r['mid'] and r['off']==0 and r['p'] and 0<=r['p']['x']<=r['VW'] and 0<=r['p']['y']<=r['VH'],r)
        await ev("()=>{window.__gps[0].buttons[0].pressed=false;window.__gps[0].buttons[0].value=0;__DH.PIN.jump=false}")
        check('1280x800: no page errors',not errs,errs[:5])
        await ctx.close()

        # ---- 1280x720 dpr 2, default settings, by day: home, Crystal Wilds, co-op (screenshots sky2_*.png) ----
        ctx,pg,errs=await page(1280,720,2);ev=pg.evaluate
        await ev(SETUP,[4242]);await ev(STAND,3)
        await fly_check(pg,'1280x720 home','sky2_home.png')
        await ev(SETUP,[4242]);await ev(GO,0);await ev(STAND,4)
        await fly_check(pg,'1280x720 Crystal Wilds','sky2_crystal.png')
        await ev("()=>{const D=__DH;D.owHome();D.setModeRaw('play')}")
        await ev(MOCK);await ev(SETUP,[4242,1]);await ev(STAND,3)
        await fly_check(pg,'1280x720 co-op (both players)','sky2_coop.png')
        check('1280x720: no page errors',not errs,errs[:5])
        await ctx.close()

        # ---- larger text and other screens: the camera keeps the player under the real HUD (the day panel, the resource panel at the world edge) ----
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
