import os,sys,pathlib
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# v1.7 co-op: a second player on the same screen with a gamepad. Player 2 is not saved, shares ores and the Core,
# is off in Daily/Weekly, and monsters go for the nearest player. Note: __DH.tick(n) runs n frames of 1/30 s.
SETUP="""(a)=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode=a[1]||'challenge';D.META.sel.diff=0;D.META.sel.curses=[];D.META.sel.char='miner';D.META.sel.coop=a[2]===undefined?1:a[2];D.start(a[0]);D.setModeRaw('play');D.S.tip=null;D.S.tut=-1;
  D.enemies.length=0;D.S.spawnQ=[];D.S.caveT=1e9;D.S.phase='day';D.P.tool=2;if(D.P2)D.P2.tool=2;D.turrets.length=0}"""
MOCK="""(n)=>{window.__gps=Array.from({length:n},(_,k)=>({id:'Mock Pad '+k,index:k,connected:true,axes:[0,0,0,0],buttons:Array.from({length:17},()=>({pressed:false,value:0}))}));navigator.getGamepads=()=>window.__gps}"""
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
        # ---- the toggle in the mode picker ----
        t=await ev("""()=>{const D=__DH;D.openModes&&D.openModes();const seg=document.getElementById('coopSeg');const r=[!!seg,seg.querySelectorAll('[data-co]:not(.hidden)').length];
          seg.querySelector('[data-co="1"]').click();r.push(D.META.sel.coop,JSON.parse(localStorage.getItem('deephold_meta')).sel.coop,document.getElementById('coopH').textContent.length>10,seg.querySelector('[data-co="1"]').classList.contains('on'));
          seg.querySelector('[data-co="0"]').click();r.push(D.META.sel.coop,document.getElementById('coopH').textContent);return r}""")
        check('mode picker has a 1/2 players switch that is remembered',t[:2]==[True,2] and t[2]==1 and t[3]==1 and t[4] and t[5] and t[6]==0 and t[7]=='',t)
        # ---- off: no player 2 ----
        await ev(SETUP,[5,'challenge',0])
        o=await ev("()=>{const D=__DH;D.tick(5);return[D.P2,D.P1===D.P,document.getElementById('p2Row').classList.contains('hidden')]}")
        check('1 player: no player 2, no P2 health row',o[0] is None and o[1],o)
        # ---- on ----
        await ev(SETUP,[5])
        c=await ev("""()=>{const D=__DH,a=D.P1,q=D.P2;D.tick(3);return{has:!!q,diff:q!==a,left:q.x<D.core.x,hp:q.hp===q.maxHp,mx:q.maxHp===a.maxHp,p2:q.p2,look:q.chs!==undefined,isP:D.P===a}}""")
        await pg.wait_for_timeout(400);c['row']=await ev("()=>!document.getElementById('p2Row').classList.contains('hidden')")
        check('2 players: player 2 starts left of the Core with full health and another look',c['has'] and c['diff'] and c['left'] and c['hp'] and c['mx'] and c['p2']==1 and c['look'],c)
        check('after an update P is player 1 again; the P2 health row shows',c['isP'] and c['row'],c)
        # ---- one pad: the pad drives player 2, keyboard stays with player 1 ----
        await ev(MOCK,[1])
        m=await ev("""()=>{const D=__DH,a=D.P1,q=D.P2;a.vx=0;q.vx=0;const ax=a.x,qx=q.x;__gps[0].axes[0]=1;for(let i=0;i<10;i++){D.pollPad();D.tick(1)}__gps[0].axes[0]=0;D.pollPad();
          return[q.x-qx,Math.abs(a.x-ax),D.PIN.ax]}""")
        check('one gamepad moves player 2, not player 1',m[0]>20 and m[1]<2 and m[2]==0,m)
        k=await ev("""()=>{const D=__DH,a=D.P1,q=D.P2;a.vx=q.vx=0;const qx=q.x,ax=a.x;window.dispatchEvent(new KeyboardEvent('keydown',{key:D.KB?D.KB.right:'d'}));for(let i=0;i<10;i++){D.pollPad();D.tick(1)}window.dispatchEvent(new KeyboardEvent('keyup',{key:D.KB?D.KB.right:'d'}));D.tick(1);return[a.x-ax,Math.abs(q.x-qx)]}""")
        check('the keyboard moves player 1 only',k[0]>20 and k[1]<3,k)
        tl=await ev("""()=>{const D=__DH,q=D.P2,g=__gps[0];q.tool=0;const t0=q.tool;g.buttons[5].pressed=true;D.pollPad();g.buttons[5].pressed=false;D.pollPad();const t1=q.tool;
          g.buttons[1].pressed=true;D.pollPad();g.buttons[1].pressed=false;D.pollPad();const rc=q.recall>0;q.recall=0;return[t0,t1,rc,D.P1.tool,D.mode]}""")
        check('pad RB changes player 2 tool, B starts player 2 return to Core',tl[0]==0 and tl[1]==1 and tl[2] and tl[3]==2 and tl[4]=='play',tl)
        st=await ev("""()=>{const D=__DH,g=__gps[0];g.buttons[9].pressed=true;D.pollPad();g.buttons[9].pressed=false;D.pollPad();const m=D.mode;D.setModeRaw('play');return m}""")
        check('player 2 Start pauses the game',st=='paused',st)
        # ---- two pads ----
        await ev("()=>{const P=__gps[0];__gps.push({id:'Mock Pad 1',index:1,connected:true,axes:[0,0,0,0],buttons:Array.from({length:17},()=>({pressed:false,value:0}))})}")
        tp=await ev("""()=>{const D=__DH,a=D.P1,q=D.P2;a.vx=q.vx=0;const ax=a.x,qx=q.x;__gps[0].axes[0]=1;__gps[1].axes[0]=-1;for(let i=0;i<10;i++){D.pollPad();D.tick(1)}__gps[0].axes[0]=0;__gps[1].axes[0]=0;D.pollPad();D.tick(1);return[a.x-ax,q.x-qx]}""")
        check('a second pad joins: player 2 keeps its pad, the new pad plays player 1',tp[0]<-20 and tp[1]>20,tp)
        dc=await ev("""()=>{const D=__DH,a=D.P1,q=D.P2;__gps.splice(0,1);a.vx=q.vx=0;const ax=a.x,qx=q.x;__gps[0].axes[0]=1;for(let i=0;i<10;i++){D.pollPad();D.tick(1)}__gps[0].axes[0]=0;D.pollPad();D.tick(1);return[a.x-ax,Math.abs(q.x-qx)]}""")
        check('player 2 pad disconnects: player 1 keeps its pad, player 2 stops',dc[0]>20 and dc[1]<3,dc)
        await ev(SETUP,[5]);await ev(MOCK,[2])
        tp=await ev("""()=>{const D=__DH,a=D.P1,q=D.P2;a.vx=q.vx=0;const ax=a.x,qx=q.x;__gps[0].axes[0]=-1;__gps[1].axes[0]=1;for(let i=0;i<10;i++){D.pollPad();D.tick(1)}__gps[0].axes[0]=0;__gps[1].axes[0]=0;D.pollPad();D.tick(1);return[a.x-ax,q.x-qx]}""")
        check('new game with two gamepads: pad 1 plays player 1, pad 2 plays player 2',tp[0]<-20 and tp[1]>20,tp)
        mp=await ev("""()=>{const D=__DH,g=__gps[1],q=D.P2;D.setModeRaw('paused');g.buttons[1].pressed=true;D.pollPad();D.setModeRaw('play');D.pollPad();g.buttons[1].pressed=false;D.pollPad();return q.recall}""")
        check('a button held while a menu closes does not count as a new press for player 2',mp==0,mp)
        ps=await ev("""()=>{const D=__DH,g=__gps[1];D.pollPad();g.buttons[9].pressed=true;D.pollPad();g.buttons[9].pressed=false;D.pollPad();const m1=D.mode;g.buttons[9].pressed=true;D.pollPad();g.buttons[9].pressed=false;D.pollPad();return[m1,D.mode]}""")
        check('two pads: player 2 Start pauses and Start again resumes',ps==['paused','play'],ps)
        kp=await ev("""()=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode='challenge';D.META.sel.coop=1;D.start(9);D.setModeRaw('play');D.S.tut=-1;const a=D.P1,q=D.P2;a.vx=q.vx=0;const ax=a.x,qx=q.x;
          __gps[1].axes[0]=1;for(let i=0;i<10;i++){D.pollPad();D.tick(1)}__gps[1].axes[0]=0;D.pollPad();return[q.x-qx,Math.abs(a.x-ax)]}""")
        check('a new game keeps player 2 on the same pad',kp[0]>20 and kp[1]<3,kp)
        await ev("()=>{navigator.getGamepads=()=>[];__DH.pollPad()}")
        # ---- shooting with the pad ----
        await ev(SETUP,[6]);await ev(MOCK,[1])
        sh=await ev("""()=>{const D=__DH,q=D.P2,g=__gps[0];q.tool=0;q.fireCd=0;const n=D.bullets.length;g.buttons[7].pressed=true;g.buttons[7].value=1;g.axes[2]=1;D.pollPad();D.tick(1);const n2=D.bullets.length;
          g.buttons[7].pressed=false;g.buttons[7].value=0;g.axes[2]=0;D.pollPad();return[n2-n,Math.cos(q.aim)>.9]}""")
        check('player 2 right trigger fires along the right stick',sh[0]>=1 and sh[1],sh)
        await ev("()=>{navigator.getGamepads=()=>[];__DH.pollPad()}")
        # ---- monsters pick the nearest player ----
        await ev(SETUP,[7])
        nt=await ev("""()=>{const D=__DH,a=D.P1,q=D.P2;q.x=D.core.x-22;q.y=D.core.y+D.core.h-q.h-2;q.vx=q.vy=0;a.x=D.core.x+40*20;a.vx=0;D.tick(10);const e=D.spawnAt('crawler',q.x-24,q.y+q.h-1);const n1=D.nearPl(e.x,e.y)===q;const qh=q.hp,ah=a.hp;q.inv=0;a.inv=0;
          D.S.phase='night';for(let i=0;i<150;i++){D.tick(1);if(q.hp<qh)break}D.S.phase='day';D.enemies.length=0;return[n1,q.hp<qh,a.hp===ah,D.P===a]}""")
        check('a monster next to player 2 attacks player 2',nt[0] and nt[1] and nt[2] and nt[3],nt)
        dd=await ev("()=>{const D=__DH,a=D.P1,q=D.P2;q.dead=true;const r=D.nearPl(q.x,q.y)===a;q.dead=false;return r}")
        check('a downed player is never the target',dd)
        # ---- explosions and monster shots hit player 2 ----
        bm=await ev("""()=>{const D=__DH,a=D.P1,q=D.P2;q.hp=q.maxHp;q.inv=0;a.inv=0;const ah=a.hp;D.boom(D.cxOf?0:q.x+7,q.y+17,40,null,false);return[q.hp<q.maxHp,a.hp===ah]}""")
        check('an explosion next to player 2 hurts player 2 only',bm[0] and bm[1],bm)
        es=await ev("""()=>{const D=__DH,q=D.P2;q.hp=q.maxHp;q.inv=0;D.eshots.push({x:q.x+7,y:q.y+17,vx:10,vy:0,g:0,age:1,life:1,dmg:9});D.tick(1);return q.hp<q.maxHp}""")
        check('a monster shot hits player 2',es)
        # ---- down and back ----
        dn=await ev("""()=>{const D=__DH,q=D.P2;q.inv=0;q.hp=1;D.boom(q.x+7,q.y+17,40,null,false);const d=q.dead;D.tick(30*6);return[d,q.dead,q.hp===q.maxHp,Math.abs(q.x-(D.core.x-22))<60,D.P1.dead]}""")
        check('player 2 goes down and comes back at the Core after 5 s, player 1 keeps playing',dn[0] and not dn[1] and dn[2] and dn[3] and not dn[4],dn)
        # ---- shared ore pickup ----
        dr=await ev("""()=>{const D=__DH,q=D.P2;const c=D.S.ore.c;D.drops.push({x:q.x+7,y:q.y+17,vx:0,vy:0,k:'c',t:1});D.tick(2);return D.S.ore.c-c}""")
        check('ore picked up by player 2 goes to the shared ores',dr==1,dr)
        # ---- camera ----
        cm=await ev("""()=>{const D=__DH,a=D.P1,q=D.P2;q.x=a.x+200;q.y=a.y;const f=D.camFocus();const mid=Math.abs((f.x+f.w/2)-((a.x+q.x)/2+a.w/2))<1;q.x=a.x+5000;const f2=D.camFocus();return[mid,f2===a]}""")
        check('the camera follows the middle of both players, or player 1 when they are far apart',cm[0] and cm[1],cm)
        lt=await ev("""()=>{const D=__DH,a=D.P1,q=D.P2;q.x=a.x+3000;q.y=a.y;q.vx=0;D.tick(30*5);return Math.abs(q.x-a.x)<40}""")
        check('player 2 who stays off the screen for 4 s jumps back to player 1',lt)
        # ---- max health follows player 1 ----
        mh=await ev("""()=>{const D=__DH;D.P1.maxHp+=20;D.tick(1);const r=D.P2.maxHp===D.P1.maxHp;D.P1.maxHp-=20;return r}""")
        check('player 2 max health follows player 1 (Shop upgrades, perks, gear)',mh)
        # ---- weapons: own pick ----
        wp=await ev("""()=>{const D=__DH,q=D.P2,a=D.P1;D.S.weapons=['blaster','scatter'];D.S.wi=0;q.wi=1;q.tool=0;q.fireCd=0;q.y=a.y-200;q.x=a.x;q.vy=0;D.PIN.mt=0;q.face=1;D.PIN.l=true;const n=D.bullets.length;D.tick(1);D.PIN.l=false;return D.bullets.length-n}""")
        check('player 2 has an own weapon pick (Scatter while player 1 holds the Blaster)',wp==6,wp)
        # ---- save / load: player 2 is not saved, comes back fresh ----
        sv=await ev("""()=>{const D=__DH;D.P2.x+=999;D.save();const raw=localStorage.getItem('deephold_save_ch');D.setModeRaw('menu');D.load('ch');D.setModeRaw('play');
          return[raw.indexOf('"p2"')<0&&raw.indexOf('inp')<0,!!D.P2,D.P2.x<D.core.x,D.P1===D.P]}""")
        check('player 2 is not in the save; a loaded game gets player 2 back at the Core',sv[0] and sv[1] and sv[2] and sv[3],sv)
        # ---- Daily / Weekly: no co-op ----
        dy=await ev("""()=>{const D=__DH;D.setModeRaw('menu');D.META.sel.coop=1;D.META.sel.mode='daily';D.start(0);D.setModeRaw('play');D.S.tut=-1;const a=D.P2;D.setModeRaw('menu');D.META.sel.mode='weekly';D.start(0);D.setModeRaw('play');const b=D.P2;D.setModeRaw('menu');return[a,b]}""")
        check('Daily and Weekly Challenges are single player',dy==[None,None],dy)
        await ev("()=>{localStorage.removeItem('deephold_save_dy');localStorage.removeItem('deephold_save_wk')}")
        # ---- drawing: no errors over a few frames with both players ----
        await ev(SETUP,[8])
        await ev("()=>{__DH.setModeRaw('play')}");await pg.wait_for_timeout(600)
        rn=await ev("()=>{const D=__DH;D.render();return [!!D.P2,D.P===D.P1]}")
        check('the game draws both players without errors',rn==[True,True],rn)
        # ---- review fixes ----
        rv=await ev("""()=>{const D=__DH,a=D.P1,q=D.P2;q.hp=5;a.hp=a.maxHp;q.x=a.x;D.save();const sv=JSON.parse(localStorage.getItem('deephold_save_ch'));
          D.S.deco=D.S.deco||{};D.S.deco.fire=1;q.x=D.core.x-22;q.y=D.core.y+D.core.h-q.h-2;q.dead=false;q.hp=10;q.lastHurt=-99;const h0=q.hp;D.tick(30);const healed=q.hp-h0>10;D.S.deco.fire=0;
          return[sv.P.hp,healed]}""")
        check('the save holds player 1 health even when player 2 is hurt',rv[0]>=90,rv)
        check('the campfire heals player 2 too',rv[1],rv)
        # ---- languages ----
        lg=await ev("""()=>{const D=__DH,r={};for(const l of Object.keys(D.L)){D.setLang(l);r[l]=[D.T('co_l'),D.T('co_2'),D.T('h_p2')]}D.setLang('en');return r}""")
        check('co-op texts exist in every language',all(all(x and not x.startswith('co_') and not x.startswith('h_') for x in v) for v in lg.values()),lg)
        await ev("()=>{const D=__DH;D.setModeRaw('menu');D.META.sel.coop=0;D.saveMeta&&D.saveMeta()}")
        print(len(errs),'page error(s)');[print(e) for e in errs[:10]]
        await b.close()
        print('NO ERRORS' if not fails and not errs else 'FAILED: '+str(fails))
        if fails or errs: sys.exit(1)
asyncio.run(main())
