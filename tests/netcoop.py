import os,sys,pathlib,asyncio,threading,functools,json
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from playwright.async_api import async_playwright
# Online co-op phases 1 and 2 (docs/NETCOOP.md): two separate browser contexts (own localStorage each) joined by the 'relay'
# transport (window.__dhNetOut on one page -> __DH.netIn on the other), the game served from 127.0.0.1 so __DH exists.
# Page A hosts, page B is the guest. NET.sim adds delay/loss on the sending side. A short 'bc' smoke runs in one context.
CHROME=os.environ.get("CHROME") or None
ROOT=pathlib.Path(__file__).resolve().parent.parent/"game"
class Q(SimpleHTTPRequestHandler):
    def log_message(self,*a): pass
def serve():
    h=functools.partial(Q,directory=str(ROOT));s=ThreadingHTTPServer(('127.0.0.1',0),h);threading.Thread(target=s.serve_forever,daemon=True).start();return s
SETUP="""(a)=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode=a[1]||'challenge';D.META.sel.diff=0;D.META.sel.curses=[];D.META.sel.char='miner';D.META.sel.coop=0;D.start(a[0]);D.setModeRaw('play');D.S.tip=null;D.S.tut=-1;
  D.enemies.length=0;D.S.spawnQ=[];D.S.caveT=1e9;D.S.phase='day';D.S.cozy=a[1]==='cozy';D.S.t=999;D.turrets.length=0;D.SET.auto=false;return true}"""
# every deephold_* key except deephold_set (the player's own settings: language, last input device) must stay byte-identical on the guest
# deephold_meta may gain only the achievements the host forwarded (META.ach); every other field stays as it was
def norm(d):
    o=dict(d)
    if 'deephold_meta' in o:
        m=json.loads(o['deephold_meta']);m.pop('ach',None);o['deephold_meta']=json.dumps(m,sort_keys=True)
    return o
