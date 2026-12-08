"""Renders the 60-second Steam trailer from the real game into art/trailer/burrowlight_trailer_1080p.mp4.
   pip install playwright && python -m playwright install chromium      (ffmpeg must be on PATH)
   python tools/trailer.py                 # everything: shots, music, title cards, final mp4
   python tools/trailer.py --shots hook    # re-render only some shots (others reuse their frames; needs --keep before)
   python tools/trailer.py --mux           # only rebuild the music, cards and the mp4 from the kept frames
   --keep keeps the frames in the work folder (TRAILER_WORK, default <tmp>/burrowlight_trailer) for later --shots/--mux.
Set CHROME=/path/to/chrome to use an installed Chrome. A full render takes about 6-10 minutes.

How it works (see art/trailer/README.md): every shot is a fresh game page with a frozen clock (tools/media_kit.py),
staged through the test hook window.__DH. Each video frame advances the game by exactly 1/30 s, draws it and copies
the canvas, so the footage is smooth however slow the machine is. The game's sound effects are recorded in the same
step (an OfflineAudioContext replaces the game's AudioContext), so they line up with the picture. The music bed is
the game's own music sequencer (day track, then the night track from nightfall, with the boss layer during the boss
shots), recorded the same way. Title cards are HTML pages in the logo style. ffmpeg cross-fades the shots, lays the
cards on top and mixes the music with the sound effects. If the game's music changes, just run this again.
"""
import asyncio, base64, json, os, pathlib, shutil, subprocess, sys, tempfile, time
from playwright.async_api import async_playwright
from media_kit import ROOT, ART, chrome_path, new_game_page, start_game, set_view, dpr_for, LOGO_CSS, logo_html, tag_html
import capsules

FPS = 30
W, H = 1920, 1080
XF = 0.4          # cross-fade between shots (s)
PRE = 2.0         # audio pre-roll per shot: staging sounds play before it and are cut off
JPEG_Q = .95
OUT = ART / 'trailer' / 'burrowlight_trailer_1080p.mp4'
WORK = pathlib.Path(os.environ.get('TRAILER_WORK') or (pathlib.Path(tempfile.gettempdir()) / 'burrowlight_trailer'))
SEED = capsules.SEED  # world with the Core on flat ground (same as the capsules)

# ---------- staging helpers for the shots (defined in each page after HELP_JS) ----------
SHOT_HELP_JS = r"""()=>{const D=__DH;
 window.CC=()=>{const c=Math.floor(D.core.x/20);return {c,s:top_(c),L:k=>c-k,R:k=>c+1+k,X:x=>x*20+10,g:x=>top_(x)*20-.5,cx:D.core.x+D.core.w/2,cy:D.core.y+D.core.h/2}};
 window.info=()=>{const Q=CC();return {c:Q.c,s:Q.s,cx:Q.cx,cy:Q.cy}};
 // the defense ring of the key art
 window.ringBase=()=>{const {s,L,R}=CC();
   put('frost',L(3),2);put('bolt',L(5),3,'a');put('mortar',L(7),2);wall(L(9),2);put('tesla',L(11),2);
   put('flame',R(3),3);put('tesla',R(5),3);put('bolt',R(7),2);put('mortar',R(9),2);put('spike',R(11),2);wall(R(13),2);
   torch(L(2),s-1);torch(R(2),s-1);torch(L(8),s-1);torch(R(10),s-1);torch(L(12),top_(L(12))-1)};
 // night without the automatic wave: the shot spawns its own monsters (hold() keeps the queue blocked so the night never ends)
 window.hold=()=>{D.S.spawnQ=[{type:'crawler',side:-1,gap:99}];D.S.spawnT=999};
 window.nightNow=()=>{D.startNight(false);D.S.duskT=0;hold();D.enemies.length=0};
 window.mob=(k,x,y)=>{const Q=CC();return D.spawnAt(k,Q.X(x),y===undefined?Q.g(x):y)};
 // staged fights: monsters get m times their health once, so the defenses have time to show off before they fall
 window.tough=m=>{for(const e of D.enemies)if(!e.__t){e.__t=1;e.maxHp*=m;e.hp=e.maxHp}};
 window.digger=(k,x,y,nx,ny)=>{const e=D.spawnAt(k,x*20+10,y*20+18);e.tx=x+(nx||0);e.ty=y+(ny===undefined?-1:ny);e.trail=[];return e};
 window.ease=t=>t<=0?0:t>=1?1:t*t*(3-2*t);
 window.lerp=(a,b,t)=>a+(b-a)*t;
 window.__C=null;window.follow=(x,y,r)=>{if(!__C)__C={x,y};else{__C.x+=(x-__C.x)*r;__C.y+=(y-__C.y)*r}return {x:__C.x,y:__C.y}};
 window.aimAt=(x,y)=>{D.mouse.x=x-D.cam.x;D.mouse.y=y-D.cam.y;D.mouse.mt=performance.now()};
 window.pc=()=>({x:D.P.x+D.P.w/2,y:D.P.y+D.P.h/2});
 // other worlds (v1.8): open the portal and travel to world n by day; no hazards or day monsters until the shot adds its own
 window.travel=n=>{D.S.day=10;D.S.t=60;D.tick(75);if(!D.S.portal)D.portalOpen(true);D.owTravel(n);D.setModeRaw('play');D.S.caveT=1e9;D.enemies.length=0;D.eshots.length=0;D.OWH.l.length=0;D.TQ.length=0;D.S.tip=null;D.explored.fill(1)};
 window.standW=x=>{const g=D.topSolid(x);D.P.x=x*20+3;D.P.y=g*20-D.P.h-1;D.P.vx=D.P.vy=0;return g};
 window.owCalm=()=>{D.S.tip=null;D.P.hp=D.P.maxHp;D.P.inv=999;D.S.caveT=1e9};
}"""

