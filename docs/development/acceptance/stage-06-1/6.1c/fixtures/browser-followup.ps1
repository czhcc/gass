param([string]$Cli, [string]$RunDirectory='backend/target/stage61-6c/delivery-preview', [switch]$AfterComparison)
. "$PSScriptRoot/browser-base.ps1" -Cli $Cli -RunDirectory $RunDirectory -Reuse
$finished=Join-Path $preview 'device-result.json'
for ($tick=0; $tick -lt 80 -and !(Test-Path $finished); $tick++) {Start-Sleep -Milliseconds 350}
$ids=Get-Content $finished -Raw -Encoding utf8 | ConvertFrom-Json
$prefix="const left='"+$ids.left+"',right='"+$ids.right+"',other='"+$ids.preImport+"';"
& $Cli emulate $page --viewport '1920x1080' --output-format=json | Out-Null
$cases=$run.cases
if (!$AfterComparison) {
Step '06-dual-branch-comparison' ($prefix+@'
await go(right);
click('方案比较');
const pick=async(selector,id)=>{await wait(()=>[...(q(selector)?.options??[])].some(o=>o.value===id));choose(selector,id)};
const leftSelect='.comparison-toolbar label:first-child select', rightSelect='.comparison-toolbar label:nth-child(2) select';
await pick(leftSelect,right);
await pick(rightSelect,left);
await wait(()=>button('比较当前状态')&&!button('比较当前状态').disabled);
click('比较当前状态');
await wait(()=>document.querySelectorAll('.comparison-graphs .workbench-cytoscape').length===2);
const l=q('[data-side="left"]'),r=q('[data-side="right"]');
assert(l.dataset.runId===right&&r.dataset.runId===left,'two independent run identities');
assert(l.innerText.includes('T3 · v4')&&r.innerText.includes('T3 · v6'),'coherent T3 frames with independent versions');
assert(l.querySelector('.workbench-cytoscape').dataset.diffNodes==='2'&&r.querySelector('.workbench-cytoscape').dataset.diffNodes==='2','actual server differences');
assert(q('.comparison-note').innerText.includes('当前状态比较'),'current states only');
assert(l.innerText.includes('业务评价')&&r.innerText.includes('业务评价'),'independent outcomes visible');
const outcome=await read('/runs/compare?left='+right+'&right='+left);
return {dom:receipt(),left:l.innerText,right:r.innerText,outcome};
'@)
Step '07-different-knowledge' ($prefix+@'
choose('.comparison-toolbar label:nth-child(2) select',other);
await wait(()=>button('比较当前状态')&&!button('比较当前状态').disabled);
click('比较当前状态');
await wait(()=>q('.comparison-note')?.innerText.includes('外部知识基线不同'));
assert(q('.comparison-note').innerText.includes('不能直接比较干预效果'),'verified limit');
assert(q('[data-side="right"]').dataset.runId===other,'heterogeneous branch identity');
return receipt();
'@)
Step '08-path-ranking-regression' ("const id='"+$cases.paths.run+"';"+@'
await go(id);
click('研判分析');
await wait(()=>q('.graph-evidence-panel h3')?.textContent==='路径排名');
assert(q('.graph-evidence-panel').innerText.includes('存在多条可行关系'),'parallel-edge ambiguity');
click('高亮全部已返回并列路径');
await wait(()=>q('.workbench-cytoscape').dataset.evidenceNodes==='4');
click('证据子图');
await wait(()=>button('证据子图').getAttribute('aria-pressed')==='true');
const evidence=receipt();
click('清除高亮');
await wait(()=>!q('.workbench-cytoscape').dataset.evidenceNodes);
return {evidence,cleared:receipt(),panel:q('.graph-evidence-panel').innerText};
'@)
}
Step '09-node-ranking-regression' ("const id='"+$cases.nodes.run+"';"+@'
await go(id);
await wait(()=>q('.graph-evidence-panel h3')?.textContent==='节点排名');
assert(q('.graph-evidence-panel').innerText.includes('业务干预效果需独立验证'),'algorithm scope');
q('.graph-evidence-panel ol li button').click();
await wait(()=>q('#workbench-insights').innerText.includes('选择对象'));
click('研判结果');
await wait(()=>q('.graph-evidence-panel ol li button')?.getAttribute('aria-pressed')==='true');
return {dom:receipt(),panel:q('.graph-evidence-panel').innerText};
'@)
Step '10-related-subgraph-regression' ("const id='"+$cases.subgraph.run+"',seq="+$cases.subgraph.sequence+";"+@'
await go(id);
await wait(()=>q('.graph-evidence-panel h3')?.textContent==='关联子图');
assert(q('.graph-evidence-panel').innerText.includes('深度 2')&&q('.graph-evidence-panel').innerText.includes('结果已分页或截断'),'depth and truncation');
click('清除高亮');
const event=await wait(()=>q('.timeline-event[data-sequence="'+seq+'"]'));
event.click();
await wait(()=>q('[data-testid="playback-position"]') && q('.graph-evidence-panel h3')?.textContent==='关联子图');
assert(root().dataset.sequence===String(seq)&&root().dataset.mode==='history','exact historical position');
return receipt();
'@)
Step '11-legacy-run-compatibility' ($prefix+@'
const latest=await read('/runs/'+left+'/events');
const before=await read('/runs/'+left+'/state');
location.hash='/studio?run='+left;
await wait(()=>!root() && document.querySelector('select[aria-label="运行 / 分支"]')?.value===left);
await go(left);
assert(JSON.stringify(before)===JSON.stringify(await read('/runs/'+left+'/state')),'same state on both routes');
assert(JSON.stringify(latest)===JSON.stringify(await read('/runs/'+left+'/events')),'navigation writes no events');
return {before,dom:receipt()};
'@)
Step '12-stream-before-disconnect' ($prefix+@'
if(button('清除高亮')&&root()?.dataset.mode==='history')click('清除高亮');
const seq=Number(q('.wb-timeline-tools input').max);
await wait(()=>q('.workbench-status').innerText.includes('实时事件已连接'));
q('.wb-timeline-tools input').value=String(seq-1);
q('.wb-timeline-tools input').dispatchEvent(new Event('input',{bubbles:true}));
await wait(()=>q('[data-testid="playback-position"]')?.innerText.includes('#'+(seq-1)));
window.__recovery={id:left,seq,cursor:seq-1,before:await read('/runs/'+left+'/state'),streams:window.__observations.stream.length};
return {dom:receipt(),recovery:window.__recovery};
'@)
& $Cli emulate $page --viewport '1920x1080' --networkConditions Offline --output-format=json | Out-Null
Start-Sleep -Seconds 3
& $Cli emulate $page --viewport '1920x1080' --output-format=json | Out-Null
Step '13-stream-reconnection' @'
const prior=window.__recovery;
await wait(()=>q('.workbench-status')?.innerText.includes('实时事件已连接')
  && window.__observations.stream.slice(prior.streams).some(e=>e.lifecycle==='open'));
assert(root().dataset.runId===prior.id&&root().dataset.sequence===String(prior.cursor)&&root().dataset.mode==='history','same run and historical cursor while live stream resumes');
const opened=window.__observations.stream.slice(prior.streams);
assert(opened.some(event=>event.lifecycle==='open'&&event.url.includes('after='+prior.seq)),'real reconnect from last seen sequence');
assert(JSON.stringify(prior.before)===JSON.stringify(await read('/runs/'+prior.id+'/state')),'reconnection has no business side effect');
return {dom:receipt(),reconnect:opened};
'@
Step '14-recorded-causality' ($prefix+@'
await go(left);
click('演化推演');
const events=await read('/runs/'+left+'/events');
const change=events.find(e=>e.eventType==='WORLD_STATE_CHANGED'&&e.payload.actionOrigin==='RULE');
const candidate=change??events.find(e=>e.eventType==='WORLD_STATE_CHANGED');
assert(candidate,'persisted graph mutation');
const range=q('.wb-timeline-tools input');
range.value=String(candidate.sequence);range.dispatchEvent(new Event('input',{bubbles:true}));
(await wait(()=>q('.timeline-event[data-sequence="'+candidate.sequence+'"]'))).click();
await wait(()=>q('.wb-record summary'));
q('.wb-record summary').click();
click('查询因果链');
await wait(()=>q('.wb-record')?.innerText.includes('当前事件 #'+candidate.sequence));
assert(q('.wb-record').innerText.includes('实际变更'),'business state diff shown');
assert(q('.wb-record').innerText.includes('原因')||q('.wb-record').innerText.includes('后果'),'recorded causal traversal');
return {dom:receipt(),details:q('.wb-record').innerText,event:candidate};
'@)
Step '15-http-sse-observations' @'
return window.__observations;
'@ -NoImage
& $Cli list_network_requests $page --includePreservedRequests true --pageSize 120 --output-format=json | Set-Content -LiteralPath (Join-Path $out 'network-index.json') -Encoding utf8NoBOM
M