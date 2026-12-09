import os,sys,pathlib,datetime
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# Curses and the Weekly Challenge (v1.5): the six curses and their effects, the Rift Shard bonus (sum, cap, paid with
# the save), curses saved with the game and only in Challenge / Weekly, the curse toggles in the mode picker (mouse,
# gamepad, touch), the HUD badge and pause line, the Weekly world and curses fixed for the ISO week, the Weekly save
# slot, its best score, its expiry, and the two new achievements.
START="""(a)=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode=a[0];D.META.sel.curses=a[1];D.start();D.setModeRaw('play');D.S.tip=null;return {curses:D.S.curses,core:D.core.maxHp}}"""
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
        async def fresh(meta=None):
            await ev("()=>{if(window.__DH)__DH.setModeRaw('menu')}")
            await ev("(m)=>{localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_set',JSON.stringify({lang:'en'}));localStorage.setItem('deephold_meta',JSON.stringify(m))}",meta or {'shards':0})
            await pg.reload();await pg.wait_for_timeout(500)
        await pg.goto(GAME);await pg.wait_for_timeout(300);await fresh()
        ALL=['glass','swarm','dark','hide','norep','frenzy']

        # ---- the table: six curses, bonuses add up, capped at +100%
        t=await ev("()=>{const D=__DH;return {ids:D.CURSES.map(c=>c.id),sh:D.CURSES.map(c=>c.sh),none:D.curseBonus([]),glass:D.curseBonus(['glass']),three:D.curseBonus(['glass','swarm','dark']),all:D.curseBonus(D.CURSES.map(c=>c.id)),junk:D.curseBonus(['nope','glass','glass'])}}")
        check('six curses: Glass Core, Swarm, Darkness, Thick Hide, No Repairs, Frenzy',t['ids']==ALL,t['ids'])
        check('shard bonuses +20/+25/+15/+25/+15/+20%',t['sh']==[.2,.25,.15,.25,.15,.2],t['sh'])
        check('bonuses add up (none 0, Glass Core +20%, three curses +60%)',t['none']==0 and t['glass']==.2 and t['three']==.6,t)
        check('all six curses are capped at +100%',t['all']==1,t['all'])
        check('unknown or doubled curse ids do not count',t['junk']==.2,t['junk'])

        # ---- each curse's effect
        base=await ev(START,['challenge',[]])
        g=await ev(START,['challenge',['glass']])
        check('no curses: a Challenge game has none',base['curses']==[] and base['core']==500,base)
        check('Glass Core: the Core starts with 40% less max HP',g['curses']==['glass'] and g['core']==300 and await ev("()=>__DH.core.hp")==300,g)
        sw=await ev("""()=>{const D=__DH,o={};const tot=w=>Object.keys(w).reduce((a,k)=>a+w[k],0);
          D.setModeRaw('menu');D.META.sel.curses=[];D.start();D.S.day=3;D.startNight(false);o.plain=D.S.nightTotal;o.want0=tot(D.waveFor(3));
          D.setModeRaw('menu');D.META.sel.curses=['swarm'];D.start();D.S.day=3;D.startNight(false);o.swarm=D.S.nightTotal;
          const w=D.waveFor(3),c=D.curseWave(w);o.want=Object.keys(w).reduce((a,k)=>a+(w[k]>0?Math.ceil(w[k]*1.25):0),0);o.types=Object.keys(w).every(k=>c[k]===(w[k]>0?Math.ceil(w[k]*1.25):0));
          const b5=D.curseWave(D.waveFor(5));o.boss=b5.titan;o.wave3=D.waveFor(3).crawler;D.setModeRaw('menu');return o}""")
        check('Swarm: 25% more monsters of each kind, rounded up per kind',sw['plain']==sw['want0'] and sw['swarm']==sw['want'] and sw['types'] and sw['swarm']>sw['plain'],sw)
        check('Swarm: bosses stay one, and waveFor() itself is unchanged',sw['boss']==1 and sw['wave3']==14,sw)
        lr=await ev("""()=>{const D=__DH;D.META.sel.curses=[];D.start();const a=D.playerLightR();D.setModeRaw('menu');D.META.sel.curses=['dark'];D.start();const b=D.playerLightR();D.setModeRaw('menu');return [a,b]}""")
        check('Darkness: the player\'s light reaches 35% less far',abs(lr[1]/lr[0]-.65)<1e-9 and lr[0]==150,lr)
        hs=await ev("""()=>{const D=__DH,one=c=>{D.setModeRaw('menu');D.META.sel.curses=c;D.start();D.S.day=4;const e=D.spawnAt('crawler',D.core.x+400,D.core.y);const o={hp:e.hp,spd:e.spd};D.enemies.length=0;return o};
          const a=one([]),h=one(['hide']),f=one(['frenzy']),both=one(['hide','frenzy']);D.setModeRaw('menu');return {a,h,f,both,base:D.EDEF.crawler.spd}}""")
        check('Thick Hide: monsters have 25% more HP',abs(hs['h']['hp']/hs['a']['hp']-1.25)<1e-9 and hs['h']['spd']==hs['a']['spd'],hs)
        check('Frenzy: monsters move 15% faster',abs(hs['f']['spd']/hs['base']-1.15)<1e-9 and hs['a']['spd']==hs['base'] and hs['f']['hp']==hs['a']['hp'],hs)
        check('curses stack (Thick Hide + Frenzy)',abs(hs['both']['hp']/hs['a']['hp']-1.25)<1e-9 and abs(hs['both']['spd']/hs['base']-1.15)<1e-9,hs['both'])
        nr=await ev("""()=>{const D=__DH,run=c=>{D.setModeRaw('menu');D.META.sel.curses=c;D.start();D.setModeRaw('play');D.S.ore.c=99;D.core.hp=100;D.openShop();
          const card=!!document.querySelector('#gridUp [data-buy="u:repair"]'),other=!!document.querySelector('#gridUp [data-buy="u:plate"]');D.buy('u:repair');const o={card,other,hp:D.core.hp,c:D.S.ore.c};D.setModeRaw('play');return o};
          const a=run([]),n=run(['norep']);D.setModeRaw('menu');return {a,n}}""")
        check('No Repairs: the Shop does not sell Repair Core',nr['n']['card']==False and nr['n']['other'] and nr['n']['hp']==100 and nr['n']['c']==99,nr['n'])
        check('without No Repairs the Shop sells Repair Core as before',nr['a']['card'] and nr['a']['hp']>100 and nr['a']['c']==91,nr['a'])

        # ---- curses only in Challenge (and the Weekly): never in Cozy, Peaceful or the Daily
        modes=await ev("""(all)=>{const D=__DH,o={};for(const m of ['cozy','peace','daily']){D.setModeRaw('menu');D.META.sel.mode=m;D.META.sel.curses=all;D.start();o[m]={c:D.S.curses,core:D.core.maxHp,w:D.curseWave(D.waveFor(3)).crawler,l:D.playerLightR()}}D.setModeRaw('menu');D.META.sel.mode='challenge';return o}""",ALL)
        check('curses are not applied in Cozy, Peaceful or the Daily',all(modes[m]['c']==[] and modes[m]['core']==500 and modes[m]['w']==14 and modes[m]['l']==150 for m in modes),modes)

        # ---- shard bonus: paid wherever Challenge pays, and saved in the same step
        sh=await ev("""()=>{const D=__DH,o={};D.setModeRaw('menu');D.META.sel.mode='challenge';D.META.sel.curses=['glass','swarm'];D.start();
          D.S.day=6;D.S.kills=40;D.S.awN=0;D.S.awK=0;D.S.awB=0;o.cursed=D.calcShards(false);D.S.curses=[];D.S.awN=0;D.S.awK=0;D.S.awB=0;o.plain=D.calcShards(false);
          D.S.curses=D.CURSES.map(c=>c.id);D.S.awN=0;D.S.awK=0;D.S.awB=0;o.capped=D.calcShards(false);D.setModeRaw('menu');return o}""")
        check('the curse bonus multiplies the shards a game pays (+45% for Glass Core + Swarm)',sh['plain']==19 and sh['cursed']==28,sh)
        check('the bonus is capped at +100% (double)',sh['capped']==38,sh)
        await fresh()
        win=await ev("""()=>{const D=__DH;D.META.sel.mode='challenge';D.META.sel.curses=['glass','swarm','dark'];D.start();D.S.day=10;D.S.kills=100;D.S.phase='night';D.S.spawnQ=[];D.enemies.length=0;
          const s0=D.META.shards;D.endNight();const s=D.readSave('ch');return {mode:D.mode,paid:D.META.shards-s0,awN:s&&s.S.awN,curses:s&&s.S.curses,ach:!!D.META.ach.cursed3,txt:document.getElementById('winShards').textContent}}""")
        check('a cursed win pays (30+10+25) × 1.6 and saves at once',win['mode']=='win' and win['paid']==104 and win['awN']==10 and win['curses']==['glass','swarm','dark'],win)
        check('the win screen names the curse bonus','+60%' in win['txt'],win['txt'])
        check('Curse Breaker: win a Challenge game with 3 or more curses',win['ach'],win)
        await ev("()=>__DH.setModeRaw('menu')");await pg.reload();await pg.wait_for_timeout(500)
        rl=await ev("()=>{const D=__DH,s0=D.META.shards;D.cont('ch');if(D.mode==='perk')D.pickPerk(0);return {same:D.META.shards===s0,endless:D.S.endless,curses:D.S.curses}}")
        check('after a reload the cursed win is not paid again and keeps its curses',rl['same'] and rl['endless'] and rl['curses']==['glass','swarm','dark'],rl)
        await fresh()
        w2=await ev("""()=>{const D=__DH;D.META.sel.mode='challenge';D.META.sel.curses=['glass','swarm'];D.start();D.S.day=10;D.S.phase='night';D.S.spawnQ=[];D.enemies.length=0;D.endNight();return !!D.META.ach.cursed3}""")
        check('a win with 2 curses does not give Curse Breaker',w2==False)
        go=await ev("""()=>{const D=__DH;D.setModeRaw('menu');D.META.sel.curses=['hide'];D.start();D.S.day=4;D.S.kills=20;D.S.awN=0;D.S.awK=0;const s0=D.META.shards;D.gameOver();
          return {paid:D.META.shards-s0,save:!!localStorage.getItem('deephold_save_ch'),txt:document.getElementById('overShards').textContent}}""")
        check('Game Over pays the bonus too (11 × 1.25) and closes the save first',go['paid']==14 and not go['save'] and '+25%' in go['txt'],go)

        # ---- curses are saved with the game and restored; an old save has none
        await fresh()
        sv=await ev("""()=>{const D=__DH;D.META.sel.mode='challenge';D.META.sel.curses=['glass','frenzy'];D.start();D.setModeRaw('play');D.S.day=3;D.save();D.setModeRaw('menu');
          D.META.sel.curses=['swarm'];const ok=D.cont('ch');const o={curses:D.S.curses,core:D.core.maxHp,saved:D.readSave('ch').S.curses};D.setModeRaw('menu');
          const raw=JSON.parse(localStorage.getItem('deephold_save_ch'));delete raw.S.curses;localStorage.setItem('deephold_save_ch',JSON.stringify(raw));D.cont('ch');o.old=D.S.curses;o.oldCore=D.core.maxHp;D.setModeRaw('menu');return o}""")
        check('the chosen curses are saved with the game and restored on Continue',sv['curses']==['glass','frenzy'] and sv['saved']==['glass','frenzy'] and sv['core']==300,sv)
        check('the selection for the next game does not change a saved game',sv['curses']==['glass','frenzy'],sv)
        check('an old save without curses loads with none',sv['old']==[] and sv['oldCore']==300,sv)

        # ---- the mode picker: toggles under the Challenge card, remembered in META.sel.curses
        await fresh()
        await pg.click('#startBtn');await pg.wait_for_timeout(500)
        mp=await ev("()=>({chips:[...document.querySelectorAll('#cuGrid [data-curse]')].map(b=>b.dataset.curse),on:document.querySelectorAll('#cuGrid .on').length,sum:document.getElementById('cuSum').textContent,inChal:!!document.querySelector('.mchal #cuGrid')})")
        check('the mode picker shows the six curse toggles under the Challenge card, all off',mp['chips']==ALL and mp['on']==0 and mp['inChal'],mp)
        await pg.click('#cuGrid [data-curse="glass"]');await pg.click('#cuGrid [data-curse="hide"]');await pg.wait_for_timeout(100)
        mp2=await ev("()=>({sel:__DH.META.sel.curses,on:[...document.querySelectorAll('#cuGrid .on')].map(b=>b.dataset.curse),sum:document.getElementById('cuSum').textContent,desc:document.getElementById('cuDesc').textContent,saved:JSON.parse(localStorage.getItem('deephold_meta')).sel.curses})")
        check('clicking a toggle turns the curse on, shows its text and the total bonus',mp2['sel']==['glass','hide'] and mp2['on']==['glass','hide'] and '+45%' in mp2['sum'] and 'Monsters have 25% more HP' in mp2['desc'],mp2)
        check('the selection is remembered in META.sel.curses',mp2['saved']==['glass','hide'],mp2['saved'])
        await pg.click('#cuGrid [data-curse="hide"]');await pg.wait_for_timeout(100)
        check('clicking again turns it off',await ev("()=>__DH.META.sel.curses")==['glass'])
        await pg.click('#mdChal');await pg.wait_for_timeout(700)
        st=await ev("()=>({mode:__DH.mode,curses:__DH.S.curses,cozy:__DH.S.cozy})")
        check('the Challenge card starts a game with the chosen curses',st['mode']=='play' and st['curses']==['glass'] and not st['cozy'],st)
        hud=await ev("()=>{const e=document.getElementById('phCur');return {vis:e.offsetParent!==null&&!e.classList.contains('hidden'),txt:e.textContent}}")
        check('the HUD phase panel shows a curse badge',hud['vis'] and '1' in hud['txt'],hud)
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(400)
        pl=await ev("()=>{const e=document.getElementById('pCur');return {vis:!e.classList.contains('hidden')&&e.offsetParent!==null,txt:e.textContent}}")
        check('the pause screen lists the curses and the bonus',pl['vis'] and 'Glass Core' in pl['txt'] and '+20%' in pl['txt'],pl)
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(200)
        await ev("()=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode='cozy';D.start();D.setModeRaw('play')}");await pg.wait_for_timeout(300)
        check('Cozy shows no curse badge',await ev("()=>document.getElementById('phCur').classList.contains('hidden')"))
        await ev("()=>__DH.setModeRaw('menu')")

        # ---- weekly key: UTC ISO week, stable within a week, new each week (year boundaries included)
        dates=['2026-12-04T12:00:00Z','2026-11-30T00:00:00Z','2026-12-06T23:59:59Z','2026-12-07T00:00:00Z','2026-12-31T10:00:00Z','2027-01-01T10:00:00Z','2027-01-03T23:00:00Z',
               '2027-01-04T00:00:00Z','2024-12-30T08:00:00Z','2025-01-01T08:00:00Z','2021-01-03T08:00:00Z','2020-12-31T08:00:00Z','2032-12-31T12:00:00Z','2026-01-01T00:00:00Z']
        want=[]
        for d in dates:
            iy,iw,_=datetime.datetime.fromisoformat(d.replace('Z','+00:00')).isocalendar();want.append(f'{iy}-W{iw:02d}')
        got=await ev("(ds)=>ds.map(d=>__DH.weekKey(d))",dates)
        check('weekKey() is the UTC ISO week',got==want,list(zip(got,want)))
        check('the example week: 4 Dec 2026 is 2026-W49',got[0]=='2026-W49',got[0])
        check('a year boundary: 31 Dec 2026 and 1 Jan 2027 are both 2026-W53, 4 Jan 2027 is 2027-W01',got[4]==got[5]=='2026-W53' and got[7]=='2027-W01',got[4:8])
        sd=await ev("""()=>{const D=__DH,k=D.weekKey,s=D.weekSeed;return {same:s(k('2026-11-30T00:00:00Z'))===s(k('2026-12-06T23:59:59Z')),next:s(k('2026-12-06T23:59:59Z'))!==s(k('2026-12-07T00:00:00Z')),
          year:s(k('2026-12-31T00:00:00Z'))===s(k('2027-01-03T00:00:00Z')),now:D.weekKey()===k(Date.now()),pos:s('2026-W49')>0}}""")
        check('the weekly seed is the same all week and changes on Monday 00:00 UTC',sd['same'] and sd['next'] and sd['year'] and sd['now'] and sd['pos'],sd)
        wc=await ev("""()=>{const D=__DH,o={combos:new Set(),bad:0,stable:true};for(let i=0;i<104;i++){const k=D.weekKey(Date.UTC(2026,0,5)+i*7*864e5),c=D.weekCurses(k);
          if(c.length!==2||c[0]===c[1]||!c.every(id=>D.CURSES.some(x=>x.id===id)))o.bad++;if(JSON.stringify(c)!==JSON.stringify(D.weekCurses(k)))o.stable=false;o.combos.add(c.join('+'))}
          o.n=o.combos.size;delete o.combos;o.thisWeek=D.weekCurses(D.weekKey());return o}""")
        check("the Weekly's 2 curses are fixed for the week and differ between weeks",wc['bad']==0 and wc['stable'] and wc['n']>=8,wc)

        # ---- the Weekly Challenge game
        await fresh({'shards':0,'maxDepth':3,'sel':{'char':'miner','diff':2,'skin':'classic','mode':'challenge','curses':['glass','swarm','dark','hide']}})
        await pg.click('#startBtn');await pg.wait_for_timeout(500)
        card=await ev("()=>{const D=__DH,c=D.weekCurses(D.weekKey());return {vis:document.getElementById('mdWeeklyBox').offsetParent!==null,tags:[...document.querySelectorAll('#mdWeeklyC .wcu')].map(e=>e.textContent),want:c.map(id=>D.CURSES.find(x=>x.id===id).n),badge:document.getElementById('mdWeeklyB').textContent,txt:document.getElementById('mdWeeklyC').textContent,pct:Math.round(D.curseBonus(c)*100)}}")
        check("the Weekly card shows this week's 2 curses and their bonus",card['vis'] and card['tags']==card['want'] and f"+{card['pct']}%" in card['txt'],card)
        check('the Weekly card says it was not played this week',card['badge']=='Not played yet this week',card['badge'])
        await pg.fill('#seedIn','abc12');await pg.click('#mdWeekly');await pg.wait_for_timeout(800)
        wk=await ev("()=>{const D=__DH,k=D.weekKey();return {mode:D.mode,weekly:D.S.weekly,k,cozy:D.S.cozy,daily:D.S.daily,diff:D.S.diff,curses:D.S.curses,want:D.weekCurses(k),ws:D.WS,seed:D.weekSeed(k)}}")
        check('the Weekly starts with Challenge rules on normal difficulty',wk['mode']=='play' and wk['weekly']==wk['k'] and not wk['cozy'] and wk['daily']=='' and wk['diff']==0,wk)
        check("the Weekly uses the week's 2 curses, not the Challenge selection",wk['curses']==wk['want'],wk)
        check('the Weekly world comes from the week (a typed world code is ignored)',wk['ws']==wk['seed'],wk)
        h1=await ev("()=>{const T=__DH.tiles;let h=0;for(let i=0;i<T.length;i++)h=(h*31+T[i])|0;return h}")
        await ev("()=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode='weekly';D.start()}")
        h2=await ev("()=>{const T=__DH.tiles;let h=0;for(let i=0;i<T.length;i++)h=(h*31+T[i])|0;return h}")
        check('the Weekly world is the same every time this week',h1==h2,[h1,h2])

        # ---- save slot isolation
        await fresh()
        iso=await ev("""()=>{const D=__DH,o={};const mk=(m,c)=>{D.setModeRaw('menu');D.META.sel.mode=m;D.start();D.setModeRaw('play');D.S.ore.c=c;D.save();D.setModeRaw('menu')};
          mk('cozy',11);mk('challenge',22);mk('daily',33);const keys=['deephold_save','deephold_save_ch','deephold_save_dy','deephold_save_pc'],before=keys.map(k=>localStorage.getItem(k));
          mk('weekly',44);o.wk=!!localStorage.getItem('deephold_save_wk');o.untouched=keys.every((k,i)=>localStorage.getItem(k)===before[i]);
          o.read={cz:D.readSave('cz').S.ore.c,ch:D.readSave('ch').S.ore.c,dy:D.readSave('dy').S.ore.c,wk:D.readSave('wk').S.ore.c};
          const wkRaw=localStorage.getItem('deephold_save_wk'),chRaw=localStorage.getItem('deephold_save_ch'),dyRaw=localStorage.getItem('deephold_save_dy');
          localStorage.setItem('deephold_save_ch',wkRaw);o.wkInCh=D.readSave('ch')===null;localStorage.setItem('deephold_save_ch',chRaw);
          localStorage.setItem('deephold_save_wk',chRaw);o.chInWk=D.readSave('wk')===null;localStorage.setItem('deephold_save_wk',dyRaw);o.dyInWk=D.readSave('wk')===null;
          localStorage.setItem('deephold_save_dy',wkRaw);o.wkInDy=D.readSave('dy')===null;localStorage.setItem('deephold_save_dy',dyRaw);localStorage.setItem('deephold_save_wk',wkRaw);
          D.META.sel.mode='weekly';D.start();o.restart=keys.every((k,i)=>localStorage.getItem(k)===before[i]);D.S.day=4;D.S.kills=30;D.gameOver();
          o.lost=!localStorage.getItem('deephold_save_wk')&&keys.every((k,i)=>localStorage.getItem(k)===before[i]);o.best=D.META.weekly;o.k=D.weekKey();o.slot=Object.keys(localStorage).filter(k=>k.startsWith('deephold_save'));return o}""")
        check('starting a Weekly does not touch the Cozy, Challenge or Daily saves',iso['wk'] and iso['untouched'] and iso['read']=={'cz':11,'ch':22,'dy':33,'wk':44},iso)
        check('readSave rejects a save of another mode in the Weekly slot and the Weekly save in other slots',iso['wkInCh'] and iso['chInWk'] and iso['dyInWk'] and iso['wkInDy'],iso)
        check('a new Weekly game and losing it touch only the Weekly save',iso['restart'] and iso['lost'],iso)
        check('the best Weekly score of the week is kept in META.weekly',iso['best']['k']==iso['k'] and iso['best']['n']==3 and iso['best']['kills']==30,iso['best'])
        bs=await ev("""()=>{const D=__DH,o={};D.META.sel.mode='weekly';D.start();D.S.day=3;D.S.kills=99;D.gameOver();o.worse=D.META.weekly.n;D.start();D.S.day=6;D.S.kills=1;D.gameOver();o.better=D.META.weekly.n;
          D.start();D.setModeRaw('play');D.S.day=8;D.save();D.setModeRaw('menu');return o}""")
        check('a worse Weekly keeps the best score, a better one replaces it',bs['worse']==3 and bs['better']==5,bs)
        await ev("()=>__DH.openRecords()");await pg.wait_for_timeout(500)
        rec=await pg.inner_text('#recGrid')
        check("Records show this week's Weekly best","5\nTHIS WEEK'S WEEKLY" in rec.upper(),rec.replace('\n',' | ')[:400])
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(300)
        await pg.click('#startBtn');await pg.wait_for_timeout(500)
        cd=await ev("()=>({badge:document.getElementById('mdWeeklyB').textContent,cont:document.getElementById('mdWeeklyS').textContent,newVis:document.getElementById('mdWeeklyNew').offsetParent!==null})")
        check('the Weekly card shows the best score and Continue for the saved game',cd['badge']=="This week's best: 5 nights" and 'Day 8' in cd['cont'] and cd['newVis'],cd)
        await pg.click('#mdWeeklyNew');await pg.wait_for_timeout(400)
        check('"Start over" on the Weekly asks first',await ev("()=>__DH.mode")=='ask')
        await pg.click('#askNo');await pg.wait_for_timeout(300)
        check('Cancel keeps the Weekly game',await ev("()=>__DH.mode")=='modes' and await ev("()=>__DH.readSave('wk').S.day")==8)
        await pg.click('#mdWeekly');await pg.wait_for_timeout(700)
        check('the Weekly card continues its game',await ev("()=>__DH.mode")=='play' and await ev("()=>__DH.S.day")==8 and await ev("()=>__DH.S.weekly")==await ev("()=>__DH.weekKey()"))
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(300);await pg.click('#pMenuBtn');await pg.wait_for_timeout(500)
        check('Continue on the main menu names the Weekly','Weekly Challenge' in await pg.inner_text('#contBtn'),await pg.inner_text('#contBtn'))

        # ---- a Weekly game from an earlier week is paid once (with its curse bonus) and closed
        ex=await ev("""()=>{const D=__DH;const d=JSON.parse(localStorage.getItem('deephold_save_wk'));d.S.weekly='2000-W01';d.S.day=6;d.S.kills=40;d.S.awN=0;d.S.awK=0;d.S.awB=0;d.S.curses=['glass','swarm'];localStorage.setItem('deephold_save_wk',JSON.stringify(d));
          const s0=D.META.shards;D.expireWeekly();const o={paid:D.META.shards-s0,gone:!localStorage.getItem('deephold_save_wk')};D.expireWeekly();o.twice=D.META.shards-s0;return o}""")
        check("last week's Weekly game is paid once with its curse bonus and closed",ex['paid']==28 and ex['twice']==28 and ex['gone'],ex)

        # ---- Weekly win: achievement and best score
        await fresh()
        ww=await ev("""()=>{const D=__DH;D.META.sel.mode='weekly';D.start();D.S.day=10;D.S.kills=50;D.S.phase='night';D.S.spawnQ=[];D.enemies.length=0;D.endNight();
          return {mode:D.mode,ach:!!D.META.ach.weekly,best:D.META.weekly.n,saved:D.readSave('wk')&&D.readSave('wk').S.awN}}""")
        check('Weekly Warrior: survive 10 nights in a Weekly Challenge',ww['mode']=='win' and ww['ach'] and ww['best']==10 and ww['saved']==10,ww)
        ac=await ev("()=>{const D=__DH;return D.ACH.slice(34,36).map(a=>a.id+':'+a.n)}")
        check('the two achievements are appended after the first 34',ac==['cursed3:Curse Breaker','weekly:Weekly Warrior'],ac)
        docs=(pathlib.Path(__file__).resolve().parent.parent/'docs'/'ACHIEVEMENTS.md').read_text(encoding='utf-8')
        check('docs/ACHIEVEMENTS.md lists them with the same names','`cursed3` | Curse Breaker' in docs and '`weekly` | Weekly Warrior' in docs)
        await ev("()=>__DH.setModeRaw('menu')")

        # ---- gamepad: the toggles are reachable with the D-pad and A toggles without losing focus
        await fresh()
        await ev("()=>{window.__gp={id:'Mock Xbox Controller',connected:true,axes:[0,0,0,0],buttons:Array.from({length:17},()=>({pressed:false,value:0}))};navigator.getGamepads=()=>[window.__gp]}")
        async def tap(i):
            await ev(f"()=>{{__gp.buttons[{i}].pressed=true;__gp.buttons[{i}].value=1}}");await pg.wait_for_timeout(90)
            await ev(f"()=>{{__gp.buttons[{i}].pressed=false;__gp.buttons[{i}].value=0}}");await pg.wait_for_timeout(110)
        await ev("()=>__DH.openModes()");await pg.wait_for_timeout(300)
        await ev("()=>{const x=document.getElementById('mdChal');x.focus();x.classList.add('pf')}")
        cur=lambda: ev("()=>{const a=document.activeElement;return a?(a.dataset.curse||a.id):''}")
        for _ in range(3):
            await tap(13)
            if (await ev("()=>!!(document.activeElement&&document.activeElement.dataset.curse)")): break
        k=await cur()
        check('D-pad down from the Challenge card reaches a curse toggle',k in ALL,k)
        await tap(0);await pg.wait_for_timeout(100)
        pd=await ev("()=>({sel:__DH.META.sel.curses,cur:document.activeElement.dataset.curse||'',pf:(document.querySelector('#modes .pf')||{}).dataset})")
        check('A toggles the curse and keeps it focused',pd['sel']==[k] and pd['cur']==k,pd)
        await ev("()=>{const x=document.querySelector('#cuGrid [data-curse=\"glass\"]');x.focus();x.classList.add('pf')}")
        # hold the button until the game's pad poll has moved the focus (a fixed 90 ms press can be missed on a busy machine)
        await ev("()=>{__gp.buttons[15].pressed=true;__gp.buttons[15].value=1}")
        try: await pg.wait_for_function("()=>(document.activeElement&&document.activeElement.dataset.curse)!=='glass'",timeout=1500)
        except Exception: pass
        await ev("()=>{__gp.buttons[15].pressed=false;__gp.buttons[15].value=0}");await pg.wait_for_timeout(150);k2=await cur()
        check('D-pad right moves to the next toggle',k2=='swarm',k2)
        await ev("()=>{const x=document.getElementById('mdDaily');x.focus();x.classList.add('pf')}")
        await tap(13);await pg.wait_for_timeout(100)
        check('D-pad down from the Daily card reaches the Weekly card',await cur()=='mdWeekly',await cur())
        check('the curse toggles have a gamepad key',await ev("()=>document.querySelector('#cuGrid [data-curse]').getAttribute('data-curse')!==null"))
        await ev("()=>__DH.setModeRaw('menu')")
        await b.close()

        # ---- phones: the toggles can be tapped and the HUD badge does not overlap at 844x390
        b=await p.chromium.launch(executable_path=CHROME)
        ctx=await b.new_context(viewport={'width':844,'height':390},has_touch=True,is_mobile=True,device_scale_factor=2)
        pg=await ctx.new_page();ev=pg.evaluate
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        await pg.goto(GAME);await pg.wait_for_timeout(300)
        for lg in ['es','zh','de','ru']:
            await ev("(lg)=>{if(window.__DH)__DH.setModeRaw('menu');localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_set',JSON.stringify({lang:lg}))}",lg);await pg.reload();await pg.wait_for_timeout(600)
            await pg.tap('#startBtn');await pg.wait_for_timeout(600)
            await pg.eval_on_selector('#cuGrid [data-curse="dark"]',"e=>e.scrollIntoView({block:'center'})");await pg.wait_for_timeout(200)
            await pg.tap('#cuGrid [data-curse="dark"]');await pg.wait_for_timeout(200)
            fit=await ev("""()=>{const c=document.querySelector('#modes .mcard').getBoundingClientRect(),o=[];for(const e of document.querySelectorAll('#modes .cchip,#modes .wcu,#modes .wsh,#modes .mbadge')){const r=e.getBoundingClientRect(),p=e.closest('.mbox').getBoundingClientRect();if(r.right>p.right+1||r.left<p.left-1)o.push(e.textContent)}return o}""")
            check(f'{lg}: tapping a toggle on a phone turns it on',await ev("()=>__DH.META.sel.curses")==['dark'])
            check(f'{lg}: curse toggles and Weekly tags fit their cards at 844x390',fit==[],fit)
            await ev("()=>{__DH.META.sel.curses=['glass','swarm','dark'];__DH.setModeRaw('menu')}")
            await ev("()=>{const D=__DH;D.META.sel.mode='challenge';D.start();D.setModeRaw('play')}");await pg.wait_for_timeout(500)
            ov=await ev("""()=>{const r=e=>e.getBoundingClientRect(),b=r(document.getElementById('phCur')),hit=[];
              for(const e of document.querySelectorAll('#hud>*:not(#phase),#phase>*:not(#phCur),#touch button,#banner,#savedTag')){if(e.offsetParent===null&&getComputedStyle(e).position!=='fixed')continue;const q=r(e);if(q.width&&q.height&&b.left<q.right&&b.right>q.left&&b.top<q.bottom&&b.bottom>q.top)hit.push(e.id||e.className)}
              return {vis:b.width>0,inView:b.top>=0&&b.left>=0&&b.right<=innerWidth,hit}}""")
            check(f'{lg}: the HUD curse badge is on screen and covers nothing at 844x390',ov['vis'] and ov['inView'] and ov['hit']==[],ov)
            await ev("()=>__DH.setModeRaw('menu')")
        await b.close()
        print(len(errs),'page error(s)');[print(e) for e in errs[:10]]
        print('NO ERRORS' if not fails and not errs else 'FAILED: '+str(fails))
asyncio.run(main())
