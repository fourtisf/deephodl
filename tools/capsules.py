"""Renders the Steam capsule art (key art + logo) from the real game into art/.
   pip install playwright && python -m playwright install chromium
   python tools/capsules.py              # all capsules
   python tools/capsules.py header hero  # only some (names: header small main vertical library hero logo)
Set CHROME=/path/to/chrome to use an installed Chrome. CAPS_DEBUG=/some/dir also saves the raw game pictures.
Takes about half a minute. Re-run it after art changes in the game or a rename (the logo text is WORD below).

How it works: one night scene is staged through the test hook window.__DH: the Core with a ring of
defenses, torches, the player, monsters closing in from both sides and from the sky, and Burrowers racing
through the player's tunnel just under the surface while more dig up into it. The fight runs for a moment,
then the game is frozen (photo mode, so no HUD) and the world canvas is grabbed for every capsule at its own
zoom and framing. The game draws each picture natively at that zoom (see media_kit.grab), so pixel art stays
crisp. A small HTML page per capsule adds a soft glow and vignette and places the logo, which is HTML text
in the style of the game's title screen."""
import asyncio, sys, os, pathlib, json
from playwright.async_api import async_playwright
from media_kit import ART, TS, chrome_path, new_game_page, start_game, grab, dpr_for, b64, LOGO_CSS, logo_html, tag_html

DEBUG = pathlib.Path(os.environ['CAPS_DEBUG']) if os.environ.get('CAPS_DEBUG') else None
WORD = 'BURROWLIGHT'
SEED = 2300       # world with flat ground around the Core and a hill with a cottage on the left
WARM_TICKS = 45   # game frames (1/30 s) of fighting before the monsters are placed for the picture
POSE_TICKS = 13   # game frames after placing them (turrets turn and fire, Burrowers dig; 13 = no half-drawn shell ring)

# The night scene. Columns are counted from the Core: L(k) is k columns left of it, R(k) k columns right.
STAGE_JS = r"""([warm,pose])=>{const D=__DH,c=Math.floor(D.core.x/20),s=top_(c),ty=s+2;
  D.S.weather='clear';revealAll(c-60,s-30,c+60,s+24);
  const R=k=>c+1+k,L=k=>c-k,X=x=>x*20+10,g=x=>top_(x)*20-.5;
  // defenses around the Core
  put('frost',L(3),2);put('bolt',L(5),3,'a');put('mortar',L(7),2);wall(L(9),2);put('tesla',L(11),2);
  put('flame',R(3),3);put('tesla',R(5),3);put('bolt',R(7),2);put('mortar',R(9),2);put('spike',R(11),2);wall(R(13),2);
  torch(L(2),s-1);torch(R(2),s-1);torch(L(8),s-1);torch(R(10),s-1);torch(L(12),top_(L(12))-1);
  // the player's mine: a shaft at L(13) and a tunnel two rows under the surface toward the Core
  carve(L(13),top_(L(13)),L(13),ty+1);carve(L(16),ty,R(12),ty+1);
  for(const x of [L(15),L(10),L(5),R(4),R(9)])torch(x,ty);
  put('spike',L(2),2,null,ty+1);put('spike',R(1),2,null,ty+1);put('flame',R(6),2,null,ty+1);
  // deeper: a shaft at R(10) down to a lit chamber with crystal and a chest (seen in the tall framings)
  const k0=s+6,k1=s+7;carve(R(10),ty+2,R(10),k1);carve(L(6),k0,R(10),k1);
  for(const [x,y,t] of [[L(4),k0-1,6],[L(3),k0-1,6],[L(3),k0-2,6],[R(2),k1+1,6],[R(3),k1+1,6],[R(8),k0-1,6],[L(7),k1,6],[L(7),k0,5],[R(5),k0-1,5],[R(6),k0-1,5],[L(1),k1+1,5]])fill(x,y,x,y,t);
  for(const x of [L(5),R(1),R(7)])torch(x,k0);
  D.chests.push({tx:L(2),ty:k1,open:false,tier:2,mark:true});
  goTo(D.core.x+52,(s*20)-34);calm();D.P.face=1;
  D.startNight(false);D.S.duskT=0;D.S.spawnQ=[{type:'crawler',side:-1,gap:99}];D.S.spawnT=999;D.enemies.length=0;
  // warm-up: a first group, so turrets are mid-fight (shells in the air, arcs, flames) when the picture is taken
  for(const [k,x] of [['brute',L(16)],['crawler',L(13)],['crawler',L(19)],['spitter',L(21)],['brute',R(16)],['crawler',R(14)],['crawler',R(19)],['bomber',R(21)]])D.spawnAt(k,X(x),g(x));
  for(const [x,y] of [[L(10),7],[R(9),8],[R(14),6],[L(5),9]])D.spawnAt('flyer',X(x),(s-y)*20);
  D.buildFF();for(let k=0;k<warm;k++){D.tick(1);calm()}
  // the picture: monsters placed where every framing shows some of them
  D.enemies.length=0;
  for(const [k,x] of [['brute',L(10)],['crawler',L(12)],['crawler',L(15)],['spitter',L(18)],['crawler',L(22)],
                      ['brute',R(14)],['crawler',R(12)],['crawler',R(17)],['bomber',R(19)],['brute',R(23)]])D.spawnAt(k,X(x),g(x));
  // (flyers: low ones under every logo and tagline, two beside the header's tagline, high ones only the hero shows)
  for(const [x,y] of [[L(7),3.4],[R(6),3],[L(13),3.6],[R(12),2.6],[R(17),3.5],[L(19),3],[L(11),4.2],[R(11),3.1],[L(24),6.5],[R(23),8],[L(21),9]])D.spawnAt('flyer',X(x),(s-y)*20);
  // Burrowers racing through the tunnel toward the Core, digging up into it from below, and breaking into the chamber
  bur(L(9),ty+1,1);bur(L(5),ty+1,1);bur(L(14),ty+1,1);
  for(const [x,y,nx,ny] of [[L(1),ty+2,0,-1],[R(8),ty+3,0,-1],[L(11),ty+4,0,-1],[L(8),k1,1,0],[R(4),k1+2,0,-1],[L(3),k1+3,0,-1]]){
    const e=D.spawnAt('burrower',X(x),y*20+18);e.tx=x+nx;e.ty=y+ny;e.trail=[]}
  // the picture is staged: posed monsters get extra health so none of them is gone before it is taken
  for(const e of D.enemies){e.maxHp*=8;e.hp=e.maxHp}
  D.buildFF();for(let k=0;k<pose;k++){D.tick(1);calm()}
  for(const e of D.enemies)e.flash=0;D.core.flash=0;  // no white hit flashes in the picture
  return {c,s,ty,cx:D.core.x+D.core.w/2,cy:D.core.y+D.core.h/2}}"""

