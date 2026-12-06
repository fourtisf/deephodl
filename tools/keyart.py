"""Renders a composed key-art poster for Burrowlight and the Steam capsule set built from it, into art/keyart/.
   pip install playwright && python -m playwright install chromium
   python tools/keyart.py              # everything
   python tools/keyart.py header small # only some (names: keyart header small main vertical library hero logo)
Set CHROME=/path/to/chrome to use an installed Chrome. Takes about 20 seconds.

Unlike tools/capsules.py (a staged screenshot of the running game), this is a deliberate poster:
one hand-placed cross-section scene drawn in art pixels with the game's own sprites (tiles, Core,
hero, Burrowers, village houses, turrets, torches), then lit in a pixel-art way (light flows through
tunnels and bleeds a little into rock, stepped with an ordered dither), rim-lit by the Core and the moon,
fogged with depth, and scaled up with nearest-neighbour so every art pixel stays a crisp square.
A soft bloom on the light sources and a vignette are added at the output size.

  sky band     night sky, moon, rift aurora, two mountain layers, the village and the defenses on the surface
  tunnel       the hero with a torch and a raised pickaxe in the tunnel they dug
  burrowers    bursting up through the tunnel floor, racing along the tunnel, breaking into the Core chamber
  core         the glowing Core on its pedestal in a chamber: the light source and focal point

The game's sprites live inside the game's closure, so the page is loaded from a temporary copy of
game/index.html with one line added (window.__KA = name lookup). game/index.html itself is never changed.
Output never overwrites art/*.png (the capsules from tools/capsules.py); ALFA picks which set to upload.
"""
import asyncio, base64, json, os, sys, tempfile, pathlib
from playwright.async_api import async_playwright
from media_kit import ROOT, ART, INIT_JS, chrome_path, LOGO_CSS, logo_html, tag_html

OUT = ART / 'keyart'
WORD = 'BURROWLIGHT'
SEED = 7

# The poster world is WxH art pixels (a tile is 10 art pixels, like the game's own art). Each output is a crop
# of it (x, y, w, h in art pixels) scaled up by a whole number with nearest-neighbour, then centre-cropped.
# name -> (file, out w, out h, scale, crop centre x, crop top y, layout)
#   logo_w: logo width as a share of the picture (0 = none); logo_y: logo centre height as a share
#   tag: tagline size relative to the logo (None = none). Steam capsules allow only artwork and the game name, so only
#        keyart_logo (not a capsule) carries the tagline. dim: darkening behind the logo
# Crops keep the Core with its pedestal and the moon at least 5% inside every edge (docs/ARTIST_BRIEF.md safe area).
CAPS = {
    'keyart':      ('keyart_3840x2160.png',             3840, 2160, 16, 245, 70, dict(logo_w=0)),
    'keyart_logo': ('keyart_logo_3840x2160.png',        3840, 2160, 16, 245, 70, dict(logo_w=.60, logo_y=.15, tag=.20, dim=.30)),
    'header':      ('header_capsule_920x430.png',        920,  430,  2, 250, 24, dict(logo_w=.84, logo_y=.21, tag=None, dim=.35)),
    'small':       ('small_capsule_462x174.png',         462,  174,  2, 240, 64, dict(logo_w=.94, logo_y=.47, tag=None, dim=.55)),
    'main':        ('main_capsule_1232x706.png',        1232,  706,  4, 245, 54, dict(logo_w=.66, logo_y=.15, tag=None, dim=.30)),
    'vertical':    ('vertical_capsule_748x896.png',      748,  896,  4, 240,  0, dict(logo_w=.90, logo_y=.15, tag=None, dim=.35)),
    'library':     ('library_capsule_600x900.png',       600,  900,  3, 264,  0, dict(logo_w=.92, logo_y=.14, tag=None, dim=.35)),
    'hero':        ('library_hero_3840x1240.png',       3840, 1240,  8, 240, 48, dict(logo_w=0)),
}

