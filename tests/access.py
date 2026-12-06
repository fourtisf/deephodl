# Accessibility settings: colour-blind filter, screen shake strength (old shake on/off settings still load), reduce flashes,
# high-contrast HUD, pad vibration strength (mock vibrationActuator), and the gamepad button remap (drives actions in play,
# the prompts and the pad help follow it, player 2 uses it). Settings stay reachable with a pad and fit a phone screen.
import os,sys,pathlib,asyncio,json
from playwright.async_api import async_playwright
CHROME=os.environ.get("CHROME") or None
URL=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
OUT=pathlib.Path(__file__).resolve().parent/"out";OUT.mkdir(exist_ok=True)
MOCK="""()=>{window.__rum=[];const mk=(i)=>({id:'Mock Xbox Controller '+i,index:i,connected:true,axes:[0,0,0,0],buttons:Array.from({length:17},()=>({pressed:false,value:0})),
 vibrationActuator:{type:'dual-rumble',playEffect:(t,o)=>{window.__rum.push({pad:i,t,o});return Promise.resolve('complete')}}});
 window.__gp=mk(0);window.__gp2=mk(1);window.__pads=[window.__gp];navigator.getGamepads=()=>window.__pads}"""
A,B,X,Y,LB,RB,VIEW,START,L3,R3,UP,DOWN,LEFT,RIGHT=0,1,2,3,4,5,8,9,10,11,12,13,14,15
async def main():
    errs=[];ok=[]
    def check(name,cond,info=''):
        (ok if cond else errs).append(name+('' if cond else f' -- {info}'))
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        pg=await b.new_page(viewport={'width':1280,'height':800})
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        ev=pg.evaluate
        async def btn(i,on,g='__gp'): await ev(f"()=>{{{g}.buttons[{i}].pressed={str(on).lower()};{g}.buttons[{i}].value={1 if on else 0}}}")
        async def tap(i,g='__gp',hold=90):
            await btn(i,True,g);await pg.wait_for_timeout(hold);await btn(i,False,g);await pg.wait_for_timeout(110)
        await pg.goto(URL);await pg.wait_for_timeout(300)
        # --- old settings files still load: shake off -> 0%, shake on -> 100%, nothing new set
        await ev("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_set',JSON.stringify({snd:true,shake:false,map:false,vol:.8,mus:.55,sfxv:.85,kb:{},lang:'en'}))}");await pg.reload();await pg.wait_for_timeout(400)
        r=await ev("()=>({k:__DH.shkV(),v:__DH.vibV(),cb:document.documentElement.dataset.cb||'',hc:document.documentElement.classList.contains('hc'),pb:JSON.stringify(__DH.PB)===JSON.stringify(__DH.DEF_PB)})")
        check('old settings: shake off reads as 0%',r['k']==0,r);check('old settings: vibration defaults to 60%',abs(r['v']-.6)<1e-9,r)
        check('old settings: no filter, no high contrast, default pad buttons',r['cb']=='' and not r['hc'] and r['pb'],r)
        await ev("()=>{localStorage.setItem('deephold_set',JSON.stringify({shake:true,lang:'en'}))}");await pg.reload();await pg.wait_for_timeout(400)
        check('old settings: shake on reads as 100%',await ev("()=>__DH.shkV()")==1)
        # a broken pad map in the settings file falls back to the defaults
        await ev("()=>{localStorage.setItem('deephold_set',JSON.stringify({lang:'en',pb:{jump:3,shop:3},cb:'zzz',vib:'x'}))}");await pg.reload();await pg.wait_for_timeout(400)
        r=await ev("()=>({pb:JSON.stringify(__DH.PB)===JSON.stringify(__DH.DEF_PB),cb:__DH.SET.cb,v:__DH.vibV()})")
        check('bad pad map / colour mode in settings are ignored',r['pb'] and r['cb']=='' and abs(r['v']-.6)<1e-9,r)
        await ev("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_set',JSON.stringify({lang:'en'}))}");await pg.reload();await pg.wait_for_timeout(400)
        # --- settings screen: new controls exist
        await ev("()=>__DH.openSettings()");await pg.wait_for_timeout(300)
        for sel in ['#vShake','#vVib','#tCb','#tFlash','#tHc','#pbgrid [data-pb=jump]','#pReset']:
            check('settings has '+sel,await ev(f"()=>!!document.querySelector('{sel}')"))
        # --- colour-blind mode: cycles, applies a CSS url() filter to the canvas and the HUD, saved, can be turned off
        seen=[]
        for _ in range(4):
            await pg.click('#tCb');await pg.wait_for_timeout(80)
            seen.append(await ev("()=>({cb:document.documentElement.dataset.cb||'',f:getComputedStyle(document.getElementById('game')).filter,h:getComputedStyle(document.getElementById('hud')).filter,s:JSON.parse(localStorage.getItem('deephold_set')).cb})"))
        check('colour-blind modes cycle d, p, t, off',[x['cb'] for x in seen]==['d','p','t',''],seen)
        check('colour-blind filter on canvas and HUD',all(('url' in x['f'] and 'url' in x['h']) for x in seen[:3]) and seen[3]['f']=='none',seen)
        check('colour-blind filter ids exist',await ev("()=>['cbD','cbP','cbT'].every(i=>document.getElementById(i)&&document.getElementById(i).querySelector('feColorMatrix'))"))
        check('colour-blind mode saved',[x['s'] for x in seen]==['d','p','t',''],seen)
        await pg.click('#tCb');await pg.reload();await pg.wait_for_timeout(400)
        check('colour-blind mode kept after reload',await ev("()=>document.documentElement.dataset.cb")=='d')
        await ev("()=>__DH.openSettings()");await pg.wait_for_timeout(200)
        # --- shake slider scales shake()
        await ev("()=>{const s=document.getElementById('vShake');s.value=40;s.dispatchEvent(new Event('input'))}")
        await ev("()=>{__DH.setModeRaw('menu')}");await pg.click('#setClose');await pg.wait_for_timeout(100)
        await pg.click('#startBtn');await pg.wait_for_timeout(400);await pg.click('#mdCozy');await pg.wait_for_timeout(900)
        r=await ev("()=>{const D=__DH;D.S.shake=0;D.hurtPlayer(5,1);const a=D.S.shake;return {a,k:D.shkV(),s:JSON.parse(localStorage.getItem('deephold_set')).shk,sh:JSON.parse(localStorage.getItem('deephold_set')).shake}}")
        check('shake strength 40% scales shake()',abs(r['a']-4*.4)<1e-6 and abs(r['s']-.4)<1e-9 and r['sh'] is True,r)
        await ev("()=>{const D=__DH;D.SET.shk=0;D.SET.shake=false;D.P.inv=0;D.S.shake=0;D.hurtPlayer(5,1)}")
        check('shake 0% = no shake',await ev("()=>__DH.S.shake")==0)
        await ev("()=>{const D=__DH;D.SET.shk=1;D.SET.shake=true}")
        # --- reduce flashes: dims the hurt vignette and drops white hit sprites (visual only)
        r1=await ev("()=>{const D=__DH;D.SET.rflash=false;D.P.hurtFx=1;D.hud();return +document.getElementById('hurt').style.opacity}")
        r2=await ev("()=>{const D=__DH;D.SET.rflash=true;D.applyA11y();D.P.hurtFx=1;D.hud();return +document.getElementById('hurt').style.opacity}")
        check('reduce flashes dims the hurt vignette',r2<r1*.5 and r2>0,(r1,r2))
        r=await ev("()=>{const D=__DH;let e=null;try{D.boom(D.P.x+400,D.P.y,40,null,false);D.render();return {ok:true,cls:document.documentElement.classList.contains('rflash')}}catch(x){return {ok:false,e:String(x)}}}")
        check('reduce flashes renders explosions',r['ok'] and r['cls'],r)
        # storm lightning overlay: alpha read from the fill used over the whole screen
        LT="""(on)=>{const D=__DH;D.SET.rflash=on;const S=D.S,ph=S.phase,st=S.storm;S.storm=true;S.phase='night';D.LTN=.35;let a=-1;const P=CanvasRenderingContext2D.prototype,o=P.fillRect;P.fillRect=function(...q){const m=String(this.fillStyle).match(/^rgba\\(225, ?200, ?255, ?([\\d.]+)\\)/);if(m)a=Math.max(a,+m[1]);return o.apply(this,q)};try{D.drawSky(D.cam.x,D.cam.y)}finally{P.fillRect=o;S.phase=ph;S.storm=st;D.LTN=0}return a}"""
        a0=await ev(LT,False);a1=await ev(LT,True)
        check('reduce flashes dims the storm lightning overlay',a0>.4 and 0<a1<=.1,(a0,a1))
        # white hit sprites: never drawn for monsters or burrowers with reduce flashes on
        WH="""(on)=>{const D=__DH;D.SET.rflash=on;const W=new Set();for(const k in D.ESPW)for(const c of D.ESPW[k])W.add(c);let n=0;const P=CanvasRenderingContext2D.prototype,o=P.drawImage;P.drawImage=function(img,...q){if(W.has(img))n++;return o.call(this,img,...q)};try{for(const t of ['crawler','burrower','queen','wyrm']){const e=D.spawnAt(t,D.P.x+80,D.P.y);e.flash=.08;if(t!=='crawler'){e.under=true;e.trail=e.trail&&e.trail.length?e.trail:[{x:e.x-10,y:e.y},{x:e.x-20,y:e.y},{x:e.x-30,y:e.y}]}D.drawEnemy(e);D.enemies.splice(D.enemies.indexOf(e),1)}}finally{P.drawImage=o}return n}"""
        w0=await ev(WH,False);w1=await ev(WH,True)
        check('reduce flashes: no white hit sprites (monsters, burrowers, Queen, Wyrm)',w0>0 and w1==0,(w0,w1))
        # --- high contrast HUD
        await ev("()=>{__DH.SET.hc=true;__DH.applyA11y()}")
        r=await ev("()=>({bw:getComputedStyle(document.getElementById('tl')).borderTopWidth,bg:getComputedStyle(document.getElementById('tl')).backgroundColor})")
        check('high-contrast HUD: thicker panel border',r['bw']=='2px',r)
        await ev("()=>{const D=__DH;const e=D.spawnAt('crawler',D.P.x+60,D.P.y);e.hp=e.maxHp/2;D.render()}")
        await pg.screenshot(path=str(OUT/'access_hc.png'))
        await ev("()=>{__DH.SET.hc=false;__DH.SET.rflash=false;__DH.applyA11y();__DH.SET.cb='';__DH.applyA11y()}")
        # --- vibration: mock actuator, scaled by the slider
        await ev(MOCK);await pg.wait_for_timeout(100);await tap(DOWN);await pg.wait_for_timeout(100)
        await ev("()=>{__DH.SET.vib=.5;window.__rum=[];__DH.P.inv=0;__DH.hurtPlayer(5,1)}")
        r=await ev("()=>window.__rum")
        check('hurt rumbles the pad',len(r)==1 and r[0]['t']=='dual-rumble',r)
        check('rumble strength scaled by the slider',r and abs(r[0]['o']['strongMagnitude']-.55*.5)<1e-6,r)
        await ev("()=>{__DH.SET.vib=0;window.__rum=[];__DH.P.inv=0;__DH.hurtPlayer(5,1)}")
        check('vibration 0% = no rumble',await ev("()=>window.__rum.length")==0)
        await pg.wait_for_timeout(120);await ev("()=>{__DH.SET.vib=1;window.__rum=[];__DH.damageCore(1)}");await pg.wait_for_timeout(100)
        check('core hit rumbles',await ev("()=>window.__rum.length")>=1)
        await pg.wait_for_timeout(100)
        await ev("()=>{window.__rum=[];const D=__DH;D.boom(D.P.x+10,D.P.y,40,null,false)}")
        check('explosion near the player rumbles',await ev("()=>window.__rum.length")>=1)
        await pg.wait_for_timeout(100)
        await ev("()=>{window.__rum=[];const D=__DH;D.spawnEdge('titan',1)}")
        check('boss roar rumbles hard',await ev("()=>window.__rum.some(r=>r.o.strongMagnitude>.8)"),await ev("()=>window.__rum"))
        # --- gamepad remap: drives actions in play
        await ev("()=>__DH.setPad('shop',2)")   # shop on X: swap gets Y (the old shop button)
        r=await ev("()=>({shop:__DH.PB.shop,swap:__DH.PB.swap,saved:JSON.parse(localStorage.getItem('deephold_set')).pb})")
        check('remap swaps the two buttons and saves',r['shop']==2 and r['swap']==3 and r['saved']['shop']==2,r)
        await ev("()=>{__DH.S.ore.c=40}");await tap(X);await pg.wait_for_timeout(300)
        check('remapped button opens the shop',await ev("()=>__DH.mode")=='shop',await ev("()=>__DH.mode"))
        await tap(X);await pg.wait_for_timeout(300)
        check('the same button closes the shop',await ev("()=>__DH.mode")=='play',await ev("()=>__DH.mode"))
        await tap(Y);await pg.wait_for_timeout(300)
        check('old shop button no longer opens the shop',await ev("()=>__DH.mode")=='play')
        await ev("()=>__DH.setPad('jump',2)")   # jump on X, shop moves to A
        await btn(X,True);await pg.wait_for_timeout(120)
        check('remapped jump',await ev("()=>__DH.PAD.jump")==True)
        await btn(X,False);await pg.wait_for_timeout(120)
        # labels follow the remap
        r=await ev("()=>({jet:__DH.KL('jet'),shop:__DH.KL('shop'),pm:document.getElementById('padMap').innerHTML})")
        check('prompt labels follow the remap',r['jet']=='X' and r['shop']=='A',r)
        await ev("()=>__DH.renderSettings()")
        check('pad help follows the remap',await ev("()=>[...document.querySelectorAll('#padMap div')].some(d=>d.textContent.startsWith('X')&&d.textContent.includes(__DH.T('act_jump')))"))
        # player 2 uses the map and gets its own rumble
        await ev("()=>{window.__pads=[window.__gp,window.__gp2];__DH.coopSet(1)}");await pg.wait_for_timeout(300)
        r=await ev("()=>({p2:!!__DH.P2,idx:__DH.PIN.idx})")
        check('co-op: player 2 has the second pad',r['p2'] and r['idx']==1,r)
        await btn(X,True,'__gp2');await pg.wait_for_timeout(120)
        check('player 2 jump uses the remap',await ev("()=>__DH.PIN.jump")==True)
        await btn(X,False,'__gp2');await pg.wait_for_timeout(150)
        await ev("()=>{window.__rum=[];const D=__DH;D.P2.inv=0;D.asP(D.P2,()=>D.hurtPlayer(5,1))}")
        r=await ev("()=>window.__rum")
        check('player 2 hurt rumbles only pad 2',len(r)==1 and r[0]['pad']==1,r)
        await ev("()=>{__DH.coopSet(0);window.__pads=[window.__gp]}");await pg.wait_for_timeout(200)
        # --- remap with the pad on the Settings screen: focus a remap button, A, then press a button
        await ev("()=>{__DH.padReset();__DH.setModeRaw('menu');__DH.openSettings()}");await pg.wait_for_timeout(250)
        await ev("()=>{const b=document.querySelector('#pbgrid [data-pb=map]');b.focus();b.scrollIntoView({block:'center'})}");await pg.wait_for_timeout(100)
        await tap(A);await pg.wait_for_timeout(150)
        check('A on a remap button waits for a button',await ev("()=>__DH.prebind")=='map',await ev("()=>__DH.prebind"))
        await tap(R3);await pg.wait_for_timeout(150)
        r=await ev("()=>({map:__DH.PB.map,journal:__DH.PB.journal,wait:__DH.prebind,mode:__DH.mode,txt:document.querySelector('#pbgrid [data-pb=map]').textContent})")
        check('pad press assigns the button',r['map']==R3 and r['journal']==VIEW and r['wait'] is None and r['mode']=='settings' and r['txt']=='R3',r)
        check('focus stays on the remapped row',await ev("()=>document.activeElement&&document.activeElement.dataset.pb")=='map')
        await tap(A);await pg.wait_for_timeout(150);await tap(START);await pg.wait_for_timeout(150)
        check('MENU cancels waiting',await ev("()=>__DH.prebind") is None and await ev("()=>__DH.PB.map")==R3)
        await pg.click('#pReset');await pg.wait_for_timeout(100)
        check('reset restores the default buttons',await ev("()=>JSON.stringify(__DH.PB)===JSON.stringify(__DH.DEF_PB)&&!('pb' in JSON.parse(localStorage.getItem('deephold_set')))"))
        # sliders work with the D-pad
        await ev("()=>{const s=document.getElementById('vVib');s.value=60;s.dispatchEvent(new Event('input'));s.focus()}");await pg.wait_for_timeout(100)
        await tap(RIGHT);await pg.wait_for_timeout(100)
        check('D-pad moves the vibration slider',abs(await ev("()=>__DH.SET.vib")-.65)<1e-9,await ev("()=>__DH.SET.vib"))
        # --- phone layout and long languages
        for lg in ['es','zh','de','ru','ja']:
            await pg.set_viewport_size({'width':844,'height':390})
            await ev(f"()=>{{__DH.setLang('{lg}');__DH.renderSettings()}}");await pg.wait_for_timeout(200)
            r=await ev("""()=>{const sh=document.querySelector('#settings .sheet'),vw=innerWidth;const bad=[...document.querySelectorAll('#settings .tgl,#settings .kb,#settings .srow')].filter(x=>{const r=x.getBoundingClientRect();return r.right>vw+1||r.left<-1||x.scrollWidth>x.clientWidth+2}).map(x=>x.id||x.dataset.pb||x.className);return {bad,scroll:sh.scrollHeight>sh.clientHeight,ow:/auto|scroll/.test(getComputedStyle(sh).overflowY),hs:document.documentElement.scrollWidth<=vw}}""")
            check(f'settings fit the phone screen ({lg})',not r['bad'] and r['ow'] and r['hs'],r)
            await ev("()=>{document.querySelector('#settings .sheet').scrollTop=520}")
            await pg.screenshot(path=str(OUT/f'access_settings_{lg}.png'))
        await ev("()=>__DH.setLang('en')")
        # regression: the pad button list once reused the perk screen's id, so the perk cards went into Settings and the perk screen was empty
        d=await ev("()=>{const c={};for(const e of document.querySelectorAll('[id]'))c[e.id]=(c[e.id]||0)+1;return Object.keys(c).filter(k=>c[k]>1)}")
        check('no two elements share an id',d==[],d)
        pk=await ev("""()=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode='cozy';D.start(5);D.setModeRaw('play');D.S.tut=-1;D.S.day=4;D.startNight(false);D.enemies.length=0;D.S.spawnQ=[];D.endNight();
          const c=[...document.querySelectorAll('#perk .pcard')];return [D.mode,c.length,c.every(x=>x.getBoundingClientRect().width>100)]}""")
        check('the perk screen shows 3 visible cards',pk==['perk',3,True],pk)
        await ev("()=>__DH.setModeRaw('menu')")
        print('\n'.join('ok  '+x for x in ok))
        print('\n'.join('ERR '+x for x in errs) if errs else 'NO ERRORS')
        await b.close()
    sys.exit(1 if errs else 0)
asyncio.run(main())
