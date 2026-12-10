import os,sys,pathlib,json
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# Characters & Costumes in the game (ALFA: "tambahkan ada fitur shop disini"): the Rift Lab's character, costume and Gem Suit
# cards on a screen that opens in a game, by day, from the HUD chip SKINS (key K, no pad button by default but remappable,
# a tap on the chip) or the pause menu. Costumes are worn at once; a character picked here is for the next game; Rift Shards
# are saved at once; Gem Suits go through the Gems shop (a note without Steam). By day and at night (the game waits), not in the tutorial, never for
# the online co-op guest. The cards are the Lab's (CHARS, SKINS).
# v1.8.2 shop content (ALFA's answers): Bulwark (100 shards: +40 max HP, Core +15%, 10% slower) and Ranger (120: turret range
# +15%, 2 extra bombs, weapon damage -10%), measured in a game and kept exact through save/load, local co-op player 2 and
# the Daily; 6 shard costumes (looks only); 3 exclusive gem costumes (400 gems, owned only through the shop wallet, light trail
# while moving, capped, fewer with Reduce flashes); the old Gem Suits give no bonus and an old save with the Bastion/Aegis
# bonus loads at the exact base health; everything fits in de/ru/ja at 844x390, 1280x800 and 1920x1080.
# v1.8.2 second set (ALFA's answers): 6 more characters (Medic 150, Demolisher 180, Cryo 200, Pyro 220, Marksman 250, Tinkerer
# 300), each effect measured in a game; 9 bonus costumes for Rift Shards (Rare 60 +3%, Epic 120 +5%, Legendary 220 +8% weapon
# damage while worn, never in the Daily/Weekly, never on paid suits); animated costume looks (SKFX) drawn without errors with
# and without reduced motion, capped, no measurable render cost; the screen also opens at night.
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
        check('K opens the screen (HUD hidden, game waits, shards shown, Characters tab first, no difficulty/upgrade cards)',r['mode']=='skins' and r['vis'] and r['hud'] and r['t']==t0 and r['sh']=='200' and r['cards']==12 and r['on']==['char'] and not r['diff'],r)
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

        # ---- day and night, not in the tutorial, never for the online guest; Peaceful has it
        # day and night (ALFA, v1.8.2): at night the chip shows, K opens the screen, the game waits, the pause menu has it
        r=await ev("""()=>{const D=__DH;D.startNight();D.setModeRaw('play');D.tick(1.2);D.hud();const c=!document.getElementById('skinChip').classList.contains('hidden');const n0=D.S.nightTotal;D.onPress('k');const m=D.mode;
          return{c,m,ph:D.S.phase,t:D.S.time,q:D.S.spawnQ.length,e:D.enemies.map(e=>Math.round(e.x)).join()}}""")
        await pg.wait_for_timeout(500)
        r2=await ev("""()=>{const D=__DH;const o={t:D.S.time,q:D.S.spawnQ.length,e:D.enemies.map(e=>Math.round(e.x)).join(),mode:D.mode};D.closeSkins();o.back=D.mode;D.setMode('paused');o.pb=!document.getElementById('pSkinBtn').classList.contains('hidden');D.setModeRaw('play');D.openShop();o.tab=!document.getElementById('shSkin').classList.contains('hidden');D.setModeRaw('menu');return o}""")
        check('at night: the chip shows and K opens the screen',r['c'] and r['m']=='skins' and r['ph']=='night',r)
        check('at night the game waits while the screen is open (time, spawns and monsters frozen)',r2['t']==r['t'] and r2['q']==r['q'] and r2['e']==r['e'] and r2['mode']=='skins',[r,r2])
        check('at night: closing returns to the game, the pause menu has the button, the Shop has the SKINS tab',r2['back']=='play' and r2['pb'] and r2['tab'],r2)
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
        r=await ev("""()=>{const D=__DH;return{ch:D.CHARS.map(c=>[c.id,c.cost]),sk:D.SKINS.filter(s=>(s.cost>0||s.gem)&&!s.rar).map(s=>[s.id,s.cost||0,s.gem||0,s.tr||'',s.n]),fx:D.SKINS.filter(s=>'fx' in s).map(s=>s.id),
          pals:D.SKINS.filter(s=>s.pal).map(s=>JSON.stringify(s.pal)),art:['bulwark','ranger'].every(k=>D.CHARSETS[k]&&D.CHARSETS[k].walk.length===4&&D.ICON['ch_'+k]),
          skart:['sunset','mint','copper','abyss','royal','neon','starfall','phoenix','void'].every(k=>D.SKINSETS[k]&&D.ICON['sk_'+k])}}""")
        check('Bulwark (100) and Ranger (120) appended to the characters',r['ch'][4:6]==[['bulwark',100],['ranger',120]] and r['ch'][:4]==[['miner',0],['engineer',40],['gunner',60],['scout',80]],r['ch'])
        want=[['sunset',20,0,'','Sunset Suit'],['mint',20,0,'','Mint Suit'],['copper',30,0,'','Copper Suit'],['abyss',30,0,'','Abyss Suit'],['royal',40,0,'','Royal Suit'],['neon',40,0,'','Neon Suit'],
              ['starfall',0,400,'star','Starfall Suit'],['phoenix',0,400,'fire','Phoenix Suit'],['void',0,400,'void','Void Suit']]
        check('6 shard costumes and 3 gem costumes (400) appended with ALFA\'s prices',r['sk'][-9:]==want,r['sk'][-9:])
        check('no suit has a bonus (fx) any more',r['fx']==[],r['fx'])
        check('every costume has its own palette, art and icon',len(set(r['pals']))==len(r['pals']) and r['art'] and r['skart'])
        r=await ev("""()=>{const D=__DH,cnt=c=>{const d=c.getContext('2d').getImageData(0,0,c.width,c.height).data;let n=0;for(let i=3;i<d.length;i+=4)if(d[i]>128)n++;return n};
          return{m:cnt(D.CHARSETS.miner.idle[0]),b:cnt(D.CHARSETS.bulwark.idle[0]),r:cnt(D.CHARSETS.ranger.idle[0]),s:cnt(D.CHARSETS.scout.idle[0])}}""")
        check('Bulwark and Ranger have their own silhouettes (more pixels than the Miner; v1.8.2 showcase: the Scout has its own too)',r['b']>r['m'] and r['r']>r['m'] and r['s']!=r['m'] and r['b']!=r['r'],r)

        # ---- buying them on this screen
        await ev(START,[905])
        r=await ev("""()=>{const D=__DH;D.META.shards=500;D.openSkins('char');const can=!document.querySelector('#skins [data-lab="c:bulwark"]').disabled;document.querySelector('#skins [data-lab="c:bulwark"]').click();
          document.querySelector('#skins [data-lab="c:ranger"]').click();const o={can,sh:D.META.shards,own:['bulwark','ranger'].every(c=>D.META.chars.includes(c)),sel:D.META.sel.char,cards:[...document.querySelectorAll('#skChar .ct')].map(e=>e.childNodes[0].textContent),
          d:[...document.querySelectorAll('#skChar .cd')].slice(4,6).map(e=>e.textContent)};
          D.skTabStep(1);for(const id of ['sunset','mint','copper','abyss','royal','neon'])document.querySelector('#skins [data-lab="s:'+id+'"]').click();
          o.sh2=D.META.shards;o.skins=['sunset','mint','copper','abyss','royal','neon'].every(k=>D.META.skins.includes(k));o.worn=(D.wornSkin()||{}).id;o.look=D.CHAR.idle[0]===(D.S.char==='miner'?D.SKINSETS.neon:D.SKINSETS['neon:'+D.S.char]).idle[0];D.closeSkins();return o}""")
        check('Bulwark and Ranger bought here for 100 + 120 shards, named and described on their cards',r['can'] and r['sh']==280 and r['own'] and r['sel']=='ranger' and r['cards'][4:6]==['Bulwark','Ranger'] and r['d']==[await ev("()=>__DH.T('d_c_bulwark')"),await ev("()=>__DH.T('d_c_ranger')")],r)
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

        # ==== v1.8.2 second set: 6 characters, 9 bonus costumes, animated looks ====
        NEWC=[['medic',150],['demolisher',180],['cryo',200],['pyro',220],['marksman',250],['tinkerer',300]]
        BON=[['tide',60,'rare',.03],['dusk',60,'rare',.03],['grove',60,'rare',.03],['storm',120,'epic',.05],['nebula',120,'epic',.05],['frostfire',120,'epic',.05],['riftlord',220,'legend',.08],['dawnbreak',220,'legend',.08],['celestial',220,'legend',.08]]
        r=await ev("""()=>{const D=__DH,cnt=c=>{const d=c.getContext('2d').getImageData(0,0,c.width,c.height).data;let n=0;for(let i=3;i<d.length;i+=4)if(d[i]>128)n++;return n};
          return{ch:D.CHARS.map(c=>[c.id,c.cost]),bon:D.SKINS.filter(s=>s.rar).map(s=>[s.id,s.cost,s.rar,s.wd]),paid:D.SKINS.filter(s=>(s.gem||s.bundle)&&(s.wd||s.rar)).length,old:D.SKINS.filter(s=>!s.rar&&s.wd).length,
            sil:['medic','demolisher','cryo','pyro','marksman','tinkerer'].map(k=>cnt(D.CHARSETS[k].idle[0])),m:cnt(D.CHARSETS.miner.idle[0]),icons:['medic','demolisher','cryo','pyro','marksman','tinkerer'].every(k=>D.ICON['ch_'+k]&&D.CHARSETS[k].walk.length===4),
            skart:['tide','dusk','grove','storm','nebula','frostfire','riftlord','dawnbreak','celestial'].every(k=>D.SKINSETS[k]&&D.ICON['sk_'+k]),fx:Object.keys(D.SKFX),pals:D.SKINS.filter(s=>s.pal).map(s=>JSON.stringify(s.pal))}}""")
        check('12 characters: the 6 new ones appended with ALFA\'s prices (old ones unchanged)',r['ch'][6:]==NEWC and len(r['ch'])==12 and r['ch'][:4]==[['miner',0],['engineer',40],['gunner',60],['scout',80]],r['ch'])
        check('9 bonus costumes for Rift Shards: Rare 60 +3%, Epic 120 +5%, Legendary 220 +8%',r['bon']==BON,r['bon'])
        check('no paid suit and no old costume carries a bonus',r['paid']==0 and r['old']==0,r)
        check('the 6 new characters have their own silhouettes (more pixels than the Miner, all different), art and icons',all(n>r['m'] for n in r['sil']) and len(set(r['sil']))>=5 and r['icons'],r['sil'])
        check('every bonus costume has its own palette, art, icon and animated look; Gem Suits and Prism get the shine',r['skart'] and len(set(r['pals']))==len(r['pals']) and all(b[0] in r['fx'] for b in BON) and all(k in r['fx'] for k in ['aurora','quartz','bastion','comet','circuit','aegis','prism','starfall','phoenix','void']),r['fx'])
        RUN2="""(a)=>{const D=__DH;D.setModeRaw('menu');for(const k of ['deephold_save','deephold_save_dy','deephold_save_wk','deephold_save_pc'])localStorage.removeItem(k);D.META.chars=D.CHARS.map(c=>c.id);D.META.sel.char=a[0];D.META.sel.skin=a[3]||'classic';
          if(a[3]&&!D.META.skins.includes(a[3]))D.META.skins.push(a[3]);D.META.sel.coop=a[2]?1:0;D.META.sel.mode=a[1];D.start(911,'m');D.S.tip=null;D.TQ.length=0;D.enemies.length=0;D.P.inv=1e9;D.setModeRaw('play');D.S.tip=null}"""
        MEAS2="""()=>{const D=__DH;return{hp:D.P.maxHp,php:D.P.hp,core:D.core.maxHp,w:D.wStat('blaster').dmg,rate:D.wStat('blaster').rate,crit:D.S.mods.crit,mine:D.S.mods.mine,bombs:D.S.bombs,tc:D.tCost('bolt'),tcf:D.tCost('frost'),tcm:D.tCost('mortar'),td:D.tStat({type:'bolt',lvl:1}).dmg,
          mods:JSON.stringify(D.S.mods),char:D.S.char}}"""
        X={}
        for ch in ['miner']+[c[0] for c in NEWC]:
            await ev(RUN2,[ch,'cozy',0]);X[ch]=await ev(MEAS2)
        mi=X['miner']
        def rat(a,b): return a/b if b else None
        # ---- Medic: players and the Core heal 1 HP/s; weapons -10%
        REG="""()=>{const D=__DH;D.P.hp=50;D.core.hp=300;if(D.P2){D.P2.hp=40}D.tick(60);return{p:D.P.hp,c:D.core.hp,p2:D.P2?D.P2.hp:null}}"""
        await ev(RUN2,['miner','cozy',0]);g0=await ev(REG)
        await ev(RUN2,['medic','cozy',0]);g1=await ev(REG)
        await ev(RUN2,['medic','cozy',1]);g2=await ev(REG)
        check('Medic: the player heals 1 HP/s more than the Miner and the Core 1 HP/s (the Miner\'s Core none)',g0['c']==300 and abs(g1['p']-g0['p']-2)<.05 and abs(g1['c']-302)<.05,[g0,g1])
        await ev(RUN2,['miner','cozy',1]);g3=await ev(REG)
        check('Medic: local co-op player 2 heals 1 HP/s more too',g2['p2'] is not None and g3['p2'] is not None and abs(g2['p2']-g3['p2']-2)<.05 and abs(g2['p']-g3['p']-2)<.05,[g3,g2])
        check('Medic: weapon damage x0.9, max HP and turrets unchanged',abs(X['medic']['w']/mi['w']-.9)<1e-9 and X['medic']['hp']==mi['hp'] and X['medic']['td']==mi['td'] and X['medic']['tc']==mi['tc'],X['medic'])
        # ---- Demolisher: bombs x1.5 on monsters, +1 bomb every dawn (night and Peaceful), digs 10% slower
        BOMB="""()=>{const D=__DH;const e=D.spawnAt('crawler',D.P.x+200,D.P.y+D.P.h);e.hp=e.maxHp=1e6;const h0=e.hp;D.bombBoom({x:e.x+e.w/2,y:e.y+e.h/2});const d=h0-e.hp;D.enemies.length=0;return d}"""
        DAWN="""()=>{const D=__DH;const b0=D.S.bombs;D.S.phase='night';D.endNight();const b1=D.S.bombs;D.setModeRaw('play');return b1-b0}"""
        await ev(RUN2,['miner','cozy',0]);bm=await ev(BOMB);dm=await ev(DAWN)
        await ev(RUN2,['demolisher','cozy',0]);bd=await ev(BOMB);dd=await ev(DAWN)
        check('Demolisher: bombs hit monsters 50% harder',bm>0 and abs(bd/bm-1.5)<1e-9,[bm,bd])
        check('Demolisher: +1 bomb at dawn (the Miner gets none)',dm==0 and dd==1,[dm,dd])
        await ev(RUN2,['demolisher','peace',0]);pd=await ev("()=>{const D=__DH;const b0=D.S.bombs;D.S.dawnT=0;D.peaceDawn();return D.S.bombs-b0}")
        check('Demolisher: +1 bomb on a Peaceful dawn too',pd==1,pd)
        check('Demolisher: digs 10% slower, weapons and HP unchanged',abs(X['demolisher']['mine']/mi['mine']-.9)<1e-9 and X['demolisher']['w']==mi['w'] and X['demolisher']['hp']==mi['hp'],X['demolisher'])
        # ---- Cryo slow and Pyro burn: a real shot into a monster
        HIT="""(rnd)=>{const D=__DH;D.enemies.length=0;D.bullets.length=0;const e=D.spawnAt('crawler',D.P.x+90,D.P.y+D.P.h);e.hp=e.maxHp=1e6;e.spd=0;D.P.face=1;D.P.aim=Math.atan2((e.y+e.h/2)-(D.P.y+16),(e.x+e.w/2)-(D.P.x+7));D.P.look=D.P.aim;
          D.P.fireCd=0;D.S.wi=0;D.P.tool=0;const R=Math.random;if(rnd!=null)Math.random=()=>rnd;let i=0;try{D.fire();const b=D.bullets[D.bullets.length-1];if(b){b.x=e.x-4;b.y=e.y+e.h/2;b.vx=600;b.vy=0}const h0=e.hp;
          while(i<30&&e.hp===h0){D.tick(1);i++}}finally{Math.random=R}
          const o={hit:1e6-e.hp,cs:e.cs||0,pb:e.pb||0,mul:D.slowMul(e)};const au=D.SET.auto;D.SET.auto=false;D.bullets.length=0;D.P.tool=1;const st=()=>{D.P.fireCd=99};st();const h1=e.hp;for(let k=0;k<30;k++){st();D.tick(1)}o.burn=h1-e.hp;o.mul2=D.slowMul(e);for(let k=0;k<36;k++){st();D.tick(1)}o.mul3=D.slowMul(e);o.pb3=e.pb||0;D.SET.auto=au;D.P.tool=0;D.P.fireCd=0;D.enemies.length=0;return o}"""
        await ev(RUN2,['miner','cozy',0]);hm=await ev(HIT,None)
        await ev(RUN2,['cryo','cozy',0]);hc=await ev(HIT,None)
        await ev(RUN2,['pyro','cozy',0]);hp_=await ev(HIT,None)
        check('a plain hit neither slows nor burns',hm['hit']>0 and hm['cs']==0 and hm['pb']==0 and hm['mul']==1 and hm['burn']==0,hm)
        check('Cryo: a weapon hit slows the monster 30% (speed x0.7) for 1.5 s',hc['cs']>1.4 and abs(hc['mul']-.7)<1e-9 and abs(hc['mul2']-.7)<1e-9 and hc['mul3']==1,hc)
        check('Cryo: weapon damage x0.85',abs(X['cryo']['w']/mi['w']-.85)<1e-9 and abs(hc['hit']/hm['hit']-.85)<1e-6,[hm['hit'],hc['hit']])
        check('Pyro: a weapon hit burns 3 damage per second for 2 s, then stops',hp_['pb']>1.9 and abs(hp_['burn']-3)<.1 and hp_['pb3']<=0,hp_)
        # a player's Rocket (explode() of a shell fired by fire()) slows / burns too; a turret blast (explode without the player flag) does not
        ROCK="""()=>{const D=__DH;D.enemies.length=0;D.shells.length=0;const e=D.spawnAt('crawler',D.P.x+120,D.P.y+D.P.h);e.hp=e.maxHp=1e6;e.spd=0;D.S.weapons=['blaster','rocket'];D.S.wi=1;D.P.tool=0;D.P.fireCd=0;
          D.P.aim=0;D.P.look=0;D.fire();const s=D.shells[D.shells.length-1];const ok=!!(s&&s.rocket);if(s){s.x=e.x+e.w/2;s.y=e.y+e.h/2;s.vx=0;s.vy=0;s.age=.05}D.tick(1);const o={ok,hit:1e6-e.hp,cs:e.cs||0,pb:e.pb||0};
          const f=D.spawnAt('crawler',D.P.x+300,D.P.y+D.P.h);f.hp=f.maxHp=1e6;D.explode(f.x+f.w/2,f.y+f.h/2,40,10,false);o.tcs=f.cs||0;o.tpb=f.pb||0;D.S.wi=0;D.enemies.length=0;D.shells.length=0;return o}"""
        await ev(RUN2,['cryo','cozy',0]);rc=await ev(ROCK)
        await ev(RUN2,['pyro','cozy',0]);rp=await ev(ROCK)
        check('Cryo / Pyro: a Rocket hit slows / burns as well; a non-player blast does neither',rc['ok'] and rc['hit']>0 and rc['cs']>1.4 and rp['pb']>1.9 and rc['tcs']==0 and rp['tpb']==0,[rc,rp])
        check('Pyro: -15 max HP (full), weapons unchanged',X['pyro']['hp']==mi['hp']-15 and X['pyro']['php']==X['pyro']['hp'] and X['pyro']['w']==mi['w'],X['pyro'])
        # ---- Marksman: +20% weapon damage, +10 points crit, 15% slower fire
        await ev(RUN2,['miner','cozy',0]);cm=await ev(HIT,.05)
        await ev(RUN2,['marksman','cozy',0]);ck=await ev(HIT,.05);ck0=await ev(HIT,.5)
        check('Marksman: weapon damage x1.2, fire rate x0.85, crit chance +10 points',abs(X['marksman']['w']/mi['w']-1.2)<1e-9 and abs(X['marksman']['rate']/mi['rate']-.85)<1e-9 and abs(X['marksman']['crit']-mi['crit']-.1)<1e-9,X['marksman'])
        check('Marksman: a roll of 5% crits (double damage) for him, not for the Miner; a roll of 50% does not',abs(ck['hit']/cm['hit']-2.4)<1e-6 and abs(ck0['hit']/cm['hit']-1.2)<1e-6,[cm['hit'],ck['hit'],ck0['hit']])
        # ---- Tinkerer: turrets 10% cheaper and 10% stronger, -20 max HP
        import math
        tk=X['tinkerer'];tcok=all(tk[q][k]==max(1,round(mi[q][k]*.9)) for q in ['tc','tcf','tcm'] for k in mi[q])
        check('Tinkerer: turret cost x0.9 (rounded) and turret damage x1.1',tcok and abs(tk['td']/mi['td']-1.1)<1e-9,[mi['tc'],tk['tc']])
        check('Tinkerer: a Frost Pylon (c:6 i:6) and a Rift Mortar (i:8 x:4) really cost less',sum(tk['tcf'].values())<sum(mi['tcf'].values()) and sum(tk['tcm'].values())<sum(mi['tcm'].values()) and tk['tcf']['c']==5,[mi['tcf'],tk['tcf'],mi['tcm'],tk['tcm']])
        check('Tinkerer: -20 max HP (full), weapons unchanged',X['tinkerer']['hp']==mi['hp']-20 and X['tinkerer']['php']==X['tinkerer']['hp'] and X['tinkerer']['w']==mi['w'],X['tinkerer'])
        await ev(RUN2,['tinkerer','cozy',0]);sc=await ev("()=>__DH.tStatHTML('bolt')");await ev(RUN2,['miner','cozy',0]);sc0=await ev("()=>__DH.tStatHTML('bolt')")
        check('Tinkerer: the Shop card shows the stronger turret',sc!=sc0)
        # ---- no stacking through save/load
        for ch in [c[0] for c in NEWC]:
            await ev(RUN2,[ch,'cozy',0]);a0=await ev(MEAS2);cyc=[]
            for i in range(2):
                await ev("()=>{const D=__DH;D.setModeRaw('menu');D.save();D.load('cz');D.setModeRaw('play')}");cyc.append(await ev(MEAS2))
            check(f'{ch}: 2 save/load cycles keep every number exact (no stacking)',all(c==a0 for c in cyc),[a0,cyc[-1]])

        # ---- bonus costumes: weapon damage while worn
        B={}
        for sk in ['classic','tide','storm','riftlord','neon']:
            await ev(RUN2,['miner','cozy',0,sk]);B[sk]=await ev("()=>{const D=__DH;D.P.fireCd=0;D.S.wi=0;D.P.tool=0;const n=D.bullets.length;D.fire();const b=D.bullets[n];return{w:D.wStat('blaster').dmg,shot:b?b.dmg:null,worn:(D.wornSkin()||{id:'classic'}).id,fx:D.netFx().s.dmg,card:D.wStatHTML?1:0}}")
        c0=B['classic']
        for sk,v in [('tide',1.03),('storm',1.05),('riftlord',1.08)]:
            check(f'{sk} worn: weapon damage x{v} (stat and a real shot), sent to the online guest',B[sk]['worn']==sk and abs(B[sk]['w']/c0['w']-v)<1e-9 and abs(B[sk]['shot']/c0['shot']-v)<1e-9 and abs(B[sk]['fx']-(v-1))<1e-9,[c0,B[sk]])
        check('an old shard costume (Neon) gives no bonus',B['neon']['worn']=='neon' and B['neon']['w']==c0['w'],B['neon'])
        r=await ev("""()=>{const D=__DH;D.SHOP.on=true;D.SHOP.owned=['aurora','phoenix','prism'];const o={};for(const id of ['aurora','phoenix','prism']){D.META.sel.skin=id;o[id]=[(D.wornSkin()||{}).id,D.skinFx('dmg'),D.skinV('dmg')]}D.SHOP.on=false;D.SHOP.owned=[];D.META.sel.skin='classic';return o}""")
        check('paid suits (Gem Suit, gem costume, bundle suit) give no bonus',all(v[0]==k and v[2]==0 for k,v in r.items()),r)
        for md in ['daily','weekly']:
            await ev(RUN2,['miner',md,0,'classic']);d0=await ev("()=>__DH.wStat('blaster').dmg")
            await ev(RUN2,['miner',md,0,'riftlord']);d1=await ev("()=>[__DH.wStat('blaster').dmg,__DH.skinV('dmg'),(__DH.wornSkin()||{}).id]")
            check(f'{md}: a Legendary costume gives no bonus there',d1[0]==d0 and d1[1]==0 and d1[2]=='riftlord',[d0,d1])
        await ev(RUN2,['miner','cozy',0,'classic'])
        r=await ev("""()=>{const D=__DH;D.META.shards=500;D.META.skins=D.META.skins.filter(x=>!['tide','storm','riftlord'].includes(x));D.saveMeta();D.openSkins('skin');const card=document.querySelector('#skins [data-lab="s:riftlord"]').closest('.card');
          const tag=card.querySelector('.rtag').textContent,cd=card.querySelector('.cd').textContent,cls=card.className;const w0=D.wStat('blaster').dmg;card.querySelector('[data-lab]').click();const m=JSON.parse(localStorage.getItem('deephold_meta'));
          const o={tag,cd,cls,sh:D.META.shards,saved:m.shards,own:m.skins.includes('riftlord'),sel:m.sel.skin,ratio:D.wStat('blaster').dmg/w0,want:D.F('sk_wd',{n:8}),wantT:D.T('sr_legend'),
            tiers:[...document.querySelectorAll('#skSkin .card.rar')].map(c=>c.className.match(/rar-(\\w+)/)[1]),old:[...document.querySelectorAll('#skSkin .card:not(.rar) .rtag')].length};D.closeSkins();return o}""")
        check('a Legendary costume card: tier tag, bonus line, animated tier frame',r['tag']==r['wantT'] and r['want'] in r['cd'] and 'rar-legend' in r['cls'] and r['tiers']==['rare']*3+['epic']*3+['legend']*3 and r['old']==0,r)
        check('buying it spends 220 shards, saves at once and the bonus works at once',r['sh']==280 and r['saved']==280 and r['own'] and r['sel']=='riftlord' and abs(r['ratio']-1.08)<1e-9,r)
        r=await ev("""()=>{const D=__DH;D.openLab();const n=document.querySelectorAll('#gridSkin .card.rar').length,g=document.querySelectorAll('#gridGem .card.gprem').length;D.setModeRaw('menu');return{n,g}}""")
        check('the Rift Lab shows the bonus costumes with their tier frames and the Gem Suits with the sheen',r['n']==9 and r['g']>=6,r)
        # ---- switching a bonus costume mid-night
        await ev(RUN2,['miner','cozy',0,'tide'])
        r=await ev("""()=>{const D=__DH;D.META.skins.push('storm');D.startNight();D.setModeRaw('play');const w0=D.wStat('blaster').dmg;D.openSkins('skin');document.querySelector('#skins [data-lab="s:storm"]').click();const w1=D.wStat('blaster').dmg;D.closeSkins();return{ph:D.S.phase,m:D.mode,r:w1/w0}}""")
        check('a bonus costume switched mid-night takes effect at once',r['ph']=='night' and r['m']=='play' and abs(r['r']-1.05/1.03)<1e-9,r)

        # ---- animated looks: every kind draws, capped, reduced motion, no page errors, no measurable render cost
        FX="""(a)=>{const D=__DH;D.setModeRaw('play');D.SHOP.on=true;D.SHOP.owned=['aurora','phoenix'];if(!D.META.skins.includes(a[0]))D.META.skins.push(a[0]);D.META.sel.skin=a[0];D.setLook(D.S.char);D.SET.rflash=!!a[1];D.SKP.length=0;D.P.dead=false;D.P.inv=0;
          D.P.vx=0;D.P.onGround=true;let mx=0;for(let i=0;i<240;i++){D.SKt=performance.now()-50;D.render();mx=Math.max(mx,D.SKP.length)}const k=(D.skfxOf(D.P)||{}).k||'';D.SET.rflash=false;D.SHOP.on=false;D.SHOP.owned=[];return{k,mx,max:D.SKP_MAX}}"""
        await ev(RUN2,['miner','cozy',0,'classic'])
        for sk,k in [('tide','glow'),('storm','orbit'),('riftlord','aura'),('aurora','shine'),('phoenix','shine'),('neon',''),('classic','')]:
            a=await ev(FX,[sk,0]);b2=await ev(FX,[sk,1])
            if k=='aura':
                check(f'{sk}: {k} look; runes rise while standing still, capped; fewer with Reduce flashes',a['k']==k and 0<a['mx']<=a['max'] and 0<b2['mx']<a['mx'],[a,b2])
            else:
                check(f'{sk}: look "{k or "none"}", no runes',a['k']==k and a['mx']==0 and b2['mx']==0,[a,b2])
        r=await ev("""()=>{const D=__DH;D.META.sel.skin='riftlord';D.setLook(D.S.char);D.TRL.length=0;let mx=0;for(let i=0;i<60;i++){D.P.vx=160;D.TRLt=performance.now()-16;D.drawTrail();mx=Math.max(mx,D.TRL.length)}return{of:D.trailOf(D.P),mx,max:D.TRL_MAX,p2:D.trailOf(D.mkP2()),fx2:D.skfxOf(D.mkP2())}}""")
        check('a Legendary costume leaves a light trail while moving (capped); player 2 with its own look gets none',r['of']=='a_riftlord' and 0<r['mx']<=r['max'] and r['p2']=='' and r['fx2'] is None,r)
        r=await ev("""()=>{const D=__DH;D.P.vx=0;D.META.sel.skin='riftlord';D.setLook(D.S.char);D.render();const T=()=>{const t=performance.now();for(let i=0;i<300;i++){D.drawSkinFx(0);D.drawSkinFx(1)}return(performance.now()-t)/300};
          T();const b=Math.min(T(),T(),T());D.SKP.length=0;const rt=()=>{const t=performance.now();for(let i=0;i<40;i++)D.render();return(performance.now()-t)/40};const f=Math.min(rt(),rt());D.META.sel.skin='classic';D.setLook(D.S.char);return{fx:b,frame:f}}""")
        check('a Legendary look costs a tiny part of a frame (both passes < 0.25 ms and < 5% of a render)',r['fx']<.25 and r['fx']<r['frame']*.05,r)
        # the real frame loop with the looks, walking and standing, both motion settings
        for rf in [False,True]:
            await ev("(rf)=>{const D=__DH;D.SET.rflash=rf;D.META.sel.skin='riftlord';D.setLook(D.S.char);D.keys.arrowright=true}",rf);await pg.wait_for_timeout(400)
            await ev("()=>{const D=__DH;D.keys.arrowright=false;D.META.sel.skin='storm';D.setLook(D.S.char)}");await pg.wait_for_timeout(400)
        await ev("()=>{const D=__DH;D.SET.rflash=false;D.META.sel.skin='classic';D.setLook(D.S.char);D.setModeRaw('menu')}")
        # ---- the new texts in every language (names translated except Indonesian, item names stay English in id)
        r=await ev("""()=>{const D=__DH,bad=[];const C=['medic','demolisher','cryo','pyro','marksman','tinkerer'],K=['tide','dusk','grove','storm','nebula','frostfire','riftlord','dawnbreak','celestial'];
          for(const lg of Object.keys(D.L)){for(const k of [...C.map(c=>'d_c_'+c),'sr_rare','sr_epic','sr_legend','sk_wd','l_skin_s']){const v=D.L[lg][k];if(typeof v!=='string'||!v.trim())bad.push(lg+':'+k)}
            if(!/\\{n\\}/.test(D.L[lg].sk_wd||''))bad.push(lg+':sk_wd {n}');
            if(lg!=='en'&&lg!=='id'){for(const k of [...C.map(c=>'n_c_'+c),...K.map(s=>'n_s_'+s)])if(!D.L[lg][k])bad.push(lg+':'+k);for(const k of [...C.map(c=>'d_c_'+c),'sk_wd','sr_legend'])if(D.L[lg][k]===D.L.en[k])bad.push(lg+':english '+k)}}return bad}""")
        check('second-set texts in all 8 languages and translated',r==[],r)
        # ---- the new texts: every language, names translated except Indonesian
        r=await ev("""()=>{const D=__DH,bad=[];for(const lg of Object.keys(D.L)){for(const k of ['d_c_bulwark','d_c_ranger','gs_trail']){const v=D.L[lg][k];if(typeof v!=='string'||!v.trim())bad.push(lg+':'+k)}
          if(lg!=='en'&&lg!=='id')for(const k of ['n_c_bulwark','n_c_ranger','n_s_sunset','n_s_mint','n_s_copper','n_s_abyss','n_s_royal','n_s_neon','n_s_starfall','n_s_phoenix','n_s_void'])if(!D.L[lg][k])bad.push(lg+':'+k);
          for(const k in D.L[lg])if(/^gs_fx_/.test(k))bad.push(lg+':left '+k);const t=(D.L[lg].gs_sub||'')+(D.L[lg].gs_note||'');if(/5%|bonus|Bonus|ventaja|bônus|бонус|加成|ボーナス/.test(t))bad.push(lg+': bonus text')}return bad}""")
        check('new texts in all 8 languages, names translated (Indonesian keeps English), no bonus promised any more',r==[],r)

        # ==== v1.8.2 hero showcase (ALFA: "they all look the same, so players have no reason to buy"): own sprites, portraits, roles, bars ====
        ALLC=['miner','engineer','gunner','scout','bulwark','ranger','medic','demolisher','cryo','pyro','marksman','tinkerer']
        r=await ev("""()=>{const D=__DH,mask=c=>{const d=c.getContext('2d').getImageData(0,0,c.width,c.height).data;let s='';for(let i=3;i<d.length;i+=4)s+=d[i]>128?1:0;return s},o={};
          for(const id of D.CHARS.map(c=>c.id)){const S2=D.CHARSETS[id];o[id]={m:mask(S2.idle[0]),w:[S2.idle[0].width,S2.idle[0].height],fr:S2.idle.length+'/'+S2.walk.length+'/'+(S2.jump?1:0),bl:!!S2.bl,
            walk:new Set(S2.walk.map(mask)).size}}
          o.tpl=Object.entries(D.HERO).every(([k,h])=>h.r.length===17&&h.r.every(x=>x.length===13)&&h.lg.length===4);o.sil=D.CH_SIL.slice();return o}""")
        masks=[r[k]['m'] for k in ALLC]
        check('every hero has its own outline in the same 13x22 frame and the same frames (idle 2, walk 4, jump), 17x13 templates',len(set(masks))==12 and all(r[k]['w']==[13,22] and r[k]['fr']=='2/4/1' and r[k]['walk']>=2 for k in ALLC) and r['tpl'] and r['sil']==ALLC[1:],{k:r[k]['fr'] for k in ALLC})
        r=await ev("""()=>{const D=__DH,mask=c=>{const d=c.getContext('2d').getImageData(0,0,c.width,c.height).data;let s='';for(let i=3;i<d.length;i+=4)s+=d[i]>128?1:0;return s},o={};
          D.META.skins.push('neon','celestial');for(const id of D.CHARS.map(c=>c.id)){D.META.sel.skin='neon';D.setLook(id);const a=mask(D.CHAR.idle[0]);const pal=D.CHAR.idle[0];D.META.sel.skin='celestial';D.setLook(id);
            o[id]={same:a===mask(D.CHARSETS[id].idle[0])&&mask(D.CHAR.idle[0])===a,diff:pal!==D.CHARSETS[id].idle[0]}}D.META.sel.skin='classic';D.setLook('miner');return o}""")
        check('a costume keeps each hero\'s outline (only the colours change)',all(v['same'] and v['diff'] for v in r.values()),r)
        # the display numbers (CHUI) mirror the real effects: measured in a game for every character
        CHM="""()=>{const D=__DH;return{hp:D.P.maxHp,core:D.core.maxHp,w:D.wStat('blaster').dmg,rate:D.wStat('blaster').rate,crit:D.S.mods.crit,spd:D.S.mods.spd||1,mine:D.S.mods.mine,fuel:D.S.fuelMax,bombs:D.S.bombs,
          tc:D.tCost('frost'),td:D.tStat({type:'bolt',lvl:1}).dmg,tr:D.tStat({type:'bolt',lvl:1}).range,bombd:D.S.mods.bombd||1,dawnB:D.S.mods.dawnB||0,cryo:!!D.S.mods.cryo,burn:!!D.S.mods.pburn,medic:D.S.mods.medic||0,free:!!D.S.freeBolt||D.turrets.some(t=>t.free),ui:D.CHUI[D.S.char].e}}"""
        M2={}
        for ch in ALLC:
            await ev(RUN2,[ch,'cozy',0]);M2[ch]=await ev(CHM)
        m0=M2['miner'];bad=[]
        for ch in ALLC:
            m=M2[ch];e=m['ui'];g=lambda k,d: e.get(k,d)
            if m['hp']-m0['hp']!=g('hp',0): bad.append(ch+':hp')
            if abs(m['core']/m0['core']-g('core',1))>.01: bad.append(ch+':core')
            if abs(m['w']/m0['w']-g('dmg',1))>1e-6: bad.append(ch+':dmg')
            if abs(m['rate']/m0['rate']-g('fire',1))>1e-6: bad.append(ch+':fire')
            if abs(m['crit']-m0['crit']-g('crit',0))>1e-6: bad.append(ch+':crit')
            if abs(m['spd']/m0['spd']-g('spd',1))>1e-6: bad.append(ch+':spd')
            if abs(m['mine']/m0['mine']-g('mine',1))>1e-6: bad.append(ch+':mine')
            if abs(m['fuel']/m0['fuel']-g('fuel',1))>1e-6: bad.append(ch+':fuel')
            if m['bombs']-m0['bombs']!=g('bombs',0): bad.append(ch+':bombs')
            if abs(m['td']/m0['td']-g('tdmg',1))>1e-6 or abs(m['tr']/m0['tr']-g('trng',1))>1e-6: bad.append(ch+':turret')
            if (sum(m['tc'].values())<sum(m0['tc'].values()))!=('tcost' in e): bad.append(ch+':tcost')
            if m['bombd']!=g('bombd',1) or m['dawnB']!=g('dawnB',0) or m['cryo']!=('slow' in e) or m['burn']!=('burn' in e) or (m['medic']>0)!=('regen' in e) or m['free']!=bool(e.get('free')): bad.append(ch+':special')
        check('the card numbers (CHUI) match every character\'s real effects, measured in a game',bad==[],bad)
        await ev("()=>{const D=__DH;D.setModeRaw('menu');D.META.sel.char='miner';localStorage.removeItem('deephold_save')}")
        # the Characters tab: portraits, roles, signature, bars, locked / selected, the preview panel
        await ev(START,[912])
        r=await ev("""()=>{const D=__DH;D.META.shards=0;D.META.chars=['miner','gunner','cryo'];D.META.sel.char='cryo';D.META.skins=['classic'];D.META.sel.skin='classic';D.openSkins('char');
          const cards=[...document.querySelectorAll('#skChar .card')],o={n:cards.length,ids:cards.map(c=>c.dataset.hcid)};
          o.sheets=cards.map(c=>c.querySelector('.hspr').style.backgroundImage);o.roles=cards.map(c=>c.querySelector('.role').textContent);o.wantR=o.ids.map(id=>D.T('ro_'+D.CHUI[id].ro));
          o.sig=cards.map(c=>c.querySelector('.hsig').textContent);o.wantS=o.ids.map(id=>D.T('sg_'+id));o.bars=cards.map(c=>c.querySelectorAll('.hbars .hb').length);
          o.vals=cards.map(c=>[...c.querySelectorAll('.hb')].map(b=>+b.dataset.v));o.want=o.ids.map(id=>{const s=D.chStats(id);return D.HSTATS.map(k=>+s[k].toFixed(3))});
          o.cls=cards.map(c=>[c.classList.contains('locked'),c.classList.contains('eq'),!!c.querySelector('.hpr'),!!c.querySelector('.hsel')]);
          o.minerBars=[...cards[0].querySelectorAll('.hb')].every(b=>b.classList.contains('eq'));o.up=cards.map(c=>c.querySelectorAll('.hb.up').length);
          const sp=getComputedStyle(cards[0].querySelector('.hspr'));o.anim=sp.animationName;o.ir=sp.imageRendering;o.big=cards[0].querySelector('.hspr').getBoundingClientRect().height;
          o.lockF=getComputedStyle(cards[1].querySelector('.hspr')).filter;o.ownF=getComputedStyle(cards[2].querySelector('.hspr')).filter;
          o.fx=cards.map(c=>[...c.querySelector('.hfx').classList].find(x=>x.startsWith('fx-')));
          const im=new Image();im.src=D.heroSheet('cryo');o.pv=document.querySelector('#skPv h4').textContent;return o}""")
        check('Characters tab: 12 cards, each with its own animated portrait sheet (the real sprite, pixelated, scaled up)',r['n']==12 and len(set(r['sheets']))==12 and all('data:image/png' in s for s in r['sheets']) and r['anim']=='pfIdle' and r['ir']=='pixelated' and r['big']>=80,[r['n'],r['anim'],r['ir'],r['big']])
        check('a role tag (12 different roles), the signature line and 6 stat bars on every card',r['roles']==r['wantR'] and len(set(r['roles']))==12 and r['sig']==r['wantS'] and r['bars']==[6]*12,[r['roles'],r['bars']])
        check('the bars are computed from the real effects (chStats); the Miner sits on the line, every other hero is better at something',r['vals']==r['want'] and r['minerBars'] and all(n>=1 for n in r['up'][1:]),r['up'])
        check('every hero has its own signature effect behind the portrait',len(set(r['fx']))==12,r['fx'])
        want=[[c not in ['miner','gunner','cryo'],c=='cryo',c not in ['miner','gunner','cryo'],c=='cryo'] for c in r['ids']]
        check('locked heroes: real colours dimmed and a price badge; the chosen one: teal ring and a check mark',r['cls']==want and 'brightness' in r['lockF'] and 'brightness' not in r['ownF'],[r['cls'],r['lockF'][:40]])
        check('the preview panel shows the chosen character first',r['pv']==await ev("()=>__DH.T('n_c_cryo')!=='n_c_cryo'?__DH.NM('n_c_cryo','Cryo'):'Cryo'"),r['pv'])
        r=await ev("""()=>{const D=__DH,o={};const card=document.querySelector('#skChar [data-hcid="pyro"]');card.dispatchEvent(new MouseEvent('mouseover',{bubbles:true}));o.hov=document.querySelector('#skPv h4').textContent;
          o.hovBars=document.querySelectorAll('#skPv .hbars.big .hb').length;o.hovRole=document.querySelector('#skPv .role').textContent;o.hovLock=document.querySelector('#skPv .pvwrap').classList.contains('locked');
          const items=D.padItems(),hc=items.filter(b=>b.dataset.hc).map(b=>b.dataset.hc);o.reach=hc;o.buyOff=[...document.querySelectorAll('#skChar [data-lab]')].filter(b=>b.disabled).length;
          const b=document.querySelector('#skChar [data-hc="tinkerer"]');D.padFocus(b);o.pad=document.querySelector('#skPv h4').textContent;b.click();o.hop=b.classList.contains('hop');o.mode=D.mode;o.sh=D.META.shards;o.own=D.META.chars.includes('tinkerer');
          D.padFocus(document.querySelector('#skChar [data-hc="miner"]'));D.padNav('r');o.nav=(document.activeElement.dataset||{}).hc||document.activeElement.dataset.lab;return o}""")
        check('hovering a card shows it large in the preview panel (name, role, 6 bars), even a locked one',r['hov']==await ev("()=>__DH.cName(__DH.CHARS.find(c=>c.id==='pyro'))") and r['hovBars']==6 and r['hovLock'],r)
        check('pad: every portrait is reachable (also locked heroes whose Unlock is greyed out), focus fills the panel, A on a portrait only previews',sorted(r['reach'])==sorted(ALLC) and r['buyOff']>=9 and r['pad']==await ev("()=>__DH.cName(__DH.CHARS.find(c=>c.id==='tinkerer'))") and r['hop'] and r['mode']=='skins' and r['sh']==0 and not r['own'] and r['nav'] in ('engineer','c:miner'),r)
        # the Costumes and Gem Suits tabs: the chosen character wearing each costume, tier looks animated in the card
        r=await ev("""()=>{const D=__DH;D.META.shards=500;D.SHOP.on=true;D.SHOP.owned=['aurora'];D.S.char='cryo';D.setLook('cryo');D.META.sel.char='gunner';D.renderSkins();D.skTabStep(1);const o={tab:D.skTab};const cards=[...document.querySelectorAll('#skSkin .card')];
          const sk=id=>D.SKINS.find(s=>s.id===id);o.n=cards.length;o.use=cards.every(c=>{const s=sk(c.dataset.hsid);return c.querySelector('.hspr').style.backgroundImage.includes(D.heroSheet('cryo',s.pal?s:null))});
          o.notMiner=cards.every(c=>{const s=sk(c.dataset.hsid);return !c.querySelector('.hspr').style.backgroundImage.includes(D.heroSheet('miner',s.pal?s:null))});
          o.fx=cards.map(c=>[c.dataset.hsid,[...c.querySelector('.hfx').classList].find(x=>x.startsWith('fx-'))]);
          o.glow=getComputedStyle(document.querySelector('#skSkin [data-hsid="tide"] .hspr')).filter;o.orb=getComputedStyle(document.querySelector('#skSkin [data-hsid="storm"] .hfx'),'::after').animationName;
          document.querySelector('#skSkin [data-hsid="riftlord"]').dispatchEvent(new MouseEvent('mouseover',{bubbles:true}));o.pv=document.querySelector('#skPv h4').textContent;o.pvTag=!!document.querySelector('#skPv .rtag');o.pvOn=document.querySelector('#skPv .pvl').textContent;
          o.pvImg=document.querySelector('#skPv .hspr').style.backgroundImage.includes(D.heroSheet('cryo',sk('riftlord')));
          D.skTabStep(1);const g=[...document.querySelectorAll('#skGem .card')];o.g=g.length&&g.every(c=>{const s=sk(c.dataset.hsid);return c.querySelector('.hspr').style.backgroundImage.includes(D.heroSheet('cryo',s,!!s.tr))});o.walk=g.filter(c=>c.querySelector('.hpor').classList.contains('wk')).map(c=>c.dataset.hsid);
          o.rib=g.every(c=>!!c.querySelector('.grib'));o.frame=getComputedStyle(g[0]).backgroundImage.includes('linear-gradient');o.trail=parseFloat(getComputedStyle(document.querySelector('#skGem [data-hsid="phoenix"] .hfx'),'::before').width);
          o.gfx=g.map(c=>[...c.querySelector('.hfx').classList].find(x=>x.startsWith('fx-')));o.gpv=document.querySelector('#skPv h4').textContent;D.SHOP.on=false;D.SHOP.owned=[];D.closeSkins();return o}""")
        check('Costumes tab: every costume card shows the character being played (Cryo, while the Gunner is picked for the next game) wearing it, not the Miner',r['tab']=='skin' and r['n']>=20 and r['use'] and r['notMiner'],r['n'])
        fx=dict(r['fx'])
        check('bonus costumes show their look in the card: Rare glow, Epic orbit, Legendary aura (SKFX colours)',all(fx[k]=='fx-sk-glow' for k in ['tide','dusk','grove']) and all(fx[k]=='fx-sk-orbit' for k in ['storm','nebula','frostfire']) and all(fx[k]=='fx-sk-aura' for k in ['riftlord','dawnbreak','celestial']) and 'drop-shadow' in r['glow'] and r['orb']=='fxOrbit',[fx,r['orb']])
        check('the preview panel shows a costume on the chosen character with its tier tag',r['pv']==await ev("()=>__DH.NM('n_s_riftlord','Riftlord Suit')") and r['pvTag'] and r['pvImg'] and r['pvOn']==await ev("()=>__DH.F('sk_pv',{n:__DH.cName(__DH.CHARS.find(c=>c.id==='cryo'))})"),r)
        check('Gem Suits tab: premium frame and Gem Suit ribbon on every card; light-trail suits walk with a trail streak behind them',r['rib'] and r['frame'] and sorted(r['walk'])==['phoenix','starfall','void'] and r['trail']>40,[r['walk'],r['rib'],r['frame'],r['trail']])
        check('Gem Suits tab: the played character in each suit, shine or light-trail look',r['g'] and set(r['gfx'])<={'fx-sk-shine','fx-sk-tr-star','fx-sk-tr-fire','fx-sk-tr-void'} and 'fx-sk-tr-fire' in r['gfx'] and bool(r['gpv']),r['gfx'])
        r=await ev("""()=>{const D=__DH;D.META.chars=['miner'];D.META.sel.char='medic';D.S.char='pyro';D.setLook('pyro');D.openSkins('skin');const s=D.SKINS.find(x=>x.id==='ember');const ok=document.querySelector('#skSkin [data-hsid="ember"] .hspr').style.backgroundImage.includes(D.heroSheet('pyro',s));
          const look=D.CHAR.idle[0].toDataURL()===D.skinSet(s,'pyro').idle[0].toDataURL();D.closeSkins();D.setModeRaw('menu');D.renderLab();const lab=document.querySelector('#gridSkin [data-hsid="ember"] .hspr').style.backgroundImage.includes(D.heroSheet('miner',s));D.META.sel.char='miner';return {ok,lab}}""")
        check('in a game the costume previews show the character being played (Pyro), not the one picked for the next game; the Rift Lab shows the picked character, the Miner when it is not owned',r['ok'] and r['lab'],r)
        # Rift Lab: the same cards
        r=await ev("""()=>{const D=__DH;D.setModeRaw('menu');D.openLab();const o={c:document.querySelectorAll('#gridChar .hcard .hspr').length,s:document.querySelectorAll('#gridSkin .hcard .hspr').length,g:document.querySelectorAll('#gridGem .hcard .hspr').length,
          bars:document.querySelectorAll('#gridChar .hbars').length};const b=document.querySelector('#gridChar [data-hc="pyro"]');b.click();o.hop=b.classList.contains('hop');o.mode=D.mode;D.setModeRaw('menu');return o}""")
        check('the Rift Lab shows the same hero cards (portraits, bars) and costume previews; a portrait tap only hops',r['c']==12 and r['bars']==12 and r['s']>=20 and r['g']>=6 and r['hop'] and r['mode']=='lab',r)
        # polish (v1.8.2 review): Lab portraits are not pad stops, one state marker per card, gear tint, dark-suit rim, particles reset, bars transform-only
        r=await ev("""()=>{const D=__DH,o={};D.setModeRaw('menu');D.openLab();o.labStops=D.padItems().filter(b=>b.dataset.hc||b.dataset.hs).length;o.labSpan=document.querySelector('#gridChar .hpor').tagName;D.setModeRaw('menu');
          D.META.chars=['miner','cryo'];D.META.sel.char='cryo';D.META.skins=['classic'];D.setModeRaw('play');D.openSkins('char');const sel=document.querySelector('#skChar [data-hcid="cryo"]'),lk=document.querySelector('#skChar [data-hcid="pyro"]');
          o.selTag=sel.querySelector('.ct em').textContent;o.lockCost=lk.querySelector('.cf .cost').textContent.trim();o.lockBadge=!!lk.querySelector('.hpr');o.stops=D.padItems().filter(b=>b.dataset.hc).length;
          D.setSkTab('skin');o.dk=['shadow','abyss','royal'].filter(id=>document.querySelector('#skSkin [data-hsid="'+id+'"]').classList.contains('dk'));o.dkF=getComputedStyle(document.querySelector('#skSkin [data-hsid="shadow"] .hspr')).filter;
          o.sw=document.querySelectorAll('#skSkin [data-hsid="ember"] .sw i').length;o.same=[...document.querySelectorAll('#skSkin .cd')].filter(e=>e.textContent===D.T('d_skin')).length;D.closeSkins();
          const px=(c,x,y)=>{const d=c.getContext('2d').getImageData(x,y,1,1).data;return '#'+[d[0],d[1],d[2]].map(v=>v.toString(16).padStart(2,'0')).join('')};const sk=id=>D.SKINS.find(s=>s.id===id);
          o.crown=['ember','glacier','moss'].map(id=>px(D.skinSet(sk(id),'cryo').idle[0],4,0));o.want=['ember','glacier','moss'].map(id=>sk(id).pal['#b8aaff']);o.crown0=px(D.CHARSETS.cryo.idle[0],4,0);
          D.HFX.push({x:1,y:1,t:1});D.setModeRaw('menu');D.META.sel.mode='cozy';D.start(918,'m');o.hfx=D.HFX.length;D.setModeRaw('menu');
          let kf='';for(const ss of document.styleSheets){try{for(const r of ss.cssRules)if(r.name==='hbIn')kf=r.cssText}catch(e){}}o.kf=kf;return o}""")
        check('Rift Lab: the portraits are not pad stops (the D-pad goes card to card); Characters & Costumes keeps them for the preview',r['labStops']==0 and r['labSpan']=='SPAN' and r['stops']==12,r)
        check('one state marker per card: the selected card has the ring and check only (no tag), a locked card shows its price only on the badge',r['selTag']=='' and r['lockCost']=='' and r['lockBadge'],r)
        check('a costume tints the hero\'s signature gear too (the Cryo\'s crown takes the costume\'s light colour)',r['crown']==r['want'] and len(set(r['crown']+[r['crown0']]))==4,[r['crown'],r['crown0']])
        check('very dark suits get a light rim; costume cards show colour swatches instead of the repeated line',r['dk']==['shadow'] and 'drop-shadow' in r['dkF'] and r['sw']==3 and r['same']==0,r)
        check('hero particles are cleared when a new game starts; stat bars grow with transform only',r['hfx']==0 and 'scaleX' in r['kf'] and 'width' not in r['kf'],[r['hfx'],r['kf']])
        # reduced motion and Reduce flashes stop the portrait and effect animations
        await pg.emulate_media(reduced_motion='reduce')
        await ev(START,[913])
        r=await ev("""()=>{const D=__DH;D.openSkins('char');const sp=getComputedStyle(document.querySelector('#skChar .hspr')),fx=getComputedStyle(document.querySelector('#skChar [data-hcid="cryo"] .hfx'),'::before');const o={a:sp.animationName,fd:parseFloat(fx.animationDuration)};D.closeSkins();return o}""")
        await pg.emulate_media(reduced_motion='no-preference')
        check('reduced motion: the portrait stands still, effect layers do not run',r['a']=='none' and r['fd']<.01,r)
        r=await ev("""()=>{const D=__DH;D.SET.rflash=true;D.applyA11y&&D.applyA11y();document.documentElement.classList.add('rflash');D.openSkins('char');const sp=getComputedStyle(document.querySelector('#skChar .hspr')),fx=getComputedStyle(document.querySelector('#skChar [data-hcid="pyro"] .hfx'),'::before');
          const o={a:sp.animationName,f:fx.animationName};D.closeSkins();D.SET.rflash=false;D.applyA11y&&D.applyA11y();return o}""")
        check('Reduce flashes: no portrait or effect animation',r['a']=='none' and r['f']=='none',r)
        # in the game: a faint signature effect per hero, capped, fewer with Reduce flashes, none for the Miner or the online partner, cheap
        HF="""(a)=>{const D=__DH;D.SET.rflash=!!a[1];D.S.char=a[0];D.setLook(a[0]);D.P.hp=D.P.maxHp*.5;D.P.dead=false;D.P.inv=0;D.P.vx=a[2]||0;D.P.onGround=true;D.HFX.length=0;let mx=0;
          for(let i=0;i<180;i++){D.HFXt=performance.now()-40;D.P.vx=a[2]||0;D.render();mx=Math.max(mx,D.HFX.length)}D.SET.rflash=false;return{mx,max:D.HFX_MAX,of:D.heroOf(D.P)}}"""
        await ev(RUN2,['miner','cozy',0])
        R={}
        for ch in ['cryo','pyro','medic','demolisher','engineer','ranger','miner']:
            R[ch]=[await ev(HF,[ch,0]),await ev(HF,[ch,1])]
        R['scout']=[await ev(HF,['scout',0,200]),await ev(HF,['scout',1,200])];R['scout0']=await ev(HF,['scout',0,0])
        check('in the game: Cryo, Pyro, Medic, Demolisher, Engineer, Ranger and a running Scout emit their particles, never more than the cap',all(0<R[k][0]['mx']<=R[k][0]['max'] for k in ['cryo','pyro','medic','demolisher','scout']) and R['scout0']['mx']==0,{k:R[k][0]['mx'] for k in R if k!='scout0'})
        check('Reduce flashes: far fewer particles',all(R[k][1]['mx']<R[k][0]['mx'] for k in ['cryo','pyro','medic','scout']),{k:[R[k][0]['mx'],R[k][1]['mx']] for k in ['cryo','pyro','medic','scout']})
        check('the Miner has no extra effect',R['miner'][0]['mx']==0 and R['miner'][0]['of']=='',R['miner'])
        r=await ev("""()=>{const D=__DH;const q=D.mkP2();q.net=2;return D.heroOf(q)}""")
        check('the online partner (not synced) gets no hero effect',r=='',r)
        r=await ev("""()=>{const D=__DH;D.S.char='pyro';D.setLook('pyro');D.P.vx=0;D.render();const T=()=>{const t=performance.now();for(let i=0;i<300;i++){D.HFXt=performance.now()-16;D.drawHeroFx(0);D.drawHeroFx(1)}return(performance.now()-t)/300};
          T();const b=Math.min(T(),T(),T());const rt=()=>{const t=performance.now();for(let i=0;i<40;i++)D.render();return(performance.now()-t)/40};const f=Math.min(rt(),rt());D.S.char='miner';D.setLook('miner');return{fx:b,frame:f}}""")
        check('a hero effect costs a tiny part of a frame (< 0.15 ms and < 4% of a render)',r['fx']<.15 and r['fx']<r['frame']*.04,r)
        for rf in [False,True]:
            await ev("(rf)=>{const D=__DH;D.SET.rflash=rf;D.S.char='cryo';D.setLook('cryo');D.keys.arrowright=true}",rf);await pg.wait_for_timeout(350)
            await ev("()=>{const D=__DH;D.keys.arrowright=false;D.S.char='medic';D.setLook('medic');D.P.hp=20}");await pg.wait_for_timeout(350)
        await ev("()=>{const D=__DH;D.SET.rflash=false;D.S.char='miner';D.setLook('miner');D.setModeRaw('menu')}")
        # the new texts: every language, translated
        r=await ev("""()=>{const D=__DH,bad=[],K=[...Object.values(D.CHUI).map(u=>'ro_'+u.ro),...D.CHARS.map(c=>'sg_'+c.id),...D.HSTATS.map(k=>'hs_'+k),'hs_sig','sk_pv'];
          for(const lg of Object.keys(D.L)){for(const k of K){const v=D.L[lg][k];if(typeof v!=='string'||!v.trim())bad.push(lg+':'+k)}if(!/\\{n\\}/.test(D.L[lg].sk_pv||''))bad.push(lg+':sk_pv {n}');
            if(lg!=='en')for(const k of [...D.CHARS.map(c=>'sg_'+c.id),'hs_hp','hs_dmg','hs_sig','sk_pv'])if(D.L[lg][k]===D.L.en[k])bad.push(lg+':english '+k)}return bad}""")
        check('showcase texts (roles, signatures, stat names, preview) in all 8 languages and translated',r==[],r)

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
                for(const e of sh.querySelectorAll('button,h2,p,.ct,.cd,.shint,.stab span,.chip,.role,.hsig,.hb span,.pvb h4,.pvl,.pvs,.rtag,.hpr')){if(e.offsetParent===null)continue;const r=e.getBoundingClientRect();if(r.right>R.right+1||r.left<R.left-1)o.push('out:'+(e.id||e.className||e.tagName)+':'+(e.innerText||'').slice(0,20));
                  if(e.scrollWidth>e.clientWidth+2&&getComputedStyle(e).overflow!=='hidden'&&e.matches('button'))o.push('clip:'+(e.innerText||'').slice(0,20));
                  const fs=parseFloat(getComputedStyle(e).fontSize);if(e.innerText.trim()&&fs<9)o.push('small:'+fs+':'+(e.innerText||'').slice(0,12));
                  const cd=e.closest('.card,.pvwrap');if(cd&&e.matches('.role,.hsig,.hb span,.ct,.rtag,.pvb h4')){const c=cd.getBoundingClientRect();if(r.right>c.right+1||r.left<c.left-1)o.push('card:'+(e.className||e.tagName)+':'+(e.innerText||'').slice(0,20))}}
                if(D.LANG!=='en'&&innerWidth<1900)for(const e of sh.querySelectorAll('.spane.on .hb span,.spane.on .role,#skPv .hb span,#skPv .role,#skPv .pvl,.grib')){if(e.offsetParent!==null&&e.scrollWidth>e.clientWidth+1)o.push('cut:'+(e.className||e.tagName)+':'+e.innerText.slice(0,16))}
                const pv=sh.querySelector('#skPv .pvwrap');if(!pv||pv.offsetParent===null)o.push('no preview panel');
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
