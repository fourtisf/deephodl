import os,sys,pathlib,json
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
OUT=pathlib.Path(__file__).resolve().parent/"out";OUT.mkdir(exist_ok=True)
import asyncio
from playwright.async_api import async_playwright
# v1.7 monsters (numbers approved by ALFA): Splitter (splits into 2 Splitlings), Driller (breaks blocks 3x as fast as a Crawler),
# Mender (flies, heals other monsters 6 HP/s within 3 tiles, never attacks) and the Rift Wyrm (tunneling boss on nights 14, 24, 34...).
# They come on top of the old waves; the old monsters and their wave numbers are unchanged.
# Note: __DH.tick(n) runs n frames of 1/30 s (tick(30) = 1 second).
SETUP="""(a)=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode=a[1]||'challenge';D.META.sel.diff=0;D.META.sel.curses=[];D.start(a[0]);D.setModeRaw('play');D.S.tip=null;D.S.tut=-1;
  D.enemies.length=0;D.S.spawnQ=[];D.P.inv=1e9;D.S.caveT=1e9;D.S.phase='day'}"""
OLD={'crawler':[28,5,58,12,.8],'brute':[130,16,36,34,1.2],'flyer':[20,5,95,0,.9],'spitter':[34,8,40,10,2.2],'bomber':[22,30,78,60,1],'titan':[1500,38,26,400,1.4],
     'colossus':[5000,60,22,999,1.6],'burrower':[44,7,82,15,.7],'queen':[2600,30,52,60,1.1],'warden':[1900,34,24,400,1.4],'tyrant':[1700,32,24,400,1.4],'frostbat':[26,6,88,0,.9],'cinder':[30,8,76,0,2.4]}
