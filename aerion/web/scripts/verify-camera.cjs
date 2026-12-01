/* Run both servers. AERION_TEST_IMAGE must point to a clean image with people.
   PLAYWRIGHT_MODULE may point to an externally installed Playwright package. */
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const path=require('node:path');
const base=process.env.AERION_TEST_URL||'http://127.0.0.1:3000';
const source=process.env.AERION_TEST_IMAGE;
if(!source)throw Error('Set AERION_TEST_IMAGE to a clean JPG, PNG, or WebP with people.');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROME_PATH||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true,args:['--use-fake-ui-for-media-stream','--use-fake-device-for-media-stream']});
 let savedId;
 try{
  const context=await browser.newContext({viewport:{width:1440,height:1100},permissions:['camera']});
  const page=await context.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto(`${base}/camera`);
  assert.equal(await page.evaluate(()=>document.querySelector('video').srcObject),null);
  await page.getByRole('button',{name:'Open camera',exact:true}).click();
  await page.waitForFunction(()=>document.querySelector('video').videoWidth>0);
  await page.getByRole('button',{name:'Take photo',exact:true}).click();
  await page.getByRole('heading',{name:'Ready when you are.'}).waitFor();
  assert.equal(await page.locator('img[alt="Photo preview before analysis"]').count(),1);
  assert.deepEqual(await page.evaluate(()=>document.querySelector('video').srcObject.getTracks().map(t=>t.readyState)),['ended']);
  await page.locator('input[type=file]').setInputFiles(source);
  await page.route('**/api/vision/analyze',route=>route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({detail:'Test backend unavailable. Please retry.'})}));
  await page.getByRole('button',{name:'Analyze photo →',exact:true}).click();
  await page.getByRole('alert').filter({hasText:'Test backend unavailable'}).waitFor();
  await page.unroute('**/api/vision/analyze');
  const responsePromise=page.waitForResponse(r=>r.url().endsWith('/api/vision/analyze')&&r.status()===200);
  await page.getByRole('button',{name:'Analyze photo →',exact:true}).click();
  const result=await (await responsePromise).json();savedId=result.image_id;
  assert.ok(result.person_count>0);assert.equal(result.geolocation,null);
  await page.getByRole('heading',{name:/\d+ (people|person) detected/}).waitFor({timeout:120000});
  await page.getByLabel('Show bounding boxes').uncheck();await page.locator('img[alt="Original image without bounding boxes"]').waitFor();
  await page.getByLabel('Show bounding boxes').check();
  const downloadPromise=page.waitForEvent('download');await page.getByRole('button',{name:'↓ Save annotated image',exact:true}).click();
  assert.match((await downloadPromise).suggestedFilename(),/annotated.jpg$/);
  await page.getByRole('button',{name:'Save to mission history',exact:true}).click();
  await page.getByRole('button',{name:'✓ Saved to mission history',exact:true}).waitFor();
  assert.ok((await (await context.request.get(`${base}/api/vision/history`)).json()).some(r=>r.image_id===savedId));
  await page.setViewportSize({width:390,height:844});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  await page.reload();await page.getByRole('button').filter({has:page.locator(`img[src*="${savedId}"]`)}).click();
  await page.getByRole('heading',{name:/\d+ (people|person) detected/}).waitFor();
  if(process.env.AERION_SCREENSHOT_DIR){await fs.mkdir(process.env.AERION_SCREENSHOT_DIR,{recursive:true});await page.screenshot({path:path.join(process.env.AERION_SCREENSHOT_DIR,'camera-mobile.png'),fullPage:true})}
  assert.deepEqual(errors,[]);
  // Denial must be lazy and must preserve gallery upload.
  const denied=await browser.newContext();
  await denied.addInitScript(()=>{window.cameraRequests=0;Object.defineProperty(navigator.mediaDevices,'getUserMedia',{value:async()=>{window.cameraRequests++;throw new DOMException('Denied','NotAllowedError')}})});
  const deniedPage=await denied.newPage();await deniedPage.goto(`${base}/camera`);
  assert.equal(await deniedPage.evaluate(()=>window.cameraRequests),0);
  await deniedPage.getByRole('button',{name:'Open camera',exact:true}).click();
  await deniedPage.getByRole('alert').filter({hasText:'permission was denied'}).waitFor();
  assert.equal(await deniedPage.evaluate(()=>window.cameraRequests),1);
  await deniedPage.locator('input[type=file]').setInputFiles(source);
  await deniedPage.getByRole('heading',{name:'Ready when you are.'}).waitFor();
  // A two-camera simulation verifies switching and teardown independently of hardware.
  const switching=await browser.newContext();
  await switching.addInitScript(()=>{
   window.testTracks=[];
   Object.defineProperty(navigator.mediaDevices,'enumerateDevices',{value:async()=>[{kind:'videoinput',deviceId:'one'},{kind:'videoinput',deviceId:'two'}]});
   Object.defineProperty(navigator.mediaDevices,'getUserMedia',{value:async options=>{const canvas=document.createElement('canvas');canvas.width=640;canvas.height=480;canvas.getContext('2d').fillRect(0,0,640,480);const media=canvas.captureStream(5);const track=media.getVideoTracks()[0];track.getSettings=()=>({deviceId:options.video.deviceId?.exact||'one'});window.testTracks.push(track);return media}});
  });
  const switchPage=await switching.newPage();await switchPage.goto(`${base}/camera`);await switchPage.getByRole('button',{name:'Open camera',exact:true}).click();
  await switchPage.getByRole('button',{name:'Switch camera',exact:true}).click();
  await switchPage.waitForFunction(()=>window.testTracks.length===2&&document.querySelector('video').videoWidth>0);
  assert.equal(await switchPage.evaluate(()=>window.testTracks[0].readyState),'ended');
  await switchPage.getByRole('button',{name:'Close camera',exact:true}).click();
  assert.ok(await switchPage.evaluate(()=>window.testTracks.every(t=>t.readyState==='ended')));
  await switchPage.getByRole('button',{name:'Open camera',exact:true}).click();await switchPage.getByRole('button',{name:'Close camera',exact:true}).waitFor();
  await switchPage.evaluate(()=>{const track=window.testTracks.at(-1);track.addEventListener('ended',()=>{});Object.defineProperty(document,'hidden',{configurable:true,value:true});document.dispatchEvent(new Event('visibilitychange'))});
  assert.ok(await switchPage.evaluate(()=>window.testTracks.every(t=>t.readyState==='ended')));
  console.log('PASS: lazy permission, capture, track release, gallery, retry, real inference, overlay toggle, download, mission save/reopen, 390px layout, permission denial, camera switching, hidden-page cleanup.');
 }finally{
  await browser.close();
  // Remove only the exact local artifacts created by this test, never existing missions.
  if(savedId&&process.env.AERION_TEST_ARTIFACTS)for(const suffix of ['.json','-original.jpg','-annotated.jpg'])await fs.rm(path.join(process.env.AERION_TEST_ARTIFACTS,`image-${savedId}${suffix}`),{force:true});
 }
})().catch(e=>{console.error(e);process.exitCode=1});
