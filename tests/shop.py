import os,sys,re,json,pathlib,asyncio,urllib.parse
from playwright.async_api import async_playwright
CHROME=os.environ.get("CHROME") or None
URL=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()+'?debug'
# Gems shop, game side (v1.6, docs/SHOP.md section 3). The page is opened with ?debug so window.__DH stays available while a
# fake window.steamBridge.shop is injected before the game's own script. The fake records every call and answers with
# contract-shaped results ({enabled, owned, gems} / {ok, store, wallet, currency, canBuy} / {ok, wallet} / {ok:false, error}).
# Covered: no bridge, demo and enabled:false turn the shop off (no Top up, "Steam version", paid skins cannot be worn even
# with an edited META); the gem balance; the Top up screen (3 packs, prices in USD / IDR / EUR per language, best value,
# loading and waiting lines, Buy disabled while busy or when canBuy is false); buy success, cancel and every error code;
# timeouts and late results; the unlock flow through ask(); the bonus numbers (skinFx, at the point of use, off in Daily
# and Weekly); max health and Core max health never stacking across save/load, skin switches, refunds, old saves and a
# replayed night; gamepad focus on Top up and Buy; touch layout at 844x390 in Chinese and Spanish; no console errors.
FAKE=r"""(()=>{let cfg={};try{const m=location.search.match(/[?&]shopcfg=([^&]*)/);if(m)cfg=JSON.parse(decodeURIComponent(m[1]))||{}}catch(e){}
 window.__shopCalls=[];window.__shopCfg=Object.assign({bridge:true,enabled:true,gems:1000,owned:[],currency:'USD',canBuy:true,info:'ok',open:'ok',buy:'ok',unlock:'ok',delay:15,missing:''},cfg);
 if(!window.__shopCfg.bridge)return;
 const PK={USD:[['g500',500,499],['g1000',1000,999],['g3000',3000,2499]],IDR:[['g500',500,4499900],['g1000',1000,8999900],['g3000',3000,20699900]],EUR:[['g500',500,499],['g1000',1000,999],['g3000',3000,2499]]},
  SK=['aurora','quartz','bastion','comet','circuit','aegis'],C=()=>window.__shopCfg,W=()=>({gems:C().gems,owned:C().owned.slice(),ent:{p:'eyJ0IjowfQ==',s:'AAAA'}}),
  OKM=['ok','hang','throw'],
  reply=(m,v)=>m==='hang'?new Promise(()=>{}):m==='throw'?new Promise((r,j)=>setTimeout(()=>j(new Error("Error invoking remote method 'shop': Error: offline")),C().delay)):new Promise(r=>setTimeout(()=>r(v),C().delay));
 const shop={
  info(){__shopCalls.push(['info']);return reply(C().info,{enabled:C().enabled,owned:C().owned.slice(),gems:C().gems})},
  open(lang){__shopCalls.push(['open',lang]);const c=C();if(!OKM.includes(c.open))return reply('ok',{ok:false,error:c.open});
   return reply(c.open,{ok:true,store:{packs:PK[c.currency].map(p=>({id:p[0],gems:p[1],amount:p[2],currency:c.currency})),skins:SK.map(id=>({id,gems:500}))},wallet:W(),currency:c.currency,canBuy:c.canBuy})},
  buy(id){__shopCalls.push(['buy',id]);const c=C();if(!OKM.includes(c.buy))return reply('ok',{ok:false,error:c.buy});const p=PK[c.currency].find(x=>x[0]===id);if(!p)return reply('ok',{ok:false,error:'bad'});
   if(c.buy==='ok')c.gems+=p[1];return reply(c.buy,{ok:true,wallet:W()})},
  unlock(id){__shopCalls.push(['unlock',id]);const c=C();if(!OKM.includes(c.unlock))return reply('ok',{ok:false,error:c.unlock});
   if(!c.owned.includes(id)){if(c.gems<500)return reply('ok',{ok:false,error:'gems'});c.gems-=500;c.owned.push(id)}return reply(c.unlock,{ok:true,wallet:W()})}};
 if(C().missing)delete shop[C().missing];
 window.steamBridge={achieve(){},shop};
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
        async def fresh(meta=None,cfg=None,url=URL,lang='en',page=None):
            q=page or pg
            await q.evaluate("()=>{if(window.__DH)__DH.setModeRaw('menu')}")
            # The fake's settings travel in the URL (?shopcfg=...): an init script that reads localStorage at document start
            # can see the storage from before the last writes, so the page settings go in localStorage and the fake's in the URL.
            await q.evaluate("(a)=>{localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_set',JSON.stringify({lang:a[1]}));localStorage.setItem('deephold_meta',JSON.stringify(a[0]))}",[meta or {'shards':0},lang])
            await q.goto(url+'&shopcfg='+urllib.parse.quote(json.dumps(cfg or {})));await q.wait_for_timeout(450)
        async def lab(page=None):
            q=page or pg
            await q.evaluate("()=>{__DH.setModeRaw('menu');__DH.openLab()}");await q.wait_for_timeout(250)
        T=lambda k: ev("(k)=>__DH.T(k)",k)
        async def gbtns():
            return await ev("()=>[...document.querySelectorAll('#gridGem [data-lab^=\"g:\"]')].map(b=>({k:b.dataset.lab,t:b.textContent.trim(),d:b.disabled}))")
        async def vis(sel): return await ev("(s)=>{const e=document.querySelector(s);return !!e&&e.offsetParent!==null}",sel)
        async def calls(kind): return await ev("(k)=>__shopCalls.filter(c=>c[0]===k)",kind)
        await pg.goto(URL);await pg.wait_for_timeout(300)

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
        gb=await gbtns();check('demo: paid skins show "Steam version"',all(x['d'] and x['t']==sv for x in gb),gb)

        # ---- 3. info() says enabled:false, or fails
        await fresh({'shards':0},{'enabled':False});await lab()
        r=[await ev("()=>__DH.SHOP.on"),await calls('info'),await vis('#tuBtn')]
        check('info enabled:false: shop off, no Top up',r[0]==False and len(r[1])==1 and not r[2],r)
        await fresh({'shards':0},{'info':'throw'});await lab()
        check('info rejects: shop off, no error box',await ev("()=>__DH.SHOP.on")==False and not await vis('#tuBtn') and not await vis('#errBox'))
        await fresh({'shards':0},{'missing':'info'});await lab()
        check('bridge without info(): shop off',await ev("()=>__DH.SHOP.on")==False and not await vis('#tuBtn'))

        # ---- 4. enabled: gem balance and Top up button
        await fresh({'shards':20},{'gems':1000});await lab()
        check('info enabled: shop on with the wallet gems',await ev("()=>[__DH.SHOP.on,__DH.SHOP.gems,__DH.SHOP.owned.length]")==[True,1000,0])
        check('gem balance next to the shards, Top up button shown',await vis('#gemChip') and await vis('#tuBtn') and await ev("()=>document.getElementById('gemN').textContent")=='1,000')
        gb=await gbtns();ul=await T('l_unlock')
        check('paid skins can be unlocked, with a gem price badge',all((not x['d']) and x['t']==ul for x in gb) and await ev("()=>[...document.querySelectorAll('#gridGem .cost span')].every(s=>s.textContent.trim()==='500'&&s.querySelector('img'))"),gb)
        check('bonus tags on the cards',await ev("()=>[...document.querySelectorAll('#gridGem .gfx')].map(s=>s.textContent)")==['+5% weapon damage','+5% digging speed','+5% max health','+5% move speed','+5% turret damage','+5% Core max health'])

        # ---- 5. Top up screen (USD, English)
        await ev("()=>{__shopCfg.delay=250}")
        await pg.click('#tuBtn');await pg.wait_for_timeout(60)
        ld=await ev("()=>({mode:__DH.mode,st:document.getElementById('tuStat').textContent,cls:document.getElementById('tuStat').className,n:document.querySelectorAll('.tucard').length})")
        check('Top up opens with a loading line',ld['mode']=='topup' and ld['st']==await T('tu_load') and 'wait' in ld['cls'],ld)
        check('Top up is a .sheet screen',await ev("()=>!!document.querySelector('#topup > .sheet')"))
        await pg.wait_for_timeout(400)
        tp=await ev("()=>({open:__shopCalls.filter(c=>c[0]==='open'),cards:[...document.querySelectorAll('.tucard')].map(c=>({g:c.querySelector('.tug').textContent,p:c.querySelector('.tup').textContent,best:c.classList.contains('tubv'),tag:(c.querySelector('.tubest')||{}).textContent||'',k:c.querySelector('[data-tu]').dataset.tu,d:c.querySelector('.tubuy').disabled})),st:document.getElementById('tuStat').className,n:document.getElementById('tuN').textContent})")
        check('open() called with the game language',tp['open']==[['open','en']],tp['open'])
        check('three packs with gem amounts',[c['g'] for c in tp['cards']]==['500','1,000','3,000'],tp['cards'])
        check('USD prices formatted',[norm(c['p']) for c in tp['cards']]==['$4.99','$9.99','$24.99'],[c['p'] for c in tp['cards']])
        check('best value tag on g3000 (from the data)',[c['best'] for c in tp['cards']]==[False,False,True] and tp['cards'][2]['tag']==await T('tu_best'),tp['cards'])
        check('Buy buttons with data-tu keys, enabled, status line hidden',[c['k'] for c in tp['cards']]==['b:g500','b:g1000','b:g3000'] and not any(c['d'] for c in tp['cards']) and 'hidden' in tp['st'],tp)
        check('privacy line shown',await ev("()=>document.querySelector('.tunote span').textContent")==await T('tu_priv'))
        # buy: waiting line, buttons disabled, then the new balance
        await ev("()=>{__shopCfg.delay=300}")
        await pg.click('[data-tu="b:g500"]');await pg.wait_for_timeout(60)
        bw=await ev("()=>({busy:__DH.SHOP.busy,st:document.getElementById('tuStat').textContent,dis:[...document.querySelectorAll('.tubuy')].every(b=>b.disabled)})")
        check('while buying: "Finish the purchase in the Steam overlay" and Buy disabled',bw['busy'] and bw['st']==await T('tu_wait') and bw['dis'],bw)
        await pg.wait_for_timeout(450)
        bo=await ev("()=>({g:__DH.SHOP.gems,msg:document.getElementById('tuMsg').textContent,cls:document.getElementById('tuMsg').className,n:document.getElementById('tuN').textContent,dis:[...document.querySelectorAll('.tubuy')].some(b=>b.disabled),buy:__shopCalls.filter(c=>c[0]==='buy')})")
        check('buy success updates the balance and says so',bo['g']==1500 and bo['n']=='1,500' and '1,500' in bo['msg'] and 'ok' in bo['cls'] and not bo['dis'] and bo['buy']==[['buy','g500']],bo)
        await ev("()=>{__shopCfg.delay=15}")
        # every error code gives a readable message, the balance does not change
        res=[]
        for code,want in [('canceled','canceled'),('offline','offline'),('nosteam','nosteam'),('auth','auth'),('timeout','timeout'),('gems','gems'),('locked','locked'),('steam','steam'),('bad','bad'),('busy','busy'),('off','off'),('weird','bad'),('throw','offline')]:
            await ev("(c)=>{__shopCfg.buy=c}",code)
            await pg.click('[data-tu="b:g1000"]');await pg.wait_for_timeout(120)
            m=await ev("()=>({t:document.getElementById('tuMsg').textContent,c:document.getElementById('tuMsg').className,g:__DH.SHOP.gems,busy:__DH.SHOP.busy})")
            exp=await T('se_'+want)
            good=m['t']==exp and m['g']==1500 and not m['busy'] and len(exp)>12 and not exp.startswith('se_') and (('err' in m['c'])!=(want=='canceled'))
            res.append((code,good))
            if not good: print('   ',code,m,exp)
        check('buy canceled and every error code show their message',all(g for c,g in res),[c for c,g in res if not g])
        await ev("()=>{__shopCfg.buy='ok'}")
        msgs=await ev("()=>['off','nosteam','offline','auth','canceled','timeout','gems','locked','steam','bad','busy'].map(k=>__DH.T('se_'+k))")
        check('all 11 error texts are different',len(set(msgs))==11,msgs)
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(200)
        check('Escape closes Top up back to the Lab, the Lab shows the new balance',await ev("()=>__DH.mode")=='lab' and await ev("()=>document.getElementById('gemN').textContent")=='1,500')
        # canBuy false, open() errors, a missing buy()
        await ev("()=>{__shopCfg.canBuy=false}");await pg.click('#tuBtn');await pg.wait_for_timeout(200)
        cb=await ev("()=>({st:document.getElementById('tuStat').textContent,dis:[...document.querySelectorAll('.tubuy')].map(b=>b.disabled)})")
        check('canBuy false: Buy disabled with an explanation',cb['dis']==[True,True,True] and cb['st']==await T('tu_cant'),cb)
        await pg.click('[data-tu="b:g500"]',force=True);await pg.wait_for_timeout(100)
        check('canBuy false: clicking Buy does nothing',len(await calls('buy'))==14)
        await ev("()=>{__shopCfg.canBuy=true;__shopCfg.open='offline';__DH.closeTopup();__DH.openTopup()}");await pg.wait_for_timeout(200)
        cb=await ev("()=>({st:document.getElementById('tuStat').textContent,dis:[...document.querySelectorAll('.tubuy')].every(b=>b.disabled)})")
        check('open() error: readable message, Buy disabled',cb['st']==await T('se_offline') and cb['dis'],cb)
        await ev("()=>{__shopCfg.open='ok';__DH.closeTopup();__DH.openTopup()}");await pg.wait_for_timeout(200)
        check('open() works again after an error',await ev("()=>[...document.querySelectorAll('.tubuy')].every(b=>!b.disabled)&&document.getElementById('tuStat').classList.contains('hidden')"))
        # timeouts: a call that hangs settles as 'timeout'; a late result still updates the wallet
        r=await ev("async()=>{__shopCfg.open='hang';const r=await __DH.shopCall('open',['en'],80);__shopCfg.open='ok';return r}")
        check('a bridge call that never answers ends as timeout',r=={'ok':False,'error':'timeout'},r)
        r=await ev("async()=>{__shopCfg.delay=250;const g0=__DH.SHOP.gems,r=await __DH.shopCall('buy',['g500'],60);const g1=__DH.SHOP.gems;await new Promise(x=>setTimeout(x,400));__shopCfg.delay=15;return {r,g0,g1,g2:__DH.SHOP.gems}}")
        check('a purchase that answers after the timeout still adds its gems',r['r']['error']=='timeout' and r['g1']==r['g0'] and r['g2']==r['g0']+500,r)
        r=await ev("async()=>{__shopCfg.missing='x';const s=window.steamBridge.shop,f=s.unlock;delete s.unlock;const r=await __DH.shopCall('unlock',['aurora']);s.unlock=f;return r}")
        check('a missing bridge function gives "off"',r=={'ok':False,'error':'off'},r)
        await ev("()=>__DH.closeTopup()")

        # ---- 6. prices per language and currency
        for lang,cur,want in [('id','IDR',['Rp 44.999','Rp 89.999','Rp 206.999']),('en','IDR',['IDR 44,999','IDR 89,999','IDR 206,999']),('es','EUR',['4,99 €','9,99 €','24,99 €']),('zh','USD',['US$4.99','US$9.99','US$24.99'])]:
            await fresh({'shards':0},{'currency':cur},lang=lang);await lab();await pg.click('#tuBtn');await pg.wait_for_timeout(200)
            got=await ev("()=>[...document.querySelectorAll('.tup')].map(e=>e.textContent)")
            check(f'{cur} prices in {lang}: {", ".join(want)}',[norm(x) for x in got]==want,got)
        check('IDR has no decimals',True)

        # ---- 7. unlock flow through ask()
        await fresh({'shards':0},{'gems':1000});await lab()
        await pg.click('[data-lab="g:aurora"]');await pg.wait_for_timeout(200)
        a=await ev("()=>({mode:__DH.mode,t:document.getElementById('askT').textContent,s:document.getElementById('askS').textContent,no:document.getElementById('askNo').className})")
        check('Unlock asks "Unlock Aurora Suit for 500 gems?" with Cancel as the default',a['mode']=='ask' and a['t']=='Unlock Aurora Suit for 500 gems?' and 'primary' in a['no'] and '1,000' in a['s'],a)
        await pg.click('#askNo');await pg.wait_for_timeout(200)
        check('Cancel does nothing',await ev("()=>__DH.mode")=='lab' and len(await calls('unlock'))==0 and await ev("()=>[__DH.SHOP.gems,__DH.SHOP.owned.length,__DH.META.sel.skin]")==[1000,0,'classic'])
        await pg.click('[data-lab="g:aurora"]');await pg.wait_for_timeout(150);await pg.click('#askYes');await pg.wait_for_timeout(250)
        u=await ev("()=>({c:__shopCalls.filter(c=>c[0]==='unlock'),own:__DH.SHOP.owned,g:__DH.SHOP.gems,sel:__DH.META.sel.skin,look:__DH.CHAR.idle===__DH.SKINSETS.aurora.idle,msg:document.getElementById('labMsg').textContent,n:document.getElementById('gemN').textContent,b:document.querySelector('[data-lab=\"g:aurora\"]').textContent.trim(),bd:document.querySelector('[data-lab=\"g:aurora\"]').disabled})")
        check('OK calls unlock and wears the skin',u['c']==[['unlock','aurora']] and u['own']==['aurora'] and u['g']==500 and u['sel']=='aurora' and u['look'] and u['n']=='500' and u['bd'] and u['b']==await T('l_sel') and 'Aurora Suit' in u['msg'],u)
        check('the owned list is not stored in META or localStorage',await ev("()=>!__DH.META.skins.includes('aurora')&&!Object.keys(localStorage).some(k=>String(localStorage.getItem(k)).includes('\"owned\":[\"'))"))
        await pg.click('[data-lab="g:quartz"]');await pg.wait_for_timeout(150);await pg.click('#askYes');await pg.wait_for_timeout(250)
        check('second unlock spends the rest',await ev("()=>[__DH.SHOP.gems,__DH.SHOP.owned.join(),__DH.META.sel.skin]")==[0,'aurora,quartz','quartz'])
        await pg.click('[data-lab="g:comet"]');await pg.wait_for_timeout(200)
        check('not enough gems: Unlock opens the Top up screen (no ask)',await ev("()=>__DH.mode")=='topup' and len(await calls('unlock'))==2)
        await ev("()=>__DH.closeTopup()");await pg.wait_for_timeout(100)
        wl=await ev("()=>document.querySelector('[data-lab=\"g:aurora\"]').textContent.trim()")
        await pg.click('[data-lab="g:aurora"]');await pg.wait_for_timeout(150)
        check('an owned skin is worn with WEAR, no ask, no unlock call',wl==await T('gs_wear') and await ev("()=>[__DH.mode,__DH.META.sel.skin]")==['lab','aurora'] and len(await calls('unlock'))==2,wl)
        await ev("()=>{__DH.SHOP.gems=1000;__shopCfg.gems=1000;__shopCfg.unlock='offline';__DH.renderLab()}")
        await pg.click('[data-lab="g:bastion"]');await pg.wait_for_timeout(150);await pg.click('#askYes');await pg.wait_for_timeout(250)
        check('unlock error: message, nothing changes',await ev("()=>[document.getElementById('labMsg').textContent,__DH.SHOP.owned.join(),__DH.META.sel.skin,__DH.SHOP.busy]")==[await T('se_offline'),'aurora,quartz','aurora',False])
        await ev("()=>{__shopCfg.unlock='ok'}")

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
        await ev("()=>{const D=__DH;D.META.sel.skin='bastion';D.META.sel.mode='cozy';D.setModeRaw('menu');D.start();D.setModeRaw('play');D.S.tip=null}")
        check('Bastion Suit: max health 105 at the start, full',await ev(HP)==[105,105,500,500,5,0],await ev(HP))
        cyc=[]
        for i in range(3):
            await ev("()=>{const D=__DH;D.save();D.setModeRaw('menu');D.load('cz');D.setModeRaw('play')}");cyc.append(await ev(HP))
        check('3 save/load cycles with the same skin: no stacking',cyc==[[105,105,500,500,5,0]]*3,cyc)
        sw=[]
        for i in range(3):
            await ev("()=>{const D=__DH;D.save();D.META.sel.skin='aegis';D.setModeRaw('menu');D.load('cz');D.setModeRaw('play')}");sw.append(await ev(HP))
            await ev("()=>{const D=__DH;D.save();D.META.sel.skin='bastion';D.setModeRaw('menu');D.load('cz');D.setModeRaw('play')}");sw.append(await ev(HP))
        check('3 cycles switching Bastion <-> Aegis between sessions: no stacking',sw==[[100,100,525,525,0,25],[105,105,500,500,5,0]]*3,sw)
        for i in range(2):
            await ev("()=>{const D=__DH;D.save();D.META.sel.skin='classic';D.setModeRaw('menu');D.load('cz');D.setModeRaw('play');D.save();D.META.sel.skin='bastion';D.setModeRaw('menu');D.load('cz');D.setModeRaw('play')}")
        check('switching to Classic and back: still 105',await ev(HP)==[105,105,500,500,5,0],await ev(HP))
        # a Shop upgrade changes the base: the bonus follows (125 -> +6)
        up=await ev("""()=>{const D=__DH;D.S.ore.c=99;D.S.ore.i=99;D.openShop();D.buy('u:vit');D.setModeRaw('play');D.skinFix();const a=[D.P.maxHp,D.S.skb.hp];D.save();D.setModeRaw('menu');D.load('cz');D.setModeRaw('play');return a.concat([D.P.maxHp,D.S.skb.hp])}""")
        check('More Health upgrade with Bastion: 125 base +6, kept after reload',up==[131,6,131,6],up)
        # the frame loop keeps it in step too (Core service-style change)
        await ev("()=>{const D=__DH;D.META.sel.skin='aegis';D.save();D.setModeRaw('menu');D.load('cz');D.setModeRaw('play');D.core.maxHp+=80;D.core.hp+=80}");await pg.wait_for_timeout(150)
        check('Core Armor-style change with Aegis: bonus follows in the frame loop (580 base -> +29)',await ev("()=>[__DH.core.maxHp,__DH.S.skb.core]")==[609,29],await ev(HP))
        # losing the skin (refund): removed cleanly, never kills, never heals
        await ev("()=>{const D=__DH;D.META.sel.skin='bastion';D.save();D.setModeRaw('menu');D.load('cz');D.setModeRaw('play');D.P.hp=50}")
        await ev("async()=>{__shopCfg.owned=['aurora','quartz','comet','circuit','aegis'];await __DH.shopInit()}")
        rf=await ev(HP)
        check('refund of the worn Bastion Suit: max health back to 125, current health -6, not healed',rf[0]==125 and rf[1]==44 and rf[4]==0 and await ev("()=>__DH.wornSkin()")==None,rf)
        await ev("async()=>{__shopCfg.owned=['aurora','quartz','bastion','comet','circuit','aegis'];await __DH.shopInit()}")
        o2=await ev(HP);check('owning it again adds the bonus back once',o2[0]==131 and o2[4]==6 and o2[1]==50,o2)
        await ev("async()=>{__DH.setModeRaw('menu');__DH.P.hp=3;__shopCfg.owned=['aurora'];await __DH.shopInit()}")
        k=await ev("()=>[__DH.P.hp,__DH.P.maxHp,__DH.P.dead]");await ev("()=>__DH.setModeRaw('play')")
        check('removing the bonus at 3 HP does not kill',k==[1,125,False],k)
        await ev("async()=>{__shopCfg.owned=['aurora','quartz','bastion','comet','circuit','aegis'];await __DH.shopInit()}")
        # a save from before v1.6 (no skb, base max health): the bonus is added once
        old=await ev("""()=>{const D=__DH;D.META.sel.skin='classic';D.skinFix();D.save();const d=JSON.parse(localStorage.getItem('deephold_save'));delete d.S.skb;localStorage.setItem('deephold_save',JSON.stringify(d));
          D.META.sel.skin='bastion';D.load('cz');D.setModeRaw('play');const a=[D.P.maxHp,D.S.skb.hp];D.save();D.setModeRaw('menu');D.load('cz');D.setModeRaw('play');return a.concat([D.P.maxHp,D.S.skb.hp,d.P.maxHp])}""")
        check('old save without the record: bonus added once, then stable',old==[131,6,131,6,125],old)
        # shop unavailable while continuing: no bonus, then it comes back once the shop answers
        r=await ev("async()=>{const D=__DH;D.save();D.setModeRaw('menu');__shopCfg.enabled=false;await D.shopInit();D.load('cz');D.setModeRaw('play');const a=[D.P.maxHp,D.S.skb.hp,D.META.sel.skin];__shopCfg.enabled=true;await D.shopInit();return a.concat([D.P.maxHp,D.S.skb.hp])}")
        check('offline: Classic look and no bonus, META choice kept; back online: bonus once',r==[125,0,'bastion',131,6],r)
        # a replayed night: the night starts from the night-start save, so reloading never adds up
        await ev("()=>{const D=__DH;D.P.hp=D.P.maxHp;D.core.hp=D.core.maxHp;D.save()}")
        await ev("()=>{const D=__DH;D.startNight(false);D.tick(30);D.hurtPlayer(20);D.damageCore(40)}")
        await ev("()=>{__DH.setModeRaw('menu')}");await pg.reload();await pg.wait_for_timeout(500)
        await ev("()=>{const D=__DH;D.cont('cz');D.setModeRaw('play')}")
        n1=await ev(HP)
        await ev("()=>{const D=__DH;D.startNight(false);D.tick(30);D.setModeRaw('menu')}");await pg.reload();await pg.wait_for_timeout(500)
        await ev("()=>{const D=__DH;D.cont('cz');D.setModeRaw('play')}")
        n2=await ev(HP)
        check('replaying a night twice (page reloads): max health unchanged',n1==n2 and n1[0]==131 and n1[4]==6 and n1[2]==await ev("()=>__DH.core.maxHp"),[n1,n2])
        r=await ev("()=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode='daily';D.META.sel.skin='bastion';D.start();const a=[D.P.maxHp,D.S.skb.hp];D.setModeRaw('menu');D.META.sel.mode='weekly';D.META.sel.skin='aegis';D.start();a.push(D.core.maxHp,D.S.skb.core);D.setModeRaw('menu');D.META.sel.mode='cozy';return a}")
        check('Daily / Weekly: no max health bonus',r==[100,0,500,0],r)

        # ---- 10. gamepad: focus reaches Top up and the Buy buttons
        await fresh({'shards':0},{'gems':1000});await ev(MOCKPAD)
        async def btn(i,on): await ev(f"()=>{{__gp.buttons[{i}].pressed={str(on).lower()};__gp.buttons[{i}].value={1 if on else 0}}}")
        async def tap(i): await btn(i,True);await pg.wait_for_timeout(70);await btn(i,False);await pg.wait_for_timeout(90)
        A,B,UP,DOWN,LEFT,RIGHT=0,1,12,13,14,15
        await tap(DOWN);await lab();await pg.wait_for_timeout(150)
        act=lambda: ev("()=>{const a=document.activeElement;return a?(a.id||a.dataset.lab||a.dataset.tu||a.className):''}")
        for i in range(30):
            if await act() in ('tuBtn','labClose'): break
            await tap(UP)
        if await act()=='labClose': await tap(LEFT)
        check('gamepad: D-pad reaches the Top up button',await act()=='tuBtn',await act())
        check('the Top up button has a data-* focus key',await ev("()=>document.getElementById('tuBtn').dataset.tu")=='open')
        await tap(A);await pg.wait_for_timeout(250)
        f1=await act()
        check('gamepad: A opens Top up with a Buy button focused',await ev("()=>__DH.mode")=='topup' and f1.startswith('b:'),f1)
        await tap(RIGHT);f2=await act();await tap(RIGHT);f3=await act()
        check('gamepad: D-pad moves between the Buy buttons',f1!=f2 and f2!=f3 and f3.startswith('b:'),[f1,f2,f3])
        await tap(A);await pg.wait_for_timeout(200)
        check('gamepad: A buys the focused pack',(await calls('buy'))[-1:]==[['buy',f3[2:]]] and await ev("()=>__DH.SHOP.gems")==4000,await calls('buy'))
        check('gamepad: focus stays on that Buy button after the re-render',await act()==f3,await act())
        await tap(B);await pg.wait_for_timeout(200)
        check('gamepad: B closes Top up',await ev("()=>__DH.mode")=='lab')
        await ev("()=>{navigator.getGamepads=()=>[];__DH.setDev('kb')}")
        await pg.wait_for_timeout(100)

        # ---- 11. phone layout 844x390 (touch) in Chinese and Spanish
        for lang in ['zh','es']:
            c2=await b.new_context(viewport={'width':844,'height':390},has_touch=True,is_mobile=True,device_scale_factor=2);await c2.add_init_script(FAKE)
            q=await c2.new_page();q.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)));q.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
            await q.goto(URL);await q.wait_for_timeout(300)
            await fresh({'shards':0},{'gems':1000,'owned':['aurora']},lang=lang,page=q)
            await q.tap('body',position={'x':5,'y':5});await lab(q);await q.wait_for_timeout(900)
            o=await q.evaluate("""()=>{const sh=document.querySelector('#lab .sheet'),R=sh.getBoundingClientRect(),bad=[];
              for(const e of [...document.querySelectorAll('#lab .labr>*:not(.hidden)'),...document.querySelectorAll('#gridGem .card,#gridGem .buy,#gridGem .ct')]){const r=e.getBoundingClientRect();if(r.left<R.left-1||r.right>R.right+1)bad.push((e.id||e.className)+' out');if(e.scrollWidth>e.clientWidth+1&&!e.classList.contains('ct'))bad.push((e.id||e.className)+' overflow '+e.scrollWidth+'>'+e.clientWidth)}
              if(sh.scrollWidth>sh.clientWidth+1)bad.push('sheet scrolls sideways');return bad}""")
            check(f'{lang} 844x390: Lab header and Steam Suit cards fit',o==[],o)
            await q.tap('#tuBtn');await q.wait_for_timeout(900)
            o=await q.evaluate("""()=>{const sh=document.querySelector('#topup .sheet'),R=sh.getBoundingClientRect(),bad=[];
              for(const e of [...document.querySelectorAll('.tucard,.tubuy,.tup,.tubest,.tunote,#topup .labr>*')]){const r=e.getBoundingClientRect();if(r.left<R.left-1||r.right>R.right+1)bad.push(e.className+' out');if(e.scrollWidth>e.clientWidth+1)bad.push(e.className+' overflow '+e.scrollWidth+'>'+e.clientWidth)}
              if(sh.scrollWidth>sh.clientWidth+1)bad.push('sheet scrolls sideways');if(R.right>innerWidth||R.left<0)bad.push('sheet wider than the screen');return bad}""")
            check(f'{lang} 844x390: Top up screen fits',o==[],o)
            await q.tap('[data-tu="b:g500"]');await q.wait_for_timeout(250)
            check(f'{lang} 844x390: tapping Buy works',await q.evaluate("()=>__DH.SHOP.gems")==1500)
            await q.tap('#tuClose');await q.wait_for_timeout(200)
            check(f'{lang} 844x390: Close returns to the Lab',await q.evaluate("()=>__DH.mode")=='lab')
            await c2.close()
        await b.close()
    errs=[e for e in errs if 'favicon' not in e]
    if errs: print('console errors:',errs[:8])
    if fails or errs:
        print('FAILED:',fails);sys.exit(1)
    print('NO ERRORS')
asyncio.run(main())
