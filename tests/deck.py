# Steam Deck Verified checks at the Deck's 1280x800 screen, in English, German, Russian (the longest) and Japanese:
# 1. every screen fits: no horizontal page scroll, no item outside the screen (or outside its scroller), no clipped text,
#    no overlapping items;
# 2. no text smaller than 9 px (computed font-size x zoom; canvas text checked through fillText);
# 3. controller only: every screen opens with a button focused, every button can be reached with the D-pad (the real
#    padNav()), B leaves the screens it should, How to play is in the pause menu, prompts show controller buttons;
# 4. the world-code field opens Steam's on-screen keyboard (mocked steamBridge.textInput) on the Deck, and the Deck starts
#    on controller labels; without the bridge (browser) A only focuses the field as before;
# 6. a page hidden mid-night (Deck suspend) pauses and saves nothing.
import os,sys,json,pathlib,asyncio
from playwright.async_api import async_playwright
CHROME=os.environ.get("CHROME") or None
URL=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
LANGS=sys.argv[1].split(',') if len(sys.argv)>1 else ['en','de','ru','ja']
MIN_PX=9.0
MOCK="""()=>{const mk=(id,i)=>({id,connected:true,index:i,axes:[0,0,0,0],buttons:Array.from({length:17},()=>({pressed:false,value:0}))});
 window.__gp=mk('Mock Xbox Controller',0);window.__gp2=mk('Mock Xbox Controller 2',1);window.__pads=[window.__gp];navigator.getGamepads=()=>window.__pads}"""
# canvas text on the game canvas: smallest font in CSS px (font px x transform scale / canvas pixel ratio)
CANVAS_SPY="""(()=>{window.__ctxMin=1e9;window.__ctxMinT='';const P=CanvasRenderingContext2D.prototype;for(const fn of ['fillText','strokeText']){const o=P[fn];P[fn]=function(t,...a){try{if(this.canvas&&this.canvas.id==='game'&&String(t).trim()){const m=/(\\d+(?:\\.\\d+)?)px/.exec(this.font),tr=this.getTransform(),k=this.canvas.width/Math.max(1,this.canvas.clientWidth||innerWidth);if(m){const px=parseFloat(m[1])*Math.hypot(tr.a,tr.b)/k;if(px<window.__ctxMin){window.__ctxMin=px;window.__ctxMinT=String(t).slice(0,20)+' '+this.font}}}}catch(e){}return o.call(this,t,...a)}}})()"""

