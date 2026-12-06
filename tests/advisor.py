import os,sys,pathlib,json
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
OUT=pathlib.Path(__file__).resolve().parent/"out";OUT.mkdir(exist_ok=True)
import asyncio
from playwright.async_api import async_playwright
# Night briefing (readiness advisor): the readiness level (Ready / Risky / Danger) from the coming wave against the player's
# defenses, the recommendations, the {K_night} gate (Risky or Danger opens the briefing, a second press starts the night),
# the setting (When in danger / Always / Off = the old behaviour), Peaceful and the tutorial never see it, gamepad and
# player 2's pad, and every language at phone (844x390) and Steam Deck (1280x800) size. __DH.tick(n) runs n frames of 1/30 s.
START="""(a)=>{const D=__DH;D.setModeRaw('menu');D.META.sel.mode=a[0];D.META.sel.diff=0;D.META.sel.curses=[];D.META.sel.coop=a[1]||0;D.start(11);D.setModeRaw('play');D.S.tip=null;D.enemies.length=0;D.S.spawnQ=[];D.ADVC=null}"""
# A defense setup: day, turrets [[type,count,level]], Weapon Power level, ore. Turrets alternate left and right of the Core.
SETUP="""(a)=>{const D=__DH,S=D.S;S.day=a.day;S.nextWave=D.waveFor(a.day);D.turrets.length=0;const cx=Math.floor(D.core.x/20);let k=0;
 for(const [t,n,l] of a.t)for(let i=0;i<n;i++){const side=a.one?-1:(k%2?1:-1),tx=cx+side*(3+(a.one?k:k>>1));let ty=0;while(ty<D.H-2&&!D.tiles[(ty+1)*D.W+tx])ty++;D.turrets.push({type:t,tx,ty,x:tx*20,y:ty*20,w:20,h:20,lvl:l||1});k++}
 S.blaster=a.w||1;if(a.ore)Object.assign(S.ore,a.ore);D.core.hp=D.core.maxHp*(a.core||1);D.ADVC=null;const r=D.advGet(true);
 return {lv:r.lv,score:r.score,noAir:r.noAir,recs:D.advRecs(r).map(x=>x.t),costs:D.advRecs(r).map(x=>x.c)}}"""
