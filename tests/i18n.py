import os,sys,pathlib
CHROME=os.environ.get("CHROME") or None
GAME=(pathlib.Path(__file__).resolve().parent.parent/"game"/"index.html").as_uri()
import asyncio
from playwright.async_api import async_playwright
# Language checks.
#  - English is the main language: a fresh install starts in English whatever the browser locale is.
#  - Every language table has the same keys as L.en (n_* name keys are optional), the same {placeholders} (including {K_action} key names) and no empty text.
#  - With each other language selected, the main screens show no left-over English UI words and no missing keys.
KEYS="""()=>{const s=[...document.scripts].map(x=>x.textContent).join('\\n');const a=s.indexOf('const L={en:{'),b=s.indexOf('\\nlet LANG=',a);
 const L=(new Function(s.slice(a,b).replace(/^[\\s\\S]*?const L=/,'return ')))();const req=k=>k.slice(0,2)!=='n_',en=Object.keys(L.en).filter(req),ph=v=>(String(v).match(/\\{(?:[a-z]|K_[a-z0-9]+)\\}/g)||[]).sort().join(''),out={n:en.length,langs:Object.keys(L),bad:[]};
 for(const lg of Object.keys(L)){if(lg==='en')continue;const t=L[lg];
  for(const k of en){if(!(k in t))out.bad.push(lg+': missing '+k);else if(!String(t[k]).trim())out.bad.push(lg+': empty '+k);else if(ph(t[k])!==ph(L.en[k]))out.bad.push(lg+': placeholders differ in '+k)}
  for(const k of Object.keys(t))if(req(k)&&!(k in L.en))out.bad.push(lg+': extra '+k)}
 return out}"""
EMPTY="""()=>[...document.querySelectorAll('[data-i18n]')].filter(e=>!e.textContent.trim()&&!e.children.length).map(e=>e.dataset.i18n)"""
WORDS=['BUILD','OWNED','EQUIP','IN HAND','FORGE','CLOSE','COPPER','IRON','CRYSTAL','BLOCKS','WEAPON','TORCH','RECALLING','BOON','HOSTILE','Start Run','LMB','RMB',
       'UNDEFINED','SETTINGS','CONTINUE','NEW GAME','MONSTERS','TONIGHT']
RAWKEY=__import__('re').compile(r'\b(?:[a-z]{1,2}_[a-z0-9_]+)\b')   # an untranslated key such as "d_t_bolt" showing up as text
WORD_RE={w:__import__('re').compile(r'(?<![A-Za-zÀ-ÿ])'+__import__('re').escape(w)+r'(?![A-Za-zÀ-ÿ])',__import__('re').I) for w in WORDS}
def leftovers(txt):   # whole words only: Spanish "Antorcha" must not count as "torch"
    txt=__import__('re').sub(r'(?i)copper suit','',txt)   # Indonesian keeps English item names: the Copper Suit costume is a name, not the resource
    return [w for w in WORDS if WORD_RE[w].search(txt)]+RAWKEY.findall(txt)
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=CHROME)
        ctx=await b.new_context(viewport={'width':1280,'height':760},locale='id-ID')
        pg=await ctx.new_page();errs=[]
        pg.on('pageerror',lambda e: errs.append('PAGEERROR: '+str(e)))
        pg.on('console',lambda m: errs.append('CONSOLE: '+m.text) if m.type=='error' else None)
        await pg.goto(GAME);await pg.wait_for_timeout(300)
        await pg.evaluate("()=>{localStorage.clear();localStorage.setItem('deephold_tut','1')}");await pg.reload();await pg.wait_for_timeout(500)
        first=await pg.evaluate("()=>document.documentElement.lang");print('default language with an Indonesian browser:',first)
        if first!='en': errs.append('English must be the default language, got '+first)
        k=await pg.evaluate(KEYS);print('languages',k['langs'],'keys',k['n'])
        if k['bad']: errs.append('language tables: '+'; '.join(k['bad'][:12]))
        langs=await pg.evaluate("()=>[...document.querySelectorAll('#langSw [data-lang]')].map(b=>b.dataset.lang)")
        if sorted(langs)!=sorted(k['langs']): errs.append(f"language switch {langs} does not match the tables {k['langs']}")
        async def check(lg,name,sel):
            lo=leftovers(await pg.inner_text(sel))
            if lo: errs.append(f'{lg} {name}: left-over English or raw keys: {lo}')
            return 'ok' if not lo else 'BAD'
        for lg in [l for l in langs if l!='en']:
            await pg.evaluate("()=>{__DH.setModeRaw('menu');localStorage.clear();localStorage.setItem('deephold_tut','1')}");await pg.reload();await pg.wait_for_timeout(500)
            await pg.click(f'#langSw [data-lang="{lg}"]');await pg.wait_for_timeout(300)
            r=[];em=await pg.evaluate(EMPTY)
            if em: errs.append(f'{lg}: empty data-i18n elements: {em}')
            r.append(await check(lg,'menu','#menu'))
            await pg.click('#credBtn');await pg.wait_for_timeout(500);r.append(await check(lg,'credits','#cred'));await pg.keyboard.press('Escape');await pg.wait_for_timeout(300)
            await pg.click('#labBtn');await pg.wait_for_timeout(700);r.append(await check(lg,'lab','#lab'));await pg.keyboard.press('Escape');await pg.wait_for_timeout(300)
            await pg.click('#howBtn');await pg.wait_for_timeout(600);r.append(await check(lg,'how','#intro'));await pg.keyboard.press('Enter');await pg.wait_for_timeout(300)
            await pg.click('#startBtn');await pg.wait_for_timeout(500);r.append(await check(lg,'modes','#modes'))
            await pg.click('#mdCozy');await pg.wait_for_timeout(900);r.append(await check(lg,'hud','#hud'))
            await pg.evaluate("()=>{const D=__DH;D.S.ore.c=40;D.S.ore.i=4}")
            await pg.keyboard.press('b');await pg.wait_for_timeout(900);r.append(await check(lg,'shop','#shop'))
            await pg.keyboard.press('Escape');await pg.wait_for_timeout(300)
            await pg.keyboard.press('j');await pg.wait_for_timeout(700);r.append(await check(lg,'journal','#journal'));await pg.keyboard.press('Escape');await pg.wait_for_timeout(300)
            await pg.keyboard.press('Escape');await pg.wait_for_timeout(700);r.append(await check(lg,'pause','#pause'))
            await pg.click('#pSetBtn');await pg.wait_for_timeout(700);r.append(await check(lg,'settings','#settings'))
            await pg.keyboard.press('Escape');await pg.wait_for_timeout(300);await pg.keyboard.press('Escape');await pg.wait_for_timeout(300)
            await pg.evaluate("()=>{const D=__DH;D.S.day=2;D.startNight(false);D.tick(60);D.enemies.length=0;D.S.spawnQ=[];D.tick(30)}");await pg.wait_for_timeout(900)
            if await pg.evaluate("()=>__DH.mode")=='perk': r.append(await check(lg,'perk','#perk'))
            saved=await pg.evaluate("()=>JSON.parse(localStorage.getItem('deephold_set')||'{}').lang")
            if saved!=lg: errs.append(f'{lg}: language choice not saved ({saved})')
            print(lg,' '.join(r))
        print(errs or 'NO ERRORS');await b.close()
asyncio.run(main())
