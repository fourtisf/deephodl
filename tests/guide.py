import os,sys,pathlib,math
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
OUT=pathlib.Path(__file__).resolve().parent/"out";OUT.mkdir(exist_ok=True)
import asyncio
from playwright.async_api import async_playwright
# Shopping-list guide ("Follow the list") and suggested placement spots.
#  - The briefing's list has a "Follow the list" button and a "Buy →" chip on every line; a line or the button starts the guide.
#  - The Shop opens on the current item with a step banner; a turret bought from the list goes to placing with suggested spots
#    (valid cells, best first), and once it stands the Shop opens on the next item ("×7" lines stay until 7 are placed).
#  - Weapons and Shop upgrades move on at once; turret-upgrade lines are done in the world ({K_up}), {K_shop} skips them.
#  - Esc, the Shop's close button, Stop, cancelling the placement, night start and leaving the game end the guide (placing refunded).
#  - The guide never spends ore by itself. Suggestions are off in the tutorial, in Peaceful and with the briefing Off.
#  - {K_swap} jumps the placement cursor to the next spot (keyboard, pad X, touch button); a tap next to a spot places on it.
#  - Flyers tonight: an anti-air turret's best spot is next to the Core. Every language fits at 844x390 and 1280x800.
START="""(a)=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode=a[0];D.META.sel.diff=0;D.META.sel.curses=[];D.META.sel.coop=0;D.start(11);D.setModeRaw('play');D.S.tip=null;D.enemies.length=0;D.S.spawnQ=[];D.ADVC=null;D.SET.brief='on'}"""
SETUP="""(a)=>{const D=__DH,S=D.S;S.day=a.day;S.nextWave=D.waveFor(a.day);D.turrets.length=0;const cx=Math.floor(D.core.x/20);let k=0;
 for(const [t,n,l] of a.t)for(let i=0;i<n;i++){const side=a.one?-1:(k%2?1:-1),tx=cx+side*(3+(a.one?k:k>>1));let ty=0;while(ty<D.H-2&&!D.tiles[(ty+1)*D.W+tx])ty++;D.turrets.push({type:t,tx,ty,x:tx*20,y:ty*20,w:20,h:20,lvl:l||1,hp:50,maxHp:50,cd:1,ang:-1.5,flash:0,spent:{}});k++}
 for(const k in D.TDEF)S.owned[k]=0;for(const t of D.turrets)S.owned[t.type]++;
 S.blaster=a.w||1;if(a.ore)Object.assign(S.ore,a.ore);D.core.hp=D.core.maxHp*(a.core||1);D.ADVC=null;D.PSC=null;S.placing=null;return D.advPlan().groups.map(g=>({id:g.id,n:g.n,kind:g.kind}))}"""
