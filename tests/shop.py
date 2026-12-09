import os,sys,re,json,pathlib,asyncio,urllib.parse
from playwright.async_api import async_playwright
CHROME=os.environ.get("CHROME") or None
URL=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()+'?debug'
# Gems shop, game side (v1.6, docs/SHOP.md section 3). The page is opened with ?debug so window.__DH stays available while a
# fake window.steamBridge.shop is injected before the game's own script. The fake records every call and answers with
# contract-shaped results ({enabled, owned, gems} / {ok, store, wallet, currency, canBuy} / {ok, wallet} / {ok:false, error}).
# Covered: no bridge, demo and enabled:false turn the shop off (no Top up; "Steam version" on the web and in the demo, "not
# available right now" or "Steam is not running" in the desktop app; paid skins cannot be worn even with an edited META); the
# gem balance; the "Gem Suits" name in 4 languages; the Top up screen (2 packs, prices in USD / IDR / EUR per language, labels
# and BEST VALUE against the suits left and the balance, loading and waiting lines, Buy disabled while busy, when canBuy is
# false or when nothing is left to buy); buy success, Cancel (not paid / paid after all) and every error code; timeouts, the
# quiet re-check after a timed-out purchase and late results (open, buy, unlock); the unlock flow through ask() with its
# double-click guard (a click elsewhere confirms at once); TOP UP disabled while unlocking; the Lab message cleared on open; the bonus numbers (skinFx, at
# the point of use, off in Daily and Weekly); max health saved without the bonus and never stacking across save/load, older
# builds, skin switches, refunds (info() and onUpdate()), old saves and a replayed night; gamepad focus on Top up, Buy and
# Cancel, and back to the right button after the dialog and Top up; touch layout at 844x390 in Chinese and Spanish; no
# console errors. Bundles (v1.6.1): the Prism Suit (bundle-only, no bonus, Lab "Complete Bundle only" opening Top up), the
# bundle cards in the preview and the real Top up (suit sprites, bonus tags, Save N% against the 500-gem pack in USD and IDR,
# MOST POPULAR, Once per account, Owned / Claimed, "Suits you own come back as gems"), buying through tuBuy with the bundle id,
# the once/owned errors, gamepad focus, the shimmer with reduced motion, and the layout at 1600x900, 1280x720 and 844x390.
# Short-lived states are held with gated fake replies and end states are waited for, never slept on.
FAKE=r"""(()=>{let cfg={};try{const m=location.search.match(/[?&]shopcfg=([^&]*)/);if(m)cfg=JSON.parse(decodeURIComponent(m[1]))||{}}catch(e){}
 window.__shopCalls=[];window.__shopCfg=Object.assign({bridge:true,enabled:true,gems:1000,owned:[],currency:'USD',canBuy:true,info:'ok',open:'ok',buy:'ok',unlock:'ok',delay:15,missing:'',hold:[],nosteam:false,cancelPaid:false},cfg);
 if(!window.__shopCfg.bridge)return;
 const PK={USD:[['g500',500,499],['g1000',1000,899]],IDR:[['g500',500,4499900],['g1000',1000,7999900]],EUR:[['g500',500,499],['g1000',1000,899]]},
  // Bundles (v1.6.1): [id, gems, suits, once, USD/EUR, IDR]. Complete lists Prism unless cfg.noprism (the game then shows 6 suits).
  BU=[['starter',500,[],true,299,2799900],['fighter',0,['aurora','circuit','bastion'],false,1249,11299900],['explorer',0,['quartz','comet','aegis'],false,1249,11299900],['complete',0,['aurora','quartz','bastion','comet','circuit','aegis','prism'],false,2299,20699900]],
  bun=c=>c.nobundles?undefined:BU.map(b=>({id:b[0],gems:b[1],skins:c.noprism?b[2].filter(x=>x!=='prism'):b[2].slice(),amount:c.currency==='IDR'?b[5]:b[4],currency:c.currency,once:b[3],bought:b[3]&&(c.bought||[]).includes(b[0])})),
  SK=['aurora','quartz','bastion','comet','circuit','aegis'],C=()=>window.__shopCfg,W=()=>({gems:C().gems,owned:C().owned.slice(),ent:{p:'eyJ0IjowfQ==',s:'AAAA'}}),
  OKM=['ok','hang','throw'],G={},
  reply=(m,v)=>m==='hang'?new Promise(()=>{}):m==='throw'?new Promise((r,j)=>setTimeout(()=>j(new Error("Error invoking remote method 'shop': Error: offline")),C().delay)):new Promise(r=>setTimeout(()=>r(v),C().delay)),
  // Gated replies: a call named in cfg.hold waits until __release(fn) (buy: or until cancel()), so a test can look at the
  // loading and busy states for as long as it needs, on any machine speed. The call's effect happens when it is released.
  hold=(fn,run)=>(C().hold||[]).includes(fn)?new Promise(r=>{(G[fn]=G[fn]||[]).push(alt=>r(alt?alt():run()))}):run();
 window.__release=(fn,alt)=>{const a=G[fn]||[];G[fn]=[];a.forEach(f=>f(alt));return a.length};
 window.__held=fn=>(G[fn]||[]).length;window.__shopSubs=[];window.__shopUpd=i=>window.__shopSubs.forEach(cb=>cb(i));
 const shop={
  info(){__shopCalls.push(['info']);return hold('info',()=>reply(C().info,{enabled:C().enabled,owned:C().owned.slice(),gems:C().gems}))},
  open(lang){__shopCalls.push(['open',lang]);return hold('open',()=>{const c=C();if(!['en','id','es','zh'].includes(lang))return reply('ok',{ok:false,error:'bad'});if(!OKM.includes(c.open))return reply('ok',{ok:false,error:c.open});
   return reply(c.open,{ok:true,store:{packs:PK[c.currency].map(p=>({id:p[0],gems:p[1],amount:p[2],currency:c.currency})),skins:SK.map(id=>({id,gems:500})),bundles:bun(c)},wallet:W(),currency:c.currency,canBuy:c.canBuy})})},
  buy(id){__shopCalls.push(['buy',id]);return hold('buy',()=>{const c=C();if(!OKM.includes(c.buy))return reply('ok',{ok:false,error:c.buy});const bb=BU.find(x=>x[0]===id);
   // A bundle: once -> 'once' when used, all suits owned -> 'owned'; else its gems and suits, an owned Gem Suit comes back as 500 gems, Prism as nothing.
   if(bb){c.bought=c.bought||[];if(bb[3]&&c.bought.includes(id))return reply('ok',{ok:false,error:'once'});if(bb[2].length&&bb[2].every(x=>c.owned.includes(x)))return reply('ok',{ok:false,error:'owned'});
    if(c.buy==='ok'){c.gems+=bb[1];for(const x of bb[2]){if(c.owned.includes(x)){if(x!=='prism')c.gems+=500}else c.owned.push(x)}if(bb[3])c.bought.push(id)}return reply(c.buy,{ok:true,wallet:W()})}
   const p=PK[c.currency].find(x=>x[0]===id);if(!p)return reply('ok',{ok:false,error:'bad'});
   if(c.buy==='ok')c.gems+=p[1];return reply(c.buy,{ok:true,wallet:W()})})},
  unlock(id){__shopCalls.push(['unlock',id]);return hold('unlock',()=>{const c=C();if(!OKM.includes(c.unlock))return reply('ok',{ok:false,error:c.unlock});
   if(!c.owned.includes(id)){if(c.gems<500)return reply('ok',{ok:false,error:'gems'});c.gems-=500;c.owned.push(id)}return reply(c.unlock,{ok:true,wallet:W()})})},
  // cancel(): the running buy() asks the server once: paid after all (cancelPaid) -> ok with the wallet, else 'canceled'.
  cancel(){__shopCalls.push(['cancel']);const c=C();__release('buy',c.cancelPaid?()=>{c.gems+=500;return Promise.resolve({ok:true,wallet:W()})}:()=>Promise.resolve({ok:false,error:'canceled'}));return reply('ok',{ok:true})},
  onUpdate(cb){window.__shopSubs.push(cb)}};
 if(C().missing)delete shop[C().missing];
 window.steamBridge={achieve(){},shop};if(C().nosteam)window.steamBridge.isSteam=()=>false;
})()"""
MOCKPAD="""()=>{window.__gp={id:'Mock Xbox Controller',connected:true,axes:[0,0,0,0],buttons:Array.from({length:17},()=>({pressed:false,value:0}))};navigator.getGamepads=()=>[window.__gp]}"""
ALL=['aurora','quartz','bastion','comet','circuit','aegis']
FX={'aurora':'dmg','quartz':'mine','bastion':'hp','comet':'spd','circuit':'tdmg','aegis':'core'}
def norm(t): return t.replace('\u00a0',' ').replace('\u202f',' ').strip()
async def main():
    fails=[];errs=[]
    def check(name,ok,detail=''):
        print(('ok   ' if ok else 'FAIL ')+name+(f' -> {detail}' if detail!='' and not ok else ''))
        if not ok: fails.append(name)
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        ctx=await b.new_context(viewport={'width':1280,'height':800});await ctx.add_init_script(FAKE)
        pg=await ctx.new_page()
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        pg.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
        ev=pg.evaluate
        # Waits for an end state instead of sleeping a fixed time; False (so the check fails) if it never comes.
        async def until(js,arg=None,timeout=6000,page=None):
            try: await (page or pg).wait_for_function(js,arg=arg,timeout=timeout,polling=20);return True
            except Exception: return False
        async def frames(n=3,page=None): await (page or pg).evaluate("(n)=>new Promise(r=>{const f=()=>--n>0?requestAnimationFrame(f):r();requestAnimationFrame(f)})",n)
        async def fresh(meta=None,cfg=None,url=URL,lang='en',page=None):
            q=page or pg
            await q.evaluate("()=>{if(window.__DH)__DH.setModeRaw('menu')}")
            # The fake's settings travel in the URL (?shopcfg=...): an init script that reads localStorage at document start
            # can see the storage from before the last writes, so the page settings go in localStorage and the fake's in the URL.
            await q.evaluate("(a)=>{localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_set',JSON.stringify({lang:a[1]}));localStorage.setItem('deephold_meta',JSON.stringify(a[0]))}",[meta or {'shards':0},lang])
            await q.goto(url+'&shopcfg='+urllib.parse.quote(json.dumps(cfg or {})))
            await until("()=>window.__DH&&__DH.SHOP.ready",page=q,timeout=15000)
        async def lab(page=None):
            q=page or pg
            await q.evaluate("()=>{__DH.setModeRaw('menu');__DH.openLab()}");await frames(2,q)
        T=lambda k: ev("(k)=>__DH.T(k)",k)
        Fm=lambda k,v: ev("(a)=>__DH.F(a[0],a[1])",[k,v])
        async def gbtns():
            return await ev("()=>[...document.querySelectorAll('#gridGem [data-lab^=\"g:\"]:not([data-lab=\"g:prism\"])')].map(b=>({k:b.dataset.lab,t:b.textContent.trim(),d:b.disabled}))")
        async def vis(sel): return await ev("(s)=>{const e=document.querySelector(s);return !!e&&e.offsetParent!==null}",sel)
        async def calls(kind): return await ev("(k)=>__shopCalls.filter(c=>c[0]===k)",kind)
        async def ncalls(kind): return len(await calls(kind))
        async def topup_ready(): return await until("()=>__DH.mode==='topup'&&document.querySelectorAll('.tucard').length===2&&!__DH.SHOP.busy&&!document.getElementById('tuStat').classList.contains('wait')")
        cards="()=>[...document.querySelectorAll('.tucard')].map(c=>({g:c.querySelector('.tug').textContent,f:c.querySelector('.tufor').textContent,best:c.classList.contains('tubv'),d:c.querySelector('.tubuy').disabled}))"
        msg_done="()=>!__DH.SHOP.busy&&document.getElementById('tuMsg').textContent!==''"
        await pg.goto(URL);await until("()=>!!window.__DH")

        # ---- 1. no bridge (web build): shop off, no Top up, "Steam version", paid skins cannot be worn even with an edited META
        await fresh({'shards':50,'skins':['classic','ember','aurora','bastion'],'sel':{'skin':'aurora'}},{'bridge':False})
        await lab()
        r=await ev("()=>({on:__DH.SHOP.on,bridge:!!window.steamBridge,ids:__DH.SKINS.filter(s=>s.gem).map(s=>s.id),gem:__DH.SKINS.filter(s=>s.gem).map(s=>[s.gem,s.cost,Object.keys(s.fx)[0],s.fx[Object.keys(s.fx)[0]]])})")
        check('six paid skins appended with gem:500, no shard cost and the contract bonuses',r['ids']==ALL and all(g[0]==500 and g[1] is None and g[3]==.05 for g in r['gem']) and [g[2] for g in r['gem']]==[FX[i] for i in ALL],r)
        check('the five shard costumes are unchanged',await ev("()=>JSON.stringify(__DH.SKINS.slice(0,6).map(s=>[s.id,s.cost]))")=='[["classic",0],["ember",15],["glacier",15],["moss",15],["rose",20],["shadow",30]]')
        check('paid skins have art and an icon',await ev("()=>['aurora','quartz','bastion','comet','circuit','aegis'].every(id=>__DH.SKINSETS[id]&&__DH.SKINSETS[id].idle.length&&document.querySelector('#gridGem [data-lab=\"g:'+id+'\"]').closest('.card').querySelector('img').src.startsWith('data:image/png'))"))
        check('no bridge: shop off',r['on']==False and r['bridge']==False,r)
        check('no bridge: no Top up button and no gem balance',not await vis('#tuBtn') and not await vis('#gemChip'))
        gb=await gbtns();sv=await T('gs_steam')
        check('no bridge: every paid skin shows "Steam version" and cannot be clicked',len(gb)==6 and all(x['d'] and x['t']==sv for x in gb),gb)
        check('no bridge: the note says Steam version only',await ev("()=>document.getElementById('gemNote').textContent")==await T('gs_off'))
        check('the paid suits are called "Gem Suits" (no Valve trademark in the name)',await T('gs_title')=='Gem Suits' and 'Gem Suits' in await T('tu_sub') and 'Steam Suit' not in (await T('gs_off'))+(await T('tu_sub')))
        st=await ev("()=>{const D=__DH;D.META.sel.mode='cozy';D.start();D.setModeRaw('play');return {worn:D.wornSkin(),sel:D.META.sel.skin,look:D.CHAR.idle===D.SKINSETS.aurora.idle,miner:D.CHAR.idle===D.CHARSETS.miner.idle,fx:D.skinFx('dmg'),hp:D.P.maxHp}}")
        check('edited META with a paid skin: not worn, Classic look, no bonus, choice kept',st['worn'] is None and st['sel']=='aurora' and not st['look'] and st['miner'] and st['fx']==1 and st['hp']==100,st)
        await ev("()=>{__DH.META.sel.skin='bastion';__DH.setModeRaw('menu');__DH.start();__DH.setModeRaw('play')}")
        check('edited META with Bastion: no max health bonus without the shop',await ev("()=>[__DH.P.maxHp,__DH.S.skb.hp]")==[100,0])
        await lab()
        check('Classic shows as the costume worn while the paid one is unavailable',await ev("()=>{const b=document.querySelector('#gridSkin [data-lab=\"s:classic\"]');return b.disabled&&b.textContent.trim()===__DH.T('l_sel')}"))
        sh=await ev("""()=>{const D=__DH,s0=D.META.shards,k0=D.META.skins.slice();for(const id of ['quartz','aurora']){const x=document.createElement('button');x.dataset.lab='s:'+id;document.getElementById('gridSkin').appendChild(x);x.click();x.remove()}
          D.gemSkin('quartz');return {s0,s1:D.META.shards,k0,k1:D.META.skins,mode:D.mode,sel:D.META.sel.skin}}""")
        check('the shard path cannot buy or wear a paid skin (no NaN shards)',sh['s1']==sh['s0']==50 and sh['k1']==sh['k0'] and sh['mode']=='lab' and sh['sel']=='bastion',sh)

        # ---- 2. demo: off even with a working bridge, and the bridge is never called
        await fresh({'shards':0},{},url=URL+'&demo');await lab()
        check('demo: shop off, bridge not called, no Top up',await ev("()=>__DH.SHOP.on")==False and await ev("()=>__shopCalls.length")==0 and not await vis('#tuBtn'))
        gb=await gbtns();check('demo: paid skins show "Steam version" and the note says Steam version only',all(x['d'] and x['t']==sv for x in gb) and await ev("()=>document.getElementById('gemNote').textContent")==await T('gs_off'),gb)

        # ---- 3. info() says enabled:false, or fails (inside the desktop app: "not available right now", never "Steam version")
        await fresh({'shards':0},{'enabled':False});await lab()
        r=[await ev("()=>__DH.SHOP.on"),await calls('info'),await vis('#tuBtn')]
        check('info enabled:false: shop off, no Top up',r[0]==False and len(r[1])==1 and not r[2],r)
        gb=await gbtns();na=await T('gs_nab')
        check('desktop app, shop off: "The gem shop is not available right now." and no "Steam version" button',await ev("()=>document.getElementById('gemNote').textContent")==await T('gs_na')=='The gem shop is not available right now.' and all(x['d'] and x['t']==na for x in gb) and na!=sv,gb)
        await fresh({'shards':0},{'enabled':False,'nosteam':True});await lab()
        check('desktop app without Steam running: the note says Steam is not running',await ev("()=>document.getElementById('gemNote').textContent")==await T('se_nosteam'))
        await fresh({'shards':0},{'info':'throw'});await lab()
        check('info rejects: shop off, no error box',await ev("()=>__DH.SHOP.on")==False and not await vis('#tuBtn') and not await vis('#errBox'))
        await fresh({'shards':0},{'missing':'info'});await lab()
        check('bridge without info(): shop off',await ev("()=>__DH.SHOP.on")==False and not await vis('#tuBtn'))

        # ---- 4. enabled: gem balance and Top up button
        await fresh({'shards':20},{'gems':1000});await lab()
        check('info enabled: shop on with the wallet gems',await ev("()=>[__DH.SHOP.on,__DH.SHOP.gems,__DH.SHOP.owned.length]")==[True,1000,0])
        check('gem balance next to the shards, Top up button shown',await vis('#gemChip') and await vis('#tuBtn') and await ev("()=>document.getElementById('gemN').textContent")=='1,000')
        check('onUpdate() subscribed once',await ev("()=>__shopSubs.length")==1)
        gb=await gbtns();ul=await T('l_unlock')
        check('paid skins can be unlocked, with a gem price badge',all((not x['d']) and x['t']==ul for x in gb) and await ev("()=>[...document.querySelectorAll('#gridGem .cost span')].every(s=>s.textContent.trim()==='500'&&s.querySelector('img'))"),gb)
        check('bonus tags on the cards',await ev("()=>[...document.querySelectorAll('#gridGem .gfx:not(.glook)')].map(s=>s.textContent)")==['+5% weapon damage','+5% digging speed','+5% max health','+5% move speed','+5% turret damage','+5% Core max health'])

        # ---- 5. Top up screen (USD, English)
        await ev("()=>{__shopCfg.hold=['open']}")
        await pg.click('#tuBtn');await until("()=>__DH.mode==='topup'&&__held('open')===1")
        ld=await ev("()=>({mode:__DH.mode,st:document.getElementById('tuStat').textContent,cls:document.getElementById('tuStat').className,n:document.querySelectorAll('.tucard').length})")
        check('Top up opens with a loading line',ld['mode']=='topup' and ld['st']==await T('tu_load') and 'wait' in ld['cls'],ld)
        check('Top up is a .sheet screen',await ev("()=>!!document.querySelector('#topup > .sheet')"))
        await ev("()=>{__shopCfg.hold=[];__release('open')}")
        await topup_ready()
        tp=await ev("()=>({open:__shopCalls.filter(c=>c[0]==='open'),cards:[...document.querySelectorAll('.tucard')].map(c=>({g:c.querySelector('.tug').textContent,p:c.querySelector('.tup').textContent,f:c.querySelector('.tufor').textContent,best:c.classList.contains('tubv'),tag:(c.querySelector('.tubest')||{}).textContent||'',k:c.querySelector('[data-tu]').dataset.tu,d:c.querySelector('.tubuy').disabled})),st:document.getElementById('tuStat').className,n:document.getElementById('tuN').textContent,cancel:document.getElementById('tuCancel').classList.contains('hidden')})")
        check('open() called with the game language',tp['open']==[['open','en']],tp['open'])
        check('two packs with gem amounts',[c['g'] for c in tp['cards']]==['500','1,000'],tp['cards'])
        check('USD prices formatted',[norm(c['p']) for c in tp['cards']]==['$4.99','$8.99'],[c['p'] for c in tp['cards']])
        check('pack labels count the current balance (1,000 gems): 3 of 6, 4 of 6',[c['f'] for c in tp['cards']]==[await Fm('tu_for',{'n':3,'t':6}),await Fm('tu_for',{'n':4,'t':6})],[c['f'] for c in tp['cards']])
        check('BEST VALUE on g1000 (lowest price per gem, 2,000 gems still needed)',[c['best'] for c in tp['cards']]==[False,True],tp['cards'])
        bv=await ev("()=>{const D=__DH;D.SHOP.gems=0;D.renderTopup();const r=[...document.querySelectorAll('.tucard')].map(c=>[c.classList.contains('tubv'),(c.querySelector('.tubest')||{}).textContent||'']);D.SHOP.gems=1000;D.renderTopup();return r}")
        check('best value tag on g1000 with 0 gems (from the data)',[x[0] for x in bv]==[False,True] and bv[1][1]==await T('tu_best'),bv)
        check('Buy buttons with data-tu keys, enabled, status line hidden, no Cancel',[c['k'] for c in tp['cards']]==['b:g500','b:g1000'] and not any(c['d'] for c in tp['cards']) and 'hidden' in tp['st'] and tp['cancel'],tp)
        pv=await T('tu_priv')
        check('privacy line shown and names the purchase history, no "only"',await ev("()=>document.querySelector('.tunote span').textContent")==pv and 'purchase history' in pv and 'currency' in pv and not re.search(r'\bonly\b',pv),pv)
        # buy: waiting line, buttons disabled, a Cancel button, then the new balance (the fake's reply is held until released)
        await ev("()=>{__shopCfg.hold=['buy']}")
        await pg.click('[data-tu="b:g500"]');await until("()=>__DH.SHOP.busy&&__held('buy')===1")
        bw=await ev("()=>({busy:__DH.SHOP.busy,st:document.getElementById('tuStat').textContent,dis:[...document.querySelectorAll('.tubuy')].every(b=>b.disabled),cv:document.getElementById('tuCancel').offsetParent!==null,cd:document.getElementById('tuCancel').disabled,ck:document.getElementById('tuCancel').dataset.tu})")
        tw=await T('tu_wait')
        check('while buying: "Finish the purchase in the Steam window that just opened." and Buy disabled',bw['busy'] and bw['st']==tw=='Finish the purchase in the Steam window that just opened.' and bw['dis'],bw)
        check('while buying: a Cancel button with a data-tu focus key',bw['cv'] and not bw['cd'] and bw['ck']=='cancel',bw)
        await ev("()=>{__shopCfg.hold=[];__release('buy')}");await until(msg_done)
        bo=await ev("()=>({g:__DH.SHOP.gems,msg:document.getElementById('tuMsg').textContent,cls:document.getElementById('tuMsg').className,n:document.getElementById('tuN').textContent,dis:[...document.querySelectorAll('.tubuy')].some(b=>b.disabled),buy:__shopCalls.filter(c=>c[0]==='buy'),cv:document.getElementById('tuCancel').offsetParent!==null})")
        check('buy success updates the balance and says so, Cancel gone',bo['g']==1500 and bo['n']=='1,500' and '1,500' in bo['msg'] and 'ok' in bo['cls'] and not bo['dis'] and bo['buy']==[['buy','g500']] and not bo['cv'],bo)
        # Cancel while the purchase waits: buy() answers 'canceled' (not paid) or ok with the wallet (paid after all)
        await ev("()=>{__shopCfg.hold=['buy']}")
        await pg.click('[data-tu="b:g1000"]');await until("()=>__held('buy')===1&&document.getElementById('tuCancel').offsetParent!==null")
        await pg.click('#tuCancel');await until(msg_done)
        c1=await ev("()=>({c:__shopCalls.filter(c=>c[0]==='cancel').length,t:document.getElementById('tuMsg').textContent,g:__DH.SHOP.gems,cv:document.getElementById('tuCancel').offsetParent!==null,dis:[...document.querySelectorAll('.tubuy')].some(b=>b.disabled)})")
        check('Cancel calls steamBridge.shop.cancel() once and ends the wait: "Purchase canceled", no gems, Buy enabled',c1['c']==1 and c1['t']==await T('se_canceled') and c1['g']==1500 and not c1['cv'] and not c1['dis'],c1)
        await ev("()=>{__shopCfg.cancelPaid=true}")
        await pg.click('[data-tu="b:g500"]');await until("()=>__held('buy')===1&&document.getElementById('tuCancel').offsetParent!==null")
        await pg.click('#tuCancel');await until(msg_done)
        c2=await ev("()=>({g:__DH.SHOP.gems,t:document.getElementById('tuMsg').textContent})")
        check('Cancel after the player had paid: the gems arrive and the thank-you line shows',c2['g']==2000 and '2,000' in c2['t'],c2)
        await ev("()=>{__shopCfg.cancelPaid=false;__shopCfg.hold=[];__shopCfg.gems=1500;__DH.SHOP.gems=1500;__DH.renderTopup()}")
        # every error code gives a readable message, the balance does not change
        await ev("()=>{__DH.shopReMs=1e9}")
        res=[]
        for code,want in [('canceled','canceled'),('offline','offline'),('nosteam','nosteam'),('auth','auth'),('timeout','timeout'),('gems','gems'),('locked','locked'),('steam','steam'),('bad','bad'),('busy','busy'),('off','off'),('weird','bad'),('throw','offline')]:
            await ev("(c)=>{__shopCfg.buy=c}",code)
            await pg.click('[data-tu="b:g1000"]');await until(msg_done)
            m=await ev("()=>({t:document.getElementById('tuMsg').textContent,c:document.getElementById('tuMsg').className,g:__DH.SHOP.gems,busy:__DH.SHOP.busy})")
            exp=await T('se_'+want)
            good=m['t']==exp and m['g']==1500 and not m['busy'] and len(exp)>12 and not exp.startswith('se_') and (('err' in m['c'])!=(want=='canceled'))
            res.append((code,good))
            if not good: print('   ',code,m,exp)
        check('buy canceled and every error code show their message',all(g for c,g in res),[c for c,g in res if not g])
        msgs=await ev("()=>['off','nosteam','offline','auth','canceled','timeout','gems','locked','steam','bad','busy','slow'].map(k=>__DH.T('se_'+k))")
        check('all 12 error texts are different',len(set(msgs))==12,msgs)
        check('the timeout text says where the gems show up',re.search(r'next time you open the Top up screen',await T('se_timeout')) is not None)
        check('the busy text sends the player to the Steam window, not the overlay',await T('se_busy')=='A purchase is already running. Finish it in the Steam window first.')
        # after a purchase that timed out, the game asks open() again quietly (about 3 minutes; shortened here)
        await ev("()=>{__DH.shopReMs=300;__shopCfg.buy='timeout'}");n0=await ncalls('open')
        await pg.click('[data-tu="b:g500"]');await until(msg_done)
        await ev("()=>{__shopCfg.gems=2000}")
        ok=await until("(n)=>__shopCalls.filter(c=>c[0]==='open').length>n&&__DH.SHOP.gems===2000",n0,timeout=5000)
        check('timeout: open() is called again quietly a while later and the late gems show',ok and await ev("()=>document.getElementById('tuN').textContent")=='2,000',await ev("()=>[__DH.SHOP.gems,__shopCalls.filter(c=>c[0]==='open').length]"))
        await ev("()=>{__DH.shopReMs=180000;__shopCfg.buy='ok';__shopCfg.gems=1500;__DH.SHOP.gems=1500;__DH.renderTopup();__DH.renderLab()}")
        await pg.keyboard.press('Escape');await until("()=>__DH.mode==='lab'")
        check('Escape closes Top up back to the Lab, the Lab shows the new balance',await ev("()=>__DH.mode")=='lab' and await ev("()=>document.getElementById('gemN').textContent")=='1,500')
        # canBuy false, open() errors, a missing buy()
        await ev("()=>{__shopCfg.canBuy=false}");await pg.click('#tuBtn');await topup_ready()
        cb=await ev("()=>({st:document.getElementById('tuStat').textContent,dis:[...document.querySelectorAll('.tubuy')].map(b=>b.disabled)})")
        check('canBuy false: Buy disabled with an explanation',cb['dis']==[True,True] and cb['st']==await T('tu_cant'),cb)
        nb=await ncalls('buy')
        await pg.click('[data-tu="b:g500"]',force=True);await frames(4)
        check('canBuy false: clicking Buy does nothing',await ncalls('buy')==nb)
        await ev("()=>{__shopCfg.canBuy=true;__shopCfg.open='offline';__DH.closeTopup();__DH.openTopup()}");await until("()=>document.getElementById('tuStat').textContent===__DH.T('se_offline')")
        cb=await ev("()=>({st:document.getElementById('tuStat').textContent,dis:[...document.querySelectorAll('.tubuy')].every(b=>b.disabled)})")
        check('open() error: readable message, Buy disabled',cb['st']==await T('se_offline') and cb['dis'],cb)
        await ev("()=>{__shopCfg.open='ok';__DH.closeTopup();__DH.openTopup()}");await topup_ready()
        check('open() works again after an error',await ev("()=>[...document.querySelectorAll('.tubuy')].every(b=>!b.disabled)&&document.getElementById('tuStat').classList.contains('hidden')"))
        # open() that takes too long: a "slow" line (no payment text); its late answer brings the store and clears the line
        await ev("()=>{__DH.SHOP_MS.open=150;__shopCfg.hold=['open'];__DH.closeTopup();__DH.openTopup()}")
        await until("()=>document.getElementById('tuStat').textContent===__DH.T('se_slow')")
        sl=await ev("()=>({st:document.getElementById('tuStat').textContent,dis:[...document.querySelectorAll('.tubuy')].every(b=>b.disabled)})")
        check('open() timeout: "the shop is taking too long" (not the payment text), Buy disabled',sl['st']==await T('se_slow') and sl['st']!=await T('se_timeout') and sl['dis'],sl)
        await ev("()=>{__shopCfg.hold=[];__release('open')}")
        check('a late open() result enables Buy and clears the error',await until("()=>[...document.querySelectorAll('.tubuy')].length===2&&[...document.querySelectorAll('.tubuy')].every(b=>!b.disabled)&&document.getElementById('tuStat').classList.contains('hidden')"))
        await ev("()=>{__DH.SHOP_MS.open=45000}")
        # timeouts: a call that hangs settles as 'timeout'; a late result still updates the wallet
        r=await ev("async()=>{__shopCfg.open='hang';const r=await __DH.shopCall('open',['en'],80);__shopCfg.open='ok';return r}")
        check('a bridge call that never answers ends as timeout',r=={'ok':False,'error':'timeout'},r)
        r=await ev("async()=>{__shopCfg.hold=['buy'];const g0=__DH.SHOP.gems,p=__DH.shopCall('buy',['g500'],60),r=await p;const g1=__DH.SHOP.gems;__shopCfg.hold=[];__release('buy');return {r,g0,g1}}")
        ok=await until("(g)=>__DH.SHOP.gems===g+500",r['g0'])
        check('a purchase that answers after the timeout still adds its gems',r['r']['error']=='timeout' and r['g1']==r['g0'] and ok,r)
        r=await ev("async()=>{const s=window.steamBridge.shop,f=s.unlock;delete s.unlock;const r=await __DH.shopCall('unlock',['aurora']);s.unlock=f;return r}")
        check('a missing bridge function gives "off"',r=={'ok':False,'error':'off'},r)
        await ev("()=>__DH.closeTopup()")
        # a bridge without cancel(): no Cancel button
        await fresh({'shards':0},{'gems':0,'missing':'cancel','hold':['buy']});await lab();await pg.click('#tuBtn');await topup_ready()
        await pg.click('[data-tu="b:g500"]');await until("()=>__held('buy')===1")
        check('bridge without cancel(): no Cancel button while buying',not await vis('#tuCancel'))
        await ev("()=>{__shopCfg.hold=[];__release('buy')}");await until(msg_done)

        # ---- 6. prices per language and currency
        idr_ok=True
        for lang,cur,want,gt in [('id','IDR',['Rp 44.999','Rp 79.999'],'Kostum Gem'),('en','IDR',['IDR 44,999','IDR 79,999'],'Gem Suits'),('es','EUR',['4,99 €','8,99 €'],'Trajes de gema'),('zh','USD',['US$4.99','US$8.99'],'宝石套装')]:
            await fresh({'shards':0},{'currency':cur},lang=lang);await lab();await pg.click('#tuBtn');await topup_ready()
            got=await ev("()=>[...document.querySelectorAll('.tup')].map(e=>e.textContent)")
            check(f'{cur} prices in {lang}: {", ".join(want)}',[norm(x) for x in got]==want,got)
            if cur=='IDR': idr_ok=idr_ok and len(got)==2 and all(re.fullmatch(r'(Rp|IDR) \d{2,3}[.,]999',norm(x)) for x in got)
            check(f'{lang}: the paid suits are called "{gt}"',await T('gs_title')==gt,await T('gs_title'))
        check('IDR prices are whole rupiah (no decimal part)',idr_ok)
        # the shop (main.js, shop_client.js, server) knows only en/id/es/zh: the other game languages open it in English
        for lang in ['de','pt','ru','ja']:
            await fresh({'shards':0},{},lang=lang);await lab();await pg.click('#tuBtn');await topup_ready()
            r=await ev("()=>({o:__shopCalls.filter(c=>c[0]==='open').map(c=>c[1]),n:document.querySelectorAll('.tucard').length})")
            check(f'{lang}: Top up opens the shop in a language it knows (en) and shows the packs',r['o'] and all(x=='en' for x in r['o']) and r['n']==2,r)

        # ---- 7. unlock flow through ask()
        await fresh({'shards':0},{'gems':1000});await lab()
        await pg.click('[data-lab="g:aurora"]');await until("()=>__DH.mode==='ask'")
        a=await ev("()=>({mode:__DH.mode,t:document.getElementById('askT').textContent,s:document.getElementById('askS').textContent,no:document.getElementById('askNo').className})")
        check('Unlock asks "Unlock Aurora Suit for 500 gems?" with Cancel as the default',a['mode']=='ask' and a['t']=='Unlock Aurora Suit for 500 gems?' and 'primary' in a['no'] and '1,000' in a['s'],a)
        await pg.click('#askNo');await until("()=>__DH.mode==='lab'")
        check('Cancel does nothing',await ev("()=>__DH.mode")=='lab' and await ncalls('unlock')==0 and await ev("()=>[__DH.SHOP.gems,__DH.SHOP.owned.length,__DH.META.sel.skin]")==[1000,0,'classic'])
        # a double click (or double tap) on UNLOCK when the confirm button opens right under the pointer: the UNLOCK button is
        # moved to where the dialog's UNLOCK appears, then real mouse clicks land on the same spot twice
        await pg.click('[data-lab="g:aurora"]');await until("()=>__DH.mode==='ask'");await pg.wait_for_timeout(50)
        yr=await ev("()=>{const r=document.getElementById('askYes').getBoundingClientRect();return {x:r.left+r.width/2,y:r.top+r.height/2}}")
        await pg.click('#askNo');await until("()=>__DH.mode==='lab'")
        # (a proxy UNLOCK button with the same data-lab key, placed in the Lab's untransformed root so hover lifts and the
        # entrance animation of the cards cannot move it; the Lab's click handler treats it like the card's own button)
        pin="""(p)=>{let b=document.getElementById('dcProxy');if(!b){b=document.createElement('button');b.id='dcProxy';b.dataset.lab='g:aurora';document.getElementById('lab').appendChild(b)}
          b.style.cssText='position:fixed;left:'+(p.x-30)+'px;top:'+(p.y-12)+'px;width:60px;height:24px;z-index:50';const e=document.elementFromPoint(p.x,p.y);return e===b}"""
        pinned=await ev(pin,yr)
        await pg.mouse.click(yr['x'],yr['y'],click_count=2)
        await frames(3)
        dc=await ev("()=>[__DH.mode,__shopCalls.filter(c=>c[0]==='unlock').length]")
        check('double click on UNLOCK: the second click does not confirm the dialog',pinned and dc==['ask',0],[pinned,dc])
        await pg.click('#askNo');await until("()=>__DH.mode==='lab'");pinned=await ev(pin,yr)
        await pg.mouse.click(yr['x'],yr['y']);await until("()=>__DH.mode==='ask'");await pg.mouse.click(yr['x'],yr['y'])
        await frames(3)
        dc=await ev("()=>[__DH.mode,__shopCalls.filter(c=>c[0]==='unlock').length]")
        check('two quick single clicks on the same spot: the confirm button ignores the second (400 ms)',pinned and dc==['ask',0],[pinned,dc])
        await pg.click('#askNo');await until("()=>__DH.mode==='lab'");await ev("()=>document.getElementById('dcProxy').remove()")
        await pg.click('[data-lab="g:aurora"]');await until("()=>__DH.mode==='ask'");await pg.click('#askYes')
        await until("()=>!__DH.SHOP.busy&&__DH.SHOP.owned.includes('aurora')")
        u=await ev("()=>({c:__shopCalls.filter(c=>c[0]==='unlock'),own:__DH.SHOP.owned,g:__DH.SHOP.gems,sel:__DH.META.sel.skin,look:__DH.CHAR.idle===__DH.SKINSETS.aurora.idle,msg:document.getElementById('labMsg').textContent,n:document.getElementById('gemN').textContent,b:document.querySelector('[data-lab=\"g:aurora\"]').textContent.trim(),bd:document.querySelector('[data-lab=\"g:aurora\"]').disabled})")
        check('OK calls unlock and wears the skin',u['c']==[['unlock','aurora']] and u['own']==['aurora'] and u['g']==500 and u['sel']=='aurora' and u['look'] and u['n']=='500' and u['bd'] and u['b']==await T('l_sel') and 'Aurora Suit' in u['msg'],u)
        check('the owned list is not stored in META or localStorage',await ev("()=>!__DH.META.skins.includes('aurora')&&!Object.keys(localStorage).some(k=>String(localStorage.getItem(k)).includes('\"owned\":[\"'))"))
        # while an unlock runs, TOP UP is disabled
        await ev("()=>{__shopCfg.hold=['unlock']}")
        await pg.click('[data-lab="g:quartz"]');await until("()=>__DH.mode==='ask'");await pg.click('#askYes')
        await until("()=>__DH.SHOP.busy&&__held('unlock')===1")
        check('while unlocking: TOP UP is disabled and the line says "Unlocking…"',await ev("()=>document.getElementById('tuBtn').disabled&&document.getElementById('labMsg').textContent===__DH.T('gs_wait')"))
        await ev("()=>{__shopCfg.hold=[];__release('unlock')}");await until("()=>!__DH.SHOP.busy&&__DH.SHOP.owned.includes('quartz')")
        check('second unlock spends the rest, TOP UP enabled again',await ev("()=>[__DH.SHOP.gems,__DH.SHOP.owned.join(),__DH.META.sel.skin,document.getElementById('tuBtn').disabled]")==[0,'aurora,quartz','quartz',False])
        await pg.click('[data-lab="g:comet"]');await until("()=>__DH.mode==='topup'")
        check('not enough gems: Unlock opens the Top up screen (no ask)',await ev("()=>__DH.mode")=='topup' and await ncalls('unlock')==2)
        await topup_ready()
        fl=await ev(cards)
        check('labels count only the 4 suits left: 1 of the 4 suits left, 2 of the 4',[c['f'] for c in fl]==[await Fm('tu_forl',{'n':1,'t':4}),await Fm('tu_forl',{'n':2,'t':4})],fl)
        await ev("()=>__DH.closeTopup()");await until("()=>__DH.mode==='lab'")
        wl=await ev("()=>document.querySelector('[data-lab=\"g:aurora\"]').textContent.trim()")
        await pg.click('[data-lab="g:aurora"]');await until("()=>__DH.META.sel.skin==='aurora'")
        check('an owned skin is worn with WEAR, no ask, no unlock call',wl==await T('gs_wear') and await ev("()=>[__DH.mode,__DH.META.sel.skin]")==['lab','aurora'] and await ncalls('unlock')==2,wl)
        await ev("()=>{__DH.SHOP.gems=1000;__shopCfg.gems=1000;__shopCfg.unlock='offline';__DH.renderLab()}")
        await pg.click('[data-lab="g:bastion"]');await until("()=>__DH.mode==='ask'");await pg.click('#askYes')
        await until("()=>!__DH.SHOP.busy&&document.getElementById('labMsg').textContent===__DH.T('se_offline')")
        check('unlock error: message, nothing changes',await ev("()=>[document.getElementById('labMsg').textContent,__DH.SHOP.owned.join(),__DH.META.sel.skin,__DH.SHOP.busy]")==[await T('se_offline'),'aurora,quartz','aurora',False])
        await lab()
        check('opening the Lab again clears the old message',not await vis('#labMsg') and await ev("()=>document.getElementById('labMsg').textContent")=='')
        # an unlock that takes too long: "slow" (not the payment text); its late answer wears the suit and says so
        await ev("()=>{__shopCfg.unlock='ok';__DH.SHOP_MS.unlock=150;__shopCfg.hold=['unlock']}")
        await pg.click('[data-lab="g:bastion"]');await until("()=>__DH.mode==='ask'");await pg.click('#askYes')
        ok=await until("()=>!__DH.SHOP.busy&&document.getElementById('labMsg').textContent===__DH.T('se_slow')")
        check('unlock timeout: "the shop is taking too long", not the payment text',ok and await T('se_slow')!=await T('se_timeout'),await ev("()=>document.getElementById('labMsg').textContent"))
        await ev("()=>{__shopCfg.hold=[];__release('unlock')}")
        ok=await until("()=>__DH.SHOP.owned.includes('bastion')&&__DH.META.sel.skin==='bastion'&&document.getElementById('labMsg').textContent.includes('Bastion Suit')")
        check('a late unlock answer wears the suit and replaces the error',ok,await ev("()=>[__DH.SHOP.owned,__DH.META.sel.skin,document.getElementById('labMsg').textContent]"))
        await ev("()=>{__DH.SHOP_MS.unlock=30000}")

        # ---- 8. bonus numbers
        await fresh({'shards':0,'sel':{'skin':'aurora','mode':'cozy'}},{'owned':ALL})
        res=await ev("""()=>{const D=__DH,o={},K=['dmg','mine','hp','spd','tdmg','core'];
          for(const id of ['aurora','quartz','bastion','comet','circuit','aegis','classic','ember']){D.META.sel.skin=id;D.setModeRaw('menu');D.META.sel.mode='cozy';D.start();D.setModeRaw('play');o[id]=K.map(k=>D.skinFx(k))}
          for(const m of ['daily','weekly']){D.META.sel.skin='aurora';D.setModeRaw('menu');D.META.sel.mode=m;D.start();D.setModeRaw('play');o[m]=K.map(k=>D.skinFx(k))}
          D.META.sel.mode='cozy';D.setModeRaw('menu');return o}""")
        K=['dmg','mine','hp','spd','tdmg','core']
        okfx=all(res[i]==[1.05 if FX[i]==k else 1 for k in K] for i in ALL)
        check('skinFx(k) is 1.05 for the worn skin\'s bonus and 1 for the rest',okfx,res)
        check('no bonus with Classic or a shard costume',res['classic']==[1]*6 and res['ember']==[1]*6,res)
        check('no bonus in the Daily and Weekly Challenges',res['daily']==[1]*6 and res['weekly']==[1]*6,res)
        pu=await ev("""()=>{const D=__DH,o={},run=id=>{D.META.sel.skin=id;D.setModeRaw('menu');D.META.sel.mode='cozy';D.start();D.setModeRaw('play');D.S.tip=null};
          for(const id of ['classic','circuit']){run(id);o['t_'+id]=D.tStat({type:'bolt',lvl:1}).dmg}
          for(const id of ['classic','aurora']){run(id);D.P.fireCd=0;D.S.wi=0;const n=D.bullets.length;D.fire();o['w_'+id]=D.bullets.slice(n).map(b=>b.dmg)[0]}
          for(const id of ['classic','comet']){run(id);D.P.vx=0;D.keys.arrowright=true;D.tick(1);D.keys.arrowright=false;o['s_'+id]=D.P.vx}
          D.setModeRaw('menu');return o}""")
        check('Circuit Suit: turret damage x1.05 at the point of use',abs(pu['t_circuit']/pu['t_classic']-1.05)<1e-9,pu)
        check('Aurora Suit: weapon damage x1.05 at the point of use',pu['w_classic'] and abs(pu['w_aurora']/pu['w_classic']-1.05)<1e-9,pu)
        check('Comet Suit: move speed x1.05 at the point of use',pu['s_classic']>0 and abs(pu['s_comet']/pu['s_classic']-1.05)<1e-6,pu)
        check('S.mods is never changed by a skin',await ev("()=>{const D=__DH;D.META.sel.skin='aurora';D.META.sel.mode='cozy';D.start();const m=JSON.stringify(D.S.mods);D.setModeRaw('menu');return m}")==await ev("()=>{const D=__DH;D.META.sel.skin='classic';D.start();const m=JSON.stringify(D.S.mods);D.setModeRaw('menu');return m}"))

        # ---- 9. max health and Core max health never stack
        HP="()=>{const D=__DH;return [D.P.maxHp,Math.round(D.P.hp),D.core.maxHp,Math.round(D.core.hp),D.S.skb.hp,D.S.skb.core]}"
        SAVED="()=>{const d=JSON.parse(localStorage.getItem('deephold_save'));return [d.P.maxHp,d.P.hp,d.core.maxHp,d.core.hp,d.S.skb,d.P.hn===undefined?null:d.P.hn]}"
        await ev("()=>{const D=__DH;D.META.sel.skin='bastion';D.META.sel.mode='cozy';D.setModeRaw('menu');D.start();D.setModeRaw('play');D.S.tip=null}")
        check('Bastion Suit: max health 105 at the start, full',await ev(HP)==[105,105,500,500,5,0],await ev(HP))
        # the save holds the base values (no suit bonus) and skb {0,0}; loading adds the bonus back once
        await ev("()=>{const D=__DH;D.setModeRaw('menu');D.save()}")
        check('the save holds base max health without the suit bonus (100, skb 0)',await ev(SAVED)==[100,100,500,500,{'hp':0,'core':0},None],await ev(SAVED))
        await ev("()=>{const D=__DH;D.load('cz');D.setModeRaw('play')}")
        check('loading a save without the bonus in it gives the same numbers (105)',await ev(HP)==[105,105,500,500,5,0],await ev(HP))
        # an older build that ignores skb loads 100 and writes it back without skb: back here it is 105, never 110
        ob=await ev("""()=>{const D=__DH;D.setModeRaw('menu');D.save();const d=JSON.parse(localStorage.getItem('deephold_save'));delete d.S.skb;localStorage.setItem('deephold_save',JSON.stringify(d));
          D.load('cz');D.setModeRaw('play');return [d.P.maxHp,D.P.maxHp,D.S.skb.hp]}""")
        check('a save rewritten by an older build (no skb): the older build saw 100, here 105, no stacking',ob==[100,105,5],ob)
        # a v1.6 save written before this fix (bonus inside maxHp, skb {hp:5}) still loads the same numbers
        o6=await ev("""()=>{const D=__DH;D.setModeRaw('menu');D.save();const d=JSON.parse(localStorage.getItem('deephold_save'));d.P.maxHp=105;d.P.hp=105;d.S.skb={hp:5,core:0};localStorage.setItem('deephold_save',JSON.stringify(d));
          D.load('cz');D.setModeRaw('play');return [D.P.maxHp,Math.round(D.P.hp),D.S.skb.hp]}""")
        check('an earlier v1.6 save (bonus inside max health, skb 5) loads as 105',o6==[105,105,5],o6)
        lo=await ev("""()=>{const D=__DH;D.setModeRaw('menu');D.P.hp=3;D.save();const d=JSON.parse(localStorage.getItem('deephold_save'));D.load('cz');const a=[d.P.hp,d.P.hn,D.P.maxHp,D.P.hp];D.P.hp=D.P.maxHp;D.setModeRaw('play');return a}""")
        check('3 health with Bastion: saved as base 1 (+ real 3), loads as 3, not healed',lo==[1,3,105,3],lo)
        cyc=[]
        for i in range(3):
            await ev("()=>{const D=__DH;D.setModeRaw('menu');D.save();D.load('cz');D.setModeRaw('play')}");cyc.append(await ev(HP))
        check('3 save/load cycles with the same skin: no stacking',cyc==[[105,105,500,500,5,0]]*3,cyc)
        sw=[]
        for i in range(3):
            await ev("()=>{const D=__DH;D.setModeRaw('menu');D.save();D.META.sel.skin='aegis';D.load('cz');D.setModeRaw('play')}");sw.append(await ev(HP))
            await ev("()=>{const D=__DH;D.setModeRaw('menu');D.save();D.META.sel.skin='bastion';D.load('cz');D.setModeRaw('play')}");sw.append(await ev(HP))
        check('3 cycles switching Bastion <-> Aegis between sessions: no stacking',sw==[[100,100,525,525,0,25],[105,105,500,500,5,0]]*3,sw)
        for i in range(2):
            await ev("()=>{const D=__DH;D.setModeRaw('menu');D.save();D.META.sel.skin='classic';D.load('cz');D.save();D.META.sel.skin='bastion';D.load('cz');D.setModeRaw('play')}")
        check('switching to Classic and back: still 105',await ev(HP)==[105,105,500,500,5,0],await ev(HP))
        # a Shop upgrade changes the base: the bonus follows (125 -> +6)
        up=await ev("""()=>{const D=__DH;D.S.ore.c=99;D.S.ore.i=99;D.openShop();D.buy('u:vit');D.setModeRaw('menu');D.skinFix();const a=[D.P.maxHp,D.S.skb.hp];D.save();D.load('cz');return a.concat([D.P.maxHp,D.S.skb.hp])}""")
        check('More Health upgrade with Bastion: 125 base +6, kept after reload',up==[131,6,131,6],up)
        # the frame loop keeps it in step too (Core service-style change)
        await ev("()=>{const D=__DH;D.META.sel.skin='aegis';D.save();D.load('cz');D.core.maxHp+=80;D.core.hp+=80}")
        ok=await until("()=>__DH.core.maxHp===609&&__DH.S.skb.core===29")
        check('Core Armor-style change with Aegis: bonus follows in the frame loop (580 base -> +29)',ok,await ev(HP))
        # losing the skin (refund): removed cleanly, never kills, never heals. The game stays out of 'play' (no health regen).
        await ev("()=>{const D=__DH;D.META.sel.skin='bastion';D.save();D.load('cz');D.setModeRaw('menu');D.P.hp=50}")
        await ev("async()=>{__shopCfg.owned=['aurora','quartz','comet','circuit','aegis'];await __DH.shopInit()}")
        rf=await ev(HP)
        check('refund of the worn Bastion Suit: max health back to 125, current health -6, not healed',rf[0]==125 and rf[1]==44 and rf[4]==0 and await ev("()=>__DH.wornSkin()")==None,rf)
        await ev("async()=>{__shopCfg.owned=['aurora','quartz','bastion','comet','circuit','aegis'];await __DH.shopInit()}")
        o2=await ev(HP);check('owning it again adds the bonus back once',o2[0]==131 and o2[4]==6 and o2[1]==50,o2)
        await ev("async()=>{__DH.P.hp=3;__shopCfg.owned=['aurora'];await __DH.shopInit()}")
        k=await ev("()=>[__DH.P.hp,__DH.P.maxHp,__DH.P.dead]")
        check('removing the bonus at 3 HP does not kill',k==[1,125,False],k)
        await ev("async()=>{__shopCfg.owned=['aurora','quartz','bastion','comet','circuit','aegis'];await __DH.shopInit()}")
        # a save from before v1.6 (no skb, base max health): the bonus is added once
        old=await ev("""()=>{const D=__DH;D.META.sel.skin='classic';D.skinFix();D.save();const d=JSON.parse(localStorage.getItem('deephold_save'));delete d.S.skb;localStorage.setItem('deephold_save',JSON.stringify(d));
          D.META.sel.skin='bastion';D.load('cz');const a=[D.P.maxHp,D.S.skb.hp];D.save();D.load('cz');return a.concat([D.P.maxHp,D.S.skb.hp,d.P.maxHp])}""")
        check('old save without the record: bonus added once, then stable',old==[131,6,131,6,125],old)
        # shop unavailable while continuing: no bonus, then it comes back once the shop answers
        r=await ev("async()=>{const D=__DH;D.save();__shopCfg.enabled=false;await D.shopInit();D.load('cz');const a=[D.P.maxHp,D.S.skb.hp,D.META.sel.skin];__shopCfg.enabled=true;await D.shopInit();return a.concat([D.P.maxHp,D.S.skb.hp])}")
        check('offline: Classic look and no bonus, META choice kept; back online: bonus once',r==[125,0,'bastion',131,6],r)
        # a replayed night: the night starts from the night-start save, so reloading never adds up
        await ev("()=>{const D=__DH;D.setModeRaw('play');D.P.hp=D.P.maxHp;D.core.hp=D.core.maxHp;D.save()}")
        await ev("()=>{const D=__DH;D.startNight(false);D.tick(30);D.hurtPlayer(20);D.damageCore(40)}")
        await ev("()=>{__DH.setModeRaw('menu')}");await pg.reload();await until("()=>window.__DH&&__DH.SHOP.ready")
        await ev("()=>{const D=__DH;D.cont('cz');D.setModeRaw('play')}")
        n1=await ev(HP)
        await ev("()=>{const D=__DH;D.startNight(false);D.tick(30);D.setModeRaw('menu')}");await pg.reload();await until("()=>window.__DH&&__DH.SHOP.ready")
        await ev("()=>{const D=__DH;D.cont('cz');D.setModeRaw('play')}")
        n2=await ev(HP)
        check('replaying a night twice (page reloads): max health unchanged',n1==n2 and n1[0]==131 and n1[4]==6 and n1[2]==await ev("()=>__DH.core.maxHp"),[n1,n2])
        r=await ev("()=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode='daily';D.META.sel.skin='bastion';D.start();const a=[D.P.maxHp,D.S.skb.hp];D.setModeRaw('menu');D.META.sel.mode='weekly';D.META.sel.skin='aegis';D.start();a.push(D.core.maxHp,D.S.skb.core);D.setModeRaw('menu');D.META.sel.mode='cozy';return a}")
        check('Daily / Weekly: no max health bonus',r==[100,0,500,0],r)

        # ---- 9b. onUpdate(): a newer wallet from the app (background refresh, late purchase) applies like info()
        await fresh({'shards':0,'sel':{'skin':'bastion','mode':'cozy'}},{'owned':ALL,'gems':300})
        await ev("()=>{const D=__DH;D.start();D.setModeRaw('menu')}")
        u0=await ev(HP)
        await lab()
        await ev("()=>__shopUpd({enabled:true,owned:['aurora','quartz','comet','circuit','aegis'],gems:0})")
        u1=await ev("()=>({hp:[__DH.P.maxHp,__DH.S.skb.hp],worn:__DH.wornSkin(),g:__DH.SHOP.gems,own:__DH.SHOP.owned.length,n:document.getElementById('gemN').textContent,b:document.querySelector('[data-lab=\"g:bastion\"]').textContent.trim(),look:__DH.CHAR.idle===__DH.SKINSETS.bastion.idle})")
        check('onUpdate refund: the suit and its bonus are gone, the Lab shows it',u0[0]==105 and u1['hp']==[100,0] and u1['worn'] is None and u1['g']==0 and u1['own']==5 and u1['n']=='0' and u1['b']==await T('l_unlock') and not u1['look'],[u0,u1])
        await ev("()=>__shopUpd({enabled:true,owned:['aurora','quartz','bastion','comet','circuit','aegis'],gems:250})")
        check('onUpdate: owning it again adds the bonus once and updates the gems',await ev("()=>[__DH.P.maxHp,__DH.S.skb.hp,__DH.SHOP.gems,document.getElementById('gemN').textContent]")==[105,5,250,'250'])
        await ev("()=>{__shopCfg.hold=['info'];__shopCfg.gems=1;window.__ip=__DH.shopInit()}");await until("()=>__held('info')===1")
        await ev("()=>__shopUpd({enabled:true,owned:['aurora'],gems:777})")
        await ev("async()=>{__shopCfg.hold=[];__release('info');await window.__ip}")
        check('an info() reply older than an onUpdate() wallet is not applied',await ev("()=>[__DH.SHOP.gems,__DH.SHOP.owned.join(),__shopSubs.length]")==[777,'aurora',1])

        # ---- 10. nothing left to buy: Top up only sells what can still be used
        await fresh({'shards':0},{'gems':0,'owned':ALL[:5]});await lab()
        check('one suit left, 0 gems: TOP UP shown',await vis('#tuBtn'))
        await pg.click('#tuBtn');await topup_ready()
        fl=await ev(cards);last=await T('tu_last')
        check('one suit left: every pack says "The last suit", no BEST VALUE, Buy enabled',all(c['f']==last and not c['best'] and not c['d'] for c in fl) and last=='The last suit',fl)
        await ev("()=>__DH.closeTopup()")
        for cfg,key,name in [({'gems':500,'owned':ALL[:5]+['prism']},'tu_enough','enough gems for the last suit'),({'gems':0,'owned':ALL+['prism']},'tu_none','every suit owned')]:
            await fresh({'shards':0},cfg);await lab()
            hid=not await vis('#tuBtn')
            await ev("()=>__DH.openTopup()");await topup_ready()
            st=await ev("()=>({t:document.getElementById('tuStat').textContent,c:document.getElementById('tuStat').className,dis:[...document.querySelectorAll('.tubuy')].map(b=>b.disabled)})")
            nb=await ncalls('buy');await pg.click('[data-tu="b:g1000"]',force=True);await frames(4)
            check(f'{name}: TOP UP hidden, Buy disabled with a line that says why, a forced click buys nothing',hid and st['t']==await T(key) and 'ok' in st['c'] and st['dis']==[True,True] and await ncalls('buy')==nb,st)
            await ev("()=>__DH.closeTopup()")
        check('the "nothing to buy" texts',await T('tu_none')=='You own every Gem Suit. There is nothing more to buy.' and 'enough gems' in await T('tu_enough'))

        # ---- 11. gamepad: focus reaches Top up and the Buy buttons, and comes back to the right button after a dialog
        await fresh({'shards':0},{'gems':1000});await ev(MOCKPAD)
        async def btn(i,on): await ev(f"()=>{{__gp.buttons[{i}].pressed={str(on).lower()};__gp.buttons[{i}].value={1 if on else 0}}}")
        ACT="()=>{const a=document.activeElement;return a?(a.id||a.dataset.lab||a.dataset.tu||a.className):''}"
        STATE="()=>{const a=document.activeElement;return __DH.mode+'|'+(a?(a.id||a.dataset.lab||a.dataset.tu||a.className):'')}"
        # Holds the button until the game has seen it (the focus or the screen changed, or cond is true), then releases it
        # and waits a few frames so the release is seen too. pollPad runs once per frame, so a fixed short tap can be missed.
        async def press(i,cond=None,arg=None):
            before=await ev(STATE)
            await btn(i,True)
            ok=await until(cond,arg) if cond else await until("(b)=>{const a=document.activeElement;return (__DH.mode+'|'+(a?(a.id||a.dataset.lab||a.dataset.tu||a.className):''))!==b}",before,timeout=3000)
            await btn(i,False);await frames(3)
            return ok
        act=lambda: ev(ACT)
        A,B,UP,DOWN,LEFT,RIGHT=0,1,12,13,14,15
        await press(DOWN,"()=>__DH.INDEV==='pad'");await lab();await until("()=>!!document.activeElement&&document.activeElement!==document.body")
        for i in range(40):
            if await act() in ('tuBtn','labClose'): break
            await press(UP)
        if await act()=='labClose': await press(LEFT)
        check('gamepad: D-pad reaches the Top up button',await act()=='tuBtn',await act())
        check('the Top up button has a data-* focus key',await ev("()=>document.getElementById('tuBtn').dataset.tu")=='open')
        await press(A,"()=>__DH.mode==='topup'&&document.querySelectorAll('.tucard').length===2&&(document.activeElement.dataset.tu||'').startsWith('b:')")
        f1=await act()
        check('gamepad: A opens Top up with a Buy button focused',await ev("()=>__DH.mode")=='topup' and f1.startswith('b:'),f1)
        await press(RIGHT);f2=await act();await press(LEFT);f3=await act();await press(RIGHT);f4=await act()
        check('gamepad: D-pad moves between the Buy buttons',f1!=f2 and f2.startswith('b:') and f3==f1 and f4==f2,[f1,f2,f3,f4])
        nb=await ncalls('buy')
        await press(A,"(n)=>__shopCalls.filter(c=>c[0]==='buy').length>n&&!__DH.SHOP.busy",nb)
        check('gamepad: A buys the focused pack',(await calls('buy'))[-1:]==[['buy',f4[2:]]] and await ev("()=>__DH.SHOP.gems")==2000,await calls('buy'))
        check('gamepad: focus stays on that Buy button after the re-render',await until("(k)=>(document.activeElement.dataset.tu||'')===k",f4),await act())
        await press(B,"()=>__DH.mode==='lab'")
        check('gamepad: B closes Top up',await ev("()=>__DH.mode")=='lab')
        check('gamepad: after closing Top up the focus is back on TOP UP (not the first Lab button)',await until("()=>document.activeElement&&document.activeElement.id==='tuBtn'"),await act())
        # the unlock dialog: B (Cancel) and A on Unlock both bring the focus back to the suit's button
        await ev("()=>document.querySelector('[data-lab=\"g:aurora\"]').focus()");await until("()=>__DH.PAD.key&&__DH.PAD.key[1]==='g:aurora'")
        await press(A,"()=>__DH.mode==='ask'")
        await press(B,"()=>__DH.mode==='lab'")
        check('gamepad: after Cancel in the unlock dialog the focus is back on the suit',await until("()=>document.activeElement&&document.activeElement.dataset.lab==='g:aurora'"),await act())
        await press(A,"()=>__DH.mode==='ask'")
        await press(RIGHT,"()=>document.activeElement&&document.activeElement.id==='askYes'")
        await press(A,"()=>__DH.mode==='lab'&&__DH.SHOP.owned.includes('aurora')&&!__DH.SHOP.busy")
        pk=await ev("()=>({k:__DH.PAD.key,a:document.activeElement?(document.activeElement.dataset.lab||document.activeElement.id):'',own:__DH.SHOP.owned,eng:__DH.META.chars})")
        check('gamepad: after Unlock in the dialog the focus key is the suit, never the Engineer (shards)',pk['k']==['data-lab','g:aurora'] and pk['a']!='c:engineer' and pk['own']==['aurora'],pk)
        sh0=await ev("()=>[__DH.META.shards,__DH.META.chars.join()]")
        await btn(A,True);await frames(4);await btn(A,False);await frames(3)
        check('gamepad: a second A press after the unlock spends nothing',await ev("()=>[__DH.META.shards,__DH.META.chars.join()]")==sh0 and await ev("()=>__DH.mode")=='lab')
        # Cancel takes the focus while a purchase waits; A on it ends the wait
        await ev("()=>{__shopCfg.hold=['buy'];__DH.openTopup()}");await topup_ready()
        await ev("()=>{const b=document.querySelector('[data-tu=\"b:g500\"]');b.focus()}");await frames(3)
        await press(A,"()=>__held('buy')===1&&document.activeElement&&document.activeElement.id==='tuCancel'")
        check('gamepad: while buying, the focus moves to Cancel',await act()=='tuCancel',await act())
        await press(A,"()=>!__DH.SHOP.busy&&document.getElementById('tuMsg').textContent!==''")
        check('gamepad: A on Cancel ends the purchase wait',await ev("()=>document.getElementById('tuMsg').textContent")==await T('se_canceled') and await ncalls('cancel')==1)
        await ev("()=>{__shopCfg.hold=[];navigator.getGamepads=()=>[];__DH.setDev('kb');__DH.closeTopup()}")
        await frames(3)

        # ---- 11b. Gem Shop on the main menu: real Top up while the shop is on, else a preview with no purchase path
        PVINFO="""()=>({mode:__DH.mode,pv:__DH.tuPrev,cls:document.getElementById('topup').classList.contains('pv'),
          packs:[...document.querySelectorAll('#tuGrid .tucard')].map(c=>({g:c.querySelector('.tug').textContent,p:c.querySelector('.tup').textContent,buy:!!c.querySelector('button')})),
          suits:[...document.querySelectorAll('#tuSk .card')].map(c=>({n:c.querySelector('.ct').textContent,fx:c.querySelector('.gfx').textContent,sw:c.querySelectorAll('.sw i').length,img:c.querySelector('.ic img').src.startsWith('data:image/png')})),
          chip:document.getElementById('tuChip').offsetParent!==null,priv:document.getElementById('tuNote').offsetParent!==null,
          note:document.getElementById('tuPvN').textContent,steam:{t:document.getElementById('tuSteam').textContent,d:document.getElementById('tuSteam').disabled,v:document.getElementById('tuSteam').offsetParent!==null},
          buys:document.querySelectorAll('#topup .tubuy,#topup [data-tu^="b:"]').length})"""
        # web build (no bridge)
        await fresh({'shards':0},{'bridge':False})
        check('menu: Gem Shop button next to Rift Lab, with a gem icon and a focus key',await ev("()=>{const b=document.getElementById('gemBtn');return b.offsetParent!==null&&b.previousElementSibling.id==='labBtn'&&b.dataset.tu==='menu'&&!!b.querySelector('img.pix')&&b.textContent.trim()===__DH.T('m_gems')}"))
        await ev("()=>{window.__opened=[];window.open=(u)=>{__opened.push(u);return null}}")
        await pg.click('#gemBtn');await frames(3)
        r=await ev(PVINFO)
        check('web: Gem Shop opens the preview',r['mode']=='topup' and r['pv'] and r['cls'],r)
        check('web preview: the 2 packs with USD prices from the built-in catalog',[x['g'] for x in r['packs']]==['500','1,000'] and [norm(x['p']) for x in r['packs']]==['$4.99','$8.99'],r['packs'])
        check('web preview: the built-in catalog matches server/catalog.json',await ev("()=>JSON.stringify(__DH.SHOP_PV.map(p=>[p.id,p.gems,p.amount,p.currency]))")==json.dumps([[p['id'],p['gems'],p['prices']['USD'],'USD'] for p in json.load(open(pathlib.Path(__file__).resolve().parent.parent/'server'/'catalog.json'))['packs']],separators=(',',':')))
        check('web preview: the 6 Gem Suits with colours, icon and bonus tag',len(r['suits'])==6 and all(x['sw']==3 and x['img'] for x in r['suits']) and [x['fx'] for x in r['suits']]==['+5% weapon damage','+5% digging speed','+5% max health','+5% move speed','+5% turret damage','+5% Core max health'],r['suits'])
        check('web preview: no Buy button, no gem balance, no privacy line',r['buys']==0 and not any(x['buy'] for x in r['packs']) and not r['chip'] and not r['priv'],r)
        check('web preview: the note says gems are sold in the Steam version',r['note']==await T('tu_pv_web')=='Gems are sold in the Steam version of Burrowlight.',r['note'])
        check('web preview: LINKS.steam empty -> "Coming soon to Steam", disabled',r['steam']['v'] and r['steam']['d'] and r['steam']['t']==await T('tu_soon'),r['steam'])
        await pg.click('#tuSteam',force=True);await frames(2)
        check('web preview: the disabled Steam button opens nothing',await ev("()=>__opened.length")==0)
        await ev("()=>{__DH.tuBuy('g500');__DH.openTopup();document.getElementById('tuGrid').click()}");await frames(2)
        check('web preview: no purchase path (tuBuy/openTopup do nothing with the shop off)',await ev("()=>[__DH.mode,__DH.tuPrev,__DH.SHOP.busy]")==['topup',True,False])
        await ev("()=>{__DH.LINKS.steam='https://store.steampowered.com/app/480/';__DH.renderTopup()}")
        check('web preview: with a Steam link the button says "Get it on Steam"',await ev("()=>{const b=document.getElementById('tuSteam');return [b.disabled,b.textContent]}")==[False,await T('tu_get')])
        await pg.click('#tuSteam');await frames(2)
        check('web preview: "Get it on Steam" opens LINKS.steam through openLink',await ev("()=>__opened")==['https://store.steampowered.com/app/480/'])
        await ev("()=>{__DH.LINKS.steam=''}")
        await pg.keyboard.press('Escape');await frames(2)
        check('web preview: Escape returns to the menu',await ev("()=>[__DH.mode,__DH.tuPrev]")==['menu',False])
        # demo, even with a working bridge: preview, bridge never called
        await fresh({'shards':0},{},url=URL+'&demo')
        await ev("()=>__DH.openGemShop()");await frames(2);r=await ev(PVINFO)
        check('demo: Gem Shop opens the preview and never calls the bridge',r['mode']=='topup' and r['pv'] and len(r['packs'])==2 and len(r['suits'])==6 and r['buys']==0 and await ev("()=>__shopCalls.length")==0 and r['note']==await T('tu_pv_web'),r)
        await ev("()=>__DH.closeTopup()")
        # desktop app with the shop off: preview with the app's own line, no shop calls besides info()
        await fresh({'shards':0},{'enabled':False})
        await ev("()=>__DH.openGemShop()");await frames(2);r=await ev(PVINFO)
        check('app, shop off: preview with "not available right now", no open/buy call',r['pv'] and r['note']==await T('gs_na') and r['buys']==0 and await ncalls('open')==0 and await ncalls('buy')==0,r)
        await ev("()=>__DH.closeTopup()")
        await fresh({'shards':0},{'enabled':False,'nosteam':True})
        await ev("()=>__DH.openGemShop()");await frames(2)
        check('app without Steam running: preview says Steam is not running',await ev("()=>document.getElementById('tuPvN').textContent")==await T('se_nosteam'))
        await ev("()=>__DH.closeTopup()")
        # desktop app while info() has not answered yet: the preview says "Connecting to Steam" (not "not available"), and
        # switches to the real Top up by itself once the shop turns on
        await ev("()=>{__DH.setModeRaw('menu')}")
        await pg.goto(URL+'&shopcfg='+urllib.parse.quote(json.dumps({'gems':1000,'hold':['info']})))
        await until("()=>window.__DH&&__held('info')===1",timeout=15000)
        await ev("()=>__DH.openGemShop()");await frames(2)
        check('app, shop still loading: the preview says Connecting to Steam',await ev("()=>[__DH.tuPrev,document.getElementById('tuPvN').textContent]")==[True,await T('tu_load')])
        await ev("()=>{__shopCfg.hold=[];__release('info')}")
        rd=await until("()=>!__DH.tuPrev&&__DH.SHOP.on") and await topup_ready();r=await ev("()=>[__DH.tuPrev,document.querySelectorAll('#tuGrid .tubuy').length,document.getElementById('tuPv').offsetParent===null,__DH.mode,document.getElementById('tuStat').textContent]")
        check('app, shop still loading: the preview turns into the real Top up when the shop turns on',rd and r[:3]==[False,2,True],[rd,r])
        await ev("()=>__DH.closeTopup()")
        check('app, shop still loading: Close returns to the menu',await ev("()=>__DH.mode")=='menu')
        # a bridge without info(): the shop is off and ready, so the preview does not stay on "Connecting to Steam"
        await ev("()=>{__DH.setModeRaw('menu')}")
        await pg.goto(URL+'&shopcfg='+urllib.parse.quote(json.dumps({'missing':'info'})))
        await until("()=>window.__DH&&__DH.SHOP.ready",timeout=15000)
        await ev("()=>__DH.openGemShop()");await frames(2)
        check('app, no info(): preview with "not available right now"',await ev("()=>[__DH.SHOP.ready,__DH.tuPrev,document.getElementById('tuPvN').textContent]")==[True,True,await T('gs_na')])
        await ev("()=>__DH.closeTopup()")
        # with a game to continue (4 big buttons) Gem Shop stays on the same row as Rift Lab at 1600x900
        await fresh({'shards':0},{'bridge':False})
        await pg.set_viewport_size({'width':1600,'height':900})
        o=await ev("()=>{const c=document.getElementById('contBtn');c.classList.remove('hidden');c.textContent=__DH.F('m_cont2',{m:__DH.T('md_w'),n:12});const a=document.getElementById('labBtn').getBoundingClientRect(),g=document.getElementById('gemBtn').getBoundingClientRect();return Math.abs(a.top-g.top)<4&&g.left>a.right}")
        check('menu with Continue: Gem Shop on the same row as Rift Lab at 1600x900',o)
        await pg.set_viewport_size({'width':1280,'height':800})
        # desktop app with the shop on: the real Top up from the menu, Close returns to the menu
        await fresh({'shards':0},{'gems':1000})
        await pg.click('#gemBtn')
        check('app, shop on: Gem Shop opens the real Top up (Buy buttons, balance, store from the bridge)',await topup_ready() and await ev("()=>[!__DH.tuPrev,document.querySelectorAll('#tuGrid .tubuy').length,document.getElementById('tuChip').offsetParent!==null,document.querySelectorAll('#tuSk .card').length,document.getElementById('tuPv').offsetParent===null]")==[True,2,True,0,True] and await ncalls('open')>=1)
        await pg.click('#tuClose');await frames(2)
        check('app, shop on: Close returns to the menu',await ev("()=>__DH.mode")=='menu')
        # gamepad: D-pad to Gem Shop, A opens, B closes, focus back on Gem Shop (preview and real)
        for cfg,name in [({'bridge':False},'preview'),({'gems':1000},'real Top up')]:
            await fresh({'shards':0},cfg);await ev(MOCKPAD)
            await press(DOWN,"()=>__DH.INDEV==='pad'");await until("()=>!!document.activeElement&&document.activeElement!==document.body")
            for i in range(12):
                if await act()=='gemBtn': break
                await press(RIGHT if await act() in ('startBtn','contBtn','labBtn') else UP)
            check(f'gamepad ({name}): D-pad reaches Gem Shop',await act()=='gemBtn',await act())
            await press(A,"()=>__DH.mode==='topup'")
            check(f'gamepad ({name}): A opens it',await ev("()=>__DH.mode")=='topup' and await ev("()=>__DH.tuPrev")==(name=='preview'))
            if name=='preview': check('gamepad preview: focus on Close (Steam button disabled)',await until("()=>document.activeElement&&document.activeElement.id==='tuClose'"),await act())
            await press(B,"()=>__DH.mode==='menu'")
            check(f'gamepad ({name}): B closes to the menu with the focus back on Gem Shop',await ev("()=>__DH.mode")=='menu' and await until("()=>document.activeElement&&document.activeElement.id==='gemBtn'"),await act())
            await ev("()=>{navigator.getGamepads=()=>[];__DH.setDev('kb')}");await frames(3)
        # Lab -> Top up still returns to the Lab
        await ev("()=>{__DH.openLab();__DH.openTopup()}");await topup_ready();await ev("()=>__DH.closeTopup()")
        check('Top up opened from the Lab still closes to the Lab',await ev("()=>__DH.mode")=='lab')

        # ---- 11c. Bundles (v1.6.1, docs/SHOP.md "Bundles"): the Prism Suit, the bundle cards (preview and real), buying,
        # ownership, the once-per-account Starter, errors, gamepad, the shimmer and the layout at three screen sizes
        DOC=open(pathlib.Path(__file__).resolve().parent.parent/'docs'/'SHOP.md',encoding='utf-8').read()
        ROWS={m[0]:(int(m[1]),float(m[2]),int(m[3].replace('.','')),float(m[4])) for m in re.findall(r'^\| `(\w+)` \| (\d+) \| [^|]+\| ([\d.]+) \| ([\d.]+) \| ([\d.]+) \|$',DOC.split('## Bundles')[1],re.M)}
        BUN="""()=>[...document.querySelectorAll('#tuBun .bucard')].map(c=>({id:c.dataset.b,hero:c.classList.contains('buhero'),own:c.classList.contains('buown'),
          rib:(c.querySelector('.burib')||{}).textContent||'',n:c.querySelector('.bun').textContent,save:(c.querySelector('.busave')||{}).textContent||'',p:c.querySelector('.bup').textContent,sep:(c.querySelector('.busep')||{}).textContent||'',
          once:(c.querySelector('.buonce')||{}).textContent||'',back:(c.querySelector('.buback')||{}).textContent||'',figs:[...c.querySelectorAll('.bufg')].map(f=>({t:f.title,x:f.classList.contains('bux'),o:f.classList.contains('buo'),img:f.querySelector('img').src.startsWith('data:image/png')})),
          tags:[...c.querySelectorAll('.butags span')].map(t=>t.textContent),btn:c.querySelector('.bubuy')?{t:c.querySelector('.bubuy').textContent,d:c.querySelector('.bubuy').disabled,k:c.querySelector('.bubuy').dataset.tu}:null}))"""
        bmap=lambda L:{c['id']:c for c in L}
        async def bun_ready(): return await until("()=>__DH.mode==='topup'&&document.querySelectorAll('#tuBun .bucard').length===4&&!__DH.SHOP.busy&&!document.getElementById('tuStat').classList.contains('wait')")
        check('docs/SHOP.md lists the 4 bundles',sorted(ROWS)==['complete','explorer','fighter','starter'],ROWS)
        # the Prism Suit
        r=await ev("()=>{const D=__DH,p=D.SKINS.find(s=>s.id==='prism'),last=D.SKINS[D.SKINS.length-1];return {last:last.id,b:p.bundle,n:p.n,fx:'fx' in p,gem:'gem' in p,cost:'cost' in p,pal:JSON.stringify(p.pal),others:D.SKINS.filter(s=>s.pal&&s.id!=='prism').map(s=>JSON.stringify(s.pal)),art:!!D.SKINSETS.prism&&D.SKINSETS.prism.idle.length>0}}")
        check('Prism Suit appended to SKINS: bundle complete, no fx, no gem, no shard cost',r['last']=='prism' and r['b']=='complete' and r['n']=='Prism Suit' and not r['fx'] and not r['gem'] and not r['cost'] and r['art'],r)
        check('Prism has its own palette (different from every other suit) with teal, violet and pink',r['pal'] not in r['others'] and all(k in r['pal'] for k in ['#5ff2e6','#9a5cff','#ffb6ef']),r['pal'])
        # Lab, shop off: Prism shows as unavailable, not in the shard costumes, never worn from an edited META
        await fresh({'shards':99,'skins':['classic','prism'],'sel':{'skin':'prism'}},{'bridge':False});await lab()
        r=await ev("()=>{const b=document.querySelector('#gridGem [data-lab=\"g:prism\"]'),c=b.closest('.card');return {t:b.textContent,d:b.disabled,tags:[...c.querySelectorAll('.tags span:not(.sw)')].map(x=>x.textContent),shard:!!document.querySelector('#gridSkin [data-lab=\"s:prism\"]'),cost:c.querySelector('.cost').textContent}}")
        check('Lab, shop off: Prism card says "Looks only" and "Complete Bundle only", button "Steam version" disabled, no gem price',r['d'] and r['t']==sv and r['tags']==[await T('gs_look'),await T('gs_cb')] and r['cost']=='',r)
        check('Prism is not a shard costume',not r['shard'])
        sh=await ev("""()=>{const D=__DH,s0=D.META.shards;const x=document.createElement('button');x.dataset.lab='s:prism';document.getElementById('gridSkin').appendChild(x);x.click();x.remove();
          D.META.sel.mode='cozy';D.start();D.setModeRaw('play');const o={s0,s1:D.META.shards,worn:D.wornSkin(),look:D.CHAR.idle===D.SKINSETS.prism.idle};D.setModeRaw('menu');return o}""")
        check('edited META with Prism and no shop: not worn, the shard path cannot buy it',sh['s1']==sh['s0']==99 and sh['worn'] is None and not sh['look'],sh)
        # preview (web): the same bundle cards from the built-in fallback, no Buy
        await ev("()=>__DH.openGemShop()");await frames(3)
        bl=await ev(BUN);bm=bmap(bl)
        check('preview: 4 bundle cards above the gem packs, Complete first as the featured card',[c['id'] for c in bl]==['complete','starter','fighter','explorer'] and bl[0]['hero'] and not any(c['hero'] for c in bl[1:]) and await ev("()=>{const a=document.getElementById('tuBunS'),g=document.getElementById('tuGrid');return a.offsetParent!==null&&!!(a.compareDocumentPosition(g)&Node.DOCUMENT_POSITION_FOLLOWING)}"),[c['id'] for c in bl])
        check('preview: the bundle names',[c['n'] for c in bl]==['Complete Bundle','Starter Pack','Fighter Bundle','Explorer Bundle'],[c['n'] for c in bl])
        check('preview: USD prices from docs/SHOP.md',all(norm(bm[k]['p'])=='$%.2f'%ROWS[k][1] for k in ROWS),[c['p'] for c in bl])
        # the cheapest mix of packs for the same gems: 500 = $4.99, 1500 = $8.99+$4.99, 3000 = 3 x $8.99
        SEPU={'starter':4.99,'fighter':13.98,'explorer':13.98,'complete':26.97}
        exp={k:int((1-ROWS[k][1]/SEPU[k])*100+1e-9) for k in ROWS}
        SV={k:await Fm('bu_save',{'n':exp[k]}) for k in ROWS}
        check('preview: "Save N%" against the cheapest mix of gem packs (Starter 40%, Fighter and Explorer 10%, Complete 14%)',all(bm[k]['save']==SV[k] for k in ROWS) and exp=={'starter':40,'fighter':10,'explorer':10,'complete':14},[exp,[c['save'] for c in bl]])
        check('preview: the price as the cheapest gem packs ("$26.97 separately" for Complete)',norm(bm['complete']['sep'])==norm(await Fm('bu_sep',{'p':'$26.97'})) and norm(bm['starter']['sep'])=='$4.99 separately' and norm(bm['fighter']['sep'])=='$13.98 separately',[c['sep'] for c in bl])
        check('preview: "Most popular" only on Complete, "Once per account" only on Starter',bm['complete']['rib']==await T('bu_pop')=='MOST POPULAR' and all(not bm[k]['rib'] for k in ['starter','fighter','explorer']) and bm['starter']['once']==await T('bu_once') and all(not bm[k]['once'] for k in ['complete','fighter','explorer']),bl)
        names={i:await ev("(i)=>__DH.SKINS.find(x=>x.id===i).n",i) for i in ALL+['prism']}
        check('preview: the suits as characters wearing them (Fighter: Aurora, Circuit, Bastion)',[f['t'] for f in bm['fighter']['figs']]==[names[i] for i in ['aurora','circuit','bastion']] and all(f['img'] for c in bl for f in c['figs']),bm['fighter']['figs'])
        check('preview: Explorer shows Quartz, Comet, Aegis; Starter shows gems',[f['t'] for f in bm['explorer']['figs']]==[names[i] for i in ['quartz','comet','aegis']] and len(bm['starter']['figs'])==1 and bm['starter']['figs'][0]['t']=='',[bm['explorer']['figs'],bm['starter']['figs']])
        check('preview: Complete shows all 7 characters with the bigger Prism in the middle',len(bm['complete']['figs'])==7 and bm['complete']['figs'][3]['t']==names['prism'] and bm['complete']['figs'][3]['x'] and sorted(f['t'] for f in bm['complete']['figs'])==sorted(names.values()),bm['complete']['figs'])
        check('preview: bonus tags (Fighter: damage, turret damage, max health; Complete: 6 bonuses + Prism looks only; Starter: +500 gems)',bm['fighter']['tags']==['+5% weapon damage','+5% turret damage','+5% max health'] and len(bm['complete']['tags'])==7 and bm['complete']['tags'][-1]==await Fm('bu_look',{'n':'Prism Suit'}) and bm['starter']['tags']==[await Fm('bu_gems',{'n':'500'})],[c['tags'] for c in bl])
        check('preview: no Buy button on any bundle',all(c['btn'] is None for c in bl) and await ev("()=>document.querySelectorAll('#tuBun button').length")==0)
        check('the built-in bundle catalog matches docs/SHOP.md (and server/catalog.json when it has bundles)',await ev("()=>JSON.stringify(__DH.SHOP_BV.map(b=>[b.id,b.amount]))")==json.dumps([[k,round(ROWS[k][1]*100)] for k in ['starter','fighter','explorer','complete']],separators=(',',':')) and await ev("()=>__DH.SHOP_BV.map(b=>b.gems+':'+b.skins.join('+')+':'+b.once).join()")=='500::true,0:aurora+circuit+bastion:false,0:quartz+comet+aegis:false,0:aurora+quartz+bastion+comet+circuit+aegis+prism:false')
        cat=json.load(open(pathlib.Path(__file__).resolve().parent.parent/'server'/'catalog.json'))
        if cat.get('bundles'):
            cb={b['id']:b for b in cat['bundles']}
            check('server/catalog.json bundles match the built-in fallback',all(cb[k]['prices']['USD']==round(ROWS[k][1]*100) and cb[k]['prices']['IDR']==ROWS[k][2]*100 for k in ROWS) and await ev("(c)=>__DH.SHOP_BV.every(b=>c[b.id]&&c[b.id].gems===b.gems&&!!c[b.id].once===b.once&&b.skins.filter(x=>x!=='prism').join()===c[b.id].skins.filter(x=>x!=='prism').join())",cb),cb)
        await ev("()=>__DH.closeTopup()")
        # demo preview: bundles too, bridge never called
        await fresh({'shards':0},{},url=URL+'&demo')
        await ev("()=>__DH.openGemShop()");await frames(2)
        check('demo preview: the 4 bundle cards, no Buy, bridge never called',len(await ev(BUN))==4 and await ev("()=>document.querySelectorAll('#tuBun button').length")==0 and await ev("()=>__shopCalls.length")==0)
        await ev("()=>__DH.closeTopup()")
        # real Top up (USD): Buy on each bundle, ownership marks, "Suits you own come back as gems"
        await fresh({'shards':0},{'gems':0,'owned':['aurora']});await lab()
        await ev("()=>__DH.openTopup()");await bun_ready()
        bl=await ev(BUN);bm=bmap(bl);TB=await T('tu_buy')
        check('Top up: bundles from the store, each with an enabled Buy (data-tu u:id)',[c['id'] for c in bl]==['complete','starter','fighter','explorer'] and all(c['btn'] and not c['btn']['d'] and c['btn']['t']==TB and c['btn']['k']=='u:'+c['id'] for c in bl),bl)
        check('Top up: the store prices and the same "Save N%"',all(norm(bm[k]['p'])=='$%.2f'%ROWS[k][1] and bm[k]['save']==SV[k] for k in ROWS),bl)
        check('Top up: an owned suit is marked on Complete and Fighter, not elsewhere',[f['o'] for f in bm['fighter']['figs']]==[True,False,False] and sum(f['o'] for f in bm['complete']['figs'])==1 and not any(f['o'] for f in bm['explorer']['figs']),bl)
        check('Top up: "Suits you own come back as gems" with the amount on Complete and Fighter only',bm['fighter']['back']==await Fm('bu_back',{'n':'500'}) and bm['complete']['back']==bm['fighter']['back'] and not bm['explorer']['back'] and not bm['starter']['back'] and 'come back as gems' in bm['fighter']['back'],bl)
        check('Top up: Starter says "Once per account"',bm['starter']['once']=='Once per account')
        # buying a bundle goes through tuBuy/shopCall with the bundle id; busy disables every Buy
        await ev("()=>{__shopCfg.hold=['buy']}")
        await pg.click('[data-tu="u:fighter"]');await until("()=>__held('buy')===1")
        r=await ev("()=>({d:[...document.querySelectorAll('.bubuy,.tubuy')].every(b=>b.disabled),st:document.getElementById('tuStat').textContent})")
        check('buying a bundle: every Buy is off and the waiting line shows',r['d'] and r['st']==await T('tu_wait'),r)
        await ev("()=>{__shopCfg.hold=[];__release('buy')}");await until(msg_done)
        r=await ev("()=>({c:__shopCalls.filter(c=>c[0]==='buy'),g:__DH.SHOP.gems,o:__DH.SHOP.owned.slice().sort(),m:document.getElementById('tuMsg').textContent,cls:document.getElementById('tuMsg').className})")
        check('Fighter bought: buy("fighter"), its suits added, the owned Aurora came back as 500 gems',r['c']==[['buy','fighter']] and r['g']==500 and r['o']==sorted(['aurora','bastion','circuit']),r)
        check('Fighter bought: the thank-you line names the bundle and the new balance',r['m']==await Fm('bu_ok',{'b':'Fighter Bundle','n':'500'}) and 'ok' in r['cls'],r)
        bm=bmap(await ev(BUN))
        check('Fighter owned: "Owned", Buy disabled, no Save tag; a forced click buys nothing',bm['fighter']['own'] and bm['fighter']['btn']['d'] and bm['fighter']['btn']['t']==await T('bu_owned') and not bm['fighter']['save'],bm['fighter'])
        nb=await ncalls('buy');await pg.click('[data-tu="u:fighter"]',force=True);await ev("()=>__DH.tuBuy('fighter')");await frames(3)
        check('Fighter owned: tuBuy("fighter") does nothing',await ncalls('buy')==nb)
        check('after Fighter: Complete says 3 suits come back as 1,500 gems',bm['complete']['back']==await Fm('bu_back',{'n':'1,500'}) and not bm['complete']['btn']['d'],bm['complete'])
        # Starter: once per account
        await pg.click('[data-tu="u:starter"]');await until(msg_done)
        bm=bmap(await ev(BUN))
        check('Starter bought: +500 gems, "Claimed", Buy disabled, "Once per account" hidden',await ev("()=>__DH.SHOP.gems")==1000 and bm['starter']['btn']['d'] and bm['starter']['btn']['t']==await T('bu_used') and not bm['starter']['once'] and not bm['starter']['save'],bm['starter'])
        nb=await ncalls('buy');await ev("()=>__DH.tuBuy('starter')");await frames(3)
        check('Starter used: tuBuy("starter") does nothing',await ncalls('buy')==nb)
        # the server's errors: once (store not refreshed yet) and owned
        await fresh({'shards':0},{'gems':0,'owned':[]});await ev("()=>__DH.openTopup()");await bun_ready()
        await ev("()=>{__shopCfg.bought=['starter'];__shopCfg.owned=['quartz','comet','aegis']}")
        await pg.click('[data-tu="u:starter"]');await until(msg_done)
        r=await ev("()=>[document.getElementById('tuMsg').textContent,document.getElementById('tuMsg').className]");bm=bmap(await ev(BUN))
        check('error "once": the message says the Starter Pack was already claimed, the card turns to "Claimed"',r[0]==await T('se_once') and 'err' in r[1] and bm['starter']['btn']['d'] and bm['starter']['btn']['t']==await T('bu_used'),[r,bm['starter']])
        await pg.click('[data-tu="u:explorer"]');await until("()=>!__DH.SHOP.busy&&document.getElementById('tuMsg').textContent===__DH.T('se_owned')")
        check('error "owned": the message says every suit in the bundle is owned',await ev("()=>document.getElementById('tuMsg').textContent")==await T('se_owned')=='You already own every suit in this bundle.')
        check('error "owned": the wallet is fetched again at once, so the card turns to "Owned" (Buy off)',await until("()=>{const b=document.querySelector('#tuBun [data-tu=\"u:explorer\"]');return !!b&&b.disabled&&b.textContent===__DH.T('bu_owned')}") and await ev("()=>['quartz','comet','aegis'].every(x=>__DH.SHOP.owned.includes(x))"),await ev(BUN))
        check('the bundle errors are known shop errors',await ev("()=>['once','owned'].every(e=>__DH.T('se_'+e)!=='se_'+e)"))
        await ev("()=>__DH.closeTopup()")
        # store from the server already says the Starter was used
        await fresh({'shards':0},{'gems':0,'bought':['starter']});await ev("()=>__DH.openTopup()");await bun_ready()
        bm=bmap(await ev(BUN))
        check('store says Starter bought: "Claimed", no "Once per account"',bm['starter']['btn']['d'] and bm['starter']['btn']['t']==await T('bu_used') and not bm['starter']['once'],bm['starter'])
        await ev("()=>__DH.closeTopup()")
        # IDR: prices in rupiah, Save against the cheapest gem packs in rupiah
        await fresh({'shards':0},{'gems':0,'currency':'IDR'},lang='id');await ev("()=>__DH.openTopup()");await bun_ready()
        bm=bmap(await ev(BUN))
        SEPI={'starter':44999,'fighter':44999+79999,'explorer':44999+79999,'complete':3*79999}
        ide={k:int((1-ROWS[k][2]/SEPI[k])*100+1e-9) for k in ROWS}
        SVI={k:await Fm('bu_save',{'n':ide[k]}) for k in ROWS}
        check('IDR: bundle prices in whole rupiah',[norm(bm[k]['p']) for k in ['starter','fighter','explorer','complete']]==['Rp 27.999','Rp 112.999','Rp 112.999','Rp 206.999'],[bm[k]['p'] for k in bm])
        check('IDR: "Save N%" against the cheapest gem packs in rupiah (Starter 37%, Fighter 9%, Complete 13%)',all(bm[k]['save']==SVI[k] for k in ROWS) and ide['starter']==37 and ide['fighter']==9 and ide['complete']==13,[ide,[bm[k]['save'] for k in bm]])
        await ev("()=>__DH.closeTopup()")
        # canBuy false: bundles cannot be bought either
        await fresh({'shards':0},{'gems':0,'canBuy':False});await ev("()=>__DH.openTopup()");await bun_ready()
        check('canBuy false: every bundle Buy disabled',all(c['btn']['d'] for c in await ev(BUN)))
        await ev("()=>__DH.closeTopup()")
        # a store whose Complete omits Prism shows only what the server grants (nothing is promised that the server would not give);
        # a store without bundles hides the section
        await fresh({'shards':0},{'gems':0,'noprism':True});await ev("()=>__DH.openTopup()");await bun_ready()
        bm=bmap(await ev(BUN))
        check('a Complete without Prism from the server shows its 6 suits only, no Prism tag',len(bm['complete']['figs'])==6 and not any(f['x'] for f in bm['complete']['figs']) and len(bm['complete']['tags'])==6,bm['complete'])
        await ev("()=>{__DH.closeTopup();__shopCfg.owned=['aurora','quartz','bastion','comet','circuit','aegis'];__DH.SHOP.owned=__shopCfg.owned.slice();__DH.renderLab()}")
        check('no bundle sells Prism: the Lab hides TOP UP when every Gem Suit is owned',not await vis('#tuBtn'))
        await ev("()=>__DH.closeTopup()")
        await fresh({'shards':0},{'gems':0,'nobundles':True});await ev("()=>__DH.openTopup()");await topup_ready()
        check('a store without bundles: no bundle section, packs still work',not await vis('#tuBunS') and await ev("()=>document.querySelectorAll('#tuBun .bucard').length")==0 and await ev("()=>document.querySelectorAll('#tuGrid .tubuy:not([disabled])').length")==2)
        await ev("()=>__DH.closeTopup()")
        # every Gem Suit owned, Prism not: TOP UP stays, packs off, only Complete can be bought
        await fresh({'shards':0},{'gems':0,'owned':ALL});await lab()
        check('6 suits owned, Prism not: TOP UP still shown',await vis('#tuBtn'))
        await pg.click('#tuBtn');await bun_ready()
        bm=bmap(await ev(BUN));r=await ev("()=>({t:document.getElementById('tuStat').textContent,p:[...document.querySelectorAll('.tubuy')].map(b=>b.disabled)})")
        check('6 suits owned: the line says only Prism is left, packs and Starter off, Fighter/Explorer Owned, Complete can be bought',r['t']==await T('tu_nonep') and r['p']==[True]*2 and bm['starter']['btn']['d'] and bm['fighter']['own'] and bm['explorer']['own'] and not bm['complete']['btn']['d'] and bm['complete']['back']==await Fm('bu_back',{'n':'3,000'}),[r,bm['complete']])
        await pg.click('[data-tu="u:complete"]');await until(msg_done)
        r=await ev("()=>({o:__DH.SHOP.owned.includes('prism'),g:__DH.SHOP.gems,tb:document.getElementById('tuBtn').classList.contains('hidden'),st:document.getElementById('tuStat').textContent})")
        check('Complete bought: Prism owned, the 6 owned suits came back as 3,000 gems, nothing more to buy',r['o'] and r['g']==3000 and r['tb'] and r['st']==await T('tu_none'),r)
        await ev("()=>__DH.closeTopup()")
        # every suit and Prism owned: every bundle Owned or off
        await fresh({'shards':0},{'gems':0,'owned':ALL+['prism']});await ev("()=>__DH.openTopup()");await bun_ready()
        bl=await ev(BUN)
        OWN=await T('bu_owned')
        check('everything owned: every bundle Buy disabled (suit bundles say Owned)',all(c['btn']['d'] for c in bl) and all(c['own'] and c['btn']['t']==OWN for c in bl if c['id']!='starter'),bl)
        await ev("()=>__DH.closeTopup()")
        # Lab, shop on: the Prism card opens Top up at the Complete Bundle; owned Prism can be worn, with no bonus
        await fresh({'shards':0,'sel':{'mode':'cozy'}},{'gems':2000});await lab()
        r=await ev("()=>{const b=document.querySelector('#gridGem [data-lab=\"g:prism\"]'),c=b.closest('.card');return {t:b.textContent,d:b.disabled,cost:c.querySelector('.cost').textContent,tags:[...c.querySelectorAll('.tags span:not(.sw)')].map(x=>x.textContent)}}")
        check('Lab, shop on: Prism says "Complete Bundle only" with a "See bundle" button, no gem price',not r['d'] and r['t']==await T('gs_cbb') and r['cost']=='' and r['tags']==[await T('gs_look'),await T('gs_cb')],r)
        await pg.click('[data-lab="g:prism"]');await bun_ready()
        r=await ev("()=>{const c=document.querySelector('#tuBun [data-b=\"complete\"]'),R=c.getBoundingClientRect(),S=document.querySelector('#topup .sheet').getBoundingClientRect();return {mode:__DH.mode,at:c.classList.contains('buat'),vis:R.top>=S.top-1&&R.top<S.bottom,ask:__shopCalls.filter(x=>x[0]==='unlock').length}}")
        check('Lab: the Prism button opens Top up with the Complete Bundle highlighted and in view (no unlock call)',r['mode']=='topup' and r['at'] and r['vis'] and r['ask']==0,r)
        await ev("()=>__DH.closeTopup()")
        await fresh({'shards':0,'sel':{'mode':'cozy'}},{'gems':0,'owned':['prism']});await lab()
        await pg.click('[data-lab="g:prism"]');await frames(3)
        r=await ev("()=>{const D=__DH;D.start();D.setModeRaw('play');const o={sel:D.META.sel.skin,worn:(D.wornSkin()||{}).id,look:D.CHAR.idle===D.SKINSETS.prism.idle,fx:['dmg','mine','hp','spd','tdmg','core'].map(k=>D.skinFx(k)),hp:D.P.maxHp,core:D.core.maxHp,skb:D.S.skb};D.setModeRaw('menu');return o}")
        check('owned Prism: Wear puts it on, the character wears it, and it gives no bonus',r['sel']=='prism' and r['worn']=='prism' and r['look'] and r['fx']==[1]*6 and r['hp']==100 and r['core']==500 and r['skb']=={'hp':0,'core':0},r)
        await lab()
        check('owned Prism: the Lab shows it Selected, no "Complete Bundle only"',await ev("()=>{const b=document.querySelector('#gridGem [data-lab=\"g:prism\"]');return b.disabled&&b.textContent===__DH.T('l_sel')&&!b.closest('.card').querySelector('.gcb')}"))
        await ev("()=>__shopUpd({enabled:true,owned:[],gems:0})")
        check('Prism refunded (onUpdate): no longer worn',await ev("()=>__DH.wornSkin()")is None)
        # gamepad: the Prism card focuses the Complete Bundle's Buy; D-pad reaches bundle Buy buttons from the packs
        await fresh({'shards':0},{'gems':0});await ev(MOCKPAD)
        await press(DOWN,"()=>__DH.INDEV==='pad'");await lab()
        await ev("()=>__DH.gemSkin('prism')")
        check('gamepad: Prism -> Top up with the Complete Bundle Buy focused',await bun_ready() and await until("()=>(document.activeElement.dataset.tu||'')==='u:complete'"),await act())
        await ev("()=>document.querySelector('[data-tu=\"b:g500\"]').focus()");await frames(3)
        for i in range(6):
            if (await act()).startswith('u:'): break
            await press(UP)
        f=await act()
        check('gamepad: D-pad UP from the packs reaches a bundle Buy (focus key data-tu)',f.startswith('u:') and f[2:] in ROWS,f)
        nb=await ncalls('buy')
        await press(A,"(n)=>__shopCalls.filter(c=>c[0]==='buy').length>n&&!__DH.SHOP.busy",nb)
        check('gamepad: A buys the focused bundle',(await calls('buy'))[-1:]==[['buy',f[2:]]],await calls('buy'))
        await press(B,"()=>__DH.mode==='lab'")
        await ev("()=>{navigator.getGamepads=()=>[];__DH.setDev('kb')}");await frames(3)
        # the shimmer on MOST POPULAR, off with reduced motion
        await ev("()=>__DH.openTopup()");await bun_ready()
        an=await ev("()=>getComputedStyle(document.querySelector('.buhero'),'::after').animationName")
        await pg.emulate_media(reduced_motion='reduce');await frames(2)
        rm=await ev("()=>getComputedStyle(document.querySelector('.buhero'),'::after').display")
        await pg.emulate_media(reduced_motion='no-preference')
        check('Most popular card has a shimmer, hidden with prefers-reduced-motion',an=='buShine' and rm=='none',[an,rm])
        await ev("()=>__DH.closeTopup()")
        # layout: real Top up and preview at 1600x900 and 1280x720 in English, Spanish and Chinese
        LAY="""()=>{const sh=document.querySelector('#topup .sheet'),R=sh.getBoundingClientRect(),bad=[];
          for(const c of document.querySelectorAll('#tuBun .bucard')){const C=c.getBoundingClientRect();if(C.left<R.left-1||C.right>R.right+1)bad.push(c.dataset.b+' out of the sheet');
            for(const e of c.querySelectorAll('.bun,.busave,.bud,.butags span,.buonce,.buback,.bup,.busep,.bubuy,.burib,.bufigs')){const r=e.getBoundingClientRect();if(r.left<C.left-1||r.right>C.right+1)bad.push(c.dataset.b+' '+e.className+' out');if(e.scrollWidth>e.clientWidth+1&&!e.classList.contains('bufigs'))bad.push(c.dataset.b+' '+e.className+' overflow')}
            for(const f of c.querySelectorAll('.bufg')){const r=f.getBoundingClientRect(),P=f.parentNode.getBoundingClientRect();if(r.left<P.left-1||r.right>P.right+1)bad.push(c.dataset.b+' sprite clipped')}}
          if(sh.scrollWidth>sh.clientWidth+1)bad.push('sheet scrolls sideways');return bad}"""
        for vw,vh in [(1600,900),(1280,720)]:
            await pg.set_viewport_size({'width':vw,'height':vh})
            for lang in ['en','es','zh']:
                for cfg,kind in [({'gems':0,'owned':['aurora']},'Top up'),({'bridge':False},'preview')]:
                    await fresh({'shards':0},cfg,lang=lang)
                    await ev("()=>__DH.openGemShop()")
                    ok=await bun_ready() if kind=='Top up' else await until("()=>document.querySelectorAll('#tuBun .bucard').length===4")
                    await pg.wait_for_timeout(700)
                    o=await ev(LAY)
                    check(f'{lang} {vw}x{vh} {kind}: bundle cards fit',ok and o==[],o)
                    await ev("()=>__DH.closeTopup()")
        await pg.set_viewport_size({'width':1280,'height':800})

        # ---- 12. phone layout 844x390 (touch) in Chinese and Spanish
        for lang in ['zh','es']:
            c2=await b.new_context(viewport={'width':844,'height':390},has_touch=True,is_mobile=True,device_scale_factor=2);await c2.add_init_script(FAKE)
            q=await c2.new_page();q.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)));q.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
            await q.goto(URL);await until("()=>!!window.__DH",page=q)
            await fresh({'shards':0},{'gems':1000,'owned':['aurora']},lang=lang,page=q)
            await q.tap('body',position={'x':5,'y':5});await lab(q);await q.wait_for_timeout(900)
            o=await q.evaluate("""()=>{const sh=document.querySelector('#lab .sheet'),R=sh.getBoundingClientRect(),bad=[];
              for(const e of [...document.querySelectorAll('#lab .labr>*:not(.hidden)'),...document.querySelectorAll('#gridGem .card,#gridGem .buy,#gridGem .ct')]){const r=e.getBoundingClientRect();if(r.left<R.left-1||r.right>R.right+1)bad.push((e.id||e.className)+' out');if(e.scrollWidth>e.clientWidth+1&&!e.classList.contains('ct'))bad.push((e.id||e.className)+' overflow '+e.scrollWidth+'>'+e.clientWidth)}
              if(sh.scrollWidth>sh.clientWidth+1)bad.push('sheet scrolls sideways');return bad}""")
            check(f'{lang} 844x390: Lab header and Gem Suit cards fit',o==[],o)
            await q.tap('#tuBtn');await until("()=>document.querySelectorAll('.tucard').length===2&&!__DH.SHOP.busy",page=q);await q.wait_for_timeout(900)
            o=await q.evaluate("""()=>{const sh=document.querySelector('#topup .sheet'),R=sh.getBoundingClientRect(),bad=[];
              for(const e of [...document.querySelectorAll('.tucard,.tubuy,.tup,.tubest,.tunote,#topup .labr>*,.bucard:not(.buhero),.bubuy,.bup,.busep,.busave,.burib,.bun,.buonce,.butags span')]){const r=e.getBoundingClientRect();if(r.left<R.left-1||r.right>R.right+1)bad.push(e.className+' out');if(e.scrollWidth>e.clientWidth+1)bad.push(e.className+' overflow '+e.scrollWidth+'>'+e.clientWidth)}
              if(sh.scrollWidth>sh.clientWidth+1)bad.push('sheet scrolls sideways');if(R.right>innerWidth||R.left<0)bad.push('sheet wider than the screen');return bad}""")
            check(f'{lang} 844x390: Top up screen fits',o==[],o)
            # the waiting line and the Cancel button fit too
            await q.evaluate("()=>{__shopCfg.hold=['buy']}");await q.tap('[data-tu="b:g500"]');await until("()=>__held('buy')===1",page=q)
            o=await q.evaluate("""()=>{const sh=document.querySelector('#topup .sheet'),R=sh.getBoundingClientRect(),bad=[];for(const e of [document.getElementById('tuStat'),document.getElementById('tuCancel')]){const r=e.getBoundingClientRect();if(e.offsetParent===null)bad.push(e.id+' hidden');if(r.left<R.left-1||r.right>R.right+1)bad.push(e.id+' out');if(e.scrollWidth>e.clientWidth+1)bad.push(e.id+' overflow')}return bad}""")
            check(f'{lang} 844x390: the waiting line and Cancel fit',o==[],o)
            await q.evaluate("()=>{__shopCfg.hold=[];__release('buy')}")
            check(f'{lang} 844x390: tapping Buy works',await until("()=>__DH.SHOP.gems===1500&&!__DH.SHOP.busy",page=q))
            await q.tap('#tuClose');await until("()=>__DH.mode==='lab'",page=q)
            check(f'{lang} 844x390: Close returns to the Lab',await q.evaluate("()=>__DH.mode")=='lab')
            # the menu and the Gem Shop preview (web, no bridge) fit and work with taps
            await fresh({'shards':0},{'bridge':False},lang=lang,page=q)
            o=await q.evaluate("()=>{const r=document.getElementById('gemBtn').getBoundingClientRect();return r.left>=0&&r.right<=innerWidth&&r.bottom<=innerHeight&&document.getElementById('gemBtn').scrollWidth<=document.getElementById('gemBtn').clientWidth+1}")
            check(f'{lang} 844x390: Gem Shop button on the menu fits',o)
            await q.tap('#gemBtn');await until("()=>__DH.mode==='topup'&&__DH.tuPrev",page=q);await q.wait_for_timeout(900)
            o=await q.evaluate("""()=>{const sh=document.querySelector('#topup .sheet'),R=sh.getBoundingClientRect(),bad=[];
              for(const e of [...document.querySelectorAll('.bucard:not(.buhero),.bup,.busep,.busave,.burib,.bun,.buonce,.butags span,.tucard,.tup,.tubest,#tuSk .card,#tuSk .gfx,#tuPv,#tuPvN,#tuSteam,#topup .labr>*:not(.hidden)')]){const r=e.getBoundingClientRect();if(r.left<R.left-1||r.right>R.right+1)bad.push((e.id||e.className)+' out');if(e.scrollWidth>e.clientWidth+1)bad.push((e.id||e.className)+' overflow '+e.scrollWidth+'>'+e.clientWidth)}
              if(sh.scrollWidth>sh.clientWidth+1)bad.push('sheet scrolls sideways');if(R.right>innerWidth||R.left<0)bad.push('sheet wider than the screen');
              if(sh.scrollHeight>sh.clientHeight+2&&!/auto|scroll/.test(getComputedStyle(sh).overflowY))bad.push('sheet cannot scroll');return bad}""")
            check(f'{lang} 844x390: Gem Shop preview fits',o==[],o)
            await q.tap('#tuClose');await until("()=>__DH.mode==='menu'",page=q)
            check(f'{lang} 844x390: tapping Close returns to the menu',await q.evaluate("()=>__DH.mode")=='menu')
            await c2.close()
        await b.close()
    errs=[e for e in errs if 'favicon' not in e]
    if errs: print('console errors:',errs[:8])
    if fails or errs:
        print('FAILED:',fails);sys.exit(1)
    print('NO ERRORS')
asyncio.run(main())