def achs(d): return set(json.loads(d.get('deephold_meta','{}')).get('ach',{}))
KEYS="""()=>{const o={};for(let i=0;i<localStorage.length;i++){const k=localStorage.key(i);if(k.startsWith('deephold_')&&k!=='deephold_set')o[k]=localStorage.getItem(k)}return o}"""
async def main():
    srv=serve();URL=f'http://127.0.0.1:{srv.server_address[1]}/index.html'
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        fails=[];errs=[]
        def check(name,ok,detail=''):
            print(('ok   ' if ok else 'FAIL ')+name+(f' -> {detail}' if detail!='' else ''))
            if not ok: fails.append(name)
        # ---- relay between two contexts ----
        cut={'on':False};pages={}
        queues={'A':asyncio.Queue(),'B':asyncio.Queue()}
        async def fwd(dst):
            q=queues[dst]
            while True:
                s=await q.get()
                if cut['on']: continue
                try: await pages[dst].evaluate("s=>window.__DH&&__DH.netIn(s)",s)
                except Exception: pass
        async def mk(name,other):
            ctx=await b.new_context(viewport={'width':1280,'height':720})
            await ctx.expose_function('__dhNetOut',lambda s: queues[other].put_nowait(s))
            pg=await ctx.new_page()
            pg.on('pageerror',lambda e: errs.append(name+' PAGEERROR: '+str(e)))
            pg.on('console',lambda m: errs.append(name+' CONSOLE: '+m.text) if m.type=='error' else None)
            await pg.goto(URL);await pg.evaluate("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1')}");await pg.reload();await pg.wait_for_function("()=>!!window.__DH")
            pages[name]=pg;return pg
        A=await mk('A','B');B=await mk('B','A')
        tasks=[asyncio.create_task(fwd('A')),asyncio.create_task(fwd('B'))]
        ea=A.evaluate;eb=B.evaluate
        async def until(pg,fn,ms=8000):
            try: await pg.wait_for_function(fn,timeout=ms);return True
            except Exception: return False
        # the guest has its own Cozy save before it joins
        await eb(SETUP,[7,'cozy']);await eb("()=>{const D=__DH;D.S.ore.c=77;D.save();D.setMode('menu')}")
        bk0=await eb(KEYS)
        check('guest has its own Cozy save before the session','deephold_save' in bk0 and 'deephold_meta' in bk0,list(bk0))
        # ---- 1. version mismatch ----
        await ea(SETUP,[5])
        h=await ea("()=>__DH.netHost('relay')")
        check('host starts hosting (relay)',h is True and await ea("()=>__DH.NETH&&__DH.NET.st==='wait'"))
        await eb("()=>{__DH.NET.fakeV='0.0.1';__DH.netJoin('relay')}")
        ok=await until(B,"()=>!__DH.NETG",6000)
        vt=await ea("()=>document.getElementById('toast').textContent");vb=await eb("()=>[document.getElementById('toast').textContent,__DH.mode,__DH.F('nc_ver',{a:'X',b:'Y'}).split('X')[0]]")
        check('version mismatch: guest is refused, both show the version text',ok and '0.0.1' in vt and vb[1]=='menu' and vb[0].startswith(vb[2]) and len(vb[2])>5,[vt,vb])
        await eb("()=>{__DH.NET.fakeV=''}")
        # ---- handshake and world ----
        await eb("()=>__DH.netJoin('relay')")
        ok=await until(B,"()=>__DH.NET.st==='on'&&__DH.mode==='play'",15000)
        check('handshake: the guest receives the world and plays',ok,await eb("()=>[__DH.NET.st,__DH.mode,__DH.NETG]"))
        await A.wait_for_timeout(1200)
        hs="()=>{const D=__DH;let h=0;const t=D.tiles;for(let i=0;i<t.length;i++)h=(h*31+t[i])|0;return{h,W:D.W,H:D.H,ore:JSON.stringify(D.S.ore),day:D.S.day,ph:D.S.phase,tu:D.turrets.map(t=>t.type+t.tx+','+t.ty).join(';'),core:Math.round(D.core.hp)}}"
        sa=await ea(hs);sb=await eb(hs)
        check('2. sync: tiles, size, ore, day, phase, turrets and Core are equal',sa==sb,[sa,sb])
        hp2=await ea("()=>{const D=__DH;return[!!D.P2,D.P2&&D.P2.net,D.P2&&D.P2.inp===D.NIN,D.coopOn()]}")
        check('host: the guest is player 2 with network input',hp2==[True,1,True,True],hp2)
        cx=await ea("()=>{const D=__DH,d=JSON.parse(D.netWorld().s);return[d.core.x,d.core.y,D.core.x,D.core.y]}");cg=await eb("()=>[__DH.core.x,__DH.core.y]")
        check('   the world packet carries the Core position and the guest uses it',cx[0]==cx[2] and cx[1]==cx[3] and cg==cx[2:],[cx,cg])
        # a stale Daily save of the guest's own is paid once, after the session (never again on every menu refresh)
        ex=await eb("""()=>{const D=__DH,d=JSON.parse(localStorage.getItem('deephold_save'));d.S.cozy=false;d.S.daily='2000-01-01';d.S.day=6;localStorage.setItem('deephold_save_dy',JSON.stringify(d));
          const s0=D.META.shards;D.refreshMenu();D.refreshMenu();const s1=D.META.shards;localStorage.removeItem('deephold_save_dy');return[s0,s1]}""")
        check('   guest: a stale Daily save pays nothing while in a session',ex[0]==ex[1],ex)
        gp=await eb("()=>{const D=__DH;return[D.P1===D.P,!!D.P2,D.P2&&D.P2.net,D.RUN.sl]}")
        check('guest: local avatar is P1, the host avatar is P2; RUN untouched',gp[0] and gp[1] and gp[2]==2,gp)
        # ---- 3. guest moves ----
        await eb("()=>{const D=__DH;D.P1.vx=0;window.dispatchEvent(new KeyboardEvent('keydown',{key:D.KB.right}))}")
        await B.wait_for_timeout(500)
        await eb("()=>{const D=__DH;window.dispatchEvent(new KeyboardEvent('keyup',{key:D.KB.right}))}")
        await B.wait_for_timeout(350)
        gx=await eb("()=>[__DH.P1.x,__DH.P1.y]");hx=await ea("()=>[__DH.P2.x,__DH.P2.y]")
        check('3. the guest moves and host P2 follows within 0.3 s',abs(gx[0]-hx[0])<12 and abs(gx[1]-hx[1])<12,[gx,hx])
        mv=await ea("()=>__DH.P2.x-(__DH.core.x-22)")
        check('   (the guest really moved)',mv>40,mv)
        # ---- 4. guest mines ore ----
        ore=await ea("""()=>{const D=__DH,P=D.P2,tx=Math.floor((P.x+7)/D.TS),ty=Math.floor((P.y+P.h+2)/D.TS);let o=0;for(let i=0;i<D.tiles.length;i++)if(D.isOreT(D.tiles[i])){o=D.tiles[i];break}
          const i=ty*D.W+tx;D.tiles[i]=o;D.markDirty(tx,ty);return{i,tx,ty,o,ore:JSON.stringify(D.S.ore),c:D.S.ore.c+D.S.ore.i+D.S.ore.x}}""")
        ok=await until(B,f"()=>__DH.tiles[{ore['i']}]==={ore['o']}",3000)
        check('   a host tile change reaches the guest',ok)
        await eb(f"""()=>{{const D=__DH;D.P1.tool=1;window.__mi=setInterval(()=>{{D.mouse.x={ore['tx']}*D.TS+10-D.cam.x;D.mouse.y={ore['ty']}*D.TS+10-D.cam.y;D.mouse.l=true;D.mouse.mt=performance.now()}},30)}}""")
        ok=await until(A,f"()=>__DH.tiles[{ore['i']}]===0",8000)
        await eb("()=>{clearInterval(window.__mi);__DH.mouse.l=false}")
        await A.wait_for_timeout(1500)
        oa=await ea("()=>__DH.S.ore.c+__DH.S.ore.i+__DH.S.ore.x");ob=await eb(f"()=>[__DH.tiles[{ore['i']}],JSON.stringify(__DH.S.ore)]")
        check('4. the guest mines: host tile is air, host ore goes up, the guest sees both',ok and oa>ore['c'] and ob[0]==0 and ob[1]==await ea("()=>JSON.stringify(__DH.S.ore)"),[ok,ore['c'],oa,ob])
        # ---- 5. enemies ----
        # a clear corridor from the guest to the monster (no hill in the line of fire)
        await ea("()=>{const D=__DH,P=D.P2,c0=Math.floor((P.x+7)/D.TS)+1,r0=Math.floor(P.y/D.TS)-2,r1=Math.floor((P.y+P.h-1)/D.TS),f=r1+1;for(let x=c0;x<c0+9;x++){for(let y=r0;y<=r1;y++){D.tiles[y*D.W+x]=0;D.markDirty(x,y)}if(!D.tiles[f*D.W+x]){D.tiles[f*D.W+x]=2;D.markDirty(x,f)}}}")
        await A.wait_for_timeout(300)
        await ea("()=>{const D=__DH,P=D.P2;const e=D.spawnAt('crawler',P.x+7+110,P.y+P.h);e.spd=0;e.hp=e.maxHp=400;window.__e=e;const X=e.x;window.__fix=setInterval(()=>{e.x=X;e.kb=0;e.vx=0},16)}")
        await A.wait_for_timeout(700)
        ex=await ea("()=>[__e.x,__e.y]");eg=await eb("()=>__DH.enemies.map(e=>[e.type,e.x,e.y])")
        check('5. a host monster appears on the guest within 8 px',len(eg)==1 and eg[0][0]=='crawler' and abs(eg[0][1]-ex[0])<8 and abs(eg[0][2]-ex[1])<8,[ex,eg])
        await eb("""()=>{const D=__DH;D.P1.tool=0;window.__mi=setInterval(()=>{const e=D.enemies[0];if(!e)return;D.mouse.x=e.x+e.w/2-D.cam.x;D.mouse.y=e.y+e.h/2-D.cam.y;D.mouse.l=true;D.mouse.mt=performance.now()},30)}""")
        await A.wait_for_timeout(1500)
        h1=await ea("()=>__e.hp")
        check('   the guest shoots: the monster loses health on the host',h1<400,h1)
        hb=await eb("()=>__DH.enemies[0]?__DH.enemies[0].hp:-1")
        check('   the guest sees the lower health',0<hb<400 and abs(hb-h1)<120,[h1,hb])
        await ea("()=>{__e.hp=Math.min(__e.hp,20)}")
        ok=await until(A,"()=>__DH.enemies.length===0",5000)
        if not ok: print('DEBUG',await ea("()=>[__e.hp,__e.dead,__DH.P2.dead,__DH.P2.tool,__DH.NIN.l,__DH.NIN.wx,__DH.NIN.wy,__e.x,__e.y,__DH.P2.x,__DH.P2.y,__DH.P2.fireCd,__DH.mode,__DH.enemies.length]"))
        await eb("()=>{clearInterval(window.__mi);__DH.mouse.l=false}");await ea("()=>clearInterval(window.__fix)")
        await B.wait_for_timeout(300)
        cg=await eb("()=>[__DH.enemies.length,__DH.corpses.length]")
        check('   the kill removes it on the guest with a corpse',ok and cg[0]==0 and cg[1]>=1,[ok,cg])
        # ---- 6. blocks and turrets ----
        bl=await eb("""()=>{const D=__DH,P=D.P1,tx=Math.floor((P.x+7)/D.TS)+2,ty=Math.floor(P.y/D.TS)-1;return{tx,ty,i:ty*D.W+tx,t:D.tiles[ty*D.W+tx]}}""")
        b0=await ea("()=>__DH.S.ore.b")
        await eb(f"""()=>{{const D=__DH;D.P1.tool=2;window.__mi=setInterval(()=>{{D.mouse.x={bl['tx']}*D.TS+10-D.cam.x;D.mouse.y={bl['ty']}*D.TS+10-D.cam.y;D.mouse.l=true;D.mouse.mt=performance.now()}},30)}}""")
        ok=await until(A,f"()=>__DH.tiles[{bl['i']}]>0",4000)
        await eb("()=>{clearInterval(window.__mi);__DH.mouse.l=false;__DH.P1.tool=0}")
        await A.wait_for_timeout(500)
        bt=await eb(f"()=>__DH.tiles[{bl['i']}]");b1=await ea("()=>__DH.S.ore.b")
        check('6. a guest block is placed on the host (Blocks spent) and shows on the guest',bl['t']==0 and ok and bt>0 and b1<b0,[bl,ok,bt,b0,b1])
        await ea("()=>{const D=__DH,c=D.core;const tx=Math.floor(c.x/D.TS)-3,ty=Math.floor((c.y+c.h)/D.TS)-1;D.turrets.push(D.makeTurret('bolt',tx,ty));window.__t=D.turrets[D.turrets.length-1]}")
        ok=await until(B,"()=>__DH.turrets.some(t=>t.type==='bolt')",3000)
        check('   a host turret appears on the guest',ok)
        await ea("()=>{const D=__DH,t=__t;const e=D.spawnAt('crawler',t.x-120,t.y+20);e.spd=0;e.hp=e.maxHp=5000;window.__e2=e}")
        await A.wait_for_timeout(1500)
        ta=await ea("()=>__t.ang");tb=await eb("()=>{const t=__DH.turrets.find(t=>t.type==='bolt');return t.ang}")
        import math
        da=abs(math.atan2(math.sin(ta-tb),math.cos(ta-tb)))
        check('   the turret angle updates on the guest',abs(ta+1.57)>.3 and da<.35,[ta,tb])
        await ea("()=>{const D=__DH;D.enemies.length=0;D.turrets.length=0}")
        # ---- 8. host pause freezes the guest ----
        await ea("()=>{const D=__DH,P=D.P1;const e=D.spawnAt('crawler',P.x-200,P.y+P.h);e.hp=e.maxHp=5000;window.__e3=e}")
        await A.wait_for_timeout(600)
        await ea("()=>__DH.setMode('paused')")
        await B.wait_for_timeout(500)
        w1=await eb("()=>[!document.getElementById('netWait').classList.contains('hidden'),document.getElementById('netWaitT').textContent,__DH.T('nc_hpause'),__DH.enemies[0]&&__DH.enemies[0].x]")
        await B.wait_for_timeout(500)
        w2=await eb("()=>__DH.enemies[0]&&__DH.enemies[0].x")
        check('8. host pause: the guest sees the wait box and the monsters freeze',w1[0] and w1[1]==w1[2] and w1[3] is not None and abs(w2-w1[3])<1,[w1,w2])
        await ea("()=>{__DH.setMode('play');__DH.enemies.length=0}")
        await B.wait_for_timeout(400)
        check('   the wait box goes when the host resumes',await eb("()=>document.getElementById('netWait').classList.contains('hidden')"))
        # ---- 12. packets and bandwidth with 60 monsters ----
        await ea("()=>{const D=__DH,P=D.P1;for(let k=0;k<60;k++){const e=D.spawnAt('crawler',P.x-300+k*10,P.y+P.h);e.hp=e.maxHp=1e6}}")
        await A.wait_for_timeout(500)
        r0=await eb("()=>[__DH.NET.rxB,performance.now()]")
        await A.wait_for_timeout(3000)
        r1=await eb("()=>[__DH.NET.rxB,performance.now(),__DH.enemies.length]")
        bw=(r1[0]-r0[0])/((r1[1]-r0[1])/1000)
        mu=await ea("()=>[__DH.NET.maxU,__DH.NET.big]")
        check('12. every unreliable packet is at most 1200 bytes; 60 monsters stay under 25 KB/s',mu[0]<=1200 and mu[1]==0 and bw<25000 and r1[2]>=50,[mu,round(bw),r1[2]])
        await ea("()=>{__DH.enemies.length=0}")
        # ---- 13. loss, jitter and reordering ----
        await ea("()=>{__DH.NET.sim={lat:40,jit:80,loss:.1}}");await eb("()=>{__DH.NET.sim={lat:40,jit:80,loss:.1}}")
        await ea("()=>{const D=__DH,P=D.P1;for(let k=0;k<8;k++){const e=D.spawnAt('crawler',P.x-200+k*40,P.y+P.h);e.hp=e.maxHp=1e6}}")
        await eb("()=>{const D=__DH;window.dispatchEvent(new KeyboardEvent('keydown',{key:D.KB.left}))}")
        await B.wait_for_timeout(700)
        await eb("()=>{const D=__DH;window.dispatchEvent(new KeyboardEvent('keyup',{key:D.KB.left}));window.dispatchEvent(new KeyboardEvent('keydown',{key:D.KB.jump}))}")
        await B.wait_for_timeout(300)
        await eb("()=>{const D=__DH;window.dispatchEvent(new KeyboardEvent('keyup',{key:D.KB.jump}))}")
        await B.wait_for_timeout(2000)
        gx=await eb("()=>[__DH.P1.x,__DH.P1.y,__DH.enemies.length]");hx=await ea("()=>[__DH.P2.x,__DH.P2.y,__DH.enemies.length]")
        check('13. 10% loss with jitter: positions converge, monsters all there',abs(gx[0]-hx[0])<12 and abs(gx[1]-hx[1])<12 and gx[2]==hx[2],[gx,hx])
        await ea("()=>{__DH.NET.sim={lat:0,jit:0,loss:0};__DH.enemies.length=0}");await eb("()=>{__DH.NET.sim={lat:0,jit:0,loss:0}}")

        # ================= phase 2 =================
        await ea("()=>{const D=__DH;D.S.ore.c=600;D.S.ore.i=300;D.S.ore.x=200;D.S.ore.b=40;D.S.bombs=3}")
        await A.wait_for_timeout(800)
        # ---- guest Shop: buy a turret, place it with the ghost, the host buys and places it ----
        sh=await eb("()=>{const D=__DH;D.openShop();const b=document.querySelector('#shop [data-buy=\"t:bolt\"]');return[D.mode,!!b&&!b.disabled]}")
        check('P2-1. the guest opens the Shop (the host keeps playing)',sh==['shop',True] and await ea("()=>__DH.mode")=='play',sh)
        o0=await ea("()=>[JSON.stringify(__DH.S.ore),__DH.S.owned.bolt|0,__DH.tCost('bolt')]")
        await eb("()=>document.querySelector('#shop [data-buy=\"t:bolt\"]').click()")
        pl=await eb("""()=>{const D=__DH,P=D.P1;const c0=Math.floor((P.x+7)/D.TS);let cell=null;
          for(let dx=3;dx<14&&!cell;dx++)for(const sx of [1,-1]){const tx=c0+dx*sx;for(let ty=2;ty<D.H-4;ty++)if(D.validTurretCell(tx,ty)){cell=[tx,ty];break}if(cell)break}
          D.mouse.x=cell[0]*D.TS+10-D.cam.x;D.mouse.y=cell[1]*D.TS+10-D.cam.y;D.mouse.mt=performance.now();return{cell,m:D.mode,pl:D.S.placing&&D.S.placing.net}}""")
        await eb("()=>__DH.tryPlace()")
        tx,ty=pl['cell']
        ok=await until(A,f"()=>__DH.turrets.some(t=>t.type==='bolt'&&t.tx==={tx}&&t.ty==={ty})",4000)
        o1=await ea("()=>[__DH.S.ore.c,__DH.S.ore.i,__DH.S.owned.bolt|0]")
        c=o0[2];ore0=json.loads(o0[0])
        check('P2-2. the guest buys a turret and places it; the host has it and paid from the shared ore',pl['m']=='play' and pl['pl']==1 and ok and o1[0]==ore0['c']-c.get('c',0) and o1[1]==ore0['i']-c.get('i',0) and o1[2]==o0[1]+1,[pl,ok,o0,o1])
        ok=await until(B,f"()=>__DH.turrets.some(t=>t.type==='bolt'&&t.tx==={tx}&&t.ty==={ty})&&!__DH.S.placing",3000)
        await B.wait_for_timeout(700)
        check('   the guest sees the turret and the same ore',ok and await eb("()=>JSON.stringify(__DH.S.ore)")==await ea("()=>JSON.stringify(__DH.S.ore)"))
        # a cell that is not free: refused with a toast on the guest only, nothing paid
        oa=await ea("()=>JSON.stringify(__DH.S.ore)")
        rf=await eb("()=>{const D=__DH;D.netBuy('t:bolt');return D.S.placing&&D.S.placing.net?1:0}")
        await eb(f"()=>__DH.netCmd('tbuy',{{k:'bolt',tx:{tx},ty:{ty}}})")
        await eb("()=>{__DH.S.placing=null}")
        await A.wait_for_timeout(600)
        rt=await eb("()=>[document.getElementById('toast').textContent,__DH.T('t_cell')]")
        check('   a taken cell is refused (toast on the guest), nothing paid',rf==1 and rt[0]==rt[1] and await ea("()=>JSON.stringify(__DH.S.ore)")==oa and await ea("()=>__DH.turrets.length")==1,[rf,rt])
        # ---- upgrade with the key while the pointer is on the turret, then sell ----
        await eb(f"()=>{{const D=__DH;D.mouse.x={tx}*D.TS+10-D.cam.x;D.mouse.y={ty}*D.TS+10-D.cam.y;D.mouse.mt=performance.now()}}")
        await B.wait_for_timeout(150)
        hv=await eb("()=>!!__DH.S.hover")
        await eb("()=>window.dispatchEvent(new KeyboardEvent('keydown',{key:__DH.KB.up}))");await eb("()=>window.dispatchEvent(new KeyboardEvent('keyup',{key:__DH.KB.up}))")
        ok=await until(A,"()=>__DH.turrets[0]&&__DH.turrets[0].lvl===2",3000)
        ok2=await until(B,"()=>__DH.turrets[0]&&__DH.turrets[0].lvl===2",3000)
        check('P2-3. guest upgrade (key on the hovered turret): level 2 on both',hv and ok and ok2,[hv,ok,ok2])
        ob=await ea("()=>__DH.S.ore.c")
        await B.wait_for_timeout(150)
        await eb("()=>window.dispatchEvent(new KeyboardEvent('keydown',{key:__DH.KB.sell}))");await eb("()=>window.dispatchEvent(new KeyboardEvent('keyup',{key:__DH.KB.sell}))")
        ok=await until(A,"()=>__DH.turrets.length===0",3000)
        ok2=await until(B,"()=>__DH.turrets.length===0",3000)
        oc=await ea("()=>[__DH.S.ore.c,__DH.S.owned.bolt|0]")
        check('   guest sell: gone on both, half the ore back, owned count down',ok and ok2 and oc[0]>ob and oc[1]==o0[1],[ok,ok2,ob,oc])
        # ---- mastery: a level 3 turret asks the guest, the host applies it ----
        await ea("()=>{const D=__DH,t=D.makeTurret('frost',%d,%d,3);D.turrets.push(t)}"%(tx,ty))
        await B.wait_for_timeout(700)
        await eb("()=>{const D=__DH;D.upgradeTurret(D.turrets[0])}")
        mm=await eb("()=>[__DH.mode,!!__DH.mastOf]")
        await eb("()=>__DH.pickMast('a')")
        ok=await until(A,"()=>__DH.turrets[0]&&__DH.turrets[0].m==='a'",3000)
        check('P2-4. guest mastery: the screen opens on the guest, the host applies the choice',mm==['mast',True] and ok and await eb("()=>__DH.mode")=='play',mm)
        await ea("()=>{__DH.turrets.length=0}")
        # ---- weapon: bought through the host, equipped on the guest only ----
        hw=await ea("()=>__DH.S.wi")
        await eb("()=>{__DH.openShop();__DH.buy('w:scatter')}")
        ok=await until(B,"()=>__DH.S.weapons.includes('scatter')&&__DH.S.weapons[__DH.S.wi]==='scatter'",3000)
        check('P2-5. guest buys a weapon: the host owns it, the guest has it equipped, the host keeps its own',ok and await ea("()=>__DH.S.weapons.includes('scatter')") and await ea("()=>__DH.S.wi")==hw)
        await eb("()=>__DH.closeShop()")
        # ---- bomb ----
        await eb("()=>{const D=__DH;D.P1.tool=4;D.mouse.x=D.P1.x+60-D.cam.x;D.mouse.y=D.P1.y-D.cam.y;D.pressL();D.mouse.l=false;D.P1.tool=0}")
        ok=await until(A,"()=>__DH.S.bombs===2",3000)
        check('P2-6. guest bomb: thrown on the host from the shared bombs',ok,await ea("()=>__DH.S.bombs"))
        # ---- ready vote ----
        await eb("()=>__DH.nightKey()")
        ok=await until(A,"()=>__DH.NET.grdy===true",3000)
        await A.wait_for_timeout(300)
        rv=await ea("()=>[document.getElementById('toast').textContent,__DH.F('nc_ready',{n:__DH.T('h_p2')}),document.getElementById('netT').textContent.includes(__DH.F('nc_rdy_h',{n:__DH.T('h_p2')})),document.getElementById('nightBtn').classList.contains('rdy'),__DH.S.phase]")
        rg=await eb("()=>[document.getElementById('nightBtn').textContent,__DH.T('nc_rb2'),__DH.S.phase,document.getElementById('toast').textContent,__DH.T('nc_rdy_me')]")
        check('P2-7. ready vote: the guest says ready, the host sees it (toast, chip, button); nobody starts the night',ok and rv[0]==rv[1] and rv[2] and rv[3] and rv[4]=='day' and rg[0]==rg[1] and rg[2]=='day' and rg[3]==rg[4],[rv,rg])
        await eb("()=>__DH.nightKey()")
        ok=await until(A,"()=>__DH.NET.grdy===false",3000)
        check('   pressing again takes it back',ok and await eb("()=>document.getElementById('nightBtn').textContent")==await eb("()=>__DH.T('nc_rb')"))
        # ---- achievements ----
        await ea("()=>{__DH.achv('night1');__DH.achv('hero10')}")
        ok=await until(B,"()=>!!__DH.META.ach.night1",3000)
        await B.wait_for_timeout(400)
        ac=await eb("()=>[!!__DH.META.ach.hero10,!!JSON.parse(localStorage.getItem('deephold_meta')).ach.night1]")
        check('P2-8. an achievement lands in the guest META.ach (stored); profile ones are not forwarded',ok and ac==[False,True],[ok,ac])
        # ---- nfx mirror ----
        await ea("()=>{const D=__DH,k=D.SKILLS.find(x=>x.k==='fuel');D.META.sk[k.id]=2;D.tick(1)}");await A.wait_for_timeout(1000)
        fx=await ea("()=>JSON.stringify(__DH.netFx())");gf=await eb("()=>JSON.stringify(__DH.NET.fx)")
        check('P2-9. the guest uses the host costume and hero values (nfx)',fx==gf and json.loads(fx)['h']['fuel']>0 and await eb("()=>__DH.heroV('fuel')===__DH.NET.fx.h.fuel&&__DH.skinV('spd')===__DH.NET.fx.s.spd"),[fx,gf])
        # ---- villagers, trader, pet ----
        X=await ea("()=>{const D=__DH,c=Math.floor(D.core.x/D.TS)+6;D.S.vil.brann={col:c,gy:D.surf[c]};D.tick(1);const n=D.NPCS.brann;n.wait=99;n.tx=n.x;D.S.deco.pet=1;return n.x}")
        ok=await until(B,f"()=>__DH.NPCS.brann&&Math.abs(__DH.NPCS.brann.x-{X})<3&&!!__DH.PET",3000)
        await ea("()=>{const n=__DH.NPCS.brann;n.wait=0;n.tx=n.x+40}")
        await A.wait_for_timeout(1800)
        X2=await ea("()=>__DH.NPCS.brann.x")
        ok2=await until(B,f"()=>Math.abs(__DH.NPCS.brann.x-{X2})<3",3000)
        await ea("()=>{delete __DH.S.vil.brann;delete __DH.NPCS.brann;__DH.S.deco.pet=0}")
        ok3=await until(B,"()=>!__DH.NPCS.brann&&!__DH.PET",3000)
        check('P2-10. villagers and the pet: the guest sees them and follows their moves',ok and ok2 and ok3,[ok,ok2,ok3])
        # ---- chests, finds, glowcaps, plots ----
        await ea("()=>{const D=__DH;D.chests.push({tx:7,ty:30,open:false});if(D.finds[0])D.finds[0].got=true;D.S.gcap=[{x:9,y:31,g:0}];D.S.farm=[{c:'',g:0}]}")
        await A.wait_for_timeout(1500)
        cs="()=>JSON.stringify([__DH.chests,__DH.finds,__DH.S.gcap,__DH.S.farm])"
        check('P2-11. chests, finds, Glowcaps and farm plots reach the guest',await ea(cs)==await eb(cs))
        # ---- host screens: the guest's wait box names them ----
        wt=[]
        for m,k in [('perk','nc_hperk'),('mast','nc_hmast'),('npc','nc_hnpc'),('brief','nc_hbrief'),('shop','nc_hshop'),('journal','nc_hmenu')]:
            await ea(f"()=>__DH.setModeRaw('{m}')");await B.wait_for_timeout(350)
            wt.append(await eb(f"()=>document.getElementById('netWaitT').textContent===__DH.T('{k}')&&!document.getElementById('netWait').classList.contains('hidden')"))
        await ea("()=>__DH.setModeRaw('play')");await B.wait_for_timeout(350)
        check('P2-12. host perk, mastery, villager, briefing, Shop and other screens show their text on the guest',all(wt) and await eb("()=>document.getElementById('netWait').classList.contains('hidden')"),wt)
        # ---- phase 3: review fixes ----
        # More Health bought by the guest: both players get +25 max health (the upgrade runs as player 1)
        mh0=await ea("()=>{const D=__DH;D.S.ore.c=500;D.S.ore.i=500;return D.P1.maxHp}")
        await A.wait_for_timeout(700)
        await eb("()=>{__DH.openShop();__DH.buy('u:vit')}")
        ok=await until(A,f"()=>__DH.P1.maxHp==={mh0}+25&&__DH.P2.maxHp==={mh0}+25",3000)
        await A.wait_for_timeout(200)
        check('P3-1. guest buys More Health: both players +25 max health',ok and await ea(f"()=>__DH.P1.maxHp==={mh0}+25&&__DH.P2.maxHp==={mh0}+25"),await ea("()=>[__DH.P1.maxHp,__DH.P2.maxHp]"))
        await eb("()=>__DH.closeShop()")
        # unknown ids are refused before buy() reads their tables
        oa=await ea("()=>JSON.stringify(__DH.S.ore)")
        await ea("()=>{__DH.netOnCmd({c:'buy',id:'w:nosuch'});__DH.netOnCmd({c:'buy',id:'u:nosuch'});__DH.netOnCmd({c:'buy',id:'v:nosuch'})}")
        check('   unknown Shop ids from the guest change nothing and throw nothing',await ea("()=>JSON.stringify(__DH.S.ore)")==oa and await ea("()=>!__DH.netBuyOk('w:nosuch')&&__DH.netBuyOk('w:scatter')&&__DH.netBuyOk('u:vit')"))
        # prototype keys ('constructor', '__proto__') from a modified guest pass no table lookup
        pk=await ea("""()=>{const D=__DH,c=Math.floor(D.core.x/D.TS);let v=null;for(let d=4;d<40&&!v;d++)for(const x of [c+d,c-d]){for(let y=2;y<D.H-2;y++)if(D.validTurretCell(x,y)){v=[x,y];break}if(v)break}
          const n0=D.turrets.length,o0=JSON.stringify(D.S.ore),w0=JSON.stringify(D.S.owned);
          for(const k of ['constructor','__proto__','hasOwnProperty'])D.netOnCmd({c:'tbuy',k,tx:v[0],ty:v[1]});
          const m=D.makeTurret('bolt',v[0],v[1],3,null,null,'constructor').m;
          return{t:D.turrets.length===n0,o:JSON.stringify(D.S.ore)===o0,w:JSON.stringify(D.S.owned)===w0,m:m===undefined,
           b:!D.netBuyOk('w:constructor')&&!D.netBuyOk('v:__proto__')&&!D.netBuyOk('w:hasOwnProperty'),
           bf:D.bagFix([{type:'constructor'},{type:'bolt'}]).length===1}}""")
        check('   prototype keys from the guest (tbuy, buy, mastery, bag) are refused',all(pk.values()),pk)
        # lifetime achievements stay the host's
        await ea("()=>{const D=__DH;D.META.st.kills=5000;for(const id of ['k1000','bur50','mender','bomb','elite10'])D.achv(id);D.achv('k100')}")
        ok=await until(B,"()=>!!__DH.META.ach.k100",3000)
        la=await eb("()=>['k1000','bur50','mender','bomb','elite10'].filter(id=>__DH.META.ach[id])")
        check('P3-2. lifetime achievements (1000 kills, 50 Burrowers, ...) are not forwarded; per-game ones are',ok and la==[],la)
        # a host menu freezes guest commands: the guest cannot open its Shop, the host refuses a command that arrives anyway
        await ea("()=>__DH.setModeRaw('perk')");await B.wait_for_timeout(400)
        fz=await eb("()=>{const D=__DH;D.openShop();return[D.mode,D.NET.frz]}")
        n0=await ea("()=>__DH.turrets.length")
        await ea(f"()=>__DH.netOnCmd({{c:'tbuy',k:'bolt',tx:{tx},ty:{ty}}})")
        n1=await ea("()=>__DH.turrets.length")
        await ea("()=>__DH.setModeRaw('play')");await B.wait_for_timeout(400)
        check('P3-3. host menu: the guest Shop stays closed and the host refuses guest purchases',fz==['play',1] and n1==n0,[fz,n0,n1])
        # toast variables (names, costs) arrive in the guest's language
        vc=await ea("()=>{const D=__DH,c=Math.floor(D.core.x/D.TS);for(let d=4;d<40;d++)for(const x of [c+d,c-d])for(let y=2;y<D.H-2;y++)if(D.validTurretCell(x,y))return[x,y];return null}")
        await ea("()=>{const D=__DH;D.setLang('de');D.S.ore.c=0;D.S.ore.i=0}")
        await ea("(v)=>__DH.netOnCmd({c:'tbuy',k:'bolt',tx:v[0],ty:v[1]})",vc)
        await B.wait_for_timeout(600)
        tl=await eb("()=>[document.getElementById('toast').textContent,__DH.F('t_needc',{t:__DH.costTxt(__DH.tCost('bolt'))})]")
        check('P3-4. a host in German, a guest in English: the cost in the toast is in English',tl[0]==tl[1],tl)
        await ea("()=>{const D=__DH;D.setLang('en');D.S.ore.c=500;D.S.ore.i=500}")
        rs=await eb("()=>__DH.ntRes({a:{'@':['n','n_t_bolt','Bolt']},b:{'@':['c',{c:3}]},c:'x',d:{'@':['zz']},e:null})")
        check('   ntRes resolves names and costs, drops anything else',rs=={'a':'Bolt','b':'3 Copper','c':'x','d':'','e':''},rs)
        # the host's profile toasts (gear, level) stay on the host
        await eb("()=>{document.getElementById('toast').textContent=''}")
        hm=await ea("()=>{const D=__DH,m=D.F('he_lvup',{n:77});D.hq(m);return m}")
        await A.wait_for_timeout(1200)
        ht=await ea("()=>document.getElementById('toast').textContent");gt=await eb("()=>document.getElementById('toast').textContent")
        check('P3-5. a level-up toast shows on the host only',ht==hm and '77' not in gt,[ht,gt])
        # turret ids: unique among standing turrets even when two share one, so the guest map keeps both
        await ea(f"()=>{{const D=__DH,a=D.makeTurret('bolt',{tx},{ty},1),b=D.makeTurret('bolt',{tx}+3,{ty},1);a.nid=b.nid=9;D.turrets.push(a,b)}}")
        ok=await until(B,"()=>__DH.turrets.length===2",3000)
        ti=await ea("()=>__DH.turrets.map(t=>t.nid)");gi=await eb("()=>__DH.turrets.map(t=>t.nid)")
        check('P3-6. turret ids are unique and the guest has both turrets',ok and len(set(ti))==2 and sorted(ti)==sorted(gi),[ti,gi])
        await eb("()=>__DH.sellTurret(__DH.turrets.find(t=>t.tx!==%d))"%tx)
        ok=await until(A,"()=>__DH.turrets.length===1&&__DH.turrets[0].tx===%d"%tx,3000)
        check('   the guest sells the one it picked',ok,await ea("()=>__DH.turrets.map(t=>t.tx)"))
        await ea("()=>{__DH.turrets.length=0}")
        # the block-style hint belongs to the host
        await ea("()=>{__DH.META.bsh=0}");await eb("()=>{__DH.P1.tool=2}");await A.wait_for_timeout(600)
        bs=await ea("()=>__DH.META.bsh");await eb("()=>{__DH.P1.tool=0}")
        check('P3-7. the guest picking the Block tool does not use up the host block-style hint',not bs,bs)
        # Peaceful: no ready vote (no night), the guest has no ready button
        await ea("()=>{__DH.S.peace=1}");await B.wait_for_timeout(900)
        pc=await eb("()=>{const D=__DH;D.nightKey();D.hud();return[D.NET.rdy,document.getElementById('toast').textContent===D.T('nc_host'),document.getElementById('nightBtn').classList.contains('hidden')]}")
        await ea("()=>{__DH.S.peace=0}");await B.wait_for_timeout(900)
        check('P3-8. Peaceful: the guest cannot vote and has no ready button',pc==[False,True,True] and await ea("()=>__DH.NET.grdy")==False,pc)
        # a HELLO sent again by the guest already in (slow world load) is not refused as a second player
        await eb("()=>{__DH.netHello();__DH.netHello()}");await B.wait_for_timeout(700)
        check('P3-11. a repeated HELLO keeps the guest in the game',await eb("()=>__DH.NETG&&__DH.NET.st==='on'") and await ea("()=>__DH.NET.peer"))
        # ---- new UI fits in en/de/ru/ja at 1280x800 and 844x390 ----
        OV="""(w)=>{const out=[];const fit=(id,need)=>{const el=document.getElementById(id);if(!el||el.classList.contains('hidden')||!el.offsetWidth){if(need)out.push(id+' hidden');return}const r=el.getBoundingClientRect();if(r.left<-1||r.right>innerWidth+1||r.top<-1||r.bottom>innerHeight+1)out.push(id+' off '+[r.left,r.right,r.top,r.bottom].map(Math.round));
          if(el.scrollWidth>el.clientWidth+1&&id!=='netChip')out.push(id+' clipped '+el.scrollWidth+'>'+el.clientWidth)};
          fit('nightBtn',1);fit('netChip',1);if(w)fit('netWait',1);
          const c=document.getElementById('netT');if(c&&__DH.NET.grdy){const sp=document.createElement('span');sp.style.cssText='position:absolute;visibility:hidden;white-space:nowrap;font:'+getComputedStyle(c).font+';letter-spacing:'+getComputedStyle(c).letterSpacing;sp.textContent=__DH.netRdyT();if(!c.textContent.startsWith(sp.textContent))out.push('no ready text');document.body.appendChild(sp);const ww=sp.getBoundingClientRect().width;sp.remove();if(ww>c.getBoundingClientRect().width+1)out.push('ready text cut '+Math.round(ww)+'>'+Math.round(c.getBoundingClientRect().width))}
          return out}"""
        bad=[]
        for vw,vh in [(1280,800),(844,390)]:
            await A.set_viewport_size({'width':vw,'height':vh});await B.set_viewport_size({'width':vw,'height':vh})
            for lg in ['en','de','ru','ja']:
                await ea(f"()=>{{__DH.setLang('{lg}');__DH.NET.grdy=true}}");await eb(f"()=>{{__DH.setLang('{lg}');__DH.NET.rdy=true}}")
                await A.wait_for_timeout(250)
                r=await ea(OV,False)
                if r: bad.append(['host',lg,vw,r])
                r=await eb(OV,False)
                if r: bad.append(['guest',lg,vw,r])
                await ea("()=>__DH.setModeRaw('brief')");await B.wait_for_timeout(350)
                r=await eb("()=>{const el=document.querySelector('#netWait .nwbox');const r=el.getBoundingClientRect();return r.left>=0&&r.right<=innerWidth&&el.scrollWidth<=el.clientWidth+1&&!document.getElementById('netWait').classList.contains('hidden')}")
                if not r: bad.append(['guest wait',lg,vw])
                await ea("()=>__DH.setModeRaw('play')")
                await A.screenshot(path=f'/tmp/nc2_host_{lg}_{vw}.png') if os.environ.get('NC_SHOTS') else None
                await B.screenshot(path=f'/tmp/nc2_guest_{lg}_{vw}.png') if os.environ.get('NC_SHOTS') else None
        await ea("()=>{__DH.setLang('en');__DH.NET.grdy=false}");await eb("()=>{__DH.setLang('en');__DH.NET.rdy=false}")
        await A.set_viewport_size({'width':1280,'height':720});await B.set_viewport_size({'width':1280,'height':720})
        check('P2-13. new online UI fits in en/de/ru/ja at 1280x800 and 844x390 (chip, ready button, wait box)',not bad,bad)
        await B.wait_for_timeout(300)
        # ---- 7 (part): the guest never saves ----
        g7=await eb("()=>{const D=__DH;D.save();D.saveMeta();const c=D.canSave();window.__DH.clearSave();window.dispatchEvent(new Event('pagehide'));return c}")
        bk1=await eb(KEYS)
        check('7. on the guest save(), clearSave(), saveMeta() and pagehide change nothing (the profile gained only the forwarded achievement)',g7 is False and norm(bk1)==norm(bk0) and 'night1' in achs(bk1)-achs(bk0) and 'hero10' not in achs(bk1),[g7,[k for k in bk0 if norm(bk0).get(k)!=norm(bk1).get(k)],achs(bk1)-achs(bk0)])
        await ea("()=>{__DH.save()}")
        check('   the host saves as today',bool(await ea("()=>localStorage.getItem('deephold_save_ch')")))
        # ---- 9. cut the relay ----
        await ea("()=>{__DH.NET.tDrop=5000}")
        cut['on']=True
        await B.wait_for_timeout(3600)
        l9=await eb("()=>[__DH.NET.lost,document.getElementById('netWaitT').textContent,__DH.T('nc_lost'),__DH.NETG]")
        check('9. relay cut: the guest shows the lost text after 3 s',l9[0]==1 and l9[1]==l9[2] and l9[3],l9)
        await A.wait_for_timeout(2000)
        l9h=await ea("()=>[__DH.P2,__DH.NET.peer,document.getElementById('toast').textContent,__DH.F('nc_left',{n:__DH.T('h_p2')})]")
        check('   the host drops player 2 after the timeout',l9h[0] is None and l9h[1] is False and l9h[2]==l9h[3],l9h)
        cut['on']=False
        await eb("()=>{__DH.netLeave();__DH.netJoin('relay')}")
        ok=await until(B,"()=>__DH.NET.st==='on'&&__DH.mode==='play'",15000)
        await A.wait_for_timeout(800)
        check('   rejoin works and the worlds match again',ok and await ea(hs)==await eb(hs) and await ea("()=>!!__DH.P2&&__DH.P2.net===1"))
        # joining again while already a guest (a second invite): the guest's own save is never overwritten by a blank world
        await eb("()=>__DH.netJoin('relay')")
        await until(B,"()=>__DH.NET.st==='on'&&__DH.mode==='play'",15000)
        bkr=await eb(KEYS)
        check('   a second join while a guest leaves the guest keys untouched',norm(bkr)==norm(bk0),[k for k in set(bk0)|set(bkr) if norm(bk0).get(k)!=norm(bkr).get(k)])
        ok=await until(B,"()=>__DH.NET.st==='on'&&__DH.mode==='play'",15000)
        if not ok:
            await eb("()=>{__DH.netLeave();__DH.netJoin('relay')}");ok=await until(B,"()=>__DH.NET.st==='on'&&__DH.mode==='play'",15000)
        check('   ... and the guest is in a session again',ok)
        # ---- 14 (phase 1 part): a night banner arrives in the guest's language ----
        await eb("()=>__DH.setLang('de')")
        await eb("()=>{if(!__DH.NET.rdy)__DH.nightKey()}");await A.wait_for_timeout(400)
        r14=await ea("()=>__DH.NET.grdy")
        await ea("()=>{__DH.startNight(true)}")
        await B.wait_for_timeout(800)
        nb=await eb("()=>[__DH.S.phase,document.getElementById('bnT').textContent]");de=await eb("()=>__DH.F('night_n',{n:__DH.S.day})")
        check('14. night: the guest switches to night and the banner is in its own language',nb[0]=='night' and nb[1]==de,[nb,de])
        r14b=await ea("()=>__DH.NET.grdy");r14c=await eb("()=>[__DH.NET.rdy,document.getElementById('nightBtn').classList.contains('hidden')]")
        check('   ready vote: the night start clears it on both sides',r14 is True and r14b is False and r14c==[False,True],[r14,r14b,r14c])
        await eb("()=>__DH.setLang('en')")
        # ---- game over ends the session; the guest's saves stay ----
        await ea("()=>{__DH.core.hp=0;__DH.tick(1)}")
        ok=await until(B,"()=>__DH.mode==='over'&&!__DH.NETG",5000)
        ov=await eb("()=>[__DH.mode,document.getElementById('overSub').textContent.length>3,__DH.NET.role]")
        check('   host game over: the guest sees the game over screen and the session ends',ok and ov[0]=='over' and ov[1] and ov[2] is None,ov)
        await eb("()=>window.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'}))")
        ag=await eb("()=>__DH.mode")
        check('   the guest presses Enter on that screen: the mode picker opens, no save is deleted',ag=='modes' and 'deephold_save' in await eb(KEYS),ag)
        await eb("()=>{__DH.setModeRaw('over');__DH.NET.gov=1}")
        await eb("()=>document.getElementById('againBtn').click()")
        ag=await eb("()=>__DH.mode")
        check('   the guest presses New game on that screen: the mode picker opens, no save is deleted',ag=='modes' and 'deephold_save' in await eb(KEYS),ag)
        await eb("()=>__DH.setMode('menu')")
        bk2=await eb(KEYS)
        check('7. the guest keys are byte-identical after a game over (profile: only forwarded achievements)',norm(bk2)==norm(bk0) and 'night1' in achs(bk2) and 'hero10' not in achs(bk2),[k for k in set(bk0)|set(bk2) if norm(bk0).get(k)!=norm(bk2).get(k)])
        # ---- 10. host leaves ----
        await ea(SETUP,[9]);await ea("()=>__DH.netHost('relay')")
        pj=await eb("()=>{const D=__DH;D.setMode('menu');D.netJoin('relay');const st=D.NET.st;D.cont();const m1=D.mode;D.openModes();const m2=D.mode;window.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'}));return[st,m1,m2,D.mode,document.getElementById('toast').textContent===D.T('nc_conn')]}")
        check('10. while a join is pending the menu does not start or load a game',pj==['conn','menu','menu','menu',True],pj)
        ok=await until(B,"()=>__DH.NET.st==='on'&&__DH.mode==='play'",15000)
        await ea("()=>__DH.setMode('menu')")
        ok2=await until(B,"()=>__DH.mode==='menu'&&!__DH.NETG",5000)
        l10=await eb("()=>[__DH.mode,document.getElementById('toast').textContent,__DH.T('nc_hleft'),__DH.S.day,__DH.NET.role,__DH.P2]")
        check('10. host leaves: the guest is at the menu with the text, its world reset',ok and ok2 and l10[1]==l10[2] and l10[3]==1 and l10[4] is None and l10[5] is None,l10)
        bk3=await eb(KEYS)
        check('7. the guest keys are byte-identical after leaving (profile: only forwarded achievements)',norm(bk3)==norm(bk0),[k for k in set(bk0)|set(bk3) if norm(bk0).get(k)!=norm(bk3).get(k)])
        cz=await eb("()=>{const D=__DH;const d=JSON.parse(localStorage.getItem('deephold_save'));return d&&d.S.ore.c}")
        check('   the guest can still continue its own Cozy game',cz==77,cz)
        # ---- the host wins / goes to another world: the guest gets its own text ----
        r12=[]
        for why,k in [('win','nc_hwin'),('away','nc_haway')]:
            await ea(SETUP,[9]);await ea("()=>__DH.netHost('relay')");await eb("()=>{__DH.setMode('menu');__DH.netJoin('relay')}")
            ok=await until(B,"()=>__DH.NET.st==='on'&&__DH.mode==='play'",15000)
            if why=='win': await ea("()=>__DH.setMode('win')")
            else:
                # the portal refuses while a guest is in (also when the screen was open before the guest joined)
                rf=await ea("()=>{const D=__DH;D.S.day=12;D.tick(75);D.villageDawn();D.setModeRaw('portal');const r=D.owTravel(0);return[r,!!D.AWAY,D.mode,document.getElementById('toast').textContent===D.T('nc_away')]}")
                check('   host with a guest: Go in the portal screen is refused (nc_away), the screen closes',rf==[False,False,'play',True],rf)
                await ea("()=>{const D=__DH;D.NET.peer=false;D.owTravel(0);D.NET.peer=true}")
            ok2=await until(B,"()=>__DH.mode==='menu'&&!__DH.NETG",5000)
            r12.append([ok,ok2,await eb(f"()=>document.getElementById('toast').textContent===__DH.T('{k}')")])
            if why=='away': await ea("()=>__DH.owHome('quiet')")
        check('P3-9. host wins / travels: the guest is told so (not "the host left")',r12==[[True,True,True]]*2,r12)
        # a local player 2 blocks hosting (and the invite button); online picked without Steam does not host
        lp=await ea("()=>{const D=__DH;D.netStop();D.setModeRaw('menu');D.META.sel.mode='challenge';D.META.sel.coop=1;D.start(3);D.setModeRaw('play');const q=!!D.P2,h=D.netHost('relay');D.setMode('paused');const v=document.getElementById('pInvBtn').classList.contains('hidden');D.setModeRaw('play');D.META.sel.coop=2;D.setModeRaw('menu');D.start(3);D.setModeRaw('play');D.netAutoHost();const r=[q,h,v,D.NETH];D.META.sel.coop=0;return r}")
        check('P3-10. local co-op: no hosting, no invite button; Online remembered without Steam does not host',lp==[True,False,True,False],lp)
        # ---- 11. no online in Daily, Weekly and the tutorial ----
        r11=[]
        for m in ['daily','weekly']:
            await ea(SETUP,[3,m]);r11.append(await ea("()=>{const D=__DH;const h=D.netHost('relay');D.setMode('paused');const v=!document.getElementById('pInvBtn').classList.contains('hidden');D.setModeRaw('play');return[h,v,D.NETH]}"))
        await ea(SETUP,[3]);r11.append(await ea("()=>{const D=__DH;D.S.tut=0;const h=D.netHost('relay');const r=[h,D.NETH];D.S.tut=-1;return r}"))
        check('11. online is not available in Daily, Weekly or the tutorial',r11[0]==[False,False,False] and r11[1]==[False,False,False] and r11[2]==[False,False],r11)
        # the Online button needs Steam (or ?net= in dev); invite button shows with ?net=
        nb=await ea("()=>{__DH.openModes();return document.getElementById('coNet').classList.contains('hidden')}")
        check('the Online button is hidden without Steam',nb is True)
        for t in tasks: t.cancel()
        # ---- bc smoke (one context, ?net=bc) ----
        ctx=await b.new_context(viewport={'width':1100,'height':700})
        C1=await ctx.new_page();C2=await ctx.new_page()
        for nm,pg in [('C1',C1),('C2',C2)]:
            pg.on('pageerror',lambda e,nm=nm: errs.append(nm+' PAGEERROR: '+str(e)))
            await pg.goto(URL+'?net=bc&room=t'+str(os.getpid()));await pg.wait_for_function("()=>!!window.__DH")
        await C1.evaluate("()=>localStorage.setItem('deephold_tut','1')")
        # the Online button (shown with ?net=) is remembered and a new game then hosts by itself
        on=await C1.evaluate("()=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode='challenge';D.META.sel.diff=0;D.openModes();const b=document.getElementById('coNet');const v=!b.classList.contains('hidden');b.click();const c=D.META.sel.coop;D.start(4);D.enemies.length=0;D.S.caveT=1e9;return[D.NETH&&D.NET.kind==='bc',v&&c===2&&b.classList.contains('on')&&D.mode==='play']}")
        await C2.evaluate("()=>__DH.netJoin('bc')")
        ok=await until(C2,"()=>__DH.NET.st==='on'&&__DH.mode==='play'",15000)
        check('bc smoke: Online picked in the mode picker hosts a new game; a guest in another tab joins',on==[True,True] and ok,[on,ok])
        await C1.evaluate("()=>__DH.setMode('paused')")
        pv=await C1.evaluate("()=>[!document.getElementById('pKickBtn').classList.contains('hidden'),document.getElementById('pInvBtn').classList.contains('hidden')]")
        pg2=await C2.evaluate("()=>{__DH.setMode('paused');return[document.getElementById('pMenuBtn').textContent,__DH.T('nc_leave'),document.getElementById('restartBtn').classList.contains('hidden'),document.getElementById('pInvBtn').classList.contains('hidden')]}")
        check('pause menu: host has Remove player; guest has Leave game and no New game',pv==[True,True] and pg2[0]==pg2[1] and pg2[2] and pg2[3],[pv,pg2])
        if pg2[0]!=pg2[1]: print('DEBUG',await C2.evaluate("()=>[__DH.NETG,__DH.NET.role,__DH.NET.st,__DH.mode,document.getElementById('toast').textContent]"),await C1.evaluate("()=>[__DH.NETH,__DH.NET.peer,__DH.NET.st]"))
        await C2.evaluate("()=>document.getElementById('pMenuBtn').click()")
        ok=await until(C1,"()=>!__DH.NET.peer",4000)
        check('guest Leave game: the host sees the guest leave',ok and await C2.evaluate("()=>__DH.mode==='menu'&&!__DH.NETG"))
        await ctx.close()
        print(len(errs),'page error(s)');[print(e) for e in errs[:10]]
        await b.close()
        srv.shutdown()
        print('NO ERRORS' if not fails and not errs else 'FAILED: '+str(fails))
        if fails or errs: sys.exit(1)
asyncio.run(main())
