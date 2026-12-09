import os,sys,pathlib,re
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# Ore left: the big map's "Ore left" panel (left / right of the Core, deep), the "New ore" markers on veins grown back at dawn,
# the dawn toast that names the nearest one, and the once-per-day tip + edge arrow when the area around the Core is mined out.
# All of it is UI only (ORELEFT); REGROW holds ALFA's approved numbers (pct .5, veins 10). Note: __DH.tick(n) runs n frames of 1/30 s.
SETUP="""(a)=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode=a[1]||'cozy';D.META.sel.diff=0;D.META.sel.curses=[];D.META.sel.char='miner';D.META.sel.coop=a[3]?1:0;D.start(a[0],a[2]||'m');D.setModeRaw('play');D.S.tip=null;D.S.tut=-1;
  D.enemies.length=0;D.S.spawnQ=[];D.S.caveT=1e9;D.S.phase='day';D.TQ.length=0;D.turrets.length=0;D.SET.hints=true}"""
# Region of a tile, counted here on its own (not with the game's helper): deep from ORELEFT.deep, else left/right of the Core column.
REG="""const D=__DH,W=D.W,cc=Math.floor((D.core.x+D.core.w/2)/20),reg=i=>{const x=i%W,y=(i-x)/W;return y-D.surf[x]>=D.ORELEFT.deep?'d':x<cc?'l':'r'};"""
# Keeps only the given share of the ore of each region (1 = all, 0 = none, an integer > 1 = that many tiles).
KEEP="""(k)=>{"""+REG+"""const t=D.tiles,ids={l:[],r:[],d:[]};for(let i=0;i<t.length;i++)if(D.isOreT(t[i]))ids[reg(i)].push(i);
  const out={};for(const g in ids){const a=ids[g],want=k[g]>1?k[g]:Math.floor(a.length*k[g]);for(let j=want;j<a.length;j++)t[a[j]]=3;out[g]=Math.min(want,a.length)}D.OLC=null;return out}"""
PANEL="""()=>{const D=__DH;D.openMap();const el=document.getElementById('mapOre'),o={};for(const r of el.querySelectorAll('[data-ol]'))o[r.dataset.ol]={lv:+r.className.match(/lv(\\d)/)[1],w:r.querySelector('em').textContent,bar:r.querySelector('.olb i').style.width,ty:[...r.querySelectorAll('.gem')].map(g=>g.className.slice(-1))};
  return{o,text:el.innerText,html:el.innerHTML,words:[0,1,2,3].map(i=>D.T('ol_lv'+i)),note:D.T('ol_note'),vis:el.offsetParent!==null}}"""
STRIP="""(keep)=>{const D=__DH,t=D.tiles,ids=[];for(let i=0;i<t.length;i++)if(D.isOreT(t[i]))ids.push(i);const goal=Math.floor(D.S.ore0*keep);
  for(let k=0;ids.length-k>goal;k++){t[ids[k]]=3}return D.oreCount()}"""
# Removes all ore within r tiles of the Core and of player 1 (the "mined out around the Core" case).
CLEARNEAR="""(r)=>{const D=__DH,W=D.W,t=D.tiles,pts=[[(D.core.x+D.core.w/2)/20,(D.core.y+D.core.h/2)/20],[(D.P1.x+D.P1.w/2)/20,(D.P1.y+D.P1.h/2)/20]];let n=0;
  for(let i=0;i<t.length;i++){if(!D.isOreT(t[i]))continue;const x=i%W,y=(i-x)/W;if(pts.some(p=>Math.hypot(x+.5-p[0],y+.5-p[1])<=r)){t[i]=3;n++}}D.OLC=null;return n}"""