# One video frame: advance the offline audio to this frame's time, run the shot's step (inputs, events, camera),
# advance the game 1/30 s and draw it, then copy the centre W x H canvas pixels.
#   play shots: the game runs and draws in play mode (its own camera, placement ghost) - __vstep does both.
#   photo shots: tick(1) in play mode, then draw in photo mode (no HUD on the canvas) with the step's camera
#   centre; screen shake is applied to that camera like the game does.
FRAME_JS = r"""async([k,pre,play,zoom,w,h,q])=>{await __aadv(pre+k/30);
 const D=__DH,g=document.getElementById('game');let cam=null;
 try{cam=window.__step(k,k/30,window.__I)}catch(e){console.error('step '+k+': '+(e&&e.stack||e))}
 if(play){D.setModeRaw('play');__vstep(1000/30)}
 else{D.setModeRaw('play');D.tick(1);D.setModeRaw('photo');if(window.__noflash){for(const e of D.enemies)e.flash=0;D.core.flash=0}
  if(cam){let sx=0,sy=0;if(D.S.shake>.3){sx=(Math.random()-.5)*D.S.shake*2;sy=(Math.random()-.5)*D.S.shake*2}
   D.cam.x=cam.x+sx-g.width/zoom/2;D.cam.y=cam.y+sy-g.height/zoom/2;cam.wx=D.cam.x;cam.wy=D.cam.y}
  const ks=Object.assign({},D.keys);for(const n in D.keys)D.keys[n]=false;__vstep(1000/30);Object.assign(D.keys,ks)}
 // crop around where the camera target landed: the game clamps its camera to the world edges, and a large
 // window (zoom 4 needs one) hits that clamp near the bottom of the world, so the target is not always centred
 let ox=(g.width-w)/2,oy=(g.height-h)/2;
 if(!play&&cam){ox=Math.min(Math.max(ox+(cam.wx-D.cam.x)*zoom,0),g.width-w);oy=Math.min(Math.max(oy+(cam.wy-D.cam.y)*zoom,0),g.height-h)}
 let c=g;if(g.width!==w||g.height!==h){c=window.__crop||(window.__crop=document.createElement('canvas'));c.width=w;c.height=h;
  c.getContext('2d').drawImage(g,-Math.floor(ox),-Math.floor(oy))}
 return c.toDataURL('image/jpeg',q)}"""


class Shot:
    def __init__(self, name, dur, zoom, setup, step, mode='challenge', seed=SEED, day=6, play=False, rseed=7):
        self.name, self.dur, self.zoom, self.setup, self.step = name, dur, zoom, setup, step
        self.mode, self.seed, self.day, self.play, self.rseed = mode, seed, day, play, rseed

    @property
    def frames(self):
        return round(self.dur * FPS)


