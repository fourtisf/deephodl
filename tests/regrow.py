import os,sys,pathlib
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# v1.7 ore regrowth: when the ore left drops below 50% of the ore at world creation (S.ore0), each dawn turns natural rock into
# new veins (10 of 3-5 tiles on a Medium world, scaled by W/240), with the ore picked by depth, at least 15 tiles from the Core and
# never on any player's screen. Not in Daily or Weekly. Note: __DH.tick(n) runs n frames of 1/30 s.
SETUP="""(a)=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode=a[1]||'cozy';D.META.sel.diff=0;D.META.sel.curses=[];D.META.sel.char='miner';D.META.sel.coop=a[3]?1:0;D.start(a[0],a[2]||'m');D.setModeRaw('play');D.S.tip=null;D.S.tut=-1;
  D.enemies.length=0;D.S.spawnQ=[];D.S.caveT=1e9;D.S.phase='day';D.TQ.length=0;D.turrets.length=0;D.S.land.d=1e9}"""  # land.d: no New Lands here (tests/newland.py)
# Turns ore into stone until only the given share of the start ore is left (Rift Ore is not counted and stays).
STRIP="""(keep)=>{const D=__DH,t=D.tiles,ids=[];for(let i=0;i<t.length;i++)if(D.isOreT(t[i]))ids.push(i);const goal=Math.floor(D.S.ore0*keep);
  for(let k=0;ids.length-k>goal;k++){t[ids[k]]=3}return{left:D.oreCount(),start:D.S.ore0}}"""
# Runs one regrowth step and checks every changed tile.
RUN="""(how)=>{const D=__DH,W=D.W,before=D.tiles.slice(),cam={x:D.cam.x,y:D.cam.y},VW=D.VW,VH=D.VH,pl=D.PLS?D.PLS():[D.P1].concat(D.P2?[D.P2]:[]);
  const views=[{x0:cam.x,y0:cam.y,x1:cam.x+VW,y1:cam.y+VH}].concat(pl.map(p=>{const x=p.x+p.w/2,y=p.y+p.h/2;return{x0:x-VW/2,y0:y-VH/2,x1:x+VW/2,y1:y+VH/2}}));
  D.TQ.length=0;D.mbT;let got=null;if(how==='dawn')D.villageDawn();else if(how==='peace'){D.S.dawnT=0;D.peaceDawn()}else got=D.regrowDawn();
  const cc=(D.core.x+D.core.w/2)/20,cy=(D.core.y+D.core.h/2)/20,NAT=[3,10,11,D.MYCO];let n=0,bad=[],minC=1e9,exp=true,ores={c:0,i:0,x:0};
  for(let i=0;i<before.length;i++){if(before[i]===D.tiles[i])continue;const x=i%W,y=(i-x)/W,d=y-D.surf[x],t=D.tiles[i];n++;
   if(!NAT.includes(before[i]))bad.push(['notRock',x,y,before[i]]);
   if(t===4)ores.c++;else if(t===5)ores.i++;else if(t===6)ores.x++;else bad.push(['notOre',x,y,t]);
   if(d<30&&t!==4||d>=30&&d<60&&t!==4&&t!==5||d>=60&&t!==5&&t!==6||d>=D.RIFT_D)bad.push(['depth',x,y,d,t]);
   const dc=Math.hypot(x+.5-cc,y+.5-cy);minC=Math.min(minC,dc);
   if(views.some(r=>x*20+20>r.x0&&x*20<r.x1&&y*20+20>r.y0&&y*20<r.y1))bad.push(['seen',x,y]);
   if(!D.explored[i])exp=false}
  return{got,n,bad:bad.slice(0,6),nbad:bad.length,minC,exp,ores,msg:!!D.RGM&&D.TQ.includes(D.RGM),mbT:D.mbT,on:D.regrowOn()}}"""
