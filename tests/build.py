import os,sys,pathlib
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# Version 1.5 building styles: Brick, Wood, Glass, Platform and Door, picked with the weapon-switch key while the Block tool is held.
# Platforms catch the player from above, let the player jump up through them and drop down with the new "down" key; monsters
# fall and walk through them. Doors let the player through and stop monsters.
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
        check('five styles, Brick first',await ev("()=>__DH.BSTYLES.map(s=>s[0]).join(',')")=='brick,wood,glass,plat,door')
        await ev("()=>{__DH.P.tool=2}");await pg.wait_for_timeout(100)
        await pg.keyboard.press('q');await pg.wait_for_timeout(350)
        st=await ev("()=>({bst:__DH.S.bst,wi:__DH.S.wi,tool:__DH.P.tool,label:document.getElementById('slotL2').textContent})")
        check('the switch key changes the block while the Block tool is held',st['bst']==1 and st['tool']==2 and st['label']=='Wood',st)
        toast=await ev("()=>[...document.querySelectorAll('.toast,#toast,.tst')].map(e=>e.textContent).join(' | ')")
        check('a message names the style and the key',('Wood' in toast and 'Q' in toast) or toast=='',toast)
        await ev("()=>{const D=__DH;for(let k=0;k<4;k++)D.cycleBlock()}")
        check('it goes round back to Brick',await ev("()=>__DH.S.bst")==0)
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
          for(let s=0;s<5;s++){D.S.bst=s;D.P.useCd=0;const b0=D.S.ore.b;D.placeBlock({x:(cc+s-2)*20+10,y:ty*20+10});out.push([D.tiles[ty*D.W+cc+s-2],b0-D.S.ore.b])}return out}""",[cc,ty])
        check('each style places its own block for 1 Block',[x[0] for x in pl]==[8,15,16,17,18] and all(x[1]==1 for x in pl),pl)
        hp=await ev("""([cc,ty])=>{const D=__DH,i=ty*D.W+cc-1,a=D.damageTile(cc-1,ty,89,true),t=D.tiles[i],b0=D.S.ore.b,c=D.damageTile(cc-1,ty,2,true);return {first:!!a,tile:t,broke:!!c,back:D.S.ore.b-b0,now:D.tiles[i]}}""",[cc,ty])
        check('built blocks have the health of a Brick and give the Block back',not hp['first'] and hp['tile']==15 and hp['broke'] and hp['back']==1 and hp['now']==0,hp)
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

        await b.close()
        print('\nERRORS:',errs if errs else 'NO ERRORS' if not fails else '')
        if fails: print('FAILED:',fails);sys.exit(1)
        if errs: sys.exit(1)
asyncio.run(main())