SHOTS = [
    # 1. Black, then the Core lights up; the logo appears above it (card 'logo').
    Shot('intro', 4.6, 4, r"""()=>{const D=__DH,{c,s,L,R}=CC();D.S.weather='clear';revealAll(c-40,s-30,c+40,s+20);
        torch(L(3),s-1);torch(R(3),s-1);nightNow();goTo(R(30)*20,top_(R(30))*20-34);return info()}""",
         r"""(k,t,I)=>{const D=__DH;calm();if(k===27)D.core.flash=.16;
        return {x:I.cx,y:lerp(I.cy-108,I.cy-48,ease(t/4.4))}}"""),

    # 2. Day: fast digging straight down through ore (ore bursting out), then the jetpack back up the shaft.
    Shot('dig', 7.6, 3, r"""()=>{const D=__DH,{c,s,L,R}=CC();D.S.weather='clear';D.S.t=60;revealAll(c-40,s-30,c+40,s+40);
        const x=R(6),ores=[2,4,3,4,5,4,6,3,5,4,6,5,3,4,6,5,6,4,5,6,4,6,5,4,6,5,4];
        for(let i=1;i<ores.length;i++)fill(x,s+i,x,s+i,ores[i]);
        for(const [dx,dy,t] of [[-1,3,4],[1,4,4],[-1,6,5],[1,7,6],[-2,8,4],[1,9,4],[-1,10,6],[2,11,5],[1,12,6],[-1,13,4],[-2,14,6],[1,15,5],[-1,16,6],[1,17,4],[2,5,4],[-2,12,5],[-1,19,6],[1,20,5],[2,22,6],[-1,23,4],[1,24,6]])fill(x+dx,s+dy,x+dx,s+dy,t);
        torch(R(3),s-1);D.S.pick=6;D.S.mods.mine=2;D.S.mods.dbl=1;D.S.fuelMax=3;D.P.fuel=3;
        goTo(x*20+3,s*20-35);D.P.face=1;calm();return Object.assign(info(),{x})}""",
         r"""(k,t,I)=>{const D=__DH,K=D.keys,p=pc();calm();
        const dig=k>=12&&k<150;D.mouse.l=dig;if(dig)aimAt(I.x*20+10,D.P.y+D.P.h+12);else aimAt(p.x+60,p.y-10);
        // jetpack up the shaft until a few tiles above the ground, then drift right to land beside the hole
        if(k>=158&&!I.up&&D.P.y<(I.s-3)*20)I.up=k;K.w=k>=158&&!I.up;K.d=!!I.up&&k<I.up+16;
        return follow(p.x,p.y+(k<154?36:-24),k===0?1:.16)}"""),

    # 3. Building: turrets go up around the Core one after another (with the game's placement ghost), walls, a Tesla Coil.
    Shot('build', 7.4, 3, r"""()=>{const D=__DH,{c,s,L,R}=CC();D.S.weather='clear';D.S.t=60;revealAll(c-40,s-30,c+40,s+20);
        torch(L(2),s-1);torch(R(2),s-1);ore(9999,9999,9999,99);goTo(R(1)*20+3,s*20-35);D.P.face=-1;D.P.inv=0;
        D.SET.brief='off';// no guide placement spots (teal ghosts, star, dotted line): only the game's own placement ghost
        return Object.assign(info(),{plan:[['frost',L(3)],['bolt',L(5)],['mortar',L(7)],['flame',R(3)],['bolt',R(7)],['mortar',R(9)],['tesla',R(5)]],
          walls:[L(9),R(11)]})}""",
         r"""(k,t,I)=>{const D=__DH;D.P.inv=0;Object.assign(D.S.ore,{c:9999,i:9999,x:9999,b:99});const Q=CC(),cell=x=>({x:x*20+10,y:(top_(x)-1)*20+10}),sky={x:Q.cx+30,y:(Q.s-7)*20};
        // turret i is bought on frame B[i] (its ghost appears), glides from the last spot and is placed 24 frames later;
        // the next one is bought on that same frame, so the mouse never rests on a turret (that would open its tooltip)
        const B=[10,34,58,82,106,130,184],PER=24;
        for(let j=0;j<2;j++)for(let i=0;i<2;i++)if(k===160+j*8+i*4){const x=I.walls[i],y=top_(x)-1;fill(x,y,x,y,8)}
        const i=B.findIndex(b=>k>=b&&k<=b+PER);
        if(i<0){if(!D.S.placing)aimAt(sky.x,sky.y);return null}
        const kk=k-B[i];if(kk===0&&!D.S.placing){D.openShop();D.buy('t:'+I.plan[i][0]);D.setModeRaw('play')}
        const a=i===0||B[i]>B[i-1]+PER?{x:Q.cx+40,y:(Q.s-3)*20}:cell(I.plan[i-1][1]),b=cell(I.plan[i][1]),u=ease((kk-5)/14);
        aimAt(lerp(a.x,b.x,u),lerp(a.y,b.y,u));
        if(kk===PER){D.tryPlace();const tt=D.turrets[D.turrets.length-1];if(tt){tt.lvl=2;const st=D.tStat(tt);tt.maxHp=st.maxHp;tt.hp=st.maxHp}
          if(B[i+1]===k){D.openShop();D.buy('t:'+I.plan[i+1][0]);D.setModeRaw('play')}else aimAt(sky.x,sky.y)}
        return null}""", play=True),

    # 4-6. Other worlds (v1.8.1) through the Rift Portal. Crystal Wilds: low gravity, a jetpack hop past a crystal spire in shard rain, Prism Wisps.
    Shot('crystal', 3.0, 2, r"""()=>{const D=__DH;travel(0);const W=D.W,T=D.tiles;let x=D.S.portal.x+18;for(;x<W-10;x++){const t=D.topSolid(x);if(T[t*W+x]===44&&D.surf[x]-t>8)break}
        let px=x-11;while(px>x-20&&D.topSolid(px)!==D.surf[px])px--;const g=standW(px);D.P.face=1;owCalm();D.owHazForce('shards');for(let k=0;k<40;k++){D.tick(1);owCalm()}
        const w1=D.spawnAt('prismwisp',D.P.x+300,D.P.y-190,{cave:true}),w2=D.spawnAt('prismwisp',D.P.x+520,D.P.y-260,{cave:true});for(const w of [w1,w2]){w.atk=9;w.maxHp*=6;w.hp=w.maxHp}
        for(const dx of [210,240,275])D.spawnAt('shardmite',D.P.x+dx,D.P.y+D.P.h-1,{cave:true});return {g,px,x}}""",
         r"""(k,t,I)=>{const D=__DH,K=D.keys,p=pc();owCalm();D.P.fuel=3;K.w=k>=6&&k<30;K.d=k>=4&&k<70;
        const w=D.enemies.find(e=>e.type==='prismwisp');if(w){aimAt(w.x+8,w.y+8);D.mouse.l=k>=20&&k%9<4}else D.mouse.l=false;
        return follow(p.x+150,p.y-70,k===0?1:.08)}""", mode='cozy', seed=4242, day=10),

    # Glowmoss Jungle: warm rain over the Overgrown Temple and a giant tree; a Spore Beetle overhead and a Vine Lurker in the treasure room.
    Shot('jungle', 3.0, 2, r"""()=>{const D=__DH;travel(1);const c=D.chests.find(c=>c.lm);torch(c.tx-1,c.ty-1);torch(c.tx+6,c.ty-1);
        D.P.x=(c.tx-2)*20+3;D.P.y=c.ty*20-D.P.h+19;D.P.vx=D.P.vy=0;D.P.face=-1;owCalm();D.owHazForce('mist');D.SET.auto=false;
        const e=D.spawnAt('vinelurker',(c.tx-5)*20+10,(c.ty+1)*20-.5,{cave:true});e.atk=1.2;
        for(let k=0;k<40;k++){D.tick(1);owCalm()}const b=D.spawnAt('sporebeetle',D.P.x+300,D.P.y-200,{cave:true});b.atk=1.5;return {cx:(c.tx+2)*20,cy:c.ty*20}}""",
         r"""(k,t,I)=>{const D=__DH;owCalm();const e=D.enemies.find(q=>q.type==='vinelurker');if(e){aimAt(e.x+10,e.y+10);D.mouse.l=k>=40&&k%10<4}
        return {x:I.cx+lerp(-90,40,ease(t/3.0)),y:I.cy-lerp(150,110,ease(t/3.0))}}""", mode='cozy', seed=4242, day=10),

    # Ember Wastes: a volcano erupts, lava bombs set the ground burning, Magma Imps hop in and lob fireballs.
    Shot('ember', 3.0, 2, r"""()=>{const D=__DH;travel(2);const v=D.OWX[2].vol[0],x=v.x+v.hw+4,g=standW(x);D.P.face=-1;owCalm();
        D.owHazForce('erupt');for(let k=0;k<150;k++){D.tick(1);owCalm()}
        for(const dx of [-150,-200]){const e=D.spawnAt('magmaimp',D.P.x+dx,D.P.y+D.P.h-1,{cave:true});e.atk=dx<-170?.4:1.6}return {x:v.x,top:v.top,px:D.P.x,py:D.P.y}}""",
         r"""(k,t,I)=>{const D=__DH;owCalm();const e=D.enemies.find(q=>q.type==='magmaimp');if(e){aimAt(e.x+8,e.y+8);D.mouse.l=k>=24&&k%8<3}else D.mouse.l=false;
        return {x:lerp(I.px-160,I.px-60,ease(t/3.0)),y:lerp(I.py-140,I.py-110,ease(t/3.0))}}""", mode='cozy', seed=4242, day=10),

    # 7. Nightfall: the sky darkens over the finished base, then Crawlers and Brutes charge from both sides; turrets open fire.
    Shot('nightfall', 8.4, 2, r"""()=>{const D=__DH,{c,s,L,R}=CC();D.S.weather='clear';D.S.t=60;revealAll(c-60,s-30,c+60,s+20);
        ringBase();goTo(R(1)*20+3,s*20-35);D.P.face=1;calm();return info()}""",
         r"""(k,t,I)=>{const D=__DH,{L,R}=CC(),s=I.s;calm();
        if(k===15){nightNow();D.S.duskT=2.2}
        if(k>15)hold();
        if(k===34){mob('crawler',L(18));mob('crawler',L(21));mob('brute',L(23));mob('crawler',R(19));mob('crawler',R(22));mob('brute',R(24))}
        if(k===62){mob('crawler',L(22));mob('spitter',L(24));mob('crawler',R(23));mob('bomber',R(24));mob('flyer',L(20),(s-8)*20);mob('flyer',R(20),(s-9)*20)}
        if(k===100){mob('brute',L(23));mob('crawler',L(20));mob('brute',R(24));mob('crawler',R(21));mob('flyer',L(18),(s-7)*20);mob('flyer',R(18),(s-6)*20);mob('flyer',R(22),(s-10)*20)}
        if(k===150){mob('crawler',L(22));mob('crawler',L(24));mob('crawler',R(22));mob('crawler',R(24))}
        tough(3);return {x:I.cx+lerp(-16,16,t/8.4),y:s*20-65}}"""),

    # 8. The hook: Burrowers dig up into the player's tunnel and race through it toward the Core, into Spike Traps and a Flame Turret.
    Shot('hook', 9.0, 3, r"""()=>{const D=__DH,{c,s,L,R,X}=CC(),ty=s+4;D.S.weather='clear';revealAll(c-60,s-30,c+40,s+30);ringBase();
        fill(L(32),ty+2,L(1),ty+6,2);carve(L(32),ty,L(1),ty+1);
        for(const x of [L(31),L(27),L(23),L(19),L(15),L(11),L(7),L(3)])torch(x,ty);
        put('spike',L(14),3,null,ty+1);put('spike',L(10),3,null,ty+1);put('spike',L(6),3,null,ty+1);put('flame',L(2),3,null,ty+1);
        nightNow();goTo(R(1)*20+3,s*20-35);calm();for(let i=0;i<40;i++){D.tick(1);calm();hold()}
        for(const [x,y] of [[L(22),ty+3],[L(25),ty+3],[L(19),ty+4],[L(28),ty+4],[L(23),ty+5],[L(17),ty+5]])digger('burrower',x,y);
        D.buildFF();return Object.assign(info(),{ty})}""",
         r"""(k,t,I)=>{const D=__DH,{L,X}=CC();calm();hold();
        // The game's flow field ties "dig along the floor row" with "step up into the tunnel" and checks sideways
        // first, so a Burrower that has just broken through the floor would dig a parallel corridor under it.
        // Nudge it up into the tunnel once its floor tile is open (pathing only; speed, HP and damage are the game's).
        for(const e of D.enemies)if(e.type==='burrower'&&e.ty===I.ty+2&&!D.tiles[(I.ty+1)*240+e.tx]){e.ty=I.ty+1;e.digging=false}
        // follow the Burrower furthest along the tunnel, between the burst-in spot and the Flame Turret
        let lead=X(L(23));for(const e of D.enemies)if(e.type==='burrower'&&!e.inRock&&e.ty<=I.ty+1)lead=Math.max(lead,e.x+90);
        I.lead=Math.max(I.lead||0,Math.min(lead,X(L(7))));I.cx2=I.cx2===undefined?X(L(23)):I.cx2+(I.lead-I.cx2)*.08;
        return {x:I.cx2,y:lerp(I.ty*20-20,I.ty*20-80,ease((t-6.4)/2.6))}}"""),

    # 9. Auto Place (v1.8.2): the fortress the game builds from Storage turrets and Blocks holds a night attack from both sides.
    Shot('fortress', 4.6, 2, r"""()=>{const D=__DH,{c,s,L,R}=CC();D.S.weather='clear';revealAll(c-60,s-30,c+60,s+20);ore(9999,9999,9999,140);
        const M=['bolt','flame','tesla','frost','mortar','spike','mine','bolt','tesla','bolt','frost','mortar','bolt','flame'];
        D.S.bag=M.map((t,i)=>({type:t,lvl:2+(i%2),spent:Object.assign({},D.TDEF[t].base)}));D.buildFF();const r=D.autoPlace();console.log('autoPlace '+JSON.stringify(r));
        ore(212,88,31,6);goTo(D.core.x+90,D.core.y-10);calm();nightNow();
        // the fortress spans about 17 tiles each side: the walkers start just outside the outer walls, and the shot starts once both fronts are at them
        const LL=[],RR=[];for(const [k,x] of [['brute',L(19)],['crawler',L(21)],['spitter',L(24)],['crawler',L(26)]])LL.push(mob(k,x));
        for(const [k,x] of [['crawler',R(19)],['brute',R(21)],['bomber',R(24)],['crawler',R(26)]])RR.push(mob(k,x));
        mob('flyer',L(15),(s-9)*20);mob('flyer',R(15),(s-10)*20);tough(4);
        const at=()=>{const l=LL.filter(e=>e.hp>0).map(e=>e.x/20-c),q=RR.filter(e=>e.hp>0).map(e=>e.x/20-c);return l.length&&Math.max(...l)>-19.5&&q.length&&Math.min(...q)<19.5};
        for(let i=0;i<400&&!at();i++){D.tick(1);calm();hold();D.drops.length=0}for(let i=0;i<10;i++){D.tick(1);calm();hold();D.drops.length=0}return info()}""",
         r"""(k,t,I)=>{const D=__DH,{L,R}=CC(),s=I.s;calm();hold();D.drops.length=0;
        if(k===40){mob('crawler',L(21));mob('brute',L(23));mob('crawler',R(21));mob('crawler',R(23));mob('flyer',L(18),(s-8)*20)}
        if(k===85){mob('brute',L(21));mob('crawler',R(21));mob('spitter',R(23));mob('flyer',R(18),(s-9)*20)}
        tough(3);return {x:I.cx+lerp(-60,60,ease(t/4.6)),y:s*20-110}}"""),

    # 10. The end goal (v1.5): the Rift Heart at the bottom of the world, fought with the Rift Lance while it fires bolts and calls helpers.
    Shot('heart', 3.2, 3, r"""()=>{const D=__DH,cx=D.W>>1,fy=D.H-7;D.S.weapons.push('lance');D.S.wi=D.S.weapons.indexOf('lance');D.P.tool=0;D.S.drill=3;D.S.maxD=D.H-8;
        Object.assign(D.S.ore,{c:212,i:96,x:41,b:36,r:18});revealAll(cx-30,fy-20,cx+30,fy+3);for(let x=cx-11;x<=cx+11;x+=5)torch(x,fy-2);
        goTo((cx-8)*20,fy*20-35);D.P.face=1;calm();D.HRT.hp=D.HRT.maxHp*.46;D.S.hhp=Math.round(D.HRT.hp);
        for(let k=0;k<8;k++){D.P.fireCd=9;D.tick(2);calm()}
        for(const [tp,dx,dy] of [['cinder',150,-70],['frostbat',-70,-110]]){const e=D.spawnAt(tp,D.HRT.x+30+dx,D.HRT.y+30+dy);e.cave=true;e.hsum=true}
        D.P.fireCd=0;return {cx,fy}}""",
         r"""(k,t,I)=>{const D=__DH,h=D.HRT;calm();if(h&&!h.dead){aimAt(h.x+30,h.y+30+Math.sin(k*.7)*6);D.mouse.l=k>=8}else D.mouse.l=false;
        return {x:(I.cx-3.5)*20+lerp(-20,20,ease(t/3.2)),y:(I.fy-4)*20}}""",
         mode='cozy', seed=30117, day=9),

    # 11. Boss: the Rift Colossus marches on the wall while every turret fires.
    Shot('colossus', 3.8, 3, r"""()=>{const D=__DH,{c,s,L,R}=CC();D.S.weather='clear';revealAll(c-60,s-30,c+60,s+30);ringBase();nightNow();goTo(R(1)*20+3,s*20-35);calm();
        const e=mob('colossus',R(16));e.maxHp*=3;e.hp=e.maxHp;mob('crawler',R(15));mob('crawler',R(22));mob('flyer',R(14),(s-6)*20);mob('flyer',R(18),(s-8)*20);
        for(let i=0;i<10;i++){D.tick(1);calm()}return info()}""",
         r"""(k,t,I)=>{const D=__DH,{R,X}=CC();calm();hold();return {x:X(R(11))+lerp(40,0,ease(t/3.8)),y:I.s*20-45}}"""),

    # 12. End card over the key-art scene (card 'end').
    Shot('outro', 7.0, 2, r"""()=>{const D=__DH;window.__noflash=1;D.setModeRaw('play');const r=(""" + capsules.STAGE_JS + r""")([45,0]);hold();return r}""",
         r"""(k,t,I)=>{const D=__DH;calm();hold();return {x:I.cx+lerp(-150,150,t/7.0),y:I.s*20-10}}"""),
]