NEW={'splitter':[50,6],'mite':[14,None],'driller':[70,10],'mender':[30,0],'wyrm':[3200,28]}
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
        # numbers
        ed=await ev("()=>{const o={};for(const k in __DH.EDEF){const d=__DH.EDEF[k];o[k]=[d.hp,d.dmg,d.spd,d.tdmg,d.cd,!!d.fly,!!d.under,!!d.boss,d.heal||0,d.healR||0,d.split||0]}return o}")
        check('the 13 old monsters keep their numbers',all(ed[k][:5]==v for k,v in OLD.items()),{k:ed[k][:5] for k in OLD if ed[k][:5]!=OLD[k]})
        check('new monsters: the approved health and damage',all(ed[k][0]==v[0] and (v[1] is None or ed[k][1]==v[1]) for k,v in NEW.items()),{k:ed[k] for k in NEW})
        check('Driller breaks blocks 3x as fast as a Crawler (block damage per second)',abs(ed['driller'][3]/ed['driller'][4]-3*ed['crawler'][3]/ed['crawler'][4])<1e-9,[ed['driller'],ed['crawler']])
        check('Mender flies, heals 6/s within 3 tiles, no damage; Wyrm is a tunneling boss',ed['mender'][5] and ed['mender'][8]==6 and ed['mender'][9]==3 and ed['mender'][1]==0 and ed['wyrm'][6] and ed['wyrm'][7],[ed['mender'],ed['wyrm']])
        # waves: on top of the old ones
        wv=await ev("()=>{const o={};for(let n=1;n<=40;n++)o[n]=__DH.waveFor(n);return o}")
        def old_ok(n,w):
            exp={'crawler':5+n*3,'brute':int(n*.9) if n>=2 else 0,'flyer':int(n*1.1) if n>=3 else 0,'spitter':int((n-1)*.7) if n>=3 else 0,'bomber':int((n-2)*.8) if n>=4 else 0,'burrower':int(n*.75+.5) if n>=2 else 0}
            return all(w[k]==v for k,v in exp.items())
        check('old wave counts unchanged on nights 1-40',all(old_ok(int(n),w) for n,w in wv.items()),[n for n,w in wv.items() if not old_ok(int(n),w)][:5])
        first={k:min([int(n) for n,w in wv.items() if w.get(k,0)>0] or [0]) for k in ['splitter','driller','mender','wyrm']}
        check('first night: Splitter 4, Driller 5, Mender 6, Rift Wyrm 14',first=={'splitter':4,'driller':5,'mender':6,'wyrm':14},first)
        wy=[int(n) for n,w in wv.items() if w.get('wyrm',0)>0]
        check('Rift Wyrm only on nights 14, 24, 34, one at a time, never with another boss',wy==[14,24,34] and all(wv[str(n)]['wyrm']==1 and not any(wv[str(n)].get(k) for k in ['titan','colossus','queen','warden','tyrant']) for n in wy),wy)
        check('counts grow with the night (night 10: 5 Splitters, 3 Drillers, 2 Menders)',[wv['10']['splitter'],wv['10']['driller'],wv['10']['mender']]==[5,3,2],wv['10'])
        bn=await ev("()=>[__DH.bossNight(14),__DH.bossNight(24),__DH.bossNight(13),__DH.bossNight(12)]")
        check('night 14 and 24 are boss nights (so no Rift Storm on them)',bn==[True,True,True,False],bn)
        # a real night 6: the new monsters are in the spawn queue on top of the old ones
        await ev(SETUP,[606])
        q=await ev("""()=>{const D=__DH;D.S.day=6;D.startNight(false);const c={};for(const s of D.S.spawnQ)c[s.type+(s.elite?'!':'')]=(c[s.type+(s.elite?'!':'')]||0)+1;const r={c,total:D.S.nightTotal,w:D.waveFor(6)};D.S.spawnQ=[];D.S.phase='day';return r}""")
        w6=q['w'];old6=sum(v for k,v in w6.items() if k not in ('splitter','driller','mender'));new6=w6['splitter']+w6['driller']+w6['mender']
        check('night 6 spawns 2 Splitters, 1 Driller, 1 Mender on top of the old wave',q['c'].get('splitter')==w6['splitter']==2 and q['c'].get('driller')==w6['driller']==1 and q['c'].get('mender')==w6['mender']==1,q)
        check('night 6 total = old wave (elites merge two into one) + 4 new',q['total']-new6<=old6 and q['total']-new6>=old6-sum(v for k,v in q['c'].items() if k.endswith('!')),[q['total'],old6,new6,q['c']])
        # Splitter
        await ev(SETUP,[607])
        sp=await ev("""()=>{const D=__DH;const e=D.spawnAt('splitter',D.P.x+240,D.P.y+20);const ref=D.spawnAt('mite',D.P.x+600,D.P.y);const hp=ref.maxHp;ref.dead=true;D.enemies.splice(D.enemies.indexOf(ref),1);
          D.hurtEnemy(e,1e6);const m=D.enemies.filter(o=>o.type==='mite'&&!o.dead),sd=m.map(o=>Math.sign(o.kb));D.tick(15);return {n:m.length,hp:m.map(o=>o.maxHp),ref:hp,side:sd,k:D.META.st.k_splitter||0,left:D.enemies.filter(o=>o.type==='mite').length}}""")
        check('a Splitter splits into 2 Splitlings that hop to both sides',sp['n']==2 and sorted(sp['side'])==[-1,1] and sp['left']==2,sp)
        check('Splitlings have the normal Splitling health and the kill counts',sp['hp']==[sp['ref']]*2 and sp['k']==1,sp)
        mk=await ev("""()=>{const D=__DH;for(const o of D.enemies.slice())D.hurtEnemy(o,1e6);D.tick(.2);return {m:D.META.st.k_mite||0,left:D.enemies.length}}""")
        check('killing the Splitlings does not split again',mk['m']==2 and mk['left']==0,mk)
        # Driller vs Crawler on the same brick wall
        async def wall_time(kind,seed):
            await ev(SETUP,[seed])
            return await ev("""(kind)=>{const D=__DH,W=D.W,TS=20,cc=Math.floor((D.core.x+D.core.w/2)/TS),col=Math.min(W-12,cc+40),gy=D.surf[col];
              for(let c=col-6;c<=col+3;c++){for(let r=gy-8;r<gy;r++)D.tiles[r*W+c]=0;D.tiles[gy*W+c]=3;D.tiles[(gy+1)*W+c]=3}
              const wx=col-2;D.tiles[(gy-1)*W+wx]=8;D.tiles[(gy-2)*W+wx]=8;D.P.x=(col-30)*TS;
              const e=D.spawnAt(kind,(col+.5)*TS,gy*TS-.5);let t=0;while(t<30&&D.tiles[(gy-2)*W+wx]===8){D.tick(1);t+=1/30;if(e.dead)return -1}
              D.enemies.length=0;return t}""",kind)
        tc=await wall_time('crawler',611);td=await wall_time('driller',611)
        check('a Driller breaks a brick far faster than a Crawler',td>0 and tc>0 and tc/td>=2.2,[round(tc,2),round(td,2)])
        # Mender
        await ev(SETUP,[620])
        md=await ev("""()=>{const D=__DH;const at=(t,dx,up)=>{const col=Math.floor((D.P.x+dx)/20);return D.spawnAt(t,(col+.5)*20,D.surf[col]*20-.5-(up||0))};const c=at('crawler',300);c.hp=c.maxHp*.3;c.spd=0;const h0=c.hp;const m=at('mender',300,60);
          D.tick(30);const h1=c.hp;D.tick(300);return {h0,h1,h2:c.hp,max:c.maxHp,mx:m.x,my:m.y,cx:c.x,cy:c.y}}""")
        check('a Mender heals a hurt monster about 6 health per second',4.5<=md['h1']-md['h0']<=7.5,md)
        check('healing stops at full health',abs(md['h2']-md['max'])<1e-6,md)
        await ev(SETUP,[622])
        tt=await ev("""()=>{const D=__DH;const at=(t,dx,up)=>{const col=Math.floor((D.P.x+dx)/20);return D.spawnAt(t,(col+.5)*20,D.surf[col]*20-.5-(up||0))};const c=at('titan',900);c.spd=0;c.sumT=1e9;c.hp=c.maxHp*.5;const h0=c.hp;at('mender',900,140);D.tick(150);return {d:c.hp-h0}}""")
        check('a Mender also reaches a tall boss (Titan) with its heal',tt['d']>=6,tt)
        await ev(SETUP,[623])
        rk=await ev("""()=>{const D=__DH;const at=(t,dx,up)=>{const col=Math.floor((D.P.x+dx)/20);return D.spawnAt(t,(col+.5)*20,D.surf[col]*20-.5-(up||0))};const b=at('burrower',900,-200);b.spd=0;b.hp=b.maxHp*.5;const h0=b.hp;const m=at('mender',900,60);D.tick(150);
          return {d:b.hp-h0,far:Math.hypot(m.x-b.x,m.y-b.y)}}""")
        check('a Mender does not follow a tunneling monster into the rock',rk['d']<1e-6 and rk['far']>3*20,rk)
        await ev(SETUP,[624])
        lo=await ev("""()=>{const D=__DH;const at=(t,dx,up)=>{const col=Math.floor((D.P.x+dx)/20);return D.spawnAt(t,(col+.5)*20,D.surf[col]*20-.5-(up||0))};const m=at('mender',700,200);m.hp=m.maxHp=1e9;D.tick(900);const c=D.core;return {dead:!!m.dead,near:Math.hypot(m.x+m.w/2-(c.x+c.w/2),m.y+m.h/2-(c.y+c.h/2))}}""")
        check('a lone Mender flies into the Core, where the defenses reach it',lo['near']<40,lo)
        await ev(SETUP,[621])
        m2=await ev("""()=>{const D=__DH;D.P.inv=0;const hp=D.P.hp;const a=D.spawnAt('mender',D.P.x+8,D.P.y+10),b=D.spawnAt('mender',D.P.x+900,D.P.y-60),b2=D.spawnAt('mender',D.P.x+920,D.P.y-60);b.spd=b2.spd=0;b.hp=b.maxHp/2;const bh=b.hp,ch=D.core.hp;D.tick(120);return {p:D.P.hp,hp,b:b.hp,bh,core:D.core.hp,ch}}""")
        check('a Mender never hurts the player or the Core',m2['p']==m2['hp'] and m2['core']==m2['ch'],m2)
        check('Menders do not heal each other',abs(m2['b']-m2['bh'])<1e-6,m2)
        # Rift Wyrm: arrives from below on night 14, pays like the other endless bosses, is in the book
        await ev(SETUP,[630,'cozy'])
        wr=await ev("""()=>{const D=__DH;D.S.day=14;D.startNight(false);const inQ=D.S.spawnQ.filter(s=>s.type==='wyrm').length;D.S.spawnQ=[{type:'wyrm',elite:false,side:1,gap:3}];D.S.spawnT=0;D.tick(.3);
          const e=D.enemies.find(o=>o.type==='wyrm');const r={inQ,under:!!(e&&e.under),boss:!!(e&&e.boss),ban:(document.getElementById('banner')||{}).textContent||''};
          D.tick(60);r.alive=!!(e&&!e.dead);const o0={...D.S.ore};D.S.phase='day';D.hurtEnemy(e,1e9);D.tick(.1);r.ore=[D.S.ore.c-o0.c,D.S.ore.i-o0.i,D.S.ore.x-o0.x];const cp=D.corpses[D.corpses.length-1];r.corpse=cp&&[cp.k,cp.sw];r.k=D.META.st.k_wyrm||0;r.ach=!!D.META.ach.wyrm;return r}""")
        check('night 14 brings one Rift Wyrm; it tunnels (under) and is a boss',wr['inQ']==1 and wr['under'] and wr['boss'] and wr['alive'],wr)
        check('Rift Wyrm pays 20 Copper, 12 Iron, 6 Crystal (as the other endless bosses) and is counted',wr['ore'][0]>=20 and wr['ore'][1]>=12 and wr['ore'][2]>=6 and wr['k']==1,wr)
        check('the Rift Wyrm death animation uses its own sprite at its size',wr['corpse']==['wyrm',44],wr)
        # the day panel lists tonight's monsters as icon chips with counts, the boss first
        await ev(SETUP,[631,'cozy'])
        await ev("()=>{const D=__DH;D.S.day=14;D.S.nextWave=D.waveFor(14)}");await pg.wait_for_timeout(400)
        ch=await ev("""()=>{const D=__DH;const w=D.S.nextWave,box=document.getElementById('phW');
          return {boss:[...box.querySelectorAll('.wv')].map(e=>e.classList.contains('boss'))[0],chips:[...box.querySelectorAll('.wv[data-wv]')].map(e=>[e.dataset.wv,e.querySelector('b').textContent,!!e.querySelector('img'),e.title]),
          label:box.querySelector('.wvh span').textContent,names:Object.fromEntries(Object.keys(w).map(k=>[k,D.EDEF[k].name]))}}""")
        check('day panel: MONSTERS TONIGHT label, the Wyrm chip first, then one icon chip with count per monster (name as tooltip)',ch['label']=='MONSTERS TONIGHT' and ch['boss']==True and len(ch['chips'])>=9 and all(c[2] and c[1].startswith('×') and c[3]==ch['names'][c[0]] for c in ch['chips']),ch)
        # art, icons, journal, book
        art=await ev("()=>{const D=__DH;return ['splitter','mite','driller','mender','wyrm','wseg'].every(k=>D.ESPR[k]&&D.ESPR[k].length===2&&D.ESPR[k][0].width>0)&&['splitter','mite','driller','mender','wyrm'].every(k=>D.ICON['e_'+k])}")
        check('pixel art (2 frames) and icons for every new monster',art)
        await ev("()=>{const D=__DH;D.setModeRaw('menu')}")
        await ev(SETUP,[640])
        await ev("()=>{const D=__DH;for(const t of ['splitter','mite','driller','mender','wyrm'])D.S.kt[t]=2;D.openJournal()}");await pg.wait_for_timeout(200)
        jb=await ev("()=>[...document.querySelectorAll('#jB .bc b')].map(e=>e.textContent)")
        check('Journal monster list has the 5 new monsters by name (25 entries with the Sporeling and the Crystal Wilds, Glowmoss Jungle and Ember Wastes monsters)',len(jb)==25 and all(n in jb for n in ['Splitter','Splitling','Driller','Mender','Rift Wyrm']),jb)
        await ev("()=>__DH.setModeRaw('menu')")
        bk=await ev("""()=>{const D=__DH;for(const t of ['splitter','mite','driller','mender','wyrm'])D.META.st['k_'+t]=3;D.openMBook('menu');const o={};for(const t of ['splitter','mite','driller','mender','wyrm']){document.querySelector('[data-mb="'+t+'"]').click();
          o[t]={h:document.querySelector('#mbDet h3').textContent,role:document.querySelector('#mbDet .mbrole').className,hp:document.querySelector('#mbDet [data-st="hp"] b').textContent}}D.closeMBook();return o}""")
        check('Monster Book: the new monsters with names, health and the endless boss badge for the Wyrm',bk['splitter']['h']=='Splitter' and bk['mite']['h']=='Splitling' and bk['wyrm']['hp']=='3,200' and 'r_end' in bk['wyrm']['role'] and 'r_m' in bk['mender']['role'],bk)
        # draw every new monster on screen for a moment (render path, flash sprites, heal glow)
        await ev(SETUP,[650])
        await ev("""()=>{const D=__DH;D.S.phase='night';D.S.t=999;let x=D.P.x-200;for(const t of ['splitter','mite','driller','mender','crawler']){const e=D.spawnAt(t,x,D.P.y+20);e.hp=e.maxHp=1e9;e.flash=.5;x+=90}
          const w=D.spawnAt('wyrm',D.P.x+60,D.P.y+80);w.trail=[];w.hp=w.maxHp=1e9;D.enemies.find(e=>e.type==='crawler').hp=5e8}""")
        await pg.wait_for_timeout(1500)
        await pg.screenshot(path=str(pathlib.Path(os.environ.get('SHOT_DIR',str(OUT)))/'monsters.png'))
        al=await ev("()=>__DH.enemies.filter(e=>!e.dead).map(e=>e.type)")
        check('all new monsters draw and move for 1.5 s without errors',all(t in al for t in ['splitter','mite','driller','mender','wyrm']),al)
        ck=await ev("()=>{const D=__DH;for(const e of D.enemies.slice())if(['splitter','mite','driller','mender','wyrm'].includes(e.type)){e.hp=1;D.hurtEnemy(e,10)}return D.corpses.map(c=>c.k)}")
        await pg.wait_for_timeout(1000)
        check('their death animations draw for 1 s without errors',all(t in ck for t in ['splitter','mite','driller','mender','wyrm']),ck)
        await ev("()=>{__DH.enemies.length=0;__DH.S.phase='day';__DH.setModeRaw('menu')}")
        print(len(errs),'page error(s)');[print(e) for e in errs[:10]]
        await b.close()
        print('NO ERRORS' if not fails and not errs else 'FAILED: '+str(fails))
        if fails or errs: sys.exit(1)
asyncio.run(main())
