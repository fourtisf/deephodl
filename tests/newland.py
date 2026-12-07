import os,sys,pathlib,json
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# v1.7 New Lands: when the ore left in the world drops below EXPAND.pct of S.ore0, a dawn (at least EXPAND.gap days after the
# last one, at most EXPAND.max strips, never wider than EXPAND.maxW) adds a strip of EXPAND.cols columns at the edge nearer the
# Core. A strip on the left moves every position (shiftWorld()). Not in Daily or Weekly. Note: __DH.tick(n) runs n frames of 1/30 s.
SETUP="""(a)=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode=a[1]||'cozy';D.META.sel.diff=0;D.META.sel.curses=[];D.META.sel.char='miner';D.META.sel.coop=a[3]?1:0;D.start(a[0],a[2]||'m');D.setModeRaw('play');D.S.tip=null;D.S.tut=-1;
  D.enemies.length=0;D.S.spawnQ=[];D.S.caveT=1e9;D.S.phase='day';D.TQ.length=0;D.turrets.length=0;return D.W}"""
# Turns ore into stone until only the given share of S.ore0 is left.
STRIP="""(keep)=>{const D=__DH,t=D.tiles,ids=[];for(let i=0;i<t.length;i++)if(D.isOreT(t[i]))ids.push(i);const goal=Math.floor(D.S.ore0*keep);
  for(let k=0;ids.length-k>goal;k++){t[ids[k]]=3}return{left:D.oreCount(),start:D.S.ore0}}"""
# A base with something of every kind: turrets, torches, blocks, two villagers, a farm plot, a new-vein marker, a chest, player 2.
BUILD="""()=>{const D=__DH,W=D.W,cc=Math.floor((D.core.x+D.core.w/2)/20);D.S.day=6;
  for(const [dx,ty] of [[-4,0],[5,0],[-20,30]]){const tx=cc+dx,y=ty?D.surf[tx]+ty:D.surf[tx]-1;D.tiles[y*W+tx]=0;D.turrets.push(D.makeTurret('bolt',tx,y))}
  for(const dx of [-9,8,30]){const tx=cc+dx,y=D.surf[tx]-2;D.torches.add(y*W+tx)}
  for(let k=0;k<5;k++){const tx=cc+12+k;D.tiles[(D.surf[tx]-1)*W+tx]=8}
  D.arrive('mira');D.arrive('brann');D.S.cozy=true;D.addPlot();
  D.S.nv=[{t:[[cc+40,D.surf[cc+40]+20],[cc+41,D.surf[cc+41]+20]],d:D.S.day}];
  D.P1.x=(cc+25)*20;D.P1.y=(D.surf[cc+25]-2)*20;D.markDirty(cc,10);D.setModeRaw('paused');return cc}"""  # paused: the live frame loop must not move anything between snapshots
# Everything that must stay on the same spot of the terrain, as tile columns and positions.
SNAP="""()=>{const D=__DH,W=D.W,col=x=>{let s='';for(let y=0;y<D.H;y++)s+=String.fromCharCode(65+D.tiles[y*W+x]);return s};
  const cc=Math.floor((D.core.x+D.core.w/2)/20),T=[...D.torches].map(i=>[i%W,Math.floor(i/W)]).sort((a,b)=>a[0]-b[0]||a[1]-b[1]);
  return{W,cc,core:D.core.x,coreCol:col(cc),tur:D.turrets.map(t=>[t.tx,t.ty,t.x,col(t.tx)]),tor:T,torCol:T.map(q=>col(q[0])),vil:Object.fromEntries(Object.entries(D.S.vil).map(([k,v])=>[k,[v.col,v.gy,col(v.col)]])),
   plot:D.S.farm.length?D.plotX(0):null,nv:D.S.nv.map(v=>v.t.map(c=>c[0])),p1:[D.P1.x,D.P1.y,col(Math.floor((D.P1.x+7)/20))],ch:D.chests.map(c=>[c.tx,c.ty]),fi:D.finds.map(f=>[f.tx,f.ty]),
   heart:D.HRT?D.HRT.x:null,home:D.homeCol(),cam:D.cam.x,surf:Array.from(D.surf)}}"""