GDS="()=>{const D=__DH,g=D.gdCur();return{mode:D.mode,on:!!D.GD,cur:g&&g.id,i:D.GD?D.GD.i:-1,it:D.GD?D.GD.it.map(x=>[x.id,x.d,x.n]):[],foc:document.activeElement&&document.activeElement.dataset?document.activeElement.dataset.buy||null:null,bar:document.getElementById('gdBar').classList.contains('hidden')?'':document.getElementById('gdBar').innerText,pl:D.S.placing&&D.S.placing.type,ore:Object.assign({},D.S.ore),toast:document.getElementById('toast').textContent}}"
SPOTS="()=>{const D=__DH;if(!D.S.placing)return null;const r=D.psGet(),cx=Math.floor((D.core.x+D.core.w/2)/20),cy=Math.floor((D.core.y+D.core.h/2)/20);return{type:D.S.placing.type,role:r.role,why:r.why,sp:r.spots.map(s=>[s.tx,s.ty,D.validTurretCell(s.tx,s.ty),Math.round(Math.hypot(s.tx-cx,s.ty-cy)*10)/10]),tip:document.getElementById('psTip').classList.contains('hidden')?'':document.getElementById('psTip').innerText}}"
MOCK="""(n)=>{window.__gps=Array.from({length:n},(_,k)=>({id:'Mock Pad '+k,index:k,connected:true,axes:[0,0,0,0],buttons:Array.from({length:17},()=>({pressed:false,value:0}))}));navigator.getGamepads=()=>window.__gps}"""
FITS="""(sel)=>{const W=innerWidth,H=innerHeight,bad=[];for(const root of document.querySelectorAll(sel))for(const e of [root,...root.querySelectorAll('*')]){if(e!==root&&![...e.childNodes].some(x=>x.nodeType===3&&x.textContent.trim()))continue;
  const cs=getComputedStyle(e);if(cs.display==='none'||cs.visibility==='hidden')continue;const r=e.getBoundingClientRect();if(!r.width||!r.height)continue;
  if(r.left<-1||r.right>W+1||r.top<-1||r.bottom>H+1)bad.push('outside: '+e.id+'.'+e.className+' '+e.textContent.trim().slice(0,30));
  else if(e.clientWidth>0&&e.scrollWidth>e.clientWidth+1&&getComputedStyle(e).overflowX!=='auto')bad.push('cut: '+e.id+'.'+e.className+' '+e.textContent.trim().slice(0,30))}return bad}"""
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        fails=[];errs=[]
        def check(name,ok,detail=''):
            print(('ok   ' if ok else 'FAIL ')+name+(f' -> {detail}' if detail!='' else ''))
            if not ok: fails.append(name)
        async def page(w,h,lang='en'):
            pg=await b.new_page(viewport={'width':w,'height':h})
            pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
            pg.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
            await pg.goto(GAME);await pg.evaluate("(l)=>{localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_set',JSON.stringify({lang:l}))}",lang);await pg.reload();await pg.wait_for_function("()=>!!window.__DH")
            return pg
        async def place(pg):  # jump to the best spot with the swap key and place there; returns the spot
            await pg.keyboard.press('q');await pg.wait_for_timeout(60)
            c=await pg.evaluate("()=>__DH.plCell()");await pg.evaluate("()=>__DH.tryPlace()");await pg.wait_for_timeout(120);return c
        pg=await page(1280,800);ev=pg.evaluate
        await ev(START,['challenge'])
        # ================= the briefing: button and chips =================
        C4=dict(day=4,t=[['bolt',2,1]],ore={'c':200,'i':40,'x':10})
        plan=await ev(SETUP,C4);await ev("()=>__DH.openBrief()");await pg.wait_for_timeout(250)
        br=await ev("()=>({vis:document.getElementById('brGuide').offsetParent!==null,txt:document.getElementById('brGuide').textContent,want:__DH.T('gd_btn'),n:document.querySelectorAll('#brSL .sl').length,chips:[...document.querySelectorAll('#brSL .sl .slgo')].map(x=>x.textContent),pad:__DH.padItems().map(x=>x.id||x.dataset.sl)})")
        check('briefing: a "Follow the list" button above the list, reachable on a pad',br['vis'] and br['txt']==br['want'] and 'brGuide' in br['pad'],br)
        check('briefing: every list line has a visible "Buy →" chip (upgrade lines "Show →")',br['n']==len(plan)>=2 and len(br['chips'])==br['n'] and all(c in ['Buy →','Show →'] for c in br['chips']),br['chips'])
        df=await ev("()=>({g:document.getElementById('brGuide').classList.contains('primary'),p:document.getElementById('brPrep').classList.contains('primary')})")
        check('briefing: "Prepare first" stays the default button (the guide button is not .primary)',df=={'g':False,'p':True},df)
        ore0=await ev("()=>Object.assign({},__DH.S.ore)")
        await pg.click('#brGuide');await pg.wait_for_timeout(350);g=await ev(GDS)
        nm=await ev("(id)=>{const D=__DH,k=id.split(':')[1];return id[0]==='t'?D.tName(k):id[0]==='w'?D.wName(k):D.NM('n_u_'+k,D.UPS.find(u=>u.id===k).name)}",plan[0]['id'])
        check('"Follow the list": the Shop opens focused on the first item with a step banner "Shopping list 1/N"',g['mode']=='shop' and g['cur']==plan[0]['id'] and g['foc']==plan[0]['id'] and f'1/{len(plan)}' in g['bar'] and nm in g['bar'],g)
        check('starting the guide spends no ore',g['ore']==ore0,[g['ore'],ore0])
        hl=await ev("(id)=>document.querySelector('#shop [data-buy=\"'+id+'\"]').closest('.card').classList.contains('slfoc')",plan[0]['id'])
        check('the current item\'s card is highlighted',hl)
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(200);g=await ev(GDS)
        check('Esc in the Shop ends the guide (no banner, back to the game)',not g['on'] and g['mode']=='play' and g['toast']==await ev("()=>__DH.T('gd_end')"),g)
        # ================= a multi-count turret line, started from its line =================
        multi=next((x for x in plan if x['kind']=='t' and x['n']>1),None)
        if not multi: check('day 4 plan has a turret line ×2 or more',False,plan)
        else:
            await ev("()=>__DH.openBrief()");await pg.wait_for_timeout(200)
            await pg.click(f'#brSL [data-sl="{multi["id"]}"]');await pg.wait_for_timeout(500);g=await ev(GDS)
            check(f'clicking a line ({multi["id"]} ×{multi["n"]}) starts the guide from that line',g['mode']=='shop' and g['cur']==multi['id'] and g['foc']==multi['id'] and f'(1/{multi["n"]})' in g['bar'],g)
            oreA=g['ore']
            await pg.click(f'#shop [data-buy="{multi["id"]}"]');await pg.wait_for_timeout(200);g=await ev(GDS);sp=await ev(SPOTS)
            check('buying the list turret goes to placing with suggested spots (valid cells, up to 3, at least 3 tiles apart)',g['mode']=='play' and g['pl']==multi['id'][2:] and sp and 1<=len(sp['sp'])<=3 and all(s[2] for s in sp['sp']) and all(max(abs(a[0]-c[0]),abs(a[1]-c[1]))>=3 for i,a in enumerate(sp['sp']) for c in sp['sp'][i+1:]),[g,sp])
            check('the placement card says where and why, with the guide step and the keys',sp['tip'] and sp['why'] in sp['tip'] and '1/' in sp['tip'] and await ev("()=>__DH.KL('swap')") in sp['tip'],sp['tip'])
            spent=g['ore']
            c=await place(pg);g=await ev(GDS)
            check('placing on the first spot: the turret stands there and the Shop opens again on the same line (2/N)',c==sp['sp'][0][:2] and await ev("(c)=>__DH.turrets.some(t=>t.tx===c[0]&&t.ty===c[1])",c) and g['mode']=='shop' and g['cur']==multi['id'] and f'(2/{multi["n"]})' in g['bar'] and g['foc']==multi['id'],[c,g])
            check('placing and reopening the Shop spend no ore (only the Buy click did)',g['ore']==spent and any(spent[k]<oreA[k] for k in 'cix'),[oreA,spent,g['ore']])
            # right after the guide reopened the Shop, a second click / Enter meant for the world buys nothing
            o0=g['ore'];await ev("(id)=>document.querySelector('#shop [data-buy=\"'+id+'\"]').click()",multi['id']);await pg.keyboard.press('Enter');await pg.wait_for_timeout(60);g=await ev(GDS)
            check('a click or Enter on the Shop that the guide just opened (< 0.45 s) buys nothing',g['ore']==o0 and not g['pl'] and g['mode']=='shop',[o0,g])
            await pg.wait_for_timeout(500)
            # a real mouse click on the second spot
            await pg.click(f'#shop [data-buy="{multi["id"]}"]');await pg.wait_for_timeout(200);sp=await ev(SPOTS)
            s=sp['sp'][0];xy=await ev("(s)=>{const D=__DH,z=innerWidth/D.VW;return[(s[0]*20+10-D.cam.x)*z,(s[1]*20+10-D.cam.y)*z]}",s)
            await pg.mouse.move(xy[0],xy[1]);await pg.wait_for_timeout(60);await pg.mouse.down();await pg.mouse.up();await pg.wait_for_timeout(200);g=await ev(GDS)
            check('a mouse click on a glowing spot places the turret there and the guide continues (3/N or next item)',await ev("(c)=>__DH.turrets.some(t=>t.tx===c[0]&&t.ty===c[1])",s[:2]) and g['mode']=='shop' and g['on'],[s,g])
            # cancelling the placement (right click) ends the guide and refunds
            await pg.wait_for_timeout(500);o1=g['ore'];cur=g['cur'];await pg.click(f'#shop [data-buy="{cur}"]');await pg.wait_for_timeout(150)
            await pg.mouse.click(400,300,button='right');await pg.wait_for_timeout(150);g=await ev(GDS)
            check('right click while placing cancels it: ore refunded, the guide ends',not g['on'] and not g['pl'] and g['ore']==o1 and g['mode']=='play',[o1,g])
        # the Shop's close button and Stop
        await ev(SETUP,C4);await ev("()=>__DH.openBrief()");await pg.click('#brGuide');await pg.wait_for_timeout(250);await pg.click('#shopClose');await pg.wait_for_timeout(150);g=await ev(GDS)
        check("the Shop's close button ends the guide",not g['on'] and g['mode']=='play',g)
        await ev("()=>__DH.openBrief()");await pg.click('#brGuide');await pg.wait_for_timeout(250);await pg.click('#gdStop');await pg.wait_for_timeout(150);g=await ev(GDS)
        check('Stop in the banner ends the guide and keeps the Shop open',not g['on'] and g['mode']=='shop' and g['bar']=='',g)
        await pg.keyboard.press('Escape')
        # pad: B in the Shop ends it too; the placement cancel (LT) as well
        # night start and leaving the game end it
        await ev("()=>__DH.openBrief()");await pg.click('#brGuide');await pg.wait_for_timeout(200);await ev("()=>{__DH.closeShop(true);__DH.startNight(true)}");g=await ev(GDS)
        check('night start ends the guide',not g['on'],g)
        await ev(START,['challenge']);await ev(SETUP,C4);await ev("()=>__DH.openBrief()");await pg.click('#brGuide');await pg.wait_for_timeout(200);await ev("()=>__DH.closeShop(true)")
        await ev("()=>__DH.leaveRun()");await pg.wait_for_timeout(200);g=await ev(GDS)
        check('leaving the game ends the guide',not g['on'] and g['mode']=='menu',g)
        await ev(START,['challenge']);gs=await ev("()=>!!__DH.GD")
        check('a new game starts without a guide (never saved)',not gs and 'GD' not in await ev("()=>JSON.stringify(Object.keys(__DH.S))"))
        # ================= weapon / Shop upgrade lines move on at once =================
        found=None
        for cfg in [dict(day=4,t=[['bolt',4,1]],core=.4,ore={'c':200,'i':60,'x':20}),dict(day=3,t=[['mortar',4,3]],ore={'c':60,'i':20,'x':10}),dict(day=6,t=[['bolt',6,2],['mortar',2,2]],w=1,ore={'c':400,'i':100,'x':40})]:
            pl=await ev(SETUP,cfg);u=next((x for x in pl if x['kind'] in ('u','w')),None)
            if u: found=(cfg,pl,u);break
        if not found: check('a plan with a weapon or Shop upgrade line',False)
        else:
            cfg,pl,u=found;await ev("()=>__DH.openBrief()");await pg.wait_for_timeout(150);await pg.click(f'#brSL [data-sl="{u["id"]}"]');await pg.wait_for_timeout(500);g0=await ev(GDS)
            await pg.click(f'#shop [data-buy="{u["id"]}"]');await pg.wait_for_timeout(250);g=await ev(GDS)
            done=[x for x in g['it'] if x[0]==u['id']]
            check(f'a Shop item line ({u["id"]}): buying it moves on at once, the Shop stays open and focuses the next item',g0['cur']==u['id'] and g['mode']=='shop' and (u['n']>1 or (done and done[0][1]==1 and g['cur']!=u['id'])) and (not g['on'] or g['foc']==g['cur']),[g0['cur'],g])
            await pg.keyboard.press('Escape')
        # ================= turret upgrades in the world =================
        await ev(SETUP,dict(day=8,t=[['bolt',6,1]],w=6,ore={'c':200,'i':60,'x':20}));pl=await ev("()=>{const S=__DH.S;for(const k in __DH.TDEF)S.owned[k]=30;__DH.PSC=null;return __DH.advPlan().groups.map(g=>({id:g.id,n:g.n}))}")
        up=next((x for x in pl if x['id'].startswith('up:')),None)
        if not up: check('night 8 with 6 Lv 1 Bolt Turrets: an upgrade line',False,pl)
        else:
            await ev("()=>__DH.openBrief()");await pg.wait_for_timeout(150);await pg.click(f'#brSL [data-sl="{up["id"]}"]');await pg.wait_for_timeout(250);g=await ev(GDS)
            tip=await ev("()=>document.getElementById('psTip').innerText");k=up['id'][3:]
            check('an upgrade line: back to the game, toast with {K_up}, a card "Upgrade Bolt Turret: 0/N" with the keys',g['mode']=='play' and g['cur']==up['id'] and await ev("()=>__DH.KL('up')") in g['toast'] and f'0/{up["n"]}' in tip and await ev("()=>__DH.KL('shop')") in tip,[g,tip])
            o=g['ore'];await ev("(k)=>{const D=__DH;const t=D.turrets.find(t=>t.type===k&&t.lvl<3);D.upgradeTurret(t)}",k);await pg.wait_for_timeout(100)
            tip=await ev("()=>document.getElementById('psTip').innerText");g=await ev(GDS)
            check('upgrading one counts (1/N)',(f'1/{up["n"]}' in tip) if up['n']>1 else g['cur']!=up['id'],[tip,g['cur']])
            await pg.keyboard.press('b');await pg.wait_for_timeout(250);g=await ev(GDS)
            check('{K_shop} during an upgrade line goes on to the next item (or ends the list)',g['cur']!=up['id'] and (g['mode']=='shop' or not g['on']),g)
            if g['mode']=='shop': await pg.keyboard.press('Escape')
        # ================= the whole list, then "done" =================
        await ev(SETUP,dict(day=6,t=[['bolt',2,1]],ore={'c':40,'i':8,'x':0}));await ev("()=>__DH.openBrief()");await pg.wait_for_timeout(150)
        await pg.click('#brGuide');await pg.wait_for_timeout(250);n=0;clicks=0;spent_ok=True
        while n<30:
            g=await ev(GDS);n+=1
            if not g['on']: break
            if g['mode']=='shop':
                await pg.wait_for_timeout(500);o=g['ore'];await pg.click(f'#shop [data-buy="{g["cur"]}"]');clicks+=1;await pg.wait_for_timeout(150);g2=await ev(GDS)
                if g2['pl']: o2=g2['ore'];await place(pg);spent_ok=spent_ok and (await ev(GDS))['ore']==o2
            elif g['cur'] and g['cur'].startswith('up:'): await ev("(k)=>{const D=__DH;const t=D.turrets.find(t=>t.type===k&&t.lvl<3);if(t)D.upgradeTurret(t)}",g['cur'][3:])
            else: break
        g=await ev(GDS);dn=await ev("()=>__DH.T('gd_done')")
        check('following the whole list ends with "Shopping list done! Press N…"; ore only changed on Buy clicks',not g['on'] and g['toast']==dn and spent_ok and clicks>=1 and all(v>=0 for v in g['ore'].values()),[g,clicks,spent_ok])
        # ore runs out for the next item
        pl=await ev(SETUP,C4);await ev("()=>__DH.openBrief()");await pg.click(f'#brSL [data-sl="{multi["id"]}"]');await pg.wait_for_timeout(500)
        await pg.click(f'#shop [data-buy="{multi["id"]}"]');await pg.wait_for_timeout(150);await ev("()=>{const o=__DH.S.ore;o.c=0;o.i=0;o.x=0}");await place(pg);g=await ev(GDS)
        check('ore runs out for the next item: the guide ends with what to mine',not g['on'] and g['mode']=='play' and ('mine' in g['toast'] and 'more' in g['toast']),g)
        # ================= suggestions: roles and where =================
        await ev(SETUP,dict(day=3,t=[['mortar',4,3]],ore={'c':200,'i':60,'x':20}));await ev("()=>__DH.buy('t:bolt')");sp=await ev(SPOTS)
        check('flyer night (Shades), Bolt Turret: anti-air role, best spot next to the Core (≤ 8 tiles)',sp['role']=='air' and sp['sp'] and sp['sp'][0][3]<=8 and sp['why']==await ev("()=>__DH.T('ps_air')"),sp)
        await ev("()=>__DH.cancelPlace()")
        await ev(SETUP,dict(day=1,t=[],ore={'c':200,'i':60,'x':20}));await ev("()=>__DH.buy('t:bolt')");sp=await ev(SPOTS)
        check('ground night 1, Bolt Turret: "on the monsters\' path next to the Core", spots within the reach of the Core area',sp['role']=='dps' and sp['sp'] and all(s[3]<=27 for s in sp['sp']),sp)
        await ev("()=>__DH.cancelPlace()")
        await ev(SETUP,dict(day=4,t=[['bolt',4,1]],ore={'c':200,'i':60,'x':20}));await ev("()=>__DH.buy('t:frost')");sp=await ev(SPOTS)
        cov=await ev("(s)=>{const D=__DH;return D.turrets.filter(t=>Math.hypot(t.tx-s[0],t.ty-s[1])<=D.tStat(t).range).length}",sp['sp'][0]) if sp['sp'] else 0
        check('Frost Pylon: where the paths meet, inside the reach of other turrets',sp['role']=='frost' and cov>=1,[sp,cov])
        await ev("()=>__DH.cancelPlace()")
        await ev("()=>__DH.buy('t:mortar')");sp=await ev(SPOTS);check('Rift Mortar: behind the other turrets',sp['role']=='far' and sp['sp'],sp);await ev("()=>__DH.cancelPlace()")
        await ev(SETUP,dict(day=2,t=[['bolt',2,1]],ore={'c':200,'i':60,'x':20}));await ev("()=>__DH.buy('t:spike')");sp=await ev(SPOTS)
        check('Spike Trap on a Burrower night, no tunnel dug: on the ground the monsters walk over, spots on the floor',sp['role']=='trap' and sp['sp'] and all(s[2] for s in sp['sp']),sp)
        await ev("()=>__DH.cancelPlace()")
        # a dug tunnel next to the Core (shaft from the surface, then sideways): the trap goes into the tunnel, the reason names the Burrowers
        await ev("""()=>{const D=__DH,cx=Math.floor((D.core.x+D.core.w/2)/20),x0=cx+5,top=D.surf[x0],y=top+5;
          for(let yy=top-1;yy<=y;yy++){D.tiles[yy*D.W+x0]=0;D.markDirty(x0,yy)}for(let x=x0;x<=x0+10;x++)for(const yy of [y-1,y]){D.tiles[yy*D.W+x]=0;D.markDirty(x,yy)}D.PSC=null}""")
        await ev("()=>__DH.buy('t:spike')");sp=await ev(SPOTS);und=await ev("(s)=>s&&s[1]>__DH.surf[s[0]]+1",sp['sp'][0] if sp['sp'] else None)
        check('Spike Trap on a Burrower night with a tunnel: best spot in the tunnel, the reason names the Burrowers',sp['role']=='trapb' and und and 'Burrower' in sp['why'],sp)
        await ev("()=>__DH.cancelPlace()")
        # side balance: all turrets on the left -> best Bolt spot on the right
        await ev(SETUP,dict(day=1,t=[['bolt',4,1]],one=1,ore={'c':200,'i':60,'x':20}));await ev("()=>__DH.buy('t:bolt')");sp=await ev(SPOTS)
        side=await ev("(s)=>s[0]>Math.floor((__DH.core.x+__DH.core.w/2)/20)",sp['sp'][0]) if sp['sp'] else False
        check('all turrets on the left: the best spot is on the right side',side,sp);await ev("()=>__DH.cancelPlace()")
        ms=await ev("()=>{const D=__DH;D.buy('t:bolt');D.psGet();let t=performance.now();for(let i=0;i<10;i++)D.psCalc('bolt');const r=(performance.now()-t)/10;D.cancelPlace();return r}")
        check('the spots are quick to compute (< 5 ms)',ms<5,round(ms,2))
        # ================= review fixes =================
        # a turret still waiting to be placed when the Shop opens again (N -> briefing -> list line) goes back: no ore lost
        await ev(SETUP,C4);o0=await ev("()=>Object.assign({},__DH.S.ore)");await ev("()=>__DH.buy('t:mortar')");await pg.keyboard.press('n');await pg.wait_for_timeout(200)
        m=await ev("()=>({mode:__DH.mode,pl:__DH.S.placing&&__DH.S.placing.type})")
        lid=await ev("()=>{const p=__DH.slPlan();return p&&p.groups.length?p.groups[0].id:null}")
        await pg.click(f'#brSL [data-sl="{lid}"]' if lid else '#brShop');await pg.wait_for_timeout(500);g=await ev(GDS)
        check('placing, then N opens the briefing, then a list line: the waiting turret goes back (ore and count restored)',m['mode']=='brief' and m['pl']=='mortar' and not g['pl'] and g['ore']==o0 and await ev("()=>__DH.S.owned.mortar")==await ev("()=>__DH.turrets.filter(t=>t.type==='mortar').length"),[m,g,o0])
        await ev("()=>__DH.buy('t:bolt')");await ev("()=>__DH.buy('t:mortar')");g=await ev(GDS)
        own=await ev("()=>({b:__DH.S.owned.bolt,m:__DH.S.owned.mortar,tb:__DH.turrets.filter(t=>t.type==='bolt').length,tm:__DH.turrets.filter(t=>t.type==='mortar').length})")
        check('buying a turret while another waits to be placed returns the first one (owned = standing + the one placing)',g['pl']=='mortar' and own['b']==own['tb'] and own['m']==own['tm']+1,own)
        await ev("()=>__DH.cancelPlace()");g=await ev(GDS);check('...and cancelling then gives back exactly what was there',g['ore']==o0,[g['ore'],o0])
        # placing card replaces the old "click an empty spot" toast
        await ev("()=>{document.getElementById('toast').textContent=''}");await ev("()=>__DH.buy('t:bolt')");await pg.wait_for_timeout(100)
        tt=await ev("()=>document.getElementById('toast').textContent");check('with suggestions on, the old "click an empty spot" toast is not shown next to the card',tt!=await ev("()=>__DH.T('t_place')"),tt)
        await ev("()=>__DH.cancelPlace()")
        # a turret-upgrade line whose turrets are all sold moves on by itself
        await ev(SETUP,dict(day=8,t=[['bolt',6,1]],w=6,ore={'c':200,'i':60,'x':20}));await ev("()=>{const S=__DH.S;for(const k in __DH.TDEF)S.owned[k]=30}")
        upl=await ev("()=>{const p=__DH.advPlan();const g=p.groups.find(g=>g.kind==='up');return g?g.id:null}")
        if upl:
            await ev("(id)=>__DH.gdStart(id)",upl);await pg.wait_for_timeout(150);a=await ev(GDS)
            await ev("(k)=>{const D=__DH;for(const t of D.turrets.filter(t=>t.type===k))D.turrets.splice(D.turrets.indexOf(t),1)}",upl[3:]);await pg.wait_for_timeout(300);g=await ev(GDS)
            check('an upgrade line whose turrets are gone moves on to the next item (or ends)',a['cur']==upl and g['cur']!=upl,[a['cur'],g])
            if g['mode']=='shop': await pg.keyboard.press('Escape')
            await ev("()=>__DH.gdEnd()")
        else: check('night 8 plan with an upgrade line',False)
        # the upgrade key works on the marked turret even when the mouse is not on it (ALFA: "Upgrade: E" did nothing)
        await ev(SETUP,dict(day=8,t=[['bolt',6,1]],w=6,ore={'c':200,'i':60,'x':20}));await ev("()=>{const S=__DH.S;for(const k in __DH.TDEF)S.owned[k]=30}")
        upl=await ev("()=>{const p=__DH.advPlan();const g=p.groups.find(g=>g.kind==='up');return g?g.id:null}")
        if upl:
            await ev("(id)=>__DH.gdStart(id)",upl);await pg.wait_for_timeout(150)
            if (await ev(GDS))['mode']=='shop': await pg.keyboard.press('Escape');await pg.wait_for_timeout(100)
            await pg.mouse.move(4,4);await pg.wait_for_timeout(100)
            r=await ev("""(k)=>{const D=__DH,lv=()=>D.turrets.filter(t=>t.type===k).reduce((a,t)=>a+t.lvl,0);const h=D.S.hover,tg=D.gdUpTarget(),a=lv(),c=D.S.ore.c;D.onPress(D.KB.up);return{h:!!h,tg:!!tg,a,b:lv(),paid:c>D.S.ore.c}}""",upl[3:])
            check('guide upgrade line: the upgrade key upgrades the marked turret with the mouse elsewhere',not r['h'] and r['tg'] and r['b']==r['a']+1 and r['paid'],r)
            await ev("()=>__DH.gdEnd()")
        else: check('night 8 plan with an upgrade line (upgrade key)',False)
        # reason texts: no "your other turrets" without turrets
        await ev(SETUP,dict(day=2,t=[],ore={'c':200,'i':60,'x':20}))
        for t in ['frost','mortar']:
            await ev("(t)=>__DH.buy('t:'+t)",t);sp=await ev(SPOTS);check(f'{t} with no turrets yet: the plain path reason',sp['why']==await ev("()=>__DH.T('ps_dps')"),sp['why']);await ev("()=>__DH.cancelPlace()")
        # Mortar: not right beside the Core (its 2-tile blind zone would cover the Core's sides)
        await ev(SETUP,dict(day=6,t=[['bolt',6,1]],ore={'c':200,'i':60,'x':20}));await ev("()=>__DH.buy('t:mortar')");sp=await ev(SPOTS)
        cc=await ev("()=>Math.floor((__DH.core.x+__DH.core.w/2)/20)")
        check('Rift Mortar: best spot at least 4 tiles from the Core column',sp['sp'] and abs(sp['sp'][0][0]-cc)>=4,[sp['sp'],cc]);await ev("()=>__DH.cancelPlace()")
        # deep tunnel (15 tiles down, 50 wide, shafts from the surface): traps go into it on a Burrower night
        await ev(START,['challenge']);await ev(SETUP,dict(day=2,t=[['bolt',2,1]],ore={'c':200,'i':60,'x':20}))
        await ev("""()=>{const D=__DH,W=D.W,cc=Math.floor((D.core.x+D.core.w/2)/20),cr=Math.floor((D.core.y+D.core.h/2)/20),z=(x,y)=>{D.tiles[y*W+x]=0;D.markDirty(x,y)};
          for(let y=cr+1;y<=cr+16;y++){z(cc+10,y);z(cc+11,y);z(cc-20,y);z(cc-21,y)}for(let x=cc-25;x<=cc+25;x++){z(x,cr+15);z(x,cr+16)}D.buildFF();D.PSC=null}""")
        await ev("()=>__DH.buy('t:spike')");sp=await ev(SPOTS);und=await ev("(s)=>s&&s[1]>__DH.surf[s[0]]+10",sp['sp'][0] if sp['sp'] else None)
        check('Spike Trap, Burrower night, tunnel 15 tiles deep: best spot in the deep tunnel',sp['role']=='trapb' and und,sp);await ev("()=>__DH.cancelPlace()")
        # the spots never rebuild the flow field by day; the whole psGet stays quick; the field is refreshed over frames while placing
        await ev(START,['challenge']);await ev(SETUP,dict(day=1,t=[['bolt',2,1]],ore={'c':900,'i':200,'x':60}))
        r=await ev("""async()=>{const D=__DH;D.buildFF();const cc=Math.floor(D.core.x/20),x=cc+12;for(let y=D.surf[x];y<D.surf[x]+4;y++){D.tiles[y*D.W+x]=0;D.markDirty(x,y)}const v0=D.FFV;
          D.buy('t:bolt');const ts=[];for(let i=0;i<8;i++){D.PSC=null;const t=performance.now();D.psGet();ts.push(performance.now()-t)}ts.sort((a,b)=>a-b);const sync=D.FFV===v0;
          await new Promise(r=>setTimeout(r,2500));const v1=D.FFV;D.cancelPlace();return{med:ts[4],sync,dirtyBefore:true,async:v1>v0}}""")
        check('suggested spots: no flow-field rebuild in psGet (stale field read), whole psGet median < 5 ms, field refreshed over frames while placing',r['sync'] and r['med']<5 and r['async'],r)
        # the off-screen star arrow stays clear of the day panel and of the placement card
        for (w,h) in [(1280,800),(844,390)]:
            await pg.set_viewport_size({'width':w,'height':h});await pg.wait_for_timeout(200)
            for dy in [30,-28]:
                await ev(SETUP,dict(day=1,t=[],ore={'c':900,'i':200,'x':60}))
                await ev("""(dy)=>{const D=__DH,cc=Math.floor(D.core.x/20),x=cc+2,y=D.surf[x]+dy;if(dy>0)for(let yy=y-2;yy<=y;yy++)for(let xx=x-3;xx<=x+3;xx++){D.tiles[yy*D.W+xx]=0;D.markDirty(xx,yy)}
                  D.P.x=x*20;D.P.y=(y-1)*20;D.P.vx=0;D.P.vy=0;if(dy<0)D.P.fly=1;D.buy('t:bolt')}""",dy)
                await pg.wait_for_timeout(1500 if dy>0 else 400)
                a=await ev("""()=>{const D=__DH,A=D.GDA;if(!A)return null;const z=innerWidth/D.VW,x=A.x*z,y=A.y*z,hit=id=>{const e=document.getElementById(id);if(!e||e.classList.contains('hidden'))return false;const r=e.getBoundingClientRect();return x+12*z>r.left&&x-12*z<r.right&&y+12*z>r.top&&y-12*z<r.bottom};return{x,y,phase:hit('phase'),tip:hit('psTip')}}""")
                check(f'{w}x{h}, spot {"above" if dy>0 else "below"} the screen: the star arrow is drawn and not under the day panel or the card',a and not a['phase'] and not a['tip'],a)
                await ev("()=>__DH.cancelPlace()")
        await pg.set_viewport_size({'width':1280,'height':800});await ev(START,['challenge']);await ev(SETUP,C4)
        # off: tutorial, briefing Off, Peaceful
        await ev("()=>{__DH.S.tut=4}");await ev("()=>__DH.buy('t:bolt')");await pg.wait_for_timeout(100);o=await ev("()=>({on:__DH.psOn(),tip:!document.getElementById('psTip').classList.contains('hidden')})")
        await ev("()=>{__DH.cancelPlace();__DH.S.tut=-1;__DH.SET.brief='off'}");await ev("()=>__DH.buy('t:bolt')");await pg.wait_for_timeout(100);o2=await ev("()=>({on:__DH.psOn(),tip:!document.getElementById('psTip').classList.contains('hidden')})")
        await pg.keyboard.press('q');await pg.wait_for_timeout(60);sn=await ev("()=>__DH.PSN")
        await ev("()=>{__DH.cancelPlace();__DH.SET.brief='on'}")
        check('no suggestions in the tutorial or with the briefing Off (and the swap key does not jump)',not o['on'] and not o['tip'] and not o2['on'] and not o2['tip'] and not sn,[o,o2,sn])
        await pg.screenshot(path=str(OUT/'guide_place.png'))
        await pg.close()
        # ================= gamepad =================
        pg=await page(1280,800);ev=pg.evaluate
        async def btn(i,on,v=None): await ev(f"()=>{{const g=__gps[0];g.buttons[{i}].pressed={str(on).lower()};g.buttons[{i}].value={1 if on else 0}}}")
        async def tap(i):
            await btn(i,True);await pg.wait_for_timeout(90);await btn(i,False);await pg.wait_for_timeout(120)
        await ev(MOCK,1);await ev(START,['challenge']);await ev(SETUP,dict(day=4,t=[['bolt',2,1]],ore={'c':200,'i':60,'x':20}));await ev("()=>__DH.buy('t:bolt')");await pg.wait_for_timeout(150)
        sp=await ev(SPOTS);await tap(2);c1=await ev("()=>__DH.plCell()");await tap(2);c2=await ev("()=>__DH.plCell()")
        check('pad: X (the swap button) jumps the cursor to the best spot, again to the next one',sp['sp'] and c1==sp['sp'][0][:2] and (len(sp['sp'])<2 or c2==sp['sp'][1][:2]),[sp['sp'],c1,c2])
        await tap(7);pl=await ev("(c)=>({pl:!!__DH.S.placing,t:__DH.turrets.some(t=>t.tx===c[0]&&t.ty===c[1])})",c2)
        check('pad: RT places the turret on that spot',not pl['pl'] and pl['t'],pl)
        await ev("()=>__DH.openBrief()");await pg.wait_for_timeout(150);await ev("()=>__DH.padItems().find(x=>x.id==='brGuide').focus()");await tap(0)
        try: await pg.wait_for_function("()=>{const D=__DH,b=document.activeElement;return D.GD&&D.mode==='shop'&&b&&b.dataset&&b.dataset.buy}",timeout=3000)
        except Exception: pass
        g=await ev(GDS)
        check('pad: A on "Follow the list" starts the guide with the item focused (A buys it)',g['on'] and g['mode']=='shop' and g['foc']==g['cur'],g);await pg.wait_for_function("()=>performance.now()>__DH.GDLK+50")
        if g['cur'] and g['cur'].startswith('t:'):
            await tap(0);await pg.wait_for_function("()=>!!__DH.S.placing",timeout=5000);await tap(6);await pg.wait_for_timeout(150);g=await ev(GDS)
            check('pad: LT while placing cancels it and ends the guide',not g['on'] and not g['pl'],g)
        else:
            await tap(1);g=await ev(GDS);check('pad: B in the Shop ends the guide',not g['on'],g)
        await pg.close()
        # ================= touch =================
        ctx=await b.new_context(viewport={'width':844,'height':390},has_touch=True,is_mobile=True,device_scale_factor=2);pg=await ctx.new_page();ev=pg.evaluate
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        await pg.goto(GAME);await ev("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1')}");await pg.reload();await pg.wait_for_function("()=>!!window.__DH")
        await ev("()=>window.dispatchEvent(new TouchEvent('touchstart'))");await ev(START,['challenge']);await ev(SETUP,dict(day=4,t=[['bolt',2,1]],ore={'c':200,'i':60,'x':20}));await pg.wait_for_timeout(200)
        await ev("()=>__DH.buy('t:bolt')");await pg.wait_for_timeout(250);sp=await ev(SPOTS)
        vis=await ev("()=>document.getElementById('tbSwap').offsetParent!==null")
        await pg.tap('#tbSwap');await pg.wait_for_timeout(100);c=await ev("()=>__DH.plCell()")
        check('touch: the swap button shows while placing and jumps the cursor to the best spot',vis and sp['sp'] and c==sp['sp'][0][:2],[vis,c,sp['sp']])
        s=sp['sp'][0];xy=await ev("(s)=>{const D=__DH,z=innerWidth/D.VW;return[(s[0]*20+10-D.cam.x)*z,(s[1]*20-12-D.cam.y)*z]}",s)  # one tile above the spot (a floating cell)
        await pg.touchscreen.tap(xy[0],xy[1]);await pg.wait_for_timeout(200);r=await ev("(s)=>({pl:!!__DH.S.placing,t:__DH.turrets.some(t=>t.tx===s[0]&&t.ty===s[1])})",s)
        check('touch: a tap just next to a glowing spot places on the spot',not r['pl'] and r['t'],r)
        await ctx.close()
        # ================= languages and sizes =================
        langs=['en','id','es','zh','pt','ru','de','ja']
        for (w,h) in [(844,390),(1280,800)]:
            for lg in langs:
                pg=await page(w,h,lg);ev=pg.evaluate
                await ev(START,['challenge']);pl=await ev(SETUP,dict(day=21,t=[['bolt',8,2],['mortar',4,2],['tesla',3,1],['frost',2,1],['flame',2,1]],w=4,ore={'c':431,'i':47,'x':64}))
                await ev("()=>__DH.openBrief()");await pg.wait_for_timeout(400)
                bb=await ev(FITS,'#brSLW');raw=await ev("()=>{const t=document.getElementById('brSLW').innerText;return (t.match(/\\b(?:gd|ps|sl)_[a-z0-9_]+\\b/g)||[]).concat(t.includes('{')?['{']:[])}")
                tid=next((x['id'] for x in pl if x['kind']=='t'),pl[0]['id'])
                await ev("(id)=>__DH.slGo(id)",tid);await pg.wait_for_timeout(550)
                sb=await ev(FITS,'#gdBar');sr=await ev("()=>{const b=document.getElementById('gdBar'),s=document.querySelector('#shop .sheet');return !b.classList.contains('hidden')&&s.scrollWidth<=s.clientWidth+1}")
                await ev("(id)=>__DH.buy(id)",tid);await pg.wait_for_timeout(300)
                pt=await ev(FITS,'#psTip');pv=await ev("()=>!document.getElementById('psTip').classList.contains('hidden')")
                tt=[]
                for key in ['gd_done','gd_end','sl_uphow']:
                    await ev("(k)=>{const D=__DH;const el=document.getElementById('toast');el.textContent=D.F(k,{t:D.tName('frost')});el.classList.add('show')}",key);await pg.wait_for_timeout(50)
                    tt+=await ev(FITS,'#toast')
                await ev("()=>document.getElementById('toast').classList.remove('show')")
                raw2=await ev("()=>{const t=document.getElementById('psTip').innerText+document.getElementById('gdBar').innerText;return (t.match(/\\b(?:gd|ps|sl)_[a-z0-9_]+\\b/g)||[]).concat(t.includes('{')?['{']:[])}")
                check(f'{lg} at {w}x{h}: list button and chips, Shop banner, placement card and guide toasts fit, no raw keys',not bb and not raw and not sb and sr and pv and not pt and not tt and not raw2,[bb[:3],raw,sb[:3],sr,pv,pt[:3],tt[:3],raw2])
                if lg in ['de','ru','ja']: await pg.screenshot(path=str(OUT/f'guide_{lg}_{w}.png'))
                await pg.close()
        await b.close()
        for e in errs: print(e)
        if errs: fails.append('errors')
        print('FAILURES:',fails) if fails else print('NO ERRORS')
        sys.exit(1 if fails else 0)
asyncio.run(main())
