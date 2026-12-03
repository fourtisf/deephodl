"""Renders the Steam capsule art (key art + logo) from the real game into art/.
   pip install playwright && python -m playwright install chromium
   python tools/capsules.py              # all capsules
   python tools/capsules.py header hero  # only some (names: header small main vertical library hero logo)
Set CHROME=/path/to/chrome to use an installed Chrome. Takes about a minute.

How it works: one night scene is staged through the test hook window.__DH (the Core with a ring of
defenses, torches, the player, monsters closing in from both sides, and Burrowers racing through the
player's tunnel under the surface). The game is then frozen in photo mode (no HUD) and the world
canvas is grabbed at a different zoom and framing for every capsule. A small HTML page per capsule
upscales the pixels (nearest neighbour, so pixel art stays crisp), adds a soft glow and vignette and
places the logo. The logo is HTML text in the style of the game's title screen."""
import asyncio, sys, math, os, pathlib, json
from playwright.async_api import async_playwright
from media_kit import ART, chrome_path, new_game_page, start_game, grab, b64, LOGO_CSS, logo_html, tag_html

DEBUG = pathlib.Path(os.environ['CAPS_DEBUG']) if os.environ.get('CAPS_DEBUG') else None
SEED = 2300      # world with flat ground around the Core and gentle hills on both sides
STAGE_TICKS = 52  # game frames (1/30 s) the fight runs before the picture is taken

# The night scene. Returns the Core column c, the surface row s and the tunnel row ty.
STAGE_JS = r"""(ticks)=>{const D=__DH,c=Math.floor(D.core.x/20),s=top_(c),ty=s+5;
  D.S.weather='clear';
  // defenses around the Core
  put('frost',c-3,2);put('bolt',c-5,3,'a');put('mortar',c-7,2);put('bolt',c-9,2);
  put('flame',c+4,3);put('tesla',c+6,3);put('bolt',c+8,2);put('mortar',c+10,2);
  put('spike',c-12,2);put('spike',c+13,2);wall(c-14,2);wall(c+15,2);
  torch(c-2,s-1);torch(c+3,s-1);torch(c-11,top_(c-11)-1);torch(c+12,top_(c+12)-1);
  // the player's mine: a shaft at c-17 and a tunnel toward the Core, lit by torches
  carve(c-18,top_(c-18),c-17,ty+1);carve(c-18,ty,c+2,ty+1);carve(c+2,ty+1,c+3,ty+5);carve(c+2,ty+4,c+9,ty+5);
  for(const x of [c-16,c-11,c-6,c-1])torch(x,ty);torch(c+6,ty+4);
  put('spike',c+5,2,null,ty+5);put('flame',c+8,2,null,ty+5);
  goTo(D.core.x+48,(s*20)-34);calm();D.P.face=-1;
  D.startNight(false);D.S.duskT=0;D.S.spawnQ=[{type:'crawler',side:-1,gap:99}];D.S.spawnT=999;D.enemies.length=0;
  const g=x=>top_(x)*20-.5,X=x=>x*20+10;
  // monsters charging on the surface from both sides
  D.spawnAt('brute',X(c-19),g(c-19));D.spawnAt('crawler',X(c-16),g(c-16));D.spawnAt('crawler',X(c-22),g(c-22));D.spawnAt('spitter',X(c-25),g(c-25));
  D.spawnAt('brute',X(c+20),g(c+20));D.spawnAt('crawler',X(c+17),g(c+17));D.spawnAt('crawler',X(c+23),g(c+23));D.spawnAt('bomber',X(c+26),g(c+26));
  D.spawnAt('flyer',X(c-13),(s-8)*20);D.spawnAt('flyer',X(c+11),(s-9)*20);D.spawnAt('flyer',X(c+16),(s-7)*20);D.spawnAt('flyer',X(c-8),(s-10)*20);
  // Burrowers racing through the tunnel toward the Core, and one digging up into it
  bur(c-12,ty+1,1);bur(c-9,ty+1,1);bur(c-15,ty+1,1);
  {const e=D.spawnAt('burrower',X(c-4),(ty+4)*20+18);e.tx=c-4;e.ty=ty+4;e.trail=[]}
  D.buildFF();
  for(let k=0;k<ticks;k++){D.tick(1);calm()}
  return {c,s,ty,cx:D.core.x+D.core.w/2,cy:D.core.y+D.core.h/2}}"""

