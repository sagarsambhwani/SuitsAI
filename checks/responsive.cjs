const {chromium}=require("playwright-core");
const assert=require("node:assert/strict");
(async()=>{
  const browser=await chromium.launch({channel:"chrome",headless:true});
  try{
    const page=await browser.newPage();
    page.setDefaultTimeout(4000);
    await page.goto(process.argv[2]||"http://127.0.0.1:17482/");
    await page.click("#run");
    await page.click("#skip");
    await page.waitForSelector(".reading");
    for(const [width,height] of [[2560,1080],[1920,900],[1536,690],[1280,580],[1024,500],[860,480],[768,540],[761,460],[720,420],[390,680],[320,480],[568,320],[320,400]]){
      await page.setViewportSize({width,height});
      for(const end of [false,true]){
        const bounds=await page.evaluate(end=>{
          const el=s=>document.querySelector(s);
          const rect=s=>el(s).getBoundingClientRect();
          const area=el(".reading");
          area.scrollTop=end?area.scrollHeight:0;
          el("#list").scrollTop=end?el("#list").scrollHeight:0;
          const b=rect("#review");
          const hit=document.elementFromPoint(b.x+b.width/2,b.y+b.height/2);
          return {visible:b.bottom<=innerHeight && b.top>=0 && b.right<=innerWidth && el("#review").contains(hit),
            sidebar:innerWidth<=760 || Math.abs(rect("aside").bottom-innerHeight)<1,
            vertical:document.documentElement.scrollHeight<=innerHeight,
            horizontal:document.documentElement.scrollWidth<=innerWidth&&area.scrollWidth<=area.clientWidth,
            readable:area.clientHeight>90 && (!end || rect(".next").bottom<=rect(".actions").top+1)};
        },end);
        assert.ok(Object.values(bounds).every(Boolean),JSON.stringify({width,height,end,bounds}));
      }
      if([1536,390,768].includes(width))await page.screenshot({path:"downloads/review-"+width+".png"});
      if(width<=760)await page.click("#collapse");
      await page.locator(".item").last().click();
      assert.ok(await page.isVisible("#review"));
      assert.equal(await page.locator(".reading").evaluate(el=>el.scrollTop),0);
      await page.click("#review");
      await page.keyboard.press("Escape");
      console.log(width,height,"ok");
    }
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
