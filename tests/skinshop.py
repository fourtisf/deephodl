import os,sys,pathlib,json
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# Characters & Costumes in the game (ALFA: "tambahkan ada fitur shop disini"): the Rift Lab's character, costume and Gem Suit
# cards on a screen that opens in a game, by day, from the HUD chip SKINS (key K, no pad button by default but remappable,
# a tap on the chip) or the pause menu. Costumes are worn at once; a character picked here is for the next game; Rift Shards
# are saved at once; Gem Suits go through the Gems shop (a note without Steam). Not at night, not in the tutorial, never for
# the online co-op guest. No prices or bonuses change: the cards are the Lab's (CHARS, SKINS).
LANGS=['en','id','es','zh','pt','ru','de','ja']
NEW=['h_skin','act_skin','sk_title','sk_sub','sk_next','sk_btn']
START="""(a)=>{const D=__DH;D.setModeRaw('menu');for(const k of ['deephold_save','deephold_save_pc'])localStorage.removeItem(k);D.META.sel.mode=a[1]||'cozy';D.start(a[0],'m');D.S.tip=null;D.TQ.length=0;D.enemies.length=0;D.P.inv=1e9;D.setModeRaw('play');return D.W}"""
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
        await ev("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_meta',JSON.stringify({shards:200}))}")
        await pg.reload();await pg.wait_for_timeout(500)
        prices=await ev("()=>JSON.stringify([__DH.SKINS.map(s=>[s.id,s.cost,s.gem,s.fx]),__DH.CHARS?null:null])")
        await ev(START,[901])
        await pg.wait_for_timeout(300)
        CHIP="()=>{const c=document.getElementById('skinChip');return{vis:!c.classList.contains('hidden')&&c.offsetParent!==null,txt:c.innerText.replace(/\\s+/g,' ').trim()}}"

        # ---- the key, the pad and the chip
        r=await ev("""()=>{const D=__DH;return{kb:D.KB.skin,def:D.DEF_KB.skin,dup:Object.keys(D.KB).filter(a=>a!=='skin'&&D.KB[a]===D.KB.skin),acts:D.ACTS.includes('skin'),pacts:D.PACTS.includes('skin'),pb:D.PB.skin,kl:D.KL('skin')}}""")
        check('key K by default, free, rebindable; no pad button by default but remappable',r['kb']=='k' and r['def']=='k' and not r['dup'] and r['acts'] and r['pacts'] and r['pb']==-1 and r['kl']=='K',r)
        c=await ev(CHIP)
        check('the SKINS chip shows by day with its key',c['vis'] and c['txt']=='SKINS K',c)

        # ---- keyboard: K opens, the game waits, tabs, Esc closes
        t0=await ev("()=>__DH.S.t")
        await pg.keyboard.press('k');await pg.wait_for_timeout(400)
        r=await ev("""()=>{const D=__DH,sh=document.getElementById('skins');return{mode:D.mode,vis:!sh.classList.contains('hidden'),hud:document.getElementById('hud').classList.contains('hidden'),t:D.S.t,
          sh:document.getElementById('skShN').textContent,cards:document.querySelectorAll('#skChar .card').length,chars:D.L.en?0:0,tab:D.skTab,on:[...document.querySelectorAll('#skTabs .stab.on')].map(b=>b.dataset.skt),
          diff:!!document.querySelector('#skins [data-lab^="d:"],#skins [data-lab^="p:"],#skins [data-lab^="k:"]')}}""")
        check('K opens the screen (HUD hidden, game waits, shards shown, Characters tab first, no difficulty/upgrade cards)',r['mode']=='skins' and r['vis'] and r['hud'] and r['t']==t0 and r['sh']=='200' and r['cards']==4 and r['on']==['char'] and not r['diff'],r)
        await pg.keyboard.press('e');await pg.wait_for_timeout(100)
        a=await ev("()=>__DH.skTab");await pg.keyboard.press('e');await pg.wait_for_timeout(100);b2=await ev("()=>__DH.skTab");await pg.keyboard.press('q');await pg.keyboard.press('q');await pg.wait_for_timeout(100)
        check('E / Q step through the tabs',a=='skin' and b2=='gem' and await ev("()=>__DH.skTab")=='char',[a,b2])
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(150)
        check('Esc goes back to the game',await ev("()=>__DH.mode")=='play')
        await pg.keyboard.press('k');await pg.wait_for_timeout(150);await pg.keyboard.press('k');await pg.wait_for_timeout(150)
        check('K again closes it',await ev("()=>__DH.mode")=='play')

        # ---- the chip: a click opens
        await pg.click('#skinChip');await pg.wait_for_timeout(150)
        check('clicking the chip opens the screen',await ev("()=>__DH.mode")=='skins')

        # ---- buy a character with shards: for the next game, saved at once
        r=await ev("""()=>{const D=__DH;const ch0=D.S.char;document.querySelector('#skins [data-lab="c:engineer"]').click();const m=JSON.parse(localStorage.getItem('deephold_meta'));
          return{ch0,ch:D.S.char,own:D.META.chars.includes('engineer'),sel:D.META.sel.char,sh:D.META.shards,saved:m.shards,savedC:m.chars.includes('engineer'),note:document.getElementById('skNext').textContent,shN:document.getElementById('skShN').textContent,mode:D.mode}}""")
        check('a character bought here: shards spent and saved at once, picked for the next game, this game keeps its character',
              r['own'] and r['sel']=='engineer' and r['sh']==160 and r['saved']==160 and r['savedC'] and r['ch']==r['ch0']=='miner' and 'Miner' in r['note'] and r['shN']=='160' and r['mode']=='skins',r)
        # ---- buy and wear a costume: the look changes at once
        r=await ev("""()=>{const D=__DH;D.skTabStep(1);document.querySelector('#skins [data-lab="s:ember"]').click();const m=JSON.parse(localStorage.getItem('deephold_meta'));
          return{own:D.META.skins.includes('ember'),worn:(D.wornSkin()||{}).id,look:D.CHAR.idle[0]===D.SKINSETS.ember.idle[0],sh:D.META.shards,saved:m.shards,sel:m.sel.skin,eq:!!document.querySelector('#skSkin .card.eq [data-lab="s:ember"]')}}""")
        check('a costume bought here is worn at once (sprite), shards saved',r['own'] and r['worn']=='ember' and r['look'] and r['sh']==145 and r['saved']==145 and r['sel']=='ember' and r['eq'],r)
        r=await ev("""()=>{const D=__DH;document.querySelector('#skins [data-lab="s:classic"]').click();return{worn:D.wornSkin(),look:D.CHAR.idle[0]===D.CHARSETS.miner.idle[0],sh:D.META.shards}}""")
        check('wearing Classic again changes the look back for free',r['worn'] is None and r['look'] and r['sh']==145,r)
        r=await ev("""()=>{const D=__DH;D.META.shards=5;D.renderSkins();const b=document.querySelector('#skins [data-lab="s:shadow"]');const dis=b.disabled;D.labAct('s:shadow');const o={dis,own:D.META.skins.includes('shadow'),sh:D.META.shards};D.META.shards=145;D.renderSkins();return o}""")
        check('not enough shards: the button is off and nothing is bought',r['dis'] and not r['own'] and r['sh']==5,r)

        # ---- Gem Suits without Steam: the note, buttons off, the Gem Shop preview and back
        r=await ev("""()=>{const D=__DH;D.skTabStep(1);const bs=[...document.querySelectorAll('#skGem [data-lab^="g:"]')];return{tab:D.skTab,note:document.getElementById('skGemNote').textContent,want:D.T('gs_off'),n:bs.length,off:bs.every(b=>b.disabled),chip:document.getElementById('skGemChip').classList.contains('hidden')}}""")
        check('Gem Suits tab without the Steam shop: "Steam version only" note, every suit button off, no gem balance',r['tab']=='gem' and r['note']==r['want'] and r['n']>=6 and r['off'] and r['chip'],r)
        await pg.click('#skGemShop');await pg.wait_for_timeout(200)
        a=await ev("()=>[__DH.mode,__DH.tuPrev]")
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(200)
        check('the Gem Shop button opens the preview, Esc comes back here',a==['topup',True] and await ev("()=>__DH.mode")=='skins',a)
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(100)

        # ---- pad: a remapped button opens, LB/RB tabs, B closes; touch: the chip is named, a tap opens
        await ev("""()=>{window.__gp={id:'Mock Xbox Controller',connected:true,axes:[0,0,0,0],buttons:Array.from({length:17},()=>({pressed:false,value:0}))};navigator.getGamepads=()=>[window.__gp]}""")
        r=await ev("""()=>{const D=__DH;const g=window.__gp.buttons,tap=i=>{D.pollPad();g[i].pressed=true;g[i].value=1;D.pollPad();g[i].pressed=false;g[i].value=0;D.pollPad()};
          D.padReset();D.setModeRaw('play');D.setDev('pad');const k0=document.getElementById('skinKey').textContent,kl0=D.KL('skin');D.setPad('skin',14);const k1=document.getElementById('skinKey').textContent;
          tap(14);const m1=D.mode,t0=D.skTab;tap(5);const t1=D.skTab;tap(4);tap(1);const m2=D.mode;
          D.padReset();D.setDev('touch');const kt=document.getElementById('skinKey').textContent,klt=D.KL('skin');D.setDev('kb');return{k0,kl0,none:D.T('pad_none'),k1,m1,t0,t1,m2,kt,klt,kb:document.getElementById('skinKey').textContent}}""")
        check('pad: no button by default (no key on the chip), a remapped button opens it, RB/LB switch tabs, B closes',r['k0']=='' and r['kl0']==r['none'] and r['k1'] not in ('','—') and r['m1']=='skins' and r['t1']!=r['t0'] and r['m2']=='play',r)
        check('touch: no key letter on the chip, {K_skin} reads the chip name; keyboard shows K',r['kt']=='' and r['klt']=='SKINS' and r['kb']=='K',r)
        r=await ev("""()=>{const D=__DH;D.setModeRaw('play');D.openSkins('char');const it=D.padItems().map(x=>D.PADK.some(a=>x.getAttribute(a))||!!x.id);D.closeSkins();return{n:it.length,keyed:it.every(Boolean),sheet:!!document.querySelector('#skins .sheet')}}""")
        check('every button on the screen has a pad focus key, the screen scrolls (.sheet)',r['n']>=6 and r['keyed'] and r['sheet'],r)

        # ---- the pause menu
        r=await ev("""()=>{const D=__DH;D.setMode('paused');const b=document.getElementById('pSkinBtn'),vis=!b.classList.contains('hidden');b.click();const m=D.mode;D.closeSkins();return{vis,m,back:D.mode}}""")
        check('the pause menu has the button; closing returns to the pause menu',r['vis'] and r['m']=='skins' and r['back']=='paused',r)
        await ev("()=>__DH.setMode('play')")

        # ---- the help screen, the pause controls, the key list, the pad list
        r=await ev("""()=>{const D=__DH;D.onPress(D.KB.help);const ch=!!document.querySelector('#ikeys [data-k="skin"]');document.getElementById('introGo').click();D.setModeRaw('play');
          const ctl=[...document.querySelectorAll('#pause .ctrl div')].map(e=>e.innerText).join('|');D.openSettings();const kg=[...document.querySelectorAll('#kgrid .krow')].map(e=>e.innerText).join('|'),pl=[...document.querySelectorAll('#pbgrid .krow')].map(e=>e.innerText).join('|');D.closeSettings();D.setModeRaw('play');
          return{ch,ctl:ctl.includes('Characters & costumes'),kg:kg.includes('Characters & costumes'),pl:pl.includes('Characters & costumes')}}""")
        check('help screen chip, pause controls line, key list and pad list name it',all(r.values()),r)

        # ---- not at night, not in the tutorial, never for the online guest; Peaceful has it
        r=await ev("""()=>{const D=__DH;D.startNight();D.setModeRaw('play');D.hud();const c=document.getElementById('skinChip').classList.contains('hidden');D.onPress('k');const m=D.mode;D.setMode('paused');const pb=document.getElementById('pSkinBtn').classList.contains('hidden');D.setModeRaw('menu');return{c,m,pb}}""")
        check('at night: no chip, K does nothing, no pause button',r['c'] and r['m']=='play' and r['pb'],r)
        r=await ev("""(st)=>{const D=__DH;(new Function('return '+st))()([902,'peace']);D.hud();const c=!document.getElementById('skinChip').classList.contains('hidden');D.S.tut=2;D.hud();const t=document.getElementById('skinChip').classList.contains('hidden'),o=D.openSkins();D.S.tut=-1;return{c,t,o}}""",START)
        check('Peaceful shows the chip; the tutorial hides it and it does not open',r['c'] and r['t'] and r['o'] is False,r)
        r=await ev("""()=>{const D=__DH;const sh=D.META.shards,ch=D.META.chars.length;D.NETG=true;D.hud();const c=document.getElementById('skinChip').classList.contains('hidden'),o=D.openSkins(),a=D.labAct('c:gunner');D.NETG=false;D.hud();return{c,o,a,sh:D.META.shards===sh,ch:D.META.chars.length===ch}}""")
        check('online co-op guest: no chip, the screen does not open, nothing can be bought',r['c'] and r['o'] is False and r['a'] is False and r['sh'] and r['ch'],r)
        check('no prices or bonuses changed',prices==await ev("()=>JSON.stringify([__DH.SKINS.map(s=>[s.id,s.cost,s.gem,s.fx]),null])"))

        # ---- old key map that already uses K: the screen takes the next free key
        await ev("()=>{__DH.setModeRaw('menu');localStorage.removeItem('deephold_save_pc');localStorage.setItem('deephold_set',JSON.stringify({kb:{photo:'k'}}))}");await pg.reload();await pg.wait_for_timeout(500)
        a=await ev("()=>{const D=__DH;return{k:D.KB.skin,p:D.KB.photo,dup:Object.keys(D.KB).filter(a=>Object.keys(D.KB).some(x=>x!==a&&D.KB[x]===D.KB[a]))}}")
        check('an old key map on K: Skins takes the next free key, no duplicates',a['k'] not in ('','k') and a['p']=='k' and a['dup']==[],a)
        # an old key map (no lift/store/repair) whose Move fallback landed on K keeps K for Move; Skins moves on
        await ev("()=>{localStorage.setItem('deephold_set',JSON.stringify({kb:{photo:'g',up:'v',journal:'y',help:'u',talk:'i',map:'o',sell:'z'}}))}");await pg.reload();await pg.wait_for_timeout(500)
        a=await ev("()=>{const D=__DH;return{l:D.KB.lift,s:D.KB.skin,dup:Object.keys(D.KB).filter(a=>D.KB[a]&&Object.keys(D.KB).some(x=>x!==a&&D.KB[x]===D.KB[a]))}}")
        check('old key map: Move keeps its old fallback key K, Skins never takes it (no free key left here: unbound), no duplicates',a['l']=='k' and a['s']!='k' and a['dup']==[],a)
        await ev("()=>{localStorage.removeItem('deephold_set')}");await pg.reload();await pg.wait_for_timeout(500)

        # ---- fit: the HUD chips and the screen in the longest languages on a phone, the Steam Deck and a laptop
        for vw,vh in [(844,390),(1280,800),(1920,1080)]:
          await pg.set_viewport_size({'width':vw,'height':vh})
          for lang in ['de','ru','ja','en']:
            await ev("(l)=>{__DH.setLang(l)}",lang);await ev(START,[903])
            await pg.wait_for_timeout(600)
            r=await ev("""()=>{const D=__DH;D.layoutHud();const R=e=>e.getBoundingClientRect(),ph=R(document.getElementById('phase')),tl=R(document.getElementById('tl'));const ov=(a,b)=>a.left<b.right&&b.left<a.right&&a.top<b.bottom&&b.top<a.bottom;const o=[];
              const c=R(document.getElementById('skinChip'));if(c.width<10)o.push('hidden');if(ov(c,ph))o.push('chip/phase');if(ov(c,tl))o.push('chip/tl');if(c.right>innerWidth+1||c.bottom>innerHeight+1||c.left<0)o.push('out');
              for(const id of ['mapChip','helpChip']){if(ov(c,R(document.getElementById(id))))o.push('chip/'+id)}return{o,hang:document.querySelector('.panel.tr').classList.contains('hang')}}""")
            check(f'SKINS chip fits at {vw}x{vh} in {lang} (hang: {r["hang"]})',r['o']==[],r)
            for tab in ['char','skin','gem']:
              r=await ev("""(tab)=>{const D=__DH;D.setModeRaw('play');D.openSkins(tab);const sh=document.querySelector('#skins .sheet'),R=sh.getBoundingClientRect(),o=[];
                if(R.left<0||R.right>innerWidth+1||R.top<0||R.bottom>innerHeight+1)o.push('sheet out');if(document.documentElement.scrollWidth>innerWidth)o.push('page scroll');
                for(const e of sh.querySelectorAll('button,h2,p,.ct,.cd,.shint,.stab span,.chip')){if(e.offsetParent===null)continue;const r=e.getBoundingClientRect();if(r.right>R.right+1||r.left<R.left-1)o.push('out:'+(e.id||e.className||e.tagName)+':'+(e.innerText||'').slice(0,20));
                  if(e.scrollWidth>e.clientWidth+2&&getComputedStyle(e).overflow!=='hidden'&&e.matches('button'))o.push('clip:'+(e.innerText||'').slice(0,20));
                  const fs=parseFloat(getComputedStyle(e).fontSize);if(e.innerText.trim()&&fs<9)o.push('small:'+fs+':'+(e.innerText||'').slice(0,12))}
                D.closeSkins();D.setModeRaw('menu');return o}""",tab)
              check(f'screen fits at {vw}x{vh} in {lang}, tab {tab}',r==[],r[:6])
        await pg.set_viewport_size({'width':1280,'height':760});await ev("()=>{__DH.setLang('en')}")

        # ---- texts in every language, translated
        r=await ev("""(keys)=>{const D=__DH,bad=[];for(const lg of Object.keys(D.L))for(const k of keys){const v=D.L[lg][k];if(typeof v!=='string'||!v.trim())bad.push(lg+':'+k)}return bad}""",NEW)
        check('every new text exists in all 8 languages',r==[],r)
        r=await ev("""(keys)=>{const D=__DH,o=[];for(const lg of ['id','es','zh','pt','ru','de','ja'])for(const k of keys)if(D.L[lg][k]===D.L.en[k])o.push(lg+':'+k);return o}""",['act_skin','sk_title','sk_sub','sk_next'])
        check('translated in every language',r==[],r)
        await ev("()=>{__DH.setModeRaw('menu')}")
        print(errs or 'NO PAGE ERRORS')
        if errs: fails.append('page errors')
        print('FAILED: '+', '.join(fails) if fails else 'NO ERRORS')
        await b.close()
        if fails: sys.exit(1)
if __name__=='__main__':
    asyncio.run(main())
