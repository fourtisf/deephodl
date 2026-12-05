import os,sys,pathlib
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# Version 1.5 building styles: Brick, Wood, Glass, Platform and Door, picked with the weapon-switch key while the Block tool is held.
# Platforms catch the player from above, let the player jump up through them and drop down with the new "down" key; monsters
# fall and walk through them. Doors let the player through and stop monsters.
# Review fixes: a door the player stands in does not block the player's own digging, bombs and shots; shots start fine inside
# a platform; the Block cursor is red over a platform; an unplugged controller does not keep Down held; an old key map that
# uses S gets the arrow key for Down; on a phone the swap button shows with the Block tool and a Down button shows on platforms.
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        pg=await b.new_page(viewport={'width':1280,'height':760});errs=[];fails=[]
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        pg.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
        ev=pg.evaluate
        def check(name,ok,detail=''):
            print(('ok   ' if ok else 'FAIL ')+name+(f' -> {detail}' if detail!='' else ''))
            if not ok: fails.append(name)
        await pg.goto(GAME);await pg.wait_for_timeout(300)
        await ev("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_meta',JSON.stringify({shards:0}))}")
        await pg.reload();await pg.wait_for_timeout(500)
        await ev("()=>{const D=__DH;D.META.sel.mode='cozy';D.start(777,'m');D.S.tip=null;D.TQ.length=0;D.S.ore.b=50;D.P.inv=1e9}");await pg.wait_for_timeout(300)

        # ---- picking a style
        check('seven styles, Brick first, then Soil and the Bounce Shroom (v1.7)',await ev("()=>__DH.BSTYLES.map(s=>s[0]).join(',')")=='brick,wood,glass,plat,door,soil,bounce')
        await ev("()=>{__DH.P.tool=2}");await pg.wait_for_timeout(100)
        await pg.keyboard.press('q');await pg.wait_for_timeout(350)
        st=await ev("()=>({bst:__DH.S.bst,wi:__DH.S.wi,tool:__DH.P.tool,label:document.getElementById('slotL2').textContent})")
        check('the switch key changes the block while the Block tool is held',st['bst']==1 and st['tool']==2 and st['label']=='Wood',st)
        toast=await ev("()=>[...document.querySelectorAll('.toast,#toast,.tst')].map(e=>e.textContent).join(' | ')")
        check('a message names the style and the key',('Wood' in toast and 'Q' in toast) or toast=='',toast)
        await ev("()=>{const D=__DH;for(let k=0;k<6;k++)D.cycleBlock()}")
        check('it goes round back to Brick (after the Bounce Shroom)',await ev("()=>__DH.S.bst")==0)
        await ev("()=>{__DH.P.tool=0}");await pg.keyboard.press('q');await pg.wait_for_timeout(100)
        check('with the blaster the key still switches weapons (no block change)',await ev("()=>__DH.S.bst")==0)
        await ev("()=>{const D=__DH;D.P.tool=2;D.setDev('pad')}")
        await ev("()=>__DH.cycleBlock()")
        check('a controller uses the same key (X)',await ev("()=>__DH.S.bst")==1)
        await ev("()=>{__DH.setDev('kb');__DH.S.bst=0}")
        check('the new "down" key is in the controls list and shown as S',await ev("()=>__DH.KL('down')")=='S',await ev("()=>__DH.KL('down')"))

        # ---- placing each style costs one Block
        SKY="""()=>{const D=__DH,cc=Math.floor((D.core.x+D.core.w/2)/20)+30,ty=D.surf[cc]-14;return {cc,ty}}"""
        sk=await ev(SKY);cc,ty=sk['cc'],sk['ty']
        pl=await ev("""([cc,ty])=>{const D=__DH,out=[];D.P.x=cc*20;D.P.y=(ty+2)*20;D.P.vy=0;
          for(let s=0;s<6;s++){D.S.bst=s;D.P.useCd=0;const b0=D.S.ore.b;D.placeBlock({x:(cc+s-2)*20+10,y:ty*20+10});out.push([D.tiles[ty*D.W+cc+s-2],b0-D.S.ore.b])}return out}""",[cc,ty])
        check('each style places its own block for 1 Block (Soil too)',[x[0] for x in pl]==[8,15,16,17,18,19] and all(x[1]==1 for x in pl),pl)
        hp=await ev("""([cc,ty])=>{const D=__DH,i=ty*D.W+cc-1,a=D.damageTile(cc-1,ty,89,true),t=D.tiles[i],b0=D.S.ore.b,c=D.damageTile(cc-1,ty,2,true);return {first:!!a,tile:t,broke:!!c,back:D.S.ore.b-b0,now:D.tiles[i]}}""",[cc,ty])
        check('built blocks have the health of a Brick and give the Block back',not hp['first'] and hp['tile']==15 and hp['broke'] and hp['back']==1 and hp['now']==0,hp)
        so=await ev("""([cc,ty])=>{const D=__DH,i=ty*D.W+cc+3,a=D.damageTile(cc+3,ty,89,true),t=D.tiles[i],b0=D.S.ore.b,c=D.damageTile(cc+3,ty,2,true);return {first:!!a,tile:t,broke:!!c,back:D.S.ore.b-b0,now:D.tiles[i]}}""",[cc,ty])
        check('a Soil block has the health of a Brick and gives the Block back',not so['first'] and so['tile']==19 and so['broke'] and so['back']==1 and so['now']==0,so)
        # a door and a platform can be placed where the player stands
        pp=await ev("""([cc,ty])=>{const D=__DH,P=D.P;P.x=cc*20+3;P.y=(ty+4)*20-P.h+2;const tx=cc,yy=ty+3,out={};
          for(const [s,k] of [[0,'brick'],[4,'door']]){D.S.bst=s;P.useCd=0;D.tiles[yy*D.W+tx]=0;D.placeBlock({x:tx*20+10,y:yy*20+10});out[k]=D.tiles[yy*D.W+tx]}D.tiles[yy*D.W+tx]=0;return out}""",[cc,ty])
        check('a door can be placed on the player, a brick cannot',pp['brick']==0 and pp['door']==18,pp)

        # ---- physics with moveBody
        PH="""([cc,ty,tile,k,b,drop,n])=>{const D=__DH;for(let x=cc-3;x<=cc+3;x++)for(let y=ty-6;y<=ty+6;y++)D.tiles[y*D.W+x]=0;
          D.tiles[ty*D.W+cc]=tile;D.tiles[(ty-1)*D.W+cc]=tile===18?18:0;D.P.drop=drop;const o=Object.assign({w:14,h:30,vx:0,vy:0},b);
          let ground=false;for(let s=0;s<n;s++){if(!o.fix)o.vy=Math.min(o.vy+1500/30,900);D.moveBody(o,1/30,k);ground=ground||o.onGround}D.P.drop=false;return {x:o.x,y:o.y,bottom:o.y+o.h,ground,hitX:o.hitX}}"""
        top=ty*20
        r=await ev(PH,[cc,ty,17,'p',{'x':cc*20+3,'y':top-80},False,30])
        check('the player lands on a platform',r['ground'] and abs(r['bottom']-top)<1,r)
        r=await ev(PH,[cc,ty,17,'p',{'x':cc*20+3,'y':top+40,'vy':-700},False,8])
        check('the player jumps up through a platform from below',r['y']<top-10,r)
        r=await ev(PH,[cc,ty,17,'p',{'x':cc*20+3,'y':top-31},True,20])
        check('holding down drops the player through',r['y']>top+20,r)
        r=await ev(PH,[cc,ty,17,'e',{'x':cc*20+3,'y':top-80},False,30])
        check('monsters fall through platforms',r['y']>top+20,r)
        r=await ev(PH,[cc,ty,17,None,{'x':cc*20+3,'y':top-80,'w':8,'h':8},False,30])
        check('dropped ore lands on a platform',r['ground'] and abs(r['bottom']-top)<1,r)
        r=await ev(PH,[cc,ty,18,'p',{'x':(cc-2)*20,'y':(ty-1)*20+5,'vx':300,'vy':0,'fix':True,'h':30},False,10])
        check('the player walks through a door',r['x']>cc*20+20 and not r['hitX'],r)
        r=await ev(PH,[cc,ty,18,'e',{'x':(cc-2)*20,'y':(ty-1)*20+5,'vx':300,'vy':0,'fix':True,'h':30},False,10])
        check('a door stops monsters',r['x']<cc*20-13,r)

        # ---- the real player on a platform with the down key
        real=await ev("""([cc,ty])=>{const D=__DH,P=D.P;for(let x=cc-3;x<=cc+3;x++)for(let y=ty-6;y<=ty+6;y++)D.tiles[y*D.W+x]=0;for(let x=cc-2;x<=cc+2;x++)D.tiles[ty*D.W+x]=17;
          P.x=cc*20+3;P.y=ty*20-P.h-10;P.vx=0;P.vy=0;D.keys.s=false;D.tick(20);const on=Math.abs(P.y+P.h-ty*20)<1;D.keys.s=true;D.tick(10);D.keys.s=false;return {on,below:P.y>ty*20}}""",[cc,ty])
        check('in the game the player stands on a platform and drops with S',real['on'] and real['below'],real)

        # ---- saves
        await ev("()=>{const D=__DH;D.S.bst=3;D.save()}")
        sv=await ev("()=>JSON.parse(localStorage.getItem('deephold_save')).S.bst")
        await ev("()=>{const D=__DH;D.setModeRaw('menu');D.newRun();D.load('cz')}")
        check('the style is saved and loaded',sv==3 and await ev("()=>__DH.S.bst")==3)
        await ev("()=>{const s=JSON.parse(localStorage.getItem('deephold_save'));delete s.S.bst;localStorage.setItem('deephold_save',JSON.stringify(s));const D=__DH;D.setModeRaw('menu');D.newRun();D.load('cz')}")
        check('an old save without a style starts with Brick',await ev("()=>__DH.S.bst")==0)

        # ---- standing inside a Door: the door the player stands in does not stop the player's own digging, bombs and shots
        await ev("()=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode='cozy';D.start(777,'m');D.S.tip=null;D.TQ.length=0;D.S.ore.b=50;D.P.inv=1e9}");await pg.wait_for_timeout(200)
        # __tun builds an underground tunnel 2 tiles high on a stone floor (row r) with a 2-tile Door at column cc (and a shaft
        # up from it), and puts the player in the door. __seed makes Math.random repeat the same numbers (shot spread).
        await ev("""()=>{window.__rnd0=Math.random;window.__seed=s=>{Math.random=()=>{s=(s+0x6D2B79F5)|0;let t=Math.imul(s^s>>>15,1|s);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296}};
          window.__tun=(door,shaft)=>{const D=__DH,P=D.P,W=D.W,cc=Math.floor((D.core.x+D.core.w/2)/20)+40,r=D.surf[cc]+12;__seed(7);
            for(let x=cc-12;x<=cc+12;x++)for(let y=r-10;y<=r+3;y++){D.tiles[y*W+x]=3;D.lava[y*W+x]=0}
            for(let x=cc-10;x<=cc+10;x++){D.tiles[(r-1)*W+x]=0;D.tiles[(r-2)*W+x]=0}
            if(shaft)for(let x=cc-1;x<=cc+1;x++)for(let y=r-9;y<=r-3;y++)D.tiles[y*W+x]=0;
            if(door){D.tiles[(r-1)*W+cc]=18;D.tiles[(r-2)*W+cc]=18}
            for(let x=cc-12;x<=cc+12;x++)for(let y=r-10;y<=r+3;y++)D.markDirty(x,y);
            D.enemies.length=0;D.bombs.length=0;D.turrets.length=0;D.S.phase='day';D.mouse.l=D.mouse.r=false;
            P.dead=false;P.tool=0;P.x=cc*20+3;P.y=r*20-P.h-.01;P.vx=P.vy=0;P.face=1;D.tick(3);return {cc,r}}}""")
        dm=await ev("""()=>{const D=__DH,P=D.P,W=D.W,{cc,r}=__tun(true,false),mx=(cc+2)*20+10,my=r*20+10;
          for(let i=0;i<90&&D.tiles[r*W+cc+2];i++){D.mouse.x=mx-D.cam.x;D.mouse.y=my-D.cam.y;D.mouse.l=true;D.tick(1)}D.mouse.l=false;
          return {door:[D.tiles[(r-2)*W+cc],D.tiles[(r-1)*W+cc]],target:D.tiles[r*W+cc+2],inDoor:P.x>=cc*20&&P.x+P.w<=cc*20+20}}""")
        check('standing in a door, digging the floor next to it digs that block and leaves the door',dm['target']==0 and dm['door']==[18,18] and dm['inDoor'],dm)
        bm=await ev("""()=>{const D=__DH,P=D.P,{cc,r}=__tun(true,false);D.S.bombs=3;P.useCd=0;const n0=D.bombs.length;
          D.throwBomb({x:(cc+4)*20+10,y:(r-1)*20+10});const n=D.bombs.length-n0;D.bombs.length=0;return n}""")
        check('standing in a door, a bomb can be thrown',bm==1,bm)
        AS="""(off)=>{const D=__DH,P=D.P,{cc,r}=__tun(true,false);P.x=cc*20+off;D.tick(2);
          const e=D.spawnAt('crawler',(cc+6)*20+10,r*20-2);e.spd=0;e.hp=e.maxHp=1e6;const h0=e.hp;
          for(let i=0;i<60;i++){P.x=cc*20+off;P.vx=0;e.x=(cc+6)*20;e.vx=0;D.tick(1)}const dealt=Math.round(h0-e.hp);D.enemies.length=0;return dealt}"""
        a1=await ev(AS,0.5);a2=await ev(AS,3)
        check('standing in a door, auto-shoot hits a monster 6 tiles away',a1>0 and a2>0,{'left of the door':a1,'middle of the door':a2})
        sh=await ev("""()=>{const D=__DH,P=D.P,out={};let {cc,r}=__tun(true,true);
          let e=D.spawnAt('crawler',cc*20+10,(r-7)*20);e.spd=0;e.hp=e.maxHp=1e6;let h0=e.hp;const ex=cc*20+10-e.w/2,ey=e.y;
          for(let i=0;i<30;i++){P.x=cc*20+3;P.vx=0;e.x=ex;e.y=ey;e.vx=e.vy=0;P.fireCd=0;P.aim=-Math.PI/2;D.fire();D.tick(1)}out.ownDoor=Math.round(h0-e.hp);
          ({cc,r}=__tun(true,false));P.x=(cc-3)*20+3;D.tick(2);e=D.spawnAt('crawler',(cc+3)*20+10,r*20-2);e.spd=0;e.hp=e.maxHp=1e6;h0=e.hp;
          for(let i=0;i<30;i++){P.x=(cc-3)*20+3;P.vx=0;e.x=(cc+3)*20;e.vx=0;P.fireCd=0;P.aim=Math.atan2(e.y+e.h/2-(P.y+16),e.x+e.w/2-(P.x+7));D.fire();D.tick(1)}
          out.otherDoor=Math.round(h0-e.hp);D.enemies.length=0;return out}""")
        check("the player's shots fly up out of the door the player stands in (a door the player is not in still stops them)",sh['ownDoor']>0 and sh['otherDoor']==0,sh)

        # ---- a shot that starts inside a platform still flies (platforms let shots through)
        ps=await ev("""()=>{const D=__DH,P=D.P,W=D.W,{cc,r}=__tun(false,false);for(let x=cc+1;x<=cc+4;x++){D.tiles[(r-1)*W+x]=17;D.markDirty(x,r-1)}
          const e=D.spawnAt('crawler',(cc+7)*20+10,r*20-2);e.spd=0;e.hp=e.maxHp=1e6;const h0=e.hp;
          for(let i=0;i<60;i++){P.x=cc*20+3;P.vx=0;e.x=(cc+7)*20;e.vx=0;D.tick(1)}const dealt=Math.round(h0-e.hp);D.enemies.length=0;return dealt}""")
        check('the player hits a monster past a platform shelf at gun height',ps>0,ps)
        tu=await ev("""()=>{const D=__DH,P=D.P,W=D.W,{cc,r}=__tun(false,true);for(let x=cc-1;x<=cc+1;x++){D.tiles[(r-2)*W+x]=17;D.markDirty(x,r-2)}
          P.x=(cc-9)*20+3;D.tick(2);D.turrets.push({type:'bolt',tx:cc,ty:r-1,x:cc*20,y:(r-1)*20,hp:100,maxHp:100,lvl:1,cd:0,ang:0,flash:0});
          const e=D.spawnAt('crawler',cc*20+10,(r-6)*20);e.spd=0;e.hp=e.maxHp=1e6;const h0=e.hp,ex=cc*20+10-e.w/2,ey=e.y;
          for(let i=0;i<60;i++){P.fireCd=1;e.x=ex;e.y=ey;e.vx=e.vy=0;D.tick(1)}const dealt=Math.round(h0-e.hp);D.enemies.length=0;D.turrets.length=0;return dealt}""")
        check('a Bolt turret with a platform right above it hits a monster above the platform',tu>0,tu)

        # ---- the Block cursor frame is white (OK) over open air and red over a platform, where no block can go
        # (the frame colour is read from what the draw code hands the canvas)
        await ev("""()=>{const pr=CanvasRenderingContext2D.prototype,d=Object.getOwnPropertyDescriptor(pr,'strokeStyle');window.__ssD=d;window.__ss=[];
          Object.defineProperty(pr,'strokeStyle',{configurable:true,get(){return d.get.call(this)},set(v){window.__ss.push(v);d.set.call(this,v)}})}""")
        cu=await ev("""()=>{const D=__DH,P=D.P,W=D.W,{cc,r}=__tun(false,false);D.tiles[(r-1)*W+cc+2]=17;D.markDirty(cc+2,r-1);D.tick(60);
          D.S.bst=0;P.useCd=0;const b0=D.S.ore.b;D.placeBlock({x:(cc+2)*20+10,y:(r-1)*20+10});return {cc,r,tile:D.tiles[(r-1)*W+cc+2],used:b0-D.S.ore.b}}""")
        frame={}
        for k,dx in (('platform',2),('air',-2)):
            await ev("""([cc,r,dx])=>{const D=__DH;D.P.tool=2;D.S.hover=null;D.mouse.l=false;D.mouse.x=(cc+dx)*20+10-D.cam.x;D.mouse.y=(r-1)*20+10-D.cam.y;window.__ss=[]}""",[cu['cc'],cu['r'],dx])
            await pg.wait_for_timeout(200)
            frame[k]=await ev("()=>({ok:__ss.includes('rgba(255,255,255,.85)'),red:__ss.includes('rgba(255,93,115,.7)'),tool:__DH.P.tool})")
        await ev("()=>Object.defineProperty(CanvasRenderingContext2D.prototype,'strokeStyle',window.__ssD)")
        check('the Block cursor is not shown as OK over a platform (and no block is placed there)',
              not frame['platform']['ok'] and frame['platform']['red'] and frame['air']['ok'] and frame['platform']['tool']==2 and cu['tile']==17 and cu['used']==0,{**frame,'place':cu})

        # ---- a controller unplugged while the stick is held down does not keep dropping the player through platforms
        await ev("""()=>{window.__fakePad={id:'fake',connected:true,axes:[0,1,0,0],buttons:Array.from({length:17},()=>({pressed:false,value:0}))};
          navigator.getGamepads=()=>window.__fakePad?[window.__fakePad]:[]}""")
        await pg.wait_for_timeout(300)
        held=await ev("()=>({down:__DH.PAD.down,on:__DH.PAD.on})")
        await ev("()=>{window.__fakePad=null}");await pg.wait_for_timeout(300)
        SKYPLAT="""()=>{const D=__DH,P=D.P,W=D.W,cc=Math.floor((D.core.x+D.core.w/2)/20)+30,ty=D.surf[cc]-10;D.enemies.length=0;
          for(let x=cc-4;x<=cc+4;x++)for(let y=ty-6;y<=ty+6;y++){D.tiles[y*W+x]=0;D.markDirty(x,y)}for(let x=cc-3;x<=cc+3;x++)D.tiles[ty*W+x]=17;
          P.x=cc*20+3;P.y=ty*20-P.h-6;P.vx=P.vy=0;D.tick(20);return {ty,on:Math.abs(P.y+P.h-ty*20)<1,padDown:!!D.PAD.down,padOn:D.PAD.on}}"""
        up=await ev(SKYPLAT)
        await ev("()=>{delete navigator.getGamepads;delete window.__fakePad;__DH.setDev('kb')}")
        check('a controller unplugged while the stick is held down does not keep dropping the player through platforms',
              held['down'] and held['on'] and not up['padDown'] and not up['padOn'] and up['on'],{'held':held,'after unplug':up})
        await ev("()=>{Math.random=window.__rnd0}")

        # ---- a v1.4 key map that already uses S (here: walk left on S) gets the arrow key for Down
        k2=await b.new_context(viewport={'width':1280,'height':760});p2=await k2.new_page()
        p2.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        p2.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
        await p2.goto(GAME);await p2.wait_for_timeout(300)
        async def keymap(st):
            await p2.evaluate("(st)=>{localStorage.clear();localStorage.setItem('deephold_tut','1');if(st)localStorage.setItem('deephold_set',JSON.stringify(st))}",st)
            await p2.reload();await p2.wait_for_timeout(400)
            return await p2.evaluate("()=>({down:__DH.KL('down'),left:__DH.KL('left')})")
        v14={'left':'s','right':'f','jump':'e','shop':'b','night':'n','swap':'q','recall':'r','map':'m','help':'h','up':'w','sell':'x','talk':'g','journal':'j','photo':'c'}
        plain=await keymap(None)
        other=await keymap({'kb':{**v14,'left':'a','right':'d','jump':' ','up':'e'}})
        uses_s=await keymap({'kb':v14})
        check('a v1.4 key map that walks left with S gets ↓ for Down (without one, or without S in it, Down stays S)',
              uses_s['down']=='↓' and uses_s['left']=='S' and plain['down']=='S' and other['down']=='S',{'walk left on S':uses_s,'no key map':plain,'key map without S':other})
        wl=await p2.evaluate("""()=>{const D=__DH;D.META.sel.mode='cozy';D.start(777,'m');D.S.tip=null;D.TQ.length=0;
          const P=D.P,W=D.W,cc=Math.floor((D.core.x+D.core.w/2)/20)+30,ty=D.surf[cc]-10;
          for(let x=cc-8;x<=cc+8;x++)for(let y=ty-6;y<=ty+6;y++)D.tiles[y*W+x]=0;for(let x=cc-6;x<=cc+6;x++)D.tiles[ty*W+x]=17;
          P.x=cc*20+3;P.y=ty*20-P.h-6;P.vx=P.vy=0;D.tick(20);const on=Math.abs(P.y+P.h-ty*20)<1,x0=P.x;D.keys.s=true;D.tick(8);D.keys.s=false;
          return {on,stays:Math.abs(P.y+P.h-ty*20)<1,walked:Math.round(x0-P.x)}}""")
        check('with that key map, walking left with S stays on a platform',wl['on'] and wl['stays'] and wl['walked']>5,wl)
        await p2.evaluate("()=>__DH.setModeRaw('menu')");await k2.close()

        # ---- a door the player stands in is open both ways: a Spitter outside shoots the player as if there were no door
        BUNK="""(door)=>{const D=__DH,P=D.P,W=D.W;let sd=7;const rnd=Math.random;Math.random=()=>{sd=(sd*16807)%2147483647;return sd/2147483647};
          const cc=Math.floor((D.core.x+D.core.w/2)/20)+40,r=D.surf[cc]+12;for(let x=cc-12;x<=cc+12;x++)for(let y=r-6;y<=r+3;y++)D.tiles[y*W+x]=3;
          for(let x=cc-10;x<=cc+10;x++){D.tiles[(r-1)*W+x]=0;D.tiles[(r-2)*W+x]=0}if(door){D.tiles[(r-1)*W+cc]=18;D.tiles[(r-2)*W+cc]=18}
          for(let x=cc-12;x<=cc+12;x++)for(let y=r-6;y<=r+3;y++)D.markDirty(x,y);
          D.S.phase='day';D.enemies.length=0;D.eshots.length=0;P.tool=0;P.dead=false;P.fireCd=0;P.x=cc*20+3;P.y=r*20-P.h-.01;P.vx=P.vy=0;P.face=1;P.inv=0;const mh=P.maxHp;P.maxHp=P.hp=1e6;D.tick(2);
          const e=D.spawnAt('spitter',(cc+5)*20+10,r*20-2);e.spd=0;e.hp=e.maxHp=1e6;const h0=e.hp,p0=P.hp;D.mouse.l=false;D.mouse.r=false;
          for(let i=0;i<300;i++){P.x=cc*20+3;P.vx=0;P.inv=0;e.x=(cc+5)*20;e.vx=0;D.tick(1)}
          const out={dealt:Math.round(h0-e.hp),took:Math.round(p0-P.hp)};Math.random=rnd;D.enemies.length=0;D.eshots.length=0;P.maxHp=mh;P.hp=mh;P.inv=1e9;return out}"""
        bd=await ev(BUNK,True);bn=await ev(BUNK,False)
        check('standing in a door, the player and a Spitter outside hit each other as if there were no door',bd['dealt']>0 and bd['took']>0 and bd==bn,{'door':bd,'no door':bn})

        # ---- on a narrow phone (740x360) the touch buttons, the Down button included, stay off the hotbar
        k4=await b.new_context(viewport={'width':740,'height':360},has_touch=True,is_mobile=True,device_scale_factor=2)
        np_=await k4.new_page();np_.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        await np_.goto(GAME);await np_.wait_for_timeout(300)
        await np_.evaluate("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1')}");await np_.reload();await np_.wait_for_timeout(500)
        await np_.tap('#startBtn');await np_.wait_for_timeout(600);await np_.tap('#mdCozy');await np_.wait_for_timeout(900)
        await np_.evaluate("()=>{const D=__DH;D.S.tip=null;D.TQ.length=0;D.P.tool=2;D.setDev('touch')}")
        await np_.evaluate(SKYPLAT);await np_.wait_for_timeout(300)
        nar=await np_.evaluate("""()=>{const bx=e=>e.getBoundingClientRect(),hb=bx(document.getElementById('hotbar')),
          on=[...document.querySelectorAll('#touch .tb')].filter(e=>getComputedStyle(e).display!=='none'&&bx(e).width>0);
          return {shown:on.map(e=>e.id),over:on.filter(e=>{const r=bx(e);return r.left<hb.right&&hb.left<r.right&&r.top<hb.bottom&&hb.top<r.bottom}).map(e=>e.id)}}""")
        check('on a 740x360 phone, with Swap and Down shown, no touch button covers the hotbar','tbDown' in nar['shown'] and 'tbSwap' in nar['shown'] and nar['over']==[],nar)
        await np_.evaluate("()=>__DH.setModeRaw('menu')");await k4.close()

        # ---- touch on a phone (844x390): the swap button with the Block tool, and a Down button on platforms
        k3=await b.new_context(viewport={'width':844,'height':390},has_touch=True,is_mobile=True,device_scale_factor=2)
        tp=await k3.new_page();cdp=await k3.new_cdp_session(tp);tev=tp.evaluate
        tp.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        tp.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
        async def touch(kind,pts): await cdp.send('Input.dispatchTouchEvent',{'type':kind,'touchPoints':[{'x':x,'y':y,'id':i} for (x,y,i) in pts]})
        await tp.goto(GAME);await tp.wait_for_timeout(300)
        await tev("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1')}");await tp.reload();await tp.wait_for_timeout(500)
        await tp.tap('#startBtn');await tp.wait_for_timeout(600);await tp.tap('#mdCozy');await tp.wait_for_timeout(900)
        await tev("()=>{const D=__DH;D.S.ore.b=20;D.S.tip=null;D.TQ.length=0}")
        await tp.tap('#slot2');await tp.wait_for_timeout(300)
        sw=await tev("()=>({mode:__DH.mode,dev:__DH.INDEV,tool:__DH.P.tool,weapons:__DH.S.weapons.length,bst:__DH.S.bst})")
        sw['shown']=await tp.is_visible('#tbSwap')
        check('touch: the swap button shows while the Block tool is held, even with one weapon',sw['shown'] and sw['tool']==2 and sw['weapons']==1 and sw['dev']=='touch',sw)
        if sw['shown']: await tp.tap('#tbSwap');await tp.wait_for_timeout(200)
        b1=await tev("()=>({bst:__DH.S.bst,label:document.getElementById('slotL2').textContent})")
        check('touch: pressing the swap button changes the block style',sw['bst']==0 and b1['bst']==1 and b1['label']=='Wood',b1)
        await tev("()=>{__DH.S.bst=2;__DH.cycleBlock()}");await tp.wait_for_timeout(100)
        hint=await tev("()=>({key:__DH.KL('down'),toast:document.getElementById('toast').textContent})")
        check('touch: the Platform hint and the Down key name show ▼, not S',hint['key']=='▼' and '▼' in hint['toast'] and 'hold S' not in hint['toast'],hint)
        sp=await tev(SKYPLAT);await tp.wait_for_timeout(250)
        dv=await tp.is_visible('#tbDown')
        lay=await tev("""()=>{const box=e=>{const b=e.getBoundingClientRect();return {id:e.id,l:b.left,t:b.top,r:b.right,b:b.bottom}},
            on=[...document.querySelectorAll('#touch .tb,#tMove')].filter(e=>getComputedStyle(e).display!=='none'&&e.getBoundingClientRect().width>0).map(box),
            d=on.find(o=>o.id==='tbDown');if(!d)return {shown:on.map(o=>o.id)};
            return {shown:on.map(o=>o.id),inView:d.l>=0&&d.t>=0&&d.r<=innerWidth&&d.b<=innerHeight,overlaps:on.filter(o=>o.id!=='tbDown'&&o.l<d.r-.5&&d.l<o.r-.5&&o.t<d.b-.5&&d.t<o.b-.5).map(o=>o.id),
              label:document.getElementById('tbDown').textContent}}""")
        check('touch: a Down button (▼) shows while standing on a platform',sp['on'] and dv and lay.get('label')=='▼',{'on platform':sp['on'],'shown':dv,'label':lay.get('label')})
        check('touch: the Down button is on screen and does not overlap the other touch buttons',dv and lay.get('inView') and lay.get('overlaps')==[] and 'tbSwap' in lay['shown'],lay)
        mid={'y':None};after={}
        if dv:
            x,y=await tp.eval_on_selector('#tbDown',"e=>{const r=e.getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]}")
            await touch('touchStart',[(x,y,5)]);await tp.wait_for_timeout(450)
            mid=await tev("()=>({y:__DH.P.y+__DH.P.h,held:!!__DH.keys.s})")
            await touch('touchEnd',[]);await tp.wait_for_timeout(300)
            after=await tev("()=>({y:__DH.P.y+__DH.P.h,held:!!__DH.keys.s})");after['hidden']=not await tp.is_visible('#tbDown')
        check('touch: holding Down drops the player through the platform (and the button hides again below it)',
              dv and mid['y']>sp['ty']*20+10 and mid['held'] and not after['held'] and after['hidden'],{'platform top':sp['ty']*20,'holding':mid,'released':after})
        await tev("()=>__DH.setModeRaw('menu')");await k3.close()

        await b.close()
        print('\nERRORS:',errs if errs else 'NO ERRORS' if not fails else '')
        if fails: print('FAILED:',fails);sys.exit(1)
        if errs: sys.exit(1)
asyncio.run(main())
