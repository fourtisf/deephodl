"""Shared helpers for tools/capsules.py and tools/trailer.py (Steam key art and trailer).

The game is opened as a local file so the test hook window.__DH exists. An init script
freezes the game's clock: requestAnimationFrame only runs when we call __vstep(ms), and
performance.now() returns a virtual time. Math.random is replaced with a seeded generator,
so a render gives the same picture every time. Every DOM element except the world canvas
is hidden, so pictures show the world only (no HUD, no menus).

Pictures are taken at the game's own zoom: the game draws the world at RD = DPR * GZ canvas
pixels per world unit (a tile is 20 units, an art pixel 2 units), where GZ comes from the
window size. grab() picks a window size that gives the wanted zoom and crops the canvas, so
pixel art, light and glow are all drawn natively at that size (no upscaling).
"""
import base64, json, math, os, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
GAME = (ROOT / 'game' / 'index.html').as_uri()
ART = ROOT / 'art'
TS = 20  # world units per tile


def chrome_path():
    """CHROME=/path/to/chrome wins; else the sandbox Chromium if present; else Playwright's own."""
    p = os.environ.get('CHROME')
    if p:
        return p
    for c in ('/opt/pw-browsers/chromium',):
        if os.path.exists(c):
            return c
    return None


# Virtual clock + seeded random + hidden DOM. Runs before the game script.
INIT_JS = r"""(()=>{let vt=0;const cbs=[];performance.now=()=>vt;
window.requestAnimationFrame=cb=>{cbs.push(cb);return cbs.length};window.cancelAnimationFrame=()=>{};
window.__vstep=ms=>{vt+=ms;const l=cbs.splice(0);for(const cb of l){try{cb(vt)}catch(e){console.error('frame',e&&e.stack||e)}}};
let s=1;Math.random=()=>{s|=0;s=s+0x6D2B79F5|0;let t=Math.imul(s^s>>>15,1|s);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296};
window.__seed=v=>{s=v|0};
try{localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_set',JSON.stringify(Object.assign({lang:'en',gfx:'high',shake:true,map:false},window.__SET||{})));
 localStorage.setItem('deephold_meta',JSON.stringify({shards:0}))}catch(e){}
document.addEventListener('DOMContentLoaded',()=>{const st=document.createElement('style');
 st.textContent='body>*:not(#game){visibility:hidden!important;animation:none!important;transition:none!important}';document.head.appendChild(st)});
})()"""

# Staging helpers, defined in the page after a game has started (same idea as tools/steam_screenshots.py).
HELP_JS = r"""()=>{const D=__DH,T=D.tiles,W=240,TS=20;
 window.top_=x=>{let y=0;while(!T[y*W+x])y++;return y};
 // put a defense on the ground at column tx (or in the cell row ty), at level lvl with mastery m
 window.put=(k,tx,lvl,m,ty)=>{D.S.ore.c=9999;D.S.ore.i=9999;D.S.ore.x=9999;const md=D.mode;D.openShop();D.buy('t:'+k);const yy=ty===undefined||ty===null?top_(tx)-1:ty;
   D.mouse.x=tx*TS+10-D.cam.x;D.mouse.y=yy*TS+10-D.cam.y;D.tryPlace();D.S.placing=null;D.mouse.l=false;D.setModeRaw(md==='photo'?'photo':'play');
   const t=D.turrets[D.turrets.length-1];if(t&&t.type===k&&t.tx===tx&&t.ty===yy){t.lvl=lvl||1;if(m)t.m=m;const s=D.tStat(t);t.maxHp=s.maxHp;t.hp=s.maxHp;return t}
   console.log('place failed '+k+' '+tx+','+yy);return null};
 window.carve=(x0,y0,x1,y1)=>{for(let y=Math.min(y0,y1);y<=Math.max(y0,y1);y++)for(let x=Math.min(x0,x1);x<=Math.max(x0,x1);x++){const i=y*W+x;if(T[i]!==9&&T[i]!==7){T[i]=0;D.markDirty(x,y)}}};
 window.fill=(x0,y0,x1,y1,t)=>{for(let y=Math.min(y0,y1);y<=Math.max(y0,y1);y++)for(let x=Math.min(x0,x1);x<=Math.max(x0,x1);x++){T[y*W+x]=t;D.markDirty(x,y)}};
 window.wall=(x,h)=>{const s=top_(x);for(let k=1;k<=h;k++){T[(s-k)*W+x]=8;D.markDirty(x,s-k)}};
 window.torch=(x,y)=>{D.torches.add(y*W+x);D.reveal(x,y,6)};
 window.goTo=(px,py)=>{D.P.x=px;D.P.y=py;D.P.vx=D.P.vy=0;D.P.inv=999;D.reveal(Math.floor(px/TS),Math.floor(py/TS),9)};
 window.calm=()=>{D.S.tip=null;D.core.hp=D.core.maxHp;D.P.hp=D.P.maxHp;D.P.inv=999;for(const t of D.turrets)t.hp=t.maxHp};
 window.ore=(c,i,x,b)=>{D.S.placing=null;Object.assign(D.S.ore,{c,i,x,b})};
 window.revealAll=(x0,y0,x1,y1)=>{for(let y=y0;y<=y1;y++)for(let x=x0;x<=x1;x++)if(x>=0&&x<W&&y>=0)D.explored[y*W+x]=1};
 window.bur=(tx,ty,dir)=>{const e=D.spawnAt('burrower',tx*TS+10,ty*TS+18);e.tx=tx;e.ty=ty;e.trail=[];
   for(let k=12;k>=1;k--)e.trail.push([tx*TS+10-(dir||1)*k*4,ty*TS+10]);e.dir=dir||1;return e};
}"""


