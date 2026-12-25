const {chromium}=require("playwright-core"),assert=require("node:assert/strict");
(async()=>{
const browser=await chromium.launch({channel:'chrome',headless:true});
try{
for(const width of [1440,390,768,320]){
const page=await browser.newPage({viewport:{width,height:940},deviceScaleFactor:1});
const errors=[];
page.on("pageerror",e=>errors.push(e.message));
await page.goto(process.argv[2]||require('url').pathToFileURL(require('path').resolve('demo/index.html')).href);
page.setDefaultTimeout(3500);
const click=s=>page.locator(s).click();
await page.screenshot({path:require('path').join(require('os').tmpdir(),'suits-preview-'+width+'.png'),fullPage:true});
for(let i=0;i<5;i++){
assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true,'overflow '+width+' '+i);
await click('[data-source="0"]'); await click('#close');await click('#scope');await page.keyboard.press('Escape');
await click('#review');
if([1,4].includes(i))assert.equal(await page.locator('#choice option').count(),3);
await page.selectOption('#choice','Request evidence');await page.fill('#note','<b>Test</b>');await click('button[type=submit]');
if(i<4)await click('#next');
}
await click('#log');assert.equal(await page.locator('.record').count(),5);
assert.equal(await page.locator('.record p').first().textContent(),'<b>Test</b>');
await click('#queue');if(width<761)await click('#collapse');
await click('#filters button:nth-child(2)');await click('#all');
await click('#reset');await click('#confirm');assert.equal(await page.locator('#progress').textContent(),'0 of 5');
assert.deepEqual(errors,[]);console.log(width,'ok');await page.close()
}
}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})

