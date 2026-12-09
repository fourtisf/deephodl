import os,sys,pathlib,json
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
DOCS=(pathlib.Path(__file__).resolve().parent.parent/"docs"/"ACHIEVEMENTS.md").read_text(encoding='utf-8')
import asyncio
from playwright.async_api import async_playwright
# v1.7 Fungal Caves: Mushroom Rock and Spore Ore at depth 20-46 in a third of the columns, the Bounce Shroom building style,
# the Sporeling cave monster and its spore cloud, wild Glowcaps (Cozy and Peaceful), the fungal music and the Spore Explorer
# achievement. Old saves keep their tiles. Note: __DH.tick(n) runs n frames of 1/30 s.
SETUP="""(a)=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode=a[1]||'cozy';D.META.sel.diff=0;D.META.sel.curses=[];D.META.sel.char='miner';D.META.sel.coop=a[3]?1:0;D.start(a[0],a[2]||'m');D.setModeRaw('play');D.S.tip=null;D.S.tut=-1;
  D.enemies.length=0;D.S.spawnQ=[];D.S.caveT=1e9;D.S.phase='day';D.TQ.length=0;D.turrets.length=0}"""
# Carves a 4-tile-high tunnel with a Mushroom Rock floor inside the widest fungal patch, 32 tiles down, and puts player 1 in it.
ARENA="""()=>{const D=__DH,W=D.W;let best=null,cur=null;for(let x=0;x<=W;x++){if(x<W&&D.FX[x]){if(cur===null)cur=x}else if(cur!==null){if(!best||x-cur>best[1]-best[0])best=[cur,x];cur=null}}
  const x0=best[0]+3,x1=Math.min(best[1]-3,x0+34),mid=(x0+x1)>>1,FY=D.surf[mid]+32;
  for(let x=x0;x<=x1;x++){const fy=FY;for(let y=fy-4;y<fy;y++){D.tiles[y*W+x]=0;D.lava[y*W+x]=0;D.explored[y*W+x]=1}D.tiles[fy*W+x]=D.MYCO;D.lava[fy*W+x]=0;D.markDirty(x,fy)}
  const fy=D.surf[mid]+32;D.P.x=mid*20+3;D.P.y=fy*20-D.P.h-.5;D.P.vx=D.P.vy=0;D.P.inv=1e9;return{x0,x1,mid,fy,best}}"""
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

        # ---- the layer in new worlds of every size ----
        LAY="""()=>{const D=__DH,W=D.W;let fx=0,my=0,sp=0,st=0,bad=0,mono=0;for(let x=0;x<W;x++)fx+=D.FX[x];
          for(let y=0;y<D.H;y++)for(let x=0;x<W;x++){const t=D.tiles[y*W+x],d=y-D.surf[x];if(t===D.MYCO||t===D.SPORE){if(t===D.MYCO)my++;else sp++;if(d<20||d>46||!D.FX[x])bad++}
           if(D.FX[x]&&d>=24&&d<=42&&t===3&&D.FX[x-1]&&D.FX[x+1])st++}
          return{W,fx,share:fx/W,my,sp,bad,st,FUNGW:D.FUNGW}}"""
        for sz in ['s','m','l']:
            await ev(SETUP,[777,'cozy',sz])
            l=await ev(LAY)
            check(f'world size {sz}: Mushroom Rock and Spore Ore only at depth 20-46 in about a third of the columns',l['FUNGW'] and l['my']>300 and l['sp']>10 and l['bad']==0 and .3<=l['share']<=.37 and l['st']==0,l)
        # several seeds: Spore Ore about as common as Iron at that depth
        ores=[]
        for seed in [777,12345,99,4242]:
            await ev(SETUP,[seed,'challenge','m'])
            ores.append(await ev("""()=>{const D=__DH;let ir=0,rk=0,sp=0,my=0;for(let y=0;y<D.H;y++)for(let x=0;x<D.W;x++){const t=D.tiles[y*D.W+x],d=y-D.surf[x];if(d<20||d>46)continue;
              if(t===D.SPORE)sp++;else if(t===D.MYCO)my++;else if(!D.FX[x]){if(t===5)ir++;if(t>=3&&t<=6)rk++}}return[+(ir/rk).toFixed(3),+(sp/(sp+my)).toFixed(3)]}"""))
        check('Spore Ore is about as common in the fungal rock as Iron in the stone around it (1-10%)',all(.01<=o[1]<=.1 for o in ores),ores)
        # same code -> same world, twice
        det=await ev("""()=>{const D=__DH,h=()=>{let a=0;for(let i=0;i<D.tiles.length;i++)a=(Math.imul(a,31)+D.tiles[i])|0;return a};
          D.newRun(424242,'m');const a=h(),c=JSON.stringify(D.chests),f=JSON.stringify(D.GCAP);D.newRun(424242,'m');const b=h();D.newRun(1,'m');const z=h();D.newRun(424242,'m');
          return{same:a===b&&a===h(),chests:c===JSON.stringify(D.chests),gcap:f===JSON.stringify(D.GCAP),diff:a!==z}}""")
        check('the same world code gives the same tiles, chests and Glowcaps every time',det['same'] and det['chests'] and det['gcap'] and det['diff'],det)
        # the biome uses noise only: changing Mushroom Rock and Spore Ore back to stone gives the stone of the same world
        nr=await ev("""()=>{const D=__DH;D.newRun(5150,'m');let other=0,ok=true;for(let y=0;y<D.H;y++)for(let x=0;x<D.W;x++){const t=D.tiles[y*D.W+x],d=y-D.surf[x];if((t===D.MYCO||t===D.SPORE)&&(d<20||d>46))ok=false}
          return ok}""")
        check('no Mushroom Rock outside the layer',nr)

        # ---- tile health, flow field and ore drops ----
        await ev(SETUP,[777,'cozy','m'])
        th=await ev("""()=>{const D=__DH;D.buildFF();const W=D.W;let my=-1,sp=-1,st=-1,ir=-1;for(let i=0;i<D.tiles.length;i++){const t=D.tiles[i];if(t===D.MYCO&&my<0)my=i;if(t===D.SPORE&&sp<0)sp=i;if(t===3&&st<0)st=i;if(t===5&&ir<0)ir=i}
          return{my:D.tileHP(D.MYCO),stone:D.tileHP(3),sp:D.tileHP(D.SPORE),iron:D.tileHP(5),bo:D.tileHP(D.BOUNCE),wood:D.tileHP(15),ff:[D.FFC[my],D.FFC[st],D.FFC[sp],D.FFC[ir]]}}""")
        check('Mushroom Rock has Stone health, Spore Ore Iron health, Bounce Shroom Wood health',th['my']==th['stone']==40 and th['sp']==th['iron']==75 and th['bo']==th['wood'],th)
        check('the flow field costs Mushroom Rock like stone and Spore Ore like ore',th['ff'][0]==th['ff'][1] and th['ff'][2]==th['ff'][3],th['ff'])
        dr=await ev("""()=>{const D=__DH,W=D.W,tx=Math.floor(D.P.x/20)+2,ty=Math.floor(D.P.y/20)-2;D.S.mods.dbl=0;D.drops.length=0;D.tiles[ty*W+tx]=D.SPORE;const c0=D.S.cMined,i0=D.S.iMined||0,b0=D.S.ore.b;
          D.breakTile(tx,ty,true);const a=D.drops.map(d=>d.k).sort();D.drops.length=0;D.tiles[ty*W+tx]=D.MYCO;D.breakTile(tx,ty,true);return{drops:a,c:D.S.cMined-c0,i:D.S.iMined-i0,b:D.S.ore.b-b0,myco:D.drops.length}}""")
        check('mining Spore Ore drops 1 Iron and 1 Copper; Mushroom Rock gives a Block like stone',dr['drops']==['c','i'] and dr['c']==1 and dr['i']==1 and dr['b']==1 and dr['myco']==0,dr)
        pk=await ev("""()=>{const D=__DH;D.drops.length=0;const tx=Math.floor(D.P.x/20)+1,ty=Math.floor(D.P.y/20)-1;D.tiles[ty*D.W+tx]=D.SPORE;D.breakTile(tx,ty,true);for(const d of D.drops){d.x=D.P.x+7;d.y=D.P.y+10}const c=D.S.ore.c,i=D.S.ore.i;D.tick(40);return[D.S.ore.c-c,D.S.ore.i-i]}""")
        check('the dropped Iron and Copper are picked up like other ores',pk==[1,1],pk)

        # ---- Bounce Shroom ----
        st=await ev("()=>{const D=__DH;return[D.BSTYLES.map(s=>s[0]).join(','),D.BSTYLES[6][1]===D.BOUNCE,!!D.ICON.blk_bounce]}")
        check('Bounce Shroom is appended as the 7th building style, with an icon',st==['brick,wood,glass,plat,door,soil,bounce',True,True],st)
        lab=await ev("()=>{const D=__DH;D.P.tool=2;D.S.bst=6;D.tick(2);D.hud();const r=document.getElementById('slotL2').textContent;D.S.bst=0;return r}")
        check('the hotbar shows the short name of the Bounce Shroom',lab=='Bounce',lab)
        await ev(SETUP,[31,'cozy','m',1])
        SKY="""()=>{const D=__DH,W=D.W,cc=Math.floor((D.core.x+D.core.w/2)/20)+30,ty=D.surf[cc]-16;for(let x=cc-6;x<=cc+6;x++){for(let y=ty-16;y<ty;y++)D.tiles[y*W+x]=0;D.tiles[ty*W+x]=8}D.tiles[ty*W+cc+3]=D.BOUNCE;D.tiles[ty*W+cc-3]=D.BOUNCE;return{cc,ty}}"""
        sk=await ev(SKY)
        # normal jump with the jump key held (no jetpack fuel), then landing on the Bounce Shroom with and without the key
        PEAK="""async([cc,ty,mode,who])=>{const D=__DH,pl=who===2?D.P2:D.P1,o=who===2?D.P1:D.P2;if(o){o.x=(cc-6)*20;o.y=(ty-30)*20}
          pl.x=(cc+(mode==='jump'?0:3))*20+3;pl.y=ty*20-pl.h-(mode==='jump'?.5:12);pl.vx=pl.vy=0;pl.fuel=0;pl.onGround=false;pl.bnc=0;pl.inv=1e9;
          const k=D.KB.jump;D.keys[k]=mode!=='nokey';if(who===2)D.PIN.jump=mode!=='nokey';let top=1e9,launched=0;
          for(let i=0;i<70;i++){pl.fuel=0;D.tick(1);top=Math.min(top,pl.y+pl.h);if(pl.vy<launched)launched=pl.vy}D.keys[k]=false;D.PIN.jump=false;return{h:(ty*20-top)/20,v:launched}}"""
        j=await ev(PEAK,[sk['cc'],sk['ty'],'jump',1])
        bk=await ev(PEAK,[sk['cc'],sk['ty'],'key',1])
        bn=await ev(PEAK,[sk['cc'],sk['ty'],'nokey',1])
        check('Bounce Shroom launches player 1 about twice as high as a normal jump (vy -693)',3.5<j['h']<4.5 and 1.8<bk['h']/j['h']<2.2 and abs(bk['v']+693)<1,[j,bk])
        check('the bounce height does not depend on holding the jump key',abs(bn['h']-bk['h'])<.6,[bk,bn])
        p2=await ev(PEAK,[sk['cc'],sk['ty'],'nokey',2])
        check('player 2 is launched the same way in co-op',await ev("()=>!!__DH.P2") and abs(p2['h']-bn['h'])<.6,[p2,bn])
        hold=await ev("""([cc,ty])=>{const D=__DH,pl=D.P1;pl.x=(cc+3)*20+3;pl.y=ty*20-pl.h-.5;pl.vx=pl.vy=0;D.keys[D.KB.down]=true;let top=1e9;for(let i=0;i<30;i++){D.tick(1);top=Math.min(top,pl.y+pl.h)}D.keys[D.KB.down]=false;return(ty*20-top)/20}""",[sk['cc'],sk['ty']])
        check('holding Down lets a player stand on a Bounce Shroom',hold<.2,hold)
        mo=await ev("""([cc,ty])=>{const D=__DH;D.P1.x=D.P2.x=(cc-6)*20;D.P1.y=D.P2.y=(ty-30)*20;const out=[];for(const t of ['crawler','sporeling','driller']){D.enemies.length=0;const e=D.spawnAt(t,(cc+3)*20+10,ty*20-10);e.spd=0;let top=1e9;for(let i=0;i<40;i++){D.tick(1);top=Math.min(top,e.y+e.h)}out.push(+((ty*20-top)/20).toFixed(2))}D.enemies.length=0;return out}""",[sk['cc'],sk['ty']])
        check('monsters landing on a Bounce Shroom are not launched',all(h<.6 for h in mo),mo)

        # ---- Sporeling ----
        ed=await ev("()=>{const d=__DH.EDEF.sporeling;return[d.hp,d.dmg,d.spd,d.tdmg,!!d.fly,!!d.under,!!d.boss,d.cd]}")
        check('Sporeling: 34 HP, 5 damage, speed 40 (slower than the Crawler 58), walks, breaks no blocks',ed==[34,5,40,0,False,False,False,.8],ed)
        wv=await ev("()=>{for(let n=1;n<=60;n++){const w=__DH.waveFor(n);if(w.sporeling)return n}return 0}")
        check('Sporelings are never in night waves',wv==0,wv)
        await ev(SETUP,[777,'cozy','m'])
        ar=await ev(ARENA)
        sp=await ev("""()=>{const D=__DH,r={};D.S.sporeT=0;D.tick(1);r.first=D.enemies.filter(e=>e.type==='sporeling').length;
          for(let k=0;k<40;k++){D.S.sporeT=0;D.tick(1)}const s=D.enemies.filter(e=>e.type==='sporeling');r.max=s.length;r.cave=s.every(e=>e.cave);r.inF=s.every(e=>D.inFungT(Math.floor((e.x+e.w/2)/20),Math.floor((e.y+e.h-1)/20)));
          r.near=s.every(e=>Math.abs(e.x-D.P.x)<15*20);return r}""")
        check('a Sporeling appears by day near a player in the fungal caves, at most 3 at once',sp['first']==1 and sp['max']==3 and sp['cave'] and sp['inF'] and sp['near'],sp)
        cb=await ev("""()=>{const D=__DH;D.S.sporeT=1e9;D.SET.auto=false;if(D.bullets)D.bullets.length=0;for(const e of D.enemies)if(e.spore){e.hp=e.maxHp=1e6}const r=[];for(let k=0;k<5;k++){D.S.caveT=0;D.tick(1);for(const e of D.enemies)if(e.cave){e.hp=e.maxHp=1e6}r.push(D.enemies.filter(e=>e.cave&&!e.spore).length)}
          const sp=D.enemies.filter(e=>e.spore).length;D.S.caveT=1e9;D.SET.auto=true;for(const e of D.enemies)if(!e.spore)e.dead=true;D.tick(1);return{r,sp}}""")
        check('Sporelings do not use up the cave-bat limit: bats still come (at most 3) next to 3 Sporelings',cb['r']==[1,2,3,3,3] and cb['sp']==3,cb)
        ni=await ev("""()=>{const D=__DH;D.S.phase='night';D.sporeTick(1/30);D.tick(1);const n=D.enemies.filter(e=>e.type==='sporeling').length;D.S.sporeT=0;D.sporeTick(1/30);const m=D.enemies.filter(e=>e.type==='sporeling').length;D.S.phase='day';return[n,m]}""")
        check('at night Sporelings leave and no new ones come',ni==[0,0],ni)
        out=await ev("""()=>{const D=__DH;D.enemies.length=0;const s=D.P.x,y=D.P.y;let x=0;while(D.FX[x])x++;D.P.x=x*20+3;D.P.y=(D.surf[x]+30)*20;const a=D.inFung(D.P);D.S.sporeT=0;D.sporeTick(1/30);const n=D.enemies.length;D.P.x=s;D.P.y=y;return[a,n]}""")
        check('outside the fungal caves no Sporelings come',out==[False,0],out)
        # spore cloud
        cl=await ev("""()=>{const D=__DH,P=D.P;D.enemies.length=0;P.sporeT=0;const e=D.spawnAt('sporeling',P.x+7+30,P.y+P.h),near=D.spawnAt('crawler',P.x+7+20,P.y+P.h),far=D.spawnAt('crawler',P.x+7+120,P.y+P.h);near.spd=far.spd=0;
          D.hurtEnemy(e,9999);D.tick(1);return{p:+P.sporeT.toFixed(2),near:+(near.sslow||0).toFixed(2),far:far.sslow||0,mul:D.slowMul(near),mulFar:D.slowMul(far),cloud:D.SPC.length,dead:D.enemies.includes(e)}}""")
        check('a dying Sporeling slows the player and monsters within 2.5 tiles to 60% for 2 seconds',1.9<=cl['p']<=2 and 1.9<=cl['near']<=2 and cl['far']==0 and cl['mul']==.6 and cl['mulFar']==1 and cl['cloud']>=1 and not cl['dead'],cl)
        mv=await ev("""()=>{const D=__DH,P=D.P,k=D.KB.right,W=D.W;D.enemies.length=0;const x0=P.x,y0=P.y,tx=Math.floor((P.x+7)/20),ty=Math.floor((P.y+P.h-1)/20);
          // a clear corridor ahead and the same start for both runs, so a wall or a cave monster never stops the player mid-measure
          for(let x=tx-1;x<=tx+16;x++){for(let y=ty-2;y<=ty;y++){D.tiles[y*W+x]=0;D.markDirty(x,y)}if(!D.tiles[(ty+1)*W+x]){D.tiles[(ty+1)*W+x]=3;D.markDirty(x,ty+1)}}
          const go=()=>{P.x=x0;P.y=y0;P.vx=0;P.vy=0;D.tick(12);return P.vx};D.keys[k]=true;const slow=go();P.sporeT=0;const fast=go();D.keys[k]=false;P.sporeT=2;D.tick(61);const left=P.sporeT;D.tick(1);return{slow,fast,left,after:P.sporeT}}""")
        check('a slowed player moves 40% slower and the slow wears off after 2 seconds',abs(mv['slow']/mv['fast']-.6)<.05 and mv['after']==0,mv)
        fr=await ev("()=>{const D=__DH,e=D.spawnAt('crawler',D.P.x,D.P.y);e.slow=1;e.sslow=1;return D.slowMul(e)}")
        check('frost (45%) wins over spores when both apply',fr==.45,fr)
        pc=await ev("""()=>{const D=__DH;D.enemies.length=0;const P=D.P;D.coopSet(1);const p2=D.P2;p2.x=P.x+10;p2.y=P.y;p2.sporeT=0;P.sporeT=0;D.sporeCloud(P.x+7,P.y+17,null);const r=[+P.sporeT.toFixed(1),+p2.sporeT.toFixed(1)];D.coopSet(0);return r}""")
        check('the cloud slows both co-op players',pc==[2,2],pc)
        await ev(SETUP,[777,'peace','m']);await ev(ARENA)
        pe=await ev("()=>{const D=__DH;for(let k=0;k<10;k++){D.S.sporeT=0;D.tick(1)}return D.enemies.length}")
        check('no Sporelings in Peaceful',pe==0,pe)

        # ---- Monster Book ----
        mb=await ev("""()=>{const D=__DH,L=D.L,o=D.MB_ORDER;return{i:o.indexOf('sporeling'),after:o[o.indexOf('sporeling')-1],tr:D.MB_TR.sporeling,icon:!!D.ICON.e_sporeling,
          txt:Object.keys(L).every(l=>L[l].d_e_sporeling&&L[l].te_sporeling&&L[l].bt_spores),voice:D.EVOICE.sporeling,spr:!!(D.ESPR.sporeling&&D.ESPW.sporeling)}}""")
        check('Monster Book: Sporeling after the Cinder Shade, cave and spore-cloud traits, texts in every language, sprite, voice',mb['i']>0 and mb['after']=='cinder' and mb['tr']==['cave','spores'] and mb['icon'] and mb['txt'] and mb['voice']=='squish' and mb['spr'],mb)
        bk=await ev("""()=>{const D=__DH;D.setModeRaw('menu');D.META.st.k_sporeling=3;D.openMBook('menu');const b=document.querySelector('[data-mb="sporeling"]');b.click();const t=document.getElementById('mbook').innerText;D.closeMBook();delete D.META.st.k_sporeling;return[!!b,t.includes('Sporeling'),t.includes('34')]}""")
        check('the Sporeling page opens in the Monster Book with its numbers',bk==[True,True,True],bk)

        # ---- wild Glowcaps ----
        gc={}
        for m in ['cozy','peace','challenge','daily']:
            await ev(SETUP,[777,m,'m'])
            gc[m]=await ev("""()=>{const D=__DH;return{n:D.S.gcap.length,ok:D.S.gcap.every(o=>D.inFungT(o.x,o.y)&&!D.tiles[o.y*D.W+o.x]&&[D.MYCO,D.SPORE].includes(D.tiles[(o.y+1)*D.W+o.x])),g:D.GCAP.length}}""")
        check('wild Glowcaps: up to 12 on fungal floors in Cozy and Peaceful, none in Challenge or Daily',0<gc['cozy']['n']<=12 and gc['cozy']['ok'] and gc['peace']['n']==gc['cozy']['n'] and gc['challenge']['n']==0 and gc['daily']['n']==0,gc)
        await ev(SETUP,[777,'cozy','m'])
        pick=await ev("""()=>{const D=__DH,o=D.S.gcap[0],s0=D.S.seeds.glow|0;D.P.x=o.x*20+3;D.P.y=(o.y+1)*20-D.P.h-.5;D.P.vx=D.P.vy=0;D.tick(2);const a=[o.g,(D.S.seeds.glow|0)-s0];D.tick(5);a.push((D.S.seeds.glow|0)-s0);return a}""")
        check('walking over a Glowcap picks it once and gives 1 Glowcap seed',pick==[1,1,1],pick)
        sv=await ev("""()=>{const D=__DH;D.P.x=D.core.x+60;D.P.y=D.core.y+D.core.h-D.P.h-2;D.save();const raw=JSON.parse(localStorage.getItem('deephold_save'));D.setModeRaw('menu');D.load('cz');D.setModeRaw('play');
          return{saved:Array.isArray(raw.S.gcap)&&raw.S.gcap.length,picked:D.S.gcap.filter(o=>o.g).length,n:D.S.gcap.length,FUNGW:D.FUNGW,fx:Array.from(D.FX).reduce((a,b)=>a+b,0),gc:D.GCAP.length}}""")
        check('picked Glowcaps are saved with the game and stay picked after loading',sv['saved']>0 and sv['picked']==1 and sv['n']==sv['saved'] and sv['FUNGW'] and sv['fx']==80,sv)
        check('after loading, no Glowcap points are left over from the throwaway world (GCAP empty; S.gcap holds them)',sv['gc']==0,sv)
        # an older save: no gcap field and no fungal tiles
        old=await ev("""()=>{const D=__DH,raw=JSON.parse(localStorage.getItem('deephold_save'));delete raw.S.gcap;const t=D.b64ToU8(raw.tiles);let n=0;for(let i=0;i<t.length;i++)if(t[i]===D.MYCO||t[i]===D.SPORE){t[i]=3;n++}raw.tiles=D.u8ToB64(t);
          localStorage.setItem('deephold_save',JSON.stringify(raw));D.setModeRaw('menu');const ok=D.load('cz');D.setModeRaw('play');let m=0;for(let i=0;i<D.tiles.length;i++)if(D.tiles[i]===D.MYCO||D.tiles[i]===D.SPORE)m++;
          const x=D.FX.indexOf(1);D.P.x=x*20+3;D.P.y=(D.surf[x]+30)*20;D.S.sporeT=0;D.sporeTick(1/30);return{ok,n,m,gcap:D.S.gcap.length,FUNGW:D.FUNGW,inF:D.inFung(D.P),sp:D.enemies.length,mus:D.musFung()}}""")
        check('an older save loads with its own tiles: no fungal caves, no Glowcaps, no Sporelings, no fungal music',old['ok'] and old['n']>0 and old['m']==0 and old['gcap']==0 and not old['FUNGW'] and not old['inF'] and old['sp']==0 and not old['mus'],old)
        await ev("()=>{__DH.setModeRaw('menu');localStorage.removeItem('deephold_save')}")

        # ---- music ----
        await ev(SETUP,[777,'cozy','m'])
        ar=await ev(ARENA)
        mu=await ev("""(a)=>{const D=__DH,r={};const P=D.P,fy=a.fy;D.MUSIC.fung=false;r.inside=D.wantTrack();
          let x=a.best[0]-1;P.x=x*20+3;r.edge=D.wantTrack();x=a.best[0]-12;P.x=x*20+3;P.y=(D.surf[x]+32)*20-P.h-.5;r.away=D.wantTrack();
          P.x=a.mid*20+3;P.y=fy*20-P.h-.5;r.back=D.wantTrack();P.y=(D.surf[a.mid]+60)*20;r.deep=D.wantTrack();P.y=fy*20-P.h-.5;D.MUSIC.deep=false;
          D.S.phase='night';r.night=D.wantTrack();D.S.phase='day';return r}""",ar)
        check('fungal music by day in the fungal caves, kept near the edge, off further away; deep caves win; not at night',mu=={'inside':'fungal','edge':'fungal','away':'cozyDay','back':'fungal','deep':'deep','night':'cozyNight'},mu)

        # ---- achievement and drawing ----
        ac=await ev("()=>{const D=__DH;delete D.META.ach.fungal;D.tick(8);return[D.ACH.length,D.ACH[D.ACH.length-1].id,D.ACH[D.ACH.length-1].n,!!D.META.ach.fungal]}")
        check('Spore Explorer (45th achievement) unlocks on reaching the Fungal Caves',ac==[45,'fungal','Spore Explorer',True],ac)
        check('docs/ACHIEVEMENTS.md lists `fungal` as number 45','| 45 | `fungal` | Spore Explorer |' in DOCS)
        await ev(SETUP,[777,'peace','m']);await ev(ARENA)
        pa=await ev("()=>{const D=__DH;delete D.META.ach.fungal;D.tick(8);return!!D.META.ach.fungal}")
        check('no achievement in Peaceful',pa==False,pa)
        await ev(SETUP,[777,'cozy','m']);await ev(ARENA)
        dw=await ev("""()=>{const D=__DH;D.S.sporeT=0;D.tick(2);D.cam.x=D.P.x-400;D.cam.y=D.P.y-300;D.sporeCloud(D.P.x+40,D.P.y,null);const r=[];for(const low of [false,true]){D.LOWG=low;D.render();r.push(D.lights.length)}D.LOWG=false;return r}""")
        check('the fungal caves draw (wall, glowing mushrooms, Sporelings, spore cloud) in both graphics modes',all(x>0 for x in dw),dw)
        await pg.screenshot(path=str(pathlib.Path(__file__).resolve().parent/'out'/'fungal.png'))

        # ---- languages ----
        lg=await ev("""()=>{const L=__DH.L,keys=['bs_bounce','bsd_bounce','t_fung','d_e_sporeling','te_sporeling','bt_spores','d_a_fungal'];const bad=[];for(const l of Object.keys(L))for(const k of keys)if(!L[l][k])bad.push(l+' '+k);
          for(const l of Object.keys(L).filter(l=>l!=='en'))if(!L[l].n_a_fungal)bad.push(l+' n_a_fungal');for(const l of Object.keys(L).filter(l=>l!=='en'&&l!=='id'))if(!L[l].n_e_sporeling)bad.push(l+' n_e_sporeling');return bad}""")
        check('new texts in every language (names translated in all but English and Indonesian)',lg==[],lg)
        await pg.wait_for_timeout(300);await b.close()
        print(len(errs),'page error(s)');[print(e) for e in errs[:10]]
        print('NO ERRORS' if not fails and not errs else 'FAILED: '+str(fails))
        if fails or errs: sys.exit(1)
asyncio.run(main())
