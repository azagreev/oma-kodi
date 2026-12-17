// node prototypes/red/landing/v2/qa-winter.cjs [--capture]
const assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
const {browser,local}=require('../../../../design/island/capture.cjs');

async function run(file) {
  const ctx=await browser({showScrollbars:true});
  try {
    const p=ctx.pages()[0], errors=[];
    p.setDefaultTimeout(15000);
    p.on('pageerror',e=>errors.push(e.message.slice(0,200)));
    await p.emulateMedia({reducedMotion:'reduce'});
    await p.goto(pathToFileURL(local('design/exports',file)).href+'#winter',{timeout:60000});
    const play=async selector=>{
      await p.waitForFunction(s=>{
        const v=document.querySelector(s);
        return !v.paused && v.currentTime>0 && v.readyState>=2 && v.videoWidth>0;
      },selector);
    };
    const go=async selector=>{
      await p.locator(selector).evaluate(el=>el.scrollIntoView({block:'center',behavior:'instant'}));
      // Only visible shots participate in the current season's layout.
      // qa.cjs separately decodes every image including hidden lazy assets.
      await p.locator(selector+' img:visible').evaluateAll(async imgs=>{
        let timer;
        try {
          await Promise.race([
            Promise.all(imgs.map(img=>{img.loading='eager';return img.decode()})),
            new Promise((_,reject)=>{timer=setTimeout(()=>reject(new Error('Image decode timed out')),15000)})
          ]);
        } finally {clearTimeout(timer)}
      });
      await p.evaluate(()=>document.fonts.ready.then(()=>true));
    };
    assert.equal(await p.locator('video').count(),6);
    assert(await p.locator('video').evaluateAll(vs=>vs.every(v=>v.paused&&!v.autoplay&&v.controls)));
    const main=file.endsWith('v2.html');
    for (const width of main ? [1440,390,320,768,1024] : [1440,390]) {
      await p.setViewportSize({width,height:width===390&&process.argv.includes('--capture')?1200:width<600?760:1000});
      const capture=async (name,selector)=>{
        if(!main||!process.argv.includes('--capture')||![1440,390].includes(width))return;
        const path=local('design/previews/v2/'+name+(width===390?'-390':'')+'.jpg');
        await p.locator(selector).screenshot({path,quality:90});
      };
      await go('.intro');
      assert(await p.locator('.dawn').isVisible());
      assert(!(await p.locator('.stones').isVisible()));
      if(width===1440)await capture('winter-dawn','.intro');
      await go('#birds');
      assert.equal(await p.getByRole('button',{name:/Зимняя запись.*кормушки/}).count(),1);
      await capture('feeder','#birds');
      for (const [id,seconds] of [['camera-modal',22],['fire-modal',15]]) {
        const video='#'+id+' video';
        await p.locator('[data-open="'+id+'"]').click();
        await play(video);
        if(id==='fire-modal')assert(await p.locator(video).evaluate(v=>!v.muted && v.volume>0));
        const info=await p.locator(video).evaluate(v=>({
          duration:Math.round(v.duration),ratio:v.videoWidth/v.videoHeight,
          fits:v.closest('dialog').scrollHeight<=v.closest('dialog').clientHeight+1
        }));
        assert.deepEqual(info,{duration:seconds,ratio:id==='fire-modal'?1:9/16,fits:true});
        if(id==='fire-modal'&&width===1440)await capture('sauna-fire','#fire-modal');
        await p.keyboard.press('Escape');
        await p.waitForFunction(s=>document.querySelector(s).paused,video);
      }
      await go('#crafts');
      const craft=p.locator('#crafts video');
      await craft.evaluate(async v=>{const img=new Image();img.src=v.poster;await img.decode()});
      if(width===1440)await capture('crafts','#crafts');
      await craft.evaluate(v=>v.play());
      await play('#crafts video');
      assert(await craft.evaluate(v=>v.duration>7.7 && v.duration<7.9 && v.videoWidth/v.videoHeight===1.5));
      await go('.winter-stills');
      const cat=p.locator('.winter-stills video');
      await cat.evaluate(async v=>{const img=new Image();img.src=v.poster;await img.decode()});
      await capture('winter-yard','.winter-stills');
      assert(await p.locator('.winter-stills img').evaluateAll(imgs=>imgs.length===2&&imgs.every(img=>
        Math.abs(img.width/img.height-img.naturalWidth/img.naturalHeight)<.005)));
      assert(await cat.evaluate(v=>v.paused));
      await cat.evaluate(v=>v.play());
      await play('.winter-stills video');
      assert(await craft.evaluate(v=>v.paused));
      assert(await cat.evaluate(v=>v.duration>7 && v.duration<7.5 && v.videoWidth/v.videoHeight===9/16));
      await p.locator('#winter-walk summary').click();
      await p.waitForFunction(()=>{const v=document.querySelector('.winter-stills video');return v.paused&&!v.ended},null,{timeout:1500});
      await p.locator('#winter-walk summary').click();
      await p.locator('#autumn-cat summary').click();
      await go('#autumn-cat');
      const autumn=p.locator('#autumn-cat video');
      await autumn.evaluate(async v=>{const img=new Image();img.src=v.poster;await img.decode()});
      await capture('autumn-cat','#autumn-cat');
      assert(await autumn.evaluate(v=>v.paused));
      await autumn.evaluate(v=>v.play());
      await play('#autumn-cat video');
      assert(await autumn.evaluate(v=>v.duration>6.3 && v.duration<6.4 && v.videoWidth===720 && v.videoHeight===540));
      await p.locator('#autumn-cat summary').click();
      await p.waitForFunction(()=>{const v=document.querySelector('#autumn-cat video');return v.paused&&!v.ended},null,{timeout:1500});
      assert(await p.evaluate(()=>document.documentElement.scrollWidth===document.documentElement.clientWidth),'overflow '+width);
    }
    for (const season of ['spring','summer','autumn']) {
      await p.locator('[data-season-key="'+season+'"]').click();
      assert.equal(await p.getByRole('button',{name:/Зимняя запись.*кормушки/}).count(),1);
      assert(!(await p.locator('.dawn').isVisible()));
      assert(!(await p.locator('.winter-stills').isVisible()));
      assert.equal(await p.locator('.stones').isVisible(),['summer','autumn'].includes(season));
      assert.equal(await p.locator('.stone-pair').isVisible(),season==='autumn');
      assert.equal(await p.locator('.stone-macro').isVisible(),season==='summer');
      assert.equal(await p.locator('.orchard').isVisible(),season==='summer');
      assert.equal(await p.locator('#valaam .lake').isVisible(),season==='summer');
      assert.equal(await p.locator('.nearby').isVisible(),season==='summer');
    }
    for(const width of [1440,390,320]) {
      await p.setViewportSize({width,height:process.argv.includes('--capture')?1540:1100});
      await go('.stones');
      assert(await p.locator('.stone-pair img').evaluateAll(imgs=>{
        if(imgs.length!==2 || imgs.some(img=>!img.naturalWidth))return false;
        const [wide,close]=imgs.map(img=>img.getBoundingClientRect());
        return innerWidth>680 ? close.left>wide.right && Math.abs(close.bottom-wide.bottom)<2
          : close.top>wide.bottom && close.height>=close.width*1.49;
      }));
      if(main && process.argv.includes('--capture') && width!==320){
        const path=local('design/previews/v2/autumn-stones'+(width===390?'-390':'')+'.jpg');
        await p.locator('.stones').screenshot({path,quality:92});
      }
      await p.locator('.stones summary').click();
      assert(await p.locator('.stones p').first().isVisible());
      assert(await p.evaluate(()=>document.documentElement.scrollWidth===document.documentElement.clientWidth));
      await p.locator('.stones summary').click();
      await p.locator('#by-train summary').click();
      await go('#by-train .travel-pair');
      assert.equal(await p.locator('#by-train img').count(),5);
      assert.match(await p.locator('.train-water figcaption').innerText(),/накипело/);
      assert(await p.locator('.railway-trip img').evaluateAll(imgs=>{
        const [engine,car,berries]=imgs.map(i=>i.getBoundingClientRect());
        return (innerWidth<=680 ? engine.bottom<car.top : engine.right<car.left && Math.abs(engine.bottom-car.bottom)<2) &&
          car.right<berries.left && [car,berries].every(r=>Math.abs(r.width/r.height-759/1661)<.005);
      }));
      assert.match(await p.locator('.train-sign figcaption').innerText(),/Особенно обратного/);
      assert(await p.locator('.train-sign img').evaluate(img=>{
        const ratio=(img.width/img.height)/(img.naturalWidth/img.naturalHeight);
        return ratio>=.55 && ratio<=3 && document.documentElement.scrollWidth===document.documentElement.clientWidth;
      }));
      if(main && process.argv.includes('--capture') && width!==320){
        const path=local('design/previews/v2/ruskeala'+(width===390?'-390':'')+'.jpg');
        await p.locator('#by-train .travel-pair').screenshot({path,quality:92});
      }
      await p.locator('#by-train summary').click();
      await p.locator('#moroznaya summary').click();
      await go('.frost');
      assert.equal(await p.locator('.frost img:visible').count(),2);
      assert.equal(await p.locator('.frost a').getAttribute('href'),'https://yandex.ru/maps/org/ekspozitsiya_poyezd_deda_moroza/79638637561/');
      assert(await p.locator('.frost img').evaluateAll(imgs=>imgs.every(i=>i.naturalWidth&&Math.abs(i.width/i.height-935/1661)<.01)
        && document.documentElement.scrollWidth===document.documentElement.clientWidth));
      if(main && process.argv.includes('--capture') && width!==320){
        const path=local('design/previews/v2/moroznaya'+(width===390?'-390':'')+'.jpg');
        await p.locator('.frost').screenshot({path,quality:92});
      }
      await p.locator('#moroznaya summary').click();
    }
    await p.locator('[data-season-key="summer"]').click();
    for (const width of [1440,768,390,320]) {
      await p.setViewportSize({width,height:process.argv.includes('--capture')?1700:850});
      await p.locator('#events summary').click();
      for (const [name,selector] of [['nearby','.nearby'],['orchard','.orchard'],['summer-stones','.stones'],['trail','.trail']]){
        await go(selector);
        assert(await p.locator(selector+' img:visible').evaluateAll(imgs=>imgs.length>0&&imgs.every(i=>i.naturalWidth&&i.width>0)));
        if(main && process.argv.includes('--capture') && [1440,390].includes(width)){
          const path=local('design/previews/v2/'+name+(width===390?'-390':'')+'.jpg');
          await p.locator(selector).screenshot({path,quality:92});
        }
      }
      assert(await p.locator('.trail img').evaluateAll(imgs=>{
        const [forest,dog]=imgs.map(i=>i.getBoundingClientRect());
        return imgs.length===2 && (innerWidth<=680 ? dog.top>forest.bottom :
          dog.left>forest.right && Math.abs(dog.bottom-forest.bottom)<2);
      }));
      await p.locator('#events summary').click();
      await go('#station');
      assert(await p.locator('#station img').evaluate(i=>i.naturalWidth===420 && i.width<=420 && i.width>0));
      if(main && process.argv.includes('--capture') && [1440,390].includes(width)){
        const path=local('design/previews/v2/station'+(width===390?'-390':'')+'.jpg');
        await p.locator('#station').screenshot({path,quality:92});
      }
      await go('#valaam');
      assert(await p.locator('#valaam img').evaluateAll(imgs=>{
        const [lake,shore,water,hill,cat]=imgs.map(i=>i.getBoundingClientRect());
        return imgs.length===5 && lake.bottom<shore.top && lake.width>innerWidth*.8 &&
          Math.abs(shore.width/shore.height-.75)<.005 && Math.abs(water.width/water.height-759/1661)<.005 &&
          water.left>shore.right && cat.top>hill.bottom &&
          (innerWidth<=680 ? hill.top>water.bottom : hill.left>water.right) &&
          document.documentElement.scrollWidth===document.documentElement.clientWidth;
      }));
      if(main && process.argv.includes('--capture') && [1440,390].includes(width)){
        const path=local('design/previews/v2/valaam'+(width===390?'-390':'')+'.jpg');
        await p.locator('#valaam').screenshot({path,quality:92});
      }
    }
    assert.deepEqual(errors,[]);
    console.log('PASS',file,'seasonal photos, six players, close, Valaam, travel and stones');
  } finally {await ctx.close()}
}
(async()=>{for(const file of ['Oma-Kodi-v2.html','Oma-Kodi-v2/index.html'])await run(file)})()
  .catch(e=>{console.error(String(e.stack||e).slice(0,650));process.exitCode=1});