# The scene, drawn once into art-pixel canvases kept on window.__KART. Returns light positions for the bloom.
SCENE_JS = r"""(seed)=>{const K=window.__KA,TEX=K('TEX'),BACKT=K('BACKT'),GRASST=K('GRASST'),TSPR=K('TSPR'),ESPR=K('ESPR'),CHS=K('CHARSETS'),HOUSE=K('HOUSE');
const W=480,H=300,TS=10,TW=48,TH=30,SURF=11,GY=SURF*TS;
const AIR=0,GRASS=1,DIRT=2,STONE=3,COPPER=4,IRON=5,CRYSTAL=6,BEDROCK=7,BRICK=8,FOUND=9;
let rs=seed>>>0;const rnd=()=>{rs=(rs*1664525+1013904223)>>>0;return rs/4294967296};
const hsh=(x,y)=>{let h=Math.imul(x|0,374761393)+Math.imul(y|0,668265263)+seed*977|0;h=Math.imul(h^(h>>>13),1274126177);return((h^(h>>>16))>>>0)/4294967296};
const vn=(x,y)=>{const xi=Math.floor(x),yi=Math.floor(y),fx=x-xi,fy=y-yi,s=t=>t*t*(3-2*t),a=hsh(xi,yi),b=hsh(xi+1,yi),c=hsh(xi,yi+1),d=hsh(xi+1,yi+1);return a+(b-a)*s(fx)+(c-a)*s(fy)+(a-b-c+d)*s(fx)*s(fy)};
const cv=(w,h)=>{const c=document.createElement('canvas');c.width=w;c.height=h;const g=c.getContext('2d');g.imageSmoothingEnabled=false;return[c,g]};
const px=(g,col,x,y,w,h)=>{g.fillStyle=col;g.fillRect(x,y,w||1,h||1)};
const BAY=[0,8,2,10,12,4,14,6,3,11,1,9,15,7,13,5].map(v=>(v+.5)/16),bay=(x,y)=>BAY[(y&3)*4+(x&3)];
const rot=(c,q)=>{const[o,g]=cv(q%2?c.height:c.width,q%2?c.width:c.height);g.translate(o.width/2,o.height/2);g.rotate(q*Math.PI/2);g.drawImage(c,-c.width/2,-c.height/2);return o};
const flip=c=>{const[o,g]=cv(c.width,c.height);g.translate(c.width,0);g.scale(-1,1);g.drawImage(c,0,0);return o};

// ---------- tile map ----------
const T=new Uint8Array(TW*TH),CAR=new Uint8Array(TW*TH);  // CAR: 1 dug by the player, 2 Burrower hole
const ti=(x,y)=>y*TW+x,inT=(x,y)=>x>=0&&y>=0&&x<TW&&y<TH;
for(let y=0;y<TH;y++)for(let x=0;x<TW;x++){let t=AIR;if(y===SURF)t=GRASS;else if(y>SURF){const d=y-SURF+vn(x*.35,7)*2.2;t=d<4.2?DIRT:STONE;if(y>=TH-2+(hsh(x,3)>.5?0:1))t=BEDROCK}T[ti(x,y)]=t}
const vein=(cx,cy,n,t)=>{let x=cx,y=cy;for(let k=0;k<n;k++){if(inT(x,y)&&T[ti(x,y)]>=DIRT&&T[ti(x,y)]<=STONE)T[ti(x,y)]=t;x+=hsh(k,cx)<.5?1:-1;if(hsh(cy,k)<.45)y+=hsh(k,cy+5)<.5?1:-1}};
vein(6,14,4,COPPER);vein(19,18,4,COPPER);vein(40,14,4,COPPER);vein(45,17,3,COPPER);vein(3,19,3,IRON);vein(14,22,4,IRON);vein(37,19,4,IRON);vein(28,24,3,IRON);
vein(8,25,4,CRYSTAL);vein(22,25,3,CRYSTAL);vein(35,24,4,CRYSTAL);vein(43,23,3,CRYSTAL);vein(17,17,2,CRYSTAL);
const dig=(x0,y0,x1,y1,v)=>{for(let y=y0;y<=y1;y++)for(let x=x0;x<=x1;x++)if(inT(x,y)){T[ti(x,y)]=AIR;CAR[ti(x,y)]=v||1}};
// the player's mine: a shaft from the surface, a tunnel toward the Core, the Core chamber
dig(11,SURF,12,15);dig(11,13,26,15);dig(27,13,32,13);dig(26,14,34,17);dig(26,18,33,18);dig(27,19,32,19);dig(35,15,35,16);dig(25,14,25,14);
for(let x=28;x<=31;x++)T[ti(x,20)]=FOUND;
// Burrower holes: winding one-tile tunnels coming up from the deep
const trail=(pts)=>{const out=[];for(let i=0;i<pts.length-1;i++){let[x,y]=pts[i];const[x1,y1]=pts[i+1];while(x!==x1||y!==y1){out.push([x,y]);if(x!==x1&&(y===y1||hsh(x,y)<.5))x+=Math.sign(x1-x);else y+=Math.sign(y1-y)}}out.push(pts[pts.length-1]);
  for(const[x,y]of out)if(inT(x,y)&&!CAR[ti(x,y)]){T[ti(x,y)]=AIR;CAR[ti(x,y)]=2}return out};
const tr1=trail([[19,29],[18,25],[21,22],[21,16]]);           // erupts through the tunnel floor in front of the hero
const tr3=trail([[46,29],[42,26],[38,22],[34,18]]);           // breaks into the Core chamber from the right
const tr4=trail([[2,29],[4,25],[8,22],[10,19],[10,18]]);       // deep, climbing toward the shaft
const tr5=trail([[30,29],[33,26],[31,23],[30,21]]);            // under the chamber floor
const tr6=trail([[47,26],[45,22],[44,20]]);
const solid=(x,y)=>inT(x,y)&&T[ti(x,y)]!==AIR;

// ---------- sky ----------
const[SKY,sg]=cv(W,H);
const SKYC=[[0,[6,7,26]],[.35,[16,13,52]],[.7,[38,27,98]],[.92,[70,44,140]],[1,[96,62,170]]];
const skyAt=t=>{for(let i=1;i<SKYC.length;i++)if(t<=SKYC[i][0]){const[a,ca]=SKYC[i-1],[b,cb]=SKYC[i],f=(t-a)/(b-a);return ca.map((v,k)=>v+(cb[k]-v)*f)}return SKYC[SKYC.length-1][1]};
{const id=sg.createImageData(W,GY+20),d=id.data;for(let y=0;y<GY+20;y++)for(let x=0;x<W;x++){const t=Math.min(1,y/(GY+6)),q=(t*14+bay(x,y)*1.0)|0,c=skyAt(q/14),i=(y*W+x)*4;d[i]=c[0];d[i+1]=c[1];d[i+2]=c[2];d[i+3]=255}sg.putImageData(id,0,0)}
// rift aurora: two wavy bands, stepped
for(const[a0,amp,yc,col,al]of[[0,9,30,'62,240,195',.20],[2.1,7,44,'143,123,255',.26]])for(let x=0;x<W;x++){const yy=yc+Math.sin(x*.021+a0)*amp+Math.sin(x*.057+a0*2)*3,h=6+4*Math.sin(x*.03+a0);
  for(let k=-h;k<h;k++){const f=(1-Math.abs(k)/h)*al*(.6+.4*Math.sin(x*.11+a0));if(f*4+bay(x,yy+k)*.3>.32){sg.fillStyle=`rgba(${col},${(Math.round(f*12)/12).toFixed(3)})`;sg.fillRect(x,Math.round(yy+k),1,1)}}}
// stars
for(let k=0;k<230;k++){const x=(rnd()*W)|0,y=(rnd()*(GY-25))|0,b=rnd();const c=b>.93?'#ffffff':b>.7?'#d8d0ff':b>.4?'#8f86d8':'#5a4fa0';px(sg,c,x,y);if(b>.965){px(sg,'#a99cff',x-1,y);px(sg,'#a99cff',x+1,y);px(sg,'#a99cff',x,y-1);px(sg,'#a99cff',x,y+1)}}
// moon with a violet halo
const MX=343,MY=80,MR=9;
for(let y=-MR*3;y<=MR*3;y++)for(let x=-MR*3;x<=MR*3;x++){const d=Math.hypot(x,y);if(d>MR&&d<MR*3){const f=(1-(d-MR)/(MR*2));if(f*f*.55>bay(x,y)*.9+.08){sg.fillStyle=`rgba(170,150,255,${(.10+f*.12).toFixed(3)})`;sg.fillRect(MX+x,MY+y,1,1)}}}
for(let y=-MR;y<=MR;y++)for(let x=-MR;x<=MR;x++){const d=Math.hypot(x+.5,y+.5);if(d<=MR){const l=.65-(x*.5+y*.5)/MR*.45+(vn((x+40)*.35,(y+40)*.35)-.5)*.35;px(sg,l>.82?'#ffffff':l>.62?'#ece8ff':l>.44?'#c9c0f5':'#9d92d8',MX+x,MY+y)}}
// mountains (two layers) and pines
const ridge=(base,amp,fq,col,top)=>{for(let x=0;x<W;x++){const h=base-amp*(vn(x*fq,top)*.75+vn(x*fq*3.1,top+9)*.25);sg.fillStyle=col;sg.fillRect(x,Math.round(h),1,GY+12-Math.round(h))}};
ridge(98,22,.018,'#2a1f62',1);ridge(104,10,.03,'#1c1546',5);
for(let x=4;x<W;x+=7+((hsh(x,21)*9)|0)){if(hsh(x,4)<.45)continue;const b=GY-1,h=8+((hsh(x,8)*10)|0);for(let k=0;k<h;k++){const w=Math.round((k/h)*4)+(k%3===0?1:0);px(sg,'#130f33',x-w,b-h+k,w*2+1,1)}px(sg,'#130f33',x,b-h-1)}

// ---------- terrain (albedo) ----------
const[WLD,wg]=cv(W,H),[EM,eg]=cv(W,H);   // world albedo, emissive
for(let y=0;y<TH;y++)for(let x=0;x<TW;x++){const t=T[ti(x,y)],v=(hsh(x,y*3)*4)|0;
  if(t===AIR){if(CAR[ti(x,y)]){const back=y<SURF+4?BACKT.d[v]:BACKT.s[v];wg.drawImage(back,x*TS,y*TS);wg.fillStyle=CAR[ti(x,y)]===2?'rgba(3,3,12,.62)':'rgba(3,3,12,.55)';wg.fillRect(x*TS,y*TS,TS,TS)}continue}
  wg.drawImage(TEX[t][v],x*TS,y*TS);
  if(t===CRYSTAL){const c=TEX[t][v],g2=c.getContext('2d'),id=g2.getImageData(0,0,10,10).data;for(let i=0;i<100;i++){const r=id[i*4],gg=id[i*4+1],b=id[i*4+2];if(b>240&&gg>230&&r>200){eg.fillStyle=`rgb(${r},${gg},${b})`;eg.fillRect(x*TS+i%10,y*TS+((i/10)|0),1,1)}}}}
// edges: a dark rim where rock meets open space, a light lip on top edges
for(let y=0;y<TH;y++)for(let x=0;x<TW;x++){if(!solid(x,y)||y<SURF)continue;const X=x*TS,Y=y*TS;
  if(!solid(x,y-1)&&CAR[ti(x,y-1)]){px(wg,'rgba(255,235,210,.30)',X,Y,TS,1);px(wg,'rgba(255,235,210,.10)',X,Y+1,TS,1)}
  if(!solid(x,y+1)&&inT(x,y+1)){px(wg,'rgba(5,5,16,.55)',X,Y+TS-2,TS,2)}
  if(!solid(x-1,y)&&inT(x-1,y)&&x>0&&(CAR[ti(x-1,y)]))px(wg,'rgba(5,5,16,.45)',X,Y,2,TS);
  if(!solid(x+1,y)&&inT(x+1,y)&&(CAR[ti(x+1,y)]))px(wg,'rgba(5,5,16,.45)',X+TS-2,Y,2,TS)}
for(let x=0;x<TW;x++)if(T[ti(x,SURF)]===GRASS)wg.drawImage(GRASST[(hsh(x,2)*4)|0],x*TS,GY-4);
// broken rock rims where Burrowers punched through: jagged dark bites
const bite=(cx,cy,r)=>{for(let k=0;k<26;k++){const a=rnd()*6.283,d=r*(.6+rnd()*.6);px(wg,rnd()<.5?'#120c10':'#1c1420',Math.round(cx+Math.cos(a)*d),Math.round(cy+Math.sin(a)*d),1+(rnd()*2|0),1+(rnd()*2|0))}};

// ---------- surface: village and defenses ----------
const hk=Object.keys(HOUSE);
const house=(id,x)=>{const c=HOUSE[id];wg.drawImage(c,x,GY-c.height+1);
  for(const wx of[9,34]){px(eg,'#ffcf7a',x+wx+1,GY-c.height+1+24,3,6);px(eg,'#ffe9b0',x+wx+1,GY-c.height+1+24,3,2);px(eg,'#ffcf7a',x+wx+5,GY-c.height+1+24,1,6)}};
house(hk[0],34);house(hk[1%hk.length],148);house(hk[2%hk.length],402);
const B=TSPR.baseK||{},base=(k,x)=>{const c=B[k]||TSPR.base;wg.drawImage(c,x,GY-c.height);return x};
const tur=(k,x,head,dy)=>{base(k,x);const h=TSPR[head];wg.drawImage(h,x+Math.round((12-h.width)/2),GY-8-h.height+(dy||0)+1)};
tur('bolt',254,'bolt');tur('tesla',296,'tesla');tur('mortar',340,'mortar');tur('frost',224,'frost');
for(const x of[208,372]){for(let k=1;k<=2;k++)wg.drawImage(TEX[BRICK][k],x,GY-k*TS)}
const torchAt=(x,y,em)=>{const c=TSPR.torch[1];wg.drawImage(c,x,y);px(eg,'#ff9a50',x+1,y+1,4,3);px(eg,'#fff1d6',x+2,y+2,1,1)};
const LIGHTS=[];
const addL=(x,y,r,col,I,bl)=>LIGHTS.push({x,y,r,col,I,bl});
torchAt(240,GY-11);addL(243,GY-9,34,[255,160,80],1.0,1);torchAt(388,GY-11);addL(391,GY-9,34,[255,160,80],1.0,1);
addL(MX,MY,0,[0,0,0],0,0);
for(const[x,hx]of[[34,0],[148,1],[402,2]])for(const wx of[9,34])addL(x+wx+3,GY-16,16,[255,190,110],.7,.6);
// tunnel and chamber torches
torchAt(150,131);addL(153,133,40,[255,160,80],1.1,1);torchAt(113,120);addL(116,122,30,[255,160,80],.9,1);
torchAt(264,146);addL(267,148,30,[255,160,80],.6,1);
// the Core on its pedestal
const CX=300,CY=178;
wg.drawImage(TSPR.ped,CX-14,192);eg.drawImage(TSPR.ped,CX-14,192);wg.fillStyle='rgba(0,0,0,0)';
const core=TSPR.core;wg.drawImage(core,CX-8,160);eg.drawImage(core,CX-8,160);
addL(CX,CY-2,150,[62,240,195],1.9,0);addL(CX,CY+6,60,[143,123,255],.6,0);
// crystal glints add a little light of their own
for(let y=0;y<TH;y++)for(let x=0;x<TW;x++)if(T[ti(x,y)]===CRYSTAL&&(x*7+y*3)%3===0)addL(x*TS+5,y*TS+5,14,[124,245,255],.3,0);

// the Rift far below: a glowing violet crack across the deep rock
{let y=272;const pts=[];for(let x=-4;x<W+4;x+=3){y+=Math.round((hsh(x,77)-.5)*4);y=Math.max(258,Math.min(290,y));pts.push([x,y])}
 for(let i=0;i<pts.length-1;i++){const[x0,y0]=pts[i],[x1,y1]=pts[i+1];for(let k=0;k<=3;k++){const x=Math.round(x0+(x1-x0)*k/3),yy=Math.round(y0+(y1-y0)*k/3),w=hsh(x,9)<.3?3:2;
   const bw=4+((vn(x*.08,3)*7)|0);for(let j=-bw;j<=w+bw;j++){if(j<0||j>w){if(hsh(x,yy+j)<.75-Math.abs(j<0?j:j-w)/(bw+2)*.6)px(wg,hsh(x+1,yy+j)<.5?'#2a1a52':'#3a2366',x,yy+j)}else px(wg,'#3a2366',x,yy+j)}px(wg,'#8f7bff',x,yy,1,w);px(eg,'#8f7bff',x,yy,1,w);px(eg,'#e3d8ff',x,yy+1,1,1)}
   if(hsh(i,5)<.12){let bx=x0,by=y0;for(let k=0;k<9;k++){bx+=hsh(i,k)<.5?1:0;by-=1;px(wg,'#8f7bff',bx,by);px(eg,'#b39dff',bx,by)}}}
 for(let i=0;i<pts.length;i+=10)addL(pts[i][0],pts[i][1]+1,46,[143,123,255],.9,1)}
// ---------- actors ----------
const[ACT,ag]=cv(W,H);
// hero: miner facing right, torch in the back hand, pickaxe raised in the front hand
const HX=178,HY=138,hero=(CHS.miner||K('CHAR')).walk[1];
const torchC=TSPR.torch[2];ag.drawImage(torchC,HX-3,HY+7);px(eg,'#ff9a50',HX-2,HY+5,4,4);px(eg,'#fff1d6',HX-1,HY+6,2,2);
ag.drawImage(hero,HX,HY);
const PK=['....aaab....','..aa....bb..','.a.......b..','a....c....b.','.....c......','......c.....','.......c....','........c...','.........c..'];
const PKC={a:'#e8eeff',b:'#9aa6c0',c:'#8a6a4a'};PK.forEach((r,y)=>[...r].forEach((ch,x)=>{if(PKC[ch])px(ag,PKC[ch],HX+11-x+12-3,HY-1+y)}));
px(ag,'#0a0c20',HX+19,HY+0);
addL(HX-1,HY+6,58,[255,165,85],1.35,1);
// Burrowers (sprite faces right: q = quarter turns clockwise)
const bur=(path,n,q,fl,hx,hy)=>{let h=ESPR.burrower[0];if(fl)h=flip(h);if(q)h=rot(h,q);const sg2=ESPR.bseg[0];
  for(let k=n;k>=1;k--){const p=path[Math.max(0,path.length-1-k)];if(!p)continue;ag.drawImage(sg2,p[0]*TS+1,p[1]*TS+1)}
  ag.drawImage(h,hx,hy);return h};
const eyes=(pts)=>{for(const[x,y]of pts){px(eg,'#fff6d8',x,y);addL(x,y,10,[255,230,180],.35,.5)}};
// B1 erupting through the tunnel floor, head up, in front of the hero
bur(tr1,3,3,0,208,147);eyes([[212,154],[214,154]]);
T[ti(21,16)]=AIR;
// B2 racing along the tunnel toward the Core
{const h=ESPR.burrower[1];for(const sx of[226,233])ag.drawImage(ESPR.bseg[1],sx,151);ag.drawImage(h,238,149);eyes([[245,153],[245,155]])}
// B3 breaking into the chamber from the right wall, facing left
bur(tr3,3,0,1,332,172);eyes([[335,176],[335,178]]);
// B4 deep left, climbing up toward the shaft
bur(tr4,3,3,0,101,180);eyes([[105,187],[107,187]]);
// B5 under the chamber floor, B6 deep right
bur(tr5,3,3,0,301,206);eyes([[305,213],[307,213]]);
bur(tr6,2,3,0,441,199);eyes([[445,206],[447,206]]);

// ---------- lighting (tile flood + per-pixel, stepped with a dither) ----------
const lightField=(L)=>{const D=new Float64Array(TW*TH).fill(1e9),q=[],sx=Math.max(0,Math.min(TW-1,Math.floor(L.x/TS))),sy=Math.max(0,Math.min(TH-1,Math.floor(L.y/TS)));
  D[ti(sx,sy)]=0;q.push([0,sx,sy]);while(q.length){q.sort((a,b)=>b[0]-a[0]);const[d,x,y]=q.pop();if(d>D[ti(x,y)])continue;
   for(const[dx,dy,c]of[[1,0,1],[-1,0,1],[0,1,1],[0,-1,1],[1,1,1.414],[-1,1,1.414],[1,-1,1.414],[-1,-1,1.414]]){const nx=x+dx,ny=y+dy;if(!inT(nx,ny))continue;
    const cost=c*TS*(solid(nx,ny)&&ny>=SURF?3.2:1),nd=d+cost;if(nd<D[ti(nx,ny)]&&nd<L.r*1.2){D[ti(nx,ny)]=nd;q.push([nd,nx,ny])}}}const cp=L.r*1.25;for(let i=0;i<D.length;i++)D[i]=Math.min(D[i],cp);
  for(let pass=0;pass<2;pass++){const E=Float64Array.from(D);for(let y=0;y<TH;y++)for(let x=0;x<TW;x++){let sum=0,wsum=0;for(let dy=-1;dy<=1;dy++)for(let dx=-1;dx<=1;dx++){if(!inT(x+dx,y+dy))continue;const w=dx||dy?(dx&&dy?.5:1):2;sum+=E[ti(x+dx,y+dy)]*w;wsum+=w}D[ti(x,y)]=Math.min(cp,sum/wsum)}}
  return D};
const LF=LIGHTS.filter(l=>l.r>0).map(l=>({l,D:lightField(l)}));
const AL=wg.getImageData(0,0,W,H),ad=AL.data,AC=ag.getImageData(0,0,W,H),acd=AC.data,ED=eg.getImageData(0,0,W,H).data;
const OUT=new ImageData(W,H),od=OUT.data,LUM=new Float32Array(W*H),CORE_L=new Float32Array(W*H);
for(let y=0;y<H;y++)for(let x=0;x<W;x++){const i=y*W+x,o=i*4;
  let r,g,b,a;const aa=acd[o+3];if(aa){r=acd[o];g=acd[o+1];b=acd[o+2];a=255}else{r=ad[o];g=ad[o+1];b=ad[o+2];a=ad[o+3]}
  if(!a)continue;
  // ambient: moonlight above ground, deep dark below, fading with depth
  const sky=y<GY-2?1:Math.max(0,1-(y-GY+2)/14);const dep=Math.max(0,(y-GY)/(H-GY));
  let lr=.42*sky+.26*(1-sky)*(1-dep*.55),lg=.40*sky+.25*(1-sky)*(1-dep*.55),lb=.66*sky+.38*(1-sky)*(1-dep*.45);
  let cl=0;
  for(const{l,D}of LF){const fx=x/TS-.5,fy=y/TS-.5,x0=Math.max(0,Math.min(TW-2,Math.floor(fx))),y0=Math.max(0,Math.min(TH-2,Math.floor(fy))),u=Math.max(0,Math.min(1,fx-x0)),v=Math.max(0,Math.min(1,fy-y0));
   const d00=D[ti(x0,y0)],d10=D[ti(x0+1,y0)],d01=D[ti(x0,y0+1)],d11=D[ti(x0+1,y0+1)];if(Math.min(d00,d10,d01,d11)>=l.r)continue;
   const cap=z=>z;let d=(cap(d00)*(1-u)+cap(d10)*u)*(1-v)+(cap(d01)*(1-u)+cap(d11)*u)*v;
   d=Math.max(d,Math.hypot(x-l.x,y-l.y));const f=Math.max(0,1-d/l.r);if(f<=0)continue;const k=f*f*l.I;
   lr+=l.col[0]/255*k;lg+=l.col[1]/255*k;lb+=l.col[2]/255*k;if(l.col[0]===62)cl=Math.max(cl,f)}
  CORE_L[i]=cl;
  // step the light into a few bands with an ordered dither (pixel-art lighting)
  if(aa){const av=(lr+lg+lb)/3;lr=Math.max(.42,lr*.2+av*.8);lg=Math.max(.38,lg*.2+av*.8);lb=Math.max(.40,lb*.2+av*.8)}
  const mx=Math.max(lr,lg,lb,1e-4),st=6,qv=Math.floor(Math.min(mx,1.6)*st+bay(x,y))/st,sc=qv/mx;lr*=sc;lg*=sc;lb*=sc;
  let R=r*lr,G=g*lg,Bc=b*lb;
  if(ED[o+3]){R=Math.max(R,ED[o]);G=Math.max(G,ED[o+1]);Bc=Math.max(Bc,ED[o+2])}
  // rim light on actors and surface things: teal from the Core side, violet from the moon above
  if(aa){const side=x<CX?1:-1,n=(y*W+x+side)*4;if(!acd[n+3]&&cl>.08){R+=90*cl*1.3;G+=255*cl*1.3;Bc+=215*cl*1.3}
    const up=((y-1)*W+x)*4;if(y>0&&!acd[up+3]){R+=40;G+=34;Bc+=70}}
  else if(y<GY+1&&y>40&&ad[o+3]&&!(ad[((y-1)*W+x)*4+3])&&sky){R+=55;G+=45;Bc+=95}
  od[o]=R;od[o+1]=G;od[o+2]=Bc;od[o+3]=255;LUM[i]=mx}
const[LIT,lg2]=cv(W,H);lg2.putImageData(OUT,0,0);

// ---------- final art canvas: sky, lit world, particles, fog ----------
const[FIN,fg]=cv(W,H);fg.drawImage(SKY,0,0);fg.drawImage(LIT,0,0);
// flying rock debris around the punch-through points (lit by what is near them)
const debris=(cx,cy,n,spread,dirx,diry)=>{for(let k=0;k<n;k++){const a=Math.atan2(diry,dirx)+(rnd()-.5)*spread,d=8+rnd()*16,x=Math.round(cx+Math.cos(a)*d),y=Math.round(cy+Math.sin(a)*d),s=rnd()<.25?2:1;
  const c=rnd();fg.fillStyle=c<.4?'#6b4a36':c<.75?'#4a4560':'#2e2638';fg.fillRect(x,y,s,s);if(rnd()<.35){fg.fillStyle='rgba(255,200,150,.55)';fg.fillRect(x,y,1,1)}}};
const chunk=(x,y,t)=>{const c=TEX[t][0];fg.drawImage(c,(rnd()*7)|0,(rnd()*7)|0,3,3,x,y,3,3);fg.fillStyle='rgba(255,210,170,.35)';fg.fillRect(x,y,3,1)};
for(const[cx,cy,dx,dy,n]of[[214,156,0,-1,6],[331,178,-1,-.4,6],[108,185,0,-1,3]])for(let k=0;k<n;k++){const a=Math.atan2(dy,dx)+(rnd()-.5)*2.4,d=11+rnd()*16;chunk(Math.round(cx+Math.cos(a)*d),Math.round(cy+Math.sin(a)*d),rnd()<.5?DIRT:STONE)}
debris(214,156,30,2.6,0,-1);debris(330,178,26,2.0,-1,-.3);debris(108,184,10,2,0,-1);
// dust motes and Core sparks
for(let k=0;k<60;k++){const a=rnd()*6.283,d=8+rnd()*46,x=Math.round(CX+Math.cos(a)*d*1.2),y=Math.round(CY+Math.sin(a)*d*.8);if(y>203||y<132)continue;fg.fillStyle=rnd()<.6?'#7affdc':'#c9b8ff';fg.fillRect(x,y,1,1);eg.fillStyle=fg.fillStyle;eg.fillRect(x,y,1,1)}
for(let k=0;k<26;k++){const x=(rnd()*W)|0,y=GY-6-((rnd()*30)|0);if(Math.abs(x-MX)<30)continue;fg.fillStyle='#7affdc';fg.fillRect(x,y,1,1);eg.fillStyle='#7affdc';eg.fillRect(x,y,1,1)}
// sparks from the hero's torch
for(let k=0;k<10;k++){const x=HX-2+((rnd()*6)|0),y=HY+2-((rnd()*12)|0);fg.fillStyle=rnd()<.5?'#ffd08a':'#ff9a50';fg.fillRect(x,y,1,1);eg.fillStyle=fg.fillStyle;eg.fillRect(x,y,1,1)}
// depth fog: the deep fades into dark violet, a faint haze sits on the horizon
{const id=fg.getImageData(0,0,W,H),d=id.data;for(let y=0;y<H;y++){const f=y>GY?Math.min(.62,Math.pow(Math.max(0,(y-195)/105),1.2)*.62):0,hz=Math.max(0,1-Math.abs(y-(GY-8))/16)*.10;
  for(let x=0;x<W;x++){const o=(y*W+x)*4,ff=Math.floor((f+bay(x,y)*.06)*12)/12;d[o]=d[o]*(1-ff)+6*ff+90*hz;d[o+1]=d[o+1]*(1-ff)+5*ff+60*hz;d[o+2]=d[o+2]*(1-ff)+20*ff+150*hz}}fg.putImageData(id,0,0)}
// foreground rock framing the bottom corners (silhouettes with a faint teal edge)
const fgRock=(x0,x1,base,amp,fq,sd)=>{for(let x=x0;x<x1;x++){const e=Math.min(1,Math.min(x-x0,x1-x)/40),h=Math.round(base-amp*e*(vn(x*fq,sd)*.8+.2));fg.fillStyle='#05060f';fg.fillRect(x,h,1,H-h);fg.fillStyle='#14203a';fg.fillRect(x,h,1,1)}};
fgRock(-40,150,H+2,58,.06,31);fgRock(370,520,H+2,52,.06,37);
window.__KART={FIN,EM,LIGHTS:LIGHTS.filter(l=>l.bl>0||l.col[0]===62).map(l=>({x:l.x,y:l.y,r:l.r,col:l.col,I:l.I})),CX,CY,MX,MY,W,H};
return {W,H,CX,CY}}"""

