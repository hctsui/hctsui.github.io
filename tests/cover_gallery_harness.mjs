import fs from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";

const script=fs.readFileSync('assets/script.js','utf8');
function select(random){
  const attrs=new Map([['src','first.webp'],['alt','First'],['srcset','first.webp 1x'],['sizes','100vw']]);
  const caption={textContent:'First place'};
  const figure={dataset:{coverGallery:JSON.stringify([
    {src:'second.webp',fallback:'second.jpg',alt:'Second',caption:'Second place',position:'center top'},
    {src:'third.webp',fallback:'',alt:'Third',caption:'Third place',position:'center bottom'}
  ])},querySelector:()=>caption};
  const listeners={};
  const image={dataset:{photoCandidates:'first.webp|first.jpg'},style:{objectPosition:'center center'},
    getAttribute:k=>attrs.get(k)||null,setAttribute:(k,v)=>attrs.set(k,v),removeAttribute:k=>attrs.delete(k),
    get src(){return attrs.get('src')},set src(v){attrs.set('src',v)},
    get alt(){return attrs.get('alt')},set alt(v){attrs.set('alt',v)},
    closest:()=>figure,addEventListener:(k,v)=>listeners[k]=v};
  const document={addEventListener:()=>{},querySelectorAll:s=>s==="img[data-photo-candidates]"?[image]:[]};
  const math=Object.create(Math);math.random=()=>random;
  vm.runInNewContext(script,{document,Math:math});
  return {image,caption,fail:()=>listeners.error()};
}
let s=select(0);assert.equal(s.image.src,'first.webp');assert.equal(s.caption.textContent,'First place');
s=select(.4);assert.equal(s.image.src,'second.webp');assert.equal(s.caption.textContent,'Second place');
assert.equal(s.image.alt,'Second');assert(!s.image.getAttribute('srcset'));assert.equal(s.image.style.objectPosition,'center top');
s.fail();assert.equal(s.image.src,'second.jpg');assert.equal(s.caption.textContent,'Second place');
s.fail();assert.equal(s.image.src,'first.webp');assert.equal(s.caption.textContent,'First place');assert.equal(s.image.getAttribute('srcset'),'first.webp 1x');
s=select(.99);assert.equal(s.image.src,'third.webp');assert.equal(s.caption.textContent,'Third place');
s.fail();assert.equal(s.image.src,'first.webp');assert.equal(s.caption.textContent,'First place');

// Run the actual CMS normalizer (without initializing its DOM components).
const admin=fs.readFileSync('admin/site-settings.js','utf8');
const cut=admin.indexOf('  installStyles();installPanel();');
assert(cut>=0);
const context={window:{},structuredClone};
vm.runInNewContext(admin.slice(0,cut)+'\nwindow.testNormalize=normalize;\n})();',context);
const normalize=context.window.testNormalize, data=JSON.parse(fs.readFileSync('content/site.json','utf8'));
const base=normalize(data.settings,data);
assert(Array.isArray(base.general.cover.gallery));
const mixed=structuredClone(data.settings);
mixed.general.cover.gallery=[{image:'assets/images/test-cover.webp',fallback:'',caption:{en:'Place · 2026',zh:'地點，2026 年'},alt:{en:'Photo',zh:'照片'},object_position:'center top'}];
const out=normalize(mixed,data).general.cover.gallery[0];
assert.equal(out.image,'assets/images/test-cover.webp');assert.equal(out.caption.en,'Place · 2026');assert.equal(out.caption.zh,'地點，2026 年');assert.equal(out.object_position,'center top');
console.log('Gallery selection, matching captions, fallback, and admin data normalization verified');
