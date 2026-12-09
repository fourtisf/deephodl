import os,sys,pathlib,json
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# New content: unlockable perks and their effects, elite monsters, the longer quest chain, the two extra villagers,
# the three extra decorations, the daily challenge (same world, own save, best score), interface size, resource shapes.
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
        await ev("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_meta',JSON.stringify({shards:300}))}");await pg.reload();await pg.wait_for_timeout(500)
        # ---- locked perks: out of the pool until unlocked in the Rift Lab
        locked=await ev("()=>__DH.PERKS.filter(p=>p.lock).map(p=>p.id)")
        check('8 new perks are locked at first',len(locked)==8 and not await ev("()=>__DH.perkPool().some(p=>p.lock)"),locked)
        await pg.click('#labBtn');await pg.wait_for_timeout(700)
        check('Rift Lab lists the new perks',await pg.locator('#gridUnl .card').count()==8)
        await pg.click('[data-lab="k:range"]');await pg.wait_for_timeout(300)
        m=await ev("()=>({sh:__DH.META.shards,unl:__DH.META.unl})");check('unlocking costs shards and is remembered',m['sh']==280 and m['unl'].get('range')==1,m)
        check('unlocked perk joins the pool',await ev("()=>__DH.perkPool().some(p=>p.id==='range')") and not await ev("()=>__DH.perkPool().some(p=>p.id==='armor')"))
        for k in ['armor','magnet','mason','shield','bargain','medic','blast']: await pg.click(f'[data-lab="k:{k}"]');await pg.wait_for_timeout(120)
        check('all eight unlocked',await ev("()=>__DH.PERKS.filter(p=>p.lock).every(p=>__DH.META.unl[p.id])") and await ev("()=>__DH.META.shards")==300-160,await ev("()=>__DH.META.shards"))
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(300)
        await pg.click('#startBtn');await pg.wait_for_timeout(500);await pg.click('#mdCozy');await pg.wait_for_timeout(800)
        # ---- perk effects
        r=await ev("""()=>{const D=__DH,P=id=>D.PERKS.find(p=>p.id===id),o={};D.S.ore.c=200;D.S.ore.i=200;
          const c=Math.floor(D.core.x/20),T=D.tiles,top=x=>{let y=0;while(!T[y*240+x])y++;return y},put=(k,tx)=>{D.openShop();D.buy('t:'+k);D.mouse.x=tx*20+10-D.cam.x;D.mouse.y=(top(tx)-1)*20+10-D.cam.y;D.tryPlace()};
          put('bolt',c+4);put('spike',c+6);const bolt=D.turrets.find(t=>t.type==='bolt'),spike=D.turrets.find(t=>t.type==='spike');
          o.range0=D.tStat(bolt).range;o.spike0=D.tStat(spike).range;P('range').a();o.range1=D.tStat(bolt).range;o.spike1=D.tStat(spike).range;
          o.cost0=D.tCost('bolt').c;P('bargain').a();o.cost1=D.tCost('bolt').c;
          D.P.hp=100;D.P.inv=0;D.hurtPlayer(20,0);o.hit0=100-D.P.hp;P('armor').a();D.P.hp=100;D.P.inv=0;D.hurtPlayer(20,0);o.hit1=100-D.P.hp;
          D.core.hp=400;D.damageCore(100);o.core0=400-D.core.hp;P('shield').a();D.core.hp=400;D.damageCore(100);o.core1=400-D.core.hp;
          P('medic').a();P('mason').a();P('blast').a();P('magnet').a();o.mods={medic:D.S.mods.medic,mason:D.S.mods.mason,blast:D.S.mods.blast,magnet:D.S.mods.magnet};
          D.P.inv=0;D.P.hp=50;D.P.x=D.core.x+70;D.P.y=D.core.y;D.P.vy=0;D.tick(90);o.healed=D.P.hp-50;return o}""")
        check('Long Barrels: +1 range, traps unchanged',r['range1']==r['range0']+1 and r['spike1']==r['spike0'],[r['range0'],r['range1']])
        check('Bargain: turrets cheaper',r['cost1']<r['cost0'],[r['cost0'],r['cost1']])
        check('Thick Suit: 20% less damage',abs(r['hit0']-20)<.01 and abs(r['hit1']-16)<.01,[r['hit0'],r['hit1']])
        check('Core Shield: 15% less damage',abs(r['core0']-100)<.01 and abs(r['core1']-85)<.01,[r['core0'],r['core1']])
        check('Field Medic heals over time',2<r['healed']<4,r['healed']);check('other perk values set',r['mods']=={'medic':1,'mason':10,'blast':1.25,'magnet':2},r['mods'])
        b0=await ev("()=>__DH.S.ore.b")
        await ev("()=>{const D=__DH;D.startNight(false);D.tick(30);D.enemies.length=0;D.S.spawnQ=[];D.tick(30)}");await pg.wait_for_timeout(400)
        check('Mason: +10 blocks in the morning',await ev("()=>__DH.S.ore.b")-b0==10)
        if await ev("()=>__DH.mode")=='perk': await ev("()=>__DH.pickPerk(0)");await pg.wait_for_timeout(200)
        # ---- elite monsters
        el=await ev("""()=>{const D=__DH,o={};D.S.day=8;let elites=0,bad=0,total=0;
          for(let k=0;k<25;k++){D.S.phase='day';D.startNight(false);total+=D.S.spawnQ.length;for(const q of D.S.spawnQ){if(q.elite){elites++;if(!['crawler','brute','spitter','flyer','burrower'].includes(q.type))bad++}}if(D.S.nightTotal!==D.S.spawnQ.length)bad++;D.S.spawnQ=[];D.enemies.length=0}
          D.S.phase='night';D.S.spawnQ=[];const n=D.spawnEdge('crawler',1,false),e=D.spawnEdge('crawler',1,true);o.hp=[n.maxHp,e.maxHp];o.warn=D.S.eliteWarn;
          const c0=D.S.ore.c,i0=D.S.ore.i;e.hp=1;D.spawnAt;D.enemies.forEach(x=>{if(x!==e&&x!==n)x.dead=true});return Object.assign(o,{elites,bad,total,c0,i0})}""")
        check('elites appear from night 4 and only regular monsters',el['elites']>0 and el['bad']==0,{'elites':el['elites'],'spawns':el['total']})
        check('elite has double health and the player is told once',abs(el['hp'][1]-2*el['hp'][0])<.01 and el['warn']==True,el['hp'])
        await ev("()=>{const D=__DH,e=D.enemies.find(x=>x.elite);D.P.x=e.x-40;D.P.y=e.y-20;D.mouse.x=e.x+8-D.cam.x;D.mouse.y=e.y+8-D.cam.y}")
        k=await ev("()=>{const D=__DH;for(const e of D.enemies)e.hp=.01;D.tick(120);return {elite:D.S.kt.elite||0,c:D.S.ore.c,i:D.S.ore.i,left:D.enemies.length}}")
        check('defeating an elite gives extra ore',k['elite']>=1 and k['c']>=el['c0']+3 and k['i']>=el['i0']+1,k)
        await ev("()=>{const D=__DH;D.enemies.length=0;D.S.spawnQ=[];D.tick(30)}");await pg.wait_for_timeout(400)
        # wait until the morning has really started (the dawn can take longer on a busy machine)
        for _ in range(40):
            md=await ev("()=>{const D=__DH;if(D.mode==='perk')D.pickPerk(0);return D.mode+'/'+D.S.phase}")
            if md=='play/day': break
            await pg.wait_for_timeout(150)
        # ---- quests go on after the first 21
        q=await ev("()=>{const D=__DH;if(D.mode==='perk')D.pickPerk(0);D.S.quest=21;D.S.day=13;const x0=D.S.ore.x;for(let k=0;k<150&&D.S.quest===21;k++)D.tick(1);return {n:D.QUESTS.length,quest:D.S.quest,gain:D.S.ore.x-x0,mode:D.mode,dead:!!D.P.dead}}")
        # 35 quests until v1.4; v1.5 appends 3 farming quests (35-37) and 4 Rift quests (38-41)
        check('42 quests, and the chain continues',q['n']==42 and q['quest']>=22 and q['gain']>=6,q)
        # ---- two more villagers and their services
        v=await ev("()=>{const D=__DH;D.S.maxD=40;D.S.cMined=99;D.S.chestsOpened=1;for(const t of D.turrets)D.upgradeTurret(t);for(let k=0;k<6;k++)D.villageDawn();return Object.keys(D.S.vil)}")
        check('five villagers arrive',sorted(v)==['brann','mira','pip','rook','tova'],v)
        await ev("()=>{__DH.S.phase='day';__DH.openNpc('tova')}");await pg.wait_for_timeout(500)
        check('Tova has two services with text',await pg.locator('#npcSv .sv').count()==2 and len(await pg.inner_text('#npcSv'))>30)
        await pg.click('#npcSv [data-sv="0"]');await pg.wait_for_timeout(300)
        check('treasure tip marks a chest',await ev("()=>__DH.chests.filter(c=>c.mark).length")==1)
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(200)
        t0=await ev("()=>__DH.tStat(__DH.turrets[0]).rate");sh0=await ev("()=>__DH.META.shards")
        await ev("()=>{__DH.S.ore.c=100;__DH.S.ore.x=10;__DH.openNpc('rook')}");await pg.wait_for_timeout(400)
        await pg.click('#npcSv [data-sv="0"]');await pg.wait_for_timeout(200);await pg.click('#npcSv [data-sv="1"]');await pg.wait_for_timeout(200)
        check('Rook: turrets 15% faster tonight',abs(await ev("()=>__DH.tStat(__DH.turrets[0]).rate")/t0-1.15)<.001)
        check('Rook: crystals for shards',await ev("()=>__DH.META.shards")==sh0+2 and await ev("()=>__DH.S.ore.x")==7)
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(200)
        # Mira: the HUD is hidden behind the dialog, so the dialog shows what you have and what a purchase gave (ALFA thought BUY did nothing)
        await ev("()=>{__DH.S.ore.c=100;__DH.S.ore.i=20;__DH.openNpc('mira')}");await pg.wait_for_timeout(400)
        hv0=await pg.inner_text('#npcHave')
        await pg.click('#npcSv [data-sv="0"]');await pg.wait_for_timeout(250)
        got=await ev("()=>[...document.querySelectorAll('#npcSv .got')].map(e=>e.textContent).join('|')")
        check('Mira: BUY trades 12 Copper for 3 Iron',await ev("()=>[__DH.S.ore.c,__DH.S.ore.i]")==[88,23])
        check('Mira: the row says what came in',got=='+3 Iron',got)
        check('Mira: the have line shows the new amounts','100' in hv0 and '88' in await pg.inner_text('#npcHave') and '23' in await pg.inner_text('#npcHave'))
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(200)
        # ---- three more decorations
        dz=await ev("""()=>{const D=__DH;D.S.ore.c=300;D.S.ore.i=300;D.S.ore.x=50;const c0=D.comfort();for(const k of ['well','mill','statue'])D.buy('v:'+k);
          const b0=D.S.ore.b;D.P.hp=10;D.villageDawn();return {deco:Object.keys(D.S.deco),gain:D.comfort()-c0,blocks:D.S.ore.b-b0,hp:D.P.hp,max:D.P.maxHp}}""")
        check('well, windmill and statue can be built',all(x in dz['deco'] for x in ['well','mill','statue']) and dz['gain']==3,dz['deco'])
        check('windmill gives blocks, well heals in the morning',dz['blocks']==6 and dz['hp']==dz['max'],dz)
        await ev("()=>{const D=__DH;D.P.x=D.core.x+70;D.P.y=D.core.y;D.P.vy=0;D.S.phase='day';D.tick(30)}");await pg.wait_for_timeout(600)
        await pg.keyboard.press('b');await pg.wait_for_timeout(700)
        check('shop shows 9 decorations with names (8 + Farm Plot in Cozy)',await pg.locator('#gridVil .card').count()==9)
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(300)
        # ---- interface size and resource shapes
        z0=await ev("()=>parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--z'))")
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(300);await pg.click('#pSetBtn');await pg.wait_for_timeout(500);await pg.click('#tSize');await pg.wait_for_timeout(300)
        z1=await ev("()=>parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--z'))")
        check('interface size option scales the UI and is saved',z1>z0*1.1 and await ev("()=>JSON.parse(localStorage.getItem('deephold_set')).ui")==1.15,[z0,z1])
        await pg.click('#tSize');await pg.click('#tSize');await pg.wait_for_timeout(200);await pg.keyboard.press('Escape');await pg.wait_for_timeout(300)
        sh=await ev("()=>['c','i','x'].map(k=>{const s=getComputedStyle(document.querySelector('#chip-'+k+' .gem'));return s.borderRadius+'|'+(s.transform==='none'?'flat':'turned')})")
        check('resource icons differ by shape',len(set(sh))==3,sh)
        # ---- daily challenge: same world each time, own save slot, best score
        await pg.click('#pMenuBtn');await pg.wait_for_timeout(600)
        async def daily(first):
            await pg.click('#startBtn');await pg.wait_for_timeout(600)
            if first: await pg.click('#mdDaily')
            else:
                await pg.click('#mdDailyNew');await pg.wait_for_timeout(400);await pg.click('#askYes')
            await pg.wait_for_timeout(800)
            return await ev("()=>{const D=__DH,T=D.tiles;let h=0;for(let i=0;i<T.length;i++)h=(h*31+T[i])|0;return {h,daily:D.S.daily,cozy:D.S.cozy,key:D.dayKey(),mode:D.mode}}")
        d1=await daily(True);check('daily challenge starts with Challenge rules',d1['mode']=='play' and d1['daily']==d1['key'] and d1['cozy']==False,d1)
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(300);await pg.click('#pMenuBtn');await pg.wait_for_timeout(600)
        check('daily game has its own save',await ev("()=>!!localStorage.getItem('deephold_save_dy')&&!!localStorage.getItem('deephold_save')"))
        d2=await daily(False);check('the daily world is the same every time',d2['h']==d1['h'],[d1['h'],d2['h']])
        await ev("()=>{const D=__DH;D.S.day=4;D.S.kills=12;D.gameOver()}");await pg.wait_for_timeout(600)
        check('losing the daily ends only the daily game',await ev("()=>__DH.mode")=='over' and await ev("()=>!localStorage.getItem('deephold_save_dy')&&!!localStorage.getItem('deephold_save')"))
        check('best score of the day is kept',await ev("()=>__DH.META.daily.n")==3)
        await ev("()=>__DH.setModeRaw('menu')");await pg.reload();await pg.wait_for_timeout(600);await pg.click('#startBtn');await pg.wait_for_timeout(600)
        check('daily card shows today\'s best','3' in await pg.inner_text('#mdDailyB'),await pg.inner_text('#mdDailyB'))
        # a daily game from an earlier day cannot be continued
        await pg.click('#mdDaily');await pg.wait_for_timeout(800);await pg.keyboard.press('Escape');await pg.wait_for_timeout(300);await pg.click('#pMenuBtn');await pg.wait_for_timeout(600)
        await ev("()=>{const d=JSON.parse(localStorage.getItem('deephold_save_dy'));d.S.daily='2000-01-01';localStorage.setItem('deephold_save_dy',JSON.stringify(d))}")
        await pg.reload();await pg.wait_for_timeout(600)
        check('yesterday\'s daily game expires',await ev("()=>!localStorage.getItem('deephold_save_dy')"))
        await pg.click('#startBtn');await pg.wait_for_timeout(600)
        await pg.click('#mdChal');await pg.wait_for_timeout(800)
        h3=await ev("()=>{const T=__DH.tiles;let h=0;for(let i=0;i<T.length;i++)h=(h*31+T[i])|0;return h}");check('a normal game gets a different world',h3!=d1['h'])
        if errs: print('\n'.join(errs))
        print('NO ERRORS' if not fails and not errs else f'FAILED: {fails} {len(errs)} page error(s)');await b.close()
asyncio.run(main())