# Offline audio in step with the frozen clock: the game's AudioContext is replaced by one OfflineAudioContext
# of __ALEN seconds. Its time only moves when __aadv(t) is called (rendering runs up to t and pauses there),
# so every sound the game starts during a frame lands at that frame's time. __afinish() renders the rest
# and returns the whole recording as a base64 float WAV. The game's own resume() calls are ignored.
AUDIO_JS = r"""(()=>{const SR=48000,O=window.OfflineAudioContext;let oac=null,started=false,renderP=null;
 const make=()=>{if(!oac){oac=new O(2,Math.ceil(SR*(window.__ALEN||10)),SR);oac.__res=oac.resume.bind(oac);oac.resume=()=>Promise.resolve()}return oac};
 window.AudioContext=function(){return make()};window.webkitAudioContext=window.AudioContext;
 const go=c=>{if(!started){started=true;renderP=c.startRendering()}else c.__res()};
 window.__aadv=t=>{const c=make();if(t<=c.currentTime+1e-4)return Promise.resolve();return new Promise((r,j)=>{c.suspend(t).then(r,j);go(c)})};
 window.__afinish=async()=>{const c=make();go(c);const b=await renderP,n=b.length,ch=b.numberOfChannels,L=b.getChannelData(0),R=b.getChannelData(ch>1?1:0);
  const buf=new ArrayBuffer(44+n*8),v=new DataView(buf),w=(o,s)=>{for(let i=0;i<s.length;i++)v.setUint8(o+i,s.charCodeAt(i))};
  w(0,'RIFF');v.setUint32(4,36+n*8,true);w(8,'WAVE');w(12,'fmt ');v.setUint32(16,16,true);v.setUint16(20,3,true);v.setUint16(22,2,true);
  v.setUint32(24,SR,true);v.setUint32(28,SR*8,true);v.setUint16(32,8,true);v.setUint16(34,32,true);w(36,'data');v.setUint32(40,n*8,true);
  for(let i=0;i<n;i++){v.setFloat32(44+i*8,L[i],true);v.setFloat32(48+i*8,R[i],true)}
  const u=new Uint8Array(buf);let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));return btoa(s)};
})()"""


async def new_game_page(browser, w=1280, h=720, dpr=1, settings=None, audio_len=None):
    """A fresh page of the game with the frozen clock. settings: extra deephold_set fields.
    audio_len: seconds of offline audio to record in step with the clock (see AUDIO_JS), or None for none."""
    ctx = await browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=dpr)
    if settings:
        await ctx.add_init_script('window.__SET=' + json.dumps(settings) + ';')
    if audio_len:
        await ctx.add_init_script(f'window.__ALEN={float(audio_len)};')
        await ctx.add_init_script(AUDIO_JS)
    await ctx.add_init_script(INIT_JS)
    pg = await ctx.new_page()
    pg.on('pageerror', lambda e: print('  page error:', e))
    pg.on('console', lambda m: print('  console:', m.text) if m.type in ('error', 'warning') or 'failed' in m.text else None)
    await pg.goto(GAME)
    await pg.evaluate('()=>__vstep(16)')
    pg.dpr = dpr
    return pg


async def start_game(pg, mode, seed, day, rseed=7):
    """Start a new game in mode ('cozy', 'challenge', ...) on world seed, jump to day, and define the staging helpers."""
    await pg.evaluate("""([m,s,d,r])=>{const D=__DH;__seed(r);D.setModeRaw('menu');D.META.sel.mode=m;D.start(s);D.S.day=d;D.S.nextWave=D.waveFor(d);D.setModeRaw('play')}""",
                      [mode, seed, day, rseed])
    await pg.evaluate(HELP_JS)


def viewport_for(w, h, dpr, gz):
    """The CSS window size that makes the game draw at RD = dpr*gz with a canvas of at least w x h pixels.
    The game picks its world zoom GZ from the window size (resize(): min(ih/800, iw/1200) in steps of 0.5),
    so the window may have to be larger than the picture; grab() crops the extra canvas away."""
    iw, ih = math.ceil(w / dpr - 1e-6), math.ceil(h / dpr - 1e-6)
    if gz > 1:
        iw, ih = max(iw, math.ceil((gz - .25) * 1200)), max(ih, math.ceil((gz - .25) * 800))
    got = max(1, math.floor(min(ih / 800, iw / 1200) * 2 + .5) / 2)
    if got != gz:
        raise ValueError(f'cannot draw {w}x{h} at dpr {dpr} gz {gz} (window {iw}x{ih} gives {got})')
    return iw, ih


