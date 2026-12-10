import os,sys,pathlib,json
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# Characters & Costumes in the game (ALFA: "tambahkan ada fitur shop disini"): the Rift Lab's character, costume and Gem Suit
# cards on a screen that opens in a game, by day, from the HUD chip SKINS (key K, no pad button by default but remappable,
# a tap on the chip) or the pause menu. Costumes are worn at once; a character picked here is for the next game; Rift Shards
# are saved at once; Gem Suits go through the Gems shop (a note without Steam). Not at night, not in the tutorial, never for
# the online co-op guest. The cards are the Lab's (CHARS, SKINS).
# v1.8.2 shop content (ALFA's answers): Bulwark (100 shards: +40 max HP, Core +15%, 10% slower) and Ranger (120: turret range
# +15%, 2 extra bombs, weapon damage -10%), measured in a game and kept exact through save/load, local co-op player 2 and
# the Daily; 6 shard costumes (looks only); 3 exclusive gem costumes (400 gems, owned only through the shop wallet, light trail
# while moving, capped, fewer with Reduce flashes); the old Gem Suits give no bonus and an old save with the Bastion/Aegis
# bonus loads at the exact base health; everything fits in de/ru/ja at 844x390, 1280x800 and 1920x1080.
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
        check('K opens the screen (HUD hidden, game waits, shards shown, Characters tab first, no difficulty/upgrade cards)',r['mode']=='skins' and r['vis'] and r['hud'] and r['t']==t0 and r['sh']=='200' and r['cards']==6 and r['on']==['char'] and not r['diff'],r)
        await pg.keyboard.press('e');await pg.wait_for_timeout(100)
        a=await ev("()=>__DH.skTab");await pg.keyboard.press('e');await pg.wait_for_timeout(100);b2=await ev("()=>__DH.skTab");await pg.keyboard.press('q');await pg.keyboard.press('q');await pg.wait_for_timeout(100)
        check('E / Q step through the tabs',a=='skin' and b2=='gem' and await ev("()=>__DH.skTab")=='char',[a,b2])
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(150)
        check('Esc goes back to the game',await ev("()=>__DH.mode")=='play')
        await pg.keyboard.press('k');await pg.wait_for_timeout(150);await pg.keyboard.press('k');await pg.wait_for_timeout(150)
        check('K again closes it',await ev("()=>__DH.mode")=='play')

        # ---- the Shop's SKINS tab opens the screen and Esc comes back to the Shop
        await ev("()=>__DH.openShop()");await pg.wait_for_timeout(250)
        vis=await ev("()=>!document.getElementById('shSkin').classList.contains('hidden')")
        await pg.click('#shSkin');await pg.wait_for_timeout(250);m1=await ev("()=>__DH.mode")
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(250);m2=await ev("()=>__DH.mode")
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(250);m3=await ev("()=>__DH.mode")
        check("the Shop has a SKINS tab: it opens the screen, Esc returns to the Shop, Esc again to the game",vis and m1=='skins' and m2=='shop' and m3=='play',[vis,m1,m2,m3])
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

        # ---- v1.8.2 content: data
        r=await ev("""()=>{const D=__DH;return{ch:D.CHARS.map(c=>[c.id,c.cost]),sk:D.SKINS.filter(s=>s.cost>0||s.gem).map(s=>[s.id,s.cost||0,s.gem||0,s.tr||'',s.n]),fx:D.SKINS.filter(s=>'fx' in s).map(s=>s.id),
          pals:D.SKINS.filter(s=>s.pal).map(s=>JSON.stringify(s.pal)),art:['bulwark','ranger'].every(k=>D.CHARSETS[k]&&D.CHARSETS[k].walk.length===4&&D.ICON['ch_'+k]),
          skart:['sunset','mint','copper','abyss','royal','neon','starfall','phoenix','void'].every(k=>D.SKINSETS[k]&&D.ICON['sk_'+k])}}""")
        check('Bulwark (100) and Ranger (120) appended to the characters',r['ch'][-2:]==[['bulwark',100],['ranger',120]] and r['ch'][:4]==[['miner',0],['engineer',40],['gunner',60],['scout',80]],r['ch'])
        want=[['sunset',20,0,'','Sunset Suit'],['mint',20,0,'','Mint Suit'],['copper',30,0,'','Copper Suit'],['abyss',30,0,'','Abyss Suit'],['royal',40,0,'','Royal Suit'],['neon',40,0,'','Neon Suit'],
              ['starfall',0,400,'star','Starfall Suit'],['phoenix',0,400,'fire','Phoenix Suit'],['void',0,400,'void','Void Suit']]
        check('6 shard costumes and 3 gem costumes (400) appended with ALFA\'s prices',r['sk'][-9:]==want,r['sk'][-9:])
        check('no suit has a bonus (fx) any more',r['fx']==[],r['fx'])
        check('every costume has its own palette, art and icon',len(set(r['pals']))==len(r['pals']) and r['art'] and r['skart'])
        r=await ev("""()=>{const D=__DH,cnt=c=>{const d=c.getContext('2d').getImageData(0,0,c.width,c.height).data;let n=0;for(let i=3;i<d.length;i+=4)if(d[i]>128)n++;return n};
          return{m:cnt(D.CHARSETS.miner.idle[0]),b:cnt(D.CHARSETS.bulwark.idle[0]),r:cnt(D.CHARSETS.ranger.idle[0]),s:cnt(D.CHARSETS.scout.idle[0])}}""")
        check('Bulwark and Ranger have their own silhouettes (more pixels than the recoloured Scout)',r['b']>r['m'] and r['r']>r['m'] and r['s']==r['m'] and r['b']!=r['r'],r)

        # ---- buying them on this screen
        await ev(START,[905])
        r=await ev("""()=>{const D=__DH;D.META.shards=500;D.openSkins('char');const can=!document.querySelector('#skins [data-lab="c:bulwark"]').disabled;document.querySelector('#skins [data-lab="c:bulwark"]').click();
          document.querySelector('#skins [data-lab="c:ranger"]').click();const o={can,sh:D.META.shards,own:['bulwark','ranger'].every(c=>D.META.chars.includes(c)),sel:D.META.sel.char,cards:[...document.querySelectorAll('#skChar .ct')].map(e=>e.childNodes[0].textContent),
          d:[...document.querySelectorAll('#skChar .cd')].slice(4).map(e=>e.textContent)};
          D.skTabStep(1);for(const id of ['sunset','mint','copper','abyss','royal','neon'])document.querySelector('#skins [data-lab="s:'+id+'"]').click();
          o.sh2=D.META.shards;o.skins=['sunset','mint','copper','abyss','royal','neon'].every(k=>D.META.skins.includes(k));o.worn=(D.wornSkin()||{}).id;o.look=D.CHAR.idle[0]===D.SKINSETS.neon.idle[0];D.closeSkins();return o}""")
        check('Bulwark and Ranger bought here for 100 + 120 shards, named and described on their cards',r['can'] and r['sh']==280 and r['own'] and r['sel']=='ranger' and r['cards'][-2:]==['Bulwark','Ranger'] and r['d']==[await ev("()=>__DH.T('d_c_bulwark')"),await ev("()=>__DH.T('d_c_ranger')")],r)
        check('the 6 new costumes bought for 180 shards in all, the last one worn at once',r['sh2']==100 and r['skins'] and r['worn']=='neon' and r['look'],r)
        r=await ev("""()=>{const D=__DH,cnt=c=>{const d=c.getContext('2d').getImageData(0,0,c.width,c.height).data;let n=0;for(let i=3;i<d.length;i+=4)if(d[i]>128)n++;return n},o={};
          for(const ch of ['ranger','bulwark','miner']){D.setModeRaw('menu');localStorage.removeItem('deephold_save');D.META.sel.char=ch;D.META.sel.skin='neon';D.META.sel.mode='cozy';D.start(907,'m');
            o[ch]={worn:(D.wornSkin()||{}).id,own:D.CHAR.idle[0]===(D.SKINSETS['neon:'+ch]||{idle:[]}).idle[0],n:cnt(D.CHAR.idle[0]),w:cnt(D.CHAR.walk[2])}}
          o.neon=cnt(D.SKINSETS.neon.idle[0]);o.minerSet=D.CHAR.idle[0]===D.SKINSETS.neon.idle[0];D.setModeRaw('menu');localStorage.removeItem('deephold_save');return o}""")
        check('a costume on Bulwark or Ranger keeps their own outline (miner keeps the plain costume set)',r['ranger']['worn']=='neon' and r['ranger']['own'] and r['bulwark']['own'] and r['ranger']['n']>r['neon'] and r['bulwark']['n']>r['neon'] and r['ranger']['n']!=r['bulwark']['n'] and r['minerSet'] and r['miner']['n']==r['neon'],r)

        # ---- their effects, measured in a game, and exact through save and load
        RUNC="""(a)=>{const D=__DH;D.setModeRaw('menu');for(const k of ['deephold_save','deephold_save_dy'])localStorage.removeItem(k);D.META.sel.char=a[0];D.META.sel.skin='classic';D.META.sel.coop=a[2]?1:0;D.META.sel.mode=a[1];D.start(906,'m');D.S.tip=null;D.TQ.length=0;D.enemies.length=0;D.setModeRaw('play');D.S.tip=null}"""
        MEAS="""()=>{const D=__DH,K=['bolt','frost','mortar','flame','tesla','spike','mine'],o={hp:D.P.maxHp,php:D.P.hp,core:D.core.maxHp,chp:D.core.hp,spd:D.S.mods.spd,bombs:D.S.bombs,w:D.wStat('blaster').dmg,rng:K.map(k=>D.tStat({type:k,lvl:1}).range),
          card:D.tStatHTML('bolt'),char:D.S.char,p2:D.P2?D.P2.maxHp:null};return o}"""
        SPEED="""()=>{const D=__DH;D.P.inv=1e9;D.tick(1.5);D.P.vx=0;D.keys.arrowright=true;D.tick(.15);D.keys.arrowright=false;const v=D.P.vx;D.P.vx=0;return [v,D.P.onGround]}"""
        SHOT="""()=>{const D=__DH;D.P.fireCd=0;D.S.wi=0;D.P.tool=0;const n=D.bullets.length;D.fire();const b=D.bullets.slice(n)[0];return b?b.dmg:null}"""
        M={}
        for ch in ['miner','bulwark','ranger']:
            await ev(RUNC,[ch,'cozy',0]);m=await ev(MEAS);m['v']=await ev(SPEED);m['shot']=await ev(SHOT);M[ch]=m
        mi,bu,ra=M['miner'],M['bulwark'],M['ranger']
        check('Bulwark: +40 max HP (full), Core max HP x1.15 (full)',bu['char']=='bulwark' and bu['hp']==mi['hp']+40 and bu['php']==bu['hp'] and bu['core']==round(mi['core']*1.15) and bu['chp']==bu['core'],[mi,bu])
        check('Bulwark: moves 10% slower (S.mods.spd .9, measured speed on the ground)',bu['spd']==.9 and mi['spd']==1 and mi['v'][1] and bu['v'][1] and mi['v'][0]>0 and abs(bu['v'][0]/mi['v'][0]-.9)<.01,[mi['v'],bu['v']])
        check('Bulwark: weapons, turret range and bombs unchanged',bu['w']==mi['w'] and bu['rng']==mi['rng'] and bu['bombs']==mi['bombs'],[mi,bu])
        check('Ranger: turret range x1.15 on Bolt, Frost, Mortar, Flame and Tesla; the traps (Spike, Mine) unchanged',all(abs(ra['rng'][i]/mi['rng'][i]-1.15)<1e-9 for i in range(5)) and ra['rng'][5:]==mi['rng'][5:],[mi['rng'],ra['rng']])
        check('Ranger: the Shop card shows the longer range',ra['card']!=mi['card'],[mi['card'],ra['card']])
        check('Ranger: starts with 2 extra bombs',ra['bombs']==mi['bombs']+2,[mi['bombs'],ra['bombs']])
        check('Ranger: weapon damage x0.9 (stat and a real shot)',abs(ra['w']/mi['w']-.9)<1e-9 and mi['shot'] and abs(ra['shot']/mi['shot']-.9)<1e-9,[mi['w'],ra['w'],mi['shot'],ra['shot']])
        check('Ranger: max HP, Core and speed unchanged',ra['hp']==mi['hp'] and ra['core']==mi['core'] and ra['spd']==1,ra)
        for ch in ['bulwark','ranger']:
            await ev(RUNC,[ch,'cozy',0]);a0=await ev(MEAS);cyc=[]
            for i in range(3):
                await ev("()=>{const D=__DH;D.setModeRaw('menu');D.save();D.load('cz');D.setModeRaw('play')}");cyc.append(await ev(MEAS))
            check(f'{ch}: 3 save/load cycles keep every number exact (no stacking)',all(c==a0 for c in cyc),[a0,cyc[-1]])
        await ev(RUNC,['bulwark','cozy',1]);c2=await ev(MEAS)
        check('local co-op: player 2 gets the same max HP as player 1 (shared character rules)',c2['p2']==c2['hp']==mi['hp']+40,c2)
        await ev(RUNC,['miner','daily',0]);dm=await ev(MEAS);await ev(RUNC,['bulwark','daily',0]);db=await ev(MEAS);await ev(RUNC,['ranger','daily',0]);dr=await ev(MEAS)
        check('Daily Challenge: the characters work there like the others (Bulwark +40 HP, Ranger +2 bombs)',db['hp']==dm['hp']+40 and dr['bombs']==dm['bombs']+2,[dm,db,dr])
        await ev("()=>{__DH.setModeRaw('menu');__DH.META.sel.mode='cozy';__DH.META.sel.char='miner';__DH.META.sel.coop=0;localStorage.removeItem('deephold_save_dy')}")

        # ---- gem costumes: owned only through the shop wallet; the light trail
        r=await ev("""()=>{const D=__DH;D.META.skins.push('starfall');D.META.sel.skin='starfall';const a=D.wornSkin();D.META.skins=D.META.skins.filter(x=>x!=='starfall');
          D.SHOP.on=true;D.SHOP.owned=['starfall','phoenix','void','aurora','quartz','bastion','comet','circuit','aegis'];const b=(D.wornSkin()||{}).id;return{a,b}}""")
        check('a gem costume is never worn from an edited META, only when the shop wallet owns it',r['a'] is None and r['b']=='starfall',r)
        await ev(START,[907])
        TR="""(a)=>{const D=__DH;D.META.sel.skin=a[0];D.setLook(D.S.char);D.TRL.length=0;D.P.vx=a[1];D.P.vy=0;D.P.dead=false;let mx=0,t0=performance.now();for(let i=0;i<a[2];i++){D.P.vx=a[1];D.TRLt=performance.now()-16;D.drawTrail();mx=Math.max(mx,D.TRL.length)}
          return{n:D.TRL.length,mx,max:D.TRL_MAX,of:D.trailOf(D.P),ks:[...new Set(D.TRL.map(q=>q.k))]}}"""
        for id_,k in [('starfall','star'),('phoenix','fire'),('void','void')]:
            r=await ev(TR,[id_,160,60])
            check(f'{id_}: a moving wearer leaves a {k} trail, never more than the cap',r['of']==k and r['mx']>0 and r['mx']<=r['max'] and r['ks']==[k],r)
        r=await ev(TR,['starfall',0,40]);check('standing still: no new sparks',r['mx']==0,r)
        r=await ev(TR,['aurora',160,40]);check('an old Gem Suit has no trail',r['mx']==0 and r['of']=='',r)
        r=await ev(TR,['neon',160,40]);check('a shard costume has no trail',r['mx']==0,r)
        r=await ev("(tr)=>{const D=__DH,f=new Function('return '+tr)();const a=f(['phoenix',160,40]).mx;D.SET.rflash=true;const b=f(['phoenix',160,40]).mx;D.SET.rflash=false;return{a,b}}",TR)
        check('Reduce flashes: far fewer sparks',r['b']>0 and r['b']<r['a']*.6,r)
        r=await ev("""()=>{const D=__DH;const p2=D.mkP2();return D.trailOf(p2)}""")
        check('player 2 (own look, not the worn costume) gets no trail',r=='',r)
        # the real frame loop draws it without errors while the player walks
        await ev("()=>{const D=__DH;D.META.sel.skin='void';D.setLook(D.S.char);D.keys.arrowright=true}");await pg.wait_for_timeout(500)
        await ev("()=>{const D=__DH;D.keys.arrowright=false;D.keys.arrowleft=true}");await pg.wait_for_timeout(500);await ev("()=>{__DH.keys.arrowleft=false}")

        # ---- the old Gem Suits give nothing; an old save with the Bastion/Aegis bonus comes back to the exact base
        r=await ev("""()=>{const D=__DH,o={};for(const id of ['bastion','aegis','aurora','comet','circuit','quartz']){D.META.sel.skin=id;D.setModeRaw('menu');D.META.sel.mode='cozy';D.start(908,'m');D.setModeRaw('play');
          o[id]=[(D.wornSkin()||{}).id,['dmg','mine','hp','spd','tdmg','core'].map(k=>D.skinFx(k)).every(v=>v===1),D.P.maxHp,D.core.maxHp,D.S.skb.hp,D.S.skb.core]}D.setModeRaw('menu');return o}""")
        check('a worn Gem Suit gives no bonus (skinFx 1, base max HP and Core)',all(v[0]==k and v[1] and v[4]==0 and v[5]==0 and v[2]==r['aurora'][2] and v[3]==r['aurora'][3] for k,v in r.items()),r)
        r=await ev("""()=>{const D=__DH;D.META.sel.skin='bastion';D.META.sel.mode='cozy';D.start(909,'m');D.setModeRaw('menu');const b=[D.P.maxHp,D.core.maxHp];D.save();const d=JSON.parse(localStorage.getItem('deephold_save'));
          d.P.maxHp+=5;d.P.hp=d.P.maxHp;d.core.maxHp+=25;d.core.hp=d.core.maxHp;d.S.skb={hp:5,core:25};localStorage.setItem('deephold_save',JSON.stringify(d));D.load('cz');D.setModeRaw('play');const a=[D.P.maxHp,Math.round(D.P.hp),D.core.maxHp,Math.round(D.core.hp),D.S.skb.hp,D.S.skb.core];
          D.setModeRaw('menu');D.save();D.load('cz');const c=[D.P.maxHp,D.core.maxHp,D.S.skb.hp,D.S.skb.core];D.setModeRaw('menu');return{b,a,c}}""")
        check('an old save with the Bastion/Aegis bonus inside max health (+5 / +25, skb) loads at the exact base, and stays there',r['a']==[r['b'][0],r['b'][0],r['b'][1],r['b'][1],0,0] and r['c']==[r['b'][0],r['b'][1],0,0],r)
        await ev("()=>{const D=__DH;D.SHOP.on=false;D.SHOP.owned=[];D.META.sel.skin='classic';localStorage.removeItem('deephold_save')}")

        # ---- the new texts: every language, names translated except Indonesian
        r=await ev("""()=>{const D=__DH,bad=[];for(const lg of Object.keys(D.L)){for(const k of ['d_c_bulwark','d_c_ranger','gs_trail']){const v=D.L[lg][k];if(typeof v!=='string'||!v.trim())bad.push(lg+':'+k)}
          if(lg!=='en'&&lg!=='id')for(const k of ['n_c_bulwark','n_c_ranger','n_s_sunset','n_s_mint','n_s_copper','n_s_abyss','n_s_royal','n_s_neon','n_s_starfall','n_s_phoenix','n_s_void'])if(!D.L[lg][k])bad.push(lg+':'+k);
          for(const k in D.L[lg])if(/^gs_fx_/.test(k))bad.push(lg+':left '+k);const t=(D.L[lg].gs_sub||'')+(D.L[lg].gs_note||'');if(/5%|bonus|Bonus|ventaja|bônus|бонус|加成|ボーナス/.test(t))bad.push(lg+': bonus text')}return bad}""")
        check('new texts in all 8 languages, names translated (Indonesian keeps English), no bonus promised any more',r==[],r)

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
        # the Gem Suits tab with the shop on (prices, "Looks only · light trail" tags) in the longest languages
        for vw,vh in [(844,390),(1280,800)]:
          await pg.set_viewport_size({'width':vw,'height':vh})
          for lang in ['de','ru','ja']:
            await ev("(l)=>{__DH.setLang(l)}",lang);await ev(START,[904]);await pg.wait_for_timeout(300)
            r=await ev("""()=>{const D=__DH;D.SHOP.on=true;D.SHOP.gems=1200;D.SHOP.owned=['aurora'];D.setModeRaw('play');D.openSkins('gem');const sh=document.querySelector('#skins .sheet'),R=sh.getBoundingClientRect(),o=[];
              for(const e of sh.querySelectorAll('#skGem .card,#skGem .tags span,#skGem .ct,#skGem button,#skGem .cost')){if(e.offsetParent===null)continue;const r=e.getBoundingClientRect();if(r.right>R.right+1||r.left<R.left-1)o.push('out:'+(e.className||e.tagName)+':'+(e.innerText||'').slice(0,20));
                const c=e.closest('.card').getBoundingClientRect();if(r.right>c.right+1||r.left<c.left-1)o.push('card:'+(e.className||e.tagName)+':'+(e.innerText||'').slice(0,24));const fs=parseFloat(getComputedStyle(e).fontSize);if(e.innerText.trim()&&fs<9)o.push('small:'+fs)}
              const n=[...document.querySelectorAll('#skGem .gfx')].filter(e=>e.textContent===D.T('gs_trail')).length;D.closeSkins();D.SHOP.on=false;D.SHOP.owned=[];D.SHOP.gems=0;D.setModeRaw('menu');return{o,n}}""")
            check(f'Gem Suits tab with the shop on fits at {vw}x{vh} in {lang} (3 light-trail tags)',r['o']==[] and r['n']==3,r)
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
