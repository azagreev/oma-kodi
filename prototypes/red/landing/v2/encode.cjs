// Encode the web versions at original aspect ratio. Archive inputs stay intact.
const {browser,local}=require('../../../../design/island/capture.cjs');
const {pathToFileURL}=require('node:url');
const fs=require('node:fs');
const {createHash}=require('node:crypto');
async function run(){
 const ctx=await browser();
 try{
  const p=ctx.pages()[0],out=local('build/landing-v2/web');
  fs.mkdirSync(out,{recursive:true});
  const png=['house-panorama','ranetki','ranetki-dew','author-cat','host-trail','mushrooms','berries',
             'author-sled','author-sled-cat','author-dawn','author-stone-close','author-clear-water','author-trail-dog',
             'author-antiscale','author-carriage','author-carriage-berries','author-moroznaya','author-frost-train',
             'author-sortavala-station'];
  const jpg=['author-bay','author-sauna','author-house','author-paaso','author-paaso-pine','author-reading',
             'seasons/author-autumn','author-stones','author-ruskeala','author-sortavala-train',
             'author-valaam','author-valaam-cat','author-valaam-lake','author-valaam-shore','author-nearby',
             'author-orchard','author-trail','author-stones-summer'];
  for(const name of [...png,...jpg]){
   const file=local('assets/photos/'+name+(png.includes(name)?'.png':'.jpg'));
   const key=createHash('sha256').update(fs.readFileSync(file)).digest('hex');
   await p.goto(pathToFileURL(file).href);
   const payload=await p.evaluate(async width=>{
    const img=document.images[0];await img.decode();
    const c=document.createElement('canvas');
    c.width=Math.min(img.naturalWidth,width);
    c.height=Math.round(img.naturalHeight*c.width/img.naturalWidth);
    const render=c.getContext('2d');
    render.imageSmoothingQuality='high';
    render.drawImage(img,0,0,c.width,c.height);
    return c.toDataURL('image/webp',.89);
   },name==='author-sortavala-station'?420:name==='house-panorama'?3201:
     name.includes('autumn')||['author-valaam-lake','author-orchard'].includes(name)?2560:
     ['berries','mushrooms','author-reading'].includes(name)?960:1920);
   if(!payload.startsWith('data:image/webp;base64,'))throw Error(name);
   const bytes=Buffer.from(payload.split(',')[1],'base64');
   fs.writeFileSync(local(out,key+'.webp'),bytes);
   console.log(name,bytes.length);
  }
 }finally{await ctx.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1});