# Text cards: (name, shot, start in that shot (s), length (s), html body). Times are relative to the shot's start.
CARD_CSS = LOGO_CSS + r"""
*{margin:0;padding:0;box-sizing:border-box}html,body{width:1920px;height:1080px;background:transparent;overflow:hidden}
.cap{position:absolute;left:0;right:0;text-align:center;font-family:'Inter',sans-serif;font-weight:800;color:#eef3ff;white-space:nowrap;
 text-shadow:0 .07em 0 #070a1e,0 0 .45em rgba(5,7,22,.95),0 0 1.4em rgba(5,7,22,.75)}
.cap.wide{letter-spacing:.34em;margin-right:-.34em}
.t{color:#3ef0c3}.v{color:#b9a8ff}
.band{position:absolute;left:0;right:0;pointer-events:none}
.pill{display:inline-block;font-family:'Inter',sans-serif;font-weight:800;letter-spacing:.22em;margin-right:-.22em;color:#eafff9;padding:.55em 1.3em .55em 1.52em;border-radius:999px;
 background:linear-gradient(100deg,rgba(62,240,195,.22),rgba(143,123,255,.26));border:2px solid rgba(62,240,195,.75);box-shadow:0 0 28px rgba(62,240,195,.35),inset 0 0 18px rgba(62,240,195,.15);
 text-shadow:0 2px 0 #070a1e}
"""