HOLD="""()=>{const D=__DH,p=D.P1;p.vx=0;p.vy=0}"""
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        errs=[];fails=[]
        def check(name,ok,detail=''):
            print(('ok   ' if ok else 'FAIL ')+name+(f' -> {detail}' if detail!='' else ''))
            if not ok: fails.append(name)
        async def page(w,h,lang=None):
            pg=await b.new_page(viewport={'width':w,'height':h})
            pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
            pg.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
            await pg.goto(GAME)
            await pg.evaluate("(l)=>{localStorage.clear();localStorage.setItem('deephold_tut','1');if(l)localStorage.setItem('deephold_set',JSON.stringify({lang:l}))}",lang)
            await pg.reload();await pg.wait_for_function("()=>!!window.__DH");return pg
        pg=await page(1280,800);ev=pg.evaluate

        # ---- UI-only table, gameplay numbers untouched ----
        r=await ev("()=>({O:__DH.ORELEFT,R:__DH.REGROW})")
        check('ORELEFT holds the UI tuning; REGROW has the approved numbers',r['O']['deep']==50 and r['O']['wait']>0 and r['R']=={'pct':.5,'veins':10,'len':[3,5],'core':15,'cu':30,'fe':60,'feCu':.2,'deepX':.3,'margin':2,'est':6.4},r)

        # ---- map panel: levels per region in a constructed world ----
        await ev(SETUP,[777,'cozy','m'])
        k=await ev(KEEP,{'l':0,'r':1,'d':10})
        r=await ev(PANEL)
        o=r['o']
        check('a fresh right side reads Lots, with a full-ish bar and ore type icons',o['r']['lv']==3 and o['r']['w']==r['words'][3] and o['r']['ty'] and float(o['r']['bar'][:-1])>=50,o['r'])
        check('a left side with no ore reads None, empty bar, no icons',o['l']['lv']==0 and o['l']['w']==r['words'][0] and o['l']['bar']=='0%' and not o['l']['ty'],o['l'])
        check('a deep region with 10 ore tiles left reads Little',o['d']['lv']==1 and o['d']['w']==r['words'][1],[k,o['d']])
        check('the panel says mining out never ends the game',r['note'] in r['text'] and r['vis'],r['text'][-120:])
        await ev("()=>__DH.setModeRaw('play')")
        await ev(KEEP,{'l':1,'r':.3,'d':1})
        r=await ev(PANEL);o=r['o']
        check('30% of a side left reads Some',o['r']['lv']==2 and o['r']['w']==r['words'][2],o['r'])
        digits=set(re.findall(r'\d+',r['text']))
        check('no positions leak: the only number in the panel is the depth line (50 m)',digits<={'50'} and 'tx' not in r['html'] and 'ty=' not in r['html'],[digits])
        await ev("()=>__DH.setModeRaw('play')")
        # Daily: ore does not grow back there, the note says so
        await ev(SETUP,[0,'daily','m'])
        r=await ev(PANEL)
        nt=await ev("()=>__DH.T('ol_note0')")
        check('Daily: the note says ore does not grow back',nt in r['text'] and r['note'] not in r['text'],r['text'][-100:])
        await ev("()=>__DH.setModeRaw('play')")

        # ---- the scan is cached and cheap ----
        await ev(SETUP,[4242,'cozy','l'])
        c=await ev("""()=>{const D=__DH;let t=performance.now();for(let i=0;i<20;i++)D.olCount(true);const full=(performance.now()-t)/20;D.olCount();t=performance.now();for(let i=0;i<1000;i++)D.olCount();const cached=(performance.now()-t)/1000;
          const a=D.olCount(),x=D.tiles.findIndex(v=>D.isOreT(v));D.tiles[x]=3;D.markDirty(x%D.W,Math.floor(x/D.W));const b=D.olCount();D.OLC.t-=D.ORELEFT.every+1;const c=D.olCount();return{full,cached,same:a===b,re:c!==b,n:[a.l.n+a.r.n+a.d.n,c.l.n+c.r.n+c.d.n]}}""")
        check('scan: a full count of a Large world under 5 ms, a cached call far below (and under 5 ms)',c['full']<5 and c['cached']<.05,c)
        check('a tile change recounts at most every ORELEFT.every ms, then counts it',c['same'] and c['re'] and c['n'][1]==c['n'][0]-1,c)

        # ---- regrown veins: markers, toast, save/load, mined or seen ----
        await ev(SETUP,[777,'cozy','m'])
        await ev(STRIP,.1)
        r=await ev("""()=>{const D=__DH;D.TQ.length=0;const got=D.regrowDawn(),nv=D.S.nv,p=D.P1,px=(p.x+p.w/2)/20,py=(p.y+p.h/2)/20;let b=null,bd=1e9;
          for(const v of nv){const m=D.nvMid(v.t),d=Math.hypot(m[0]-px,m[1]-py);if(d<bd){bd=d;b=m}}
          const dir=D.T(b[0]<px?'ev_left':'ev_right'),n=Math.max(1,Math.round(Math.abs(b[0]-px))),m=Math.max(0,Math.round(b[1]-D.surf[Math.floor(b[0])]));
          return{got,nv:nv.length,allOre:nv.every(v=>v.t.every(c=>D.isOreT(D.tiles[c[1]*D.W+c[0]]))),msg:D.RGM,queued:D.TQ.includes(D.RGM),dir,n,m,key:D.KL('map'),day:nv.every(v=>v.d===D.S.day)}}""")
        check('every vein grown at dawn is stored as a New ore marker',r['got']>=1 and r['nv']==r['got'] and r['allOre'] and r['day'],r)
        check('the dawn toast names the nearest vein: distance, direction, depth and the Map key',r['queued'] and f"{r['n']} m to the {r['dir']}" in r['msg'] and f"{r['m']} m down" in r['msg'] and f"({r['key']})" in r['msg'],r['msg'])
        px=await ev("""()=>{const D=__DH;D.explored.fill(1);D.buildMiniBase();D.openMap();D.drawBigMap();const g=document.getElementById('bigmap').getContext('2d'),v=D.S.nv[0],m=D.nvMid(v.t);
          const a=[...g.getImageData(Math.round(m[0]*4),Math.round(m[1]*4),1,1).data].slice(0,3);D.setModeRaw('play');D.drawMini();const q=D.mini.getContext('2d');
          const b=[...q.getImageData(Math.floor(m[0])-1,Math.floor(m[1])-1,1,1).data].slice(0,3);return{a,b,lg:document.getElementById('mapLg').textContent.includes(D.T('mp_new'))}}""")
        lime=lambda c:abs(c[0]-180)<8 and abs(c[1]-255)<8 and abs(c[2]-106)<8
        check('the big map and the minimap mark a new vein (lime), and the legend lists "New ore"',lime(px['a']) and lime(px['b']) and px['lg'],px)
        r=await ev("""()=>{const D=__DH;D.buildMiniBase();const same=D.buildMiniBase(),cx=Math.floor((D.core.x+D.core.w/2)/20)+40,x=[cx,D.surf[cx]+30],i=x[1]*D.W+x[0],t=D.tiles[i];D.setModeRaw('play');
          const rd=()=>{D.drawMini();return [...D.mini.getContext('2d').getImageData(Math.floor(x[0]),Math.floor(x[1]),1,1).data].slice(0,3).join()};const a=rd();
          D.tiles[i]=t?0:3;const ch=D.buildMiniBase(),b=rd();D.tiles[i]=t;D.buildMiniBase();return{same,ch,a,b}}""")
        check('audit: the minimap base is uploaded only when a pixel changed, and a changed tile still shows at once',r['same'] is False and r['ch'] is True and r['a']!=r['b'],r)
        r=await ev("""()=>{const D=__DH,n=D.S.nv.length,f=JSON.stringify(D.S.nv);D.save();const d=JSON.parse(localStorage.getItem('deephold_save'));D.setModeRaw('menu');D.load('cz');D.setModeRaw('play');
          return{n,saved:Array.isArray(d.S.nv)&&d.S.nv.length===n,back:JSON.stringify(D.S.nv)===f,od:D.S.olDay}}""")
        check('the markers survive save and load',r['saved'] and r['back'],r)
        r=await ev("""()=>{const D=__DH,p=D.P1;p.x=(D.core.x);p.y=D.core.y;const v=D.S.nv[0],n=D.S.nv.length;for(const c of v.t){D.tiles[c[1]*D.W+c[0]]=0}D.olTick(1);
          const gone=!D.S.nv.includes(v)&&D.S.nv.length===n-1;const w=D.S.nv[0],m=D.nvMid(w.t);p.x=m[0]*20-p.w/2;p.y=m[1]*20-p.h/2;D.olTick(1);return{gone,seen:!D.S.nv.includes(w),left:D.S.nv.length,n}}""")
        check('a mined-out vein loses its marker; a vein a player came near loses it too',r['gone'] and r['seen'] and r['left']==r['n']-2,r)

        # ---- old saves ----
        r=await ev("""()=>{const D=__DH;D.save();const d=JSON.parse(localStorage.getItem('deephold_save'));delete d.S.nv;delete d.S.olDay;localStorage.setItem('deephold_save',JSON.stringify(d));D.setModeRaw('menu');const ok=D.load('cz');D.setModeRaw('play');
          const a={ok,nv:D.S.nv,od:D.S.olDay};d.S.nv=[{t:[[99999,1],'x',[3]]},'bad',{t:'no'}];d.S.olDay='z';localStorage.setItem('deephold_save',JSON.stringify(d));D.setModeRaw('menu');a.ok2=D.load('cz');D.setModeRaw('play');a.nv2=D.S.nv;a.od2=D.S.olDay;
          D.openMap();a.panel=document.querySelectorAll('#mapOre [data-ol]').length;D.setModeRaw('play');return a}""")
        check('a save without the new fields (or with broken ones) loads: no markers, no tip day',r['ok'] and r['nv']==[] and r['od']==0 and r['ok2'] and r['nv2']==[] and r['od2']==0 and r['panel']==3,r)

        # ---- mined-out hint: once per day, region with the most ore, arrow ----
        async def hint_run(secs):
            return await ev("""(s)=>{const D=__DH;for(let i=0;i<s*2;i++){D.P1.vx=0;D.olTick(.5)}return{tip:D.S.tip&&D.S.tip.k,v:D.S.tip&&D.S.tip.v,olA:D.S.olA,od:D.S.olDay,day:D.S.day}}""",secs)
        await ev(SETUP,[777,'cozy','m'])
        await ev(CLEARNEAR,22)
        w=await ev("()=>__DH.ORELEFT.wait")
        r=await hint_run(w-2)
        check('no tip before ORELEFT.wait seconds',r['tip'] is None,r)
        best=await ev("()=>{"+REG+"const c={l:0,r:0,d:0};for(let i=0;i<D.tiles.length;i++)if(D.isOreT(D.tiles[i]))c[reg(i)]++;return Object.keys(c).sort((a,b)=>c[b]-c[a])[0]}")
        r=await hint_run(3)
        check('mined out near the Core: a tip names the region with the most ore left, with a distance',r['tip']=='ol_hint_'+best and r['v'] and r['v']['n']%5==0 and r['v']['n']>0 and r['od']==r['day'],[best,r])
        txt=await ev("()=>document.getElementById('qText').textContent")
        await pg.wait_for_timeout(150)
        txt=await ev("()=>document.getElementById('qText').textContent")
        check('the tip box shows the text with the number filled in',str(r['v']['n']) in txt and '{' not in txt,txt)
        a=await ev("""()=>{const D=__DH;D.S.olA.x=D.cam.x+D.VW*3;D.S.olA.y=D.cam.y+D.VH/2;D.S.olA.t=5;return new Promise(res=>requestAnimationFrame(()=>requestAnimationFrame(()=>{const o=D.OLA,vw=D.VW,vh=D.VH,ph=document.getElementById('phase').getBoundingClientRect();
          res({o,vw,vh,clear:!o||!(o.x*o.z+34>ph.left&&o.x*o.z-34<ph.right&&o.y*o.z-13<ph.bottom)})})))}""")
        check('an edge arrow points at the ore region (right screen edge, clear of the day panel)',a['o'] is not None and a['o']['x']>a['vw']-80 and 0<a['o']['y']<a['vh'] and a['clear'],a)
        r=await ev("()=>{const D=__DH;D.S.olA.t=.1;D.olTick(.2);return D.S.olA}")
        check('the arrow goes away after its time',r is None,r)
        await ev("()=>{__DH.S.tip=null}")
        r=await hint_run(w+5)
        check('only once per day',r['tip'] is None,r)
        await ev("()=>{__DH.S.day++}")
        r=await hint_run(w+1)
        check('the next day it can show again',r['tip'] is not None and r['tip'].startswith('ol_hint_'),r)
        # known ore nearby: no tip
        await ev(SETUP,[777,'cozy','m'])
        await ev("()=>{const D=__DH;D.explored.fill(1)}")
        r=await hint_run(w+5)
        check('ore still known near the Core: no tip',r['tip'] is None,r)
        # hints off, tutorial
        await ev(SETUP,[777,'cozy','m']);await ev(CLEARNEAR,22);await ev("()=>{__DH.SET.hints=false}")
        r=await hint_run(w+5)
        check('Settings > Hints off: no tip',r['tip'] is None and r['olA'] is None,r)
        await ev(SETUP,[777,'cozy','m']);await ev(CLEARNEAR,22);await ev("()=>{__DH.S.tut=2}")
        r=await hint_run(w+5);await ev("()=>{__DH.S.tut=-1;__DH.S.tip=null}")
        check('in the tutorial: no tip',r['tip'] is None or not str(r['tip']).startswith('ol_'),r)
        # Peaceful and co-op work
        await ev(SETUP,[777,'peace','m']);await ev(CLEARNEAR,22)
        r=await hint_run(w+1)
        check('Peaceful: the tip shows too',r['tip'] is not None and r['tip'].startswith('ol_hint_'),r)
        await ev(SETUP,[777,'cozy','m',1]);await ev(CLEARNEAR,22)
        r=await hint_run(w+1)
        check('co-op: the tip shows (player 1\'s view)',r['tip'] is not None and r['tip'].startswith('ol_hint_') and await ev("()=>!!__DH.P2"),r)
        # no ore anywhere: a tip that says new veins grow back, no arrow
        await ev(SETUP,[777,'cozy','m']);await ev(KEEP,{'l':0,'r':0,'d':0})
        r=await hint_run(w+1)
        check('no ore left at all: the tip says veins grow back at dawn, no arrow',r['tip']=='ol_none' and r['olA'] is None,r)
        # texts in every language: numbers filled, no placeholders left, the Map key filled
        t=await ev("""()=>{const D=__DH,o=[];for(const l of Object.keys(D.L)){D.setLang(l);for(const k of ['ol_hint_l','ol_hint_r','ol_hint_d','rg_near']){const s=D.F(k,{n:37,m:12,d:D.T('ev_left')});if(!s.includes('37')||/[{}]/.test(s)||s===D.L.en[k]&&l!=='en')o.push(l+':'+k)}}D.setLang('en');return o}""")
        check('every language fills the numbers and the Map key (no {placeholders} left)',t==[],t)

        # ---- review fixes ----
        # Daily/Weekly: no ore anywhere -> the tip must not promise regrowth (regrowth is off there)
        for md in ('daily','weekly'):
            await ev(SETUP,[0,md,'m']);await ev(KEEP,{'l':0,'r':0,'d':0})
            r=await hint_run(w+1)
            ro=await ev("()=>({on:__DH.regrowOn(),t:__DH.T('ol_none0')})")
            check(f'{md}: no ore left -> the tip says ore does not grow back here (ol_none0), no arrow',r['tip']=='ol_none0' and r['olA'] is None and not ro['on'],[r,ro])
        # Rift Ore: hidden before the Rift is found, counted once it is
        await ev(SETUP,[7,'cozy','m'])
        await ev(KEEP,{'l':0,'r':0,'d':0})
        r0=await ev("()=>{const D=__DH;D.S.drill=0;D.S.maxD=0;D.S.ore.r=0;D.OLC=null;return{seen:D.riftSeen(),n:D.olCount(true).d.n,rift:[...D.tiles].filter(t=>t===D.RIFTORE).length}}")
        p0=await ev(PANEL);await ev("()=>__DH.setModeRaw('play')")
        await ev("()=>{const D=__DH;D.S.drill=1;D.OLC=null}")
        p1=await ev(PANEL);await ev("()=>__DH.setModeRaw('play')")
        r=await hint_run(w+1)
        check('Rift Ore before the Rift is found: deep reads None, no Rift icon',not r0['seen'] and r0['rift']>0 and p0['o']['d']['lv']==0 and 'r' not in p0['o']['d']['ty'],[r0,p0['o']['d']])
        check('Rift Ore once the Rift is found: deep is not None and shows the Rift icon; the tip points deep',p1['o']['d']['lv']>0 and 'r' in p1['o']['d']['ty'] and r['tip']=='ol_hint_d' and r['olA'] is not None,[p1['o']['d'],r['tip']])
        # big map markers pulse (the map redraws every 300 ms), and stay still with Reduce flashes
        await ev(SETUP,[777,'cozy','m']);await ev(STRIP,.1);await ev("()=>{const D=__DH;D.regrowDawn();D.explored.fill(1);D.buildMiniBase();D.openMap()}")
        # hash of the pixels around the first marker only (the rest of the map may animate)
        HS="""(ms)=>new Promise(res=>{const D=__DH,c=document.getElementById('bigmap'),m=D.nvMid(D.S.nv[0].t),out=[];let k=0;const f=()=>{const d=c.getContext('2d').getImageData(Math.round(m[0]*4)-16,Math.round(m[1]*4)-16,32,32).data;let h=0;for(let i=0;i<d.length;i++)h=(h*31+d[i])|0;out.push(h);if(++k<8)setTimeout(f,ms);else res([...new Set(out)].length)};f()})"""
        n1=await ev(HS,170)
        await ev("()=>{__DH.SET.rflash=true}");await pg.wait_for_timeout(400)
        n2=await ev(HS,170)
        mm=await ev("""()=>new Promise(res=>{const D=__DH;D.setModeRaw('play');const q=D.mini.getContext('2d'),m=D.nvMid(D.S.nv[0].t),o=[];let k=0;const f=()=>{D.drawMini();const d=q.getImageData(Math.floor(m[0])-3,Math.floor(m[1])-3,6,6).data;let h=0;for(let i=0;i<d.length;i++)h=(h*31+d[i])|0;o.push(h);if(++k<6)setTimeout(f,230);else res([...new Set(o)].length)};f()})""")
        await ev("()=>{__DH.SET.rflash=false}")
        check('the big map\'s New ore markers pulse while the map is open',n1>1,n1)
        check('with Reduce flashes the big map and minimap markers stay still',n2==1 and mm==1,[n2,mm])
        # touch: the dawn toast names the on-screen Map button, not a keyboard key
        k=await ev("()=>{const D=__DH;D.setDev('touch');const a=D.KL('map'),b=D.T('h_map').toUpperCase();D.setDev('kb');return{a,b,kb:D.KL('map')}}")
        check('touch: {K_map} is the MAP button text, not a key letter',k['a']==k['b'] and k['a']!=k['kb'],k)
        await pg.close()

        # ---- the arrow's pill is never under the tip box, the minimap or the stats panel ----
        OV="(a,b)=>a.l<b.r&&a.r>b.l&&a.t<b.b&&a.b>b.t"
        ARROW="""async(dir)=>{const D=__DH;D.SET.map=true;const a=D.S.olA;a.t=8;const VW=D.VW,VH=D.VH;
          if(dir==='d'){a.x=D.cam.x+VW/2+20;a.y=D.cam.y+VH*3}else if(dir==='ur'){a.x=D.cam.x+VW*3;a.y=D.cam.y-VH*3}else{a.x=D.cam.x-VW*3;a.y=D.cam.y-VH*3}
          await new Promise(r=>setTimeout(r,420));await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));const o=D.OLA;if(!o)return{none:1};
          const pill={l:(o.x-34)*o.z,r:(o.x+44)*o.z,t:(o.y-13)*o.z,b:(o.y+13)*o.z},box={};for(const id of ['quest','mm','tl','phase']){const e=document.getElementById(id);if(e.classList.contains('hidden'))continue;const r=e.getBoundingClientRect();box[id]={l:r.left,r:r.right,t:r.top,b:r.bottom}}
          const ov=("""+OV+"""),hit=Object.keys(box).filter(k=>ov(pill,box[k]));return{pill,hit,quest:!!box.quest,mm:!!box.mm,inside:pill.l>=0&&pill.r<=innerWidth+1&&pill.t>=0&&pill.b<=innerHeight}}"""
        bad={}
        for (W_,H_) in [(844,390),(1280,800)]:
            pg=await page(W_,H_);ev=pg.evaluate
            await ev(SETUP,[777,'cozy','m']);await ev(CLEARNEAR,22);await hint_run(w+1)
            await pg.wait_for_timeout(200)
            for dr in ('d','ur','ul'):
                r=await ev(ARROW,dr)
                if r.get('none') or r['hit'] or not r['inside'] or (dr=='d' and not r['quest']) or (dr!='d' and not r['mm']): bad[f'{W_}x{H_} {dr}']=r
            await pg.close()
        check('the edge arrow stays clear of the tip box (pointing down), the minimap and the stats panel (pointing up)',bad=={},bad)

        # ---- layout: all 8 languages fit on a phone (844x390) and a laptop (1280x800) ----
        SCAN="""()=>{const W=innerWidth,H=innerHeight,bad=[];let n=0;for(const e of document.querySelectorAll('#map *')){if(![...e.childNodes].some(x=>x.nodeType===3&&x.textContent.trim()))continue;const cs=getComputedStyle(e);if(cs.visibility==='hidden'||cs.display==='none')continue;
          const r=e.getBoundingClientRect();if(!r.width||!r.height)continue;n++;const sr=document.querySelector('#map .sheet').getBoundingClientRect();
          if(r.left<Math.max(-1,sr.left-1)||r.right>Math.min(W+1,sr.right+1))bad.push('outside: '+e.tagName+'.'+e.className+' '+e.textContent.trim().slice(0,30));
          else if(e.clientWidth>0&&e.scrollWidth>e.clientWidth+1)bad.push('cut: '+e.tagName+'.'+e.className+' '+e.textContent.trim().slice(0,30))}
          const p=document.getElementById('mapOre').getBoundingClientRect(),m=document.getElementById('bigmap').getBoundingClientRect(),s=document.querySelector('#map .sheet').getBoundingClientRect();
          if(p.width<120)bad.push('panel too narrow '+p.width);if(m.width<150)bad.push('map too small '+m.width);if(p.left<m.right-1&&p.top<m.bottom-1&&p.bottom>m.top+1&&p.right>m.left+1)bad.push('panel over map');
          if(s.bottom>H+1||s.top<-1)bad.push('sheet off screen');return[n,bad]}"""
        out={}
        for lang in ['en','id','es','zh','pt','ru','de','ja']:
            for (w,h) in [(844,390),(1280,800)]:
                pg=await page(w,h,lang)
                await pg.evaluate(SETUP,[777,'cozy','m']);await pg.evaluate("()=>__DH.openMap()");await pg.wait_for_timeout(400)
                n,bad=await pg.evaluate(SCAN)
                if bad or n<8: out[f'{lang} {w}x{h}']=[n]+bad[:4]
                if lang in ('de','ja') and w==844: await pg.screenshot(path=str(pathlib.Path(__file__).resolve().parent/'out'/f'oreleft_{lang}.png'))
                await pg.close()
        check('the map with its Ore left panel fits in all 8 languages at 844x390 and 1280x800 (nothing cut, outside or overlapping)',out=={},out)
        await b.close()
        for e in errs: print(e)
        if errs: fails.append('errors')
        print('FAILURES:',fails) if fails else print('NO ERRORS')
        sys.exit(1 if fails else 0)
asyncio.run(main())
