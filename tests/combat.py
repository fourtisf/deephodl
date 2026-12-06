import os,sys,pathlib
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# Combat fixes from the v1.3.5 audit: monsters on a roof over the Core dig down, upgraded mines only go off inside
# their blast, fast shots do not pass through 1-tile walls, the mortar fires while a monster stands next to it,
# a destroyed turret does not raise the next price, a falling turret never shares a cell with another one,
# a Burrower that breaks into the player's tunnel follows it (the game's hook), hits leave blood (Settings > Blood),
# killed monsters tip over and fade, hit-stop pauses only the frame loop, and the monster voices are as quiet as the old sounds.
SETUP="""(seed)=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode='challenge';D.start(seed);D.setModeRaw('play');D.S.tip=null;
  D.S.ore.c=999;D.S.ore.i=999;D.S.ore.x=999;D.turrets.length=0;D.enemies.length=0;D.S.spawnQ=[];D.P.inv=1e9}"""
TOP="const T=D.tiles,W=240,top=x=>{for(let y=0;y<130;y++)if(T[y*W+x])return y;return 129},c=Math.floor((D.core.x+D.core.w/2)/20);"
PLACE="const place=(k,tx)=>{D.openShop();D.buy('t:'+k);D.mouse.x=tx*20+10-D.cam.x;D.mouse.y=(top(tx)-1)*20+10-D.cam.y;D.tryPlace();D.setModeRaw('play');return D.turrets.find(q=>q.type===k&&q.tx===tx)};"
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        pg=await b.new_page(viewport={'width':1280,'height':800});errs=[];fails=[]
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        pg.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
        ev=pg.evaluate
        def check(name,ok,detail=''):
            print(('ok   ' if ok else 'FAIL ')+name+(f' -> {detail}' if detail!='' else ''))
            if not ok: fails.append(name)
        await pg.goto(GAME);await ev("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1')}");await pg.reload();await pg.wait_for_timeout(400)
        # a roof over the Core: a monster standing on it digs down and reaches the Core
        await ev(SETUP,4242)
        rf=await ev("""()=>{const D=__DH;"""+TOP+"""const cy=Math.floor((D.core.y+D.core.h)/20),roof=cy-5;
          for(let x=c-3;x<=c+2;x++){T[roof*W+x]=8;D.markDirty(x,roof)}for(let y=roof;y<cy;y++){T[y*W+c-3]=8;T[y*W+c+2]=8;D.markDirty(c-3,y);D.markDirty(c+2,y)}
          D.S.phase='night';D.S.t=999;D.core.maxHp=D.core.hp=1e9;const e=D.spawnAt('crawler',c*20,roof*20-.5);e.hp=e.maxHp=1e9;
          for(let s=0;s<90&&D.core.hp>=1e9;s++){D.P.inv=1e9;D.P.x=20*20;D.P.y=0;D.P.vy=0;D.tick(30)}return {hit:D.core.hp<1e9,roof:[...Array(6)].map((_,k)=>T[roof*W+c-3+k]).join('')}}""")
        check('a monster on a roof over the Core digs down and reaches it',rf['hit'],rf)
        # an upgraded mine only goes off when the monster is inside its blast, so it always does damage
        await ev(SETUP,4242)
        mn=await ev("""()=>{const D=__DH;"""+TOP+PLACE+"""const tx=c+20,m=place('mine',tx);D.upgradeTurret(m);D.upgradeTurret(m);
          D.S.phase='day';D.S.t=1e9;D.core.maxHp=D.core.hp=1e9;D.tick(40);const e=D.spawnAt('crawler',(tx+10)*20,top(tx+10)*20-.5);e.hp=e.maxHp=1e6;
          for(let i=0;i<600&&D.turrets.includes(m);i++){D.P.inv=1e9;D.P.x=20*20;D.P.y=0;D.tick(1)}return {lvl:m.lvl,gone:!D.turrets.includes(m),dmg:Math.round(1e6-e.hp)}}""")
        check('an upgraded mine goes off inside its blast and hurts the monster',mn['lvl']==3 and mn['gone'] and mn['dmg']>0,mn)
        # railgun shots stop at a 1-tile wall
        await ev(SETUP,4242)
        rl=await ev("""()=>{const D=__DH,T=D.tiles,W=240,S=D.S,P=D.P,y0=80;for(let y=y0-4;y<=y0+4;y++)for(let x=60;x<=110;x++){T[y*W+x]=0;D.markDirty(x,y)}
          for(let y=y0-4;y<=y0+4;y++){T[y*W+85]=3;D.markDirty(85,y)}S.weapons=['blaster','rail'];S.wi=1;S.phase='day';S.t=999;let hits=0;
          for(let k=0;k<20;k++){D.enemies.length=0;const e=D.spawnAt('brute',95*20,(y0+5)*20);e.hp=e.maxHp=1e9;e.spd=0;
           P.x=70*20+k*.5;P.y=(y0+5)*20-P.h-.01;P.vx=0;P.vy=0;P.fireCd=0;P.dead=false;P.onGround=true;D.cam.x=P.x-400;D.cam.y=P.y-300;
           D.mouse.x=e.x+e.w/2-D.cam.x;D.mouse.y=e.y+17-D.cam.y;D.mouse.l=true;D.tick(1);D.mouse.l=false;D.tick(20);if(e.hp<1e9)hits++}return hits}""")
        check('railgun shots do not pass through a 1-tile wall',rl==0,rl)
        # the mortar keeps firing at a monster further away while another one stands right next to it
        await ev(SETUP,4242)
        mo=await ev("""()=>{const D=__DH;"""+TOP+PLACE+"""const tx=c+20;place('mortar',tx);D.S.phase='day';D.S.t=1e9;
          const a=D.spawnAt('crawler',(tx-1)*20+10,top(tx-1)*20-.5);a.hp=a.maxHp=1e9;a.spd=0;const f=D.spawnAt('brute',(tx+9)*20+10,top(tx+9)*20-.5);f.hp=f.maxHp=1e9;f.spd=0;
          for(let i=0;i<300;i++){D.P.inv=1e9;D.P.x=20*20;D.P.y=0;D.tick(1)}return Math.round(1e9-f.hp)}""")
        check('the mortar fires at a monster in range while another stands next to it',mo>0,mo)
        # a turret destroyed by monsters does not raise the next one's price
        await ev(SETUP,4242)
        ow=await ev("""()=>{const D=__DH;"""+TOP+PLACE+"""const before=D.tCost('bolt').c,t=place('bolt',c+12),built=D.tCost('bolt').c;t.hp=1;D.S.phase='night';D.P.x=40*20;
          const e=D.spawnAt('crawler',t.x+30,t.y+20);e.hp=e.maxHp=1e9;for(let i=0;i<300&&D.turrets.includes(t);i++)D.tick(1);
          return {before,built,destroyed:!D.turrets.includes(t),after:D.tCost('bolt').c}}""")
        check('a turret destroyed by monsters does not raise the next price',ow['destroyed'] and ow['built']>ow['before'] and ow['after']==ow['before'],ow)
        # a turret that falls stops on top of another turret instead of sharing its cell
        await ev(SETUP,4242)
        st=await ev("""()=>{const D=__DH;"""+TOP+PLACE+"""const tx=c+14,a=place('bolt',tx),y=top(tx);T[(y-1)*W+tx]=3;D.markDirty(tx,y-1);const b=place('frost',tx);
          if(!b)return {placed:false};T[(y-1)*W+tx]=0;D.markDirty(tx,y-1);D.S.phase='day';D.S.t=1e9;D.tick(5);return {placed:true,a:[a.tx,a.ty],b:[b.tx,b.ty]}}""")
        check('a falling turret rests on the turret below it',st.get('placed') and st['b'][1]==st['a'][1]-1,st)
        # a Burrower that breaks into the player's tunnel races along it instead of digging a corridor under it
        await ev(SETUP,4242)
        bt=await ev("""()=>{const D=__DH;"""+TOP+"""const R=top(c+4)+7;for(let x=c+4;x<=c+40;x++){T[R*W+x]=0;D.markDirty(x,R)}for(let y=top(c+4);y<=R;y++){T[y*W+c+4]=0;D.markDirty(c+4,y)}
          D.S.phase='night';D.S.t=999;D.core.maxHp=D.core.hp=1e9;D.buildFF();const e=D.spawnAt('burrower',(c+38)*20+10,(R+1)*20+18);e.hp=e.maxHp=1e9;e.tx=c+38;e.ty=R+1;
          let inT=0,under=0,reach=-1;for(let s=0;s<600;s++){D.P.inv=1e9;D.P.x=(c-30)*20;D.P.y=0;D.P.vy=0;D.tick(1);if(!D.enemies.includes(e))break;if(e.ty===R)inT++;else if(e.ty===R+1)under++;if(reach<0&&e.tx<=c+6)reach=s}
          return {inT,under,reach}}""")
        check('a Burrower in the player\'s tunnel races along it to the Core',bt['reach']>=0 and bt['inT']>bt['under'],bt)
        # blood: hits spray drops that leave stains on the ground, a kill leaves a pool, and the Blood setting turns it off
        await ev(SETUP,4242)
        bl=await ev("""()=>{const D=__DH;"""+TOP+"""const tx=c+16,e=D.spawnAt('crawler',tx*20+10,top(tx)*20-.5);e.hp=e.maxHp=1e9;e.spd=0;D.S.phase='day';D.S.t=1e9;
          for(let i=0;i<6;i++){D.hurtEnemy(e,12,60);D.tick(3)}D.tick(40);const on=D.stains.length,btn=document.getElementById('tBlood');btn.click();const cleared=D.stains.length;
          for(let i=0;i<6;i++){D.hurtEnemy(e,12,60);D.tick(3)}const off={drops:D.parts.filter(p=>p.bl).length,stains:D.stains.length,cleared};btn.click();
          e.hp=1;D.hurtEnemy(e,5);D.tick(40);return {on,off,pool:D.stains.some(s=>s.w>8)}}""")
        check('hits leave blood on the ground, a kill leaves a pool, the Blood setting turns it off',bl['on']>0 and bl['off']=={'drops':0,'stains':0,'cleared':0} and bl['pool'],bl)
        # death animation: a killed monster is knocked away, tips over and fades; it is not a monster any more; a Bomber explodes without one
        await ev(SETUP,4242)
        da=await ev("""()=>{const D=__DH;"""+TOP+"""const tx=c+16,e=D.spawnAt('crawler',tx*20+10,top(tx)*20-.5),bm=D.spawnAt('bomber',(tx+8)*20+10,top(tx+8)*20-.5);D.S.phase='day';D.S.t=1e9;
          e.hp=1;D.hurtEnemy(e,5,60);const n1=D.corpses.length;bm.hp=1;D.hurtEnemy(bm,5);const n2=D.corpses.length;D.tick(12);const m=D.corpses[0];
          const r={n1,n2,alive:D.enemies.filter(q=>!q.dead).length,moved:m?Math.round(m.x-(tx*20+10)):0,tilted:m?Math.abs(m.rot)>.5:false};D.tick(30);r.left=D.corpses.length;return r}""")
        check('a killed monster tips over and fades away, a Bomber has no corpse',da['n1']==1 and da['n2']==1 and da['alive']==0 and da['moved']>0 and da['tilted'] and da['left']==0,da)
        # hit-stop pauses the frame loop for a moment; tick() (used by the tests and soaks) is not affected
        await ev(SETUP,4242)
        hs=await ev("()=>{const D=__DH;D.S.phase='day';D.S.t=1e9;D.hitStop(.3);const t0=D.S.time;D.tick(3);return {set:D.HSTOP,t0,t1:D.S.time}}")
        await pg.wait_for_timeout(150);mid=await ev("()=>__DH.S.time")
        await pg.wait_for_timeout(1500);end=await ev("()=>__DH.S.time")
        check('hit-stop pauses the game for a moment, then it runs on',hs['set']>=.3 and hs['t1']>hs['t0'] and abs(mid-hs['t1'])<1e-9 and end>mid+.1,[hs,mid,end])
        # monster voices: every recipe makes a sound, and none is louder than the old sound effects allow
        vo=await ev("""async()=>{const D=__DH,SR=48000,out={};for(const k in D.VOICE){const ac=new OfflineAudioContext(2,SR*2.4,SR),nb=ac.createBuffer(1,SR*.5,SR),dd=nb.getChannelData(0);for(let i=0;i<dd.length;i++)dd[i]=Math.random()*2-1;
          const g=ac.createGain();g.gain.value=1.414*D.VVOL[k];const pn=ac.createStereoPanner();g.connect(pn);pn.connect(ac.destination);D.VOICE[k](ac,0,g,nb,1);const b=await ac.startRendering();let pk=0;
          for(let c=0;c<2;c++){const x=b.getChannelData(c);for(let i=0;i<x.length;i++)pk=Math.max(pk,Math.abs(x[i]))}out[k]=+pk.toFixed(3)}
          out.types=Object.values(D.EVOICE).every(v=>v in D.VOICE);return out}""")
        check('monster voices all sound and stay below the old loudest effects',vo.pop('types') and all(.003<v<.15 for v in vo.values()),vo)
        # Shop cards show the real numbers: damage, speed and range of a new turret (with the player's bonuses) and of each weapon
        await ev(SETUP,4242)
        sc=await ev("""()=>{const D=__DH;D.S.mods.tdmg*=1.2;D.S.mods.dmg*=1.25;D.S.blaster=4;D.openShop();
          const card=k=>Object.fromEntries([...document.querySelector('[data-buy="'+k+'"]').closest('.card').querySelectorAll('.tstats span')].map(s=>[s.dataset.st,s.querySelector('b').textContent]));
          const out={t:{},w:{}};for(const k of Object.keys(D.TDEF)){const st=D.tStat({type:k,lvl:1});out.t[k]={card:card('t:'+k),dmg:st.dmg,rate:st.rate,range:st.range}}
          for(const k of Object.keys(D.WDEF)){D.S.weapons=[k];D.S.wi=0;D.P.fireCd=0;D.bullets.length=0;D.shells.length=0;D.fire();const sh=D.bullets[0]||D.shells[0],w=D.wStat(k);
            out.w[k]={card:card('w:'+k),dmg:w.dmg,rate:w.rate,n:w.n,shot:sh?sh.dmg:null,cd:D.P.fireCd,count:D.bullets.length+D.shells.length}}
          D.setModeRaw('play');return out}""")
        f=lambda n:str(round(n)) if n>=10 else ('%.1f'%n).rstrip('0').rstrip('.')
        tb=[k for k,v in sc['t'].items() if v['card']['dmg']!=f(v['dmg']) or v['card']['rng']!=(f(v['range']) if k!='spike' else 'Touch') or v['card']['spd']!=('Once' if k=='mine' else f(v['rate'])+'/s')]
        check('turret cards: damage, speed and range match tStat() with the bonuses (Bolt 9 x 1.2 = 10.8 -> 11)',not tb and sc['t']['bolt']['card']['dmg']=='11',[tb,{k:v['card'] for k,v in sc['t'].items()}])
        wb=[k for k,v in sc['w'].items() if v['shot'] is None or abs(v['shot']-v['dmg'])>1e-9 or abs(v['cd']-1/v['rate'])>1e-9 or v['count']!=v['n'] or v['card']['dmg']!=f(v['dmg'])+(' ×%d'%v['n'] if v['n']>1 else '') or v['card']['spd']!=f(v['rate'])+'/s' or v['card']['dps']!=f(v['dmg']*v['n']*v['rate'])]
        check('weapon cards: damage per shot, shots per second and DPS are what fire() really does (Blaster level 4: 3 shots)',not wb and sc['w']['blaster']['n']==3,[wb,sc['w']])
        check('weapon numbers unchanged by the WFIRE table',await ev("()=>JSON.stringify(__DH.WFIRE)")=='{"blaster":[11,5.5,1],"scatter":[7.5,1.5,6],"arc":[24,2,1],"rail":[75,0.8,1],"rocket":[48,1.1,1],"lance":[30,3,1]}')
        # Shop cards stay tidy in every language, on a desktop and on a phone: nothing cut off or outside the card, and the
        # stat rows of the cards in one grid row line up
        CHK="""()=>{const bad=[];for(const tab of ['def','arm','up','vil']){document.querySelector('#shopTabs [data-stab='+tab+']').click();
          const cards=[...document.querySelectorAll('#shop [data-pane='+tab+'] .card.sc')];if(!cards.length)bad.push(tab+' no cards');
          for(const c of cards){const C=c.getBoundingClientRect();for(const e of c.querySelectorAll('.tstats span,.tstats i,.tstats b,.cf,.buy,.cost span')){const r=e.getBoundingClientRect();if(r.left<C.left-1||r.right>C.right+1)bad.push(tab+' outside: '+e.tagName+' '+e.textContent);if(e.scrollWidth>e.clientWidth+1)bad.push(tab+' cut off: '+e.tagName+' '+e.textContent)}}
          const rows={};for(const c of cards){const y=Math.round(c.getBoundingClientRect().top);const st=c.querySelector('.tstats')||c.querySelector('.cf');(rows[y]=rows[y]||[]).push(Math.round(st.getBoundingClientRect().top))}
          for(const y in rows)if(new Set(rows[y]).size>1)bad.push(tab+' stat/price rows not aligned '+rows[y])}return bad}"""
        lay={}
        for vw,vh in [(1280,720),(844,390)]:
            for lg in ['en','id','es','zh','de','ru']:
                q=await b.new_page(viewport={'width':vw,'height':vh});q.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
                await q.goto(GAME);await q.wait_for_function("()=>!!window.__DH")
                await q.evaluate("(lg)=>{__DH.setModeRaw('menu');localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_set',JSON.stringify({lang:lg}))}",lg);await q.reload();await q.wait_for_function("()=>!!window.__DH")
                await q.evaluate("()=>{const D=__DH;D.META.sel.mode='challenge';D.start(4242);D.setModeRaw('play');D.S.tut=-1;D.S.blaster=6;D.S.mods.dmg*=3;D.openShop()}");await q.wait_for_timeout(500)
                r=await q.evaluate(CHK)
                if r: lay[f'{lg} {vw}x{vh}']=r
                await q.evaluate("()=>__DH.setModeRaw('menu')");await q.close()
        check('Shop cards (all 4 tabs): stats and prices fit and line up in 6 languages at 1280x720 and 844x390 (strong Blaster x3)',not lay,lay)
        await ev("()=>__DH.setModeRaw('menu')")
        print(len(errs),'page error(s)');[print(e) for e in errs[:10]]
        await b.close()
        print('NO ERRORS' if not fails and not errs else 'FAILED: '+str(fails))
asyncio.run(main())