def band(y, h, a=.55):
    return f'<div class="band" style="top:{y - h / 2}px;height:{h}px;background:radial-gradient(ellipse 46% 50% at 50% 50%,rgba(5,7,22,{a}) 0,rgba(5,7,22,0) 100%)"></div>'


CARDS = [
    ('logo', 'intro', 1.05, 3.45, band(372, 420, .5) + f'<div style="position:absolute;left:0;right:0;top:290px;text-align:center">{logo_html(118)}'
     f'<div style="margin-top:38px">{tag_html(30)}</div></div>'),
    ('dig', 'dig', .5, 3.0, band(905, 170) + '<div class="cap wide" style="top:872px;font-size:52px">DIG <span class="t">BY DAY</span></div>'),
    ('worlds', 'crystal', .35, 3.4, band(905, 170) + '<div class="cap wide" style="top:872px;font-size:52px">EXPLORE <span class="t">OTHER WORLDS</span></div>'),
    ('night', 'nightfall', 2.4, 3.2, band(905, 170) + '<div class="cap wide" style="top:872px;font-size:52px">HOLD <span class="v">BY NIGHT</span></div>'),
    ('hook', 'hook', .6, 4.2, band(172, 200, .6) + '<div class="cap" style="top:133px;font-size:64px;letter-spacing:.01em">Your tunnels are <span class="t">their roads.</span></div>'),
    ('fort', 'fortress', .4, 3.6, band(905, 170) + '<div class="cap wide" style="top:872px;font-size:52px">AUTO-BUILD <span class="v">A FORTRESS</span></div>'),
    ('end', 'outro', .35, 6.65, '<div class="band" style="top:0;height:1080px;background:radial-gradient(ellipse 70% 62% at 50% 46%,rgba(6,8,24,.62) 0,rgba(6,8,24,.9) 100%)"></div>'
     f'<div style="position:absolute;left:0;right:0;top:300px;text-align:center">{logo_html(132)}<div style="margin-top:40px">{tag_html(28)}</div>'
     '<div style="margin-top:70px"><span class="pill" style="font-size:40px">WISHLIST NOW ON STEAM</span></div>'
     '<div class="cap wide" style="position:static;margin-top:34px;font-size:22px;font-weight:700;color:#aab3e0">COMING SOON TO PC</div></div>'),
]


