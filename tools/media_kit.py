"""Shared helpers for tools/capsules.py and tools/trailer.py (Steam key art and trailer).

The game is opened as a local file so the test hook window.__DH exists. An init script
freezes the game's clock: requestAnimationFrame only runs when we call __vstep(ms), and
performance.now() returns a virtual time. Math.random is replaced with a seeded generator,
so a render gives the same picture every time. Every DOM element except the world canvas
is hidden, so pictures show the world only (no HUD, no menus).
"""
import base64, os, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
GAME = (ROOT / 'game' / 'index.html').as_uri()
ART = ROOT / 'art'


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
try{localStorage.clear();localStorage.setItem('deephold_tut','1');localStorage.setItem('deephold_set',JSON.stringify(Object.assign({lang:'en',gfx:'high',shake:true},window.__SET||{})));
 localStorage.setItem('deephold_meta',JSON.stringify({shards:0}))}catch(e){}
document.addEventListener('DOMContentLoaded',()=>{const st=document.createElement('style');
 st.textContent='body>*:not(#game){visibility:hidden!important;animation:none!important;transition:none!important}';document.head.appendChild(st)});
})()"""

# Staging helpers, defined in the page after a game has started (same idea as tools/steam_screenshots.py).
HELP_JS = r"""()=>{const D=__DH,T=D.tiles,W=240,TS=20;
 window.top_=x=>{let y=0;while(!T[y*W+x])y++;return y};
 // put a defense on the ground at column tx (or in the air cell ty), at level lvl with mastery m
 window.put=(k,tx,lvl,m,ty)=>{D.S.ore.c=9999;D.S.ore.i=9999;D.S.ore.x=9999;D.openShop();D.buy('t:'+k);const yy=ty===undefined?top_(tx)-1:ty;
   D.mouse.x=tx*TS+10-D.cam.x;D.mouse.y=yy*TS+10-D.cam.y;D.tryPlace();D.S.placing=null;D.mouse.l=false;D.setModeRaw('play');
   const t=D.turrets[D.turrets.length-1];if(t&&t.type===k&&t.tx===tx&&t.ty===yy){t.lvl=lvl||1;if(m)t.m=m;const s=D.tStat(t);t.maxHp=s.maxHp;t.hp=s.maxHp;return t}
   console.log('place failed '+k+' '+tx+','+yy);return null};
 window.carve=(x0,y0,x1,y1)=>{for(let y=Math.min(y0,y1);y<=Math.max(y0,y1);y++)for(let x=Math.min(x0,x1);x<=Math.max(x0,x1);x++){const i=y*W+x;if(T[i]!==9&&T[i]!==7){T[i]=0;D.markDirty(x,y)}}};
 window.fill=(x0,y0,x1,y1,t)=>{for(let y=Math.min(y0,y1);y<=Math.max(y0,y1);y++)for(let x=Math.min(x0,x1);x<=Math.max(x0,x1);x++){T[y*W+x]=t;D.markDirty(x,y)}};
 window.wall=(x,h)=>{const s=top_(x);for(let k=1;k<=h;k++){T[(s-k)*W+x]=8;D.markDirty(x,s-k)}};
 window.torch=(x,y)=>{D.torches.add(y*W+x);D.reveal(x,y,6)};
 window.goTo=(px,py)=>{D.P.x=px;D.P.y=py;D.P.vx=D.P.vy=0;D.P.inv=999;D.reveal(Math.floor(px/TS),Math.floor(py/TS),9)};
 window.calm=()=>{D.S.tip=null;D.core.hp=D.core.maxHp;D.P.hp=D.P.maxHp;D.P.inv=999;for(const t of D.turrets)t.hp=t.maxHp};
 window.ore=(c,i,x,b)=>{D.S.placing=null;Object.assign(D.S.ore,{c,i,x,b})};
 window.bur=(tx,ty,dir)=>{const e=D.spawnAt('burrower',tx*TS+10,ty*TS+18);e.tx=tx;e.ty=ty;e.trail=[];
   for(let k=12;k>=1;k--)e.trail.push([tx*TS+10-(dir||1)*k*4,ty*TS+10]);e.dir=dir||1;return e};
}"""


async def new_game_page(browser, w, h, dpr=1, settings=None):
    """A fresh page of the game with the frozen clock. settings: extra deephold_set fields."""
    import json
    ctx = await browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=dpr)
    if settings:
        await ctx.add_init_script('window.__SET=' + json.dumps(settings) + ';')
    await ctx.add_init_script(INIT_JS)
    pg = await ctx.new_page()
    pg.on('pageerror', lambda e: print('  page error:', e))
    pg.on('console', lambda m: print('  console:', m.text) if m.type in ('error', 'warning') or 'failed' in m.text else None)
    await pg.goto(GAME)
    await pg.evaluate('()=>__vstep(16)')
    return pg


async def start_game(pg, mode, seed, day, rseed=7):
    """Start a new game in mode ('cozy', 'challenge', ...) on world seed, jump to day, and define the staging helpers."""
    await pg.evaluate("""([m,s,d,r])=>{const D=__DH;__seed(r);D.setModeRaw('menu');D.META.sel.mode=m;D.start(s);D.S.day=d;D.S.nextWave=D.waveFor(d);D.setModeRaw('play')}""",
                      [mode, seed, day, rseed])
    await pg.evaluate(HELP_JS)


async def grab(pg, w, h, cam_x, cam_y):
    """Resize the view to w x h CSS px, point the camera at (cam_x, cam_y) (world units, top-left), draw one
    frame and return the world canvas as PNG bytes (canvas pixels: w*dpr x h*dpr)."""
    import base64 as _b
    await pg.set_viewport_size({'width': w, 'height': h})
    data = await pg.evaluate("""([w,h,x,y])=>{window.dispatchEvent(new Event('resize'));
      if(innerWidth!==w||innerHeight!==h)throw new Error('viewport '+innerWidth+'x'+innerHeight);
      const D=__DH;D.cam.x=x;D.cam.y=y;__vstep(1);return document.getElementById('game').toDataURL('image/png')}""", [w, h, cam_x, cam_y])
    return _b.b64decode(data.split(',', 1)[1])


def b64(data):
    return base64.b64encode(data).decode()


# ---------- logo (same style as the title on the game's start screen) ----------
LOGO_CSS = r"""
.logo{font-family:'Inter Display','Inter',sans-serif;font-weight:900;white-space:nowrap;line-height:1;text-align:center}
.logo .w{position:relative;display:inline-block;letter-spacing:.14em;margin-right:-.14em}
.logo .back{position:absolute;left:0;top:0;color:#070a1f;-webkit-text-stroke:.10em #070a1f;transform:translateY(.06em);filter:drop-shadow(0 .05em .14em rgba(0,0,0,.75))}
.logo .mid{position:absolute;left:0;top:0;color:#1d1856;-webkit-text-stroke:.05em #251f6c;transform:translateY(.032em)}
.logo .front{position:relative;background:linear-gradient(100deg,#e9fffa 0%,#3ef0c3 35%,#8f7bff 75%,#c9b8ff 100%);-webkit-background-clip:text;background-clip:text;color:transparent;filter:drop-shadow(0 0 .2em rgba(62,240,195,.42))}
.tag{font-family:'Inter',sans-serif;font-weight:700;white-space:nowrap;text-align:center;letter-spacing:.42em;margin-right:-.42em;color:#e3e8ff;
 text-shadow:0 .1em 0 #070a1e,0 0 .5em rgba(5,7,22,.95),0 0 .14em #070a1e}
.tag b{color:#3ef0c3;font-weight:800}
"""


def logo_html(size, word='BURROWLIGHT'):
    """The logo as nested spans (dark extrusion + gradient face). size = font size in px."""
    return (f'<div class="logo" style="font-size:{size}px"><span class="w"><span class="back">{word}</span>'
            f'<span class="mid">{word}</span><span class="front">{word}</span></span></div>')


def tag_html(size, text='DIG BY DAY <b>·</b> HOLD BY NIGHT'):
    return f'<div class="tag" style="font-size:{size}px">{text}</div>'