def gz_for(zoom, dpr):
    gz = zoom / dpr
    if gz < 1 or abs(gz * 2 - round(gz * 2)) > 1e-6:
        raise ValueError(f'zoom {zoom} is not possible at pixel ratio {dpr}')
    return round(gz * 2) / 2


def dpr_for(zoom):
    """The pixel ratio to draw a zoom with: 1.5 when possible (finer light and glow), else 1."""
    try:
        gz_for(zoom, 1.5)
        return 1.5
    except ValueError:
        gz_for(zoom, 1)
        return 1


async def set_view(pg, w, h, zoom):
    """Size the window so the game draws at `zoom` canvas pixels per world unit with at least w x h canvas pixels."""
    iw, ih = viewport_for(w, h, pg.dpr, gz_for(zoom, pg.dpr))
    vp = pg.viewport_size
    if not vp or vp['width'] != iw or vp['height'] != ih:
        # The browser fires its own resize event a little later, and setting the canvas size clears the canvas:
        # wait for that event before drawing, so it cannot wipe a frame.
        await pg.evaluate("()=>{window.__rsz=new Promise(r=>addEventListener('resize',()=>setTimeout(r,0),{once:true}))}")
        await pg.set_viewport_size({'width': iw, 'height': ih})
        await pg.evaluate("""async([iw,ih])=>{await Promise.race([window.__rsz,new Promise(r=>setTimeout(r,1500))]);
          if(innerWidth!==iw||innerHeight!==ih)throw new Error('viewport '+innerWidth+'x'+innerHeight);
          window.dispatchEvent(new Event('resize'))}""", [iw, ih])


# Draw one frame and copy the top-left w x h canvas pixels into an image (data URL), in one go.
SHOT_JS = """([x,y,w,h,f,q,step])=>{const D=__DH;if(x!==null){D.setModeRaw('photo');D.cam.x=x;D.cam.y=y}__vstep(step);
  const g=document.getElementById('game');let c=g;
  if(g.width!==w||g.height!==h){c=document.createElement('canvas');c.width=w;c.height=h;c.getContext('2d').drawImage(g,0,0)}
  return c.toDataURL(f,q)}"""


async def grab(pg, w, h, zoom, cam_x, cam_y, fmt='image/png', q=.95, step=1):
    """Draw one frame (photo mode: no game update) with the camera's top-left at (cam_x, cam_y) in world units
    and return the top-left w x h canvas pixels as image bytes."""
    await set_view(pg, w, h, zoom)
    data = await pg.evaluate(SHOT_JS, [cam_x, cam_y, w, h, fmt, q, step])
    return base64.b64decode(data.split(',', 1)[1])


def b64(data):
    return base64.b64encode(data).decode()


# ---------- logo (same style as the title on the game's start screen) ----------
LOGO_CSS = r"""
.logo{font-family:'Inter Display','Inter',sans-serif;font-weight:900;white-space:nowrap;line-height:1;text-align:center}
.logo .w{position:relative;display:inline-block;letter-spacing:.14em;margin-right:-.14em}
.logo .back{position:absolute;left:0;top:0;color:#070a1f;-webkit-text-stroke:.10em #070a1f;transform:translateY(.06em);filter:drop-shadow(0 .05em .14em rgba(0,0,0,.75))}
.logo .mid{position:absolute;left:0;top:0;color:#1d1856;-webkit-text-stroke:.05em #251f6c;transform:translateY(.032em)}
.logo .front{position:relative;background:linear-gradient(100deg,#e9fffa 0%,#3ef0c3 35%,#8f7bff 75%,#c9b8ff 100%);-webkit-background-clip:text;background-clip:text;color:transparent;filter:drop-shadow(0 0 .2em rgba(62,240,195,.42))}
.tag{font-family:'Inter','Inter Display',sans-serif;font-weight:700;white-space:nowrap;text-align:center;letter-spacing:.42em;margin-right:-.42em;color:#e3e8ff;
 text-shadow:0 .1em 0 #070a1e,0 0 .5em rgba(5,7,22,.95),0 0 .14em #070a1e}
.tag b{color:#3ef0c3;font-weight:800}
"""


def logo_html(size, word='BURROWLIGHT'):
    """The logo as nested spans (dark extrusion + gradient face). size = font size in px."""
    return (f'<div class="logo" style="font-size:{size}px"><span class="w"><span class="back">{word}</span>'
            f'<span class="mid">{word}</span><span class="front">{word}</span></span></div>')


def tag_html(size, text='DIG BY DAY <b>·</b> HOLD BY NIGHT'):
    return f'<div class="tag" style="font-size:{size}px">{text}</div>'