def timeline():
    """Start time of every shot in the finished video (shots overlap by XF for the cross-fades)."""
    t, out = 0.0, {}
    for s in SHOTS:
        out[s.name] = t
        t += s.frames / FPS - XF
    return out, t + XF


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        print(r.stderr[-3000:])
        raise SystemExit('ffmpeg failed: ' + ' '.join(cmd[:6]))
    return r


async def render_shot(browser, shot):
    d = WORK / 'frames' / shot.name
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    dpr = dpr_for(shot.zoom)
    pg = await new_game_page(browser, 1280, 720, dpr, settings={'snd': True, 'vol': 1, 'mus': 0, 'sfxv': 1}, audio_len=PRE + shot.dur + .6)
    await start_game(pg, shot.mode, shot.seed, shot.day, rseed=shot.rseed)
    await pg.evaluate(SHOT_HELP_JS)
    await set_view(pg, W, H, shot.zoom)
    info = await pg.evaluate(shot.setup)
    await pg.evaluate('(i)=>{window.__I=i;window.__step=(' + shot.step + ')}', info)
    t0 = time.time()
    for k in range(shot.frames):
        data = await pg.evaluate(FRAME_JS, [k, PRE, shot.play, shot.zoom, W, H, JPEG_Q])
        (d / f'{k:05d}.jpg').write_bytes(base64.b64decode(data.split(',', 1)[1]))
    wav = base64.b64decode(await pg.evaluate('()=>__afinish()'))
    (WORK / f'sfx_{shot.name}.wav').write_bytes(wav)
    await pg.context.close()
    print(f'  shot {shot.name}: {shot.frames} frames in {time.time() - t0:.0f} s')


