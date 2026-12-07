param([string]$Cli, [string]$RunDirectory='backend/target/stage61-6c/browser-restart')
. "$PSScriptRoot/browser-base.ps1" -Cli $Cli -RunDirectory $RunDirectory
function Signal($name) {[IO.File]::WriteAllText((Join-Path $preview $name), 'observed in isolated Chromium')}
function Await-File($name) {
  $file=Join-Path $preview $name
  for($tick=0;$tick -lt 125 -and !(Test-Path -LiteralPath $file);$tick++){Start-Sleep -Milliseconds 300}
  if (!(Test-Path -LiteralPath $file)) {throw "Fixture did not publish $name"}
  return Get-Content -LiteralPath $file -Raw -Encoding utf8 | ConvertFrom-Json
}
Step '01-same-browser-before' ("const runId='"+$run.device.parent+"';"+@'
window.__stream=[];
window.__mountedPage=crypto.randomUUID();
const Source=window.EventSource;
window.EventSource=class extends Source {
 constructor(url, options){
  super(url,options);
  window.__stream.push({url,phase:'connect'});
  this.addEventListener('open',()=>window.__stream.push({url,phase:'open'}));
  this.addEventListener('error',()=>window.__stream.push({url,phase:'error'}));
  this.addEventListener('simulation',e=>window.__stream.push({url,id:e.lastEventId,event:JSON.parse(e.data)}));
 }
 close(){window.__stream.push({url:this.url,phase:'close'});super.close()}
};
await go(runId);
await wait(()=>q('.workbench-status')?.innerText.includes('实时事件已连接'));
return {identity:window.__mountedPage,dom:receipt(),stream:window.__stream};
'@)
Signal 'browser-connected'
$record=Await-File 'action-committed.json'
Step '02-committed-receipt-at-fault' ("const latest="+$record.sequence+";"+@'
await wait(()=>Number(q('.wb-timeline-tools input').max)>=latest && root().dataset.version==='4');
const seek=q('.wb-timeline-tools input');
seek.value=String(latest-1);seek.dispatchEvent(new Event('input',{bubbles:true}));
await wait(()=>q('[data-testid="playback-position"]')?.innerText.includes('#'+(latest-1))&&root().dataset.version!=='');
window.__recovery={run:root().dataset.runId,replay:Number(root().dataset.sequence),latest,identity:window.__mountedPage};
const events=await read('/runs/'+window.__recovery.run+'/events');
const accepted=events.filter(e=>e.eventType==='ACTION_ACCEPTED');
assert(accepted.length===1&&accepted[0].payload.actionType==='ACTIVATE_BACKUP_D','committed activation at real failure boundary');
return {before:window.__recovery,receipt:accepted,dom:receipt(),stream:window.__stream};
'@)
Signal 'browser-pinned'
$first=Await-File 'jvm-exited.json'
& $Cli emulate $page --viewport '1440x900' --networkConditions Offline --output-format=json | Out-Null
Step '03-disconnected-same-page' @'
await wait(()=>window.__stream.some(row=>['error','close'].includes(row.phase)) && !q('.workbench-status').innerText.includes('实时事件已连接'));
const b=window.__recovery;
assert(b.identity===window.__mountedPage&&b.run===root().dataset.runId&&String(b.replay)===root().dataset.sequence,'unchanged identity and historical cursor on stream loss');
return {identity:window.__mountedPage,dom:receipt(),stream:window.__stream};
'@
Signal 'browser-observed-disconnect'
$second=Await-File 'jvm-reopened.json'
if ($first.pid -eq $second.pid) {throw 'Fixture JVM did not change'}
& $Cli emulate $page --viewport '1440x900' --output-format=json | Out-Null
$auth=Read-Browser "async () => ({ status: (await fetch('/api/auth/login', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify($creds)})).status })" 'reauth' $true
if (($auth | ConvertTo-Json -Depth 10) -notmatch '200') {throw 'Second process authentication failed'}
Signal 'browser-reauthenticated'
$completed=Await-File 'restart-http-sqlite.json'
Step '04-recovered-same-page' @'
const b=window.__recovery;
await wait(()=>q('.workbench-status')?.innerText.includes('实时事件已连接') && Number(q('.wb-timeline-tools input').max)>b.latest);
assert(b.identity===window.__mountedPage&&b.run===root().dataset.runId&&String(b.replay)===root().dataset.sequence,'same identity and historical cursor after reconnect');
const later=window.__stream.filter(row=>row.event?.sequence>b.latest);
assert(window.__stream.filter(row=>row.phase==='open').length>=2&&later.length>0,'EventSource reopens and receives persisted events after the saved cursor');
const final=await read('/runs/'+b.run+'/state'), journal=await read('/runs/'+b.run+'/events');
const actions=journal.filter(e=>e.eventType==='ACTION_ACCEPTED').map(e=>e.payload.actionType);
assert(final.simulationTime===3&&final.version===6&&actions.join(',')==='ACTIVATE_BACKUP_D,SETTLE_C,RESTORE_C','no duplicated business effect and T3/v6');
assert(window.__stream.filter(row=>row.event).every(row=>row.event.runId===b.run),'only the selected run streamed');
return {identity:window.__mountedPage,state:final,actions,dom:receipt(),stream:window.__stream};
'@
Signal 'browser-recovered'