MEASURE=r"""(arg)=>{const root=document.querySelector(arg.root),MIN=arg.min,vw=innerWidth,vh=innerHeight;if(!root)return{err:'no root'};
 const cs=e=>getComputedStyle(e);
 const zoomOf=e=>{let z=1;for(let a=e;a&&a.nodeType===1;a=a.parentElement){const v=parseFloat(cs(a).zoom);if(v&&isFinite(v))z*=v}return z};
 const vis=e=>{if(!e.getClientRects().length)return false;for(let a=e;a&&a.nodeType===1;a=a.parentElement){const s=cs(a);if(s.display==='none'||s.visibility==='hidden'||parseFloat(s.opacity)===0)return false;if(a.classList&&a.classList.contains('hidden'))return false}return true};
 const sel=e=>{let s=e.tagName.toLowerCase();if(e.id)return s+'#'+e.id;if(e.classList.length)s+='.'+[...e.classList].filter(c=>c!=='pf').slice(0,2).join('.');const p=e.parentElement;if(p)s=(p.id?'#'+p.id:p.classList.length?'.'+p.classList[0]:p.tagName.toLowerCase())+'>'+s;return s};
 const own=e=>{let t='';for(const n of e.childNodes)if(n.nodeType===3)t+=n.textContent;return t.replace(/\s+/g,' ').trim()};
 const scrollAnc=e=>{for(let a=e.parentElement;a&&a!==document.body;a=a.parentElement){const s=cs(a);if(/(auto|scroll)/.test(s.overflowY)&&a.scrollHeight>a.clientHeight+1)return a}return null};
 const all=[...root.querySelectorAll('*')].filter(vis);
 const small=[];let minPx=1e9,minSel='';
 for(const e of all){const t=own(e);if(!t||/^(script|style)$/i.test(e.tagName))continue;const r=e.getBoundingClientRect();if(r.width<1||r.height<1)continue;const px=parseFloat(cs(e).fontSize)*zoomOf(e);
  if(px<minPx){minPx=px;minSel=sel(e)}if(px<MIN-0.01)small.push(sel(e)+' '+px.toFixed(2)+'px "'+t.slice(0,24)+'"')}
 const out=[],clip=[];
 for(const e of all){const r=e.getBoundingClientRect();if(r.width<2||r.height<2)continue;const item=e.matches('button,input,kbd')||!!own(e),sa=scrollAnc(e);
  if(item){if(r.right>vw+1||r.left<-1)out.push(sel(e)+' x '+[r.left|0,r.right|0]);else if(!sa&&(r.bottom>vh+1||r.top<-1))out.push(sel(e)+' y '+[r.top|0,r.bottom|0]);
   else if(sa){const v=sa.getBoundingClientRect();if(r.right>v.right+1||r.left<v.left-1)out.push(sel(e)+' x in '+sel(sa))}}
  const s=cs(e);if(e.scrollWidth>e.clientWidth+2&&e.clientWidth>0&&(/(hidden|clip)/.test(s.overflowX)||s.textOverflow==='ellipsis'))clip.push(sel(e)+' '+e.scrollWidth+'>'+e.clientWidth+' "'+e.textContent.trim().slice(0,24)+'"')}
 // overlapping items (buttons and text outside buttons); an inline element that wraps over two lines is skipped (its box is not its shape)
 const items=all.filter(e=>(e.matches('button,input')||(own(e)&&!e.closest('button')))&&!(cs(e).display==='inline'&&e.getClientRects().length>1)).filter(e=>{const r=e.getBoundingClientRect();return r.width>2&&r.height>2});
 const R=items.map(e=>e.getBoundingClientRect()),ov=[];
 for(let i=0;i<items.length;i++)for(let j=i+1;j<items.length;j++){const a=items[i],b=items[j];if(a.contains(b)||b.contains(a))continue;const p=R[i],q=R[j],w=Math.min(p.right,q.right)-Math.max(p.left,q.left),h=Math.min(p.bottom,q.bottom)-Math.max(p.top,q.top);
  if(w>2&&h>2){const sa=scrollAnc(a);if(sa&&sa===scrollAnc(b)){const v=sa.getBoundingClientRect();if(p.bottom<v.top||p.top>v.bottom)continue}ov.push(sel(a)+' / '+sel(b))}}
 return{docSW:document.documentElement.scrollWidth,bodySW:document.body.scrollWidth,vw,minPx:+minPx.toFixed(2),minSel,small,out,clip,ov,z:cs(document.documentElement).getPropertyValue('--z').trim()}}"""

# D-pad reach with the real padNav(): from the default button, every direction from every reached button (scrolling
# long screens as the pad does); sliders skip left/right (that changes their value).
PADREACH=r"""()=>{const D=__DH,it=D.padItems();if(!it.length)return{n:0,reach:0,un:[],focused:false};
 const ae0=document.activeElement,mod=document.getElementById(D.MODAL_OF[D.mode]),focused=!!document.querySelector('.pf')||!!(ae0&&ae0!==document.body&&mod&&mod.contains(ae0));
 const def=it.find(x=>x.classList.contains('primary'))||it.find(x=>x.classList.contains('rec'))||it.find(x=>x.classList.contains('buy'))||it.find(x=>x.classList.contains('mode'))||it[0];
 const seen=new Set([def]),q=[def];
 while(q.length){const c=q.shift();for(const d of 'udlr'){if(c.type==='range'&&(d==='l'||d==='r'))continue;if(!c.isConnected)break;try{c.focus({preventScroll:true})}catch(e){}c.scrollIntoView({block:'nearest'});
  let n=null;for(let k=0;k<8;k++){D.padNav(d);const a=document.activeElement;if(a!==c&&it.includes(a)){n=a;break}if(a!==c)break}
  if(n&&!seen.has(n)){seen.add(n);q.push(n)}}}
 try{def.focus({preventScroll:true});def.scrollIntoView({block:'nearest'})}catch(e){}
 const lab=e=>(e.id?'#'+e.id:e.tagName.toLowerCase()+'.'+e.className.split(' ')[0])+' "'+e.textContent.trim().slice(0,20)+'"';
 return{n:it.length,reach:seen.size,un:it.filter(x=>!seen.has(x)).map(lab).slice(0,10),focused}}"""

