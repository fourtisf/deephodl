import os,sys,pathlib,json
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
OUT=pathlib.Path(__file__).resolve().parent/"out";OUT.mkdir(exist_ok=True)
import asyncio
from playwright.async_api import async_playwright
# v1.7 Hero screen (numbers approved by ALFA): gear (4 slots, 4 rarities, from chests and bosses), hero level and a 15-skill tree,
# 4 pets that level up with the nights spent together, and 3 daily missions. All of it lives in META, gives no bonus in the
# Daily and Weekly Challenges, and earns nothing in Peaceful. Night loot and night mission progress only count at dawn.
# Note: __DH.tick(n) runs n frames of 1/30 s (tick(30) = 1 second).
SETUP="""(a)=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode=a[1]||'challenge';D.META.sel.diff=0;D.META.sel.curses=[];D.META.sel.char='miner';D.start(a[0]);D.setModeRaw('play');D.S.tip=null;D.S.tut=-1;
  D.enemies.length=0;D.S.spawnQ=[];D.S.caveT=1e9;D.S.phase='day';D.P.tool=1}"""
RESET="""()=>{const D=__DH,M=D.META;D.setModeRaw('menu');M.gear={inv:[],eq:{},n:0};M.sk={};M.pets={own:['glim'],sel:'glim'};M.st.xp=0;M.lvSeen=1;M.shards=0;delete M.miss;D.heroFix()}"""
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        pg=await b.new_page(viewport={'width':1280,'height':720});errs=[];fails=[]
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        pg.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
        ev=pg.evaluate
        def check(name,ok,detail=''):
            print(('ok   ' if ok else 'FAIL ')+name+(f' -> {detail}' if detail!='' else ''))
            if not ok: fails.append(name)
        await pg.goto(GAME);await ev("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1')}");await pg.reload();await pg.wait_for_function("()=>!!window.__DH")
        # ---- numbers ----
        n=await ev("()=>{const D=__DH;return{g:D.GEAR,g2:D.GEAR2,rc:D.RAR_CHEST,rb:D.RAR_BOSS,sv:D.GEAR_SALV,mx:D.GEAR_MAX,sk:D.SKILLS.map(s=>[s.id,s.b,s.k,s.v]),pt:D.PETS.map(p=>[p.id,p.cost]),pv:D.PETV,ms:D.MISS.map(m=>[m.id,m.n])}}")
        check('gear: Helm +10/20/35/50 HP, Armor -3/6/10/15%, Boots +10/20/30/45% fuel, Ring +4/8/12/16% damage',
              n['g']['helm']['v']==[10,20,35,50] and n['g']['armor']['v']==[.03,.06,.1,.15] and n['g']['boots']['v']==[.1,.2,.3,.45] and n['g']['ring']['v']==[.04,.08,.12,.16],n['g'])
        check('Epic/Legendary also dig 10/20% faster; drop odds and salvage as approved',n['g2']=={'k':'mine','v':[0,0,.1,.2]} and n['rc']==[.6,.28,.1,.02] and n['rb']==[0,.6,.32,.08] and n['sv']==[1,2,4,8] and n['mx']==40)
        check('15 skills, 5 per branch',len(n['sk'])==15 and all(sum(1 for s in n['sk'] if s[1]==br)==5 for br in 'mfb'),n['sk'])
        check('pets Glim free, Bolt 60, Gloop 90, Digby 120',n['pt']==[['glim',0],['bolt',60],['gloop',90],['digby',120]])
        check('mission pool',n['ms']==[['kills',40],['mined',150],['chest',2],['nights',3],['boss',1],['elite',3]],n['ms'])
        # ---- level math ----
        lv=await ev("()=>{const D=__DH;let t=0;for(let l=1;l<30;l++)t+=D.xpNeed(l);return[D.lvOf(0),D.lvOf(99),D.lvOf(100),D.lvOf(249),D.lvOf(250),D.lvOf(t-1).l,D.lvOf(t),D.lvOf(t*9).l,t]}")
        check('level 1 at 0 XP, 2 at 100, 3 at 250, max 30',lv[0]['l']==1 and lv[1]['l']==1 and lv[2]=={'l':2,'cur':0,'need':150} and lv[3]['l']==2 and lv[4]['l']==3 and lv[5]==29 and lv[6]['l']==30 and lv[6]['need']==0 and lv[7]==30,lv)
        # ---- META repair ----
        fx=await ev("""()=>{const D=__DH,M=D.META;M.gear={inv:[{id:1,s:'helm',r:3},{id:2,s:'nope',r:0},{id:3,s:'ring',r:9},null],eq:{helm:1,ring:3,boots:7},n:0};M.sk={dig:9,zz:2};
          M.pets={own:['bolt','nope'],sel:'nope'};M.st.xp=99999;D.heroFix();const a=JSON.parse(JSON.stringify([M.gear,M.sk,M.pets]));
          M.st.xp=0;M.sk={dig:3};D.heroFix();return[a,M.sk]}""")
        check('a broken save is repaired: bad gear dropped, ranks capped, unknown pets removed, Glim always owned',
              fx[0][0]=={'inv':[{'id':1,'s':'helm','r':3}],'eq':{'helm':1},'n':1} and fx[0][1]=={'dig':3} and fx[0][2]=={'own':['glim','bolt'],'sel':'glim'},fx[0])
        check('skills worth more points than the level gives are reset',fx[1]=={},fx[1])
        # ---- skills ----
        await ev(RESET)
        sk=await ev("""()=>{const D=__DH,M=D.META;M.st.xp=250;const p0=D.skPts();D.heroAct('s:dig');D.heroAct('s:dig');D.heroAct('s:dig');const p1=D.skPts(),r1=M.sk.dig|0;
          M.st.xp=2000;for(let i=0;i<5;i++)D.heroAct('s:dig');const r2=M.sk.dig;D.heroAct('r');return[p0,p1,r1,r2,D.skPts(),D.lvOf(2000).l-1]}""")
        check('level 3 = 2 skill points; you cannot spend more than you have; 3 ranks max; reset gives them back',sk[0]==2 and sk[1]==0 and sk[2]==2 and sk[3]==3 and sk[4]==sk[5],sk)
        # ---- bonuses in a game ----
        await ev(RESET)
        await ev(SETUP,[11]);base=await ev("()=>{const D=__DH,B=D.BSTYLES[0][1];return{hp:D.P.maxHp,core:D.core.maxHp,c:D.S.ore.c,bo:D.S.bombs,fuel:D.fuelMax(),wall:D.tileHP(B),cost:D.tCost('bolt'),dmg:D.wStat('blaster').dmg}}")
        await ev("""()=>{const D=__DH,M=D.META;M.st.xp=1e6;M.sk={kit:3,demo:3,tough:3,guard:3,wall:3,deal:3,sharp:3,tank:3};
          for(const s of ['helm','armor','boots','ring']){const it=D.gearKeep({s,r:3});M.gear.eq[s]=it.id}}""")
        await ev(SETUP,[11]);await ev("()=>__DH.tick(2)")
        hb=await ev("()=>{const D=__DH,B=D.BSTYLES[0][1];return{hp:D.P.maxHp,core:D.core.maxHp,c:D.S.ore.c,bo:D.S.bombs,fuel:D.fuelMax(),wall:D.tileHP(B),cost:D.tCost('bolt'),dmg:D.wStat('blaster').dmg,dr:D.heroV('dr'),mine:D.heroV('mine'),hv:D.heroV('hp')}}")
        check('max health +50 (Legendary Helm) +24 (Tough 3)',hb['hp']==base['hp']+74,[base['hp'],hb['hp']])
        check('Core max health +60 (Core Guard 3)',hb['core']==base['core']+60,[base['core'],hb['core']])
        check('new game: +15 Copper (Prospector 3) and +3 bombs (Demolisher 3)',hb['c']==base['c']+15 and hb['bo']==base['bo']+3,[base,hb])
        check('jetpack fuel +45% +24%',abs(hb['fuel']-base['fuel']*1.69)<1e-9,[base['fuel'],hb['fuel']])
        check('wall health +24% (Strong Walls 3)',abs(hb['wall']-base['wall']*1.24)<1e-6,[base['wall'],hb['wall']])
        check('weapon damage x1.16 (Ring) x... +12% (Sharp Shots 3)',abs(hb['dmg']-base['dmg']*1.28)<1e-6,[base['dmg'],hb['dmg']])
        tc=await ev("()=>{const D=__DH,b=D.TDEF.bolt.base,m=(1+.25*(D.S.owned.bolt||0))*(D.S.mods.tcost||1)*.91,o={};for(const r in b)o[r]=Math.ceil(b[r]*m-1e-9);return o}")
        check('turret cost -9% (Good Deal 3)',hb['cost']==tc,[base['cost'],hb['cost'],tc])
        check('damage taken -15% (Legendary Armor), digging +20% (Legendary gear, counted once per piece)',abs(hb['dr']-.15)<1e-9 and abs(hb['mine']-.8)<1e-9,[hb['dr'],hb['mine']])
        hu=await ev("()=>{const D=__DH;D.P.inv=0;D.P.hp=D.P.maxHp;const h=D.P.hp;D.hurtPlayer(20,0);return h-D.P.hp}")
        check('a 20 damage hit takes 17',abs(hu-17)<1e-9,hu)
        # saved and loaded: the bonus is not stacked, and it follows the gear
        sv=await ev("()=>{const D=__DH;D.P.hp=D.P.maxHp;D.save();D.setModeRaw('menu');D.load('ch');D.setModeRaw('play');D.tick(2);const a=[D.P.maxHp,D.S.ore.c,D.S.bombs];D.save();D.load('ch');D.tick(2);return a.concat([D.P.maxHp,D.S.ore.c])}")
        check('save and load twice: max health, Copper and bombs are not given again',sv[0]==hb['hp'] and sv[3]==hb['hp'] and sv[1]==sv[4] and sv[1]==hb['c'],sv)
        uq=await ev("()=>{const D=__DH;D.heroAct('u:helm');D.skinFix();const a=D.P.maxHp;D.heroAct('e:'+D.META.gear.inv.find(g=>g.s==='helm').id);D.skinFix();return[a,D.P.maxHp]}")
        check('taking the helm off removes 50 max health, wearing it adds it back',uq==[hb['hp']-50,hb['hp']],uq)
        cd=await ev("""()=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode='daily';D.start(0);D.setModeRaw('play');D.S.tut=-1;D.save();D.setModeRaw('menu');D.META.sel.mode='cozy';D.cont('dy');D.skinFix();return[D.P.maxHp,!!D.S.daily,D.heroV('hp')]}""")
        check('continuing a Daily from the menu after a Cozy game: still no hero bonus',cd==[base['hp'],True,0],cd)
        await ev("()=>{const D=__DH;D.setModeRaw('menu');localStorage.removeItem('deephold_save_dy')}")
        dy=await ev(SETUP,[0,'daily']);dy=await ev("()=>{const D=__DH;D.tick(2);return[D.heroV('hp'),D.heroV('dmg'),D.P.maxHp,D.petOn(),D.fuelMax()===D.S.fuelMax]}")
        check('Daily Challenge: no hero bonus and no pet',dy[0]==0 and dy[1]==0 and dy[2]==base['hp'] and dy[3]=='' and dy[4],dy)
        await ev("()=>{__DH.setModeRaw('menu')}")
        # ---- XP and loot ----
        await ev(RESET)
        await ev(SETUP,[12])
        xp=await ev("""()=>{const D=__DH,M=D.META;const md=D.missDay();md.done=md.ids.slice();md.bonus=true;const x0=M.st.xp||0;const e=D.spawnAt('crawler',D.P.x+600,D.P.y-200);e.hp=1;D.hurtEnemy(e,99);const x1=M.st.xp;
          const inv0=M.gear.inv.length;const t=D.spawnAt('titan',D.P.x+800,D.P.y-200);t.hp=1;D.hurtEnemy(t,99);return[x1-x0,M.st.xp-x1,M.gear.inv.length-inv0,M.gear.inv.slice(-1)[0]]}""")
        check('a kill by day gives 1 XP, a boss 51 XP and always a Rare or better gear',xp[0]==1 and xp[1]==51 and xp[2]==1 and xp[3]['r']>=1,xp)
        ch=await ev("""()=>{const D=__DH,M=D.META;const c=D.chests.find(c=>!c.open);const r=Math.random;Math.random=()=>.1;const n0=M.gear.inv.length;
          D.openChest(c);Math.random=r;const sv=JSON.parse(localStorage.getItem('deephold_save_ch')||'null');return[M.gear.inv.length-n0,M.gear.inv.slice(-1)[0],JSON.parse(localStorage.getItem('deephold_meta')).gear.inv.length===M.gear.inv.length]}""")
        check('a chest with gear by day: kept at once and saved',ch[0]==1 and ch[1]['r']==0 and ch[2],ch)
        nt=await ev("""()=>{const D=__DH,M=D.META;D.S.day=2;D.startNight(false);D.enemies.length=0;D.S.spawnQ=[];const n0=M.gear.inv.length;D.gearFound(D.RAR_BOSS);const a=[M.gear.inv.length-n0,D.NGEAR.length];
          D.startNight(false);a.push(D.NGEAR.length);D.enemies.length=0;D.S.spawnQ=[];D.gearFound(D.RAR_BOSS);D.endNight();a.push(M.gear.inv.length-n0,D.NGEAR.length);return a}""")
        check('gear found at night is yours at dawn; replaying the night does not give it twice',nt==[0,1,0,1,0],nt)
        full=await ev("""()=>{const D=__DH,M=D.META;while(M.gear.inv.length<40)D.gearKeep({s:'ring',r:0});const s0=M.shards;D.gearKeep({s:'helm',r:2});return[M.gear.inv.length,M.shards-s0]}""")
        check('full bag (40): new gear is broken down for its Shards',full==[40,4],full)
        sl=await ev("""()=>{const D=__DH,M=D.META;const s0=M.shards,g=M.gear.inv.find(g=>g.r===0);D.heroAct('x:'+g.id);const a=M.shards-s0;const c=M.gear.inv.filter(g=>g.r===0).length;const s1=M.shards;D.heroAct('xa');
          return[a,M.shards-s1,c,M.gear.inv.filter(g=>g.r===0).length]}""")
        check('break down: Common gives 1 Shard; "break down all Common" clears them',sl[0]==1 and sl[1]==sl[2] and sl[3]==0,sl)
        await ev("()=>{__DH.setModeRaw('menu')}")
        # ---- daily missions ----
        await ev(RESET)
        md=await ev("()=>{const D=__DH;const a=D.missDay();const b=D.missDay();return[a.ids,a.k===D.dayKey(),JSON.stringify(a)===JSON.stringify(b)]}")
        check('3 different missions for today, the same every time',len(set(md[0]))==3 and md[1] and md[2],md)
        await ev(SETUP,[13])
        ms=await ev("""()=>{const D=__DH,M=D.META;M.miss={k:D.dayKey(),ids:['kills','chest','mined'],base:{kills:M.st.q_kills||0,chest:M.st.q_chest||0,mined:M.st.q_mined||0},done:[],bonus:false};
          const s0=M.shards,x0=M.st.xp||0;D.stAdd('kills',39);const a=[M.miss.done.length];D.stAdd('kills');a.push(M.miss.done.slice(),M.shards-s0,(M.st.xp||0)-x0);
          const g0=M.gear.inv.length;D.stAdd('chest',2);D.stAdd('mined',150);a.push(M.miss.done.length,M.miss.bonus,M.shards-s0,M.gear.inv.length-g0,M.gear.inv.slice(-1)[0].r);return a}""")
        check('mission done: +5 Shards and +50 XP',ms[0]==0 and ms[1]==['kills'] and ms[2]==5 and ms[3]==50,ms)
        check('all 3 done: +10 Shards more and a Rare or better gear',ms[4]==3 and ms[5] and ms[6]==25 and ms[7]==1 and ms[8]>=1,ms)
        mn=await ev("""()=>{const D=__DH,M=D.META;M.miss={k:D.dayKey(),ids:['kills','nights','boss'],base:{kills:M.st.q_kills||0,nights:M.st.q_nights||0,boss:M.st.q_boss||0},done:[],bonus:false};
          D.S.day=2;D.startNight(false);D.enemies.length=0;D.S.spawnQ=[];D.stAdd('kills',40);const a=[M.miss.done.length,D.missProg('kills')];D.endNight();a.push(M.miss.done.slice(),D.missProg('nights'));return a}""")
        check('night progress shows at once and counts at dawn; a night counts for "Survive nights"',mn[0]==0 and mn[1]==40 and mn[2]==['kills'] and mn[3]==1,mn)
        await ev(SETUP,[14,'peace'])
        pc=await ev("""()=>{const D=__DH,M=D.META;const q=M.st.q_mined||0,x=M.st.xp||0,g=M.gear.inv.length;D.stAdd('mined',5);D.gearFound(D.RAR_BOSS);return[(M.st.q_mined||0)-q,(M.st.xp||0)-x,M.gear.inv.length-g,!!D.S.peace]}""")
        check('Peaceful: no mission progress, no XP, no gear',pc==[0,0,0,True],pc)
        await ev("()=>{__DH.setModeRaw('menu')}")
        # ---- pets ----
        await ev(RESET)
        pb=await ev("""()=>{const D=__DH,M=D.META;M.shards=59;D.heroAct('pb:bolt');const a=[M.pets.own.includes('bolt')];M.shards=100;D.heroAct('pb:bolt');a.push(M.pets.own.includes('bolt'),M.shards,M.pets.sel);
          M.st.pn_bolt=0;a.push(D.petLv('bolt'));M.st.pn_bolt=3;a.push(D.petLv('bolt'),D.petM('bolt'));M.st.pn_bolt=25;a.push(D.petLv('bolt'),D.petM('bolt'));M.st.pn_bolt=0;return a}""")
        check('Bolt costs 60 Shards and comes along when bought',pb[0]==False and pb[1] and pb[2]==40 and pb[3]=='bolt',pb)
        check('pet level 1 at 0 nights, 2 at 3, 5 at 25 (+20% each)',pb[4]==1 and pb[5]==2 and abs(pb[6]-1.2)<1e-9 and pb[7]==5 and abs(pb[8]-1.8)<1e-9,pb)
        await ev(SETUP,[15])
        bz=await ev("""()=>{const D=__DH;D.tick(10);const e=D.spawnAt('brute',D.P.x+60,D.P.y-40);e.hp=e.maxHp=1e6;e.spd=0;e.vx=0;D.P.tool=2;D.turrets.length=0;const h=e.hp;D.tick(91);return[h-e.hp,D.HPET.on]}""")
        check('Bolt zaps a near monster for 4 damage a second',bz[1]=='bolt' and 10<=bz[0]<=14,bz)
        pn=await ev("()=>{const D=__DH,M=D.META;const n=M.st.pn_bolt||0;D.S.day=2;D.startNight(false);D.enemies.length=0;D.S.spawnQ=[];D.endNight();D.setModeRaw('play');D.S.phase='day';return(M.st.pn_bolt||0)-n}")
        check('the pet with you gets a night when the night ends',pn==1,pn)
        gl=await ev("""()=>{const D=__DH,M=D.META;M.pets.own.push('gloop','digby');M.pets.sel='gloop';D.tick(2);D.P.hp=10;D.P.lastHurt=D.S.time;D.tick(91);const h=D.P.hp-10;
          M.pets.sel='digby';D.S.phase='day';D.tick(2);const c=D.S.ore.c;D.tick(30*30+5);const g=D.S.ore.c-c;M.pets.sel='glim';D.tick(2);return[h,g,D.petMagnet(),D.HPET.on]}""")
        check('Gloop heals 1 health every 3 s; Digby brings 2 Copper every 30 s by day; Glim pulls ore from 8 tiles',gl[0]>=1 and gl[0]<=2 and gl[1]==2 and gl[2]==8 and gl[3]=='glim',gl)
        await ev("()=>{__DH.setModeRaw('menu')}")
        # ---- review fixes ----
        await ev(RESET)
        await ev(SETUP,[16])
        pk=await ev("""()=>{const D=__DH,M=D.META;D.S.day=2;D.startNight(false);D.enemies.length=0;D.S.spawnQ=[];D.gearFound(D.RAR_BOSS);D.endNight();
          const sv=JSON.parse(localStorage.getItem('deephold_save_ch'));const o=D.perkOpts.map(p=>p.id);const g=M.gear.inv.length,x=M.st.xp;
          D.setModeRaw('menu');D.cont('ch');return[sv.S.day,sv.S.perkDue,D.mode,JSON.stringify(D.perkOpts.map(p=>p.id))===JSON.stringify(o),M.gear.inv.length-g,M.st.xp-x,D.S.day]}""")
        check('after a night the game is saved with its rewards; closing on the perk screen does not replay the night or reroll the perks',
              pk[0]==3 and pk[1]==2 and pk[2]=='perk' and pk[3] and pk[4]==0 and pk[5]==0 and pk[6]==3,pk)
        rr=await ev("""()=>{const D=__DH;D.S.rerolls=1;document.getElementById('rerollBtn').click();const o=JSON.stringify(D.perkOpts.map(p=>p.id));const sv=JSON.parse(localStorage.getItem('deephold_save_ch'));
          D.setModeRaw('menu');D.cont('ch');return[sv.S.rerolls,JSON.stringify(D.perkOpts.map(p=>p.id))===o,D.S.rerolls,D.S.lastReward]}""")
        check('a reroll is saved at once (closing the game does not give it back); the dawn banner keeps the Copper reward',rr[0]==0 and rr[1] and rr[2]==0 and rr[3]==6+2*3,rr)
        await ev("()=>{const D=__DH;D.pickPerk(0);D.setModeRaw('play');D.S.phase='day'}")
        lv=await ev("""()=>{const D=__DH;D.S.day=4;D.startNight(false);D.enemies.length=0;D.S.spawnQ=[];D.stAdd('kills',30);D.gearFound(D.RAR_BOSS);D.leaveRun();const a=[JSON.stringify(D.NST),D.NGEAR.length];D.onPress&&0;return a}""")
        await pg.wait_for_timeout(200)
        await ev("()=>{const y=document.querySelector('#askYes');if(y)y.click()}");await pg.wait_for_timeout(200)
        lv2=await ev("()=>[JSON.stringify(__DH.NST),__DH.NGEAR.length,__DH.mode]")
        check('leaving in the middle of a night throws its records and loot away',lv2[0]=='{}' and lv2[1]==0 and lv2[2]=='menu',[lv,lv2])
        rl=await ev("""()=>{const D=__DH,M=D.META;M.miss={k:'2000-01-01',ids:['kills','mined','chest'],base:{},done:[],bonus:false};D.setModeRaw('menu');D.META.sel.mode='challenge';D.start(17);D.setModeRaw('play');D.S.tut=-1;D.S.tip=null;
          D.S.day=2;D.S.phase='day';D.startNight(false);D.enemies.length=0;D.S.spawnQ=[];M.miss.k='2000-01-01';const pre={};for(const k of ['kills','mined','chest','boss','elite','nights'])pre[k]=M.st['q_'+k]||0;
          for(const k of ['kills','mined','chest','boss','elite'])D.stAdd(k,1);D.endNight();return[M.miss.k===D.dayKey(),M.miss.ids.every(id=>M.miss.base[id]===pre[id])]}""")
        check('a night across UTC midnight counts for the new day',rl==[True,True],rl)
        await ev("()=>{const D=__DH;D.pickPerk(0)}")
        nt2=await ev("""()=>{const D=__DH,M=D.META;M.st.xp=(M.st.xp||0);const l=D.lvOf(M.st.xp).l;M.lvSeen=l;M.st.xp+=D.xpNeed(l)+1;D.heroTick();D.closeHero();D.openHero('ms');
          return[document.querySelector('#hrNote').classList.contains('hidden'),document.querySelector('#hrNote').textContent]}""")
        check('hero notices not seen in a game show on the Hero screen',nt2[0]==False and len(nt2[1])>3,nt2)
        await ev("()=>{__DH.closeHero()}")
        # ---- level up toast and the screen ----
        await ev(RESET)
        await ev("()=>{const D=__DH,M=D.META;M.st.xp=900;D.heroTick();for(let i=0;i<6;i++)D.gearKeep(D.gearRoll(D.RAR_CHEST));D.closeHero()}")
        btn=await pg.inner_text('#heroBtn')
        check('the menu button shows the level and the free skill points',('Lv 5' in btn) and ('4' in btn),btn)
        await pg.click('#heroBtn');await pg.wait_for_timeout(500)
        check('the Hero screen opens from the main menu',await ev("()=>__DH.mode")=='hero')
        for t in ['gear','sk','pet','ms']:
            await pg.click(f'[data-hero="t:{t}"]');await pg.wait_for_timeout(250)
        await pg.screenshot(path=str(pathlib.Path(os.environ.get('SHOT_DIR',str(OUT)))/'hero.png'))
        await pg.click('[data-hero="t:gear"]');await pg.wait_for_timeout(200)
        await pg.click('#hrBody [data-hero^="e:"]');await pg.wait_for_timeout(200)
        check('Wear puts the gear in its slot',len(await ev("()=>Object.keys(__DH.META.gear.eq)"))==1)
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(300)
        check('Escape goes back to the main menu',await ev("()=>__DH.mode")=='menu')
        # every language: no left-over English or raw keys on the four tabs
        import re
        RAW=re.compile(r'\b(?:[a-z]{1,4}_[a-z0-9_]+)\b')
        bad={}
        for lg in ['id','es','zh','pt','ru','de','ja']:
            await ev(f"()=>{{document.querySelector('#langSw [data-lang=\"{lg}\"]').click()}}");await pg.wait_for_timeout(200)
            await pg.click('#heroBtn');await pg.wait_for_timeout(300)
            for t in ['gear','sk','pet','ms']:
                await pg.click(f'[data-hero="t:{t}"]');await pg.wait_for_timeout(150)
                txt=await pg.inner_text('#hero')
                hits=RAW.findall(txt)+[w for w in ['undefined','NaN','Skills','Missions','Gear','Wear','Learn','Take along','Break down'] if re.search(r'(?<![A-Za-z])'+w+r'(?![A-Za-z])',txt)]
                if hits: bad[lg+'/'+t]=hits
            await pg.keyboard.press('Escape');await pg.wait_for_timeout(200)
        await ev("()=>{document.querySelector('#langSw [data-lang=\"en\"]').click()}")
        check('Indonesian, Spanish and Chinese: no left-over English or raw keys',not bad,bad)
        pad=await ev("()=>{const D=__DH;D.openHero('sk');return[...document.querySelectorAll('#hero [data-hero]')].length>0}")
        check('the Hero buttons carry data-hero keys for the gamepad',pad)
        du=await ev("""()=>{const D=__DH;D.closeHero();D.setModeRaw('menu');D.META.sel.mode='challenge';D.start(18);D.setModeRaw('play');D.S.tut=-1;D.S.tip=null;D.TQ.length=0;
          const r=Math.random;Math.random=()=>.1;D.gearFound([1,0,0,0]);D.gearFound([1,0,0,0]);Math.random=r;const q=D.TQ.length,same=D.TQ[0]===D.TQ[1];D.setModeRaw('menu');D.openHero('gear');return[q,document.querySelectorAll('#hrNote div').length,same]}""")
        check('two identical gear notices both reach the Hero screen',du[1]==du[0]==2 and du[2],du)
        await ev("()=>{__DH.closeHero()}")
        # gamepad: after Wear the focus moves to the worn item's Take off button
        await ev("""()=>{window.__gp={id:'Mock Xbox Controller',connected:true,axes:[0,0,0,0],buttons:Array.from({length:17},()=>({pressed:false,value:0}))};navigator.getGamepads=()=>[window.__gp];
          const D=__DH,M=D.META;M.gear.eq={};D.closeHero();D.openHero('gear')}""")
        await pg.wait_for_timeout(300)
        async def btn(i,on): await ev(f"()=>{{__gp.buttons[{i}].pressed={str(on).lower()};__gp.buttons[{i}].value={1 if on else 0}}}")
        await btn(13,True);await pg.wait_for_timeout(120);await btn(13,False);await pg.wait_for_timeout(120)
        slot=await ev("()=>{const b=document.querySelector('#hrBody [data-hero^=\"e:\"]');b.focus();const g=__DH.META.gear.inv.find(x=>x.id===+b.dataset.hero.slice(2));return g.s}")
        await btn(0,True);await pg.wait_for_timeout(150);await btn(0,False);await pg.wait_for_timeout(150)
        fk=await ev("()=>document.activeElement&&document.activeElement.dataset.hero")
        check('gamepad: after Wear the focus is on the worn item',fk=='u:'+slot,[fk,slot])
        await ev("()=>{__DH.closeHero()}")
        print(len(errs),'page error(s)');[print(e) for e in errs[:10]]
        await b.close()
        print('NO ERRORS' if not fails and not errs else 'FAILED: '+str(fails))
        if fails or errs: sys.exit(1)
asyncio.run(main())