MOCK="""(n)=>{window.__gps=Array.from({length:n},(_,k)=>({id:'Mock Pad '+k,index:k,connected:true,axes:[0,0,0,0],buttons:Array.from({length:17},()=>({pressed:false,value:0}))}));navigator.getGamepads=()=>window.__gps}"""
SCAN="""()=>{const W=innerWidth,H=innerHeight,bad=[];let n=0;for(const e of document.querySelectorAll('#brief *,#phase *')){
  if(![...e.childNodes].some(x=>x.nodeType===3&&x.textContent.trim()))continue;const cs=getComputedStyle(e);if(cs.visibility==='hidden'||cs.display==='none'||+cs.opacity===0)continue;
  const r=e.getBoundingClientRect();if(!r.width||!r.height)continue;n++;const sc=e.closest('.mcard,.panel'),sr=sc?sc.getBoundingClientRect():{left:0,right:W};
  if(r.left<Math.max(-1,sr.left-1)||r.right>Math.min(W+1,sr.right+1))bad.push('outside: '+e.tagName+'.'+e.className+' '+e.textContent.trim().slice(0,30));
  else if(e.clientWidth>0&&e.scrollWidth>e.clientWidth+1)bad.push('cut: '+e.tagName+'.'+e.className+' '+e.textContent.trim().slice(0,30))}return[n,bad]}"""
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        fails=[];errs=[]
        def check(name,ok,detail=''):
            print(('ok   ' if ok else 'FAIL ')+name+(f' -> {detail}' if detail!='' else ''))
            if not ok: fails.append(name)
        async def page(w,h,setup="()=>{localStorage.clear();localStorage.setItem('deephold_tut','1')}"):
            pg=await b.new_page(viewport={'width':w,'height':h})
            pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
            pg.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
            await pg.goto(GAME);await pg.evaluate(setup);await pg.reload();await pg.wait_for_function("()=>!!window.__DH")
            return pg
        st="()=>({mode:__DH.mode,ph:__DH.S.phase,day:__DH.S.day,q:__DH.S.spawnQ.length})"
        # ================= settings =================
        pg=await page(1280,800);ev=pg.evaluate
        check('setting: default is "Always" (the briefing opens on every night)',await ev("()=>__DH.SET.brief")=='on')
        await ev("()=>document.getElementById('setBtn').click()");await pg.wait_for_timeout(200)
        lab=await pg.inner_text('#tBrief');check('setting: Night briefing toggle in Settings',(await ev("()=>__DH.T('g_brief')")).upper() in lab.upper() and (await ev("()=>__DH.T('g_br_on')")).upper() in lab.upper(),lab)
        seq=[]
        for i in range(3):
            await pg.click('#tBrief');await pg.wait_for_timeout(60);seq.append([await ev("()=>__DH.SET.brief"),await ev("()=>JSON.parse(localStorage.getItem('deephold_set')).brief")])
        check('setting: Always -> Off -> When in danger -> Always, saved',seq==[['off','off'],['danger','danger'],['on','on']],seq)
        await pg.close()
        for bad in ['"x"','5','null']:
            pg=await page(1280,800,setup="()=>{localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_set','{\"brief\":"+bad+",\"vol\":0.4}')}")
            r=await pg.evaluate("()=>[__DH.SET.brief,Math.round(__DH.SET.vol*10)]")
            check(f'setting: a broken saved value ({bad}) is repaired to "Always", other settings kept',r==['on',4],r);await pg.close()
        for old,want in [('"danger"','on'),('"off"','off')]:
            pg=await page(1280,800,setup="()=>{localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_set','{\"brief\":"+old+"}')}")
            r=await pg.evaluate("()=>__DH.SET.brief")
            check(f'setting: an older saved {old} becomes {want} once (new default Always; Off is kept)',r==want,r);await pg.close()
        pg=await page(1280,800,setup="()=>{localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_set','{\"brief\":\"danger\",\"briefV\":2}')}")
        check('setting: a player who picked "When in danger" after the change keeps it',await pg.evaluate("()=>__DH.SET.brief")=='danger');await pg.close()
        # ================= readiness model =================
        pg=await page(1280,800);ev=pg.evaluate
        await ev("()=>{__DH.SET.brief='danger'}")  # these checks are written for "When in danger"
        await ev(START,['challenge'])
        n1=await ev(SETUP,dict(day=1,t=[]));n1b=await ev(SETUP,dict(day=1,t=[['bolt',2]]));n8b=await ev(SETUP,dict(day=8,t=[['bolt',2]]))
        n8t=await ev(SETUP,dict(day=8,t=[['bolt',6,2],['mortar',2]],w=4))
        check('calibration: night 1 with no turret = Danger',n1['lv']==0,n1['score'])
        check('calibration: night 1 with 2 Bolt Turrets = Ready',n1b['lv']==2,n1b['score'])
        check('calibration: night 8 with the night-1 setup = Danger',n8b['lv']==0,n8b['score'])
        check('calibration: night 8 with 6 Lv 2 Bolt Turrets, 2 Rift Mortars, Weapon Power 4 = Ready',n8t['lv']==2,n8t['score'])
        # a strong gun alone never makes a night Ready (the weapon counts at most ADV.wCap of the need per player)
        w8=await ev(SETUP,dict(day=8,t=[['bolt',1]],w=6));w80=await ev(SETUP,dict(day=8,t=[],w=6))
        check('calibration: night 8 with 1 Bolt Turret and Weapon Power 6 is not Ready (Danger)',w8['lv']==0,w8['score'])
        check('calibration: night 8 with no turret and Weapon Power 6 = Danger',w80['lv']==0,w80['score'])
        bx=await ev(SETUP,dict(day=8,t=[['bolt',2]]))
        check('a gap bigger than 6 turrets says "at least" and to upgrade',bx['recs'][0].startswith('Build at least Bolt Turret ×6') and 'not enough' in bx['recs'][0],bx['recs'][0])
        stx=await ev("()=>__DH.T('adv_r_storm')");sp=await ev("()=>__DH.advGet(true).spd")
        check('Rift Storm night (8): the advice says monsters are faster, and the threat counts their speed',any(r==stx for r in bx['recs']) and 'faster' in stx and sp>1,[stx,sp])
        r6=await ev(SETUP,dict(day=6,t=[['mortar',6,3],['frost',1]]));r6b=await ev(SETUP,dict(day=6,t=[['mortar',6,3],['frost',1],['bolt',1]]))
        check('one Frost Pylon is not enough against the flyers: not Ready, flyer advice first',r6['noAir'] and r6['lv']<2 and 'barely' in r6['recs'][0],r6)
        check('with a Bolt Turret next to it the flyer warning is gone',not r6b['noAir'] and r6b['lv']==2,r6b)
        r9=await ev(SETUP,dict(day=9,t=[['mortar',4,3],['frost',1]]))
        check('night 9 (Shades and Menders) with Mortars and one Frost Pylon: not Ready',r9['noAir'] and r9['lv']<2,r9['score'])
        rr=await ev(SETUP,dict(day=3,t=[['mortar',6,3],['bolt',2]]))
        check('a Ready night does not call the weapon weak',rr['lv']==2 and not any('weak' in r for r in rr['recs']),rr['recs'])
        q7=await ev(SETUP,dict(day=7,t=[['bolt',1]],ore={'c':999,'i':999,'x':999}));q7=[r for r in q7['recs'] if 'Burrow Queen' in r and 'Boss' in r]
        check('burrowing boss (Burrow Queen): no Mortar advice, a Flame or Tesla next to the Core instead',q7 and 'far away' not in q7[0] and any(n in q7[0] for n in ['Flame Turret','Tesla Coil']),q7)
        sc=[(await ev(SETUP,dict(day=4,t=[['bolt',k]])))['score'] for k in [0,1,2,4,7]]
        check('more turrets -> higher readiness',all(sc[i]<sc[i+1] for i in range(len(sc)-1)),sc)
        sd=[(await ev(SETUP,dict(day=d,t=[['bolt',4]])))['score'] for d in [1,2,4,6,9]]
        check('later night with the same setup -> lower readiness',all(sd[i]>sd[i+1] for i in range(len(sd)-1)),sd)
        su=[(await ev(SETUP,dict(day=4,t=[['bolt',3,l]])))['score'] for l in [1,2,3]]
        check('turret upgrades raise readiness',su[0]<su[1]<su[2],su)
        hc=[(await ev(SETUP,dict(day=4,t=[['bolt',3]],core=c)))['score'] for c in [1,.5,.2]]
        check('a damaged Core lowers readiness',hc[0]>hc[1]>hc[2],hc)
        # flyers (night 3 brings Shades) with only Mortars: at most Risky and the first advice names the flyers and an air turret
        fl=await ev(SETUP,dict(day=3,t=[['mortar',6,3]],ore={'c':0,'i':0,'x':0}))
        names=await ev("()=>({fl:__DH.EDEF.flyer&&(__DH.T('n_e_flyer')!=='n_e_flyer'?__DH.T('n_e_flyer'):__DH.EDEF.flyer.name),bolt:__DH.TDEF.bolt.name,bur:__DH.EDEF.burrower.name,mortar:__DH.TDEF.mortar.name})")
        check('flyers and no turret that hits them: not Ready, first advice is about flyers and names an air turret',fl['noAir'] and fl['lv']<2 and names['fl'] in fl['recs'][0] and any(n in fl['recs'][0] for n in ['Bolt Turret','Tesla Coil','Flame Turret','Frost Pylon']),fl)
        fb=await ev(SETUP,dict(day=3,t=[['mortar',6,3],['bolt',2]]))
        check('with a Bolt Turret the flyer warning is gone',not fb['noAir'] and not any(names['fl']+' ' in r or '('+names['fl'] in r for r in fb['recs']),fb)
        bu=await ev(SETUP,dict(day=2,t=[['bolt',1]]));b1=await ev(SETUP,dict(day=1,t=[]))
        check('Burrowers tonight (night 2): advice about closing tunnels near the Core',any(names['bur'] in r and 'tunnel' in r for r in bu['recs']),bu['recs'])
        check('no Burrowers on night 1: no tunnel advice',not any('tunnel' in r for r in b1['recs']),b1['recs'])
        bo=await ev(SETUP,dict(day=5,t=[['bolt',4]]))
        check('boss night (Titan on night 5): heavy turret advice with the Rift Mortar and its cost',any('Titan' in r and names['mortar'] in r for r in bo['recs']),bo['recs'])
        sd1=await ev(SETUP,dict(day=4,t=[['bolt',4]],one=1))
        check('all turrets on one side: advice to build on the other side',any('both sides' in r for r in sd1['recs']),sd1['recs'])
        rp=await ev(SETUP,dict(day=4,t=[['bolt',4]],core=.4))
        check('Core at 40%: repair advice with its cost',any('40%' in r and 'Repair Core' in r for r in rp['recs']),rp['recs'])
        check('at most 4 recommendations, most useful first',all(len(x['recs'])<=4 for x in [n1,n8b,fl,bu,bo,sd1,rp]) and 'Build' in n8b['recs'][0],[len(x['recs']) for x in [n1,n8b,fl,bu,bo,sd1,rp]])
        # affordability line in the briefing
        await ev(SETUP,dict(day=4,t=[],ore={'c':0,'i':0,'x':0}));await ev("()=>__DH.openBrief()");await pg.wait_for_timeout(150)
        poor=await ev("()=>[...document.querySelectorAll('#brRecs small')].map(x=>x.className+'|'+x.textContent)")
        check('cannot afford: says what to mine ("Mine 10 Copper more first.")',any(x.startswith('no|') and 'Copper' in x and 'Mine' in x for x in poor),poor)
        await ev("()=>{__DH.briefClose();Object.assign(__DH.S.ore,{c:999,i:999,x:999})}");await ev("()=>__DH.openBrief()");await pg.wait_for_timeout(150)
        rich=await ev("()=>[...document.querySelectorAll('#brRecs small')].map(x=>x.className+'|'+x.textContent)")
        check('can afford: says so',rich and all(x.startswith('ok|') for x in rich),rich)
        tip=await ev("()=>document.getElementById('brTip').textContent");check('a strategy tip is shown',len(tip)>20,tip)
        await ev("()=>__DH.briefClose()")
        await pg.close()
        # ================= the {K_night} gate =================
        pg=await page(1280,800);ev=pg.evaluate
        await ev("()=>{__DH.SET.brief='danger'}")  # these checks are written for "When in danger"
        await ev(START,['challenge']);await ev(SETUP,dict(day=3,t=[]));await pg.wait_for_timeout(400)
        chip=await ev("()=>{const c=document.getElementById('advChip');return{vis:c.offsetParent!==null,cls:c.className,txt:c.textContent}}")
        check('day panel: readiness chip shows Danger',chip['vis'] and 'lv0' in chip['cls'] and 'Danger' in chip['txt'],chip)
        await ev(SETUP,dict(day=3,t=[['bolt',8,2]]));await pg.wait_for_timeout(450)
        chip=await ev("()=>{const c=document.getElementById('advChip');return{cls:c.className,txt:c.textContent,w:document.getElementById('advBar').style.width}}")
        check('chip updates within a moment when defenses change (Ready)','lv2' in chip['cls'] and 'Ready' in chip['txt'],chip)
        await ev(SETUP,dict(day=3,t=[]));await pg.wait_for_timeout(400)
        await pg.keyboard.press('n');await pg.wait_for_timeout(250);s1=await ev(st);t0=await ev("()=>__DH.S.t")
        check('N with Danger opens the briefing and does not start the night',s1['mode']=='brief' and s1['ph']=='day' and await pg.is_visible('#brief'),s1)
        foc=await ev("()=>document.activeElement&&document.activeElement.id");pd=await ev("()=>__DH.padItems().map(x=>x.id)")
        check('briefing: Prepare first, Open Shop and Start night anyway buttons; Prepare first is the default',pd==['brPrep','brShop','brGo'] and await ev("()=>document.getElementById('brPrep').classList.contains('primary')"),pd)
        await pg.wait_for_timeout(500);check('game time is paused while the briefing is open',await ev("()=>__DH.S.t")==t0)
        lst=await ev("()=>document.querySelectorAll('#brW .wv').length");check('briefing lists tonight\'s monsters',lst>=2,lst)
        await pg.keyboard.press('n');await pg.wait_for_timeout(250);s2=await ev(st)
        check('second N starts the night',s2['mode']=='play' and s2['ph']=='night' and s2['q']>0,s2)
        await ev(START,['challenge']);await ev(SETUP,dict(day=3,t=[]))
        await pg.keyboard.press('n');await pg.wait_for_timeout(200);await pg.click('#brPrep');await pg.wait_for_timeout(200);s3=await ev(st)
        check('Prepare first closes the briefing, still day',s3['mode']=='play' and s3['ph']=='day',s3)
        await pg.keyboard.press('n');await pg.wait_for_timeout(200);await pg.keyboard.press('Escape');await pg.wait_for_timeout(200);s3=await ev(st)
        check('Escape closes the briefing, still day',s3['mode']=='play' and s3['ph']=='day',s3)
        await pg.keyboard.press('n');await pg.wait_for_timeout(200);await pg.click('#brShop');await pg.wait_for_timeout(200);s3=await ev(st)
        check('Open Shop opens the Shop',s3['mode']=='shop' and s3['ph']=='day',s3)
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(200)
        await pg.keyboard.press('n');await pg.wait_for_timeout(200);await pg.keyboard.press('b');await pg.wait_for_timeout(200);s3=await ev(st)
        check('the Shop key in the briefing opens the Shop',s3['mode']=='shop',s3)
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(200)
        await pg.click('#nightBtn');await pg.wait_for_timeout(200);s3=await ev(st)
        check('the Night button opens the briefing too',s3['mode']=='brief' and s3['ph']=='day',s3)
        await pg.click('#brGo');await pg.wait_for_timeout(200);s3=await ev(st)
        check('Start night anyway starts the night',s3['mode']=='play' and s3['ph']=='night',s3)
        # Ready: starts at once with a short message
        await ev(START,['challenge']);await ev(SETUP,dict(day=1,t=[['bolt',4]]))
        await pg.keyboard.press('n');await pg.wait_for_timeout(200);s4=await ev(st);ts=await ev("()=>document.getElementById('toast').textContent")
        check('Ready: N starts the night at once with "Defenses ready"',s4['mode']=='play' and s4['ph']=='night' and ts==await ev("()=>__DH.T('adv_ok')"),[s4,ts])
        # Always: the briefing opens on a Ready night too
        await ev("()=>{__DH.SET.brief='on'}");await ev(START,['challenge']);await ev(SETUP,dict(day=1,t=[['bolt',4]]))
        await pg.keyboard.press('n');await pg.wait_for_timeout(200);s5=await ev(st)
        check('setting Always: Ready night opens the briefing, its start button says "Start the night"',s5['mode']=='brief' and await pg.inner_text('#brGo')==await ev("()=>__DH.T('adv_go2')"),s5)
        await pg.keyboard.press('n');await pg.wait_for_timeout(200)
        # Off: the old behaviour
        await ev("()=>{__DH.SET.brief='off'}");await ev(START,['challenge']);await ev(SETUP,dict(day=3,t=[]));await pg.wait_for_timeout(300)
        chipv=await ev("()=>document.getElementById('advChip').offsetParent!==null")
        await pg.keyboard.press('n');await pg.wait_for_timeout(200);s6=await ev(st)
        check('setting Off: no chip, N starts a Danger night at once (old behaviour)',not chipv and s6['mode']=='play' and s6['ph']=='night',[chipv,s6])
        await ev("()=>{__DH.SET.brief='danger'}")
        # Peaceful: never
        await ev(START,['peace']);await pg.wait_for_timeout(300);chipv=await ev("()=>document.getElementById('advChip').offsetParent!==null")
        await ev("()=>{__DH.S.dawnT=0}");d0=await ev("()=>__DH.S.day");await pg.keyboard.press('n');await pg.wait_for_timeout(200);s7=await ev(st)
        check('Peaceful: no chip and no briefing, N sleeps to the next morning',not chipv and s7['mode']=='play' and s7['day']==d0+1 and s7['ph']=='day',[chipv,s7])
        # tutorial: never
        await ev(START,['challenge']);await ev(SETUP,dict(day=1,t=[]));await ev("()=>{__DH.S.tut=4}");await pg.wait_for_timeout(300)
        chipv=await ev("()=>document.getElementById('advChip').offsetParent!==null")
        await pg.keyboard.press('n');await pg.wait_for_timeout(200);s8=await ev(st)
        check('tutorial: no chip and no briefing, N starts the night as before',not chipv and s8['mode']=='play' and s8['ph']=='night',[chipv,s8])
        # Daily: advice only, the score is untouched
        await ev(START,['daily']);await ev(SETUP,dict(day=3,t=[]));dm0=await ev("()=>JSON.stringify(__DH.META.daily)")
        await pg.keyboard.press('n');await pg.wait_for_timeout(200);s9=await ev(st)
        await pg.keyboard.press('n');await pg.wait_for_timeout(200);s10=await ev(st)
        check('Daily: briefing shows, then starts; the daily score is untouched',s9['mode']=='brief' and s10['ph']=='night' and await ev("()=>JSON.stringify(__DH.META.daily)")==dm0,[s9,s10])
        # save: closing the page with the briefing open still saves the day
        await ev(START,['challenge']);await ev(SETUP,dict(day=3,t=[]));await pg.keyboard.press('n');await pg.wait_for_timeout(200)
        await ev("()=>{localStorage.removeItem('deephold_save_ch');window.dispatchEvent(new Event('pagehide'))}")
        check('a save made while the briefing is open is the day save',await ev("()=>{const s=JSON.parse(localStorage.getItem('deephold_save_ch')||'null');return !!s&&s.S.day===3}"))
        await ev("()=>__DH.briefClose()")
        await pg.screenshot(path=str(OUT/'adv_chip.png'))
        await pg.close()
        # ================= gamepad =================
        pg=await page(1280,800);ev=pg.evaluate
        await ev("()=>{__DH.SET.brief='danger'}")  # these checks are written for "When in danger"
        async def btn(i,on,k=0): await ev(f"()=>{{const g=__gps[{k}];g.buttons[{i}].pressed={str(on).lower()};g.buttons[{i}].value={1 if on else 0}}}")
        async def tap(i,k=0):
            await btn(i,True,k);await pg.wait_for_timeout(90);await btn(i,False,k);await pg.wait_for_timeout(120)
        await ev(MOCK,1);await ev(START,['challenge']);await ev(SETUP,dict(day=3,t=[]));await pg.wait_for_timeout(200)
        await tap(12);s=await ev(st)
        check('pad: the night button (D-pad up) opens the briefing',s['mode']=='brief',s)
        await pg.wait_for_timeout(100);f=await ev("()=>document.activeElement&&document.activeElement.id")
        check('pad: Prepare first is focused',f=='brPrep',f)
        await tap(15);await tap(15);f=await ev("()=>document.activeElement&&document.activeElement.id")
        check('pad: D-pad right reaches Start night anyway',f=='brGo',f)
        await tap(0);s=await ev(st);check('pad: A on Start night anyway starts the night',s['mode']=='play' and s['ph']=='night',s)
        await ev(START,['challenge']);await ev(SETUP,dict(day=3,t=[]));await tap(12);await pg.wait_for_timeout(100);await tap(0);s=await ev(st)
        check('pad: A on Prepare first closes it',s['mode']=='play' and s['ph']=='day',s)
        await tap(12);await tap(15);await tap(0);s=await ev(st);check('pad: Open Shop opens the Shop',s['mode']=='shop',s)
        await tap(1);await tap(12);await tap(1);s=await ev(st);check('pad: B closes the briefing',s['mode']=='play' and s['ph']=='day',s)
        await tap(12);await tap(3);s=await ev(st);check('pad: the Shop button (Y) in the briefing opens the Shop',s['mode']=='shop',s)
        await tap(1)
        await ev(START,['challenge']);await ev(SETUP,dict(day=3,t=[]));await tap(12);await pg.wait_for_timeout(100)
        kh=await ev("()=>document.getElementById('brKeys').textContent");lb=await ev("()=>__DH.KL('night')")
        check('pad: the key hint names the pad night button',lb in kh and kh==await ev("()=>__DH.T('adv_keys')"),[kh,lb])
        await tap(12);s=await ev(st);check('pad: the night button (D-pad up) again starts the night, as the hint says',s['mode']=='play' and s['ph']=='night',s)
        await ev("()=>__DH.setPad('night',0)");await ev(START,['challenge']);await ev(SETUP,dict(day=3,t=[]));await ev("()=>__DH.openBrief()");await pg.wait_for_timeout(100)
        kh=await ev("()=>document.getElementById('brKeys').textContent")
        check('pad: night on A (it presses the focused button): the hint does not promise it',kh==await ev("()=>__DH.T('adv_keys2')"),kh)
        await ev("()=>{__DH.briefClose();__DH.padReset()}");await pg.close()
        # co-op: player 2's pad opens the briefing and can start the night
        pg=await page(1280,800);ev=pg.evaluate
        await ev("()=>{__DH.SET.brief='danger'}")  # these checks are written for "When in danger"
        await ev(MOCK,2);await ev(START,['challenge',1]);await ev(SETUP,dict(day=3,t=[]));await pg.wait_for_timeout(300)
        p2=await ev("()=>!!__DH.P2");await tap(12,1);s=await ev(st)
        check('co-op: player 2 pressing the night button opens the briefing',p2 and s['mode']=='brief' and s['ph']=='day',[p2,s])
        await tap(12,1);s=await ev(st);check('co-op: player 2 pressing it again starts the night',s['mode']=='play' and s['ph']=='night',s)
        await ev(START,['challenge',1]);await ev(SETUP,dict(day=1,t=[['bolt',4]]));await pg.wait_for_timeout(200);await tap(12,1);s=await ev(st)
        check('co-op: on a Ready night player 2 opens the briefing too (never starts the night with one press)',s['mode']=='brief' and s['ph']=='day',s)
        await ev("()=>{__DH.briefClose();__DH.SET.brief='off'}");await ev(START,['challenge',1]);await ev(SETUP,dict(day=3,t=[]));await pg.wait_for_timeout(200);await tap(12,1);await tap(12,1);s=await ev(st)
        check('co-op, setting Off: player 2\'s night button does nothing (old behaviour)',s['mode']=='play' and s['ph']=='day',s)
        await ev("()=>{__DH.SET.brief='danger'}");await pg.close()
        # ================= touch =================
        ctx=await b.new_context(viewport={'width':844,'height':390},has_touch=True,is_mobile=True,device_scale_factor=2);pg=await ctx.new_page();ev=pg.evaluate
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        await pg.goto(GAME);await ev("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1')}");await pg.reload();await pg.wait_for_function("()=>!!window.__DH")
        # the first touch switches the HUD to touch layout (on a phone that happens on the first menu tap, long before night)
        await ev("()=>window.dispatchEvent(new TouchEvent('touchstart'))");await ev(START,['challenge']);await ev(SETUP,dict(day=3,t=[]));await pg.wait_for_timeout(300)
        check('touch: the HUD is in touch layout',await ev("()=>document.body.classList.contains('touch')"))
        await pg.tap('#nightBtn');await pg.wait_for_timeout(250);s=await ev(st);check('touch: tapping the Night button opens the briefing',s['mode']=='brief' and s['ph']=='day',s)
        await pg.tap('#brPrep');await pg.wait_for_timeout(250);s=await ev(st);check('touch: tapping Prepare first closes it',s['mode']=='play' and s['ph']=='day',s)
        await pg.tap('#advChip');await pg.wait_for_timeout(250);s=await ev(st);check('touch: tapping the readiness chip opens the briefing',s['mode']=='brief',s)
        await pg.tap('#brGo');await pg.wait_for_timeout(250);s=await ev(st);check('touch: tapping Start night anyway starts the night',s['mode']=='play' and s['ph']=='night',s)
        await ctx.close()
        # ================= languages and sizes =================
        langs=['en','id','es','zh','pt','ru','de','ja']
        for (w,h) in [(844,390),(1280,800)]:
            for lg in langs:
                pg=await page(w,h,setup="()=>{localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_set',JSON.stringify({lang:'%s'}))}"%lg);ev=pg.evaluate
                await ev(START,['challenge']);await ev(SETUP,dict(day=5,t=[['mortar',2]],one=1,core=.5,ore={'c':3,'i':0,'x':0}));await pg.wait_for_timeout(450)
                hud=await ev(SCAN);ph=await ev("()=>{const r=document.getElementById('advChip').getBoundingClientRect(),p=document.getElementById('phase').getBoundingClientRect();return r.width>0&&r.left>=p.left-1&&r.right<=p.right+1&&r.bottom<=innerHeight}")
                await ev("()=>__DH.nightKey()");await pg.wait_for_timeout(500)
                n,bad=await ev(SCAN);raw=await ev("()=>{const t=document.getElementById('brief').innerText;return (t.match(/\\b(?:adv|g|tg|d)_[a-z0-9_]+\\b/g)||[]).concat(t.includes('{')?['{']:[])}")
                card=await ev("()=>{const c=document.getElementById('brCard').getBoundingClientRect();return c.left>=-1&&c.right<=innerWidth+1&&c.top>=-1&&c.bottom<=innerHeight+1}")
                nrec=await ev("()=>document.querySelectorAll('#brRecs li').length")
                check(f'{lg} at {w}x{h}: chip fits the day panel, briefing fits the screen with {nrec} tips, no text cut off, no raw keys',ph and card and not hud[1] and not bad and not raw and nrec==4 and n>10,[ph,card,hud[1][:3],bad[:4],raw,nrec,n])
                if lg in ['de','ja'] or (lg=='ru' and w==844): await pg.screenshot(path=str(OUT/f'adv_{lg}_{w}.png'))
                sc=await ev("()=>{const c=document.getElementById('brCard');c.scrollTop=1e5;return c.scrollHeight<=c.clientHeight+2||c.scrollTop>0}")
                check(f'{lg} at {w}x{h}: the briefing scrolls when it is taller than the screen',sc)
                await pg.close()
        await b.close()
        for e in errs: print(e)
        if errs: fails.append('errors')
        print('FAILURES:',fails) if fails else print('NO ERRORS')
        sys.exit(1 if fails else 0)
asyncio.run(main())
