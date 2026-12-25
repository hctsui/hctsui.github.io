/* Contact-only notebook. Formula SVGs are genuine LaTeX vector typesetting.
 * Every stroke, page, and exported PDF stays in the visitor's browser.
 * To add another formula, add its SVG to assets/math-notebook/ and one entry here.
 */
(()=>{
const zh=document.documentElement.lang.toLowerCase().startsWith("zh");
const assetBase=new URL("./math-notebook/",document.currentScript.src);
const pages=[
  {
    "src": "euler.svg",
    "alt": "ζ(2,1) = ζ(3)",
    "width": 165
  },
  {
    "src": "stuffle.svg",
    "alt": "ζ(2)² = 2ζ(2,2) + ζ(4) (stuffle product)",
    "width": 269
  },
  {
    "src": "shuffle.svg",
    "alt": "ζ(2)² = 2ζ(2,2) + 4ζ(3,1) (shuffle product)",
    "width": 307
  },
  {
    "src": "carlitz-period.svg",
    "alt": "Carlitz period: π̃ = θ(−θ)^(1/(q−1)) ∏ᵢ₌₁^∞ (1−θ^(1−qⁱ))⁻¹",
    "width": 378
  },
  {
    "src": "riemann-roch.svg",
    "alt": "Riemann–Roch: ℓ(D) − ℓ(K−D) = deg D + 1 − g",
    "width": 401
  },
  {
    "src": "class-number.svg",
    "alt": "Analytic class number formula: Res at s=1 of ζ_K(s) = 2^(r₁)(2π)^(r₂) h_K R_K / (w_K √|d_K|)",
    "width": 345
  },
  {
    "src": "euler-carlitz-v2.svg",
    "alt": "Euler–Carlitz: ζ_A(n) = BC_n / Γ_(n+1) · π̃ⁿ, q−1 divides n",
    "width": 377
  },
  {
    "src": "taelman.svg",
    "alt": "Taelman L-value formula: L(E/R) = [R : exp_E⁻¹(E(R))] · |H(E/R)|",
    "width": 479
  },
  {
    "src": "pellarin.svg",
    "alt": "Pellarin: L(χ_t,1) = π̃ / ((θ−t)ω(t))",
    "width": 264
  },
  {
    "src": "carlitz-logarithm.svg",
    "alt": "Carlitz logarithm: ζ_A(1) = log_C(1)",
    "width": 194
  },
  {
    "src": "anderson-thakur-residue.svg",
    "alt": "Anderson–Thakur: residue at t=θ of ω(t) = −π̃",
    "width": 176
  },
  {
    "src": "papanikolas.svg",
    "alt": "Papanikolas theorem: trdeg over K̄ of K̄(Ψ(θ)) = dim Γ_M",
    "width": 318
  },
  {
    "src": "chen-q-shuffle.svg",
    "alt": "Chen depth-one q-shuffle: ζ_A(a)ζ_A(b) = ζ_A(a,b)+ζ_A(b,a)+ζ_A(a+b)+ Σ_{i+j=a+b, q−1|j, i,j≥1} ((−1)^(a−1) binom(j−1,a−1)+(−1)^(b−1) binom(j−1,b−1)) ζ_A(i,j)",
    "width": 673
  },
  {
    "src": "thakur-fundamental-v2.svg",
    "alt": "Thakur fundamental relation: ζ_A(q) − (θ−θ^q)ζ_A(1,q−1) = 0",
    "width": 376
  }
].map(p=>({...p,src:new URL(p.src,assetBase).href}));
const paper=document.getElementById("math-notebook"),img=document.getElementById("note-formula"),formula=document.getElementById("note-equation"),arena=document.getElementById("note-arena"),title=document.getElementById("note-title"),board=document.getElementById("proof-board"),canvas=document.getElementById("proof-canvas"),ctx=canvas?.getContext("2d");
const undo=document.getElementById("proof-undo"),prev=document.getElementById("proof-prev"),next=document.getElementById("proof-next"),pageNumber=document.getElementById("proof-page");
if(!paper||!img||!formula||!arena||!title||!board||!canvas||!ctx)return;
const pen=document.getElementById("proof-pen"),eraser=document.getElementById("proof-eraser"),download=document.getElementById("proof-download");
let current=Math.floor(Math.random()*pages.length),sheets=[[]],sheet=0,strokes=sheets[0],active=null,anim=null,proofAnim=null,opened=false,tool="pen",exporting=false;
function chooseTool(mode){
 tool=mode;pen.setAttribute("aria-pressed",String(mode==="pen"));eraser.setAttribute("aria-pressed",String(mode==="erase"));
 canvas.classList.toggle("eraser-active",mode==="erase");
}
pen.addEventListener("click",()=>chooseTool("pen"));
eraser.addEventListener("click",()=>chooseTool("erase"));
function updateTools(){
 undo.disabled=strokes.length===0;
 download.hidden=!opened;download.disabled=!opened||exporting;
 prev.disabled=sheet===0;
 pageNumber.textContent=(sheet+1)+" / "+sheets.length;
 next.setAttribute("aria-label",sheet===sheets.length-1?(zh?"新增空白證明頁":"Add a new proof page"):(zh?"下一頁":"Next proof page"));
}
function selectSheet(i){
 if(i<0)return;
 if(i===sheets.length)sheets.push([]);
 if(i>=sheets.length)return;
 active=null;sheet=i;strokes=sheets[sheet];
 resize();updateTools();
}
function undoStroke(){
 if(!strokes.length)return;
 active=null;strokes.pop();resize();updateTools();
}
undo.addEventListener("click",undoStroke);
prev.addEventListener("click",()=>selectSheet(sheet-1));
next.addEventListener("click",()=>selectSheet(sheet+1));
const reduced=window.matchMedia("(prefers-reduced-motion: reduce)");
// The moving button is the exact hit area. Blank paper acts as a pull-back launcher.
let driftFrame=0,driftTime=0,driftX=0,driftY=0,vx=36,vy=26,rotation=0,spin=0,zoom=1;
let driftVisible=!window.IntersectionObserver,formulaHeld=null,charge=null,turnGesture=null;
const touchPoints=new Map();let suppressTouchClickUntil=0,touchRotated=false;
const guide=document.getElementById("note-launch-guide"),tether=document.getElementById("note-launch-tether"),arrow=document.getElementById("note-launch-arrow"),anchor=document.getElementById("note-launch-anchor");
// Purely visual echoes. They never receive clicks, are hidden from assistive tech,
 // and are cleared whenever the formula slows down, pauses, or changes.
const trailLayer=document.createElement("div");
trailLayer.className="note-motion-trail";trailLayer.id="note-motion-trail";
trailLayer.setAttribute("aria-hidden","true");trailLayer.hidden=true;
const trailGhosts=Array.from({length:3},()=>{
 const ghost=document.createElement("img");ghost.alt="";ghost.draggable=false;
 ghost.style.opacity="0";trailLayer.appendChild(ghost);return ghost;
});
arena.prepend(trailLayer);
const trailAges=[24,48,72],trailOpacity=[.085,.045,.018];
let trailHistory=[],trailSource="",trailSize="";
function clearTrail(){
 if(trailHistory.length)trailHistory=[];
 trailLayer.hidden=true;
 for(const ghost of trailGhosts)ghost.style.opacity="0";
}
function renderTrail(timestamp,speed){
 if(speed<160||opened||charge||turnGesture||reduced.matches){if(!trailLayer.hidden||trailHistory.length)clearTrail();return;}
 const w=formula.offsetWidth,h=img.offsetHeight,size=w+"x"+h;
 if(!w||!h||!img.complete||!img.naturalWidth){clearTrail();return;}
 if(trailSource!==img.src||trailSize!==size){
  clearTrail();trailSource=img.src;trailSize=size;
  for(const ghost of trailGhosts){ghost.src=trailSource;ghost.style.width=w+"px";ghost.style.height=h+"px";}
 }
 trailHistory.push({t:timestamp,x:driftX,y:driftY,rotation,scale:rotationScale()});
 while(trailHistory.length&&timestamp-trailHistory[0].t>120)trailHistory.shift();
 const strength=Math.min(1,(speed-160)/300);let visible=false;
 for(let i=0;i<trailGhosts.length;i++){
  const ghost=trailGhosts[i],time=timestamp-trailAges[i];
  let point=null;
  for(let j=trailHistory.length-1;j>=0;j--)if(trailHistory[j].t<=time){point=trailHistory[j];break;}
  if(!point){ghost.style.opacity="0";continue;}
  ghost.style.transform="translate(-50%,-50%) translate3d("+point.x+"px,"+point.y+"px,0) rotate("+point.rotation+"rad) scale("+point.scale+")";
  ghost.style.opacity=String(strength*trailOpacity[i]);visible=true;
 }
 // No permanent duplicate formulas when idle.
 trailLayer.hidden=!visible;
}
// A brief graphite ripple marks the actual boundary contact; no persistent decoration.
const impactLayer=document.createElement("div");impactLayer.id="note-impact-layer";
impactLayer.className="note-impact-layer";impactLayer.setAttribute("aria-hidden","true");
arena.prepend(impactLayer);let lastImpact=-Infinity;
function clearImpacts(){impactLayer.replaceChildren();lastImpact=-Infinity;}
function showImpact(timestamp,contactX,contactY){
 if(reduced.matches||opened||charge||turnGesture||timestamp-lastImpact<110)return;
 lastImpact=timestamp;
 const w=arena.clientWidth,h=arena.clientHeight;
 const x=Math.max(2,Math.min(w-2,contactX)),y=Math.max(2,Math.min(h-2,contactY));
 const speed=Math.hypot(vx,vy),strength=Math.min(1,speed/500);
 const ring=document.createElement("span");ring.className="note-impact-ripple";
 ring.style.left=x+"px";ring.style.top=y+"px";
 ring.style.setProperty("--impact-opacity",String(.085+.12*strength));
 ring.style.setProperty("--impact-scale",String(1.3+.75*strength));
 ring.addEventListener("animationend",()=>ring.remove(),{once:true});
 while(impactLayer.children.length>=4)impactLayer.firstElementChild.remove();
 impactLayer.appendChild(ring);
}
// Treat the formula as a rigid rectangular body of unit mass. An impulse
// at the actual supporting corner changes both linear and angular momentum.
function wallCollision(nx,ny,timestamp){
 const scale=rotationScale(),w=formula.offsetWidth*scale,h=formula.offsetHeight*scale;
 if(w<1||h<1)return;
 const c=Math.cos(rotation),s=Math.sin(rotation);
 const supportSign=x=>Math.abs(x)<1e-5?0:Math.sign(x);
 const u=supportSign(-nx*c-ny*s)*w/2;
 const v=supportSign(nx*s-ny*c)*h/2;
 const rx=c*u-s*v,ry=s*u+c*v;
 const lever=rx*ny-ry*nx,inertia=(w*w+h*h)/12;
 const normalSpeed=vx*nx+vy*ny+spin*lever;
 if(normalSpeed>=-.5)return;
 const impulse=-1.86*normalSpeed/(1+lever*lever/inertia);
 vx+=impulse*nx;vy+=impulse*ny;
 spin=Math.max(-12,Math.min(12,spin+impulse*lever/inertia));
 const x=nx?(nx>0?2:arena.clientWidth-2):arena.clientWidth/2+driftX+rx;
 const y=ny?(ny>0?2:arena.clientHeight-2):arena.clientHeight/2+driftY+ry;
 showImpact(timestamp,x,y);
}
function moveBody(dt,timestamp){
 // Small substeps keep rapidly launched or rotating long formulas inside.
 const steps=Math.max(1,Math.ceil(dt*120)),step=dt/steps;
 for(let i=0;i<steps;i++){
  rotation+=spin*step;
  spin*=Math.exp(-step*1.05);
  if(Math.abs(spin)<.008)spin=0;
  // Keep the angle bounded numerically without changing its orientation.
  rotation=Math.atan2(Math.sin(rotation),Math.cos(rotation));
  driftX+=vx*step;driftY+=vy*step;
  const [maxX,maxY]=motionLimits();
  if(maxX<.5)driftX=0;
  else if(driftX>maxX){driftX=maxX;wallCollision(-1,0,timestamp);}
  else if(driftX< -maxX){driftX=-maxX;wallCollision(1,0,timestamp);}
  if(maxY<.5)driftY=0;
  else if(driftY>maxY){driftY=maxY;wallCollision(0,-1,timestamp);}
  else if(driftY< -maxY){driftY=-maxY;wallCollision(0,1,timestamp);}
 }
}
// Rotation changes the bounds of a formula. Scale only as much as needed to
// keep a long formula inside narrow paper, and clamp its center to those bounds.
function rotationScale(){
 const w=formula.offsetWidth,h=formula.offsetHeight,c=Math.abs(Math.cos(rotation)),s=Math.abs(Math.sin(rotation));
 return Math.max(0,Math.min(zoom,(arena.clientWidth-10)/Math.max(1,w*c+h*s),(arena.clientHeight-10)/Math.max(1,w*s+h*c)));
}
// Small formulas are light and nimble; larger ones are slower. The bounded
// multiplier applies to the actual visible size, not the unscaled SVG.
function speedForSize(scale=rotationScale()){
 return Math.max(.65,Math.min(1.8,Math.pow(Math.max(.42,scale),-.65)));
}
function motionLimits(){
 const w=formula.offsetWidth,h=formula.offsetHeight,c=Math.abs(Math.cos(rotation)),s=Math.abs(Math.sin(rotation)),scale=rotationScale();
 return [Math.max(0,(arena.clientWidth-scale*(w*c+h*s))/2-5),Math.max(0,(arena.clientHeight-scale*(w*s+h*c))/2-5)];
}
function placeFormula(){
 const [maxX,maxY]=motionLimits();
 driftX=Math.max(-maxX,Math.min(maxX,driftX));driftY=Math.max(-maxY,Math.min(maxY,driftY));
 formula.style.transform="translate3d("+driftX+"px,"+driftY+"px,0) rotate("+rotation+"rad) scale("+rotationScale()+")";
}
function canDrift(){return !opened&&!reduced.matches&&driftVisible&&!document.hidden&&formulaHeld===null&&!charge&&!turnGesture;}
function stopDrift(reset=false){
 if(driftFrame)cancelAnimationFrame(driftFrame);
 driftFrame=0;driftTime=0;clearTrail();clearImpacts();
 if(reset){driftX=0;driftY=0;rotation=0;spin=0;zoom=1;formula.style.removeProperty("transform");}
}
function drift(timestamp){
 driftFrame=0;
 if(!canDrift()){stopDrift(reduced.matches);return;}
 const dt=driftTime?Math.min(.05,Math.max(0,(timestamp-driftTime)/1000)):0;
 driftTime=timestamp;
 if(img.complete&&img.naturalWidth){
  // Straight motion between physical contacts; launch speed gradually decays.
  const speed=Math.hypot(vx,vy),target=48*speedForSize();
  const eased=target+(speed-target)*Math.exp(-dt*1.1);
  if(speed>.01){vx*=eased/speed;vy*=eased/speed;}
  else{vx=target/Math.sqrt(2);vy=target/Math.sqrt(2);}
  moveBody(dt,timestamp);
  placeFormula();
  renderTrail(timestamp,Math.hypot(vx,vy));
 }
 driftFrame=requestAnimationFrame(drift);
}
function startDrift(){if(canDrift()&&!driftFrame){driftTime=0;driftFrame=requestAnimationFrame(drift);}}
function motionChange(){if(!driftVisible||document.hidden||reduced.matches){if(charge)endCharge(null,false);if(turnGesture)finishTurn(false);touchPoints.clear();touchRotated=false;}if(canDrift())startDrift();else stopDrift(reduced.matches);}
if(window.IntersectionObserver){
 new IntersectionObserver(([entry])=>{driftVisible=entry.isIntersecting;motionChange();}).observe(arena);
}
document.addEventListener("visibilitychange",motionChange);
if(reduced.addEventListener)reduced.addEventListener("change",motionChange);
else reduced.addListener?.(motionChange);
// A pointer resting directly on the moving equation pauses it until release.
formula.addEventListener("pointerdown",e=>{
 if(opened||turnGesture||e.button!==0)return;formulaHeld=e.pointerId;stopDrift();
});
function releaseFormula(e){
 if(e.pointerId!==formulaHeld)return;formulaHeld=null;startDrift();
}
window.addEventListener("pointerup",releaseFormula,true);
window.addEventListener("pointercancel",releaseFormula,true);
// Pull to wind up a launch. Release sends the formula opposite the pull direction.
const clamp=(x,lo,hi)=>Math.max(lo,Math.min(hi,x));
function pullVector(e){
 const rect=arena.getBoundingClientRect();
 const x=clamp(e.clientX-rect.left,0,rect.width),y=clamp(e.clientY-rect.top,0,rect.height);
 return {x,y,dx:x-charge.x,dy:y-charge.y,width:rect.width,height:rect.height};
}
function drawCharge(e){
 const p=pullVector(e),length=Math.hypot(p.dx,p.dy);
 charge.dx=p.dx;charge.dy=p.dy;
 // Slight elastic displacement of the stationary formula as tension builds.
 const [maxX,maxY]=motionLimits();
 driftX=clamp(charge.originX+p.dx*.14,-maxX,maxX);
 driftY=clamp(charge.originY+p.dy*.14,-maxY,maxY);
 placeFormula();
 if(!guide||!tether||!arrow||!anchor)return;
 guide.toggleAttribute("hidden",length<6);
 if(length<6)return;
 guide.setAttribute("viewBox","0 0 "+p.width+" "+p.height);
 anchor.setAttribute("cx",charge.x);anchor.setAttribute("cy",charge.y);
 tether.setAttribute("d","M"+charge.x+" "+charge.y+" L"+p.x+" "+p.y);
 const ux=-p.dx/length,uy=-p.dy/length;
 const arm=Math.min(100,12+length*.56);
 const tx=clamp(charge.x+ux*arm,5,p.width-5),ty=clamp(charge.y+uy*arm,5,p.height-5);
 const ax=tx-charge.x,ay=ty-charge.y,al=Math.hypot(ax,ay);
 if(al>6){
  const nx=ax/al,ny=ay/al,hd=Math.min(10,al*.38),hw=hd*.55;
  arrow.setAttribute("d","M"+charge.x+" "+charge.y+" L"+tx+" "+ty+
   " M"+(tx-nx*hd-ny*hw)+" "+(ty-ny*hd+nx*hw)+" L"+tx+" "+ty+" L"+(tx-nx*hd+ny*hw)+" "+(ty-ny*hd-nx*hw));
 }else arrow.setAttribute("d","");
 arrow.style.strokeWidth=String(1.8+Math.min(1.6,length/95));
}
arena.addEventListener("pointerdown",e=>{
 if(opened||reduced.matches||turnGesture||charge||formula.contains(e.target)||e.button!==0)return;
 e.preventDefault();const r=arena.getBoundingClientRect();
 charge={id:e.pointerId,x:e.clientX-r.left,y:e.clientY-r.top,dx:0,dy:0,originX:driftX,originY:driftY};
 stopDrift();arena.setPointerCapture(e.pointerId);arena.classList.add("is-charging");
});
arena.addEventListener("pointermove",e=>{
 if(!charge||e.pointerId!==charge.id)return;
 e.preventDefault();drawCharge(e);
});
function endCharge(e,launch){
 if(!charge||(e&&e.pointerId!==charge.id))return;
 if(launch&&e)drawCharge(e);
 const c=charge,length=Math.hypot(c.dx,c.dy);charge=null;
 arena.classList.remove("is-charging");if(guide)guide.setAttribute("hidden","");
 if(arena.hasPointerCapture(c.id))arena.releasePointerCapture(c.id);
 if(launch&&length>=6){
  const desktop=window.matchMedia("(min-width: 901px)").matches;
  const power=Math.min(780,60+length*5.1)*(desktop?1.45:1)*speedForSize();
  vx=-c.dx/length*power;vy=-c.dy/length*power;
 }else{
  driftX=c.originX;driftY=c.originY;
  placeFormula();
 }
 startDrift();
}
arena.addEventListener("pointerup",e=>endCharge(e,true));
arena.addEventListener("pointercancel",e=>endCharge(e,false));
arena.addEventListener("lostpointercapture",e=>endCharge(e,false));
// Right drag across the paper rotates; two touch pointers twist it together.
function beginTurn(kind,ids,initial,extra={}){
 if(charge)endCharge(null,false);
 formulaHeld=null;stopDrift();spin=0;
 turnGesture={kind,ids,last:initial,time:performance.now(),velocity:0,...extra};
 if(kind==="touch")touchRotated=true;
 arena.classList.add("is-rotating");
 for(const id of ids){try{arena.setPointerCapture(id);}catch(_){}}
}
function updateTurn(value){
 const t=turnGesture;if(!t)return;
 const delta=t.kind==="touch"||t.mouseAngle?Math.atan2(Math.sin(value-t.last),Math.cos(value-t.last)):value-t.last;
 const now=performance.now(),dt=Math.max(.012,(now-t.time)/1000);
 rotation+=delta;
 t.velocity=Math.max(-10,Math.min(10,delta/dt));t.last=value;t.time=now;
 placeFormula();
}
function finishTurn(inertial=true){
 const t=turnGesture;if(!t)return;
 turnGesture=null;arena.classList.remove("is-rotating");
 spin=inertial&&performance.now()-t.time<160?t.velocity:0;
 if(t.kind==="touch")suppressTouchClickUntil=performance.now()+450;
 for(const id of t.ids){try{if(arena.hasPointerCapture(id))arena.releasePointerCapture(id);}catch(_){}}
 startDrift();
}
function touchGeometry(ids){
 const a=touchPoints.get(ids[0]),b=touchPoints.get(ids[1]),dx=b.x-a.x,dy=b.y-a.y;
 return {angle:Math.atan2(dy,dx),distance:Math.max(8,Math.hypot(dx,dy))};
}
function adjustZoom(value){
 const before=speedForSize();
 zoom=clamp(value,.42,2.4);
 const ratio=speedForSize()/before;vx*=ratio;vy*=ratio;
 placeFormula();
}
function pointerAngle(e,x,y){return Math.atan2(e.clientY-y,e.clientX-x);}
arena.addEventListener("wheel",e=>{
 if(opened||reduced.matches||turnGesture||charge||e.ctrlKey)return;
 e.preventDefault();
 const amount=e.deltaY*(e.deltaMode===1?16:e.deltaMode===2?arena.clientHeight:1);
 adjustZoom(rotationScale()*Math.exp(clamp(-amount*.0025,-.45,.45)));
 zoom=rotationScale();
},{passive:false});
arena.addEventListener("contextmenu",e=>{if(!opened&&!reduced.matches)e.preventDefault();});
arena.addEventListener("pointerdown",e=>{
 if(opened||reduced.matches)return;
 if(e.pointerType==="touch"){
  touchPoints.set(e.pointerId,{x:e.clientX,y:e.clientY});
  if(touchPoints.size===2&&!turnGesture){
   const ids=[...touchPoints.keys()],g=touchGeometry(ids);beginTurn("touch",ids,g.angle,{startZoom:rotationScale(),startDistance:g.distance});e.preventDefault();e.stopPropagation();
  }else if(turnGesture||touchRotated){e.preventDefault();e.stopPropagation();}
 }else if(e.button===2&&!turnGesture){
  const b=arena.getBoundingClientRect(),x=b.left+b.width/2+driftX,y=b.top+b.height/2+driftY;
  const mouseAngle=Math.hypot(e.clientX-x,e.clientY-y)>24;
  beginTurn("mouse",[e.pointerId],mouseAngle?pointerAngle(e,x,y):e.clientX*.016,{mouseAngle,x,y});e.preventDefault();e.stopPropagation();
 }
},true);
arena.addEventListener("pointermove",e=>{
 if(touchPoints.has(e.pointerId))touchPoints.set(e.pointerId,{x:e.clientX,y:e.clientY});
 const t=turnGesture;if(!t||!t.ids.includes(e.pointerId))return;
 if(t.kind==="touch"){
  const g=touchGeometry(t.ids);adjustZoom(t.startZoom*g.distance/t.startDistance);updateTurn(g.angle);
 }else updateTurn(t.mouseAngle?pointerAngle(e,t.x,t.y):e.clientX*.016);
 e.preventDefault();e.stopPropagation();
},true);
function releaseTurn(e){
 const wasTouch=touchPoints.has(e.pointerId);
 if(turnGesture&&turnGesture.ids.includes(e.pointerId)){
  e.preventDefault();e.stopPropagation();finishTurn(e.type==="pointerup");
 }
 if(wasTouch)touchPoints.delete(e.pointerId);
 if(wasTouch&&touchPoints.size===0&&touchRotated){touchRotated=false;suppressTouchClickUntil=performance.now()+450;}
}
window.addEventListener("pointerup",releaseTurn,true);
window.addEventListener("pointercancel",releaseTurn,true);
arena.addEventListener("lostpointercapture",e=>{if(e.target===arena&&turnGesture&&turnGesture.ids.includes(e.pointerId)&&!arena.hasPointerCapture(e.pointerId))finishTurn(false);});
function show(i){
 finishTurn(false);touchPoints.clear();touchRotated=false;suppressTouchClickUntil=0;endCharge(null,false);stopDrift(true);current=i;const p=pages[i];img.src=p.src;img.alt=p.alt;
 formula.style.setProperty("--formula-width",p.width+"px");formulaHeld=null;
 let angle=Math.random()*Math.PI*2;
 vx=48*Math.cos(angle);vy=48*Math.sin(angle);startDrift();
}
show(current);
for(const p of pages){const image=new Image();image.src=p.src;}
function drawStroke(stroke,target=ctx,w=canvas.clientWidth,h=canvas.clientHeight,scale=1){
 const ps=stroke.points;if(!ps.length)return;
 const width=(stroke.mode==="erase"?30:1.8)*scale;
 target.save();target.globalCompositeOperation=stroke.mode==="erase"?"destination-out":"source-over";
 target.strokeStyle="#292929";target.fillStyle="#292929";target.lineCap="round";target.lineJoin="round";target.lineWidth=width;
 target.beginPath();
 if(ps.length===1){target.arc(ps[0].x*w,ps[0].y*h,width/2,0,Math.PI*2);target.fill();}
 else {target.moveTo(ps[0].x*w,ps[0].y*h);for(let i=1;i<ps.length;i++)target.lineTo(ps[i].x*w,ps[i].y*h);target.stroke();}
 target.restore();
}
function resize(){
 if(board.hidden)return;
 const w=canvas.clientWidth,h=canvas.clientHeight,dpr=Math.min(window.devicePixelRatio||1,3);
 if(!w||!h)return;
 const dw=Math.round(w*dpr),dh=Math.round(h*dpr);
 if(canvas.width!==dw||canvas.height!==dh){canvas.width=dw;canvas.height=dh;}
 ctx.setTransform(dw/w,0,0,dh/h,0,0);
 ctx.clearRect(0,0,w,h);for(const stroke of strokes)drawStroke(stroke);
}
function resetProof(){
 if(anim){anim.cancel();anim=null;}
 if(proofAnim){proofAnim.cancel();proofAnim=null;}
 opened=false;sheets=[[]];sheet=0;strokes=sheets[0];active=null;chooseTool("pen");updateTools();
 board.hidden=true;paper.classList.remove("proof-active");
 formula.setAttribute("aria-expanded","false");formula.setAttribute("aria-label",zh?"試著證明此公式":"Try to prove this formula");
}
// A rotated rectangle's bounding box is not its unrotated visual size.
// Capture center, actual scale and angle before changing layout; FLIP back
// from that exact pose to the upright equation at the top of the proof.
function proofEntryFrames(from,to,startingRotation,startingWidth,startingHeight){
 const dx=from.left+from.width/2-to.left-to.width/2;
 const dy=from.top+from.height/2-to.top-to.height/2;
 const sx=startingWidth/to.width,sy=startingHeight/to.height;
 const angle=Math.atan2(Math.sin(startingRotation),Math.cos(startingRotation));
 return [
  {transform:"translate("+dx+"px,"+dy+"px) rotate("+angle+"rad) scale("+sx+","+sy+")"},
  {transform:"translate(0px,0px) rotate(0rad) scale(1,1)"}
 ];
}
formula.addEventListener("click",e=>{
 if(opened||turnGesture||touchRotated||(e.detail!==0&&performance.now()<suppressTouchClickUntil))return;
 opened=true;finishTurn(false);endCharge(null,false);
 const from=img.getBoundingClientRect(),startingRotation=rotation,startingScale=rotationScale();
 const startingWidth=img.offsetWidth*startingScale,startingHeight=img.offsetHeight*startingScale;
 stopDrift(true);
 paper.classList.add("proof-active");board.hidden=false;
 formula.setAttribute("aria-expanded","true");formula.setAttribute("aria-label",zh?"待證明的公式":"Formula to prove");
 const to=img.getBoundingClientRect();
 if(!reduced.matches&&startingWidth>0&&startingHeight>0&&to.width>0&&to.height>0){
  anim=img.animate(proofEntryFrames(from,to,startingRotation,startingWidth,startingHeight),
   {duration:430,easing:"cubic-bezier(.22,.75,.25,1)"});
  // Layout is already reserved, but the proof area appears toward the end
  // of the equation's movement, rather than popping in abruptly.
  proofAnim=board.animate([{opacity:0},{opacity:1}],{delay:240,duration:190,fill:"backwards",easing:"ease-out"});
 }
 resize();updateTools();
});
title.addEventListener("click",()=>{
 resetProof();
 show((current+1+Math.floor(Math.random()*(pages.length-1)))%pages.length);
});
const point=(e)=>{const b=canvas.getBoundingClientRect();return{x:Math.max(0,Math.min(1,(e.clientX-b.left)/b.width)),y:Math.max(0,Math.min(1,(e.clientY-b.top)/b.height))};};
canvas.addEventListener("pointerdown",e=>{
 if(board.hidden||active!==null||e.button!==0)return;
 e.preventDefault();canvas.focus({preventScroll:true});canvas.setPointerCapture(e.pointerId);active=e.pointerId;
 const stroke={mode:tool,points:[point(e)]};strokes.push(stroke);drawStroke(stroke);updateTools();
});
canvas.addEventListener("pointermove",e=>{
 if(active!==e.pointerId)return;
 e.preventDefault();const stroke=strokes[strokes.length-1];if(!stroke)return;
 const events=e.getCoalescedEvents?.()||[e];const ps=(events.length?events:[e]).map(point);
 drawStroke({mode:stroke.mode,points:[stroke.points[stroke.points.length-1],...ps]});stroke.points.push(...ps);
});
function end(e){
 if(e.pointerId!==active)return;
 active=null;if(canvas.hasPointerCapture(e.pointerId))canvas.releasePointerCapture(e.pointerId);
}
canvas.addEventListener("pointerup",end);canvas.addEventListener("pointercancel",end);canvas.addEventListener("lostpointercapture",end);
canvas.addEventListener("keydown",e=>{
 if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="z"){
  e.preventDefault();undoStroke();
 }
});
new ResizeObserver(resize).observe(canvas);

function pdfFromJpegs(images){
 const enc=new TextEncoder(),chunks=[],offsets=[0];let size=0;
 function put(value){const b=typeof value==="string"?enc.encode(value):value;chunks.push(b);size+=b.byteLength;}
 function obj(id,body){offsets[id]=size;put(id+" 0 obj\n");body();put("\nendobj\n");}
 put("%PDF-1.4\n");put(new Uint8Array([37,226,227,207,211,10]));
 obj(1,()=>put("<< /Type /Catalog /Pages 2 0 R >>"));
 obj(2,()=>put("<< /Type /Pages /Count "+images.length+" /Kids ["+images.map((_,i)=>(3+3*i)+" 0 R").join(" ")+"] >>"));
 images.forEach((image,i)=>{
  const page=3+3*i,content=page+1,picture=page+2,W=595.28,H=841.89;
  obj(page,()=>put("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 "+W+" "+H+"] /Resources << /XObject << /Im0 "+picture+" 0 R >> >> /Contents "+content+" 0 R >>"));
  const commands="q\n"+W+" 0 0 "+H+" 0 0 cm\n/Im0 Do\nQ\n";
  obj(content,()=>{put("<< /Length "+enc.encode(commands).length+" >>\nstream\n");put(commands);put("endstream");});
  obj(picture,()=>{put("<< /Type /XObject /Subtype /Image /Width "+image.width+" /Height "+image.height+" /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length "+image.bytes.length+" >>\nstream\n");put(image.bytes);put("\nendstream");});
 });
 const xref=size,total=3+3*images.length;
 put("xref\n0 "+total+"\n0000000000 65535 f \n");for(let i=1;i<total;i++)put(String(offsets[i]).padStart(10,"0")+" 00000 n \n");
 put("trailer\n<< /Size "+total+" /Root 1 0 R >>\nstartxref\n"+xref+"\n%%EOF\n");
 return new Blob(chunks,{type:"application/pdf"});
}
function jpegBytes(surface){
 const b64=surface.toDataURL("image/jpeg",.94).split(",")[1],raw=atob(b64),bytes=new Uint8Array(raw.length);
 for(let i=0;i<raw.length;i++)bytes[i]=raw.charCodeAt(i);
 return {bytes,width:surface.width,height:surface.height};
}
async function downloadProof(){
 if(!opened||exporting)return;
 exporting=true;updateTools();
 try{
  const snap=JSON.parse(JSON.stringify(sheets)),entry=pages[current],sw=canvas.clientWidth,sh=canvas.clientHeight;
  if(!sw||!sh)throw new Error("Proof area has no dimensions");
  const equation=new Image();equation.src=entry.src;await equation.decode();
  const W=1240,H=1754,margin=80;
  const result=snap.map((ops,i)=>{
   const page=document.createElement("canvas");page.width=W;page.height=H;const c=page.getContext("2d");
   c.fillStyle="#fafbf7";c.fillRect(0,0,W,H);
   c.strokeStyle="#edf0e8";c.lineWidth=1.25;
   for(let x=0;x<W;x+=48){c.beginPath();c.moveTo(x,0);c.lineTo(x,H);c.stroke();}
   for(let y=0;y<H;y+=48){c.beginPath();c.moveTo(0,y);c.lineTo(W,y);c.stroke();}
   c.fillStyle="#171717";c.fillRect(margin,margin,W-2*margin,8);
   c.font='bold 46px "Source Serif 4", Georgia, serif';c.textBaseline="top";c.fillText(zh?"一些數學":"Some Math",margin,margin+27);
   c.strokeStyle="#c3c8bd";c.lineWidth=2;c.beginPath();c.moveTo(margin,174);c.lineTo(W-margin,174);c.stroke();
   const ratio=equation.naturalWidth/equation.naturalHeight;
   const eqW=Math.min(W-2*margin,entry.width*2.25,240*ratio),eqH=eqW/ratio;
   c.drawImage(equation,(W-eqW)/2,205,eqW,eqH);
   const proofY=205+eqH+44;c.font='bold 34px "Source Serif 4", Georgia, serif';c.fillText("Proof.",margin,proofY);
   const top=proofY+58,availableH=H-top-125,scale=Math.min((W-2*margin)/sw,availableH/sh),w=Math.floor(sw*scale),h=Math.floor(sh*scale);
   const ink=document.createElement("canvas");ink.width=w;ink.height=h;const target=ink.getContext("2d");
   for(const op of ops)drawStroke(op,target,w,h,scale);
   c.drawImage(ink,margin,top);
   c.font='25px "Source Serif 4", Georgia, serif';c.textAlign="right";c.fillStyle="#555";c.fillText((i+1)+" / "+snap.length,W-margin,H-76);
   return jpegBytes(page);
  });
  const blob=pdfFromJpegs(result),url=URL.createObjectURL(blob),a=document.createElement("a");
  a.href=url;a.download="Some-Math-Proof.pdf";document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);
 }catch(error){console.error("Proof PDF export failed",error);window.alert(zh?"無法產生 PDF，請再試一次。":"Could not create the PDF. Please try again.");}
 finally{exporting=false;updateTools();}
}
download.addEventListener("click",downloadProof);

})();
