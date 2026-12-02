const {chromium} = require('playwright');
const root = process.argv[2];
const studio = process.argv[3];
const axePath = process.argv[4];
const {readFileSync} = require("node:fs");
const {createHash} = require("node:crypto");
if (!process.env.DBB_VISUAL_DEMO_SECRET
    || createHash("sha256").update(readFileSync(axePath)).digest("hex")
        !== "880970c081707360e64f34cea25ff91892f5bc95675b0776925b9709dd8a68bb") {
 throw new Error("Use the matching local axe-core 4.10.3 bundle and a synthetic Studio secret.");
}
for (const url of [root, studio]) {
 const parsed = new URL(url);
 if (parsed.protocol !== "http:" || parsed.hostname !== "127.0.0.1") throw new Error("Use loopback fixture URLs.");
}
let failures = 0;
async function assess(page,label) {
 await page.addScriptTag({path:axePath});
 const results=await page.evaluate(async()=>axe.run({
    runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}
 }));
 failures += results.violations.length;
 console.log(JSON.stringify({label, passes:results.passes.length, violations:results.violations.map(
    rule=>[rule.id,rule.nodes.map(node=>node.target.join(' '))])}));
}
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox']});
 try {
  const context=await browser.newContext({bypassCSP:true,viewport:{width:390,height:844}});
  const page=await context.newPage();
  await page.goto(root);
  await page.getByRole('button',{name:'Reject optional'}).click();
  await assess(page,'public home');
  for (const path of ['/blog/','/about/','/dimensions/cloud-enterprise-services/','/blog/2026/11/28/introduction-to-xerox-workplace-cloud/']) {
   await page.goto(root+path);
   await assess(page,path);
  }
  await page.goto(studio);
  await page.getByLabel('Owner access secret').fill(process.env.DBB_VISUAL_DEMO_SECRET);
  await page.getByRole('button',{name:'Sign in',exact:true}).click();
  await page.getByRole('heading',{name:'Recent drafts'}).waitFor();
  await assess(page,'studio dashboard');
  await page.getByRole('button',{name:'Draft Articles',exact:true}).click();
  await page.getByRole('button',{name:'Visual editing',exact:true}).click();
  await page.getByRole('textbox',{name:'Visual article content'}).waitFor();
  await assess(page,'studio visual editor');
 } finally {await browser.close();}
 if (failures) process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
