/* Deterministic fixture adapter: normal reads and writes ONLY through visible app UI. */
const {chromium}=require('playwright');const fs=require('fs'),path=require('path');
const [caseId,runDir,fault='normal']=process.argv.slice(2);const root=path.resolve(__dirname,'..');const fixture=JSON.parse(fs.readFileSync(path.join(root,'workflows',caseId,'fixtures.json')));const apps=JSON.parse(fs.readFileSync(path.join(root,'contracts/apps.json')));let browser,context;
const workflow=require(path.join(root,'workflows',caseId,'steps.cjs'));
const events=fs.existsSync(path.join(runDir,'events.json'))?JSON.parse(fs.readFileSync(path.join(runDir,'events.json'))):[];const progressPath=path.join(runDir,'worker-checkpoint.json');let progress=fs.existsSync(progressPath)?JSON.parse(fs.readFileSync(progressPath)):{case:caseId,completedScopes:{},stage:'source'};if(progress.case!==caseId)throw new Error('Checkpoint task mismatch');function checkpoint(extra){progress={...progress,...extra,observedAt:new Date().toISOString()};fs.writeFileSync(progressPath,JSON.stringify(progress,null,2));}function event(kind,details={}){events.push({kind,time:new Date().toISOString(),case:caseId,...details});fs.writeFileSync(path.join(runDir,'events.json'),JSON.stringify(events,null,2));}
function unresolved(message){const error=new Error(message);error.outcome='unknown';throw error}
const operatorMode=process.env.DEMO_OPERATOR_MODE||'scripted';const operator=require('./fixture-operator.cjs').createOperator(operatorMode,event);
// Explicitly scoped to a fresh, normal bookkeeper fixture tour. Ordinary
// recordings, manual handoffs and resumptions keep their original cadence.
const tour=process.env.DEMO_PRACTICAL_TOUR==='1';
if(tour&&(caseId!=='bookkeeper-deposit'||fault!=='normal'||operatorMode!=='scripted'||events.length))throw new Error('Practical tour requires a fresh normal scripted bookkeeper fixture');
let tourPage;
async function click(page,id){if(tour)await page.waitForTimeout(525);if(operator.controls.has(id))return operator.perform(page,id);const pending=page.waitForResponse(r=>r.url().endsWith('/ui')&&r.request().method()==='POST');await page.locator('#'+id).click();return (await pending).json();}
async function open(app,account=fixture.accounts[app],scope=''){const page=tour?(tourPage??=await context.newPage()):await context.newPage();await page.goto(`http://localhost:${4300+apps.indexOf(app)}/?case=${caseId}&account=${encodeURIComponent(account)}&operator=${operatorMode}`);if(scope)await page.locator('#scope').selectOption(scope);return page}
async function login(p,app,wrong=false){let response=await click(p,'signin');if(response.status==='denied'){event('access-denied',{app,account:fixture.accounts[app]});await p.screenshot({path:path.join(runDir,'denied-'+app+'.png')});throw new Error(response.error)}if(response.status==='challenge'){event('paused-for-operator',{app,account:fixture.accounts[app]});await p.screenshot({path:path.join(runDir,'handoff-'+app+'.png')});if(caseId==='produce-packing'&&app==='mock-supplier-portal'){const sheet=await open('mock-excel');await login(sheet,'mock-excel');await sheet.locator('#payload').fill(JSON.stringify({customer:await p.locator('#scope').inputValue(),status:'Unavailable / incomplete'}));await sheet.locator('#operation').fill('unavailable-'+await p.locator('#scope').inputValue());await click(sheet,'save');event('unavailable-written');}await click(p,'challenge');event('operator-handback',{app,actor:operatorMode==='manual'?'human operator':'fixture operator'});}let identity=await click(p,'identity');if(identity.status!=='verified'){event('blocked',{app,status:identity.status});if(wrong){await operator.account(p,fixture.accounts[app]);await click(p,'signin');identity=await click(p,'identity')}else throw new Error(identity.error)}if(identity.account!==fixture.accounts[app]||identity.app!==app||identity.case!==caseId)throw new Error('Identity mismatch');if(identity.scope!==await p.locator('#scope').inputValue())throw new Error('Tenant scope mismatch');event('fresh-identity-check',{app,account:identity.account,scope:identity.scope});}
(async()=>{try{
 browser=await chromium.launch({headless:operatorMode!=='manual',chromiumSandbox:true,...(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{}),...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{})});context=await browser.newContext({viewport:{width:1280,height:800},recordVideo:{dir:runDir,size:{width:1280,height:800}}});
 await context.route('**/*',r=>{let u=new URL(r.request().url());if(u.hostname!=='localhost'||!apps.some((_,i)=>String(4300+i)===u.port)||u.pathname==='/harness')return r.abort();return r.continue()});
 event('started',{adapter:'deterministic-browser-fixture',executionMode:'fixture',upstreamExecuted:false});
 const scopes=workflow.scopes;let rows=[],p;
 for(const scope of scopes){
  p=await open(fixture.source,fault==='wrong-account'?(caseId==='vintage-returns'?'buyer-vintage':'wrong-account'):fixture.accounts[fixture.source],scope);await login(p,fixture.source,fault==='wrong-account');
  if(progress.completedScopes[scope]&&progress.sourceIndependentVerified&&Date.now()/1000-(progress.scopeObservedAt||{})[scope]<300){rows.push(...progress.completedScopes[scope]);event('resume-verified-observation',{app:fixture.source,scope});continue;}
  let source=await click(p,'read');if(source.status==='stale'){event('stale-observation-rejected',{app:fixture.source,scope});await p.screenshot({path:path.join(runDir,'stale-observation.png')});source=await click(p,'read');if(source.status==='stale')throw new Error('Source remains stale');event('fresh-observation-reacquired',{app:fixture.source,scope});}if(!source.rows)throw new Error(source.error||'Source unavailable');
  if(tour){await p.locator('#sheet-view').scrollIntoViewIfNeeded();await p.waitForTimeout(2200);}

  if(caseId==='bakery-prep'&&source.rows.some(r=>r.paid&&r.date===null)){event('owner-decision-required',{record:'223'});await p.screenshot({path:path.join(runDir,'ambiguous.png')});await click(p,'decide');source=await click(p,'read');event('owner-decided',{record:'223',date:await p.locator('#pickup-date').inputValue(),actor:operatorMode==='manual'?'human operator':'fixture operator'});}
  rows.push(...source.rows);progress.completedScopes[scope]=source.rows;progress.scopeObservedAt={...(progress.scopeObservedAt||{}),[scope]:source.observedAt};checkpoint({app:fixture.source,account:fixture.accounts[fixture.source],scope,recordIds:source.rows.map(r=>r.id),lastObservedSource:{scope,rows:source.rows,observedAt:source.observedAt}});event('source-observed',{app:fixture.source,account:fixture.accounts[fixture.source],scope});
  if(fault==='crash'&&!progress.crashInjected){checkpoint({crashInjected:true});throw new Error('Simulated crash after durable source checkpoint. Resume this run.');}
 }
 const result=await workflow.execute({rows,p,open,login,click,event,operatorMode,unresolved,runDir});
 const excel=await open('mock-excel');await login(excel,'mock-excel');await click(excel,'read');await excel.locator('#payload').fill(JSON.stringify(result));if(caseId==='subcontractor-invoices'){const links=Object.fromEntries(rows.map(r=>[r.id,`http://localhost:4310/?case=subcontractor-invoices&scope=${encodeURIComponent(r.tenant+'/'+r.project)}&record=${encodeURIComponent(r.id)}`]));await excel.locator('#source-links').fill(JSON.stringify(links));}await excel.locator('#operation').fill(caseId+'-result');await click(excel,'save');if(caseId==='bookkeeper-deposit')await click(excel,'save');if(caseId==='bakery-prep'){await excel.locator('#cell-key').fill('loaves');await excel.locator('#cell-value').fill(String(result.loaves));await click(excel,'cell-edit');const exported=await click(excel,'csv-export');fs.writeFileSync(path.join(runDir,'workbook-export.csv'),exported.csv);await excel.locator('#payload').fill(exported.csv);await click(excel,'csv-import');}await click(excel,'read');await excel.locator('#sheet-view').scrollIntoViewIfNeeded();await excel.screenshot({path:path.join(runDir,'result.png')});event('worker-finished',{result});
 let tourHoldMs;
 if(tour){
  const view=excel.locator('#sheet-view');
  for(const [key,value] of Object.entries(fixture.expected)){
   const row=view.getByRole('row').filter({has:excel.getByRole('cell',{name:key,exact:true})})
    .filter({has:excel.getByRole('cell',{name:String(value),exact:true})});
   if(await row.count()!==1||!await row.isVisible())throw new Error('Practical tour result row is missing or ambiguous: '+key);
  }
  const began=performance.now();
  await excel.waitForTimeout(6000);
  tourHoldMs=performance.now()-began;
 }
 const tourVideo=tour?tourPage.video():null;
 await context.close();
 if(tourVideo)fs.writeFileSync(path.join(runDir,'practical-tour.json'),JSON.stringify({
  case:caseId,rawVideo:path.basename(await tourVideo.path()),resultHoldMs:tourHoldMs,singlePage:true
 },null,2));
 await browser.close();fs.writeFileSync(path.join(runDir,'worker.json'),JSON.stringify({status:'completed',result},null,2));
 }catch(e){console.error('Browser workflow blocked:',e.message);event(e.outcome==='unknown'?'worker-unknown':'worker-blocked',{reason:e.message});if(context&&e.outcome==='unknown'){const pages=context.pages();if(pages.length)await pages[pages.length-1].screenshot({path:path.join(runDir,'unknown-destination.png')});}if(context)await context.close();if(browser)await browser.close();fs.writeFileSync(path.join(runDir,'worker.json'),JSON.stringify({status:e.outcome||'blocked',reason:e.message},null,2));process.exitCode=1}})();