# Keeps natural rock only inside the given tile boxes [x0,y0,x1,y1] (depth rows are y-surf); the rest becomes Dirt, so the veins of
# the next dawn can only go there. Then a dawn runs and the game is ticked frame by frame (hold() puts players back each frame);
# every new vein tile is checked against the real camera of every frame.
WATCH="""(a)=>{const D=__DH,W=D.W,t=D.tiles,NAT=[3,10,11,D.MYCO],keep=a.keep;
  for(let i=0;i<t.length;i++){if(!NAT.includes(t[i]))continue;const x=i%W,y=(i-x)/W,d=y-D.surf[x];if(!keep.some(k=>x>=k[0]&&x<k[2]&&d>=k[1]&&d<k[3]))t[i]=2}
  const before=t.slice(),got=D.regrowDawn(),nw=[];for(let i=0;i<t.length;i++)if(before[i]!==t[i])nw.push([i%W,Math.floor(i/W)]);
  const hold=a.hold?new Function('D',a.hold):null;let seen=0,rs=false;
  for(let f=0;f<a.frames;f++){if(hold)hold(D);D.tick(1);const c=D.cam;if(!D.P1.dead)rs=true;
   for(const [x,y] of nw)if(x*20+20>c.x&&x*20<c.x+D.VW&&y*20+20>c.y&&y*20<c.y+D.VH)seen++}
  return{got,n:nw.length,seen,rs}}"""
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

        # ---- the start count and the 50% rule ----
        await ev(SETUP,[777,'cozy','m'])
        st=await ev("()=>{const D=__DH;return{ore0:D.S.ore0,now:D.oreCount(),keys:D.SAVE_KEYS?D.SAVE_KEYS.includes('ore0'):null,on:D.regrowOn(),R:D.REGROW}}")
        check('a new world stores its starting ore count',st['ore0']>200 and st['ore0']==st['now'] and not st['on'],st)
        check('the numbers live in REGROW',st['R']['pct']==.5 and st['R']['veins']==10 and st['R']['len']==[3,5] and st['R']['core']==15,st['R'])
        await ev(STRIP,.6)
        r=await ev(RUN,'direct')
        check('no regrowth while the ore left is at or above 50% of the start',r['got']==0 and r['n']==0 and not r['on'],r)
        await ev(SETUP,[777,'cozy','m'])
        await ev(STRIP,.6)
        r=await ev(RUN,'dawn')
        check('a dawn with 60% ore left adds nothing and shows no message',r['n']==0 and not r['msg'],r)

        # ---- a dawn after most ore is gone, every world size ----
        for sz,want in [('s',8),('m',10),('l',13)]:
            await ev(SETUP,[4242,'cozy',sz])
            await ev(STRIP,.1)
            r=await ev(RUN,'direct')
            check(f'size {sz}: {want} veins of 3-5 tiles, only in natural rock, the right ore by depth, 15+ tiles from the Core, not on screen, shown on the map',
                  r['got']==want and want*3<=r['n']<=want*5 and r['nbad']==0 and r['minC']>=15 and r['exp'] and r['mbT']==0,r)
        # several seeds and days: every rule still holds, and deep veins give Iron and Crystal
        tot={'c':0,'i':0,'x':0};allok=True;det=[]
        for seed in [1,99,31337]:
            await ev(SETUP,[seed,'challenge','m'])
            await ev(STRIP,.05)
            for d in range(2,6):
                await ev("(d)=>{__DH.S.day=d}",d)
                r=await ev(RUN,'direct')
                allok=allok and r['got']==10 and r['nbad']==0 and r['minC']>=15
                if r['nbad']: det.append(r)
                for k in tot: tot[k]+=r['ores'][k]
        check('Challenge, 3 seeds x 4 dawns: all rules hold; Copper, Iron and Crystal all appear',allok and tot['c']>0 and tot['i']>0 and tot['x']>0,[tot,det[:2]])
        # deterministic from the world seed and the day, and Math.random is not used
        dt=await ev("""()=>{const D=__DH,b=D.tiles.slice();D.S.day=9;const r0=Math.random;Math.random=()=>{throw new Error('rnd')};let a,c;try{D.regrowDawn();a=D.tiles.slice();D.tiles.set(b);D.regrowDawn();c=D.tiles.slice()}finally{Math.random=r0}
          let same=true,diff=false;for(let i=0;i<a.length;i++){if(a[i]!==c[i])same=false;if(a[i]!==b[i])diff=true}D.tiles.set(b);D.S.day=10;D.regrowDawn();let other=false;for(let i=0;i<a.length;i++)if(D.tiles[i]!==a[i]&&D.tiles[i]!==b[i])other=true;return{same,diff,other}}""")
        check('the same world and day give the same veins; another day gives others',dt['same'] and dt['diff'] and dt['other'],dt)
        # built blocks and the screen: fill the camera's view with built blocks and make the screen wide; nothing changes there
        bl=await ev("""()=>{const D=__DH,W=D.W;let n=0;for(let i=0;i<D.tiles.length;i++){const x=i%W,y=(i-x)/W;if(D.tiles[i]===3&&x%2===0&&y-D.surf[x]>5&&y-D.surf[x]<80){D.tiles[i]=8;n++}}
          const b=D.tiles.slice();D.S.day=12;D.regrowDawn();let hit=0;for(let i=0;i<b.length;i++)if(b[i]===8&&D.tiles[i]!==8)hit++;return{n,hit}}""")
        check('built blocks are never turned into ore',bl['n']>500 and bl['hit']==0,bl)
        # the flow field stays valid after a dawn (rock to ore is solid to solid)
        ff=await ev("()=>{const D=__DH;D.buildFF();const a=D.FFC.slice();D.S.day=13;D.regrowDawn();D.buildFF();const b=D.FFC;let bad=0;for(let i=0;i<a.length;i++)if((a[i]>=1e8)!==(b[i]>=1e8))bad++;return bad}")
        check('the flow field reaches the same cells after new veins appear',ff==0,ff)

        # ---- co-op: player 2 far from the camera ----
        await ev(SETUP,[555,'cozy','m',1])
        await ev(STRIP,.1)
        cp=await ev("""()=>{const D=__DH,p=D.P2;if(!p)return null;const tx=Math.floor(D.W*.15);p.x=tx*20;p.y=(D.surf[tx]+40)*20;return{x:p.x,y:p.y}}""")
        r=await ev(RUN,'direct')
        check('co-op: no new vein tile on player 2\'s screen either',cp is not None and r['got']==10 and r['nbad']==0,[cp,r])

        # ---- the dawn message, the map, Peaceful, Daily and Weekly ----
        await ev(SETUP,[777,'cozy','m'])
        await ev(STRIP,.1)
        r=await ev(RUN,'dawn')
        check('a Cozy dawn adds veins and queues the morning message',r['n']>=30 and r['msg'] and r['nbad']==0,r)
        msgs=await ev("()=>{const D=__DH,o=[];for(const l of Object.keys(D.L)){D.setLang(l);o.push(D.T('rg_near'))}D.setLang('en');return o}")
        check('the message exists in every language',len(set(msgs))==len(msgs)>=8 and all(msgs),msgs)
        await ev(SETUP,[777,'peace','m'])
        await ev(STRIP,.1)
        r=await ev(RUN,'peace')
        check('Peaceful: a dawn adds veins too',r['n']>=30 and r['msg'] and r['nbad']==0,r)
        for m in ['daily','weekly']:
            await ev(SETUP,[0,m,'m'])
            await ev(STRIP,.05)
            r=await ev(RUN,'dawn')
            check(f'{m}: no regrowth',r['n']==0 and not r['msg'] and not r['on'],r)
        await ev(SETUP,[777,'challenge','m'])
        await ev(STRIP,.1)
        r=await ev(RUN,'dawn')
        check('Challenge: a dawn adds veins',r['n']>=30 and r['msg'],r)

        # ---- a dead player at dawn: the screen at the respawn point next to the Core stays free too ----
        await ev(SETUP,[777,'cozy','m'])
        await ev(STRIP,.1)
        dd=await ev("""()=>{const D=__DH,cc=Math.floor((D.core.x+D.core.w/2)/20),tx=Math.min(D.W-3,cc+45);const p=D.P1;p.x=tx*20;p.y=(D.surf[tx]+12)*20;
          p.dead=true;p.respawnT=5;p.hp=0;D.cam.x=p.x-D.VW/2;D.cam.y=p.y-D.VH/2;return{cc,tx}}""")
        cc=dd['cc']
        ring=[[cc-34,3,cc-15,20],[cc+15,3,cc+34,20]]
        r=await ev(WATCH,{'keep':ring,'frames':200})
        await ev(SETUP,[777,'cozy','m'])
        await ev(STRIP,.1)
        await ev("(tx)=>{const D=__DH,p=D.P1;p.x=tx*20;p.y=(D.surf[tx]+12)*20;D.cam.x=p.x-D.VW/2;D.cam.y=p.y-D.VH/2}",dd['tx'])
        ctl=await ev(WATCH,{'keep':ring,'frames':1,'hold':"D.P1.vx=D.P1.vy=0"})
        check('a dead player at dawn: no new vein shows on the screen after the respawn at the Core (a living player there gets veins beside the Core)',r['seen']==0 and r['rs'] and ctl['got']>0,[dd,r,ctl])

        # ---- co-op: players close together and diagonal, the camera still on player 1 while it moves to their middle ----
        await ev(SETUP,[555,'cozy','m',1])
        await ev(STRIP,.1)
        cd=await ev("""()=>{const D=__DH,cc=Math.floor((D.core.x+D.core.w/2)/20),mx=(cc+70)*20,my=(D.surf[cc+70]+50)*20;
          D.P1.x=mx-500;D.P1.y=my-250;D.P2.x=mx+500;D.P2.y=my+250;D.cam.x=D.P1.x-D.VW/2;D.cam.y=D.P1.y-D.VH/2;
          const f=D.camFocus();return{mx,my,mid:f!==D.P1&&f!==D.P2,hold:`D.P1.x=${mx-500};D.P1.y=${my-250};D.P2.x=${mx+500};D.P2.y=${my+250};D.P1.vx=D.P1.vy=D.P2.vx=D.P2.vy=0`}}""")
        tx,ty=cd['mx']//20,cd['my']//20
        sy=await ev("(x)=>__DH.surf[x]",tx)
        corner=[[tx+5,ty-sy-25,tx+30,ty-sy-5]]
        r=await ev(WATCH,{'keep':corner,'frames':60,'hold':cd['hold']})
        await ev(SETUP,[555,'cozy','m',1])
        await ev(STRIP,.1)
        ctl=await ev(WATCH,{'keep':corner,'frames':1})
        check('co-op diagonal: no new vein shows while the camera moves to the players\' middle (with the players elsewhere that corner gets veins)',cd['mid'] and r['seen']==0 and ctl['got']>0,[cd['mid'],r,ctl])

        # ---- save and load ----
        await ev(SETUP,[777,'cozy','m'])
        await ev(STRIP,.1)
        await ev(RUN,'direct')
        sv=await ev("""()=>{const D=__DH,o0=D.S.ore0,n=D.oreCount();D.P.x=D.core.x+60;D.P.y=D.core.y+D.core.h-D.P.h-2;D.save();const raw=JSON.parse(localStorage.getItem('deephold_save'));D.setModeRaw('menu');D.load('cz');D.setModeRaw('play');
          return{o0,saved:raw.S.ore0,loaded:D.S.ore0,n,after:D.oreCount()}}""")
        check('save and load keep the start count and the new ore tiles',sv['saved']==sv['o0']==sv['loaded'] and sv['n']==sv['after'],sv)
        old=await ev("""()=>{const D=__DH,raw=JSON.parse(localStorage.getItem('deephold_save'));delete raw.S.ore0;localStorage.setItem('deephold_save',JSON.stringify(raw));D.setModeRaw('menu');const ok=D.load('cz');D.setModeRaw('play');
          return{ok,ore0:D.S.ore0,now:D.oreCount(),on:D.regrowOn()}}""")
        check('an old save without the field loads and uses its current ore as the start',old['ok'] and old['ore0']==old['now']>0 and not old['on'],old)
        # an old 240x130 save from before v1.5 (sz 'o', no ore0): it grows to 160 rows first, then counts its ore as the start
        oo=await ev("""()=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode='cozy';D.newRun(4321,'o');D.S.day=4;D.save();
          const d=JSON.parse(localStorage.getItem('deephold_save'));delete d.sz;delete d.S.drill;delete d.S.heart;delete d.S.hhp;delete d.S.ore.r;delete d.S.ore0;localStorage.setItem('deephold_save',JSON.stringify(d));
          const ok=D.load('cz');D.setModeRaw('play');return{ok,W:D.W,H:D.H,ore0:D.S.ore0,now:D.oreCount(),on:D.regrowOn()}}""")
        check('an old 240x130 save without the field grows, then uses its ore (new rows too) as the start',oo['ok'] and oo['W']==240 and oo['H']==160 and oo['ore0']==oo['now']>0 and not oo['on'],oo)
        # an old save with no ore left: the start is estimated (REGROW.est per column), so the next dawn regrows
        z=await ev("""()=>{const D=__DH;D.S.ore0=1;for(let i=0;i<D.tiles.length;i++)if(D.isOreT(D.tiles[i]))D.tiles[i]=3;D.P.x=D.core.x+60;D.P.y=D.core.y+D.core.h-D.P.h-2;D.save();
          const d=JSON.parse(localStorage.getItem('deephold_save'));delete d.S.ore0;localStorage.setItem('deephold_save',JSON.stringify(d));D.setModeRaw('menu');const ok=D.load('cz');D.setModeRaw('play');
          const o0=D.S.ore0,on=D.regrowOn(),got=D.regrowDawn();D.save();const again=JSON.parse(localStorage.getItem('deephold_save')).S.ore0;return{ok,o0,est:Math.round(D.W*D.REGROW.est),on,got,again}}""")
        check('an old save with no ore left gets an estimated start and regrows',z['ok'] and z['o0']==z['est']>1000 and z['on'] and z['got']==10 and z['again']==z['o0'],z)
        await ev("()=>{__DH.setModeRaw('menu');localStorage.removeItem('deephold_save')}")

        await pg.wait_for_timeout(300);await b.close()
        print(len(errs),'page error(s)');[print(e) for e in errs[:10]]
        print('NO ERRORS' if not fails and not errs else 'FAILED: '+str(fails))
        if fails or errs: sys.exit(1)
asyncio.run(main())
