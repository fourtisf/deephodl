import os,sys,pathlib,json,time
CHROME=os.environ.get("CHROME") or None
OUT=pathlib.Path(__file__).resolve().parent/"out";OUT.mkdir(exist_ok=True)
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# v1.8 other worlds, part 2: the shared world framework (a generator per world built from scratch (THEMES[t].build), gravity per
# world (OTHERW.grav, gMul()), hazards rolled per day from the world seed (OWHAZ, owHazDay()), a landmark with its own chest
# (owStamp() 'C', OWLOOT), own monsters (OWMON, EDEF.ow, OWAI) and the save rule that drops a world made by an old generator
# (owKey(), owFix())) and the Crystal Wilds that replaced the Crystal Desert: crystal spires, floating islands, geodes, the Prism
# Shrine, low gravity, shard rain, Shard Mites and Prism Wisps. Screenshots: tests/out/ow2_crystal_*.png (1280x800, dpr 2).
# Note: __DH.tick(n) runs n frames of 1/30 s.
SETUP="""(a)=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode=a[1]||'cozy';D.META.sel.diff=0;D.META.sel.curses=[];D.META.sel.char='miner';D.META.sel.coop=0;D.start(a[0],a[2]||'m');D.setModeRaw('play');D.S.tip=null;D.S.tut=-1;
  D.enemies.length=0;D.S.spawnQ=[];D.S.caveT=1e9;D.S.phase='day';D.TQ.length=0;D.turrets.length=0;return D.W}"""
