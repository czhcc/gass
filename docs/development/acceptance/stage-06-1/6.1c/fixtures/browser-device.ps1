param([string]$Cli, [string]$RunDirectory='backend/target/stage61-6c/checkpoint', [switch]$Reuse, [switch]$ResumeAfterApproval)
. "$PSScriptRoot/browser-base.ps1" -Cli $Cli -RunDirectory $RunDirectory -Reuse:$Reuse
$parent = $run.device.parent
$object = $run.device.objectD
if (!$ResumeAfterApproval) {
Step '01-evolution-approval-pending' ("const parent='$parent';"+@'
if(!window.__observations){
  window.__observations={requests:[],stream:[]};
  const originalFetch=window.fetch;
  window.fetch=async(...args)=>{
    const response=await originalFetch.apply(window,args);
    const path=String(args[0]), options=args[1]||{};
    if (/^\/api\/(runs|branches)(?:[/?]|$)/.test(path)) {
      const entry={path,method:options.method||'GET',status:response.status,
        commandKey:options.headers?.['Idempotency-Key'],input:options.body?JSON.parse(options.body):undefined};
      window.__observations.requests.push(entry);
      void response.clone().json().then(data=>entry.data=data,()=>{});
    }
    return response;
  };
  const Source=window.EventSource;
  window.EventSource=class extends Source {
    constructor(url, options) {
      super(url,options);
      window.__observations.stream.push({url,lifecycle:'connect'});
      this.addEventListener('open',()=>window.__observations.stream.push({url,lifecycle:'open'}));
      this.addEventListener('error',()=>window.__observations.stream.push({url,lifecycle:'error'}));
      this.addEventListener('simulation',e=>window.__observations.stream.push({url,id:e.lastEventId,event:JSON.parse(e.data)}));
    }
    close(){window.__observations.stream.push({url:this.url,lifecycle:'close'});super.close()}
  }
}
await go(parent);
click('演化推演');
await wait(()=>q('.timeline-event[data-track="knowledge"]') && q('.timeline-event[data-track="agent"]'));
await wait(()=>q('.workbench-status')?.innerText.includes('待知识审批'));
assert(root().dataset.version==='2'&&root().dataset.mode==='live','T1/v2 prior to approval');
assert(q('.workbench-status').innerText.includes('T1'),'T1');
await wait(()=>q('.pending summary'));
q('.pending summary').click();
assert(q('.pending-items').innerText.includes('T3'),'future work is outside recorded-event tracks');
assert(innerWidth===1440 && innerHeight===900 && document.documentElement.scrollHeight===900,'five regions stay in viewport');
return receipt();
'@)
Step '02-candidate-preview' @'
click('审批');
(await wait(()=>[...document.querySelectorAll('button')].find(b=>b.textContent.trim().startsWith('审查候选 ')))).click();
await wait(()=>q('.workbench-cytoscape')?.dataset.previewNodes==='1' && q('.workbench-cytoscape')?.dataset.previewEdges==='1');
assert(root().dataset.version==='2','preview does not change the world');
assert(q('#workbench-insights').innerText.includes('PARTIAL') && q('.workbench-graph-legend').innerText.includes('尚未导入'),'coverage and preview legend');
return receipt();
'@
Step '03-approve-does-not-advance' ("const parent='$parent';"+@'
const before=await read('/runs/'+parent+'/state');
const queue=await read('/runs/'+parent+'/scheduling');
click('批准导入');
await wait(()=>root().dataset.version==='3'&&!q('.workbench-cytoscape')?.dataset.previewNodes);
const after=await read('/runs/'+parent+'/state');
const next=await read('/runs/'+parent+'/scheduling');
assert(before.simulationTime===1&&after.simulationTime===1&&after.version===3,'approval commits imports without moving the clock');
assert(JSON.stringify(queue.work)===JSON.stringify(next.work),'approval does not schedule propagation');
return {before,after,queue:next.work,dom:receipt()};
'@)
}
$approvalFile=Join-Path $preview 'approval.json'
for ($tick=0; $tick -lt 25 -and !(Test-Path $approvalFile); $tick++) {Start-Sleep -Milliseconds 300}
$cut=(Get-Content $approvalFile -Raw | ConvertFrom-Json).sequence
Step '04-history-and-fork' ("const parent='$parent',cut=$cut;"+@'
click('演化推演');
const cutAt=q('.timeline-event[data-sequence="'+cut+'"]'); assert(cutAt,'import is recorded in timeline');
cutAt.click();
await wait(()=>q('[data-testid="playback-position"]')?.innerText.includes('v3 · #'+cut) && q('[data-testid="evidence-position"]')?.innerText.includes('T1 · v3'));
assert(root().dataset.mode==='history' && button('计算单步').disabled,'history read-only');
assert(q('[data-testid="live-position"]')?.innerText.includes('T1'),'live and evidence positions explicit');
const chosen=q('.timeline-options select');
chosen.value='agent';chosen.dispatchEvent(new Event('change',{bubbles:true}));
assert(root().dataset.sequence===String(cut),'filter does not change cursor');
choose('.timeline-options select','all');
const historical=receipt();
await wait(()=>q('.wb-fork input'));
fill('.wb-fork input','Intervention 6.1C');
(await wait(()=>q('.wb-fork button')&&!q('.wb-fork button').disabled&&q('.wb-fork button'))).click();
await wait(()=>root().dataset.runId!==parent&&root().dataset.mode==='live'&&root().dataset.version==='3');
const first=root().dataset.runId;
await go(parent);
if(!q('.timeline-event[data-sequence="'+cut+'"]')) { await wait(()=>q('.timeline-options select')); choose('.timeline-options select','all'); }
(await wait(()=>q('.timeline-event[data-sequence="'+cut+'"]'))).click();
await wait(()=>q('.wb-fork button'));
fill('.wb-fork input','Control 6.1C');
(await wait(()=>q('.wb-fork button')&&!q('.wb-fork button').disabled&&q('.wb-fork button'))).click();
await wait(()=>root().dataset.runId!==parent&&root().dataset.runId!==first&&root().dataset.version==='3');
const second=root().dataset.runId;
window.__branches={first,second};
const branchRows=(await read('/branches')).filter(r=>[first,second].includes(r.run_id));
assert(branchRows.length===2&&branchRows.every(r=>r.parent_run_id===parent&&r.parent_sequence===cut),'both server-side forks use T1/v3 cut');
return {historical,branchRows,dom:receipt()};
'@)
Step '05-authorized-action' ("const id='$object',actor='"+$run.device.actor+"';"+@'
await go(window.__branches.first);
click('对象');
await wait(()=>q('#workbench-insights select:first-of-type'));
choose('#workbench-insights select:first-of-type',id);
await wait(()=>q('#workbench-insights select[aria-label="执行 Agent"]'));
choose('#workbench-insights select[aria-label="执行 Agent"]',actor);
await wait(()=>button('执行行动')&&!button('执行行动').disabled);
const before=await read('/runs/'+window.__branches.first+'/state');
const opportunity=q('#workbench-insights').innerText;
assert(opportunity.includes('ACTIVATE_BACKUP_D'),'actual capability for granted agent');
click('执行行动');
await wait(()=>root().dataset.version==='4');
const after=await read('/runs/'+window.__branches.first+'/state');
const journal=await read('/runs/'+window.__branches.first+'/events');
const commits=journal.filter(e=>e.eventType==='ACTION_ACCEPTED');
assert(after.simulationTime===1&&after.version===4&&commits.length===1&&commits[0].payload.actionOrigin==='USER_INTERVENTION','exactly one human action at T1');
assert(before.entities.find(e=>e.id===id).properties.status==='STANDBY' && after.entities.find(e=>e.id===id).properties.status==='ACTIVE','verified state effect');
return {before,after,commits,dom:receipt()};
'@)
[IO.File]::WriteAllText((Join-Path $preview 'continue-device'), 'UI action validated')