PLACE="""()=>{const D=__DH,T=D.tiles,W=D.W||240,c=Math.floor(D.core.x/20),top=x=>{let y=0;while(!T[y*W+x])y++;return y};for(const tx of [c+4,c-4,c+6]){D.openShop();D.buy('t:bolt');D.mouse.x=tx*20+10-D.cam.x;D.mouse.y=(top(tx)-1)*20+10-D.cam.y;D.tryPlace();D.setModeRaw('play');if(D.turrets.length)break}}"""

async def main():
    errs=[];ok=[]
    def check(name,cond,info=''):
        (ok if cond else errs).append(name+('' if cond else f' -- {info}'))
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        for lang in LANGS:
            ctx=await b.new_context(viewport={'width':1280,'height':800},reduced_motion='reduce')
            await ctx.add_init_script(CANVAS_SPY)
            pg=await ctx.new_page()
            pg.on('pageerror',lambda e,lang=lang: errs.append(f'[{lang}] PAGEERROR: '+str(e)))
            ev=pg.evaluate
            async def btn(i,on): await ev(f"()=>{{__gp.buttons[{i}].pressed={str(on).lower()};__gp.buttons[{i}].value={1 if on else 0}}}")
            async def tap(i,hold=90):
                await btn(i,True);await pg.wait_for_timeout(hold);await btn(i,False);await pg.wait_for_timeout(120)
            A,B,START,DOWN=0,1,9,13
            await pg.goto(URL);await pg.wait_for_timeout(300)
            await ev("(lg)=>{localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_set',JSON.stringify({lang:lg}))}",lang)
            await pg.reload();await pg.wait_for_timeout(500)
            await ev(MOCK);await pg.wait_for_timeout(100)
            await tap(DOWN);await pg.wait_for_timeout(100)
            check(f'[{lang}] prompts switch to controller buttons',await ev("()=>__DH.INDEV==='pad'&&__DH.KL('shop')==='Y'&&__DH.T('tu_1').includes('<kbd>Y</kbd>')"),await ev("()=>[__DH.INDEV,__DH.KL('shop')]"))
            check(f'[{lang}] --z is 1 at 1280x800',await ev("()=>getComputedStyle(document.documentElement).getPropertyValue('--z').trim()")=='1')
            async def shot(name,root,back=True,want=None):
                await pg.wait_for_timeout(350)
                mode=await ev("()=>__DH.mode")
                if want and mode!=want: errs.append(f'[{lang}] {name}: expected mode {want}, got {mode}');return
                m=await ev(MEASURE,{'root':root,'min':MIN_PX})
                if 'err' in m: errs.append(f'[{lang}] {name}: {m["err"]}');return
                t=f'[{lang}] {name}'
                check(t+' no horizontal scroll',m['docSW']<=m['vw'] and m['bodySW']<=m['vw'],[m['docSW'],m['bodySW']])
                check(t+' text at least 9 px',not m['small'],m['small'][:4])
                check(t+' nothing outside the screen',not m['out'],m['out'][:4])
                check(t+' no clipped text',not m['clip'],m['clip'][:4])
                check(t+' no overlapping items',not m['ov'],m['ov'][:4])
                if root!='#hud':
                    r=await ev(PADREACH)
                    check(t+' opens with a button focused',r['n']==0 or r['focused'],r)
                    check(t+' every button reachable with the D-pad',r['reach']==r['n'],r)
                    if back:
                        await tap(B);await pg.wait_for_timeout(250)
                        check(t+' B leaves',await ev("()=>__DH.mode")!=mode,mode)
            async def menu():
                await ev("()=>{const D=__DH;if(D.AWAY)D.owHome('quiet');D.setModeRaw('menu');D.refreshMenu();D.setMode('menu')}");await pg.wait_for_timeout(150)
            # saves in three modes, so the mode picker shows its save-slot rows
            for md in ['cozy','challenge','peace']:
                await ev("(md)=>{const D=__DH;D.META.sel.mode=md;D.start(1000+md.length);D.setModeRaw('play');D.S.day=3;D.save();D.setModeRaw('menu')}",md)
            await menu();await shot('menu','#menu',back=False)
            await menu();await ev("()=>__DH.openModes()");await shot('modes','#modes')
            await menu();await ev("()=>__DH.openSettings()");await shot('settings','#settings')
            await menu();await ev("()=>{__DH.META.shards=500;__DH.openLab()}");await shot('lab','#lab')
            for tab in ['gear','sk','pet','mi']:
                await menu();await ev("(t)=>__DH.openHero(t)",tab);await shot('hero_'+tab,'#hero',back=(tab=='gear'))
            await menu();await ev("()=>__DH.openMBook()");await shot('mbook','#mbook')
            await menu();await ev("()=>__DH.openCredits()");await shot('credits','#cred')
            await menu();await ev("()=>__DH.openRecords()");await shot('records','#rec')
            await menu();await ev("()=>__DH.openIntro('menu')");await shot('intro','#intro')
            await menu();await ev("()=>__DH.openPreview()");await shot('topup','#topup')
            async def game(md='cozy',seed=4242):
                await ev("(a)=>{const D=__DH;if(D.AWAY)D.owHome('quiet');D.setModeRaw('menu');D.META.sel.mode=a[0];D.coopSet(0);window.__pads=[window.__gp];D.start(a[1]);D.setModeRaw('play');D.setMode('play');const S=D.S;S.ore.c=3000;S.ore.i=3000;S.ore.x=3000;S.ore.b=300;D.tick(5)}",[md,seed])
                await pg.wait_for_timeout(200)
            await game();await shot('hud_day','#hud')
            for t in ['def','arm','up','vil']:
                await game();await ev("(t)=>{__DH.openShop();const b=document.querySelector(`#shop [data-stab='${t}']`);if(b)b.click()}",t);await shot('shop_'+t,'#shop',back=(t=='def'))
            await game();await ev("()=>__DH.openMap()");await shot('map','#map')
            await game();await ev("()=>__DH.openJournal()");await shot('journal','#journal')
            for i,nid in enumerate((await ev("()=>Object.keys(__DH.VIL||{})"))[:6]):
                await game();await ev("(id)=>__DH.openNpc(id)",nid);await shot('npc_'+nid,'#npc',back=(i==0))
            await game();await ev("()=>__DH.openFarm({k:'cook'})");await shot('farm','#farm')
            await game();await ev("()=>{const D=__DH;D.S.day=10;D.tick(5);D.villageDawn();if(!D.S.portal&&D.portalOpen)D.portalOpen();D.openPortal()}");await shot('portal','#portal',want='portal')
            await game();await ev("()=>{const D=__DH;D.SET.brief='on';D.S.day=6;D.openBrief()}");await shot('briefing','#brief',want='brief')
            await game();await ev(PLACE);await ev("()=>{const t=__DH.turrets[0];if(t)__DH.openMast(t)}");await shot('mastery','#mast',want='mast')
            await game();await ev(PLACE);await ev("()=>__DH.rebuildAsk()");await shot('ask','#ask',want='ask')
            await game();await ev(PLACE);await ev("()=>{__DH.rebuildAll();__DH.autoAsk()}");await shot('autoplace','#apv',want='apv')
            await game();await ev("()=>__DH.setMode('paused')");await shot('pause','#pause')
            # How to play is reachable from the pause menu (the help key has no pad button)
            await game();await ev("()=>__DH.setMode('paused')");await pg.wait_for_timeout(250)
            check(f'[{lang}] pause has How to play',await ev("()=>__DH.padItems().some(x=>x.id==='pHowBtn')"))
            await pg.wait_for_timeout(400)
            await ev("()=>{const b=document.getElementById('pHowBtn');b.focus()}");await tap(A,250);await pg.wait_for_timeout(250)
            check(f'[{lang}] A on How to play opens the help',await ev("()=>__DH.mode")=='intro',await ev("()=>__DH.mode"))
            await tap(B);await pg.wait_for_timeout(200)
            await game();await ev("()=>{const D=__DH;D.startNight(false);D.tick(60)}");await shot('hud_night','#hud')
            await ev("()=>{const D=__DH;D.enemies.length=0;D.S.spawnQ=[];D.endNight()}");await shot('perk','#perk',back=False,want='perk')
            await game();await ev("()=>{window.__pads=[window.__gp,window.__gp2];__DH.coopSet(1)}");await pg.wait_for_timeout(300)
            await ev("()=>{window.__ctxMin=1e9;__DH.tick(5)}");await pg.wait_for_timeout(400);await shot('hud_coop','#hud')
            cm=await ev("()=>[window.__ctxMin,window.__ctxMinT]")
            check(f'[{lang}] canvas text at least 9 px (co-op P2 tag)',cm[0]>=MIN_PX-0.01,cm)
            await ev("()=>{__DH.coopSet(0);window.__pads=[window.__gp]}")
            await game('challenge',777);await ev("()=>{const D=__DH;D.startNight(false);D.tick(30);D.S.cozy=false;D.gameOver()}");await shot('over','#over',want='over')
            await game('challenge',778);await ev("()=>{const D=__DH;D.startNight(false);D.enemies.length=0;D.S.spawnQ=[];D.S.day=10;D.S.endless=false;D.endNight()}");await shot('win','#win',back=False,want='win')
            await game('challenge',779);await ev("()=>__DH.demoEnd()");await shot('demo','#demo',want='demo')
            # Settings: the vibration slider is reached by a real D-pad walk, and moves with left/right
            await menu();await ev("()=>__DH.openSettings()");await pg.wait_for_timeout(300)
            hit=False
            for _ in range(60):
                await tap(DOWN,50)
                if await ev("()=>document.activeElement&&document.activeElement.id==='vVib'"): hit=True;break
            check(f'[{lang}] D-pad reaches the vibration slider',hit)
            await tap(B);await pg.wait_for_timeout(150)
            # browser (no steamBridge): A on the world-code field only focuses it, as before
            await menu();await ev("()=>__DH.openModes()");await pg.wait_for_timeout(300)
            await ev("()=>document.getElementById('seedIn').focus()");await tap(A);await pg.wait_for_timeout(150)
            check(f'[{lang}] browser: A focuses the world-code field',await ev("()=>document.activeElement.id==='seedIn'&&__DH.mode==='modes'&&!__DH.DECK"))
            await tap(B);await pg.wait_for_timeout(150)
            # suspend mid-night: the game pauses and nothing is saved
            await game('challenge',780)
            vis=await ev("""()=>{const D=__DH;D.startNight(false);D.tick(20);const ks=Object.keys(localStorage).filter(x=>x.startsWith('deephold_save'));const b4=JSON.stringify(ks.map(x=>localStorage.getItem(x)));
              Object.defineProperty(document,'hidden',{configurable:true,get:()=>true});document.dispatchEvent(new Event('visibilitychange'));
              const m=D.mode,ph=D.S.phase,af=JSON.stringify(ks.map(x=>localStorage.getItem(x)));delete document.hidden;return{m,ph,saved:b4!==af}}""")
            check(f'[{lang}] hidden page at night pauses without saving',vis['m']=='paused' and vis['ph']=='night' and not vis['saved'],vis)
            # pause > How to play: Back (B on the pad) returns to the pause screen, not into the night
            await ev("()=>document.getElementById('pHowBtn').click()");await pg.wait_for_timeout(150)
            hm=await ev("()=>[__DH.mode,__DH.introHelp]")
            await tap(B);await pg.wait_for_timeout(150)
            check(f'[{lang}] pause help: B goes back to the pause screen',hm==['intro','pause'] and await ev("()=>__DH.mode==='paused'&&__DH.S.phase==='night'"),[hm,await ev("()=>__DH.mode")])
            await ctx.close()
        # ---- Steam Deck in the app: a mocked steamBridge with isDeck() and textInput()
        ctx=await b.new_context(viewport={'width':1280,'height':800},reduced_motion='reduce')
        await ctx.add_init_script("""window.__ti=[];window.steamBridge={isDeck:()=>true,textInput:(d,m,t,r)=>{window.__ti.push({d,m,t,r});const v=window.__tiV===undefined?'my world':window.__tiV;return new Promise(res=>setTimeout(()=>res(v),window.__tiMs||1200))}}""")
        pg=await ctx.new_page();pg.on('pageerror',lambda e: errs.append('[deck] PAGEERROR: '+str(e)));ev=pg.evaluate
        async def btn(i,on): await ev(f"()=>{{__gp.buttons[{i}].pressed={str(on).lower()};__gp.buttons[{i}].value={1 if on else 0}}}")
        async def tap(i,hold=90):
            await btn(i,True);await pg.wait_for_timeout(hold);await btn(i,False);await pg.wait_for_timeout(120)
        await pg.goto(URL+'?debug');await pg.wait_for_timeout(300)
        await ev("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_set',JSON.stringify({lang:'en'}))}");await pg.reload();await pg.wait_for_timeout(500)
        check('[deck] starts with controller labels',await ev("()=>__DH.DECK===true&&__DH.INDEV==='pad'&&__DH.KL('shop')==='Y'"),await ev("()=>[__DH.DECK,__DH.INDEV]"))
        await ev(MOCK);await ev("()=>__DH.openModes()");await pg.wait_for_timeout(300)
        await ev("()=>document.getElementById('seedIn').focus()");await tap(0);await pg.wait_for_timeout(100)
        ti=await ev("()=>window.__ti")
        check('[deck] A on the world-code field opens the Steam keyboard',len(ti)==1 and ti[0]['m']==14 and ti[0]['d']==await ev("()=>__DH.T('md_seed').replace(/<[^>]*>/g,'').trim()"),ti)
        # while the keyboard is open the pad does not drive the game (B would leave the mode picker)
        await tap(1);await pg.wait_for_timeout(100)
        check('[deck] pad ignored while the keyboard is open',await ev("()=>__DH.mode==='modes'&&__DH.deckTI>0"))
        await pg.wait_for_timeout(1200)
        check('[deck] entered text lands in the field',await ev("()=>document.getElementById('seedIn').value==='my world'&&!__DH.deckTI"),await ev("()=>document.getElementById('seedIn').value"))
        await tap(0);await pg.wait_for_timeout(100)
        check('[deck] A opens it again',await ev("()=>window.__ti.length")==2)
        await pg.wait_for_timeout(1400)
        # a tap on the field (touch) also opens it on the Deck
        await ev("()=>{document.body.dispatchEvent(new PointerEvent('pointerdown',{pointerType:'touch',bubbles:true}));document.getElementById('seedIn').click()}")
        await pg.wait_for_timeout(100)
        check('[deck] a tap on the field opens it',await ev("()=>window.__ti.length")==3)
        await pg.wait_for_timeout(1400)
        # the Deck's trackpad clicks as a mouse: it opens the keyboard too; only a real key press last keeps the field plain
        await ev("()=>{document.body.dispatchEvent(new PointerEvent('pointerdown',{pointerType:'mouse',bubbles:true}));document.getElementById('seedIn').click()}")
        await pg.wait_for_timeout(100)
        check('[deck] a trackpad (mouse) click on the field opens it',await ev("()=>window.__ti.length")==4)
        await pg.wait_for_timeout(1400)
        await ev("()=>{document.body.dispatchEvent(new KeyboardEvent('keydown',{key:'Shift',bubbles:true}));document.getElementById('seedIn').click()}")
        await pg.wait_for_timeout(100)
        check('[deck] after a real key press a click only focuses the field',await ev("()=>window.__ti.length")==4 and await ev("()=>__DH.INDEV==='kb'&&!__DH.deckTI"))
        # the floating keyboard: the pad stays off and keys typed into the field keep pad labels, until the field loses focus
        await pg.wait_for_timeout(1400)
        await ev("()=>{window.__tiV={floating:true};window.__tiMs=50;const el=document.getElementById('seedIn');el.focus()}")
        await tap(0);await pg.wait_for_timeout(400)
        n0=await ev("()=>window.__ti.length")
        await ev("()=>{const el=document.getElementById('seedIn');el.dispatchEvent(new KeyboardEvent('keydown',{key:'a',bubbles:true}))}")
        fl=await ev("()=>({ti:__DH.deckTI>0,dev:__DH.INDEV,foc:document.activeElement.id})")
        await tap(1);await pg.wait_for_timeout(100)
        check('[deck] floating keyboard: pad off, labels stay on the pad',fl['ti'] and fl['dev']=='pad' and fl['foc']=='seedIn' and await ev("()=>__DH.mode==='modes'"),fl)
        await ev("()=>document.getElementById('seedIn').blur()");await pg.wait_for_timeout(100)
        check('[deck] floating keyboard: the pad comes back when the field loses focus',await ev("()=>!__DH.deckTI"))
        # a keyboard that never answers frees the pad after the cap, and a late answer is ignored
        await ev("()=>{window.__tiV='late';window.__tiMs=3000;document.getElementById('seedIn').focus()}")
        await tap(0);await pg.wait_for_timeout(100)
        await ev("()=>{__DH.deckTI=performance.now()-__DH.DECK_TI_MAX-1}");await pg.wait_for_timeout(200)
        check('[deck] a keyboard that never answers frees the pad after the cap',await ev("()=>!__DH.deckTI"))
        await ev("()=>{document.getElementById('seedIn').value='kept'}");await pg.wait_for_timeout(3200)
        check('[deck] a late answer after the cap is ignored',await ev("()=>document.getElementById('seedIn').value==='kept'"),await ev("()=>document.getElementById('seedIn').value"))
        await ctx.close()
        await b.close()
    print(f'{len(ok)} checks passed')
    if errs:
        print('\n'.join(errs[:80]));print(f'FAILED: {len(errs)}');sys.exit(1)
    print('NO ERRORS')
asyncio.run(main())
