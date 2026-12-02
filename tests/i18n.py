import os,sys,pathlib
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# Language checks: L.en and L.id must have the same keys, every data-i18n element must be filled,
# and with Indonesian selected the main screens must not show left-over English UI words.
KEYS="""()=>{const s=[...document.scripts].map(x=>x.textContent).join('\\n');const a=s.indexOf('const L={en:{'),b=s.indexOf('\\nlet LANG=',a);
 const L=(new Function(s.slice(a,b).replace('const L=','return ')))();const en=Object.keys(L.en),id=Object.keys(L.id);
 return {n:en.length,onlyEn:en.filter(k=>!(k in L.id)),onlyId:id.filter(k=>!(k in L.en)),empty:en.filter(k=>!String(L.en[k]).trim()||!String(L.id[k]).trim())}}"""
EMPTY="""()=>[...document.querySelectorAll('[data-i18n]')].filter(e=>!e.textContent.trim()&&!e.children.length).map(e=>e.dataset.i18n)"""
WORDS=['BUILD','OWNED','EQUIP','IN HAND','FORGE','CLOSE','COPPER','IRON','CRYSTAL','BLOCKS','WEAPON','TORCH','RECALLING','BOON','HOSTILE','Start Run','LMB','RMB']
def leftovers(txt):
    up=txt.upper();return [w for w in WORDS if w.upper() in up]
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        ctx=await b.new_context(viewport={'width':1280,'height':760},locale='id-ID')
        pg=await ctx.new_page();errs=[]
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        pg.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
        await pg.goto(GAME);await pg.wait_for_timeout(300)
        await pg.evaluate("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1')}");await pg.reload();await pg.wait_for_timeout(500)
        k=await pg.evaluate(KEYS);print('keys',k['n'])
        if k['onlyEn'] or k['onlyId']: errs.append(f"keys differ: only en {k['onlyEn']} only id {k['onlyId']}")
        if k['empty']: errs.append(f"empty strings: {k['empty']}")
        em=await pg.evaluate(EMPTY)
        if em: errs.append(f'empty data-i18n elements: {em}')
        async def check(name,sel):
            lo=leftovers(await pg.inner_text(sel));print(name,'ok' if not lo else lo)
            if lo: errs.append(f'{name}: English left in Indonesian UI: {lo}')
        await check('menu','#menu')
        await pg.click('#startBtn');await pg.wait_for_timeout(500);await check('modes','#modes')
        await pg.click('#mdCozy');await pg.wait_for_timeout(900);await check('hud','#hud')
        await pg.evaluate("()=>{const D=__DH;D.S.ore.c=40;D.S.ore.i=4}")
        await pg.keyboard.press('b');await pg.wait_for_timeout(900);await check('shop','#shop')
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(300)
        await pg.keyboard.press('Escape');await pg.wait_for_timeout(700);await check('pause','#pause')
        await pg.click('#pSetBtn');await pg.wait_for_timeout(700);await check('settings','#settings')
        print(errs or 'NO ERRORS');await b.close()
asyncio.run(main())