# Compares the old world with the new one shifted by dx columns: every old tile is still there.
SAME="""(dx)=>{const D=__DH,W=D.W,oW=window.__oW,o=window.__oT;let bad=0;for(let y=0;y<D.H;y++)for(let x=0;x<oW;x++)if(o[y*oW+x]!==D.tiles[y*W+x+dx])bad++;return bad}"""
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        pg=await b.new_page(viewport={'width':1280,'height':720});errs=[];fails=[]
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        pg.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
        ev=pg.evaluate
        def check(name,ok,detail=''):
            d=json.dumps(detail,default=str) if not isinstance(detail,str) else detail
            if len(d)>600: d=d[:600]+'...'
            print(('ok   ' if ok else 'FAIL ')+name+(f' -> {d}' if detail!='' else ''))
            if not ok: fails.append(name)
        await pg.goto(GAME);await ev("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1')}");await pg.reload();await pg.wait_for_function("()=>!!window.__DH")

        # ---- the numbers and the trigger ----
        await ev(SETUP,[777,'cozy','m'])
        r=await ev("()=>{const D=__DH;return{E:D.EXPAND,R:D.REGROW,k:(D.save(),'land' in JSON.parse(localStorage.getItem('deephold_save')).S),land:D.S.land,on:D.expandOn(),W:D.W}}")
        check('EXPAND holds the numbers; REGROW has the approved pct .5 and 10 veins; the save keeps S.land',r['E']['cols']==60 and r['E']['max']==4 and r['E']['maxW']==560 and r['E']['pct']==.55 and r['E']['gap']==4 and r['R']['pct']==.5 and r['R']['veins']==10 and r['k'] and r['land']['s']==[] and not r['on'],r)
        await ev(STRIP,.6)
        r=await ev("()=>{const D=__DH;D.S.day=9;D.TQ.length=0;D.villageDawn();return{W:D.W,on:D.expandOn()}}")
        check('ore at 60%: no strip, the world keeps its width',r['W']==240 and not r['on'],r)
        # regrowth holds the ore near its 50% line, so the 55% trigger must still fire there (review: at 40% it never came)
        await ev(SETUP,[777,'cozy','m'])
        await ev(STRIP,.5)
        r=await ev("()=>{const D=__DH;D.S.day=9;D.TQ.length=0;D.villageDawn();return{W:D.W,veins:D.regrowN()}}")
        check('ore at 50% (where regrowth holds it): a dawn adds a strip; regrowth stays at the approved 10 veins on a grown world',r['W']==300 and r['veins']==10,r)
        await ev(SETUP,[777,'cozy','m'])
        await ev(STRIP,.3)
        r=await ev("()=>{const D=__DH;D.S.day=3;const a=D.expandOn();D.S.day=5;D.TQ.length=0;D.S.land.d=4;const b=D.expandOn();D.S.land.d=0;const c=D.expandOn();D.villageDawn();return{a,b,c,W:D.W,land:D.S.land,msg:D.TQ.includes(D.T('land_new_r')),new:D.landNew()}}")
        check('ore below 55%: no strip before day 4 or within 4 days of the last; then a dawn adds 60 columns on the right with a message',not r['a'] and not r['b'] and r['c'] and r['W']==300 and r['land']['s'][0][0]=='r' and r['land']['x0']==240 and r['land']['x1']==300 and r['msg'] and r['new'],r)
        r=await ev("()=>{const D=__DH;const o0=D.S.ore0;D.S.day=6;D.villageDawn();const a=D.W;D.S.day=8;D.villageDawn();return{a,b:D.W,o0,n:D.oreCount(),new:D.landNew()}}")
        check('the next dawns (gap) add nothing; the strip\'s ore counts in S.ore0, so the next strip waits until it is mined too',r['a']==300 and r['b']==300 and not r['new'] and r['o0']>r['n'],r)
        sides=await ev("""(st)=>{const D=__DH,o=[];for(let k=0;k<5;k++){new Function('keep',`const D=__DH,t=D.tiles,ids=[];for(let i=0;i<t.length;i++)if(D.isOreT(t[i]))ids.push(i);const goal=Math.floor(D.S.ore0*keep);for(let k=0;ids.length-k>goal;k++){t[ids[k]]=3}`)(.2);
          D.S.day+=4;D.villageDawn();o.push([D.W,D.S.land.s.map(q=>q[0]).join(''),D.homeCol(),Math.floor((D.core.x+D.core.w/2)/20)])}return o}""",None)
        check('the sides take turns (the edge nearer the Core), at most 4 strips: 240 -> 480 columns, the Core stays on the home column',[s[0] for s in sides]==[360,420,480,480,480] and sides[-1][1]=='rlrl' and all(s[2]==s[3] for s in sides),sides)
        # Daily / Weekly: never
        for m in ['daily','weekly']:
            await ev(SETUP,[0,m,'m'])
            await ev(STRIP,.05)
            r=await ev("()=>{const D=__DH;D.S.day=12;D.villageDawn();D.S.day=20;D.villageDawn();return{W:D.W,on:D.expandOn()}}")
            check(f'{m}: the world never grows',r['W']==240 and not r['on'],r)
        # Peaceful and Challenge grow too
        for m in ['peace','challenge']:
            await ev(SETUP,[31,m,'s'])
            await ev(STRIP,.2)
            r=await ev("(m)=>{const D=__DH;D.S.day=6;D.S.dawnT=0;if(m==='peace')D.peaceDawn();else D.villageDawn();return{W:D.W,side:D.S.land.s.map(q=>q[0]).join('')}}",m)
            check(f'{m} (Small world): a dawn adds a strip',r['W']==240 and r['side']=='r',r)

        # ---- right and left keep everything on its spot ----
        for seed in [777,4242]:
            await ev(SETUP,[seed,'cozy','m',1])
            await ev(BUILD)
            a=await ev(SNAP)
            await ev("()=>{window.__oW=__DH.W;window.__oT=__DH.tiles.slice()}")
            await ev("()=>__DH.addLand('r')")
            r=await ev(SNAP)
            same=await ev(SAME,0)
            check(f'seed {seed}, right strip: the old world, Core, turrets, torches, village, farm, markers and players stay put',same==0 and r['W']==300 and r['core']==a['core'] and r['tur']==a['tur'] and r['tor']==a['tor'] and r['vil']==a['vil'] and r['plot']==a['plot'] and r['nv']==a['nv'] and r['p1']==a['p1'] and r['ch'][:len(a['ch'])]==a['ch'] and r['fi']==a['fi'] and r['heart']==a['heart'],{'same':same,'W':r['W'],'diff':[k for k in a if k not in('W','surf','ch') and a[k]!=r[k]]})
            a=r
            await ev("()=>{window.__oW=__DH.W;window.__oT=__DH.tiles.slice()}")
            await ev("()=>{const D=__DH;D.METS.length=0;D.METS.push({x:(D.homeCol()+30)*20,y:-400,vx:0,vy:300,col:D.homeCol()+30,dir:1})}")
            await ev("()=>__DH.addLand('l')")
            met=await ev("()=>{const D=__DH,m=D.METS[0];const o=[m.col-D.homeCol(),Math.round(m.x/20)-D.homeCol()];D.METS.length=0;return o}")
            check('a meteor in flight lands on the same terrain column after a strip on the left',met==[30,30],met)
            r=await ev(SNAP)
            same=await ev(SAME,60)
            D=60;P=1200
            ok=(same==0 and r['W']==360 and r['cc']==a['cc']+D and r['core']==a['core']+P and r['coreCol']==a['coreCol'] and r['home']==a['home']+D
                and r['tur']==[[t[0]+D,t[1],t[2]+P,t[3]] for t in a['tur']] and r['tor']==[[t[0]+D,t[1]] for t in a['tor']] and r['torCol']==a['torCol']
                and r['vil']=={k:[v[0]+D,v[1],v[2]] for k,v in a['vil'].items()} and r['plot']==a['plot']+P and r['nv']==[[x+D for x in v] for v in a['nv']]
                and r['p1'][0]==a['p1'][0]+P and r['p1'][1]==a['p1'][1] and r['p1'][2]==a['p1'][2] and [c for c in r['ch'] if c[0]>=60][:len(a['ch'])]==[[c[0]+D,c[1]] for c in a['ch']]
                and r['fi']==[[f[0]+D,f[1]] for f in a['fi']] and r['heart']==a['heart']+P and abs(r['cam']-a['cam']-P)<1 and r['surf'][D:D+300]==a['surf'])
            check(f'seed {seed}, left strip: every position moved 60 columns with the terrain (Core, turrets, torches, village, farm, markers, chests, treasures, Rift Heart, players, camera)',ok,{'same':same,'cc':[a['cc'],r['cc']],'v':[a['vil'],r['vil'],a['p1'][:2],r['p1'][:2]] if not ok else ''})
            p2=await ev("()=>{const D=__DH;return D.P2?[D.P2.x,D.P1.x]:null}")
            check('co-op: player 2 moved with player 1',p2 is not None and p2[0]>1200,p2)
            # the seam: surfaces meet, the surface tile is ground, the strip has ore by depth, the map canvases fit
            sm=await ev("""()=>{const D=__DH,W=D.W,L=D.S.land,o={step:0,top:0,ore:{c:0,i:0,x:0,cd:0},exp:0,chest:0,map:[D.mini.width,document.getElementById('bigmap').width,W]};
              for(const s of [[0,60],[300,360]]){for(let x=Math.max(1,s[0]-12);x<Math.min(W,s[1]+12);x++)o.step=Math.max(o.step,Math.abs(D.surf[x]-D.surf[x-1]));
               for(let x=s[0];x<s[1];x++){const t=D.tiles[D.surf[x]*W+x];if(!t)o.top++;if(D.explored[(D.surf[x]+1)*W+x])o.exp++;for(let y=0;y<D.H;y++){const v=D.tiles[y*W+x],d=y-D.surf[x];if(v===4){o.ore.c++;if(d<40)o.ore.cd++}else if(v===5)o.ore.i++;else if(v===6)o.ore.x++}}
               o.chest+=D.chests.filter(c=>c.tx>=s[0]&&c.tx<s[1]).length}
              const mm=c=>{let n=0,t=0;for(let y=D.surf[c]+1;y<D.H-3;y++){t++;if((D.tiles[y*W+c-1]===0)!==(D.tiles[y*W+c]===0))n++}return n/t};o.cut=0;
              for(let x=48;x<64;x++)o.cut=Math.max(o.cut,mm(x));for(let x=298;x<314;x++)o.cut=Math.max(o.cut,mm(x));o.cut=+o.cut.toFixed(2);
              return o}""")
            check('the seams: no cliff above 3 tiles, caves run on underground (no straight wall: at most 30% of rows change between neighbour columns), ground at every surface tile, the surface shown on the map, ore by depth (Copper high, Iron, Crystal), chests, map sized to the world',sm['step']<=3 and sm['top']<=4 and sm['exp']>=110 and sm['ore']['c']>80 and sm['ore']['cd']>sm['ore']['c']*.5 and sm['ore']['i']>40 and sm['ore']['x']>5 and sm['chest']>=2 and sm['map']==[360,1440,360] and sm['cut']<=.3,sm)

            # ---- the night after a strip on the left: same spawn distance, monsters reach the Core, flow field fine ----
            nt=await ev("""()=>{const D=__DH;D.setModeRaw('play');D.P2&&(D.P2.dead=true);const cc=Math.floor((D.core.x+D.core.w/2)/20),ds=[];
              for(let k=0;k<12;k++){const e=D.spawnEdge('crawler',k%2?1:-1);ds.push(Math.floor((e.x+e.w/2)/20)-cc)}D.enemies.length=0;
              D.buildFF();const f=D.FF,W=D.W,cy=Math.floor((D.core.y+D.core.h/2)/20);return{ds,ff:f.length===W*D.H,fc:f[cy*W+cc],fe:[f[(D.surf[cc-60]-1)*W+cc-60],f[(D.surf[cc+60]-1)*W+cc+60]]}}""")
            check('monsters spawn 44-52 columns from the Core as before; the flow field covers the wider world and reaches both edges',all(44<=abs(d)<=53 for d in nt['ds']) and nt['ff'] and nt['fc']<1 and all(v<1e8 for v in nt['fe']),nt)
            run=await ev("""()=>{const D=__DH;D.turrets.length=0;D.P1.inv=1e9;D.S.t=1;D.startNight();const h0=D.core.hp;let seen=0,minD=1e9;
              const away=()=>{D.P1.x=3*20;D.P1.y=(D.surf[3]-2)*20;D.P1.vx=0;D.P1.vy=0;D.P1.inv=1e9;D.P1.hp=D.P1.maxHp;if(D.P2){D.P2.dead=true;D.P2.respawnT=1e9}};
              for(let f=0;f<2400;f++){away();D.tick(1);seen=Math.max(seen,D.enemies.length);for(const e of D.enemies){const d=Math.abs(e.x+e.w/2-D.core.x-D.core.w/2)/20;if(d<minD)minD=d}if(D.core.hp<h0&&f>200)break}
              return{seen,minD,hit:D.core.hp<h0,phase:D.S.phase}}""")
            check('night 6 after the strip: monsters come and reach the Core',run['seen']>0 and run['hit'] and run['minD']<3,run)

        # ---- glowing floor mushrooms on the old terrain stay put when a strip opens on the left ----
        await ev(SETUP,[777,'cozy','m'])
        LIT="""()=>{const D=__DH,hc=D.homeCol();if(window.__fr===undefined){let fx=-1;for(let x=0;x<D.W;x++)if(D.FX[x]){fx=x;break}window.__fr=fx<0?null:fx-hc}if(window.__fr===null)return null;
          D.explored.fill(1);for(let y=0;y<D.H;y+=8)for(let x=0;x<D.W;x+=8)D.markDirty(x,y);const fx=hc+window.__fr;D.cam.x=(fx-12)*20;D.cam.y=(D.surf[fx]+18)*20;D.render();const o=hc*20;
          return D.lights.filter(l=>l.r===1.4*20).map(l=>[Math.round(l.x-o),Math.round(l.y)]).sort((a,b)=>a[0]-b[0]||a[1]-b[1])}"""
        await ev("()=>{delete window.__fr;__DH.setModeRaw('paused')}")
        m0=await ev(LIT)
        await ev("()=>__DH.addLand('l')")
        m1=await ev(LIT)
        check('glowing floor mushrooms on the old terrain stay where they were after a strip on the left',m0 is not None and len(m0)>0 and m0==m1,{'n':[len(m0 or []),len(m1 or [])],'before':(m0 or [])[:5],'after':(m1 or [])[:5]})

        # ---- save and load after strips on both sides; an old save; the map ----
        await ev(SETUP,[999,'cozy','m'])
        await ev(BUILD)
        await ev("()=>{const D=__DH;D.addLand('r');D.addLand('l');D.S.day=7;D.setModeRaw('play')}")
        a=await ev("""()=>{const D=__DH,h=a=>{let s=0;for(let i=0;i<a.length;i++)s=(s*31+a[i])|0;return s};D.P1.x=D.core.x+60;D.P1.y=D.core.y+D.core.h-D.P1.h-2;D.save();
          return{W:D.W,t:h(D.tiles),e:h(D.explored),l:h(D.lava),v:h(D.vari),fx:h(D.FX),s:Array.from(D.surf),core:D.core.x,land:D.S.land,tor:[...D.torches].sort(),tur:D.turrets.map(t=>[t.tx,t.ty]),ch:D.chests.map(c=>[c.tx,c.ty]),vil:D.S.vil,deco:D.deco.length,o0:D.S.ore0,home:D.homeCol(),heart:D.HRT&&D.HRT.x,raw:JSON.parse(localStorage.getItem('deephold_save')).w}}""")
        await ev("()=>{const D=__DH;D.setModeRaw('menu');D.newRun(5,'s');D.load('cz');D.setModeRaw('play')}")
        r=await ev("""()=>{const D=__DH,h=a=>{let s=0;for(let i=0;i<a.length;i++)s=(s*31+a[i])|0;return s};
          return{W:D.W,t:h(D.tiles),e:h(D.explored),l:h(D.lava),v:h(D.vari),fx:h(D.FX),s:Array.from(D.surf),core:D.core.x,land:D.S.land,tor:[...D.torches].sort(),tur:D.turrets.map(t=>[t.tx,t.ty]),ch:D.chests.map(c=>[c.tx,c.ty]),vil:D.S.vil,deco:D.deco.length,o0:D.S.ore0,home:D.homeCol(),heart:D.HRT&&D.HRT.x,raw:a=0,map:[D.mini.width,document.getElementById('bigmap').width]}}""")
        diff=[k for k in a if k!='raw' and a[k]!=r[k]]
        check('save and load after strips on both sides restore the width, tiles, layers, Fungal columns, tile looks, Core, turrets, torches, chests, village and S.land exactly',a['raw']==360 and not diff and r['map']==[360,1440],{'diff':diff,'W':[a['W'],r['W']]})
        mp=await ev("()=>{const D=__DH;D.S.land.d=D.S.day;D.setModeRaw('play');D.openMap();const ok=D.mode==='map';const lg=document.getElementById('mapLg').textContent;D.setModeRaw('play');return{ok,lg,ol:document.getElementById('mapOre').textContent.length}}")
        check('the map opens with the new-land marker and legend and the ore-left panel',mp['ok'] and 'New land' in mp['lg'] and mp['ol']>20,mp)
        old=await ev("""()=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode='cozy';D.newRun(4321,'m');D.S.day=5;D.P1.x=D.core.x+60;D.save();const t=D.tiles.slice(),cx=D.core.x;
          const d=JSON.parse(localStorage.getItem('deephold_save'));delete d.w;delete d.S.land;localStorage.setItem('deephold_save',JSON.stringify(d));D.newRun(1,'l');const ok=D.load('cz');D.setModeRaw('play');
          let same=t.length===D.tiles.length;for(let i=0;same&&i<t.length;i++)if(t[i]!==D.tiles[i])same=false;return{ok,W:D.W,same,core:D.core.x===cx,land:D.S.land,home:D.homeCol()}}""")
        check('an old save without the fields loads exactly as before (240 columns, same tiles, Core in place)',old['ok'] and old['W']==240 and old['same'] and old['core'] and old['land']['s']==[] and old['home']==120,old)
        msgs=await ev("()=>{const D=__DH,o=[];for(const l of Object.keys(D.L)){D.setLang(l);o.push([D.T('land_new_r'),D.T('land_new_l'),D.T('mp_land')])}D.setLang('en');return o}")
        check('the texts exist in every language',len(msgs)==8 and len(set(m[0] for m in msgs))==8 and len(set(m[1] for m in msgs))==8 and all(all(x) for x in msgs),msgs[:2])
        det=await ev("""()=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode='cozy';D.newRun(2024,'m');D.setModeRaw('play');D.S.tut=-1;D.addLand('r');D.addLand('l');const a=D.tiles.slice();
          D.setModeRaw('menu');D.newRun(2024,'m');D.setModeRaw('play');D.S.tut=-1;D.addLand('r');D.addLand('l');let same=a.length===D.tiles.length;for(let i=0;same&&i<a.length;i++)if(a[i]!==D.tiles[i])same=false;return same}""")
        check('the same world grows the same strips',det,det)

        # ---- the cap: a Large world with 4 strips (560 columns), flow field time and frame time ----
        await ev(SETUP,[123,'cozy','l'])
        cap=await ev("""()=>{const D=__DH;for(const s of ['r','l','r','l'])D.addLand(s);const t=[];for(let k=0;k<7;k++){const q=performance.now();D.buildFF();t.push(performance.now()-q)}t.sort((a,b)=>a-b);
          D.S.day=9;D.S.land.d=0;new Function(`const D=__DH,t=D.tiles;for(let i=0;i<t.length;i++)if(D.isOreT(t[i]))t[i]=3`)();const more=D.expandOn();
          D.setModeRaw('play');D.render();let q=performance.now();for(let k=0;k<60;k++)D.update(1/30);const fr=(performance.now()-q)/60;q=performance.now();for(let k=0;k<30;k++)D.render();const rd=(performance.now()-q)/30;return{W:D.W,ff:t[3],ffs:t,more,fr,rd}}""")
        print(f"     buildFF at the cap ({cap['W']} x 160): median {cap['ff']:.1f} ms; update step {cap['fr']:.2f} ms; render {cap['rd']:.2f} ms (1280x720, headless)")
        check('Large + 4 strips = 560 columns (cap): no more strips; buildFF median below 25 ms',cap['W']==560 and not cap['more'] and cap['ff']<25,cap)

        # ---- a few days and a night in a grown world with no errors ----
        await ev(SETUP,[77,'cozy','m',1])
        await ev(BUILD)
        days=await ev("""()=>{const D=__DH;D.setModeRaw('play');D.S.land.d=0;for(let k=0;k<3;k++){new Function(`const D=__DH,t=D.tiles;for(let i=0;i<t.length;i++)if(D.isOreT(t[i])&&i%3)t[i]=3`)();D.S.day+=4;D.villageDawn();D.tick(90)}
          D.S.t=1;D.startNight();for(let f=0;f<1500&&D.S.phase==='night';f++){D.P1.inv=1e9;D.tick(1)}D.setModeRaw('play');D.tick(60);return{W:D.W,s:D.S.land.s.map(q=>q[0]).join(''),phase:D.S.phase}}""")
        check('three dawns and a night in a growing world (co-op) run without errors',days['W']>240 and len(errs)==0,days)

        await ev("()=>{__DH.setModeRaw('menu');localStorage.removeItem('deephold_save')}")
        await pg.wait_for_timeout(300);await b.close()
        print(len(errs),'page error(s)');[print(e) for e in errs[:10]]
        print('NO ERRORS' if not fails and not errs else 'FAILED: '+str(fails))
        if fails or errs: sys.exit(1)
asyncio.run(main())