# name -> (file, width, height, zoom, layout)
#   zoom: canvas pixels per world unit (a tile is 20 units; the game plays at 1.5 on a 1080p screen)
#   fx: horizontal offset of the picture centre from the Core in tiles (+ = right)
#   surf: height of the ground line at the Core as a share of the picture height
#   logo_w: logo width as a share of the picture width (0 = no logo); logo_y: logo centre height as a share
#   tag: tagline size relative to the logo size (None = no tagline); dim: extra darkening behind the logo
CAPS = {
    'header':   ('header_capsule_920x430.png',    920,  430, 1.5, dict(fx=0, surf=.68, logo_w=.80, logo_y=.21, tag=.25)),
    'small':    ('small_capsule_462x174.png',     462,  174, 1,   dict(fx=0, surf=.95, logo_w=.90, logo_y=.34, tag=None, dim=.25)),
    'main':     ('main_capsule_1232x706.png',    1232,  706, 2,   dict(fx=0, surf=.66, logo_w=.74, logo_y=.19, tag=.24)),
    'vertical': ('vertical_capsule_748x896.png',  748,  896, 2,   dict(fx=0, surf=.58, logo_w=.88, logo_y=.14, tag=.26)),
    'library':  ('library_capsule_600x900.png',   600,  900, 2,   dict(fx=0, surf=.58, logo_w=.90, logo_y=.14, tag=.26)),
    'hero':     ('library_hero_3840x1240.png',   3840, 1240, 4,   dict(fx=0, surf=.45, logo_w=0)),
}