# name -> (file, width, height, zoom, focus offset from the Core centre in world units (x, y), layout)
#   zoom = output pixels per world unit (the game draws 2 units per art pixel; it plays at 1.5)
#   layout: logo width as a share of the image width, logo centre height as a share of the image height,
#           tagline size relative to the logo (None = no tagline)
CAPS = {
    'header':   ('header_capsule_920x430.png',     920,  430, 2,   (0, 34),   dict(logo_w=.80, logo_y=.25, tag=.25)),
    'small':    ('small_capsule_462x174.png',      462,  174, 2,   (0, 12),   dict(logo_w=.90, logo_y=.42, tag=None, dim=.42)),
    'main':     ('main_capsule_1232x706.png',     1232,  706, 2,   (0, 34),   dict(logo_w=.74, logo_y=.22, tag=.24)),
    'vertical': ('vertical_capsule_748x896.png',   748,  896, 2,   (0, 70),   dict(logo_w=.88, logo_y=.16, tag=.27)),
    'library':  ('library_capsule_600x900.png',    600,  900, 2,   (0, 70),   dict(logo_w=.90, logo_y=.15, tag=.27)),
    'hero':     ('library_hero_3840x1240.png',    3840, 1240, 3,   (40, 40),  dict(logo_w=0)),
}


def plan(w, h, z):
    """Pick the device pixel ratio and the integer upscale for a zoom: the canvas is drawn at RD=dpr and then
    scaled up by z/dpr with nearest neighbour."""
    for dpr in (1.5, 1):
        k = z / dpr
        if abs(k - round(k)) < 1e-6:
            k = int(round(k))
            vw, vh = math.ceil(w / z), math.ceil(h / z)
            return dpr, k, vw, vh
    raise ValueError(z)


