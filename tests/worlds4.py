import os,sys,pathlib,json,time
CHROME=os.environ.get("CHROME") or None
OUT=pathlib.Path(__file__).resolve().parent/"out";OUT.mkdir(exist_ok=True)
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# v1.8.1 other worlds, part 4: the Ember Wastes rebuilt from scratch (THEMES.ember.build): volcano cones with a lava lake in the crater
# and a lava shaft down to a magma chamber, lava rivers in obsidian channels with obsidian bridges, basalt column fields, obsidian
# spikes, lava tubes, magma chambers and glowing magma veins underground, the Ruined Forge with the landmark chest in its cellar
# (OWLOOT.ember); eruptions (OWHAZ.erupt: rumble and shake, then lava bombs that hurt and leave the ground burning) and ash storms
# (OWHAZ.ash: the light dims); two monsters: the Magma Imp (hops, lobs arcing fireballs) and the Ash Golem (slow, tough, slams the
# ground, at most one at a time, drops extra ore). Screenshots: tests/out/ow2_ember_*.png (1280x800, dpr 2).
# Note: __DH.tick(n) runs n frames of 1/30 s.
SETUP="""(a)=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode=a[1]||'cozy';D.META.sel.diff=0;D.META.sel.curses=[];D.META.sel.char='miner';D.META.sel.coop=0;D.start(a[0],a[2]||'m');D.setModeRaw('play');D.S.tip=null;D.S.tut=-1;
  D.enemies.length=0;D.S.spawnQ=[];D.S.caveT=1e9;D.S.phase='day';D.TQ.length=0;D.turrets.length=0;return D.W}"""
GO="""()=>{const D=__DH;D.S.day=10;D.tick(75);D.owTravel(2);D.setModeRaw('play');D.S.caveT=1e9;D.enemies.length=0;D.OWH.l.length=0;D.TQ.length=0;return D.AWAY&&D.AWAY.n}"""
# a cave pocket: open floor 10 tiles wide (no lava) with 3 tiles of headroom
POCKET="""()=>{const D=__DH,W=D.W,sol=(x,y)=>D.solid(x,y);for(let y=D.SURF+12;y<88;y++)for(let x=20;x<W-20;x++){let ok=true;for(let dx=-2;dx<=7&&ok;dx++)if(!sol(x+dx,y+1)||sol(x+dx,y)||sol(x+dx,y-1)||sol(x+dx,y-2)||D.lava[y*W+x+dx])ok=false;
  if(ok)return[x,y]}return null}"""