# One output: crop the art canvas, scale it up with nearest-neighbour, add bloom, glow and vignette.
RENDER_JS = r"""([ow,oh,s,cx,ty])=>{const A=window.__KART,cw=Math.ceil(ow/s),ch=Math.ceil(oh/s),x0=Math.round(cx-cw/2),y0=ty;
const c=document.createElement('canvas');c.width=ow;c.height=oh;const g=c.getContext('2d');g.imageSmoothingEnabled=false;
const ox=-Math.round((cw*s-ow)/2),oy=-Math.round((ch*s-oh)/2);
g.drawImage(A.FIN,x0,y0,cw,ch,ox,oy,cw*s,ch*s);
const P=(x,y)=>[(x-x0)*s+ox,(y-y0)*s+oy];
// bloom: the emissive pixels, blurred, added on top
const e=document.createElement('canvas');e.width=ow;e.height=oh;const eg=e.getContext('2d');eg.imageSmoothingEnabled=true;eg.filter=`blur(${Math.max(2,s*2.2)}px)`;
eg.drawImage(A.EM,x0,y0,cw,ch,ox,oy,cw*s,ch*s);g.globalCompositeOperation='lighter';g.globalAlpha=.85;g.drawImage(e,0,0);
eg.filter=`blur(${Math.max(4,s*7)}px)`;eg.clearRect(0,0,ow,oh);eg.drawImage(A.EM,x0,y0,cw,ch,ox,oy,cw*s,ch*s);g.globalAlpha=.6;g.drawImage(e,0,0);
// soft glow around the light sources
for(const l of A.LIGHTS){const[x,y]=P(l.x,l.y),r=(l.col[0]===62?l.r*.75:l.r*.55)*s,a=l.col[0]===62?.32:.16*l.I;const gr=g.createRadialGradient(x,y,0,x,y,r);
  gr.addColorStop(0,`rgba(${l.col.join(',')},${a})`);gr.addColorStop(.35,`rgba(${l.col.join(',')},${a*.35})`);gr.addColorStop(1,`rgba(${l.col.join(',')},0)`);g.globalAlpha=1;g.fillStyle=gr;g.fillRect(x-r,y-r,r*2,r*2)}
{const[x,y]=P(A.MX,A.MY),r=40*s,gr=g.createRadialGradient(x,y,0,x,y,r);gr.addColorStop(0,'rgba(190,170,255,.22)');gr.addColorStop(1,'rgba(190,170,255,0)');g.fillStyle=gr;g.fillRect(x-r,y-r,r*2,r*2)}
g.globalCompositeOperation='source-over';g.globalAlpha=1;
// vignette
const m=Math.max(ow,oh),v=g.createRadialGradient(ow/2,oh*.55,m*.25,ow/2,oh*.55,m*.75);v.addColorStop(0,'rgba(3,3,12,0)');v.addColorStop(1,'rgba(3,3,12,.6)');g.fillStyle=v;g.fillRect(0,0,ow,oh);
return c.toDataURL('image/png')}"""