def compose_html(w, h, img, core_px, lay):
    """The capsule page: game pixels at 1:1, glow on the Core, vignette, logo and tagline."""
    cx, cy = core_px
    logo = ''
    if lay.get('logo_w'):
        tag = f'<div id="tag">{tag_html(100)}</div>' if lay.get('tag') else ''
        logo = f'<div id="lw" style="position:absolute;left:0;width:{w}px;top:0">{logo_html(100, WORD)}{tag}</div>'
    dim = lay.get('dim', 0)
    top = .5 if lay.get('logo_w') else .25
    m = min(w, h)
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
*{{margin:0;padding:0;box-sizing:border-box}}html,body{{width:{w}px;height:{h}px;overflow:hidden;background:#060818}}
{LOGO_CSS}
.l{{position:absolute;inset:0;pointer-events:none}}
</style></head><body>
<img src="data:image/png;base64,{img}" style="position:absolute;left:0;top:0;width:{w}px;height:{h}px;image-rendering:pixelated;filter:saturate(1.1) contrast(1.04)">
<div class="l" style="background:radial-gradient(circle at {cx}px {cy}px,rgba(62,240,195,.16) 0,rgba(62,240,195,.06) {m*.25}px,rgba(62,240,195,0) {m*.5}px);mix-blend-mode:screen"></div>
<div class="l" style="background:radial-gradient(ellipse 60% 40% at 50% {lay.get('logo_y', .2)*100}%,rgba(6,8,24,{dim}) 0,rgba(6,8,24,0) 100%)"></div>
<div class="l" style="background:linear-gradient(180deg,rgba(5,7,22,{top}) 0%,rgba(5,7,22,0) 40%),radial-gradient(ellipse at 50% 50%,rgba(2,3,12,0) 55%,rgba(2,3,12,.55) 100%)"></div>
{logo}
<script>(()=>{{
const lay={json.dumps(lay)};
const lw=document.getElementById('lw');
if(lw){{const W={w},H={h},lg=lw.querySelector('.logo'),box=lg.querySelector('.w');
 const fs=100*W*lay.logo_w/box.getBoundingClientRect().width;lg.style.fontSize=fs+'px';
 const tg=document.getElementById('tag');if(tg){{const t=tg.querySelector('.tag');t.style.fontSize=(fs*lay.tag)+'px';tg.style.marginTop=(fs*.30)+'px';
   const tw=t.getBoundingClientRect().width;if(tw>W*.9)t.style.fontSize=(fs*lay.tag*W*.9/tw)+'px'}}
 lw.style.top=(H*lay.logo_y-lg.getBoundingClientRect().height/2)+'px'}}
}})()</script></body></html>"""


async def render_logo_png(browser, path, w, h):
    """The library logo: the word only on a transparent background, as wide as fits (room left for the glow)."""
    pg = await browser.new_page(viewport={'width': w, 'height': h})
    await pg.set_content(f"""<!doctype html><html><head><meta charset="utf-8"><style>
*{{margin:0;padding:0}}html,body{{width:{w}px;height:{h}px;background:transparent;overflow:hidden}}{LOGO_CSS}
#lw{{position:absolute;left:0;width:{w}px;top:0}}</style></head><body><div id="lw">{logo_html(100, WORD)}</div>
<script>const W={w},H={h},lw=document.getElementById('lw'),lg=lw.querySelector('.logo'),box=lg.querySelector('.w');
const fs=100*W*.92/box.getBoundingClientRect().width;lg.style.fontSize=fs+'px';
lw.style.top=(H-lg.getBoundingClientRect().height)/2+'px';</script></body></html>""")
    await pg.wait_for_timeout(100)
    await pg.screenshot(path=str(path), omit_background=True)
    await pg.close()


async def main(only):
    ART.mkdir(exist_ok=True)
    todo = {k: v for k, v in CAPS.items() if not only or k in only}
    async with async_playwright() as p:
        browser = await p.chromium.launch(executable_path=chrome_path())
        pages, info = {}, None
        # The same scene is staged once per pixel ratio the zooms need (seeded random: identical scenes).
        for dpr in sorted({dpr_for(z) for (_, _, _, z, _) in todo.values()}):
            pg = await new_game_page(browser, 1280, 720, dpr)
            await start_game(pg, 'challenge', SEED, 6, rseed=11)
            info = await pg.evaluate(STAGE_JS, [WARM_TICKS, POSE_TICKS])
            pages[dpr] = pg
        comp = await browser.new_page()
        comp.on('pageerror', lambda e: print('  compose error:', e))
        for name, (fn, w, h, z, lay) in todo.items():
            dpr = dpr_for(z)
            vw, vh = w / z, h / z
            cam_x = round(info['cx'] + lay.get('fx', 0) * TS - vw / 2)
            cam_y = round(info['s'] * TS - lay['surf'] * vh)
            shot = await grab(pages[dpr], w, h, z, cam_x, cam_y)
            if DEBUG:
                (DEBUG / f'raw_{name}.png').write_bytes(shot)
            core_px = ((info['cx'] - cam_x) * z, (info['cy'] - cam_y) * z)
            await comp.set_viewport_size({'width': w, 'height': h})
            await comp.set_content(compose_html(w, h, b64(shot), core_px, lay))
            await comp.wait_for_timeout(100)
            await comp.screenshot(path=str(ART / fn))
            print('saved', fn)
        if not only or 'logo' in only:
            await render_logo_png(browser, ART / 'library_logo_1280x720.png', 1280, 720)
            print('saved library_logo_1280x720.png')
        await browser.close()

if __name__ == '__main__':
    asyncio.run(main(set(sys.argv[1:])))