# stand player 1 on the top tile dx columns right of the portal
STANDV="""(dx)=>{const D=__DH,W=D.W;const x=(W>>1)+dx,g=D.topSolid(x);D.P1.x=x*20+3;D.P1.y=g*20-D.P1.h-1;D.P1.vx=D.P1.vy=0;D.tick(3);return[x,g]}"""
E={'BASCOL':64,'CINDR':65,'FBRICK':66,'BRIDGE':67,'MVEIN':68,'CRUST':69,'FURN':70,'ANVIL':71}
VIEWS={
 'surface':"""()=>{const D=__DH;D.P1.x=D.core.x+160;D.P1.y=D.core.y+D.core.h-D.P1.h-2;D.cam.x=D.P1.x-420;D.cam.y=D.P1.y-520}""",
 'volcano':"""()=>{const D=__DH,v=D.OWX[2].vol[0];D.P1.x=(v.x+v.hw+3)*20;D.P1.y=(D.topSolid(v.x+v.hw+3))*20-D.P1.h-1;D.cam.x=v.x*20-640;D.cam.y=v.top*20-380}""",
 'landmark':"""()=>{const D=__DH,X=D.OWX[2],fx=X.forge,g=D.surf[fx];D.explored.fill(1);D.P1.x=(fx+4)*20;D.P1.y=(g+5)*20-D.P1.h-1;D.cam.x=fx*20-640;D.cam.y=g*20-470;D.torches.add((g+3)*D.W+fx+2)}""",
 'cave':"""()=>{const D=__DH,W=D.W,T=D.tiles,L=D.lava;let best=null;for(let y=D.SURF+16;y<D.SURF+70&&!best;y++)for(let x=20;x<W-20;x++){if(L[y*W+x]&&!L[(y-1)*W+x]&&!T[(y-1)*W+x]&&!T[(y-3)*W+x]&&L[y*W+x+3]&&L[y*W+x-3]){best=[x,y];break}}
    const [x,y]=best;D.explored.fill(1);let px=x;while(D.lava[y*W+px]||!D.solid(px,y+0))px--;D.P1.x=(px-2)*20;D.P1.y=(y)*20-D.P1.h-1;D.cam.x=x*20-640;D.cam.y=y*20-420;D.torches.add((y-3)*W+x-10)}""",
 'twist':"""()=>{const D=__DH;const a=(%s)(40);D.P1.hp=D.P1.maxHp=1e6;const h=D.owHazForce('erupt');D.tick(230);D.P1.inv=0;D.cam.x=D.P1.x-640;D.cam.y=D.P1.y-500}"""%STANDV,
 'magmaimp':"""()=>{const D=__DH;const a=(%s)();D.explored.fill(1);D.enemies.length=0;D.P1.x=a[0]*20+3;D.P1.y=(a[1]+1)*20-D.P1.h-1;D.P1.vx=D.P1.vy=0;D.P1.face=1;D.tick(2);D.P1.hp=D.P1.maxHp=1e6;
    const e=D.spawnAt('magmaimp',(a[0]+7)*20+10,(a[1]+1)*20-.5,{cave:true});const f=D.spawnAt('magmaimp',(a[0]+8)*20+10,(a[1]+1)*20-.5,{cave:true});D.SET.auto=false;e.atk=1;f.atk=9;
    for(let k=0;k<60&&!D.eshots.length;k++){D.P1.vx=0;D.tick(1)}D.tick(5);D.P1.inv=0;D.torches.add(a[1]*D.W+a[0]-2);D.torches.add(a[1]*D.W+a[0]+9);D.cam.x=D.P1.x-600;D.cam.y=D.P1.y-400}"""%POCKET,
 'ashgolem':"""()=>{const D=__DH;const a=(%s)();D.explored.fill(1);D.enemies.length=0;D.P1.x=a[0]*20+3;D.P1.y=(a[1]+1)*20-D.P1.h-1;D.P1.vx=D.P1.vy=0;D.P1.face=1;D.tick(2);D.P1.hp=D.P1.maxHp=1e6;
    const e=D.spawnAt('ashgolem',(a[0]+3)*20+10,(a[1]+1)*20-.5,{cave:true});D.SET.auto=false;e.atk=0;for(let k=0;k<40&&e.st!==1;k++){D.P1.vx=0;D.tick(1)}D.tick(8);e.flash=0;
    D.P1.inv=0;D.torches.add(a[1]*D.W+a[0]-2);D.torches.add(a[1]*D.W+a[0]+8);D.cam.x=D.P1.x-600;D.cam.y=D.P1.y-400}"""%POCKET,
 'ash':"""()=>{const D=__DH;(%s)(-14);D.P1.inv=1e9;D.owHazForce('ash');D.tick(120);D.P1.inv=0;D.TQ.length=0;D.cam.x=D.P1.x-640;D.cam.y=D.P1.y-520}"""%STANDV,
}
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        pg=await b.new_page(viewport={'width':1280,'height':720});errs=[];fails=[]
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        pg.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
        ev=pg.evaluate
        def check(name,ok,detail=''):
            d=json.dumps(detail,default=str) if not isinstance(detail,str) else detail
            if len(d)>700: d=d[:700]+'...'
            print(('ok   ' if ok else 'FAIL ')+name+(f' -> {d}' if detail!='' else ''))
            if not ok: fails.append(name)
        await pg.goto(GAME);await ev("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1')}");await pg.reload();await pg.wait_for_function("()=>!!window.__DH")

        # ---- tables ----
        r=await ev("""()=>{const D=__DH,w=D.OTHERW[2],E=D.EMBT;return{id:w.id,th:w.theme,grav:w.grav||1,haz:w.haz,mon:w.mon,loot:w.loot,build:typeof D.THEMES.ember.build,gen:typeof D.THEMES.ember.gen,key:D.owKey(2),
          mon2:D.OWMON.ember.map(m=>m.t),cap:D.OWMON.ember.find(m=>m.t==='ashgolem').cap,ai:D.OWMON.ember.map(m=>D.EDEF[m.t].ai).every(a=>D.OWAI[a]),ow:D.OWMON.ember.every(m=>D.EDEF[m.t].ow==='ember'),
          hz:!!D.OWHZ.erupt&&!!D.OWHZ.ash&&!D.OWHAZ.erupt.peace&&D.OWHAZ.ash.peace===1,L:D.OWLOOT.ember,
          thp:[[E.BASCOL,11],[E.CINDR,3],[E.MVEIN,3],[E.FBRICK,8],[E.FURN,8],[E.BRIDGE,8],[E.CRUST,10]].every(([t,h])=>D.THP[t]===D.THP[h]),art:Object.values(E).every(t=>D.TEX[t]&&D.TEX[t].length===4&&D.MM[t]&&D.PAL[t]),
          back:D.ISBACK[E.ANVIL]===1,glow:[E.MVEIN,E.FURN,E.CRUST].every(t=>D.TGL[t])}}""")
        check('Ember Wastes is world 2 (own generator, key ember:1, eruptions and ash storms, own monsters with their behaviour, the Ash Golem capped at 1, landmark loot rich in Iron and Crystal); new tiles 64-71 copy a home tile health, have art, glow',
              r['id']=='ember' and r['build']=='function' and r['gen']=='undefined' and r['key']=='ember:1' and r['haz']==['erupt','ash'] and r['mon']=='ember' and r['loot']=='ember' and r['grav']==1
              and r['mon2']==['magmaimp','ashgolem'] and r['cap']==1 and r['ai'] and r['ow'] and r['hz'] and r['L']['i']>=r['L']['c'] and r['L']['x']>=r['L']['c'] and r['thp'] and r['art'] and r['back'] and r['glow'],r)

        # ---- generator ----
        GEN="""()=>{const D=__DH,o=D.owGet(2).live,W=o.W,T=o.tiles,L=o.lava,E=D.EMBT,X=D.OWX[2],c={};for(const t of T)c[t]=(c[t]||0)+1;const cx=W>>1;
          const vol=X.vol.map(v=>{let lake=0;for(let x=v.x-2;x<=v.x+2;x++)if(L[o.surf[x]*W+x])lake++;let rimL=0,rimR=0;for(let x=v.x-v.hw;x<v.x;x++)rimL=Math.max(rimL,o.surf[v.x-v.hw]-o.surf[x]);
            let shaft=0;for(let y=v.top+4;y<v.top+30;y++){let q=0;for(let dx=-3;dx<=3;dx++)if(L[y*W+v.x+dx])q=1;shaft+=q}return{x:v.x,hw:v.hw,h:o.surf[v.x-v.hw]-v.top,lake,shaft}});
          const riv=X.riv.map(r=>{let lv=0,br=0;for(let x=r.x0;x<=r.x1;x++){if(L[(r.G+1)*W+x])lv++;if(T[r.G*W+x]===E.BRIDGE)br++}return{x0:r.x0,x1:r.x1,lv,br}});
          let bas=0;for(const [a,b] of X.bas)for(let x=a;x<=b;x++){let h=0;for(let y=o.surf[x];y<o.surf[x]+12&&T[y*W+x]===E.BASCOL;y++)h++;bas=Math.max(bas,h)}
          let spikes=0;for(let x=1;x<W-1;x++)if(T[(o.surf[x]-2)*W+x]===E.OBSID&&T[(o.surf[x]-1)*W+x]===E.OBSID)spikes++;
          let caveLava=0,lakes=0;for(let y=D.SURF+14;y<o.H-4;y++)for(let x=0;x<W;x++){const i=y*W+x;if(L[i]&&y>o.surf[x]+6){caveLava++;if(L[i-1]&&L[i+1]&&L[i+2]&&L[i-2])lakes++}}
          let hang=0;for(let i=0;i<T.length-W;i++)if(L[i]&&!T[i+W]&&!L[i+W])hang++;
          const lm=o.chests.filter(c=>c.lm);let fb=0;if(lm.length){const q=lm[0];for(let dy=-6;dy<=2;dy++)for(let dx=-12;dx<=6;dx++){const t=T[(q.ty+dy)*W+q.tx+dx];if(t===E.FBRICK||t===E.FURN)fb++}}
          return{vol,riv,bas,spikes,caveLava,lakes,hang,c:Object.fromEntries(Object.entries(E).map(([k,t])=>[k,c[t]||0])),lm:lm.length,lmd:lm.length?Math.abs(lm[0].tx-cx):-1,lmDeep:lm.length?lm[0].ty-o.surf[lm[0].tx+5]:-99,fb,ch:o.chests.length,fung:o.FUNGW,W}}"""
        await ev(SETUP,[4242,'cozy','m'])
        r=await ev(GEN)
        check('ember generator: volcano cones (10+ tiles tall) with a lava lake in the crater and a lava shaft under it',len(r['vol'])>=2 and all(v['h']>=8 and v['lake']>=3 and v['shaft']>=6 for v in r['vol']) and max(v['h'] for v in r['vol'])>=10,r['vol'])
        check('lava rivers on the surface in obsidian channels with obsidian bridges (the first one right of the portal); basalt columns; obsidian spikes',
              len(r['riv'])>=2 and all(v['lv']>=4 and v['br']>=4 for v in r['riv']) and r['riv'][0]['x0']==r['W']//2+19 and r['bas']>=4 and r['spikes']>=1,{k:r[k] for k in ['riv','bas','spikes']})
        check('underground: lava tubes and magma chambers with lava lakes, glowing magma veins and crusts; no lava hangs over open air; no Fungal Caves',
              r['caveLava']>200 and r['lakes']>40 and r['c']['MVEIN']>150 and r['c']['CRUST']>40 and r['hang']==0 and not r['fung'],{k:r[k] for k in ['caveLava','lakes','hang','c','fung']})
        check('the Ruined Forge: forge brick and a furnace, the landmark chest in the cellar under it, 40-60 tiles from the portal, plus normal chests',
              r['lm']==1 and r['c']['FBRICK']>=50 and r['c']['FURN']>=6 and r['c']['ANVIL']==1 and r['fb']>=20 and r['lmDeep']>=2 and 40<=r['lmd']<=60 and r['ch']>=8,r)
        r2=await ev("""()=>{const D=__DH,h=t=>{let s=7;for(let i=0;i<t.length;i++)s=(s*31+t[i])|0;return s};const ha=h(D.owGet(2).live.tiles);
          D.setModeRaw('menu');D.start(4243,'m');const hb=h(D.owGet(2).live.tiles);D.setModeRaw('menu');D.start(4242,'m');return{same:h(D.owGet(2).live.tiles)===ha,diff:hb!==ha}}""")
        check('the same world code builds the same Ember Wastes; another code builds another',r2['same'] and r2['diff'],r2)
        r=await ev("""(g)=>{const D=__DH,out={};for(const s of [11,77,123,999,31337,5,12]){D.setModeRaw('menu');D.start(s,['s','m','l'][s%3]);const q=(eval(g))();out[s]={lm:q.lm,vol:q.vol.length,riv:q.riv.length,w:q.W,hang:q.hang}}return out}""",GEN)
        check('every world size and code gets the forge, a volcano and lava rivers',all(v['lm']==1 and v['vol']>=1 and v['riv']>=1 and v['hang']==0 for v in r.values()),r)

        # ---- lava, forge chest ----
        await ev(SETUP,[4242,'cozy','m']);await ev(GO)
        r=await ev("""()=>{const D=__DH,X=D.OWX[2],v=X.riv[0];D.P1.hp=D.P1.maxHp=1000;D.P1.inv=0;D.P1.x=(v.x0+1)*20+3;D.P1.y=(v.G+1)*20-D.P1.h+6;D.P1.vx=D.P1.vy=0;const h0=D.P1.hp;D.tick(2);return{hurt:h0-D.P1.hp}}""")
        check('lava hurts a player as at home',r['hurt']>0,r)
        r=await ev("""()=>{const D=__DH,c=D.chests.find(c=>c.lm);D.P1.x=c.tx*20;D.P1.y=c.ty*20-D.P1.h+19;D.P1.vx=D.P1.vy=0;D.tick(2);const dn=D.drops.length;D.openChest(c);
          const add=D.drops.slice(dn),k={};for(const d of add)k[d.k]=(k[d.k]||0)+1;D.tick(10);return{open:c.open,k,ban:document.getElementById('banner').textContent,want:D.T('ow_lm_ember'),L:D.OWLOOT.ember}}""")
        check('the forge cellar chest drops the OWLOOT.ember reward and names the Ruined Forge',r['open'] and r['k']==r['L'] and r['want'] in r['ban'],r)

        # ---- eruptions ----
        await ev(SETUP,[4242,'cozy','m']);await ev(GO)
        r=await ev("""(st)=>{const D=__DH;(%s)(40);D.SET.shake=true;D.SET.shk=1;D.P1.hp=D.P1.maxHp=1e6;D.TQ.length=0;const h=D.owHazForce('erupt');let sk=0,warnB=0;
          for(let k=0;k<80;k++){D.P1.inv=0;D.tick(1);sk=Math.max(sk,D.S.shake);if(k<75&&(h.b||[]).length)warnB++}const w=sk;
          let hp0=D.P1.hp,maxB=0,minH=hp0;for(let k=0;k<300;k++){D.P1.inv=0;D.tick(1);minH=Math.min(minH,D.P1.hp);maxB=Math.max(maxB,(h.b||[]).length)}
          const toast=[...D.TQ,document.getElementById('toast').textContent].join('|').includes(D.T('hz_erupt'));return{w,warnB,nb:h.nb|0,maxB,fires:h.fires|0,hits:h.hits|0,hurt:hp0-minH,toast,on:D.owHazOn('erupt'),dur:D.OWHAZ.erupt.dur}}"""%STANDV)
        check('eruption: a rumble with screen shake first (no bombs while it warns), then lava bombs fly, land, hurt the player and set the ground burning; a toast says so',
              r['w']>0 and r['warnB']==0 and r['nb']>=5 and r['fires']>=2 and r['hits']>=1 and r['hurt']>0 and r['toast'],r)
        r=await ev("""(st)=>{const D=__DH,h=D.OWH.l.find(q=>q.k==='erupt');h.on=false;h.t=999;h.b=[];h.fl=[];D.P1.hp=D.P1.maxHp=1e6;(%s)(-30);const x=Math.floor((D.P1.x+7)/20),y=Math.floor((D.P1.y+D.P1.h-1)/20);h.fl.push({x,y,t:3});h.fh=0;
          const h0=D.P1.hp;for(let k=0;k<20;k++){D.P1.inv=0;D.P1.vx=0;D.tick(1)}const hurt=h0-D.P1.hp,fh=h.fh;h.on=false;h.t=999;h.b=[];for(let k=0;k<130;k++)D.tick(1);return{hurt,fh,left:h.fl.length}}"""%STANDV)
        check('burning ground hurts on touch (OWHAZ.erupt.fdmg) and dies out after OWHAZ.erupt.burn s',r['hurt']>0 and r['fh']>=1 and r['left']==0,r)
        r=await ev("""()=>{const D=__DH;D.SET.shake=false;D.S.shake=0;D.OWH.l.length=0;const h=D.owHazForce('erupt');let sk=0;for(let k=0;k<60;k++){D.tick(1);sk=Math.max(sk,D.S.shake)}D.SET.shake=true;D.OWH.l.length=0;return{sk}}""")
        check('the eruption shake follows the shake setting (off = no shake)',r['sk']==0,r)
        r=await ev("""()=>{const D=__DH,W=D.W;D.OWH.l.length=0;D.P1.hp=D.P1.maxHp=1e6;let tx=(W>>1)+30,ty=D.surf[tx]+20;for(let y=ty-2;y<=ty;y++)for(let x=tx-1;x<=tx+1;x++){D.tiles[y*W+x]=0;D.lava[y*W+x]=0;D.markDirty(x,y)}
          D.P1.x=tx*20+3;D.P1.y=(ty+1)*20-D.P1.h-1;D.P1.vx=D.P1.vy=0;const h=D.owHazForce('erupt');const h0=D.P1.hp;for(let k=0;k<300;k++){D.P1.inv=0;D.P1.vx=0;D.tick(1)}return{nb:h.nb|0,hurt:h0-D.P1.hp}}""")
        check('deep underground the eruption cannot reach you',r['nb']==0 and r['hurt']==0,r)

        # ---- ash storm ----
        await ev(SETUP,[4242,'cozy','m']);await ev(GO)
        lum="""()=>{const D=__DH;D.setModeRaw('play');D.render();const c=document.getElementById('game'),g=document.createElement('canvas');g.width=160;g.height=100;const x=g.getContext('2d');x.drawImage(c,0,0,160,100);const d=x.getImageData(0,0,160,100).data;let s=0;for(let i=0;i<d.length;i+=4)s+=d[i]*.3+d[i+1]*.59+d[i+2]*.11;return s/(d.length/4)}"""
        await ev("(st)=>{(%s)(-14);__DH.P1.inv=1e9}"%STANDV)
        l0=await ev(lum)
        r=await ev("""()=>{const D=__DH;D.TQ.length=0;const h=D.owHazForce('ash');D.tick(120);return{f:h.f,on:D.owHazOn('ash'),toast:[...D.TQ,document.getElementById('toast').textContent].join('|').includes(D.T('hz_ash'))}}""")
        l1=await ev(lum)
        await ev("()=>{const D=__DH,h=D.OWH.l.find(q=>q.k==='ash');h.on=false;h.t=999;D.tick(120)}")
        l2=await ev(lum)
        check('ash storm: fades in, darkens the view, a toast says so, and clears again',r['on'] and r['f']==1 and r['toast'] and l1<l0*.85 and l2>l1*1.1,{**r,'lum':[round(l0,1),round(l1,1),round(l2,1)]})
        await ev(SETUP,[4242,'cozy','m'])
        r=await ev("""()=>{const D=__DH;D.S.peace=true;D.S.day=10;D.tick(75);D.owTravel(2);D.setModeRaw('play');D.enemies.length=0;for(let k=0;k<30;k++){D.S.caveT=0;D.tick(5)}const n=D.enemies.length;
          const ks=new Set();for(let d=1;d<=80;d++){D.S.day=d;for(const h of D.owHazNew(2).l)ks.add(h.k)}D.owHome('quiet');D.S.peace=false;return{n,ks:[...ks]}}""")
        check('Peaceful: no ember monsters and no eruptions, but ash storms still come on some days',r['n']==0 and r['ks']==['ash'],r)

        # ---- monsters ----
        await ev(SETUP,[4242,'cozy','m']);await ev(GO)
        r=await ev("""(pk)=>{const D=__DH;const a=(%s)();D.SET.auto=false;D.P1.hp=D.P1.maxHp=100000;D.P1.inv=0;D.enemies.length=0;D.eshots.length=0;D.P1.x=a[0]*20+3;D.P1.y=(a[1]+1)*20-D.P1.h-1;D.P1.vx=D.P1.vy=0;D.tick(3);
          const e=D.spawnAt('magmaimp',(a[0]+7)*20+10,(a[1]+1)*20-.5,{cave:true});e.atk=0;const h0=D.P1.hp;let arc=0,shots=0,air=0;
          for(let k=0;k<150;k++){D.P1.vx=0;D.P1.inv=0;D.tick(1);for(const s of D.eshots){if(s.g>0)arc=1;shots=Math.max(shots,D.eshots.length)}if(!e.onGround)air++}
          return{arc,shots,air,hurt:h0-D.P1.hp,d:Math.abs(D.P1.x-e.x)/20}}"""%POCKET)
        check('Magma Imp: hops about, lobs fireballs on an arc that hurt the player',r['arc'] and r['shots']>=1 and r['air']>10 and r['hurt']>0,r)
        r=await ev("""(pk)=>{const D=__DH;const a=(%s)();D.SET.auto=false;D.P1.hp=D.P1.maxHp=100000;D.P1.inv=0;D.enemies.length=0;D.eshots.length=0;D.P1.x=a[0]*20+3;D.P1.y=(a[1]+1)*20-D.P1.h-1;D.P1.vx=D.P1.vy=0;D.tick(3);
          const e=D.spawnAt('ashgolem',(a[0]+5)*20+10,(a[1]+1)*20-.5,{cave:true});e.atk=0;const h0=D.P1.hp;let wind=0,hpE=e.hp;
          for(let k=0;k<120;k++){D.P1.vx=0;D.P1.inv=0;D.tick(1);if(e.st===1)wind++}const hurt=h0-D.P1.hp;
          return{wind,hits:e.hits|0,hurt,big:e.w>=D.P1.w*1.5,hp:hpE,imp:D.EDEF.magmaimp.hp}}"""%POCKET)
        check('Ash Golem: bigger and much tougher than the imp, winds up (fists raised) and slams the ground, hurting the player',r['wind']>3 and r['hits']>=1 and r['hurt']>0 and r['big'] and r['hp']>r['imp']*4,r)
        r=await ev("""()=>{const D=__DH;D.SET.auto=true;const k0={i:D.mbKills('magmaimp'),g:D.mbKills('ashgolem')},o0=Object.assign({},D.S.ore);D.enemies.length=0;const a=D.owSpawn('magmaimp',D.P1,2),b=D.owSpawn('ashgolem',D.P1,1);
          for(const e of [...D.enemies])D.hurtEnemy(e,1e6);for(let k=0;k<60;k++){for(const d of D.drops){d.x=D.P1.x+7;d.y=D.P1.y+10}D.tick(1)}const o1=D.S.ore;
          return{n:[a.length,b.length],k0,k1:{i:D.mbKills('magmaimp'),g:D.mbKills('ashgolem')},left:D.enemies.filter(e=>!e.dead).length,ore:['c','i','x'].reduce((s,k)=>s+(o1[k]-o0[k]),0)}}""")
        check('both ember monsters die and count in the Monster Book; the golem drops extra ore',r['n']==[2,1] and r['k1']['i']>=r['k0']['i']+2 and r['k1']['g']>=r['k0']['g']+1 and r['left']==0 and r['ore']>=6,r)
        r=await ev("""()=>{const D=__DH;D.enemies.length=0;D.P1.inv=1e9;D.P1.hp=D.P1.maxHp=1e9;const seen=new Set();let mx=0,gol=0;D.OTHERW[2].max0=D.OTHERW[2].max;
          for(let k=0;k<120;k++){D.S.caveT=0;D.tick(5);for(const e of D.enemies)seen.add(e.type);mx=Math.max(mx,D.enemies.filter(e=>!e.dead).length);gol=Math.max(gol,D.enemies.filter(e=>!e.dead&&e.type==='ashgolem').length)}
          return{seen:[...seen],mx,gol,max:D.OTHERW[2].max}}""")
        check('by day the Ember Wastes spawn their own monsters only, never more than OTHERW.max at once and never two Ash Golems',set(r['seen'])<={'magmaimp','ashgolem'} and len(r['seen'])>=1 and r['mx']<=r['max'] and r['gol']<=1,r)
        # walkers never wade into a lava river: player across the widest river, golem and imp on the near bank (they stop at it)
        r=await ev("""()=>{const D=__DH,W=D.W,X=D.OWX[2];const rv=X.riv.slice().sort((p,q)=>(q.x1-q.x0)-(p.x1-p.x0))[0],px=rv.x1+4,mx=rv.x0-4,out=[];D.P1.inv=1e9;D.P1.hp=D.P1.maxHp=1e9;const au=D.SET.auto;D.SET.auto=false;D.S.caveT=1e9;
          for(const t of ['ashgolem','magmaimp']){D.enemies.length=0;const e=D.spawnAt(t,mx*20+10,D.topSolid(mx)*20-.5,{cave:true});let inl=0;
            for(let i=0;i<450;i++){D.P1.vx=0;D.P1.x=px*20;D.P1.y=(D.topSolid(px)-2)*20;D.tick(1);const tx=Math.floor((e.x+e.w/2)/20),ty=Math.floor((e.y+e.h-2)/20);if(D.lava[ty*W+tx])inl++}
            out.push({t,inl,dead:!!e.dead,x:Math.round(e.x/20)})}
          // one pushed into the lava anyway gets out of it (removed, no loot) instead of blocking the golem cap for good
          D.enemies.length=0;const g=D.spawnAt('ashgolem',(rv.x0+2)*20,(rv.G+1)*20,{cave:true});g.y=(rv.G+3)*20-g.h;for(let i=0;i<90;i++){D.P1.x=px*20;D.tick(1)}
          D.SET.auto=au;D.enemies.length=0;return{w:rv.x1-rv.x0+1,out,stuck:!g.dead}}""")
        check('Ash Golem and Magma Imp stop at a lava river instead of walking in (widest river, 15 s); one pushed into lava is removed',all(o['inl']==0 for o in r['out']) and not r['stuck'],r)
        r=await ev("""()=>{const D=__DH;D.owHome('quiet');D.setModeRaw('play');D.enemies.length=0;const seen=new Set();for(let k=0;k<40;k++){D.S.caveT=0;D.tick(5);for(const e of D.enemies)seen.add(e.type)}
          let wav=new Set();for(let n=1;n<=60;n++)for(const k in D.waveFor(n))if(D.waveFor(n)[k]>0)wav.add(k);D.setModeRaw('paused');return{seen:[...seen],wav:[...wav]}}""")
        check('never at home: no Magma Imp or Ash Golem by day or in any night wave (1-60)',not ({'magmaimp','ashgolem'}&set(r['seen'])) and not ({'magmaimp','ashgolem'}&set(r['wav'])),r)
        r=await ev("""()=>{const D=__DH;D.setModeRaw('menu');D.openMBook('menu');const ids=[...document.querySelectorAll('[data-mb]')].map(e=>e.dataset.mb);
          return{n:D.MB_ORDER.length,ids:ids.length,has:ids.includes('magmaimp')&&ids.includes('ashgolem'),ti:D.MB_TR.magmaimp,tg:D.MB_TR.ashgolem,txt:['d_e_magmaimp','te_magmaimp','d_e_ashgolem','te_ashgolem','bt_slam'].every(k=>D.T(k)!==k)}}""")
        await ev("()=>{__DH.closeMBook&&__DH.closeMBook()}")
        check('Monster Book lists the Magma Imp (fire, ranged) and the Ash Golem (slam, tough) with texts',r['has'] and r['ids']==r['n'] and 'fire' in r['ti'] and 'slam' in r['tg'] and 'tank' in r['tg'] and r['txt'],r)

        # ---- save ----
        await ev(SETUP,[4242,'cozy','m'])
        r=await ev("""()=>{const D=__DH;D.S.day=10;D.tick(75);D.owTravel(2);D.setModeRaw('play');const i=D.tiles.indexOf(D.EMBT.BRIDGE);D.tiles[i]=0;const c=D.chests.find(c=>c.lm);D.openChest(c);D.tick(5);D.owHome('quiet');D.setModeRaw('play');
          D.save();const raw=JSON.parse(localStorage.getItem('deephold_save'));const g=raw.S.ow[2]&&raw.S.ow[2].g;D.setModeRaw('menu');D.load('cz');D.setModeRaw('play');D.S.day=10;D.owTravel(2);D.setModeRaw('play');
          const kept=D.tiles[i]===0,open=D.chests.find(c=>c.lm).open;D.owHome('quiet');
          const e=JSON.parse(JSON.stringify(raw));e.S.ow[2].g='ember:0';localStorage.setItem('deephold_save',JSON.stringify(e));D.setModeRaw('menu');D.load('cz');D.setModeRaw('play');const old=D.S.ow[2]||null;
          const e2=JSON.parse(JSON.stringify(raw));delete e2.S.ow[2].g;localStorage.setItem('deephold_save',JSON.stringify(e2));D.setModeRaw('menu');D.load('cz');D.setModeRaw('play');const v18=D.S.ow[2]||null;
          return{g,kept,open,old,v18}}""")
        check('save: ember changes (a broken bridge, the opened forge chest) are kept under key ember:1; a world from the old ember generator (ember:0, or a v1.8 save with no key) is dropped',r['g']=='ember:1' and r['kept'] and r['open'] and r['old'] is None and r['v18'] is None,r)
        await ev("()=>{__DH.setModeRaw('menu');localStorage.removeItem('deephold_save')}")

        # ---- frame time ----
        await ev(SETUP,[4242,'cozy','m'])
        ft=await ev("""(st)=>{const D=__DH;D.S.day=10;D.tick(75);const out={};const run=k=>{D.setModeRaw('play');D.P1.inv=1e9;D.tick(20);let best=1e9;for(let r=0;r<3;r++){const t0=performance.now();for(let i=0;i<60;i++){D.tick(1);D.render()}best=Math.min(best,(performance.now()-t0)/60)}out[k]=+best.toFixed(2)};
          run('home');D.owTravel(2);D.S.caveT=0;run('ember');const v=D.OWX[2].vol[0];D.P1.x=(v.x+v.hw+2)*20;D.P1.y=(D.topSolid(v.x+v.hw+2)-2)*20;run('ember_volcano');(%s)(40);D.owHazForce('erupt');D.tick(100);run('ember_erupt');D.owHazForce('ash');run('ember_ash');D.owHome('quiet');D.setModeRaw('paused');return out}"""%STANDV)
        print('     frame time (update+render, ms, best of 3):',ft)
        check('frame time in the Ember Wastes (volcano, eruption, ash storm) stays within 2x home or under 20 ms (headless software rendering swings about 3 ms between runs; best of 3)',all(ft[k]<max(20,ft['home']*2) for k in ['ember','ember_volcano','ember_erupt','ember_ash']),ft)

        # ---- screenshots (1280x800, dpr 2) ----
        ctx=await b.new_context(viewport={'width':1280,'height':800},device_scale_factor=2);sp=await ctx.new_page();sp.on('pageerror',lambda e: errs.append('PAGEERROR (shots): '+str(e)))
        await sp.goto(GAME);await sp.evaluate("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1')}");await sp.reload();await sp.wait_for_function("()=>!!window.__DH")
        await sp.evaluate(SETUP,[4242,'cozy','m']);await sp.evaluate(GO)
        shots=[]
        for v,js in VIEWS.items():
            await sp.evaluate("()=>{const D=__DH;D.setModeRaw('play');D.S.caveT=1e9;D.TQ.length=0;const t=document.getElementById('toast');t&&t.classList.remove('show');const bn=document.getElementById('banner');bn&&bn.classList.remove('show')}")
            await sp.evaluate(js)
            await sp.evaluate("()=>{const D=__DH;D.tick(1);D.P1.inv=0;D.render();D.setModeRaw('paused')}");await sp.wait_for_timeout(250)
            f=OUT/f'ow2_ember_{v}.png';await sp.screenshot(path=str(f));shots.append(f.name)
            await sp.evaluate("()=>{const D=__DH;D.SET.auto=true;D.P1.hp=D.P1.maxHp=100;D.enemies.length=0;D.eshots.length=0;D.parts.length=0;if(D.OWH)D.OWH.l.length=0}")
        check('screenshots saved (1280x800 at dpr 2): '+', '.join(shots),len(shots)==len(VIEWS))
        await sp.evaluate("()=>{__DH.setModeRaw('menu');localStorage.clear()}");await ctx.close()

        # ---- 8 languages fit at 844x390 and 1280x800 ----
        for vp in [(844,390),(1280,800)]:
            await pg.set_viewport_size({'width':vp[0],'height':vp[1]});await pg.wait_for_timeout(150)
            await ev(SETUP,[44,'cozy','m']);await ev("()=>{const D=__DH;D.S.day=10;D.tick(75)}")
            res={}
            for lg in ['en','id','es','zh','pt','ru','de','ja']:
                res[lg]=await ev("""(lg)=>{const D=__DH;D.setLang(lg);D.setModeRaw('play');D.openPortal();const sh=document.querySelector('#portal .sheet'),W=innerWidth,bad=[];
                  for(const e of sh.querySelectorAll('[data-ow="2"],[data-ow="2"] *'))if(e.scrollWidth>e.clientWidth+2&&getComputedStyle(e).overflowX!=='visible')bad.push('cut:'+(e.className||e.tagName));
                  if(!sh.textContent.includes(D.T('ow_n_ember')))bad.push('name');if(!sh.textContent.includes(D.T('ow_d_ember')))bad.push('desc');D.closePortal();
                  for(const k of ['hz_erupt','hz_ash']){const t=document.getElementById('toast');t.textContent=D.T(k);const q=t.getBoundingClientRect();if(q.right>W+1||q.left<-1)bad.push('toast '+k);if(/\\{K_/.test(D.T(k)))bad.push('key '+k)}
                  D.banner(D.T('ow_lm_ember'),'+14 x','teal');const bn=document.getElementById('banner').getBoundingClientRect();if(bn.right>W+1||bn.left<-1)bad.push('banner');
                  for(const k of ['ow_d_ember','ow_lm_ember','hz_erupt','hz_ash','ow_ly_ember_0','ow_ly_ember_1','ow_ly_ember_2','ow_ly_ember_3','ow_ly_ember_4','d_e_magmaimp','d_e_ashgolem','te_magmaimp','te_ashgolem','bt_slam'])if(D.T(k)===k||!D.T(k))bad.push('missing '+k);
                  if(lg!=='en'&&lg!=='id'&&(D.eName('magmaimp')==='Magma Imp'||D.eName('ashgolem')==='Ash Golem'))bad.push('name not translated');if(lg==='id'&&D.eName('magmaimp')!=='Magma Imp')bad.push('id keeps English names');return bad}""",lg)
            check(f'Ember Wastes texts in 8 languages fit the portal screen, toasts and banner at {vp[0]}x{vp[1]}',all(not v for v in res.values()),{k:v for k,v in res.items() if v})
        await ev("()=>{__DH.setLang('en');__DH.setModeRaw('menu');localStorage.removeItem('deephold_save')}")
        await pg.wait_for_timeout(300);await b.close()
        print(len(errs),'page error(s)');[print(e) for e in errs[:10]]
        print('NO ERRORS' if not fails and not errs else 'FAILED: '+str(fails))
        if fails or errs: sys.exit(1)
asyncio.run(main())
