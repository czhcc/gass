param([string]$Cli, [string]$RunDirectory='backend/target/stage61-6c/delivery-preview')
. "$PSScriptRoot/browser-base.ps1" -Cli $Cli -RunDirectory $RunDirectory -Reuse
$ids=Get-Content (Join-Path $preview 'device-result.json') -Raw -Encoding utf8 | ConvertFrom-Json
& $Cli navigate_page $page --type reload --ignoreCache true --output-format=json | Out-Null
& $Cli emulate $page --viewport '1440x900' --output-format=json | Out-Null
Step '16-contextual-eca-highlight' ("const id='"+$ids.left+"';"+@'
await go(id);
click('演化推演');
const events=await read('/runs/'+id+'/events');
const mutation=events.find(e=>e.eventType==='WORLD_STATE_CHANGED'&&e.payload.actionOrigin==='SYSTEM_RULE');
assert(mutation,'persisted rule-triggered mutation');
const range=q('.wb-timeline-tools input');
range.value=String(mutation.sequence);range.dispatchEvent(new Event('input',{bubbles:true}));
(await wait(()=>q('.timeline-event[data-sequence="'+mutation.sequence+'"]'))).click();
await wait(()=>q('[data-testid="evidence-position"]')?.innerText.includes('#'+mutation.sequence)
  && Number(q('.workbench-cytoscape')?.dataset.evidenceNodes)>0);
assert(q('.wb-canvas-title').innerText.includes('5 对象 · 3 关系'),'world context remains visible as a full graph');
const timestamp=q('[data-testid="evidence-position"]').innerText;
return {dom:receipt(),timestamp,mutation};
'@)
Step '17-context-restored-after-subgraph' @'
click('证据子图');
await wait(()=>button('证据子图').getAttribute('aria-pressed')==='true');
const subset=receipt();
click('恢复原始全图');
await wait(()=>!q('.workbench-cytoscape')?.dataset.evidenceNodes);
assert(q('.wb-canvas-title').innerText.includes('5 对象 · 3 关系')&&root().dataset.mode==='history',
       'restored the full versioned graph and kept the historical position');
return {subset,restored:receipt()};
'@
