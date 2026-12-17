const {browser,local}=require('../../../../design/island/capture.cjs');
const assert=require('node:assert/strict'),{pathToFileURL}=require('node:url');
const fs=require('node:fs');
const {createHash}=require('node:crypto');
const builds={
 standalone:'design/exports/Oma-Kodi-v2.html',
 staged:'design/exports/Oma-Kodi-v2/index.html'
};

function qaTarget(requested=builds.staged){
 const file=local(requested);
 const buildType=Object.keys(builds).find(key=>local(builds[key])===file);
 assert(buildType,'Ожидается автономный HTML V2 или index.html каталога V2');
 const sha256=createHash('sha256').update(fs.readFileSync(file)).digest('hex');
 return {file,out:local('build/landing-v2/qa',buildType),metadata:{input:builds[buildType],buildType,sha256}};
}

async function run(input){
 const {file,out,metadata}=qaTarget(input);
 fs.mkdirSync(out,{recursive:true});
 const ctx=await browser();
 try{
 const p=ctx.pages()[0],errors=[],remote=[],layout=[];
 p.on('pageerror',e=>errors.push(String(e).slice(0,200)));
 p.on('request',req=>{if(/^https?:/.test(req.url()))remote.push(req.url().slice(0,100))});
 await p.emulateMedia({reducedMotion:'reduce'});
 p.setDefaultTimeout(20000);
 await p.setViewportSize({width:1440,height:900});
 await p.goto(pathToFileURL(file).href,{timeout:60000});
 await p.evaluate(()=>document.fonts.ready);
 const jump=async(sel)=>{await p.locator(sel).first().evaluate(el=>el.scrollIntoView({behavior:'instant'}));await p.waitForTimeout(140)};
 const snap=async(name)=>{await p.screenshot({path:local(out,name+'.jpg'),quality:83,timeout:30000})};
 const theme=async v=>{await p.locator('[data-season-key="'+v+'"]').click();await p.locator('[data-scene="'+v+'"] img').evaluate(img=>img.decode())};
 const album=async()=>{
   await jump('#album');
   assert(await p.locator('.book figcaption').evaluateAll(captions=>captions.length===2&&captions.every(c=>{
     const r=c.getBoundingClientRect();
     return [.1,.5,.9].every(f=>document.elementFromPoint(r.left+r.width*f,r.top+r.height/2)?.closest('.book')===c.parentElement);
   })));
 };
 const winter=async tag=>{
   await theme('winter');await jump('#home');await snap('winter'+tag);
   await p.locator('.credit').click();
   const v=p.locator('.film video');
   assert(await v.isVisible());
   assert(await v.evaluate(video=>video.paused));
   await snap('winter-walk'+tag);
   for(const time of [7.5,11.6,21.75]){
     await p.locator('[data-start="'+time+'"]').click();
     await p.waitForFunction(t=>{const v=document.querySelector('.film video');return !v.seeking&&!v.paused&&v.readyState>=2&&v.currentTime>=t&&v.currentTime<t+2},time);
     await v.evaluate(video=>video.pause());
   }
   assert(await v.evaluate(video=>video.duration>29&&video.duration<33&&video.videoWidth===1280));
   await snap('winter-child'+tag);await jump('#home');
 };
 const check=async (w,h)=>{
   await p.setViewportSize({width:w,height:h});
   await p.evaluate(()=>window.scrollTo(0,0));await p.waitForTimeout(190);
   const item=await p.evaluate(()=>{
     const dim=el=>el.getBoundingClientRect();
     const overlap=(a,b)=>{a=dim(document.querySelector(a));b=dim(document.querySelector(b));return a.left<b.right&&a.top<b.bottom&&a.right>b.left&&a.bottom>b.top};
     return {w:innerWidth,overflow:document.documentElement.scrollWidth-innerWidth,clipped:[...document.querySelectorAll('button,a,summary,.bk-panel,h2,.mast-row,.guide,.bk-options label,.hero-base')].filter(el=>el.clientWidth>0&&el.scrollWidth>el.clientWidth+2).map(el=>el.innerText.slice(0,24)).slice(0,16),overlap:overlap('.where','.hero-jay')||overlap('.hero-jay','h1')||overlap('.hero-jay','.actions'),minDay:Math.round(dim(document.querySelector('.bk-day')).width)}
   });
   layout.push(item);console.log(JSON.stringify(item));
 };
 assert.deepEqual(await p.evaluate(()=>Array.from(document.querySelectorAll('[id]')).filter(e=>e!==document.getElementById(e.id)).map(e=>e.id)),[]);
 await check(1440,900);
 await snap('summer');await p.locator('.credit').click();await snap('panorama');await p.keyboard.press('Escape');
 await theme('spring');await snap('spring');
 await winter('');
 await theme('autumn');await snap('autumn');
 await p.locator('.credit').click();
 assert(await p.locator('#bay img').isVisible());
 await jump('#bay');await snap('bay');
 await jump('#paaso');await snap('paaso');
 await p.locator('#paaso-next').click();assert(await p.locator('#paaso img').last().isVisible());
 await p.locator('#paaso img').last().evaluate(img=>img.decode());
 await snap('valley');await p.locator('#paaso-next').click();
 await jump('#rest');await snap('breakfast');
 await jump('#ideas');await snap('ideas');
 await p.locator('[data-theme=nature]').click();await jump('.plan-select');await snap('forest');
 await jump('#birds');await snap('birds');await p.locator('[data-open="camera-modal"]').click();await p.keyboard.press('Escape');
 await jump('#house');await snap('house');
 await jump('.compare-row');await snap('compare');
 const range=p.locator('.split input');await range.focus();await range.press('ArrowRight');assert(Number(await range.inputValue())>50);
 await jump('#house-tour');await p.frameLocator('#house-tour iframe').locator('.rooms a').first().waitFor();await snap('tour');
 await jump('.service-area');await snap('services');
 await jump('#story');await snap('story');
 await jump('#host');await snap('host');
 await album();await snap('album');
 await jump('#faq');await p.locator('#bath-rules summary').click();await snap('faq');
 await jump('#request');await snap('booking');await jump('.bk-layout');await snap('calendar');
 await jump('#island-map');await p.frameLocator('#island-map iframe').locator('#map canvas').first().waitFor();await p.waitForTimeout(1500);await snap('map');
 const checkMap=async()=>{
   const map=p.frameLocator('#island-map iframe');
   await map.locator('.pin.home').waitFor({state:'visible'});
   const ok=await map.locator('.pin.home').evaluate(el=>{
     const r=el.getBoundingClientRect();
     const frame=document.querySelector('.world').getBoundingClientRect();
     return r.x>=frame.x && r.right<=frame.right && r.y>=frame.y && r.bottom<=frame.bottom &&
       ['.views','.tools','.credits'].every(sel=>{
         const b=document.querySelector(sel).getBoundingClientRect();
         return b.right<r.left||b.left>r.right||b.bottom<r.top||b.top>r.bottom;
       });
   });
   assert(ok,'Home marker at '+p.viewportSize().width);
 };
 await checkMap();
 await jump('#home');
 for(const [w,h] of [[1280,720],[1024,768],[768,1024],[390,844],[360,800],[320,640]]){
   await check(w,h);await snap('top-'+w);
   if(w===390){
     await theme('autumn');await jump('#bay');await snap('bay-390');await jump('.bath');await snap('bath-390');
     await jump('#home');await winter('-390');
     await theme('summer');await snap('summer-390');
     await p.locator('.hamburger').click();assert(await p.locator('#site-menu:modal').isVisible());await snap('menu-390');await p.keyboard.press('Escape');
     assert(!(await p.locator('#site-menu').isVisible()));
     await p.locator('.hamburger').click();await p.locator('.drawer a[href="#album"]').click();
     assert((await p.evaluate(()=>location.hash))==='#album');
     await album();
     for(const [name,sel] of [['album','#album'],['calendar','.bk-layout'],['map','#island-map'],['tour','#house-tour'],['guide','.plan-select']]){
       await jump(sel);await snap(name+'-390');
       if(name==='map')await checkMap();
     }
   }
   if(w===320){await jump('.bk-layout');await snap('calendar-320');await jump('#island-map');await snap('map-320');await checkMap()}
 }
 const missing=await p.evaluate(()=>Array.from(document.querySelectorAll('a[href^="#"]')).filter(a=>!document.getElementById(a.hash.slice(1))).map(a=>a.hash));
 // Also check the images in collapsed sections and inactive seasons.
 const broken=await p.evaluate(async()=>{
   const images=Array.from(document.images);
   for(const img of images)img.loading='eager';
   return (await Promise.all(images.map(async img=>{
     let timer;
     try{
       await Promise.race([img.decode(),new Promise((_,reject)=>{timer=setTimeout(reject,15000)})]);
       return null;
     }catch{return img.alt||'image without alt'}
     finally{clearTimeout(timer)}
   }))).filter(Boolean);
 });
 assert.equal(qaTarget(input).metadata.sha256,metadata.sha256,'Входной HTML изменился во время проверки');
 const results={...metadata,layout,missing,broken,errors,remote};
 fs.writeFileSync(local(out,'layout.json'),JSON.stringify(results,null,2));
 console.log({missing,broken,errors,remote});
 assert(![...missing,...broken,...errors,...remote].length);
 assert(layout.every(r=>!r.overflow&&!r.overlap));
 }finally{await ctx.close()}
}
module.exports={qaTarget};
if(require.main===module)run(process.argv[2]).catch(e=>{console.error(String(e).slice(0,600),e.stack?.split('\n').slice(-2));process.exitCode=1});
