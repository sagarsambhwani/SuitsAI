const {chromium}=require("playwright-core"),assert=require("node:assert/strict");
const path=require("path");
(async()=>{
const browser=await chromium.launch({channel:"chrome",headless:true});
try{
for(const width of [1440,390,768,320]){
  const page=await browser.newPage({viewport:{width,height:940},deviceScaleFactor:1});
  const errors=[];
  page.on("pageerror",e=>errors.push(e.message));
  page.setDefaultTimeout(5000);
  const click=s=>page.locator(s).click();
  const text=s=>page.locator(s).textContent();
  const screen=async name=>page.screenshot({path:path.join("downloads",name+width+".png"),fullPage:true});
  const fits=async()=>assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),"overflow "+width);
  await page.goto(process.argv[2]||"http://127.0.0.1:17482/");
  await page.waitForSelector("#run:enabled");
  await page.locator("#hub img").evaluate(img=>img.decode());
  await fits();await screen("workspace");
  assert.equal(await page.locator("#edges path").count(),4);
  await click("#rule .preview >> nth=0");
  assert.match(await text("#body"),/Page 4/);
  await click("#close");
  await page.locator("#workspace").focus();
  await page.evaluate(()=>document.activeElement.blur());
  const start=Date.now();
  await page.keyboard.press("Enter");
  if(width!==1440)await click("#skip");else await screen("loading");
  await page.waitForSelector("#detail h1");
  const elapsed=Date.now()-start;
  console.log(width,"replay ms",elapsed);
  assert.ok(width===1440 ? elapsed>=2950 && elapsed<3700 : elapsed<2000);
  assert.equal(await text("#count"),"8");
  await screen("result");
  for(let i=0;i<8;i++){
    await fits();
    await click('[data-source="1"]');await click("#close");
    await click("#scope");await page.keyboard.press("Escape");
    await click("#review");
    if(await page.locator(".badge.missing").count())assert.equal(await page.locator("#choice option").count(),3);
    await page.selectOption("#choice","Request evidence");await page.fill("#note","<b>Test</b>");await click("button[type=submit]");
    if(i<7)await click("#next");
  }
  await click("#log");assert.equal(await page.locator(".record").count(),8);
  assert.equal(await text(".record p >> nth=0"),"<b>Test</b>");
  await click("#new");await click("#again");
  await click("#simulate");await click("#run");await click("#skip");
  assert.equal(await text("#count"),"4");
  assert.equal(await text("#progress"),"0 of 4");
  await click("#new");
  for(const id of ["union","indusind"]) await click('[data-remove="'+id+'"]');
  assert.ok(await page.isDisabled("#run"));
  await click("#bank .add");await click('[data-pick="chase"]');
  assert.ok(await page.isDisabled("#run"));
  await click("#rule .add");await click('[data-pick="1005"]');
  assert.match(await text("#coverage"),/1 of 3/);
  await fits();
  await page.emulateMedia({reducedMotion:"reduce"});
  await click("#run");
  await page.waitForTimeout(450);
  assert.ok(await page.isVisible("#stage"));
  assert.equal(await page.locator("#hub img").evaluate(el=>getComputedStyle(el).animationName),"none");
  assert.ok((await page.locator("#stage").boundingBox()).y<940);
  await page.waitForSelector("#detail h1");
  assert.equal(await text("#count"),"2");
  await click("#new");await click("#bank .add");await click('[data-pick="bofa"]');
  await click("#rule .add");await click('[data-pick="1026"]');
  await fits();await click("#run");await click("#skip");assert.equal(await text("#count"),"4");
  assert.deepEqual(errors,[]);console.log(width,"ok");await page.close();
}
}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