def compose_html(w, h, img, lay):
    """The capsule page: the picture, a darkening behind the logo, the logo and the tagline."""
    logo = ''
    if lay.get('logo_w'):
        tag = f'<div id="tag">{tag_html(100)}</div>' if lay.get('tag') else ''
        logo = f'<div id="lw" style="position:absolute;left:0;width:{w}px;top:0">{logo_html(100, WORD)}{tag}</div>'
    dim, ly = lay.get('dim', 0), lay.get('logo_y', .2) * 100
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
*{{margin:0;padding:0;box-sizing:border-box}}html,body{{width:{w}px;height:{h}px;overflow:hidden;background:#060818}}
{LOGO_CSS}
.l{{position:absolute;inset:0;pointer-events:none}}
</style></head><body>
<img src="data:image/png;base64,{img}" style="position:absolute;left:0;top:0;width:{w}px;height:{h}px;image-rendering:pixelated">
<div class="l" style="background:radial-gradient(ellipse 62% 30% at 50% {ly}%,rgba(5,6,20,{dim}) 0,rgba(5,6,20,{dim*.5}) 55%,rgba(5,6,20,0) 100%)"></div>
{logo}
<script>(()=>{{
const lay={json.dumps(lay)};
const lw=document.getElementById('lw');
if(lw){{const W={w},H={h},lg=lw.querySelector('.logo'),box=lg.querySelector('.w');
 const fs=100*W*lay.logo_w/box.getBoundingClientRect().width;lg.style.fontSize=fs+'px';
 const tg=document.getElementById('tag');if(tg){{const t=tg.querySelector('.tag');t.style.fontSize=(fs*lay.tag)+'px';tg.style.marginTop=(fs*.28)+'px';
   const tw=t.getBoundingClientRect().width;if(tw>W*.9)t.style.fontSize=(fs*lay.tag*W*.9/tw)+'px'}}
 lw.style.top=(H*lay.logo_y-lg.getBoundingClientRect().height/2)+'px'}}
}})()</script></body></html>"""


async def render_logo_png(browser, path, w, h):
    """The library logo: the word on a transparent background, as wide as fits."""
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


def patched_game(tmp):
    """A temporary copy of the game with one line that lets this tool look up the game's sprite canvases."""
    src = (ROOT / 'game' / 'index.html').read_text(encoding='utf-8')
    mark = "if((!window.steamBridge&&"
    i = src.index(mark)
    src = src[:i] + "window.__KA=n=>eval(n);\n" + src[i:]
    p = pathlib.Path(tmp) / 'index.html'
    p.write_text(src, encoding='utf-8')
    return p.as_uri()


async def main(only):
    OUT.mkdir(parents=True, exist_ok=True)
    todo = {k: v for k, v in CAPS.items() if not only or k in only or (k == 'keyart_logo' and 'keyart' in only)}
    with tempfile.TemporaryDirectory() as tmp:
        url = patched_game(tmp)
        async with async_playwright() as p:
            browser = await p.chromium.launch(executable_path=chrome_path())
            ctx = await browser.new_context(viewport={'width': 1280, 'height': 720})
            await ctx.add_init_script(INIT_JS)
            pg = await ctx.new_page()
            pg.on('pageerror', lambda e: print('  page error:', e))
            await pg.goto(url)
            await pg.evaluate('()=>__vstep(16)')
            await pg.evaluate(SCENE_JS, SEED)
            comp = await browser.new_page()
            comp.on('pageerror', lambda e: print('  compose error:', e))
            for name, (fn, w, h, s, cx, ty, lay) in todo.items():
                data = await pg.evaluate(RENDER_JS, [w, h, s, cx, ty])
                img = data.split(',', 1)[1]
                if not lay.get('logo_w'):
                    (OUT / fn).write_bytes(base64.b64decode(img))
                else:
                    await comp.set_viewport_size({'width': w, 'height': h})
                    await comp.set_content(compose_html(w, h, img, lay))
                    await comp.wait_for_timeout(100)
                    await comp.screenshot(path=str(OUT / fn))
                print('saved', fn)
            if not only or 'logo' in only:
                await render_logo_png(browser, OUT / 'library_logo_1280x720.png', 1280, 720)
                print('saved library_logo_1280x720.png')
            await browser.close()

if __name__ == '__main__':
    asyncio.run(main(set(sys.argv[1:])))