async def render_music(browser, starts, total):
    """The music bed from the game's own sequencer: the day track up to nightfall, then the night track
    (with the boss layer during the boss shots). Each part is recorded from the first beat of its track."""
    t_night = starts['nightfall'] + 15 / FPS  # nightfall happens on frame 15 of that shot
    boss = (starts['colossus'] - t_night, starts['colossus'] + SHOTS[[s.name for s in SHOTS].index('colossus')].dur - t_night)
    parts = [('day', t_night + 1.0, 'day', None), ('night', total - t_night + 1.0, 'night', boss)]
    for name, length, phase, bwin in parts:
        pg = await new_game_page(browser, 320, 180, 1, settings={'snd': True, 'vol': 1, 'mus': 1, 'sfxv': 0}, audio_len=length)
        await start_game(pg, 'challenge', SEED, 6, rseed=3)
        await pg.evaluate("""(ph)=>{const D=__DH;D.S.weather='clear';if(ph==='night'){D.startNight(false);D.enemies.length=0}
            D.S.spawnQ=[{type:'crawler',side:-1,gap:99}];D.S.spawnT=999;D.setModeRaw('photo');window.dispatchEvent(new PointerEvent('pointerdown'))}""", phase)
        n = int(length * FPS)
        for k in range(n):
            t = k / FPS
            on = bool(bwin and bwin[0] <= t < bwin[1])
            await pg.evaluate("""async([k,on])=>{await __aadv(k/30);const D=__DH;
                if(on&&!D.enemies.some(e=>e.boss)){D.spawnAt('colossus',400,(top_(20)*20)-.5);D.setModeRaw('play')}
                if(!on&&D.enemies.length){D.enemies.length=0;D.setModeRaw('photo')}
                if(D.mode==='play'){D.S.spawnQ=[{type:'crawler',side:-1,gap:99}];D.S.spawnT=999;calm()}
                __vstep(1000/30)}""", [k, on])
        (WORK / f'music_{name}.wav').write_bytes(base64.b64decode(await pg.evaluate('()=>__afinish()')))
        await pg.context.close()
    return t_night


async def render_cards(browser):
    pg = await browser.new_page(viewport={'width': W, 'height': H})
    for name, _, _, _, body in CARDS:
        await pg.set_content(f'<!doctype html><html><head><meta charset="utf-8"><style>{CARD_CSS}</style></head><body>{body}</body></html>')
        await pg.wait_for_timeout(80)
        await pg.screenshot(path=str(WORK / f'card_{name}.png'), omit_background=True)
    await pg.close()


def loudness(path):
    r = run(['ffmpeg', '-hide_banner', '-nostats', '-i', str(path), '-af', 'ebur128=framelog=quiet', '-f', 'null', '-'])
    for line in r.stderr.splitlines()[::-1]:
        if line.strip().startswith('I:'):
            return float(line.split()[1])
    return -70.0


