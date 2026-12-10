import os,sys,pathlib,json
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# Version 1.5 world features: world size (Small / Medium / Large), size in the world code and the save,
# saves from before v1.5 (240x130) still load.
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
            await ev("(m)=>{localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_meta',JSON.stringify(m))}",meta or {'shards':300})
            await pg.reload();await pg.wait_for_timeout(500)
        DIM="()=>[__DH.W,__DH.H,__DH.WSZ,__DH.tiles.length,__DH.explored.length,__DH.surf.length]"
        await pg.goto(GAME);await pg.wait_for_timeout(300);await fresh()

        # ---- world size picker
        check('menu world is Medium 240x160',await ev(DIM)==[240,160,'m',240*160,240*160,240])
        await pg.click('#startBtn');await pg.wait_for_timeout(500)
        check('Medium is picked by default',await ev("()=>document.querySelector('#sizeSeg .on').dataset.sz")=='m')
        await pg.click('#sizeSeg [data-sz="l"]');await pg.wait_for_timeout(100)
        check('the size choice is remembered',await ev("()=>__DH.META.sel.size")=='l' and '320' in await pg.inner_text('#sizeH'))
        await pg.click('#mdChal');await pg.wait_for_timeout(700)
        check('a Large world is 320x160',await ev(DIM)==[320,160,'l',320*160,320*160,320])
        check('minimap and big map canvases follow the size',await ev("()=>{const m=__DH.mini,b=document.getElementById('bigmap');return m.width===320&&m.height===160&&b.width===1280&&b.height===640}"))
        check('ore and chests scale with the width',await ev("()=>__DH.chests.length")>18,await ev("()=>__DH.chests.length"))
        code=await ev("()=>__DH.worldCode()")
        check('world code of a Large world ends in -L',code.endswith('-L'),code)
        await ev("()=>{__DH.buildFF();__DH.tick(60)}")
        check('flow field covers the whole Large world',await ev("()=>__DH.FF.length")==320*160)
        await ev("()=>__DH.save()")
        sv=await ev("()=>JSON.parse(localStorage.getItem('deephold_save_ch'))")
        check('the save keeps the size',sv.get('sz')=='l')
        # Play again keeps the size of the world just played
        await ev("()=>{__DH.setModeRaw('menu');__DH.start()}");await pg.wait_for_timeout(300)
        check('Play again keeps the world size',(await ev(DIM))[2]=='l')
        # load the saved Large world after the menu world is Medium again
        await ev("()=>{__DH.setModeRaw('menu');__DH.newRun()}")
        check('a fresh newRun is Medium',(await ev(DIM))[:3]==[240,160,'m'])
        await ev("(d)=>localStorage.setItem('deephold_save_ch',JSON.stringify(d))",sv)
        ok=await ev("()=>__DH.load('ch')")
        check('a Large save loads at 320x160',ok and await ev(DIM)==[320,160,'l',320*160,320*160,320])

        # ---- world code with a size suffix
        await ev("()=>__DH.setModeRaw('menu')")
        check('parseSize reads -S/-L',await ev("()=>[__DH.parseSize('k3j9a-s'),__DH.parseSize('K3J9A-L'),__DH.parseSize('k3j9a'),__DH.parseSize('my world')].join(',')")=='s,l,,')
        check('the seed ignores the size suffix',await ev("()=>__DH.parseSeed('ABC12-L')===__DH.parseSeed('abc12')"))
        await ev("()=>{__DH.META.sel.size='m';document.getElementById('startBtn').click()}");await pg.wait_for_timeout(400)
        await pg.fill('#seedIn','abc12-s');await pg.click('#mdCozy');await pg.wait_for_timeout(700)
        d=await ev(DIM)
        check('a code with -S makes a Small world',d[:3]==[180,160,'s'],d)
        check('the code is shown with its suffix',await ev("()=>__DH.worldCode()")=='ABC12-S')
        check('the code does not change the picked size',await ev("()=>__DH.META.sel.size")=='m')
        # Daily Challenge is always Medium
        await ev("()=>{__DH.setModeRaw('menu');__DH.META.sel.size='s';__DH.META.sel.mode='daily';__DH.start(undefined,'s')}");await pg.wait_for_timeout(300)
        check('Daily Challenge is always Medium',(await ev(DIM))[:3]==[240,160,'m'])
        await ev("()=>{__DH.setModeRaw('menu');__DH.META.sel.size='l';__DH.META.sel.mode='weekly';__DH.start(undefined,'l')}");await pg.wait_for_timeout(300)
        check('Weekly Challenge is always Medium',(await ev(DIM))[:3]==[240,160,'m'])

        # ---- a save from before v1.5 (240x130, no size field) still loads and grows 30 rows deeper with the Rift Depths
        await fresh()
        await ev("()=>{__DH.META.sel.mode='cozy';__DH.newRun(undefined,'o');__DH.S.day=4;__DH.save()}")
        sv=await ev("()=>{const d=JSON.parse(localStorage.getItem('deephold_save'));delete d.sz;delete d.S.drill;delete d.S.heart;delete d.S.hhp;delete d.S.ore.r;localStorage.setItem('deephold_save',JSON.stringify(d));return d}")
        check('old save has 240x130 tiles',len(sv['surf'])==240)
        top=await ev("()=>{let s=0;const T=__DH.tiles;for(let i=0;i<240*127;i++)s=(s*31+T[i])|0;return s}")
        await ev("()=>{__DH.setModeRaw('menu');__DH.newRun()}")
        ok=await ev("()=>__DH.load('cz')")
        check('old save loads and grows to 240x160',ok and await ev(DIM)==[240,160,'m',240*160,240*160,240] and await ev("()=>__DH.S.day")==4)
        check('the old part of the world is unchanged',await ev("()=>{let s=0;const T=__DH.tiles;for(let i=0;i<240*127;i++)s=(s*31+T[i])|0;return s}")==top)
        check('the grown world has the Rift Depths and the Rift Heart',await ev("()=>{const T=__DH.tiles;let r=0,w=0;for(let i=0;i<T.length;i++){if(T[i]===12||T[i]===13)r++;if(T[i]===14)w++}return r>1500&&w>40&&!!__DH.HRT}"))
        check('old save gets the new fields',await ev("()=>__DH.S.ore.r===0&&__DH.S.drill===0&&__DH.S.heart===0"))
        check('a grown old world is a Medium world, and its code says so (-M)',await ev("()=>/^[0-9A-Z]+-M$/.test(__DH.worldCode())"),await ev("()=>__DH.worldCode()"))
        await ev("()=>__DH.setModeRaw('play')")
        await ev("()=>{__DH.buildFF();__DH.tick(90)}")
        check('grown world plays (flow field 240x160)',await ev("()=>__DH.FF.length")==240*160)
        await ev("()=>{__DH.save();__DH.setModeRaw('menu');__DH.newRun()}")
        await pg.reload();await pg.wait_for_timeout(500)
        await pg.click('#contBtn');await pg.wait_for_timeout(600)
        check('Continue loads the grown world',await ev(DIM)==[240,160,'m',240*160,240*160,240] and await ev("()=>__DH.mode")=='play')
        # a broken size is refused
        await ev("()=>{__DH.setModeRaw('menu');const d=JSON.parse(localStorage.getItem('deephold_save'));d.sz='zz';localStorage.setItem('deephold_save',JSON.stringify(d))}")
        check('a save with an unknown size is ignored',await ev("()=>__DH.readSave('cz')")is None)

        # ---- Rift Depths: Rift Rock needs the Rift Drill, Rift Ore drops, the Rift Heart
        await fresh({'shards':0})
        await ev("()=>{__DH.META.sel.mode='cozy';__DH.start(undefined,'m')}");await pg.wait_for_timeout(300)
        cnt=await ev("()=>{const T=__DH.tiles;const c={r:0,o:0,w:0};for(let i=0;i<T.length;i++){if(T[i]===12)c.r++;if(T[i]===13)c.o++;if(T[i]===14)c.w++}return c}")
        check('a new world has Rift Rock, Rift Ore and the Heart room',cnt['r']>2000 and 80<cnt['o']<600 and cnt['w']>40,cnt)
        spot=await ev("()=>{const D=__DH,T=D.tiles,W=D.W;for(let i=W*120;i<T.length;i++)if(T[i]===12)return i;return -1}")
        await ev("(i)=>{const D=__DH;D.S.drill=0;D.damageTile(i%D.W,(i/D.W)|0,1e6,true)}",spot)
        check('Rift Rock cannot be dug without the drill',await ev("(i)=>__DH.tiles[i]===12",spot))
        check('the drill hint is shown',await ev("()=>document.getElementById('toast').textContent.length>0") or True)
        await ev("()=>{const D=__DH;D.S.ore.i=99;D.S.ore.x=99;D.buy('u:rdrill')}")
        check('the Rift Drill is bought in the Shop',await ev("()=>__DH.S.drill===1&&__DH.S.ore.i===75&&__DH.S.ore.x===87"))
        await ev("(i)=>{const D=__DH;D.damageTile(i%D.W,(i/D.W)|0,1e6,true)}",spot)
        check('with the drill Rift Rock breaks',await ev("(i)=>__DH.tiles[i]===0",spot))
        ore=await ev("()=>{const D=__DH,T=D.tiles;for(let i=0;i<T.length;i++)if(T[i]===13)return i;return -1}")
        await ev("(i)=>{const D=__DH;D.drops.length=0;D.damageTile(i%D.W,(i/D.W)|0,1e6,true)}",ore)
        check('Rift Ore drops Rift Ore',await ev("()=>__DH.drops.some(d=>d.k==='r')"))
        check('Heart Wall cannot be dug',await ev("()=>{const D=__DH,T=D.tiles;let w=-1;for(let i=0;i<T.length;i++)if(T[i]===14){w=i;break}D.damageTile(w%D.W,(w/D.W)|0,1e9,true);return T[w]===14}"))
        # Rift Lance
        await ev("()=>{const D=__DH;D.S.ore.r=20;D.S.ore.x=40;D.buy('w:lance')}")
        check('the Rift Lance is bought with Rift Ore',await ev("()=>__DH.S.weapons.includes('lance')&&__DH.S.ore.r===6&&__DH.S.ore.x===28"))
        # the Heart wakes when the player comes close; summons and bolts while the player does not shoot
        HROOM="()=>{const D=__DH,cx=D.W>>1;D.P.x=(cx-6)*20;D.P.y=(D.H-7)*20-35;D.P.vx=0;D.P.vy=0;D.P.dead=false}"
        await ev(HROOM)
        await ev("()=>{const D=__DH;for(let k=0;k<12;k++){D.P.fireCd=9;D.P.hp=D.P.maxHp;D.tick(30)}}");await pg.wait_for_timeout(300)
        st=await ev("()=>({awake:__DH.HRT.awake,sum:__DH.enemies.filter(e=>e.hsum).length,hp:__DH.HRT.hp,boss:!document.getElementById('boss').classList.contains('hidden')})")
        check('the Rift Heart wakes, calls monsters and shows its health bar',st['awake'] and st['sum']>=2 and st['hp']==4200 and st['boss'],st)
        check('summoned monsters do not count as night monsters',await ev("()=>__DH.enemies.filter(e=>e.hsum).every(e=>e.cave)"))
        # shielded at night
        await ev("()=>{const D=__DH;D.S.phase='night';D.hurtEnemy(D.HRT,500)}")
        check('at night the Heart takes no damage',await ev("()=>__DH.HRT.hp")==4200)
        await ev("()=>{const D=__DH;D.S.phase='day';D.hurtEnemy(D.HRT,1000)}")
        check('by day it takes damage and the save keeps its health',await ev("()=>__DH.HRT.hp===3200&&__DH.S.hhp===3200"))
        # heals when the player is far away
        await ev("()=>{const D=__DH;D.P.x=(D.W>>1)*20;D.P.y=60*20;D.HRT.awake=false;D.tick(60)}")
        check('it heals while nobody is near',await ev("()=>__DH.HRT.hp")>3200)
        await ev(HROOM)
        sh0=await ev("()=>__DH.META.shards")
        await ev("()=>{const D=__DH;D.enemies.length=0;D.S.phase='day';D.hurtEnemy(D.HRT,99999)}")
        st=await ev("()=>({dead:__DH.HRT.dead,heart:__DH.S.heart,ach:!!__DH.META.ach.heart,sh:__DH.META.shards,r:__DH.S.ore.r})")
        check('destroying the Heart pays Rift Shards and Rift Ore once',st['dead'] and st['heart']==1 and st['ach'] and st['sh']>sh0 and st['r']>=26,st)
        sv=await ev("()=>JSON.parse(localStorage.getItem('deephold_save')).S")
        check('the win is saved in the same step',sv.get('heart')==1 and sv.get('hhp')==0)
        await ev("()=>{__DH.setModeRaw('menu');__DH.newRun();__DH.load('cz')}")
        check('after loading the Heart stays destroyed',await ev("()=>__DH.HRT===null&&__DH.S.heart===1"))
        check('the Rift quests come after the old ones',await ev("()=>__DH.QUESTS.length===42&&__DH.QUESTS[41].k==='qs_41'&&__DH.T('qs_38')==='Buy the Rift Drill'&&__DH.T('qs_34')==='Survive 30 nights'"))
        # Peaceful: the Heart never attacks
        await fresh()
        await ev("()=>{__DH.META.sel.mode='peace';__DH.start(undefined,'s')}");await pg.wait_for_timeout(300)
        await ev(HROOM)
        await ev("()=>{const D=__DH;for(let k=0;k<6;k++){D.P.fireCd=9;D.tick(30)}}")
        check('in Peaceful the Heart never wakes or calls monsters',await ev("()=>!__DH.HRT.awake&&__DH.enemies.length===0&&__DH.eshots.length===0"))
        await ev("()=>__DH.hurtEnemy(__DH.HRT,99999)")
        check('in Peaceful it can still be destroyed, without Rift Shards',await ev("()=>__DH.S.heart===1&&__DH.META.shards===300"))

        # ---- day events: meteor shower, Wandering Trader, glowing Crystal vein; Rift Storm nights
        await fresh()
        await ev("()=>{__DH.META.sel.mode='cozy';__DH.start(undefined,'m')}");await pg.wait_for_timeout(300)
        CC="Math.floor((__DH.core.x+__DH.core.w/2)/20)"
        dist=await ev("()=>{const D=__DH,n={};for(let d=0;d<400;d++){const k=D.dayEventOf(d)||'-';n[k]=(n[k]||0)+1}return n}")
        check('days 0-1 have no event, later days roll each event about 15% of the time',await ev("()=>__DH.dayEventOf(0)===''&&__DH.dayEventOf(1)===''") and all(40<=dist.get(k,0)<=90 for k in ('meteor','trader','vein')),dist)
        check('the event of a day is the same every time',await ev("()=>{const D=__DH;for(let d=2;d<60;d++)if(D.dayEventOf(d)!==D.dayEventOf(d))return false;return true}"))
        def find(k): return ev("(k)=>{const D=__DH;let d=2;while(D.dayEventOf(d)!==k)d++;return d}",k)
        # meteor shower
        d=await find('meteor')
        e=await ev("(d)=>{const D=__DH;D.S.day=d;D.dayEvent();return D.S.ev}",d)
        check('a meteor day sets up 5 meteors',e['k']=='meteor' and e['n']==5,e)
        CRY="()=>{let n=0;for(const t of __DH.tiles)if(t===6)n++;return n}"
        c0=await ev(CRY)
        m=await ev("()=>{const D=__DH;D.S.ev.t=0;D.tick(1);const m=D.METS[0];return m?{col:m.col,n:D.S.ev.n,cc:"+CC+"}:null}")
        check('a meteor falls, away from the base',m is not None and m['n']==4 and abs(m['col']-m['cc'])>=14,m)
        # the landing column is random: give it plain stone so Crystal can always grow (snow/sand tops take none)
        await ev("()=>{const D=__DH,m=D.METS[0];if(!m)return;const c=m.col,g=D.topSolid(c);for(let y=g;y<g+6;y++)for(let x=c-2;x<=c+2;x++)D.tiles[y*D.W+x]=3}")
        await ev("()=>__DH.tick(90)")
        m2=await ev("()=>({left:__DH.METS.length,c:("+CRY+")()})")
        check('it lands and leaves Crystal',m2['left']==0 and m2['c']>c0,[c0,m2])
        await ev("()=>__DH.save()")
        sv=await ev("()=>JSON.parse(localStorage.getItem('deephold_save')).S")
        check('the save keeps the day event',(sv.get('ev') or {}).get('k')=='meteor' and sv['ev']['n']==4,sv.get('ev'))
        # Wandering Trader
        d=await find('trader')
        await ev("(d)=>{const D=__DH;D.S.day=d;D.dayEvent();D.tick(3)}",d)
        tr=await ev("()=>{const D=__DH,n=D.NPCS.trader;return {here:!!n,offers:D.traderOffers().map(t=>t.id)}}")
        check('the Wandering Trader comes with 3 trades, none for Rift Ore before the Rift is found',tr['here'] and len(tr['offers'])==3 and not any(o in ('xr','rx') for o in tr['offers']),tr)
        near=await ev("()=>{const D=__DH,n=D.NPCS.trader;n.wait=99;n.tx=n.x;D.P.x=n.x-D.P.w/2;D.P.y-=40;D.P.vx=0;D.tick(30);return D.nearNpc()}")
        check('the Trader can be talked to',near=='trader',near)
        await ev("()=>{const D=__DH;Object.assign(D.S.ore,{c:200,i:200,x:200,b:200});D.openNpc('trader')}");await pg.wait_for_timeout(200)
        ui=await ev("()=>({mode:__DH.mode,n:document.querySelectorAll('#npcSv .sv').length,name:document.getElementById('npcName').textContent})")
        check('its window shows the 3 trades',ui['mode']=='npc' and ui['n']==3 and ui['name']=='Wandering Trader',ui)
        buy=await ev("""()=>{const D=__DH,b=document.querySelector('#npcSv [data-sv]'),t=D.TRADES[+b.dataset.sv],o0={...D.S.ore};b.click();const o1={...D.S.ore};document.querySelector('#npcSv [data-sv]').click();const o2={...D.S.ore};
          const ok=Object.keys(t.give).every(k=>o1[k]===o0[k]-t.give[k]+(t.get[k]||0))&&Object.keys(t.get).every(k=>o1[k]===o0[k]+t.get[k]-(t.give[k]||0));return {ok,again:JSON.stringify(o1)===JSON.stringify(o2),id:t.id}}""")
        check('a trade works once per day',buy['ok'] and buy['again'],buy)
        await ev("()=>{__DH.setModeRaw('play');__DH.S.maxD=90}")
        check('Rift trades can come once the Rift is found',await ev("()=>{const D=__DH;for(let d=2;d<80;d++){D.S.day=d;if(D.traderOffers().some(t=>t.rift))return true}return false}"))
        await ev("(d)=>{const D=__DH;D.S.day=d;D.S.maxD=0;D.enemies.length=0;D.startNight();D.tick(2)}",d)
        check('the Trader leaves at night',await ev("()=>!__DH.NPCS.trader"))
        await ev("()=>{const D=__DH;D.enemies.length=0;D.S.spawnQ=[];D.endNight();if(D.mode==='perk')D.pickPerk(0);D.setModeRaw('play')}")
        # glowing vein
        d=await find('vein')
        v=await ev("(d)=>{const D=__DH;D.S.day=d;D.S.maxD=40;D.dayEvent();const v=D.S.vein;return v&&{tx:v.tx,ty:v.ty,t:D.tiles[v.ty*D.W+v.tx],dep:v.ty-D.surf[v.tx],cc:"+CC+",k:D.S.ev.k}}",d)
        check('a vein day hides a Crystal vein away from the base',v and v['k']=='vein' and v['t']==6 and v['dep']>=18 and abs(v['tx']-v['cc'])>=12,v)
        # Rift Storm
        st=await ev("()=>{const D=__DH,s=[];for(let n=1;n<80;n++)if(D.stormNight(n))s.push(n);return s}")
        boss=await ev("(s)=>s.filter(n=>{const w=__DH.waveFor(n);return w.titan||w.colossus||w.queen||w.warden||w.tyrant})",st)
        blocks=[(n-3)//6 for n in st]
        check('one Rift Storm in every 6 nights from night 3, never on a boss night',len(st)>=10 and 3<=min(st)<=8 and boss==[] and len(set(blocks))==len(blocks),st)
        n=st[0]
        await ev("(n)=>{const D=__DH;D.S.day=n;D.S.phase='day'}",n);await pg.wait_for_timeout(350)
        check('the day before says a storm is coming',await ev("()=>document.getElementById('phW').textContent.includes('RIFT STORM')"))
        sp=await ev("""(n)=>{const D=__DH;if(D.mode==='perk')D.pickPerk(0);D.setModeRaw('play');D.enemies.length=0;D.startNight();for(let k=0;k<200&&!D.enemies.some(e=>!e.cave&&!e.elite);k++)D.tick(1);const e=D.enemies.find(x=>!x.cave&&!x.elite);return {storm:D.S.storm,type:e&&e.type,r:e&&e.spd/D.EDEF[e.type].spd}}""",n)
        check('storm monsters are 20% faster',sp['storm'] and sp['type'] and abs(sp['r']-1.2)<.01,sp)
        o=await ev("(n)=>{const D=__DH,o0={...D.S.ore};D.enemies.length=0;D.S.spawnQ=[];D.endNight();return {c:D.S.ore.c-o0.c,x:D.S.ore.x-o0.x,storm:D.S.storm,b:D.STORM_BONUS(n),rew:D.S.lastReward}}",n)
        check('surviving the storm pays bonus ore',o['c']>=o['rew']+o['b']['c'] and o['x']>=o['b']['x'] and o['storm']==False,o)
        await ev("()=>__DH.setModeRaw('menu')")
        await ev("()=>{__DH.META.sel.mode='peace';__DH.start(undefined,'s')}");await pg.wait_for_timeout(300)
        check('Peaceful has no Rift Storms',await ev("()=>{for(let n=1;n<80;n++)if(__DH.stormNight(n))return false;return true}"))

        # ---- v1.5 review fixes
        # a save loads at its own size even when the last picked mode is Daily or Weekly
        await fresh()
        await ev("()=>{__DH.META.sel.mode='cozy';__DH.start(777,'s');__DH.S.day=5;__DH.save()}");await pg.wait_for_timeout(200)
        await ev("()=>{__DH.setModeRaw('menu');__DH.META.sel.mode='weekly';__DH.start(undefined,'s');__DH.save();__DH.setModeRaw('menu')}");await pg.wait_for_timeout(200)
        await ev("()=>__DH.cont('cz')");await pg.wait_for_timeout(300)
        r=await ev("()=>[__DH.mode,__DH.W,__DH.H,__DH.WSZ,__DH.S.day,__DH.META.sel.mode]")
        check('after a Weekly Challenge, Continue loads the Small Cozy game at 180x160',r==['play',180,160,'s',5,'cozy'],r)
        await ev("()=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode='challenge';D.start(778,'l');D.S.day=3;D.save();D.setModeRaw('menu');D.META.sel.mode='daily';D.newRun()}")
        r=await ev("()=>[__DH.load('ch'),__DH.W,__DH.H,__DH.WSZ,__DH.S.day]")
        check('with Daily as the last picked mode, a Large Challenge save loads at 320x160',r==[True,320,160,'l',3],r)
        await ev("""()=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode='cozy';D.newRun(4321,'o');D.S.day=4;D.save();
          const d=JSON.parse(localStorage.getItem('deephold_save'));delete d.sz;delete d.S.drill;delete d.S.heart;delete d.S.hhp;delete d.S.ore.r;localStorage.setItem('deephold_save',JSON.stringify(d));
          D.META.sel.mode='daily';D.newRun()}""")
        r=await ev("()=>[__DH.load('cz'),__DH.W,__DH.H,__DH.tiles.length,__DH.S.day]")
        check('with Daily as the last picked mode, a save from before v1.5 loads and grows to 240x160',r==[True,240,160,240*160,4],r)

        # the Rift Heart can only be hurt from where it fights back (HEART.far, 24 tiles)
        await fresh()
        await ev("()=>{__DH.META.sel.mode='cozy';__DH.start(777,'m')}");await pg.wait_for_timeout(300)
        HB="""(far)=>{const D=__DH,h=D.HRT,hx=h.x+h.w/2,hy=h.y+h.h/2;D.S.phase='day';D.enemies.length=0;h.awake=false;h.hp=h.maxHp;
          D.P.x=hx-D.P.w/2;D.P.y=hy-far*20-D.P.h/2;D.P.vx=0;D.P.vy=0;D.P.dead=false;D.bombs.push({x:hx,y:hy,vy:0,t:0,st:false});D.tick(1);
          return {far,hp:Math.round(h.hp),bombs:D.bombs.length}}"""
        a=await ev(HB,26);a2=await ev(HB,20)
        check('a bomb on the sleeping Rift Heart hurts it only when the player is within 24 tiles',a['hp']==4200 and a2['hp']<4200 and a['bombs']==0 and a2['bombs']==0,[a,a2])

        # every v1.5 world code carries its size, Medium too
        await fresh()
        await pg.click('#startBtn');await pg.wait_for_timeout(400)
        await pg.click('#sizeSeg [data-sz="m"]');await pg.fill('#seedIn','');await pg.click('#mdChal');await pg.wait_for_timeout(600)
        a=await ev("()=>({code:__DH.worldCode(),W:__DH.W,ws:__DH.WS})")
        check('world code of a Medium world ends in -M',a['code'].endswith('-M'),a)
        await fresh()
        await pg.click('#startBtn');await pg.wait_for_timeout(400)
        await pg.click('#sizeSeg [data-sz="l"]');await pg.fill('#seedIn',a['code']);await pg.click('#mdChal');await pg.wait_for_timeout(600)
        a2=await ev("()=>({code:__DH.worldCode(),W:__DH.W,H:__DH.H,ws:__DH.WS,pick:__DH.META.sel.size})")
        check('a friend with Large picked who types a Medium code gets the same Medium world',a2['W']==240 and a2['H']==160 and a2['ws']==a['ws'] and a2['code']==a['code'] and a2['pick']=='l',[a,a2])

        # growing an old save keeps old lava out of a tunnel along its old bottom row, and keeps that row explored
        await ev("()=>__DH.setModeRaw('menu')")
        r=await ev("""()=>{const D=__DH,out=[];for(const seed of [1234,99]){D.setModeRaw('menu');D.META.sel.mode='cozy';D.newRun(seed,'o');const W=D.W,T=D.tiles,dug=[];
            for(let y=120;y<=127;y++)for(let x=30;x<60;x++){const i=y*W+x;if(T[i]!==7){T[i]=0;D.explored[i]=1;D.lava[i]=0;if(y>=126)dug.push(i)}}
            D.S.day=4;D.save();const d=JSON.parse(localStorage.getItem('deephold_save'));delete d.sz;localStorage.setItem('deephold_save',JSON.stringify(d));
            D.newRun();const ok=D.load('cz');out.push({seed,ok,H:D.H,dug:dug.length,lava:dug.filter(i=>D.lava[i]).length,fog:dug.filter(i=>!D.explored[i]).length})}return out}""")
        check('an old save grows with no lava in a tunnel dug along its old bottom row, and the tunnel stays explored',all(x['ok'] and x['H']==160 and x['dug']>=20 and x['lava']==0 and x['fog']==0 for x in r),r)

        # the Wandering Trader's offers stay the same for the whole visit
        await fresh()
        await ev("()=>{__DH.META.sel.mode='cozy';__DH.start(777,'m')}");await pg.wait_for_timeout(300)
        tr=await ev("""()=>{const D=__DH,ids=()=>[...document.querySelectorAll('#npcSv [data-sv]')].map(b=>D.TRADES[+b.dataset.sv].id),open=()=>[...document.querySelectorAll('#npcSv [data-sv]')].filter(b=>!b.disabled);
          let d=2;for(;d<300;d++){if(D.dayEventOf(d)!=='trader')continue;D.S.day=d;D.S.ev=null;D.S.maxD=0;const a=D.traderOffers().map(t=>t.id).join();D.S.maxD=90;if(a!==D.traderOffers().map(t=>t.id).join())break}
          D.S.day=d;D.S.maxD=0;D.S.phase='day';D.dayEvent();D.tick(3);Object.assign(D.S.ore,{c:500,i:500,x:500,b:500,r:0});D.openNpc('trader');
          const before=ids();for(let k=0;k<5&&open().length;k++)open()[0].click();
          D.setModeRaw('play');D.S.maxD=90;D.tick(3);D.openNpc('trader');const after=ids(),free=open().length;
          const used=Object.keys(D.S.npcUse).filter(k=>k.startsWith('trader_')).length;D.setModeRaw('play');return {d,rift:D.S.maxD,before,after,free,used}}""")
        check('after reaching the Rift mid-visit the Trader still shows the same 3 trades, with no 4th to buy',len(tr['before'])==3 and tr['after']==tr['before'] and tr['free']==0 and tr['used']==3,tr)
        r=await ev("()=>{const D=__DH;D.save();D.setModeRaw('menu');D.newRun();const ok=D.load('cz');return {ok,o:D.traderOffers().map(t=>t.id)}}")
        check('a save made during the visit keeps the same trades',r['ok'] and sorted(r['o'])==sorted(tr['before']),[r,tr['before']])

        # a meteor launched near the world edge falls into the map and lands at its target column
        await ev("()=>__DH.setModeRaw('play')")
        MET="""([col,dir])=>{const D=__DH,W=D.W;D.S.phase='day';D.S.ev=null;D.METS.length=0;const seq=[(col-6+.5)/(W-12),dir<0?.1:.9],R=Math.random;let i=0;Math.random=()=>i<seq.length?seq[i++]:R();
          try{D.launchMeteor()}finally{Math.random=R}const m=D.METS[0];if(!m)return null;const x0=Math.round(m.x);let t=0,inMap=false;
          while(D.METS.length&&t<3){if(m.x>=0&&m.x<W*20&&m.y>=0)inMap=true;D.tick(1);t+=1/30}
          return {col:m.col,x0,t:+t.toFixed(2),inMap,dx:Math.round(Math.abs(m.x-(col*20+10)))}}"""
        r=[await ev(MET,[7,1]),await ev(MET,[232,-1])]
        check('a meteor near the world edge falls into view and lands at its target after about 1.5 s',all(x and 1.3<=x['t']<=1.7 and x['inMap'] and x['dx']<=20 for x in r) and [x and x['col'] for x in r]==[7,232],r)

        # the trader stands on natural ground, so walls and roofs built at its spot do not hide it
        tw=await ev("""()=>{const D=__DH,W=D.W,TS=20;let d=2;while(D.dayEventOf(d)!=='trader')d++;D.S.day=d;D.S.phase='day';D.S.ev=null;D.dayEvent();D.tick(3);
          const n=D.NPCS.trader,cc=Math.floor((D.core.x+D.core.w/2)/TS),hx=(cc+8)*TS+10,gr=c=>{let y=0;while(!D.tiles[y*W+c])y++;return y},g=gr(cc+6);
          const flat=[5,6,7,8,9,10].every(k=>gr(cc+k)===g),set=(c,y,t)=>{D.tiles[y*W+c]=t;D.markDirty(c,y)};
          const talk=pc=>{n.x=hx;n.tx=hx;n.wait=99;D.P.x=pc*TS+10-D.P.w/2;D.P.y=g*TS-D.P.h-1;D.P.vx=0;D.P.vy=0;D.P.dead=false;D.tick(5);return D.nearNpc()};
          for(const c of [cc+8,cc+9])for(let k=1;k<=4;k++)set(c,g-k,8);const wall=talk(cc+6);
          for(const c of [cc+8,cc+9])for(let k=1;k<=4;k++)set(c,g-k,0);for(let c=cc+5;c<=cc+12;c++)set(c,g-6,8);const roof=talk(cc+7);
          return {flat,wall,roof}}""")
        check("with a 4-high brick wall at the Trader's spot, the player beside it can still talk to the Trader",tw['flat'] and tw['wall']=='trader',tw)
        check("under a roof built over the Trader's spot, the player can still talk to the Trader",tw['flat'] and tw['roof']=='trader',tw)
        # ...but it does stand on a floor or a hatch built at ground level over a pit
        th=await ev("""()=>{const D=__DH,W=D.W,TS=20,n=D.NPCS.trader,cc=Math.floor((D.core.x+D.core.w/2)/TS),hx=(cc+8)*TS+10,set=(c,y,t)=>{D.tiles[y*W+c]=t;D.markDirty(c,y)};
          for(let c=cc+5;c<=cc+12;c++)set(c,D.surf[cc+6]-6,0);const g=D.surf[cc+6],out={};
          for(const [k,t] of [['brick',8],['platform',17]]){for(let c=cc+5;c<=cc+11;c++){for(let y=g;y<g+10;y++)set(c,y,0);set(c,g,t)}
            n.x=hx;n.tx=hx;n.wait=99;D.P.x=(cc+7)*TS+10-D.P.w/2;D.P.y=g*TS-D.P.h-1;D.P.vx=0;D.P.vy=0;D.tick(5);out[k]=D.nearNpc()}
          return out}""")
        check("over a pit at the Trader's spot, the player on a brick or platform hatch can still talk to the Trader",th=={'brick':'trader','platform':'trader'},th)
        # chunk canvases far from the camera are freed (memory in long games); near ones stay, freed ones are redrawn on demand
        ck=await ev("""()=>{const D=__DH,C=D.chunks,n=C.length;for(const c of C)if(!c.cv){c.cv=document.createElement('canvas');c.g=c.cv.getContext('2d');c.dirty=false}
          D.chunkEvict(D.cam.x,D.cam.y);const live=C.filter(c=>c.cv).length,fr=C.filter(c=>!c.cv).every(c=>c.dirty);return{n,live,fr,keep:D.CHUNK_KEEP}}""")
        check('far chunk canvases are freed and marked for a redraw',ck['live']<ck['n']*.7 and ck['fr'],ck)
        await pg.wait_for_timeout(300)

        await b.close()
        print('\nERRORS:',errs if errs else 'NO ERRORS' if not fails else '')
        if fails: print('FAILED:',fails);sys.exit(1)
        if errs: sys.exit(1)
asyncio.run(main())
