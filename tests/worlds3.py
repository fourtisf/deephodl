import os,sys,pathlib,json,time
CHROME=os.environ.get("CHROME") or None
OUT=pathlib.Path(__file__).resolve().parent/"out";OUT.mkdir(exist_ok=True)
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# v1.8.1 other worlds, part 3: the Glowmoss Jungle rebuilt from scratch (THEMES.jungle.build): giant trees whose trunks and leaves
# are background (walk through them), branch decks to stand on, vines and leaves to climb (owClimb(), OTHERW.climb), the Overgrown
# Temple with its treasure room (landmark chest, OWLOOT.jungle), long winding tunnels, cenotes and grottos with glow pools, thorn
# bushes that hurt (OTHERW.thorn), warm rain that stops at the treetops (OWHAZ.mist, jRoof()), canopy shade, fireflies, and two
# monsters: the Vine Lurker (hides in a ceiling or wall, lashes out and pulls you in) and the Spore Beetle (drops slowing spore
# puffs). Screenshots: tests/out/ow2_jungle_*.png (1280x800, dpr 2).
# Note: __DH.tick(n) runs n frames of 1/30 s.
SETUP="""(a)=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode=a[1]||'cozy';D.META.sel.diff=0;D.META.sel.curses=[];D.META.sel.char='miner';D.META.sel.coop=0;D.start(a[0],a[2]||'m');D.setModeRaw('play');D.S.tip=null;D.S.tut=-1;
  D.enemies.length=0;D.S.spawnQ=[];D.S.caveT=1e9;D.S.phase='day';D.TQ.length=0;D.turrets.length=0;return D.W}"""
GO="""()=>{const D=__DH;D.S.day=10;D.tick(75);D.owTravel(1);D.setModeRaw('play');D.S.caveT=1e9;D.enemies.length=0;D.OWH.l.length=0;D.TQ.length=0;return D.AWAY&&D.AWAY.n}"""
# stand player 1 on open ground (no canopy, thorn or temple stone) x tiles right of the return portal
STAND="""(dx,w)=>{w=w||2;const D=__DH,W=D.W,T=D.tiles,x0=D.S.portal?D.S.portal.x+dx:(W>>1)+dx;const clear=x=>{for(let y=D.surf[x]-1;y>D.surf[x]-40&&y>0;y--)if(T[y*W+x])return false;return T[D.surf[x]*W+x]!==54};
  const good=x=>{const g=D.topSolid(x);for(let k=-w;k<=w;k++){const t=D.topSolid(x+k);if(Math.abs(t-g)>(w>3?1:0)||t!==D.surf[x+k]||!clear(x+k))return false}return true};
  let x=-1;for(let q=0;q<W&&x<0;q++)for(const c of [x0+q,x0-q])if(c>w+3&&c<W-w-3&&good(c)){x=c;break}if(x<0)x=x0;
  const g=D.topSolid(x);D.P1.x=x*20+3;D.P1.y=g*20-D.P1.h-1;D.P1.vx=D.P1.vy=0;D.tick(3);return{x,g,on:D.P1.onGround}}"""
# a cave pocket: open floor 8 tiles wide with a roof 3-4 tiles up over column x+4
POCKET="""()=>{const D=__DH,W=D.W,sol=(x,y)=>D.solid(x,y);for(let y=D.SURF+12;y<88;y++)for(let x=20;x<W-20;x++){let ok=true;for(let dx=-2;dx<=5&&ok;dx++)if(!sol(x+dx,y+1)||sol(x+dx,y)||sol(x+dx,y-1)||sol(x+dx,y-2))ok=false;
  if(ok&&(sol(x+4,y-3)||sol(x+4,y-4)))return[x,y]}return null}"""