def mix_audio(starts, total, t_night):
    """Music bed + every shot's sound effects (placed at the shot's start, faded with the cross-fades),
    levelled to -16 LUFS before a limiter at -2.5 dBFS (about -17 LUFS after it), so AAC peaks stay under -1 dBTP."""
    ins, fl = [], []
    ins += ['-i', str(WORK / 'music_day.wav'), '-i', str(WORK / 'music_night.wav')]
    tn = t_night
    fl.append(f'[0:a]atrim=0:{tn + .5:.3f},afade=t=in:st=0:d=1.6,afade=t=out:st={tn - .1:.3f}:d=0.6[md]')
    fl.append(f'[1:a]afade=t=out:st={total - tn - 3.2:.3f}:d=3.0,adelay={int(tn * 1000)}:all=1[mn]')
    fl.append('[md][mn]amix=inputs=2:normalize=0:duration=longest[mus]')
    sfx = []
    for i, s in enumerate(SHOTS):
        ins += ['-i', str(WORK / f'sfx_{s.name}.wav')]
        d = s.frames / FPS
        fl.append(f'[{i + 2}:a]atrim=start={PRE}:duration={d:.3f},asetpts=PTS-STARTPTS,afade=t=in:st=0:d={XF},'
                  f'afade=t=out:st={d - XF:.3f}:d={XF},adelay={int(starts[s.name] * 1000)}:all=1[s{i}]')
        sfx.append(f'[s{i}]')
    fl.append(''.join(sfx) + f'amix=inputs={len(sfx)}:normalize=0:duration=longest[fx]')
    # measure both stems, then set the effects about 6 LU under the music
    run(['ffmpeg', '-y', '-hide_banner', *ins, '-filter_complex', ';'.join(fl),
         '-map', '[mus]', '-t', f'{total:.3f}', str(WORK / 'stem_music.wav'), '-map', '[fx]', '-t', f'{total:.3f}', str(WORK / 'stem_fx.wav')])
    lm, lf = loudness(WORK / 'stem_music.wav'), loudness(WORK / 'stem_fx.wav')
    fx_db = max(-30.0, min(6.0, (lm - 6.0) - lf))
    run(['ffmpeg', '-y', '-hide_banner', '-i', str(WORK / 'stem_music.wav'), '-i', str(WORK / 'stem_fx.wav'), '-filter_complex',
         f'[1:a]volume={fx_db:.2f}dB[f];[0:a][f]amix=inputs=2:normalize=0,atrim=0:{total:.3f}', str(WORK / 'mix_raw.wav')])
    gain = -16.0 - loudness(WORK / 'mix_raw.wav')
    run(['ffmpeg', '-y', '-hide_banner', '-i', str(WORK / 'mix_raw.wav'), '-af',
         f'volume={gain:.2f}dB,alimiter=limit=0.75:attack=2:release=60:level=disabled,afade=t=out:st={total - 1.0:.3f}:d=1.0',
         '-ar', '48000', '-c:a', 'pcm_s16le', str(WORK / 'mix.wav')])
    print(f'  audio: music {lm:.1f} LUFS, effects {lf:.1f} LUFS -> effects {fx_db:+.1f} dB, master {gain:+.1f} dB')


def assemble(starts, total):
    ins, fl = [], []
    for i, s in enumerate(SHOTS):
        ins += ['-framerate', str(FPS), '-i', str(WORK / 'frames' / s.name / '%05d.jpg')]
        fl.append(f'[{i}:v]format=yuv420p,setsar=1,settb=AVTB[v{i}]')
    cur = 'v0'
    for i in range(1, len(SHOTS)):
        fl.append(f'[{cur}][v{i}]xfade=transition=fade:duration={XF}:offset={starts[SHOTS[i].name]:.4f}[x{i}]')
        cur = f'x{i}'
    n = len(SHOTS)
    for j, (name, shot, st, ln, _) in enumerate(CARDS):
        t0 = starts[shot] + st
        ins += ['-loop', '1', '-framerate', str(FPS), '-t', f'{ln:.3f}', '-i', str(WORK / f'card_{name}.png')]
        fd = .45
        fl.append(f'[{n + j}:v]format=rgba,fade=t=in:st=0:d={fd}:alpha=1,fade=t=out:st={ln - fd:.3f}:d={fd}:alpha=1,setpts=PTS-STARTPTS+{t0:.4f}/TB[c{j}]')
        fl.append(f'[{cur}][c{j}]overlay=0:0:eof_action=pass:enable=\'between(t,{t0:.4f},{t0 + ln:.4f})\'[o{j}]')
        cur = f'o{j}'
    fl.append(f'[{cur}]fade=t=in:st=0:d=1.3,fade=t=out:st={total - .9:.3f}:d=0.9,format=yuv420p[vout]')
    a = n + len(CARDS)
    ins += ['-i', str(WORK / 'mix.wav')]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    run(['ffmpeg', '-y', '-hide_banner', *ins, '-filter_complex', ';'.join(fl), '-map', '[vout]', '-map', f'{a}:a',
         '-c:v', 'libx264', '-preset', 'slow', '-crf', '19', '-tune', 'animation', '-pix_fmt', 'yuv420p', '-r', str(FPS),
         '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-t', f'{total:.3f}', '-movflags', '+faststart', str(OUT)])
    print(f'saved {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1e6:.1f} MB, {total:.1f} s)')


async def main(args):
    only = set()
    if '--shots' in args:
        only = set(args[args.index('--shots') + 1].split(','))
    mux_only = '--mux' in args
    WORK.mkdir(parents=True, exist_ok=True)
    starts, total = timeline()
    t0 = time.time()
    async with async_playwright() as p:
        browser = await p.chromium.launch(executable_path=chrome_path(), args=['--autoplay-policy=no-user-gesture-required'])
        if not mux_only:
            for s in SHOTS:
                if only and s.name not in only:
                    if not (WORK / 'frames' / s.name / f'{s.frames - 1:05d}.jpg').exists():
                        raise SystemExit(f'no frames for shot {s.name}: render it first (or run without --shots)')
                    continue
                await render_shot(browser, s)
        print('  music...')
        t_night = await render_music(browser, starts, total)
        await render_cards(browser)
        await browser.close()
    mix_audio(starts, total, t_night)
    assemble(starts, total)
    if '--keep' not in args and not only and not mux_only:
        shutil.rmtree(WORK, ignore_errors=True)
    print(f'done in {time.time() - t0:.0f} s')

if __name__ == '__main__':
    asyncio.run(main(sys.argv[1:]))
