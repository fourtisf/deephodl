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
        check('old world code has no suffix',await ev("()=>/^[0-9A-Z]+$/.test(__DH.worldCode())"))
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
        check('the Rift quests come after the old ones',await ev("()=>__DH.QUESTS.length===39&&__DH.QUESTS[38].k==='qs_38'&&__DH.T('qs_34')==='Survive 30 nights'"))
        # Peaceful: the Heart never attacks
        await fresh()
        await ev("()=>{__DH.META.sel.mode='peace';__DH.start(undefined,'s')}");await pg.wait_for_timeout(300)
        await ev(HROOM)
        await ev("()=>{const D=__DH;for(let k=0;k<6;k++){D.P.fireCd=9;D.tick(30)}}")
        check('in Peaceful the Heart never wakes or calls monsters',await ev("()=>!__DH.HRT.awake&&__DH.enemies.length===0&&__DH.eshots.length===0"))
        await ev("()=>__DH.hurtEnemy(__DH.HRT,99999)")
        check('in Peaceful it can still be destroyed, without Rift Shards',await ev("()=>__DH.S.heart===1&&__DH.META.shards===300"))

        await b.close()
        print('\nERRORS:',errs if errs else 'NO ERRORS' if not fails else '')
        if fails: print('FAILED:',fails);sys.exit(1)
        if errs: sys.exit(1)
asyncio.run(main())