def compose_html(w, h, img, vw, vh, z, core_px, lay):
    """The capsule page: game pixels (upscaled, crisp), glow on the Core, vignette, logo and tagline."""
    iw, ih = vw * z, vh * z
    ox, oy = -(iw - w) / 2, -(ih - h) / 2
    cx, cy = core_px[0] + ox, core_px[1] + oy
    logo = ''
    if lay.get('logo_w'):
        tag = f'<div id="tag" style="margin-top:.0em">{tag_html(100)}</div>' if lay.get('tag') else ''
        logo = f'<div id="lw" style="position:absolute;left:0;width:{w}px;top:0">{logo_html(100)}{tag}</div>'
    dim = lay.get('dim', 0)
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
*{{margin:0;padding:0;box-sizing:border-box}}html,body{{width:{w}px;height:{h}px;overflow:hidden;background:#060818}}
{LOGO_CSS}
.l{{position:absolute;inset:0;pointer-events:none}}
</style></head><body>
<img src="data:image/png;base64,{img}" style="position:absolute;left:{ox}px;top:{oy}px;width:{iw}px;height:{ih}px;image-rendering:pixelated">
<div class="l" style="background:radial-gradient(circle at {cx}px {cy}px,rgba(62,240,195,.20) 0,rgba(62,240,195,.07) {min(w,h)*.22}px,rgba(62,240,195,0) {min(w,h)*.42}px);mix-blend-mode:screen"></div>
<div class="l" style="background:rgba(6,8,24,{dim})"></div>
<div class="l" style="background:linear-gradient(180deg,rgba(5,7,22,.55) 0%,rgba(5,7,22,0) 38%),radial-gradient(ellipse at 50% 46%,rgba(2,3,12,0) 52%,rgba(2,3,12,.62) 100%)"></div>
{logo}
<script>(()=>{{
const lay={json.dumps(lay)};
const lw=document.getElementById('lw');
if(lw){{const W={w},H={h};const box=lw.querySelector('.logo .w');let fs=100;const lg=lw.querySelector('.logo');
 const meas=()=>box.getBoundingClientRect().width;fs=100*W*lay.logo_w/meas();lg.style.fontSize=fs+'px';
 const tg=document.getElementById('tag');if(tg){{const t=tg.querySelector('.tag');t.style.fontSize=(fs*lay.tag)+'px';tg.style.marginTop=(fs*.30)+'px';
   const tw=t.getBoundingClientRect().width;if(tw>W*.92)t.style.fontSize=(fs*lay.tag*W*.92/tw)+'px'}}
 lw.style.top=(H*lay.logo_y-lg.getBoundingClientRect().height/2)+'px'}}
}})()</script></body></html>"""


async def render_logo_png(browser, path, w, h):
    """The library logo: logo only on a transparent background, as large as fits."""
    pg = await browser.new_page(viewport={'width': w, 'height': h})
    await pg.set_content(f"""<!doctype html><html><head><meta charset="utf-8"><style>
*{{margin:0;padding:0}}html,body{{width:{w}px;height:{h}px;background:transparent;overflow:hidden}}{LOGO_CSS}
#lw{{position:absolute;left:0;width:{w}px;top:0}}</style></head><body><div id="lw">{logo_html(100)}<div id="tg">{tag_html(100)}</div></div>
<script>const W={w},H={h},lw=document.getElementById('lw'),lg=lw.querySelector('.logo'),box=lg.querySelector('.w');
const fs=100*W*.92/box.getBoundingClientRect().width;lg.style.fontSize=fs+'px';
const t=document.querySelector('.tag');t.style.fontSize=(fs*.24)+'px';document.getElementById('tg').style.marginTop=(fs*.32)+'px';
lw.style.top=(H-lw.getBoundingClientRect().height)/2+'px';</script></body></html>""")
    await pg.wait_for_timeout(100)
    await pg.screenshot(path=str(path), omit_background=True)
    await pg.close()


async def main(only):
    ART.mkdir(exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch(executable_path=chrome_path())
        pages, info = {}, None
        for dpr in (1, 1.5):  # the same scene is staged twice (seeded random), once per pixel ratio
            pg = await new_game_page(browser, 1280, 720, dpr)
            await start_game(pg, 'challenge', SEED, 6, rseed=11)
            info = await pg.evaluate(STAGE_JS, STAGE_TICKS)
            await pg.evaluate("()=>__DH.setModeRaw('photo')")
            pages[dpr] = pg
        comp = await browser.new_page()
        comp.on('pageerror', lambda e: print('  compose error:', e))
        for name, (fn, w, h, z, (fx, fy), lay) in CAPS.items():
            if only and name not in only:
                continue
            dpr, k, vw, vh = plan(w, h, z)
            cam_x = round(info['cx'] + fx - vw / 2)
            cam_y = round(info['s'] * 20 + fy - vh / 2)
            shot = await grab(pages[dpr], vw, vh, cam_x, cam_y)
            if DEBUG:
                (DEBUG / f'raw_{name}.png').write_bytes(shot)
            core_px = ((info['cx'] - cam_x) * z, (info['cy'] - cam_y) * z)
            await comp.set_viewport_size({'width': w, 'height': h})
            await comp.set_content(compose_html(w, h, b64(shot), vw, vh, z, core_px, lay))
            await comp.wait_for_timeout(100)
            await comp.screenshot(path=str(ART / fn))
            print('saved', fn)
        if not only or 'logo' in only:
            await render_logo_png(browser, ART / 'library_logo_1280x720.png', 1280, 720)
            print('saved library_logo_1280x720.png')
        await browser.close()

if __name__ == '__main__':
    asyncio.run(main(set(sys.argv[1:])))
