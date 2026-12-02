import os,sys,pathlib
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# Burrowers path to the Core with buildFF() (Dijkstra over the tile grid). The flow field must reach
# every open or diggable tile; with float32 distances it used to stop at ~35% of the map and could
# blow up into an endless heap ("RangeError: Invalid array length") mid-night.
CHECK="""()=>{const D=__DH,T=D.tiles,N=T.length;const t0=performance.now();D.buildFF();const ms=performance.now()-t0;
 let open=0,reached=0;for(let i=0;i<N;i++){if(T[i]===7||T[i]===9)continue;open++;if(D.FF[i]<1e9)reached++}
 return {open,reached,ratio:+(reached/open).toFixed(4),ms:+ms.toFixed(1)}}"""
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        pg=await b.new_page(viewport={'width':1280,'height':760});errs=[]
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        pg.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
        await pg.goto(GAME);await pg.wait_for_timeout(300)
        for k,mode in enumerate(['#mdChal','#mdCozy','#mdChal']):
            # leave the current game first: the game autosaves when the page closes, which would bring the cleared save back
            await pg.evaluate("()=>{__DH.setModeRaw('menu');localStorage.clear();localStorage.setItem('deephold_tut','1')}");await pg.reload();await pg.wait_for_timeout(300)
            await pg.click('#startBtn');await pg.wait_for_timeout(150);await pg.click(mode);await pg.wait_for_timeout(300)
            r=await pg.evaluate(CHECK);print('world',k,r)
            if r['ratio']<0.97: errs.append(f'flow field reaches only {r["ratio"]:.0%} of open tiles')
            # dig a long tunnel next to the Core: the field must still cover everything and route through it
            r=await pg.evaluate("""()=>{const D=__DH,T=D.tiles,W=240,c=Math.floor(D.core.x/20),r=Math.floor((D.core.y+D.core.h)/20);
              for(let y=r;y<r+40&&y<128;y++)if(T[y*W+c-3]!==7&&T[y*W+c-3]!==9){T[y*W+c-3]=0;D.markDirty(c-3,y)}return 1}""")
            r=await pg.evaluate(CHECK);print('  after tunnel',r)
            if r['ratio']<0.97: errs.append(f'after tunnel: flow field reaches only {r["ratio"]:.0%}')
        print(errs or 'NO ERRORS');await b.close()
asyncio.run(main())
