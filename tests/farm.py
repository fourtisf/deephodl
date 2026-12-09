import os,sys,pathlib
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# Farming and cooking (Cozy and Peaceful): Farm Plots from Shop > Village (up to 4), seeds from Pip (free, daily) and Mira,
# crops that grow at every dawn (an extra step on a rainy dawn), harvest, the four Campfire meals and their effects
# (mining speed, light radius, max health, turret damage) that end at the next dawn, the HUD chip and the journal,
# saving (also old saves without the new fields), the gamepad and touch controls, Peaceful mode, and no farming in Challenge.
MOCK="""()=>{window.__gp={id:'Mock Xbox Controller',connected:true,axes:[0,0,0,0],buttons:Array.from({length:17},()=>({pressed:false,value:0}))};navigator.getGamepads=()=>[window.__gp]}"""
SETUP="""(m)=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode=m;D.start(4242);D.setModeRaw('play');D.S.tip=null;D.TQ.length=0;
  D.S.ore.c=500;D.S.ore.i=200;D.S.ore.x=50;D.P.inv=1e9;D.S.weather='clear'}"""
# stand on the ground right at a plot (i>=0) or at the Campfire (i<0)
GOTO="""(i)=>{const D=__DH,x=i>=0?D.plotX(i):D.fireX();const T=D.tiles,W=240,c=Math.floor(x/20);let y=0;while(!T[y*W+c])y++;
  D.P.x=x-7;D.P.y=y*20-D.P.h-.5;D.P.vx=0;D.P.vy=0;D.tick(6);return D.nearFarm()}"""
