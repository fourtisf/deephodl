import os,sys,pathlib
CHROME=os.environ.get("CHROME") or None
OUT=pathlib.Path(__file__).resolve().parent/"out";OUT.mkdir(exist_ok=True)
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio,sys
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        pg=await b.new_page(viewport={'width':1280,'height':760});errs=[]
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)+' '+str(e.stack)[:400]))
        pg.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
        await pg.goto(GAME);await pg.wait_for_timeout(800)
        print(errs or 'NO ERRORS'); await b.close()
asyncio.run(main())
