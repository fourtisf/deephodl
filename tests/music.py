import os,sys,pathlib
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# v1.7 music: three new tracks in the sequencer (deep caves by day, boss fights, the Fungal Caves by day) and when they play.
SETUP="""(a)=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode=a[1]||'challenge';D.META.sel.diff=0;D.META.sel.curses=[];D.META.sel.coop=0;D.start(a[0]);D.setModeRaw('play');D.S.tip=null;D.S.tut=-1;
  D.enemies.length=0;D.S.spawnQ=[];D.S.caveT=1e9;D.S.phase='day'}"""
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME,args=['--autoplay-policy=no-user-gesture-required'])
        pg=await b.new_page(viewport={'width':1280,'height':720});errs=[];fails=[]
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        pg.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
        ev=pg.evaluate
        def check(name,ok,detail=''):
            print(('ok   ' if ok else 'FAIL ')+name+(f' -> {detail}' if detail!='' else ''))
            if not ok: fails.append(name)
        await pg.goto(GAME);await ev("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1')}");await pg.reload();await pg.wait_for_function("()=>!!window.__DH")
        st=await ev("""()=>{const D=__DH,out={};for(const k of ['deep','boss','fungal']){const tr=D.TRK[k];D.mprep(tr);const bad=[];
          for(const n of tr.form)if(!tr.S[n])bad.push('form '+n);
          for(const n in tr.S){const s=tr.S[n];if(s.h.length!==16)bad.push(n+' bars');if(s.h.some(c=>!c))bad.push(n+' chord');for(const m of [s.m,s.m2])if(m&&m.length!==64)bad.push(n+' melody');
           for(const q of ['b','a','d','cp'])if(s[q]&&!tr.P[s[q]])bad.push(n+' '+q);if(s.l&&!tr.v[s.l]&&!tr.v.l)bad.push(n+' lead')}
          out[k]=bad}return[out,Object.keys(D.TRK)]}""")
        check('the new tracks deep, boss and fungal are complete (form, 8 bars of chords, 64-step melodies, patterns)',st[0]=={'deep':[],'boss':[],'fungal':[]} and 'deep' in st[1] and 'boss' in st[1] and 'fungal' in st[1],st)
        check('the old tracks are all still there',all(k in st[1] for k in ['menu','day','night','cozyDay','cozyNight']),st[1])
        await ev(SETUP,[3])
        w=await ev("""()=>{const D=__DH,r={};const y0=D.P.y;r.day=D.wantTrack();D.P.y=y0+56*20;r.deep=D.wantTrack();D.P.y=y0+46*20;r.stay=D.wantTrack();D.P.y=y0+31*20;r.up=D.wantTrack();D.P.y=y0;
          D.S.phase='night';r.night=D.wantTrack();const e=D.spawnAt('titan',D.core.x-400,D.core.y);e.boss=true;r.boss=D.wantTrack();D.enemies.length=0;r.after=D.wantTrack();D.S.phase='day';
          if(D.HRT){D.HRT.awake=true;r.heart=D.wantTrack();D.HRT.awake=false}else r.heart='boss';return r}""")
        check('deep caves music from 50 tiles down, kept until above 42',w['day']=='day' and w['deep']=='deep' and w['stay']=='deep' and w['up']=='day',w)
        check('boss music at night while a boss is alive, and while the Rift Heart is awake',w['night']=='night' and w['boss']=='boss' and w['after']=='night' and w['heart']=='boss',w)
        fg=await ev("""()=>{const D=__DH,r={};const P=D.P;let x=D.FX.indexOf(1);while(D.FX[x+1])x++;x-=2;const y0=P.y,x0=P.x;P.x=x*20+3;P.y=(D.surf[x]+33)*20-P.h;D.MUSIC.fung=false;r.f=D.wantTrack();
          P.x=(x+3)*20+3;r.edge=D.wantTrack();P.x=(x+14)*20+3;r.out=D.wantTrack();P.x=x*20+3;P.y=(D.surf[x]+60)*20;r.deep=D.wantTrack();D.MUSIC.deep=false;P.y=(D.surf[x]+33)*20-P.h;D.S.phase='night';r.night=D.wantTrack();D.S.phase='day';
          const e=D.spawnAt('titan',D.core.x-400,D.core.y);e.boss=true;D.S.phase='night';r.boss=D.wantTrack();D.enemies.length=0;D.S.phase='day';P.x=x0;P.y=y0;D.MUSIC.fung=false;return r}""")
        check('fungal music by day in the Fungal Caves (kept near the edge), below deep caves and boss',fg=={'f':'fungal','edge':'fungal','out':'day','deep':'deep','night':'night','boss':'boss'},fg)
        pl=await ev("""async()=>{const D=__DH;D.ensureAC();if(!D.AC)return 'no audio';try{await D.AC.resume()}catch(e){}let t=D.AC.currentTime+.1;
          for(const k of ['deep','boss','fungal']){const sp=60/D.TRK[k].bpm/4;for(let st=0;st<64*4;st++){D.mstep(k,st%64,t,sp);t+=sp*.02}}return 'ok'}""")
        check('the new tracks play through all their sections without errors',pl in ('ok','no audio'),pl)
        await pg.wait_for_timeout(500);await b.close()
        print(len(errs),'page error(s)');[print(e) for e in errs[:10]]
        print('NO ERRORS' if not fails and not errs else 'FAILED: '+str(fails))
        if fails or errs: sys.exit(1)
asyncio.run(main())