# a dawn with a fixed weather roll (villageDawn rolls the new weather with Math.random: <.25 rain, else no rain)
DAWN="""(rain)=>{const D=__DH,r=Math.random;Math.random=()=>rain?.1:.9;try{D.villageDawn()}finally{Math.random=r}return D.S.farm.map(p=>p.c+':'+p.g).join(' ')}"""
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
        await pg.goto(GAME);await ev("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_set',JSON.stringify({lang:'en'}))}");await pg.reload();await pg.wait_for_timeout(400)
        # ---- buying plots in Shop > Village
        await ev(SETUP,'cozy')
        await ev("()=>{__DH.openShop()}");await pg.click('#shopTabs [data-stab="vil"]');await pg.wait_for_timeout(300)
        check('the Village tab shows the Farm Plot card',await pg.locator('#gridVil [data-buy="v:plot"]').count()==1)
        o0=await ev("()=>({c:__DH.S.ore.c,i:__DH.S.ore.i})")
        await pg.click('#gridVil [data-buy="v:plot"]');await pg.wait_for_timeout(200)
        b1=await ev("()=>({n:__DH.S.farm.length,deco:__DH.S.deco.plot,c:__DH.S.ore.c,i:__DH.S.ore.i,seeds:__DH.S.seeds.sun,em:document.querySelector('#gridVil [data-buy=\"v:plot\"]').closest('.card').querySelector('.ct em').textContent})")
        check('a plot costs 12 Copper + 2 Iron',b1['n']==1 and b1['deco']==1 and o0['c']-b1['c']==12 and o0['i']-b1['i']==2,b1)
        check('the first plot comes with 2 Sunroot seeds while Pip has not moved in',b1['seeds']==2,b1['seeds'])
        check('the card counts the plots built',b1['em']=='BUILT 1 / 4',b1['em'])
        b4=await ev("()=>{const D=__DH;for(let k=0;k<5;k++)D.buy('v:plot');D.renderShop();const btn=document.querySelector('#gridVil [data-buy=\"v:plot\"]');return {n:D.S.farm.length,deco:D.S.deco.plot,dis:btn.disabled,comfort:D.comfort(),seeds:D.S.seeds.sun}}")
        check('up to 4 plots, then the card is done; plots count as 1 comfort',b4['n']==4 and b4['deco']==4 and b4['dis'] and b4['comfort']==1 and b4['seeds']==2,b4)
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(200)
        # ---- plant with the talk key
        nf=await ev(GOTO,0)
        check('standing at a plot offers it',nf and nf['k']=='plot' and nf['i']==0,nf)
        await pg.keyboard.press('f');await pg.wait_for_timeout(300)
        check('the talk key opens the plot window',await ev("()=>__DH.mode")=='farm' and await pg.locator('#fmList [data-fm="p:sun"]:not([disabled])').count()==1)
        check('no seeds, no Plant button',await pg.locator('#fmList [data-fm="p:berry"][disabled]').count()==1)
        await pg.click('#fmList [data-fm="p:sun"]');await pg.wait_for_timeout(200)
        pl=await ev("()=>({c:__DH.S.farm[0].c,g:__DH.S.farm[0].g,seeds:__DH.S.seeds.sun,txt:document.getElementById('fmList').textContent})")
        check('planting uses a seed and shows the growth',pl['c']=='sun' and pl['g']==0 and pl['seeds']==1 and 'Days left: 2' in pl['txt'],pl)
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(200);check('Esc closes the plot window',await ev("()=>__DH.mode")=='play')
        # ---- seeds from Pip (free, once per day) and Mira
        sv=await ev("""()=>{const D=__DH;D.S.cMined=99;D.S.chestsOpened=1;D.S.day=5;for(let k=0;k<4;k++)D.villageDawn();D.S.weather='clear';D.S.phase='day';const o={vil:Object.keys(D.S.vil)};
          D.openNpc('pip');const pb=document.querySelector('#npcSv [data-sv="2"]');o.pipTxt=pb.closest('.sv').textContent;const s0=D.S.seeds.sun;pb.click();o.pip=D.S.seeds.sun-s0;o.pipAgain=document.querySelector('#npcSv [data-sv="2"]').disabled;D.setModeRaw('play');
          D.openNpc('mira');const c0=D.S.ore.c,x0=D.S.ore.x;document.querySelector('#npcSv [data-sv="3"]').click();document.querySelector('#npcSv [data-sv="4"]').click();document.querySelector('#npcSv [data-sv="4"]').click();
          o.glow=D.S.seeds.glow;o.berry=D.S.seeds.berry;o.c=c0-D.S.ore.c;o.x=x0-D.S.ore.x;D.setModeRaw('play');return o}""")
        check('Pip gives 2 Sunroot seeds once per day',sv['pip']==2 and sv['pipAgain'] and 'Sunroot seeds' in sv['pipTxt'],sv)
        check('Mira sells 2 Glowcap seeds for 4 Copper and a Rift Berry seed for 1 Crystal',sv['glow']==2 and sv['berry']==2 and sv['c']==4 and sv['x']==2,sv)
        # ---- growth at dawn, rain gives an extra step
        g=await ev("""()=>{const D=__DH;D.S.farm.forEach((p,i)=>{p.c='';p.g=0});D.plantCrop(0,'sun');D.plantCrop(1,'glow');D.plantCrop(2,'berry');return D.S.farm.map(p=>p.c+':'+p.g).join(' ')}""")
        d1=await ev(DAWN,False);d2=await ev(DAWN,False)
        check('crops grow one step at a clear dawn; Sunroot is ripe after 2',d1=='sun:1 glow:1 berry:1 :0' and d2=='sun:2 glow:2 berry:2 :0',[g,d1,d2])
        tq=await ev("()=>__DH.TQ.join(' | ')");check('the player is told when crops are ripe',"Ripe crops in your farm: 1" in tq,tq)
        await ev("()=>{const D=__DH;D.TQ.length=0}")
        d3=await ev(DAWN,True)
        check('a rainy dawn gives an extra step (and never past ripe)',d3=='sun:2 glow:3 berry:4 :0',d3)
        tq=await ev("()=>__DH.TQ.join(' | ')");check('rain on the crops is announced',"Rain waters your crops" in tq,tq)
        await ev("()=>__DH.plantCrop(3,'sun')");d4=await ev(DAWN,True)
        check('a crop planted the day before a rainy morning grows 2 steps',d4.endswith('sun:2'),d4)
        # ---- harvest
        await ev(GOTO,0);await pg.keyboard.press('f');await pg.wait_for_timeout(300)
        h0=await ev("()=>__DH.S.crops.sun");await pg.click('#fmList [data-fm="h"]');await pg.wait_for_timeout(200)
        hv=await ev("()=>{const D=__DH;const o={sun:D.S.crops.sun,plot:D.S.farm[0].c,log:D.S.fmLog.h.sun};D.harvestPlot(1);D.harvestPlot(2);o.glow=D.S.crops.glow;o.berry=D.S.crops.berry;o.unripe=D.harvestPlot(0);return o}")
        check('harvest gives 2 Sunroot / 2 Glowcap / 1 Rift Berry and empties the plot',hv['sun']-h0==2 and hv['plot']=='' and hv['log']==2 and hv['glow']==2 and hv['berry']==1 and hv['unripe']==False,hv)
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(200)
        # ---- cooking needs the Campfire
        ck=await ev("()=>{const D=__DH;D.S.crops={sun:9,glow:9,berry:9};return {can:D.canCook('stew'),near:JSON.stringify(D.nearFarm())}}")
        check('no Campfire, no cooking',ck['can']==False,ck)
        await ev("()=>{__DH.buy('v:fire')}");nf=await ev(GOTO,-1)
        check('standing at the Campfire offers cooking',nf and nf['k']=='cook',nf)
        await pg.keyboard.press('f');await pg.wait_for_timeout(300)
        check('the talk key opens the Cook window with the 4 meals',await ev("()=>__DH.mode")=='farm' and await pg.locator('#fmList [data-fm^="c:"]').count()==4)
        # Miner's Stew: digging is 20% faster (fewer swings to break a crystal tile)
        MINE="""()=>{const D=__DH,T=D.tiles,W=240,P=D.P,y0=84;for(let y=y0-4;y<=y0;y++)for(let x=60;x<=70;x++){T[y*W+x]=0;D.markDirty(x,y)}for(let x=60;x<=70;x++){T[(y0+1)*W+x]=3;D.markDirty(x,y0+1)}
          T[y0*W+66]=6;D.markDirty(66,y0);D.S.caveT=1e9;D.enemies.length=0;P.x=64*20+3;P.y=(y0+1)*20-P.h-.5;P.vx=P.vy=0;P.tool=1;D.S.phase='day';D.tick(3);let n=0;
          for(;n<400&&T[y0*W+66];n++){D.cam.x=P.x-600;D.cam.y=P.y-360;D.mouse.x=66*20+10-D.cam.x;D.mouse.y=y0*20+10-D.cam.y;D.mouse.l=true;P.tool=1;D.tick(1)}D.mouse.l=false;D.setModeRaw('play');return n}"""
        await ev("()=>__DH.setModeRaw('play')");m0=await ev(MINE)
        await ev("()=>__DH.openFarm({k:'cook'})");await pg.click('#fmList [data-fm="c:stew"]');await pg.wait_for_timeout(200)
        st=await ev("()=>({meal:__DH.S.meal&&__DH.S.meal.id,sun:__DH.S.crops.sun,fx:__DH.mealFx('mine'),chip:document.getElementById('mealRow').classList.contains('hidden')})")
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(100);m1=await ev(MINE)
        check("Miner's Stew costs 2 Sunroot and digs 20% faster",st['meal']=='stew' and st['sun']==7 and abs(st['fx']-.2)<1e-9 and m1<m0,[m0,m1,st])
        await ev("()=>{__DH.tick(2)}");await pg.wait_for_timeout(250)
        chip=await ev("()=>{const e=document.getElementById('mealRow');return {hid:e.classList.contains('hidden'),txt:e.textContent}}")
        check('the HUD shows the meal and its effect',not chip['hid'] and "Miner's Stew" in chip['txt'] and 'until morning' in chip['txt'],chip)
        # a new meal asks first; Cancel keeps the old one
        await ev("()=>__DH.openFarm({k:'cook'})");await pg.click('#fmList [data-fm="c:soup"]');await pg.wait_for_timeout(200)
        a1=await ev("()=>({mode:__DH.mode,meal:__DH.S.meal.id,glow:__DH.S.crops.glow})")
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(200)
        a2=await ev("()=>({mode:__DH.mode,meal:__DH.S.meal.id,glow:__DH.S.crops.glow})")
        check('a new meal asks first; Cancel keeps the old meal and the crops',a1['mode']=='ask' and a2['mode']=='farm' and a2['meal']=='stew' and a2['glow']==9,[a1,a2])
        # Glow Soup: the player's light reaches 40% farther
        # (the player blinks while invulnerable and is not drawn on every other frame, so stop the blinking while measuring)
        await pg.keyboard.press('Escape');await ev("()=>{__DH.P.inv=0}");await pg.wait_for_timeout(250)
        lr0=await ev("()=>{const D=__DH;return Math.max(...D.lights.filter(l=>Math.abs(l.x-(D.P.x+7))<8&&Math.abs(l.y-(D.P.y+8))<4).map(l=>l.r))}")
        await ev("()=>__DH.openFarm({k:'cook'})");await pg.click('#fmList [data-fm="c:soup"]');await pg.wait_for_timeout(200);await pg.click('#askYes');await pg.wait_for_timeout(200)
        so=await ev("()=>({meal:__DH.S.meal.id,glow:__DH.S.crops.glow,mode:__DH.mode})");await pg.keyboard.press('Escape');await ev("()=>{__DH.P.inv=0}");await pg.wait_for_timeout(300)
        lr1=await ev("()=>{const D=__DH;return Math.max(...D.lights.filter(l=>Math.abs(l.x-(D.P.x+7))<8&&Math.abs(l.y-(D.P.y+8))<4).map(l=>l.r))}")
        await ev("()=>{__DH.P.inv=1e9}")
        check('Glow Soup replaces the stew after Yes and lights 40% farther',so['meal']=='soup' and so['glow']==7 and so['mode']=='farm' and abs(lr1/lr0-1.4)<.01,[lr0,lr1,so])
        # Ember Pie: +25 max health, removed safely at dawn
        pie=await ev("""()=>{const D=__DH,P=D.P,o={};D.S.meal=null;D.P.hp=D.P.maxHp=100;const c0=D.S.ore.c;D.cook('pie');o.max=P.maxHp;o.hp=P.hp;o.c=c0-D.S.ore.c;o.cr=[D.S.crops.sun,D.S.crops.glow];
          D.villageDawn();o.after=[P.hp,P.maxHp];D.cook('pie');P.hp=3;D.villageDawn();o.low=[P.hp,P.maxHp];D.cook('pie');P.hp=110;D.villageDawn();o.mid=[P.hp,P.maxHp];
          D.buy('v:well');D.cook('pie');P.hp=40;D.villageDawn();o.well=[P.hp,P.maxHp];D.cook('pie');D.cook('stew');o.ask=D.mode;document.getElementById('askYes').click();o.swap=[P.maxHp,D.S.meal.id];D.villageDawn();return o}""")
        check('Ember Pie: 1 Sunroot + 1 Glowcap + 3 Copper, +25 max health',pie['max']==125 and pie['hp']==125 and pie['c']==3 and pie['cr']==[6,6],pie)
        check('Ember Pie ends at dawn without killing the player or leaving health above the max',pie['after']==[100,100] and pie['low']==[3,100] and pie['mid']==[100,100] and pie['well']==[100,100],pie)
        check('a meal that replaces Ember Pie (after Yes) takes the bonus back',pie['ask']=='ask' and pie['swap']==[100,'stew'],[pie['ask'],pie['swap']])
        # player 2 joining during an Ember Pie does not keep the bonus
        p2=await ev("""()=>{const D=__DH;D.S.meal=null;D.P.hp=D.P.maxHp=100;D.cook('pie');const q=D.mkP2();const m=q.maxHp;D.villageDawn();return {p2:m,p1:D.P.maxHp}}""")
        check('player 2 made during an Ember Pie gets the max health without the meal bonus; the bonus ends on player 1',p2['p2']==100 and p2['p1']==100,p2)
        # Rift Jam: turrets +15% damage until dawn
        jm=await ev("""()=>{const D=__DH,T=D.tiles,W=240,c=Math.floor((D.core.x+D.core.w/2)/20)+12;let y=0;while(!T[y*W+c])y++;D.openShop();D.buy('t:bolt');D.mouse.x=c*20+10-D.cam.x;D.mouse.y=(y-1)*20+10-D.cam.y;D.tryPlace();D.setModeRaw('play');
          const t=D.turrets[D.turrets.length-1],d0=D.tStat(t).dmg;D.cook('jam');const d1=D.tStat(t).dmg;D.startNight(false);const d2=D.tStat(t).dmg,meal=D.S.meal&&D.S.meal.id;D.enemies.length=0;D.S.spawnQ=[];D.tick(40);
          const after=D.tStat(t).dmg/d0;if(D.mode==='perk')D.pickPerk(0);return {r1:d1/d0,r2:d2/d0,meal,after,berry:D.S.crops.berry,phase:D.S.phase,now:D.S.meal}}""")
        check('Rift Jam: 2 Rift Berries, turrets deal 15% more damage through the night, back to normal at dawn',abs(jm['r1']-1.15)<1e-9 and abs(jm['r2']-1.15)<1e-9 and jm['meal']=='jam' and abs(jm['after']-1)<1e-9 and jm['berry']==7 and jm['now'] is None,jm)
        await pg.wait_for_timeout(300)
        await ev("()=>__DH.setModeRaw('play')");await pg.wait_for_timeout(300)
        check('the HUD chip goes away when the meal ends',await ev("()=>document.getElementById('mealRow').classList.contains('hidden')"))
        # ---- journal: pantry and meals
        await ev("()=>__DH.openJournal()");await pg.wait_for_timeout(300)
        jt=await pg.inner_text('#jP');jh=await pg.inner_text('#jPH')
        check('the journal lists the pantry and the meals cooked',"Sunroot" in jt and "Ember Pie" in jt and "Cooked: " in jt and '/ 4' in jh,[jh,jt[:120]])
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(200)
        # ---- quests: the farming quests come after quest 35
        q=await ev("()=>{const D=__DH;D.S.quest=35;const c0=D.S.ore.c,i0=D.S.ore.i,x0=D.S.ore.x;D.tick(40);return {n:D.QUESTS.length,a:D.S.quest,c:D.S.ore.c-c0,i:D.S.ore.i-i0,x:D.S.ore.x-x0}}")
        # quests 35-37 are the farming quests; the v1.5 Rift quests (38-41) follow them
        check('3 farming quests come after quest 35 and count harvests and meals',q['n']==42 and q['a']==38 and q['c']>=15 and q['i']>=8 and q['x']>=4,q)
        # ---- save and reload keep the farm, the pantry and the meal (a reload replays from the save)
        sv=await ev("""()=>{const D=__DH,P=D.P;D.S.phase='day';D.setModeRaw('play');D.S.farm[0].c='glow';D.S.farm[0].g=1;D.S.seeds={sun:1,glow:2,berry:3};D.S.crops={sun:5,glow:5,berry:5};D.S.meal=null;P.hp=P.maxHp=100;D.cook('pie');
          D.save();const d=JSON.parse(localStorage.getItem('deephold_save'));D.setModeRaw('menu');return {farm:JSON.stringify(d.S.farm),crops:d.S.crops,meal:d.S.meal&&d.S.meal.id,max:d.P.maxHp}}""")
        await pg.reload();await pg.wait_for_timeout(500)
        ld=await ev("()=>{const D=__DH;D.cont('cz');return {mode:D.mode,farm:JSON.stringify(D.S.farm),seeds:D.S.seeds,crops:D.S.crops,meal:D.S.meal&&D.S.meal.id,max:D.P.maxHp,deco:D.S.deco.plot,fire:!!D.S.deco.fire,cooked:D.S.fmLog.k.pie}}")
        check('save and reload keep plots, seeds, crops and the meal',ld['mode']=='play' and ld['farm']==sv['farm'] and ld['seeds']=={'sun':1,'glow':2,'berry':3} and ld['crops']==sv['crops']=={'sun':4,'glow':4,'berry':5} and ld['meal']==sv['meal']=='pie' and ld['max']==sv['max']==125 and ld['deco']==4 and ld['fire'] and ld['cooked']>=1,[sv,ld])
        await ev("()=>{__DH.villageDawn()}")
        check('the reloaded Ember Pie still ends cleanly at dawn',await ev("()=>[__DH.P.maxHp,__DH.S.meal]")==[100,None])
        # a meal eaten by day is still there when the night is replayed after a reload
        await ev("()=>{const D=__DH;if(D.mode==='perk')D.pickPerk(0);D.setModeRaw('play');D.S.phase='day';D.S.crops.berry=2;D.cook('jam');D.startNight(false);D.setModeRaw('menu')}")
        await pg.reload();await pg.wait_for_timeout(500)
        rp=await ev("()=>{const D=__DH;D.cont('cz');return {phase:D.S.phase,meal:D.S.meal&&D.S.meal.id}}")
        check('a night replayed after a reload keeps the meal eaten before it',rp=={'phase':'day','meal':'jam'},rp)
        # an old save without any farming fields still loads
        await ev("""()=>{const D=__DH;D.setModeRaw('menu');const d=JSON.parse(localStorage.getItem('deephold_save'));for(const k of ['farm','seeds','crops','meal','fmLog'])delete d.S[k];delete d.S.deco.plot;d.P.maxHp=100;localStorage.setItem('deephold_save',JSON.stringify(d))}""")
        await pg.reload();await pg.wait_for_timeout(500)
        old=await ev("()=>{const D=__DH;D.cont('cz');return {mode:D.mode,farm:D.S.farm.length,seeds:D.S.seeds,meal:D.S.meal,log:D.S.fmLog}}")
        check('an old save without farming fields loads with empty defaults',old['mode']=='play' and old['farm']==0 and old['seeds']=={'sun':0,'glow':0,'berry':0} and old['meal'] is None and old['log']['k']['jam']==0,old)
        # ---- gamepad: L3 opens the plot window with Plant focused, A plants, B closes
        await ev(SETUP,'cozy');await ev("()=>{const D=__DH;D.buy('v:plot');D.buy('v:fire');D.S.seeds.sun=2}");await ev(GOTO,0)
        await ev(MOCK);await pg.wait_for_timeout(80)
        async def btn(i,on): await ev(f"()=>{{__gp.buttons[{i}].pressed={str(on).lower()};__gp.buttons[{i}].value={1 if on else 0}}}")
        async def tap(i):
            await btn(i,True);await pg.wait_for_timeout(90);await btn(i,False);await pg.wait_for_timeout(120)
        A,B,L3=0,1,10
        await tap(L3);await pg.wait_for_timeout(150)
        fo=await ev("()=>({mode:__DH.mode,foc:document.activeElement&&document.activeElement.dataset?document.activeElement.dataset.fm||document.activeElement.id:''})")
        check('gamepad: L3 opens the plot window with a Plant button focused',fo['mode']=='farm' and fo['foc']=='p:sun',fo)
        await tap(A);await pg.wait_for_timeout(100)
        check('gamepad: A plants',await ev("()=>__DH.S.farm[0].c")=='sun')
        await tap(B);await pg.wait_for_timeout(100);check('gamepad: B closes the window',await ev("()=>__DH.mode")=='play')
        await ev(GOTO,-1);await tap(L3);await pg.wait_for_timeout(150);m1=await ev("()=>__DH.mode")
        await tap(L3);await pg.wait_for_timeout(100);m2=await ev("()=>__DH.mode")
        check('gamepad: L3 opens and closes the Cook window',m1=='farm' and m2=='play',[m1,m2])
        await ev("()=>{window.__gp.connected=false;navigator.getGamepads=()=>[]}")
        # ---- Peaceful: farming works and the farming quests are not skipped
        await ev(SETUP,'peace')
        pc=await ev("""()=>{const D=__DH,o={};o.peace=D.S.peace;D.buy('v:plot');D.buy('v:fire');D.plantCrop(0,'sun');const r=Math.random;Math.random=()=>.9;try{D.peaceDawn();D.S.dawnT=0;D.peaceDawn()}finally{Math.random=r}
          o.ripe=D.S.farm[0].g;o.h=D.harvestPlot(0);D.S.phase='day';D.cook('stew');o.meal=D.S.meal&&D.S.meal.id;D.S.quest=35;D.tick(12);o.quest=D.S.quest;return o}""")
        check('Peaceful: plots, growth, harvest and cooking work',pc['peace'] and pc['ripe']==2 and pc['h'] and pc['meal']=='stew',pc)
        check('Peaceful: the farming quests are kept (not skipped)',pc['quest']==35,pc['quest'])
        # ---- Challenge: no farming
        await ev(SETUP,'challenge')
        ch=await ev("""()=>{const D=__DH,o={};D.openShop();D.renderShop();o.card=!!document.querySelector('#gridVil [data-buy="v:plot"]');o.cards=document.querySelectorAll('#gridVil .card').length;D.setModeRaw('play');
          D.buy('v:plot');D.buy('v:fire');o.farm=D.S.farm.length;o.deco=D.S.deco.plot||0;D.S.crops.sun=5;o.cook=D.canCook('stew');o.near=JSON.stringify(D.nearFarm());
          D.S.cMined=99;D.S.chestsOpened=1;D.S.day=5;for(let k=0;k<4;k++)D.villageDawn();D.S.phase='day';D.openNpc('pip');o.pip=document.querySelectorAll('#npcSv .sv').length;D.setModeRaw('play');D.openNpc('mira');o.mira=document.querySelectorAll('#npcSv .sv').length;D.setModeRaw('play');
          D.S.quest=35;D.tick(12);o.quest=D.S.quest;D.openJournal();o.pantry=document.getElementById('jP').classList.contains('hidden');D.setModeRaw('play');return o}""")
        check('Challenge: no Farm Plot in the Shop and buying it does nothing',not ch['card'] and ch['cards']==8 and ch['farm']==0 and ch['deco']==0,ch)
        check('Challenge: no cooking, no seed services, no farming quests, no pantry',ch['cook']==False and ch['near']=='null' and ch['pip']==2 and ch['mira']==3 and ch['quest']==38 and ch['pantry'],ch)
        # ---- a whole night: start it, clear the monsters and tick to the morning (the weather roll is pinned to a clear morning)
        NIGHT="""()=>{const D=__DH;D.setModeRaw('play');D.startNight(false);const r=Math.random;let k=0;Math.random=()=>.9;
          try{while(D.S.phase==='night'&&k<60){D.enemies.length=0;D.S.spawnQ=[];D.tick(1);k++}}finally{Math.random=r}
          const o={day:D.S.day,tut:D.S.tut,weather:D.S.weather,farm:D.S.farm.map(p=>p.c+':'+p.g).join(' ')};if(D.mode==='perk')D.pickPerk(0);D.setModeRaw('play');return o}"""
        # crops planted during the first-day tutorial grow at the first dawn (the dawn comes while the tutorial is still on);
        # after the tutorial and in a game without it, a crop grows one step per clear dawn, never two
        await ev("()=>{__DH.setModeRaw('menu');localStorage.removeItem('deephold_tut')}")
        tu=await ev("""()=>{const D=__DH;D.META.sel.mode='cozy';D.start(777,'m');const o={tut:D.S.tut};D.setModeRaw('play');D.S.tip=null;D.TQ.length=0;
          D.S.ore.c+=60;D.S.ore.i+=10;D.buy('v:plot');D.buy('v:plot');D.S.seeds.berry=1;D.plantCrop(0,'sun');D.plantCrop(1,'berry');o.farm=D.S.farm.map(p=>p.c+':'+p.g).join(' ');return o}""")
        t1=await ev(NIGHT);t1['after']=await ev("()=>{__DH.tick(2);return __DH.S.tut}");t2=await ev(NIGHT)
        await ev("()=>{__DH.setModeRaw('menu');localStorage.setItem('deephold_tut','1')}")
        await ev(SETUP,'cozy');n0=await ev("()=>{const D=__DH;D.buy('v:plot');D.S.seeds.berry=1;D.plantCrop(0,'berry');return {tut:D.S.tut,farm:D.S.farm.map(p=>p.c+':'+p.g).join(' ')}}")
        n1=await ev(NIGHT);n2=await ev(NIGHT)
        check('crops planted in the first-day tutorial grow at the first dawn; every crop grows one step per clear dawn, never two',
              tu['tut']==0 and tu['farm']=='sun:0 berry:0' and t1['tut']>=0 and t1['day']==2 and t1['farm']=='sun:1 berry:1' and t1['after']==-1 and t2['farm']=='sun:2 berry:2'
              and n0['tut']==-1 and n0['farm']=='berry:0' and n1['farm']=='berry:1' and n2['farm']=='berry:2' and n2['day']==3,[tu,t1,t2,n0,n1,n2])
        # the Core marker (deep straight below the Core by day) is drawn below the day/night panel, not under it;
        # the marker reads the panel's box about three times a second, so let a few frames run before recording
        await ev(SETUP,'cozy')
        await ev("()=>{const D=__DH,c=Math.floor((D.core.x+D.core.w/2)/20);D.P.x=c*20+3;D.P.y=(D.H-20)*20;D.P.vx=D.P.vy=0;D.tick(3)}");await pg.wait_for_timeout(500)
        mk=await ev("""()=>new Promise(res=>{const C=CanvasRenderingContext2D.prototype,o=C.fillText,rec=[];
          C.fillText=function(t,x,y){if(this.canvas.id==='game'&&/^\\d+m$/.test(String(t))){const m=this.getTransform();rec.push({t:String(t),x:m.e+x*m.a,y:m.f+y*m.d,s:m.d})}return o.apply(this,arguments)};
          requestAnimationFrame(()=>requestAnimationFrame(()=>{C.fillText=o;const D=__DH,cv=document.getElementById('game'),c=cv.getBoundingClientRect(),kx=c.width/cv.width,ky=c.height/cv.height,ph=document.getElementById('phase').getBoundingClientRect();
            res({phase:D.S.phase,mode:D.mode,panel:{l:Math.round(ph.left),r:Math.round(ph.right),b:Math.round(ph.bottom)},
              marks:rec.map(r=>({t:r.t,x:Math.round(c.left+r.x*kx),top:Math.round(c.top+(r.y-11*r.s)*ky),base:Math.round(c.top+r.y*ky)}))})}))})""")
        pn=mk['panel'];ms=mk['marks']
        check('deep below the Core by day, the Core marker sits below the day/night panel, not under it',
              mk['phase']=='day' and mk['mode']=='play' and len(ms)>0 and all(pn['l']<=m['x']<=pn['r'] and m['top']>pn['b'] for m in ms),mk)
        await ev("()=>__DH.setModeRaw('menu')")  # leave the game, so this page stops playing while the touch page runs
        # ---- touch (phone, landscape): the talk button opens the plot window and Plant is tappable
        ctx=await b.new_context(viewport={'width':844,'height':390},has_touch=True,is_mobile=True,device_scale_factor=2)
        tp=await ctx.new_page();tp.on('pageerror',lambda e: errs.append('PAGEERROR (touch): '+str(e)))
        await tp.goto(GAME);await tp.evaluate("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1')}");await tp.reload();await tp.wait_for_timeout(500)
        await tp.tap('#startBtn');await tp.wait_for_timeout(500);await tp.tap('#mdCozy');await tp.wait_for_timeout(800)
        await tp.evaluate("()=>{const D=__DH;D.S.tip=null;D.S.ore.c=99;D.S.ore.i=20;D.buy('v:plot')}");await tp.evaluate(GOTO,0);await tp.wait_for_timeout(300)
        vis=await tp.is_visible('#tbTalk')
        await tp.tap('#tbTalk');await tp.wait_for_timeout(500)
        tm=await tp.evaluate("()=>__DH.mode")
        box=await tp.eval_on_selector('#fmList [data-fm="p:sun"]',"e=>{const r=e.getBoundingClientRect();return [r.left,r.top,r.right,r.bottom]}")
        check('touch: the talk button shows at a plot and opens its window',vis and tm=='farm',[vis,tm])
        check('touch: the Plant button fits on a 844x390 screen',box[0]>=0 and box[1]>=0 and box[2]<=844 and box[3]<=390,box)
        await tp.tap('#fmList [data-fm="p:sun"]');await tp.wait_for_timeout(200)
        check('touch: tapping Plant plants',await tp.evaluate("()=>__DH.S.farm[0].c")=='sun')
        await ctx.close()
        if errs: print('\n'.join(errs))
        print('NO ERRORS' if not fails and not errs else f'FAILED: {fails} {len(errs)} page error(s)');await b.close()
asyncio.run(main())
