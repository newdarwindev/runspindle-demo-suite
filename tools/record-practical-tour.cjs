/* Encode one uncut synthetic browser workflow only after independent readback passes. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const crypto=require('node:crypto');
const {execFileSync}=require('node:child_process');

function recordPracticalTour(root,out){
 const run=JSON.parse(execFileSync('python3',['tools/demo.py','record','bookkeeper-deposit'],{
  cwd:root,encoding:'utf8',env:{...process.env,DEMO_PRACTICAL_TOUR:'1',DEMO_OPERATOR_MODE:'scripted'}
 }));
 assert.match(run.runId,/^bookkeeper-deposit-[\da-f]{12}$/);
 assert.equal(run.case,'bookkeeper-deposit');
 assert.equal(run.outcome,'verified');
 assert.equal(run.upstreamExecuted,false);
 assert.equal(run.checks.independent_browser_readback,true);
 const dir=path.join(root,'artifacts',run.runId);
 const worker=JSON.parse(fs.readFileSync(path.join(dir,'worker.json'),'utf8'));
 assert.equal(worker.status,'completed',worker.reason);
 const receipt=JSON.parse(fs.readFileSync(path.join(dir,'practical-tour.json'),'utf8'));
 assert.equal(receipt.case,run.case);
 assert.equal(receipt.singlePage,true);
 assert(receipt.resultHoldMs>=5900,'Result needs a real six-second hold');
 assert.match(receipt.rawVideo,/^[\da-f]+\.webm$/);
 assert(run.media.clips.includes(receipt.rawVideo),'Capture must be emitted by this exact run');
 const evidence=JSON.parse(fs.readFileSync(path.join(dir,'verification.json'),'utf8'));
 const fixture=JSON.parse(fs.readFileSync(path.join(root,'workflows',run.case,'fixtures.json'),'utf8'));
 assert.deepEqual(evidence.result,fixture.expected);
 const video=path.join(out,'workspace-tour.mp4');
 execFileSync('ffmpeg',['-y','-i',path.join(dir,receipt.rawVideo),'-c:v','libx264','-pix_fmt','yuv420p','-movflags','+faststart',video],{stdio:'pipe'});
 const duration=Number(execFileSync('ffprobe',['-v','error','-show_entries','format=duration','-of','default=noprint_wrappers=1:nokey=1',video],{encoding:'utf8'}));
 assert(duration>=receipt.resultHoldMs/1000+2,'Workflow capture is too short');
 return {case:run.case,runId:run.runId,videoSeconds:duration,resultHoldMs:Math.round(receipt.resultHoldMs),
  singlePage:true,playbackRate:1,independentBrowserReadback:true,upstreamExecuted:false,
  sha256:crypto.createHash('sha256').update(fs.readFileSync(video)).digest('hex')};
}
module.exports={recordPracticalTour};