B_ID={'BARK':48,'FOLI':49,'VINE':50,'BRANCH':51,'TSTONE':52,'TMOSS':53,'THORN':54,'GPOOL':55}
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
        r=await ev("""()=>{const D=__DH,w=D.OTHERW[1];return{id:w.id,th:w.theme,grav:w.grav||1,haz:w.haz,mon:w.mon,loot:w.loot,thorn:w.thorn,climb:w.climb,build:typeof D.THEMES.jungle.build,key:D.owKey(1),
          mon2:D.OWMON.jungle.map(m=>m.t),ai:D.OWMON.jungle.map(m=>D.EDEF[m.t].ai).every(a=>D.OWAI[a]),ow:D.OWMON.jungle.every(m=>D.EDEF[m.t].ow==='jungle'),mist:!!D.OWHZ.mist&&D.OWHAZ.mist.peace===1,L:D.OWLOOT.jungle,
          back:[48,49,50].every(t=>D.ISBACK[t])&&!D.ISBACK[51],plat:D.ISPLAT[51]===1,climbT:[D.ISCLIMB[50],D.ISCLIMB[49],D.ISCLIMB[48]]}}""")
        check('Glowmoss Jungle is world 1 (own generator, key jungle:1, warm rain, own monsters with their behaviour, landmark loot, thorn damage and climb speed); trunk, leaves and vines are background, branches are platforms',
              r['id']=='jungle' and r['build']=='function' and r['key']=='jungle:1' and r['haz']==['mist'] and r['mon']=='jungle' and r['loot']=='jungle' and r['thorn']>0 and r['climb']>0 and r['grav']==1
              and r['mon2']==['vinelurker','sporebeetle'] and r['ai'] and r['ow'] and r['mist'] and r['back'] and r['plat'] and r['climbT']==[2,1,0],r)

        # ---- generator ----
        await ev(SETUP,[4242,'cozy','m'])
        r=await ev("""()=>{const D=__DH,o=D.owGet(1).live,W=o.W,T=o.tiles,c={};for(const t of T)c[t]=(c[t]||0)+1;let trees=0,tall=0;
          for(let x=1;x<W;x++){const t=T[(o.surf[x]-1)*W+x],l=T[(o.surf[x]-1)*W+x-1];if(t===48&&l!==48)trees++;let h=0;for(let y=o.surf[x]-1;y>0&&T[y*W+x]===48;y--)h++;tall=Math.max(tall,h)}
          let decks=0;for(let i=W;i<T.length;i++)if(T[i]===51&&!T[i-W]||T[i]===51&&T[i-W]===49)decks++;
          let pools=0,deepPools=0;for(let i=0;i<T.length;i++)if(T[i]===55){const x=i%W,y=(i/W)|0;if(!T[i-W])pools++;if(y>o.surf[x]+8)deepPools++}
          let tun=0;for(let y=D.SURF+8;y<D.SURF+50;y++)for(let x=0;x<W;x++)if(!T[y*W+x])tun++;
          const lm=o.chests.filter(c=>c.lm);let walls=0;if(lm.length){const q=lm[0];for(let dy=-3;dy<=1;dy++)for(let dx=-6;dx<=6;dx++){const t=T[(q.ty+dy)*W+q.tx+dx];if(t===52||t===53)walls++}}
          const p=D.S.portal||{x:W>>1};let thS=0,thU=0;for(let i=0;i<T.length;i++)if(T[i]===54){const x=i%W,y=(i/W)|0;if(y<=o.surf[x]+1)thS++;else thU++}
          return{c:Object.fromEntries([48,49,50,51,52,53,54,55].map(t=>[t,c[t]||0])),trees,tall,decks,pools,deepPools,tun,lm:lm.length,lmd:lm.length?Math.abs(lm[0].tx-p.x):-1,lmDeep:lm.length?lm[0].ty-o.surf[lm[0].tx]:-99,walls,ch:o.chests.length,thS,thU,fung:o.FUNGW}}""")
        check('jungle generator: giant trees (bark trunks 10+ tiles of solid trunk with leaf crowns), branch decks to stand on, hanging vines',
              r['trees']>=4 and r['tall']>=10 and r['c']['49']>300 and r['decks']>=30 and r['c']['50']>=60,r)
        check('long winding tunnels, cenotes and grottos with glowing pools under the ground, thorn bushes on the ground and in tunnels; no Fungal Caves',
              r['tun']>1500 and r['pools']>=8 and r['deepPools']>=8 and r['thS']>=2 and r['thU']>=2 and not r['fung'],r)
        check('the Overgrown Temple: temple stone with moss, the landmark chest in a treasure room under it, 30-60 tiles from the portal, plus normal chests',
              r['lm']==1 and r['c']['52']>=60 and r['c']['53']>=5 and r['walls']>=10 and r['lmDeep']>=2 and 30<=r['lmd']<=60 and r['ch']>=6,r)
        r2=await ev("""()=>{const D=__DH,h=t=>{let s=7;for(let i=0;i<t.length;i++)s=(s*31+t[i])|0;return s};const ha=h(D.owGet(1).live.tiles);
          D.setModeRaw('menu');D.start(4243,'m');const hb=h(D.owGet(1).live.tiles);D.setModeRaw('menu');D.start(4242,'m');return{same:h(D.owGet(1).live.tiles)===ha,diff:hb!==ha}}""")
        check('the same world code builds the same jungle; another code builds another',r2['same'] and r2['diff'],r2)
        r=await ev("""()=>{const D=__DH,out={};for(const s of [11,77,123,999,31337]){D.setModeRaw('menu');D.start(s,['s','m','l'][s%3]);const o=D.owGet(1).live;out[s]={lm:o.chests.filter(c=>c.lm).length,bark:o.tiles.filter(t=>t===48).length,w:o.W}}return out}""")
        check('every world size and code gets the temple and the trees',all(v['lm']==1 and v['bark']>100 for v in r.values()),r)

        # ---- walking through trees, standing on branches, climbing ----
        await ev(SETUP,[4242,'cozy','m']);await ev(GO)
        r=await ev("""()=>{const D=__DH,W=D.W,T=D.tiles;let tx=-1;for(let x=D.S.portal.x+3;x<W-10;x++)if(T[(D.surf[x]-1)*W+x]===48&&T[(D.surf[x]-1)*W+x+1]===48&&D.surf[x-2]===D.surf[x]&&D.surf[x-1]===D.surf[x]&&D.surf[x+1]===D.surf[x]&&D.surf[x+2]===D.surf[x]&&D.surf[x+3]===D.surf[x]){tx=x;break}
          if(tx<0)return{tx};D.P1.inv=1e9;D.P1.x=(tx-2)*20;D.P1.y=D.surf[tx]*20-D.P1.h-1;D.P1.vx=D.P1.vy=0;D.tick(3);D.keys[D.KB.right]=true;D.tick(45);D.keys[D.KB.right]=false;return{tx,x:D.P1.x/20}}""")
        check('trunks are background: a player walks straight through a tree',r['tx']>0 and r['x']>r['tx']+2,r)
        r=await ev("""()=>{const D=__DH,W=D.W,T=D.tiles;for(let y=5;y<D.SURF;y++)for(let x=10;x<W-10;x++)if(T[y*W+x]===51&&T[y*W+x+1]===51&&!D.solid(x,y-1)&&!D.solid(x,y-2)){D.P1.x=x*20+3;D.P1.y=y*20-D.P1.h-30;D.P1.vx=D.P1.vy=0;D.tick(30);
            const on=D.P1.onGround,yy=(D.P1.y+D.P1.h)/20;D.P1.drop=true;D.keys[D.KB.down]=true;D.tick(12);D.keys[D.KB.down]=false;D.P1.drop=false;return{on,yy,y,fell:(D.P1.y+D.P1.h)/20>y+.5}}return null}""")
        check('branch decks hold a player (and the down key drops through them)',r and r['on'] and abs(r['yy']-r['y'])<.2 and r['fell'],r)
        r=await ev("""()=>{const D=__DH,W=D.W,T=D.tiles;let v=null;for(let y=8;y<D.SURF&&!v;y++)for(let x=10;x<W-10;x++)if(T[y*W+x]===50&&T[(y+1)*W+x]===50&&T[(y+2)*W+x]===50&&T[(y+3)*W+x]===50){v=[x,y];break}
          D.P1.x=v[0]*20+3;D.P1.y=(v[1]+3)*20-D.P1.h+10;D.P1.vx=0;D.P1.vy=0;D.P1.onGround=false;D.P1.fuel=0;D.tick(1);const y0=D.P1.y;D.keys[D.KB.jump]=true;D.tick(6);D.keys[D.KB.jump]=false;const y1=D.P1.y,c1=D.P1.clb;
          D.tick(10);const y2=D.P1.y;return{v,up:(y0-y1)/20,hang:Math.abs(y2-y1)<4,c1,clb:D.P1.clb}}""")
        check('vines: holding jump climbs up, letting go hangs on the vine',r['up']>.5 and r['c1']==1 and r['hang'],r)
        r=await ev("""()=>{const D=__DH;const p={x:0,y:0,w:14,h:34,dead:false,onGround:false,vy:0};const W=D.W,T=D.tiles;let i=T.indexOf(50);p.x=(i%W)*20+3;p.y=((i/W)|0)*20;const away=D.owClimb(p,true);
          D.owHome('quiet');D.setModeRaw('play');const home=D.owClimb(p,true);return{away,home}}""")
        check('climbing works only away (owClimb is off at home)',r['away'] is True and r['home'] is False,r)

        # ---- thorns ----
        await ev(GO)
        r=await ev("""(st)=>{const D=__DH;const s=(%s)(10,3);D.P1.hp=D.P1.maxHp=1000;D.P1.inv=0;const W=D.W,x=s.x+1,y=s.g-1;D.tiles[y*W+x]=54;D.markDirty&&D.markDirty(x,y);D.TQ.length=0;const h0=D.P1.hp;
          D.keys[D.KB.right]=true;D.tick(20);D.keys[D.KB.right]=false;const hurt=h0-D.P1.hp,t=[...D.TQ,document.getElementById('toast').textContent].join('|');D.tiles[y*W+x]=0;D.markDirty&&D.markDirty(x,y);
          return{hurt,thorn:D.OTHERW[1].thorn,toast:t.includes(D.T('jg_thorn'))}}"""%STAND)
        check('thorn bushes hurt a player who walks into them (OTHERW.thorn) and explain themselves once',r['hurt']>=r['thorn'] and r['toast'],r)

        # ---- warm rain ----
        r=await ev("""(st)=>{const D=__DH;const s=(%s)(10,3);const J=D.jRoof(),W=D.W,T=D.tiles;let tree=-1;for(let x=0;x<W;x++)if(J.bot[x]>0&&J.top[x]<D.surf[x]-10){tree=x;break}
          const hf=D.owHazForce('mist');D.tick(30);const on=D.owHazOn('mist');let ms=0;const t0=performance.now();for(let k=0;k<30;k++)D.render();ms=(performance.now()-t0)/30;
          return{tree,top:tree>=0?J.top[tree]:-1,surf:tree>=0?D.surf[tree]:-1,open:J.top[s.x]===D.surf[s.x],on,dur:hf&&hf.t,want:D.OWHAZ.mist.dur,ms:+ms.toFixed(2),hp:D.P1.hp}}"""%STAND)
        check('warm rain: falls on open ground, stops at the treetops (the first tile of a column) and lasts OWHAZ.mist.dur seconds',r['tree']>=0 and r['top']<r['surf']-10 and r['open'] and r['on'] and r['want']-1.5<=r['dur']<=r['want'],r)
        await ev(SETUP,[4242,'cozy','m'])
        r=await ev("""()=>{const D=__DH;D.S.peace=true;D.S.day=10;D.tick(75);D.owTravel(1);D.setModeRaw('play');D.enemies.length=0;for(let k=0;k<30;k++){D.S.caveT=0;D.tick(5)}const n=D.enemies.length;
          let days=0;for(let d=1;d<=60;d++)if(D.owHazDay(1,d).includes('mist'))days++;D.owHome('quiet');D.S.peace=false;return{n,days}}""")
        check('Peaceful: no jungle monsters, but the warm rain still falls on some days (no damage)',r['n']==0 and 15<r['days']<45,r)

        # ---- landmark chest ----
        await ev(SETUP,[4242,'cozy','m']);await ev(GO)
        r=await ev("""()=>{const D=__DH,c=D.chests.find(c=>c.lm);D.P1.x=c.tx*20;D.P1.y=c.ty*20-D.P1.h+19;D.P1.vx=D.P1.vy=0;D.tick(2);const dn=D.drops.length;D.openChest(c);
          const add=D.drops.slice(dn),k={};for(const d of add)k[d.k]=(k[d.k]||0)+1;D.tick(10);return{open:c.open,k,ban:document.getElementById('banner').textContent,want:D.T('ow_lm_jungle'),L:D.OWLOOT.jungle}}""")
        check('the temple treasure chest drops the OWLOOT.jungle reward (rich in Copper and Iron) and names the Overgrown Temple',r['open'] and r['k']==r['L'] and r['want'] in r['ban'],r)

        # ---- monsters ----
        await ev(SETUP,[4242,'cozy','m']);await ev(GO)
        r=await ev("""(pk)=>{const D=__DH;const a=(%s)();D.SET.auto=false;D.P1.hp=D.P1.maxHp=100000;D.P1.inv=0;D.enemies.length=0;D.P1.x=a[0]*20+3;D.P1.y=(a[1]+1)*20-D.P1.h-1;D.P1.vx=D.P1.vy=0;D.tick(3);
          const e=D.spawnAt('vinelurker',(a[0]+4)*20+10,(a[1]+1)*20-.5,{cave:true});D.tick(2);const hang=e.hang,ey=e.y;e.atk=0;const x0=D.P1.x,h0=D.P1.hp;let st=new Set(),minx=1e9;
          for(let k=0;k<40;k++){D.P1.vx=0;D.tick(1);st.add(e.st);minx=Math.min(minx,Math.abs(D.P1.x+7-(e.x+e.w/2)))}const hurt=h0-D.P1.hp;
          return{a,hang,st:[...st],hurt,d0:Math.abs(x0+7-(e.x+e.w/2))/20,d1:minx/20,still:Math.abs(e.y-ey)<1}}"""%POCKET)
        check('Vine Lurker: clings to the cave ceiling, shakes, lashes out, hurts and pulls the player toward it',r['hang']=='c' and r['still'] and {1,2,3}<=set(r['st']) and r['hurt']>0 and r['d1']<r['d0']-.8,r)
        r=await ev("""(st)=>{const D=__DH;(%s)(12,4);D.enemies.length=0;D.eshots.length=0;D.P1.hp=D.P1.maxHp=100000;D.P1.inv=0;const e=D.spawnAt('sporebeetle',D.P1.x,D.P1.y-80,{cave:true});e.atk=0;let shots=0,slow=0,hy=[];
          for(let k=0;k<200;k++){D.P1.vx=0;D.P1.inv=0;D.tick(1);shots=Math.max(shots,D.eshots.filter(s=>s.spore).length);if(D.P1.sporeT>0)slow++;if(k>60)hy.push((D.P1.y-e.y)/20)}
          return{shots,slow,hov:hy.reduce((a,b)=>a+b,0)/hy.length}}"""%STAND)
        check('Spore Beetle: hovers a few tiles over the player and drops spore puffs that slow them',r['shots']>0 and r['slow']>0 and 1.5<r['hov']<6,r)
        r=await ev("""()=>{const D=__DH;D.SET.auto=true;const k0={l:D.mbKills('vinelurker'),b:D.mbKills('sporebeetle')};D.enemies.length=0;const a=D.owSpawn('vinelurker',D.P1,1),b=D.owSpawn('sporebeetle',D.P1,2);
          for(const e of [...D.enemies])D.hurtEnemy(e,1e6);D.tick(5);return{n:[a.length,b.length],k0,k1:{l:D.mbKills('vinelurker'),b:D.mbKills('sporebeetle')},left:D.enemies.filter(e=>!e.dead).length}}""")
        check('both jungle monsters die and count in the Monster Book',r['n']==[1,2] and r['k1']['l']>=r['k0']['l']+1 and r['k1']['b']>=r['k0']['b']+2 and r['left']==0,r)
        r=await ev("""()=>{const D=__DH;D.enemies.length=0;D.P1.inv=1e9;const seen=new Set();let mx=0;for(let k=0;k<60;k++){D.S.caveT=0;D.tick(5);for(const e of D.enemies)seen.add(e.type);mx=Math.max(mx,D.enemies.filter(e=>!e.dead).length)}
          return{seen:[...seen],mx,max:D.OTHERW[1].max}}""")
        check('by day the jungle spawns its own monsters only, never more than OTHERW.max at once',set(r['seen'])<= {'vinelurker','sporebeetle'} and len(r['seen'])>=1 and r['mx']<=r['max'],r)
        r=await ev("""()=>{const D=__DH;D.owHome('quiet');D.setModeRaw('play');D.enemies.length=0;const seen=new Set();for(let k=0;k<40;k++){D.S.caveT=0;D.tick(5);for(const e of D.enemies)seen.add(e.type)}
          let wav=new Set();for(let n=1;n<=60;n++)for(const k in D.waveFor(n))if(D.waveFor(n)[k]>0)wav.add(k);D.setModeRaw('paused');return{seen:[...seen],wav:[...wav]}}""")
        check('never at home: no Vine Lurker or Spore Beetle by day or in any night wave (1-60)',not ({'vinelurker','sporebeetle'}&set(r['seen'])) and not ({'vinelurker','sporebeetle'}&set(r['wav'])),r)
        r=await ev("""()=>{const D=__DH;D.setModeRaw('menu');D.openMBook('menu');const ids=[...document.querySelectorAll('[data-mb]')].map(e=>e.dataset.mb);
          return{n:D.MB_ORDER.length,ids:ids.length,has:ids.includes('vinelurker')&&ids.includes('sporebeetle'),tl:D.MB_TR.vinelurker,tb:D.MB_TR.sporebeetle,txt:['d_e_vinelurker','te_vinelurker','d_e_sporebeetle','te_sporebeetle','bt_pull'].every(k=>D.T(k)!==k)}}""")
        await ev("()=>{__DH.closeMBook&&__DH.closeMBook()}")
        check('Monster Book lists the Vine Lurker (pulls) and the Spore Beetle (flies, spores) with texts',r['has'] and r['ids']==r['n'] and 'pull' in r['tl'] and 'fly' in r['tb'] and r['txt'],r)

        # ---- save ----
        await ev(SETUP,[4242,'cozy','m'])
        r=await ev("""()=>{const D=__DH;D.S.day=10;D.tick(75);D.owTravel(1);D.setModeRaw('play');const W=D.W;const i=D.tiles.indexOf(51);D.tiles[i]=0;const c=D.chests.find(c=>c.lm);D.openChest(c);D.tick(5);D.owHome('quiet');D.setModeRaw('play');
          D.save();const raw=JSON.parse(localStorage.getItem('deephold_save'));const g=raw.S.ow[1]&&raw.S.ow[1].g;D.setModeRaw('menu');D.load('cz');D.setModeRaw('play');D.S.day=10;D.owTravel(1);D.setModeRaw('play');
          const kept=D.tiles[i]===0,open=D.chests.find(c=>c.lm).open;D.owHome('quiet');
          const e=JSON.parse(JSON.stringify(raw));e.S.ow[1].g='jungle:0';localStorage.setItem('deephold_save',JSON.stringify(e));D.setModeRaw('menu');D.load('cz');D.setModeRaw('play');const old=D.S.ow[1]||null;
          return{g,kept,open,old}}""")
        check('save: jungle changes (a cut branch, the opened temple chest) are kept under key jungle:1; a world from the old jungle generator is dropped',r['g']=='jungle:1' and r['kept'] and r['open'] and r['old'] is None,r)
        await ev("()=>{__DH.setModeRaw('menu');localStorage.removeItem('deephold_save')}")

        # ---- frame time ----
        await ev(SETUP,[4242,'cozy','m'])
        ft=await ev("""()=>{const D=__DH;D.S.day=10;D.tick(75);const out={};const run=k=>{D.setModeRaw('play');D.P1.inv=1e9;D.tick(20);const t0=performance.now();for(let i=0;i<120;i++){D.tick(1);D.render()}out[k]=+((performance.now()-t0)/120).toFixed(2)};
          run('home');D.owTravel(1);D.S.caveT=0;run('jungle');const c=D.chests.find(c=>c.lm);D.P1.x=c.tx*20+200;D.P1.y=(D.topSolid(c.tx+10)-2)*20;run('jungle_temple');D.owHazForce('mist');run('jungle_rain');D.owHome('quiet');D.setModeRaw('paused');return out}""")
        print('     frame time (update+render, ms):',ft)
        check('frame time in the jungle (trees, temple, warm rain) stays within 2x home and under 16 ms',all(ft[k]<max(16,ft['home']*2) for k in ['jungle','jungle_temple','jungle_rain']),ft)

        # ---- screenshots (1280x800, dpr 2) ----
        ctx=await b.new_context(viewport={'width':1280,'height':800},device_scale_factor=2);sp=await ctx.new_page();sp.on('pageerror',lambda e: errs.append('PAGEERROR (shots): '+str(e)))
        await sp.goto(GAME);await sp.evaluate("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1')}");await sp.reload();await sp.wait_for_function("()=>!!window.__DH")
        await sp.evaluate(SETUP,[4242,'cozy','m']);await sp.evaluate(GO)
        VIEWS={
         'surface':"""()=>{const D=__DH;D.P1.x=D.core.x+260;D.P1.y=D.core.y+D.core.h-D.P1.h-2;D.cam.x=D.P1.x-560;D.cam.y=D.P1.y-520}""",
         'landmark':"""()=>{const D=__DH,c=D.chests.find(c=>c.lm);D.explored.fill(1);D.P1.x=c.tx*20+40;D.P1.y=c.ty*20-D.P1.h+19;D.cam.x=c.tx*20-600;D.cam.y=c.ty*20-470;D.torches.add((c.ty-1)*D.W+c.tx-4)}""",
         'cave':"""()=>{const D=__DH,W=D.W,T=D.tiles;let best=null;for(let y=D.SURF+12;y<D.SURF+45&&!best;y++)for(let x=20;x<W-20;x++){if(!T[y*W+x]&&T[(y+1)*W+x]===55&&!T[(y-3)*W+x]&&!T[y*W+x-3]&&!T[y*W+x+3]){best=[x,y];break}}
            const [x,y]=best;D.explored.fill(1);D.P1.x=(x-3)*20;D.P1.y=(y+1)*20-D.P1.h-1;D.cam.x=x*20-640;D.cam.y=y*20-420;D.torches.add((y-1)*W+x-8);D.torches.add((y-1)*W+x+6)}""",
         'twist':"""()=>{const D=__DH,W=D.W,T=D.tiles;let v=null;for(let y=8;y<D.SURF&&!v;y++)for(let x=10;x<W-10;x++)if(T[y*W+x]===50&&T[(y+1)*W+x]===50&&T[(y+4)*W+x]===50&&Math.abs(x-D.S.portal.x)<70){v=[x,y];break}
            D.P1.x=v[0]*20+3;D.P1.y=(v[1]+2)*20;D.P1.vx=D.P1.vy=0;D.P1.onGround=false;D.keys[D.KB.jump]=true;D.tick(4);D.keys[D.KB.jump]=false;D.P1.clb=1;D.tick(1);D.cam.x=D.P1.x-640;D.cam.y=D.P1.y-330}""",
         'vinelurker':"""()=>{const D=__DH;const a=(%s)();D.explored.fill(1);D.enemies.length=0;D.P1.x=a[0]*20+3;D.P1.y=(a[1]+1)*20-D.P1.h-1;D.P1.vx=D.P1.vy=0;D.P1.face=1;D.tick(2);const e=D.spawnAt('vinelurker',(a[0]+4)*20+10,(a[1]+1)*20-.5,{cave:true});
            D.SET.auto=false;D.tick(2);e.atk=0;D.P1.hp=D.P1.maxHp=1e6;for(let k=0;k<40&&e.st!==2;k++)D.tick(1);D.tick(3);e.flash=0;D.P1.inv=0;D.torches.add(a[1]*D.W+a[0]-2);D.torches.add(a[1]*D.W+a[0]+7);D.cam.x=D.P1.x-600;D.cam.y=D.P1.y-400}"""%POCKET,
         'sporebeetle':"""()=>{const D=__DH;(%s)(12,4);D.enemies.length=0;D.eshots.length=0;D.P1.hp=D.P1.maxHp=1e6;const e=D.spawnAt('sporebeetle',D.P1.x-30,D.P1.y-70,{cave:true});const f=D.spawnAt('sporebeetle',D.P1.x+120,D.P1.y-110,{cave:true});
            e.atk=.6;f.atk=5;for(let k=0;k<24;k++){D.P1.vx=0;D.tick(1)}D.P1.inv=0;D.cam.x=D.P1.x-640;D.cam.y=D.P1.y-470}"""%STAND,
         'rain':"""()=>{const D=__DH;const W=D.W,T=D.tiles;let tx=-1;for(let x=D.S.portal.x+6;x<W-20;x++)if(T[(D.surf[x]-1)*W+x]===48){tx=x;break}D.enemies.length=0;D.P1.x=(tx-6)*20;D.P1.y=(D.topSolid(tx-6))*20-D.P1.h-1;D.P1.inv=1e9;D.owHazForce('mist');D.tick(40);D.P1.inv=0;D.TQ.length=0;D.cam.x=tx*20-640;D.cam.y=D.surf[tx]*20-560}""",
        }
        shots=[]
        for v,js in VIEWS.items():
            await sp.evaluate("()=>{const D=__DH;D.setModeRaw('play');D.S.caveT=1e9;D.TQ.length=0;const t=document.getElementById('toast');t&&t.classList.remove('show');const bn=document.getElementById('banner');bn&&bn.classList.remove('show')}")
            await sp.evaluate(js)
            await sp.evaluate("()=>{const D=__DH;D.tick(1);D.P1.inv=0;D.render();D.setModeRaw('paused')}");await sp.wait_for_timeout(250)
            f=OUT/f'ow2_jungle_{v}.png';await sp.screenshot(path=str(f));shots.append(f.name);await sp.evaluate("()=>{__DH.SET.auto=true}")
            await sp.evaluate("()=>{const D=__DH;D.enemies.length=0;D.eshots.length=0;D.parts.length=0;if(D.OWH)D.OWH.l.length=0}")
        check('screenshots saved (1280x800 at dpr 2): '+', '.join(shots),len(shots)==len(VIEWS))
        await sp.evaluate("()=>{__DH.setModeRaw('menu');localStorage.clear()}");await ctx.close()

        # ---- 8 languages fit at 844x390 and 1280x800 ----
        for vp in [(844,390),(1280,800)]:
            await pg.set_viewport_size({'width':vp[0],'height':vp[1]});await pg.wait_for_timeout(150)
            await ev(SETUP,[44,'cozy','m']);await ev("()=>{const D=__DH;D.S.day=10;D.tick(75)}")
            res={}
            for lg in ['en','id','es','zh','pt','ru','de','ja']:
                res[lg]=await ev("""(lg)=>{const D=__DH;D.setLang(lg);D.setModeRaw('play');D.openPortal();const sh=document.querySelector('#portal .sheet'),W=innerWidth,bad=[];
                  for(const e of sh.querySelectorAll('[data-ow="1"],[data-ow="1"] *'))if(e.scrollWidth>e.clientWidth+2&&getComputedStyle(e).overflowX!=='visible')bad.push('cut:'+(e.className||e.tagName));
                  if(!sh.textContent.includes(D.T('ow_n_jungle')))bad.push('name');D.closePortal();
                  for(const k of ['hz_mist','jg_vine','jg_thorn']){const t=document.getElementById('toast');t.textContent=D.T(k);const q=t.getBoundingClientRect();if(q.right>W+1||q.left<-1)bad.push('toast '+k);if(/\\{K_/.test(D.T(k)))bad.push('key '+k)}
                  D.banner(D.T('ow_lm_jungle'),'+14 x','teal');const bn=document.getElementById('banner').getBoundingClientRect();if(bn.right>W+1||bn.left<-1)bad.push('banner');
                  for(const k of ['ow_d_jungle','ow_lm_jungle','hz_mist','jg_vine','jg_thorn','ow_ly_jungle_0','ow_ly_jungle_4','d_e_vinelurker','d_e_sporebeetle','te_vinelurker','te_sporebeetle','bt_pull'])if(D.T(k)===k||!D.T(k))bad.push('missing '+k);return bad}""",lg)
            check(f'Glowmoss Jungle texts in 8 languages fit the portal screen, toasts and banner at {vp[0]}x{vp[1]}',all(not v for v in res.values()),{k:v for k,v in res.items() if v})
        await ev("()=>{__DH.setLang('en');__DH.setModeRaw('menu');localStorage.removeItem('deephold_save')}")
        await pg.wait_for_timeout(300);await b.close()
        print(len(errs),'page error(s)');[print(e) for e in errs[:10]]
        print('NO ERRORS' if not fails and not errs else 'FAILED: '+str(fails))
        if fails or errs: sys.exit(1)
asyncio.run(main())
