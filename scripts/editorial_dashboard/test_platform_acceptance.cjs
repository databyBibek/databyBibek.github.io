const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const {mkdirSync} = require('node:fs');
const {join} = require('node:path');
const [site, output, ...studios] = process.argv.slice(2);
if (studios.length !== 3 || !process.env.DBB_VISUAL_DEMO_SECRET) {
 throw new Error('Pass public URL, screenshot directory and three fresh Studio URLs. Set DBB_VISUAL_DEMO_SECRET.');
}
for (const url of [site, ...studios]) {
 const parsed = new URL(url);
 assert.equal(parsed.protocol, 'http:');
 assert.equal(parsed.hostname, '127.0.0.1');
}
mkdirSync(output, {recursive:true});
(async () => {
 const browser = await chromium.launch({executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox']});
 try {
  for (const [name,width,height] of [['desktop',1440,1024],['tablet',820,1180],['mobile',390,844]]) {
   const studio = studios.shift();
   const page = await browser.newPage({viewport:{width,height}, reducedMotion:'reduce'});
   page.setDefaultTimeout(8000);
   await page.goto(site+'/blog/#learning-paths');
   await page.getByRole('button',{name:'Reject optional'}).click();
   const dimension = page.getByLabel('Topic',{exact:true});
   await dimension.selectOption('network-engineering');
   await page.getByRole('status').getByText('No articles match your search.').waitFor();
   await dimension.selectOption('cloud-enterprise-services');
   await page.getByRole('status').getByText('Articles found.',{exact:true}).waitFor();
   await page.locator('#network-foundations li').nth(2).waitFor();
   await page.locator('#enterprise-printing li').nth(1).waitFor();
   await page.locator('#learning-paths').screenshot({path:join(output, 'learning-paths-'+name+'.png')});
   await page.getByRole('link',{name:'Introduction to Xerox Workplace Cloud',exact:true}).click();
   await page.getByRole('link',{name:'Enterprise printing learning path'}).waitFor();
   assert.equal((await page.request.get(studio+'/api/studio-activity')).status(),401);
   assert.equal((await page.request.get(studio+'/api/offline-queue')).status(),401);
   await page.goto(studio);
   await page.getByLabel('Owner access secret').fill(process.env.DBB_VISUAL_DEMO_SECRET);
   await page.getByRole('button',{name:'Sign in',exact:true}).click();
   await page.getByRole('button',{name:'Offline Queue',exact:true}).click();
   await page.getByRole('heading',{name:'Tasks and attempts'}).waitFor();
   for (const state of ['queued', 'completed', 'held']) {
    await page.getByText(state + ' · 1',{exact:true}).waitFor();
   }
   assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),true);
   await page.screenshot({path:join(output, 'offline-queue-'+name+'.png')});
   await page.getByRole('button',{name:'Activity Logs',exact:true}).click();
   await page.getByRole('heading',{name:'Sample intake runs'}).waitFor();
   await page.getByText('2 held for evidence review',{exact:false}).waitFor();
   await page.getByText('Editorial review updated',{exact:false}).waitFor();
   assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),true);
   await page.screenshot({path:join(output, 'studio-activity-'+name+'.png')});
   await page.getByRole('button',{name:'Source Library',exact:true}).click();
   await page.getByRole('heading',{name:'Sample routing explanation'}).waitFor();
   await page.getByText('Use the routing table to guide checks of packet forwarding.',{exact:true}).waitFor();
   await page.screenshot({path:join(output, 'editorial-lesson-'+name+'.png')});
   await page.getByRole('button',{name:'Verify proposal',exact:true}).click();
   await page.getByText('Forwarding verification labs · verified',{exact:true}).waitFor();
   await page.screenshot({path:join(output, 'taxonomy-review-'+name+'.png')});
   await page.getByRole('button',{name:'Confirm conflict',exact:true}).click();
   await page.getByText('conflicting information · verified',{exact:true}).waitFor();
   await page.screenshot({path:join(output, 'enrichment-review-'+name+'.png')});
   await page.getByRole('button',{name:'Draft Articles',exact:true}).click();
   const draft = page.locator('.article-item').filter({hasText:'Sample routing validation'});
   await draft.getByRole('button',{name:'Open',exact:true}).click();
   const content = page.getByLabel('Article Content',{exact:true});
   await page.waitForFunction(() => document.getElementById('content').value.includes('60 seconds'));
   const fromSource = (await content.inputValue()).split('\n').find(line => line.startsWith('> '));
   assert.ok(fromSource.includes('60 seconds'));
   await content.fill(fromSource.slice(2));
   await page.getByRole('button',{name:'Save Draft',exact:true}).click();
   await page.locator('#status').getByText('Saved revision 2',{exact:false}).waitFor();
   await page.getByRole('button',{name:'Revision History',exact:true}).click();
   await page.locator('.revision-row').filter({hasText:'Revision 1'}).getByRole('button',{name:'Compare with current'}).click();
   const comparison = page.getByRole('region',{name:'Saved revision comparison'});
   await comparison.getByRole('heading',{name:'Revision 1: Sample routing validation'}).waitFor();
   assert.equal(await comparison.locator('pre').count(),2);
   assert.ok(await comparison.evaluate(node => node === document.activeElement));
   await page.screenshot({path:join(output, 'revision-compare-'+name+'.png')});
   await page.getByRole('button',{name:'Draft Articles',exact:true}).click();
   page.on('dialog', dialog=>dialog.accept());
   await page.getByRole('button',{name:'Submit for Review',exact:true}).click();
   await page.getByRole('button',{name:'Approve Revision',exact:true}).click();
   await page.getByRole('button',{name:'Simulate Publish',exact:true}).click();
   await page.getByText('Synthetic release staged in the private preview.').waitFor();
   await page.getByRole('button',{name:'Published Articles',exact:true}).click();
   await page.getByText('Sample routing validation · /blog/sample-routing-validation/').waitFor();
   await page.getByRole('button',{name:'Synchronize sample index',exact:true}).click();
   await page.getByText('Sample routing validation · preview · Revision 2',{exact:true}).waitFor();
   await page.screenshot({path:join(output, 'private-index-'+name+'.png')});
   await page.getByRole('button',{name:'Archive sample index entry',exact:true}).click();
   await page.getByText('Sample routing validation · archived · Revision 2',{exact:true}).waitFor();
   await page.screenshot({path:join(output, 'private-release-'+name+'.png')});
   await page.getByRole('link',{name:'Private Content Catalog'}).click();
   await page.getByLabel('Content type').selectOption('media');
   await page.getByLabel('Saved private items').selectOption('sample-switch-cabinet');
   const image = page.getByRole('img',{name:'Three abstract roles arranged in a line with connecting arrows.'});
   await image.waitFor();
   await page.waitForFunction(() => document.querySelector('#catalog-raster').naturalWidth === 600);
   const source = await image.getAttribute('src');
   const anonymous = await browser.newContext();
   try { assert.equal((await anonymous.request.get(studio + source)).status(), 401); }
   finally { await anonymous.close(); }
   await page.screenshot({path:join(output, 'private-visual-'+name+'.png')});
   await page.goto(studio);
   await page.getByRole('button',{name:'Draft Articles',exact:true}).click();
   await draft.getByRole('button',{name:'Open',exact:true}).click();
   await page.waitForFunction(() => document.getElementById('content').value.includes('60 seconds'));
   const savedContent = await content.inputValue();
   const imageMarkdown = '![Sample lab cabinet](' + source + ')';
   await content.fill('[Sample guide](/blog/)\n\n' + imageMarkdown);
   const visualButton = page.getByRole('button',{name:'Visual editing',exact:true});
   await visualButton.click();
   const visualEditor = page.getByRole('textbox',{name:'Visual article content'});
   const privateImage = visualEditor.getByRole('img',{name:'Sample lab cabinet'});
   await privateImage.waitFor();
   await page.waitForFunction(() => document.querySelector('#visual-content img')?.naturalWidth === 600);
   assert.equal(await visualEditor.locator('a').count(),0);
   assert.equal(await content.inputValue(),'[Sample guide](/blog/)\n\n' + imageMarkdown);
   await page.screenshot({path:join(output, 'studio-visual-references-'+name+'.png')});
   await visualButton.click();
   await content.fill(savedContent);
   await page.getByRole('button',{name:'Inquiries',exact:true}).click();
   await page.getByRole('button',{name:'Mark inquiry reviewed'}).click();
   await page.getByRole('button',{name:'Archive inquiry'}).click();
   await page.getByText('Training · archived',{exact:true}).waitFor();
   await page.screenshot({path:join(output, 'studio-inquiries-'+name+'.png')});
   console.log(name + ': learning path links, review activity, retry/classification summary, and private API protection passed');
   await page.close();
  }
 } finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1;});
