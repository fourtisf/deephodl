import os,sys,pathlib
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# Combat fixes from the v1.3.5 audit: monsters on a roof over the Core dig down, upgraded mines only go off inside
# their blast, fast shots do not pass through 1-tile walls, the mortar fires while a monster stands next to it,
# a destroyed turret does not raise the next price, a falling turret never shares a cell with another one,
# a Burrower that breaks into the player's tunnel follows it (the game's hook), and hits leave blood (Settings > Blood).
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
        await ev("()=>__DH.setModeRaw('menu')")
        print(len(errs),'page error(s)');[print(e) for e in errs[:10]]
        await b.close()
        print('NO ERRORS' if not fails and not errs else 'FAILED: '+str(fails))
asyncio.run(main())