GO="""()=>{const D=__DH;D.S.day=10;D.tick(75);D.owTravel(0);D.setModeRaw('play');D.S.caveT=1e9;D.enemies.length=0;D.OWH.l.length=0;D.TQ.length=0;return D.AWAY&&D.AWAY.n}"""
# stand player 1 on open ground with nothing overhead, x tiles right of the return portal
STAND="""(dx,w)=>{w=w||2;const D=__DH,W=D.W,x0=D.S.portal?D.S.portal.x+dx:(W>>1)+dx;const good=x=>{const g=D.topSolid(x);for(let k=-w;k<=w;k++){const t=D.topSolid(x+k);if(Math.abs(t-g)>(w>3?1:0)||t!==D.surf[x+k])return false}return true};
  let x=-1;for(let q=0;q<W&&x<0;q++)for(const c of [x0+q,x0-q])if(c>w+3&&c<W-w-3&&good(c)){x=c;break}if(x<0)x=x0;
  const g=D.topSolid(x);D.P1.x=x*20+3;D.P1.y=g*20-D.P1.h-1;D.P1.vx=D.P1.vy=0;D.tick(3);return{x,g,on:D.P1.onGround}}"""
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
        r=await ev("""()=>{const D=__DH,w=D.OTHERW[0];return{id:w.id,th:w.theme,grav:w.grav,haz:w.haz,mon:w.mon,loot:w.loot,build:typeof D.THEMES.crystal.build,desert:!!D.THEMES.desert,
          mon2:D.OWMON.crystal.map(m=>m.t),ai:D.OWMON.crystal.map(m=>D.EDEF[m.t].ai).every(a=>D.OWAI[a]),ow:D.OWMON.crystal.every(m=>D.EDEF[m.t].ow==='crystal'),hz:Object.keys(D.OWHZ),key:D.owKey(0),old:D.OW_OLD||null}}""")
        check('Crystal Wilds is world 0 (id crystal, own generator, gravity .6, shard rain, own monsters with their behaviour, landmark loot); the Crystal Desert is gone',
              r['id']=='crystal' and r['th']=='crystal' and r['grav']==.6 and r['haz']==['shards'] and r['mon']=='crystal' and r['loot']=='crystal' and r['build']=='function' and not r['desert']
              and r['mon2']==['shardmite','prismwisp'] and r['ai'] and r['ow'] and 'shards' in r['hz'] and r['key']=='crystal:1',r)

        # ---- generator ----
        await ev(SETUP,[4242,'cozy','m'])
        r=await ev("""()=>{const D=__DH,o=D.owGet(0).live,W=o.W,H=o.H,T=o.tiles,S0=D.SURF;let spire=0,isl=0,islC=0,geo=0,gcry=0,pb=0,glass=0,air=0,cols=new Set();
          for(let x=0;x<W;x++)for(let y=0;y<o.surf[x];y++){const t=T[y*W+x];if(t===44){spire++;cols.add(x)}if(t===41&&y<o.surf[x]-5&&!T[(y+1)*W+x]&&!T[(y+2)*W+x])isl++;if(t===41&&y<o.surf[x]-5)islC++;if(t===47)pb++}
          for(let i=0;i<T.length;i++){if(T[i]===45)geo++;if(T[i]===6){const x=i%W,y=(i/W)|0;if(y>o.surf[x]+10&&(!T[i-1]||!T[i+1]||!T[i-W]||!T[i+W]))gcry++}if(T[i]===38)glass++}
          const lm=o.chests.filter(c=>c.lm),ch=o.chests.length;let roof=0;if(lm.length){const c=lm[0];for(let y=c.ty-1;y>c.ty-8;y--)if(T[y*W+c.tx]===47)roof++}
          let mx=0;for(let x=0;x<W;x++)mx=Math.max(mx,o.surf[x]-D.topSolid?0:0);
          const p=D.S.portal||{x:W>>1};return{spire,cols:cols.size,isl,islC,geo,gcry,pb,glass,lm:lm.length,lmd:lm.length?Math.abs(lm[0].tx-p.x):-1,roof,ch,W,H}}""")
        check('Crystal Wilds generator: crystal spires standing above the ground, floating islands in the sky, geodes lined with Crystal, glass rock in the Rift layer',
              r['spire']>150 and r['cols']>=12 and r['islC']>=30 and r['geo']>500 and r['gcry']>150 and r['glass']>2000,r)
        check('the Prism Shrine: one landmark chest under a brick roof, 30-55 tiles from the portal, plus normal chests in the world',r['lm']==1 and r['pb']>15 and r['roof']>=2 and 30<=r['lmd']<=55 and r['ch']>=6,r)
        r2=await ev("""()=>{const D=__DH,a=D.owGet(0).live.tiles;const h=t=>{let s=7;for(let i=0;i<t.length;i++)s=(s*31+t[i])|0;return s};const ha=h(a);
          D.setModeRaw('menu');D.start(4243,'m');const hb=h(D.owGet(0).live.tiles);D.setModeRaw('menu');D.start(4242,'m');return{same:h(D.owGet(0).live.tiles)===ha,diff:hb!==ha}}""")
        check('the same world code builds the same Crystal Wilds; another code builds another',r2['same'] and r2['diff'],r2)

        # ---- landmark chest ----
        await ev(SETUP,[4242,'cozy','m']);await ev(GO)
        r=await ev("""()=>{const D=__DH,c=D.chests.find(c=>c.lm);D.P1.x=c.tx*20;D.P1.y=c.ty*20-D.P1.h+19;D.P1.vx=D.P1.vy=0;D.tick(2);const o0={...D.S.ore},dn=D.drops.length,ch0=D.S.chestsOpened||0;D.openChest(c);
          const add=D.drops.slice(dn),k={};for(const d of add)k[d.k]=(k[d.k]||0)+1;D.tick(150);const o1=D.S.ore;return{open:c.open,k,ban:document.getElementById('banner').textContent,want:D.T('ow_lm_crystal'),
          gx:o1.x-o0.x,gi:o1.i-o0.i,gc:o1.c-o0.c,ch:(D.S.chestsOpened||0)-ch0,L:D.OWLOOT.crystal}}""")
        check('the Prism Shrine chest drops the OWLOOT.crystal reward (Crystal, Iron, Copper), names the shrine on a banner and is picked up',
              r['open'] and r['k']==r['L'] and r['want'] in r['ban'] and r['gx']>=r['L']['x']-1 and r['gi']>=r['L']['i']-1 and r['ch']==1,r)
        r=await ev("""()=>{const D=__DH;D.owStore&&D.owStore(0);D.owHome('quiet');D.owTravel(0);D.setModeRaw('play');const c=D.chests.find(c=>c.lm);return{open:c.open}}""")
        check('the opened shrine chest stays open on the next visit',r['open'],r)
        # a save right after opening a landmark chest (drops still in the air) keeps the loot: drops in flight count as collected
        r=await ev("""()=>{const D=__DH;D.owHome('quiet');D.setModeRaw('play');D.owTravel(1);D.setModeRaw('play');const c=D.chests.find(c=>c.lm);const o0={...D.S.ore};D.openChest(c);D.tick(3);
          const fly=D.drops.filter(d=>!d.got).length;D.save();D.setModeRaw('menu');D.load('cz');D.setModeRaw('play');const o1={...D.S.ore},L=D.OWLOOT.jungle;
          D.owTravel(1);D.setModeRaw('play');const op=D.chests.find(c=>c.lm).open;D.owHome('quiet');D.setModeRaw('menu');localStorage.removeItem('deephold_save');
          return{fly,op,d:{c:o1.c-o0.c,i:o1.i-o0.i,x:o1.x-o0.x},L}}""")
        check('saving while landmark-chest drops are still in the air keeps the loot (chest saved open and ore credited)',r['fly']>0 and r['op'] and all(r['d'][k]>=r['L'][k] for k in r['L']),r)
        # ---- each world's own ore mix near the surface (OWORE), not the home copper band ----
        r=await ev("""()=>{const D=__DH,out={};for(const s of [4242,77]){D.setModeRaw('menu');D.META.sel.mode='cozy';D.start(s,'m');D.setModeRaw('play');D.S.day=10;D.tick(5);
          for(let n=0;n<3;n++){if(D.AWAY)D.owHome('quiet');D.owTravel(n);const T=D.tiles,W=D.W,c={c:0,i:0,x:0};for(let y=D.SURF;y<D.SURF+20;y++)for(let x=0;x<W;x++){const t=T[y*W+x];if(t===4)c.c++;else if(t===5)c.i++;else if(t===6)c.x++}
           (out[s]=out[s]||[]).push(c)}D.owHome('quiet')}D.setModeRaw('menu');return out}""")
        ok=all(v[0]['x']>v[0]['c'] and v[2]['i']+v[2]['x']>v[2]['c'] and v[2]['i']>v[2]['c'] and v[1]['c']>0 and v[1]['i']>=20 for v in r.values())
        check('near the surface each world has its own ore: mostly Crystal in the Crystal Wilds, Iron and Crystal over Copper in the Ember Wastes, Copper and Iron in the jungle',ok,r)
        r=await ev("""()=>{const D=__DH,o={};for(const lg of ['en','id','es','zh','pt','ru','de','ja']){D.setLang(lg);o[lg]=[D.T('ow_n_crystal'),D.T('ow_n_ember')]}D.setLang('en');return o}""")
        def shared(a,b):
            import re
            wa=set(re.findall(r'\w{3,}',a.lower()));wb=set(re.findall(r'\w{3,}',b.lower()))
            return bool(wa&wb) or (a[-2:]==b[-2:] and not a.isascii())
        check('the Crystal Wilds and the Ember Wastes never share their place word (no "wasteland" for the Crystal Wilds) in any language',not any(shared(a,b) for a,b in r.values()),r)

        # ---- low gravity ----
        APEX="""(dx)=>{const D=__DH;D.P1.inv=1e9;const st=(%s)(dx);D.P1.vy=-490;D.P1.onGround=false;D.P1.jumpHeld=true;const y0=D.P1.y;let top=y0,f=0;D.keys[D.KB.jump]=true;
          for(;f<120;f++){D.P1.fuel=0;D.tick(1);top=Math.min(top,D.P1.y);if(D.P1.vy>0&&f>2)break}D.keys[D.KB.jump]=false;return{h:(y0-top)/20,g:D.gMul(),st}}"""%STAND
        await ev(SETUP,[4242,'cozy','m'])
        home=await ev(APEX,30)
        await ev(GO)
        away=await ev(APEX,8)
        await ev("()=>{const D=__DH;D.owHome('quiet');D.setModeRaw('play')}")
        back=await ev(APEX,30)
        await ev("()=>{const D=__DH;D.S.day=10;D.owTravel(1);D.setModeRaw('play')}")
        jg=await ev("()=>__DH.gMul()");await ev("()=>{const D=__DH;D.owHome('quiet');D.setModeRaw('play')}")
        check('low gravity only in the Crystal Wilds: the same jump goes about 1/0.6 as high there; home (before and after) and the jungle keep normal gravity',
              home['g']==1 and away['g']==.6 and back['g']==1 and jg==1 and 1.45<away['h']/home['h']<1.9 and abs(back['h']-home['h'])<.3,{'home':home,'away':away,'back':back,'jungle':jg})
        r=await ev("""()=>{const D=__DH;D.owTravel(0);D.setModeRaw('play');const x=D.P1.x+60,y=D.P1.y-200;D.drops.length=0;D.drops.push({x,y,vx:0,vy:0,k:'c',t:0});D.tick(10);const a=D.drops[0]?D.drops[0].vy:null;
          D.owHome('quiet');D.setModeRaw('play');D.drops.length=0;D.drops.push({x:D.P1.x+60,y:D.P1.y-200,vx:0,vy:0,k:'c',t:0});D.tick(10);const h=D.drops[0]?D.drops[0].vy:null;D.drops.length=0;return{a,h}}""")
        check('drops fall slower there too',r['a'] is not None and r['h'] is not None and r['a']<r['h']*.75,r)

        # ---- shard rain ----
        r=await ev("""()=>{const D=__DH,out={};let days=0,on=0;for(let d=1;d<=200;d++){days++;if(D.owHazDay(0,d).includes('shards'))on++}out.share=on/days;out.j=D.owHazDay(2,5).length;out.jl=[...Array(40)].flatMap((_,d)=>D.owHazDay(2,d+1));
          out.same=JSON.stringify(D.owHazDay(0,17))===JSON.stringify(D.owHazDay(0,17));return out}""")
        check('shard rain is rolled per day from the world seed (about OWHAZ.shards.p of the days, the same answer for the same day); the Ember Wastes roll their own (eruptions, ash storms)',.3<r['share']<.6 and r['same'] and all(k in ('erupt','ash') for k in r['jl']),r)
        await ev(GO)
        r=await ev("""(st)=>{const D=__DH;const s=(%s)(10,3);D.P1.hp=D.P1.maxHp=100000;D.P1.inv=0;D.TQ.length=0;const hf=D.owHazForce('shards'),dur=hf.t;const t=[...D.TQ,document.getElementById('toast').textContent].join('|');
          const H=D.OWH.l[0];H.hits=0;for(let k=0;k<300||(H.hits<2&&k<600);k++){D.P1.inv=0;D.P1.vx=0;D.tick(1)}const open=H.hits;
          const W=D.W,tx=Math.floor((D.P1.x+7)/20),ty=Math.floor(D.P1.y/20)-2;for(let x=tx-22;x<=tx+22;x++)if(!D.tiles[ty*W+x]){D.tiles[ty*W+x]=8;D.markDirty&&D.markDirty(x,ty)}
          H.sh=[];H.hits=0;H.t=Math.max(H.t,dur-12);for(let k=0;k<240;k++){D.P1.inv=0;D.P1.vx=0;D.tick(1)}const roof=H.hits,stopped=D.OWH.l[0].sh.length;
          for(let x=tx-22;x<=tx+22;x++)if(D.tiles[ty*W+x]===8)D.tiles[ty*W+x]=0;
          D.P1.y=(D.surf[tx]+12)*20;const ux=D.P1.x;let dug=0;for(let y=D.surf[tx]+10;y<D.surf[tx]+14;y++)for(let x=tx-1;x<=tx+1;x++){D.tiles[y*W+x]=0}D.P1.y=(D.surf[tx]+13)*20-D.P1.h;
          H.sh=[];H.hits=0;for(let k=0;k<90;k++){D.P1.inv=0;D.P1.vx=0;D.P1.x=ux;D.tick(1)}const under=H.hits;
          return{s,t,want:D.T('hz_shards'),open,roof,under,on:D.owHazOn('shards'),dur,left:D.OWH.l[0].t}}"""%STAND)
        check('shard rain: a warning toast, shards hurt a player in the open, a roof of blocks above keeps every shard off, underground nothing reaches you',
              r['want'] in r['t'] and r['open']>=2 and r['roof']==0 and r['under']==0 and r['on'] and r['dur']==22,r)
        r=await ev("""()=>{const D=__DH;const L=D.OWH.l[0].t;for(let k=0;k<L*30+30;k++){D.P1.inv=1e9;D.tick(1)}const off=!D.owHazOn('shards');D.owHome('quiet');D.setModeRaw('play');return{off,home:D.OWH,hp:D.P1.hp}}""")
        check('the shard rain stops after OWHAZ.shards.dur seconds and never comes home (no hazard state at home)',r['off'] and r['home'] is None,r)

        # ---- monsters ----
        await ev(SETUP,[4242,'cozy','m']);await ev(GO)
        r=await ev("""(st)=>{const D=__DH;(%s)(12,10);D.SET.auto=false;D.P1.hp=D.P1.maxHp=100000;D.enemies.length=0;const m=D.owSpawn('shardmite',D.P1,4),w=D.owSpawn('prismwisp',D.P1,1);
          const h0=D.P1.hp;let shots=0,near=0,minD=1e9,wd=[];for(let k=0;k<240;k++){D.P1.inv=0;D.P1.vx=0;D.tick(1);shots=Math.max(shots,D.eshots.length);
            for(const e of D.enemies){const d=Math.hypot(e.x-D.P1.x,e.y-D.P1.y)/20;if(e.type==='shardmite')minD=Math.min(minD,d);if(e.type==='prismwisp'&&k>120)wd.push(d)}}
          const hurt=h0-D.P1.hp,wavg=wd.length?wd.reduce((a,b)=>a+b,0)/wd.length:-1;
          D.SET.auto=true;const types=D.enemies.map(e=>e.type),k0={m:D.mbKills('shardmite'),w:D.mbKills('prismwisp')};for(const e of [...D.enemies])D.hurtEnemy(e,1e6);D.tick(5);
          return{n:[m.length,w.length],hurt,shots,minD,wavg,types,k0,k1:{m:D.mbKills('shardmite'),w:D.mbKills('prismwisp')},left:D.enemies.filter(e=>!e.dead).length,ow:types.length}}"""%STAND)
        check('Shard Mites come as a pack and bite; the Prism Wisp keeps its distance and fires slow light bolts; both die and count in the Monster Book',
              r['n']==[4,1] and r['hurt']>0 and r['shots']>0 and r['minD']<2 and 2.5<r['wavg']<9 and r['k1']['m']>=r['k0']['m']+4 and r['k1']['w']>=r['k0']['w']+1 and r['left']==0,r)
        r=await ev("""()=>{const D=__DH;D.enemies.length=0;D.P1.inv=1e9;const seen=new Set();for(let k=0;k<40;k++){D.S.caveT=0;D.tick(5);for(const e of D.enemies)seen.add(e.type)}
          const n=D.enemies.filter(e=>!e.dead).length;return{seen:[...seen],n,max:D.OTHERW[0].max}}""")
        check('by day the Crystal Wilds spawn their own monsters (and no home cave monsters), never more than OTHERW.max at once',set(r['seen'])<= {'shardmite','prismwisp'} and len(r['seen'])>=1 and r['n']<=r['max'],r)
        r=await ev("""()=>{const D=__DH;D.owHome('quiet');D.setModeRaw('play');D.enemies.length=0;const seen=new Set();for(let k=0;k<40;k++){D.S.caveT=0;D.tick(5);for(const e of D.enemies)seen.add(e.type)}
          let wav=new Set();for(let n=1;n<=60;n++)for(const k in D.waveFor(n))if(D.waveFor(n)[k]>0)wav.add(k);
          D.enemies.length=0;D.S.phase='day';D.startNight();for(let k=0;k<60;k++){D.P1.inv=1e9;D.core.hp=D.core.maxHp;D.tick(10);for(const e of D.enemies)seen.add(e.type)}D.setModeRaw('paused');
          return{seen:[...seen],wav:[...wav]}}""")
        check('never at home: no Shard Mite or Prism Wisp by day, in any night wave (1-60) or in a played night',not ({'shardmite','prismwisp'}&set(r['seen'])) and not ({'shardmite','prismwisp'}&set(r['wav'])),r)
        r=await ev("""()=>{const D=__DH;D.setModeRaw('menu');D.openMBook('menu');const ids=[...document.querySelectorAll('[data-mb]')].map(e=>e.dataset.mb);const sub=document.querySelector('#mbook').textContent;
          return{ids,n:D.MB_ORDER.length,has:ids.includes('shardmite')&&ids.includes('prismwisp'),tr:D.MB_TR.shardmite,tw:D.MB_TR.prismwisp,txt:['d_e_shardmite','te_shardmite','d_e_prismwisp','te_prismwisp'].every(k=>D.T(k)!==k)}}""")
        await ev("()=>{__DH.closeMBook&&__DH.closeMBook()}")
        check('Monster Book lists the Shard Mite and the Prism Wisp with their traits and texts',r['has'] and len(r['ids'])==r['n'] and r['txt'] and 'fly' in r['tw'],r)

        # ---- Peaceful: no monsters, only hazards that are marked peace ----
        await ev(SETUP,[4242,'cozy','m'])
        r=await ev("""()=>{const D=__DH;D.S.peace=true;D.S.day=10;D.tick(75);D.owTravel(0);D.setModeRaw('play');D.enemies.length=0;for(let k=0;k<30;k++){D.S.caveT=0;D.tick(5)}const n=D.enemies.length;const hz=D.OWH.l.map(h=>h.k);D.owHome('quiet');D.S.peace=false;return{n,hz}}""")
        check('Peaceful: no world monsters, no shard rain',r['n']==0 and r['hz']==[],r)

        # ---- save: world data from the Crystal Desert or an old generator is dropped, the others kept ----
        await ev(SETUP,[4242,'cozy','m'])
        r=await ev("""()=>{const D=__DH;D.S.day=10;D.tick(75);D.owTravel(0);D.setModeRaw('play');const W=D.W,x=D.S.portal.x+6;let y=D.topSolid(x)+2;D.tiles[y*W+x]=0;D.owHome('quiet');D.owTravel(1);D.owHome('quiet');D.setModeRaw('play');
          D.save();const raw=JSON.parse(localStorage.getItem('deephold_save'));const g0=raw.S.ow[0]&&raw.S.ow[0].g,g1=raw.S.ow[1]&&raw.S.ow[1].g;
          D.setModeRaw('menu');D.load('cz');D.setModeRaw('play');const kept0=!!D.S.ow[0]&&D.S.ow[0].t.length>0;
          // a v1.8 save (no g): world 0 was the Crystal Desert
          const d=JSON.parse(JSON.stringify(raw));for(const n in d.S.ow)delete d.S.ow[n].g;d.S.ow[0].t='desert-diff';localStorage.setItem('deephold_save',JSON.stringify(d));D.setModeRaw('menu');D.load('cz');D.setModeRaw('play');
          const old0=D.S.ow[0]||null,old1=!!D.S.ow[1];D.owTravel(0);const t0=D.tiles[y*W+x];D.owHome('quiet');D.setModeRaw('play');
          // a world from another generator version
          const e=JSON.parse(JSON.stringify(raw));e.S.ow[0].g='crystal:0';localStorage.setItem('deephold_save',JSON.stringify(e));D.setModeRaw('menu');D.load('cz');D.setModeRaw('play');const ov=D.S.ow[0]||null;
          return{g0,g1,kept0,old0,old1,t0:t0!==0,ov}}""")
        check('save: each world is stored with its generator key; a v1.8 world (no key: the Crystal Desert and the old jungle) and a world from an older generator are dropped and start new; the current jungle key is jungle:1',
              r['g0']=='crystal:1' and r['g1']=='jungle:1' and r['kept0'] and r['old0'] is None and not r['old1'] and r['t0'] and r['ov'] is None,r)
        await ev("()=>{__DH.setModeRaw('menu');localStorage.removeItem('deephold_save')}")

        # ---- frame time per world (update + render, 1280x720) ----
        await ev(SETUP,[4242,'cozy','m'])
        ft=await ev("""()=>{const D=__DH;D.S.day=10;D.tick(75);const out={};const run=k=>{D.setModeRaw('play');D.P1.inv=1e9;D.tick(20);const t0=performance.now();for(let i=0;i<120;i++){D.tick(1);D.render()}out[k]=+((performance.now()-t0)/120).toFixed(2)};
          run('home');for(let n=0;n<3;n++){D.owTravel(n);D.S.caveT=0;run(D.OTHERW[n].id)}D.owTravel(0);D.owHazForce('shards');run('crystal_shards');D.owHome('quiet');D.setModeRaw('paused');return out}""")
        print('     frame time (update+render, ms):',ft)
        check('frame time in the Crystal Wilds (with shard rain) stays within 2x home and under 16 ms',ft['crystal']<max(16,ft['home']*2) and ft['crystal_shards']<max(16,ft['home']*2),ft)

        # ---- screenshots (1280x800, dpr 2) ----
        ctx=await b.new_context(viewport={'width':1280,'height':800},device_scale_factor=2);sp=await ctx.new_page();sp.on('pageerror',lambda e: errs.append('PAGEERROR (shots): '+str(e)))
        await sp.goto(GAME);await sp.evaluate("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1')}");await sp.reload();await sp.wait_for_function("()=>!!window.__DH")
        await sp.evaluate(SETUP,[4242,'cozy','m']);await sp.evaluate(GO)
        VIEWS={
         'surface':"""()=>{const D=__DH;D.P1.x=D.core.x+200;D.P1.y=D.core.y+D.core.h-D.P1.h-2;D.cam.x=D.P1.x-640;D.cam.y=D.P1.y-470}""",
         'spires':"""()=>{const D=__DH,W=D.W;let x=D.S.portal.x+18;for(;x<W-10;x++){const t=D.topSolid(x);if(D.tiles[t*W+x]===44&&D.surf[x]-t>8)break}D.P1.x=x*20-200;D.P1.y=(D.topSolid(x-10)-2)*20;D.cam.x=x*20-640;D.cam.y=D.surf[x]*20-560}""",
         'landmark':"""()=>{const D=__DH,c=D.chests.find(c=>c.lm);D.P1.x=c.tx*20-200;D.P1.y=(D.topSolid(c.tx-10)-2)*20;D.cam.x=c.tx*20-640;D.cam.y=c.ty*20-470}""",
         'cave':"""()=>{const D=__DH,W=D.W;let best=null;for(let y=D.SURF+25;y<D.SURF+70&&!best;y++)for(let x=20;x<W-20;x++){if(!D.tiles[y*W+x]&&D.tiles[(y+1)*W+x]===45&&!D.tiles[(y-3)*W+x]&&!D.tiles[y*W+x-2]&&!D.tiles[y*W+x+2]){best=[x,y];break}}
            const [x,y]=best;D.explored.fill(1);D.P1.x=x*20;D.P1.y=(y+1)*20-D.P1.h-1;D.cam.x=x*20-640;D.cam.y=y*20-400;D.torches.add((y-1)*W+x+3);D.torches.add((y-1)*W+x-9)}""",
         'island':"""()=>{const D=__DH,W=D.W;for(let y=D.SURF-25;y<D.SURF-8;y++)for(let x=20;x<W-20;x++){if(D.tiles[y*W+x]===41&&!D.tiles[(y-1)*W+x]&&Math.abs(x-D.S.portal.x)>14){D.P1.x=x*20;D.P1.y=y*20-D.P1.h-1;D.cam.x=x*20-640;D.cam.y=y*20-400;return}}}""",
         'twist':"""()=>{const D=__DH;(%s)(8);D.P1.inv=1e9;const y0=D.P1.y,pts=[];D.P1.vy=-490;D.P1.vx=150;D.P1.onGround=false;D.keys[D.KB.jump]=true;D.keys[D.KB.right]=true;
            for(let f=0;f<90;f++){D.P1.fuel=0;D.tick(1);pts.push([D.P1.x+7,D.P1.y+20]);if(f>3&&D.P1.onGround)break}D.keys[D.KB.jump]=false;D.keys[D.KB.right]=false;
            for(const p of pts)D.parts.push({x:p[0],y:p[1],vx:0,vy:0,life:30,max:30,col:'#3ef0c3',sz:3,g:0});const m=pts[Math.floor(pts.length/2)];D.P1.x=m[0]-7;D.P1.y=m[1]-20;D.P1.vx=D.P1.vy=0;D.cam.x=D.P1.x-640;D.cam.y=y0-470}"""%STAND,
         'shardmite':"""()=>{const D=__DH;(%s)(10);D.P1.inv=1e9;D.enemies.length=0;for(const dx of [70,95,120,140])D.spawnAt('shardmite',D.P1.x+dx,D.P1.y+D.P1.h-1,{cave:true});D.tick(4);D.cam.x=D.P1.x-560;D.cam.y=D.P1.y-470;D.P1.face=1}"""%STAND,
         'prismwisp':"""()=>{const D=__DH;(%s)(10);D.P1.inv=1e9;D.enemies.length=0;const w=D.spawnAt('prismwisp',D.P1.x-90,D.P1.y-60,{cave:true});w.atk=0;D.tick(14);D.cam.x=D.P1.x-640;D.cam.y=D.P1.y-470;D.P1.face=-1}"""%STAND,
         'shards':"""()=>{const D=__DH;(%s)(14);D.P1.inv=1e9;D.enemies.length=0;D.owHazForce('shards');D.tick(70);D.TQ.length=0;D.cam.x=D.P1.x-640;D.cam.y=D.P1.y-470}"""%STAND,
        }
        shots=[]
        for v,js in VIEWS.items():
            await sp.evaluate("()=>{const D=__DH;D.setModeRaw('play');D.S.caveT=1e9;D.TQ.length=0;const t=document.getElementById('toast');t&&t.classList.remove('show');const bn=document.getElementById('banner');bn&&bn.classList.remove('show')}")
            await sp.evaluate(js)
            await sp.evaluate("()=>{const D=__DH;D.tick(2);D.render();D.setModeRaw('paused')}");await sp.wait_for_timeout(250)
            f=OUT/f'ow2_crystal_{v}.png';await sp.screenshot(path=str(f));shots.append(f.name)
            await sp.evaluate("()=>{const D=__DH;D.enemies.length=0;D.eshots.length=0;D.parts.length=0;if(D.OWH)D.OWH.l.length=0}")
        check('screenshots saved (1280x800 at dpr 2): '+', '.join(shots),len(shots)==len(VIEWS))
        await sp.evaluate("()=>{__DH.setModeRaw('menu');localStorage.clear()}");await ctx.close()

        # ---- 8 languages: world name, description, shrine banner and the shard-rain toast fit at 844x390 and 1280x800 ----
        for vp in [(844,390),(1280,800)]:
            await pg.set_viewport_size({'width':vp[0],'height':vp[1]});await pg.wait_for_timeout(150)
            await ev(SETUP,[44,'cozy','m']);await ev("()=>{const D=__DH;D.S.day=10;D.tick(75)}")
            res={}
            for lg in ['en','id','es','zh','pt','ru','de','ja']:
                res[lg]=await ev("""(lg)=>{const D=__DH;D.setLang(lg);D.setModeRaw('play');D.openPortal();const sh=document.querySelector('#portal .sheet'),W=innerWidth,bad=[];const r=sh.getBoundingClientRect();
                  for(const e of sh.querySelectorAll('[data-ow="0"],[data-ow="0"] *'))if(e.scrollWidth>e.clientWidth+2&&getComputedStyle(e).overflowX!=='visible')bad.push('cut:'+(e.className||e.tagName));
                  const card=sh.textContent;if(!card.includes(D.T('ow_n_crystal')))bad.push('name');D.closePortal();
                  const t=document.getElementById('toast');t.textContent=D.T('hz_shards');const q=t.getBoundingClientRect();if(q.right>W+1||q.left<-1)bad.push('toast');
                  D.banner(D.T('ow_lm_crystal'),'+12 x','teal');const bn=document.getElementById('banner').getBoundingClientRect();if(bn.right>W+1||bn.left<-1)bad.push('banner');
                  for(const k of ['ow_n_crystal','ow_d_crystal','ow_lm_crystal','hz_shards','ow_ly_crystal_0','d_e_shardmite','d_e_prismwisp'])if(D.T(k)===k||!D.T(k))bad.push('missing '+k);return bad}""",lg)
            check(f'Crystal Wilds texts in 8 languages fit the portal screen, toast and banner at {vp[0]}x{vp[1]}',all(not v for v in res.values()),{k:v for k,v in res.items() if v})
        await ev("()=>{__DH.setLang('en');__DH.setModeRaw('menu');localStorage.removeItem('deephold_save')}")
        await pg.wait_for_timeout(300);await b.close()
        print(len(errs),'page error(s)');[print(e) for e in errs[:10]]
        print('NO ERRORS' if not fails and not errs else 'FAILED: '+str(fails))
        if fails or errs: sys.exit(1)
asyncio.run(main())
