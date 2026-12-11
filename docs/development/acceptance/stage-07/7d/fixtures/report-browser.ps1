param(
  [Parameter(Mandatory=$true)][string]$Session,
  [Parameter(Mandatory=$true)][string]$Cli
)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$driver=[IO.File]::ReadAllText((Resolve-Path 'docs/development/acceptance/stage-07/7a/fixtures/replacement-browser.ps1').Path)
$init=$driver.Split([string[]]@('$fixture=ConvertTo-Json'),[StringSplitOptions]::None)[0]
. ([ScriptBlock]::Create($init)) -Session $Session -Cli $Cli
$fixture=ConvertTo-Json -Depth 12 -Compress -InputObject $runs
$common=@'
const business=()=>q('section[aria-label="业务报告"], section[aria-label="Business report"]');
const workbench=()=>q('[data-testid=simulation-workbench]');
const comparePanel=()=>q('section[aria-label="实际业务效果"], section[aria-label="Observed business effects"]');
const qAll=s=>document.querySelectorAll(s);
const navigate=async (id, query='')=>{
  location.hash='/workbench?run='+id+query;
  await until(()=>workbench()?.dataset.runId===id);
};
const ready=async fragment=>{
  await invoke(workbench(),['业务视角','Business view']);
  return until(()=>business()?.innerText.includes(fragment) && business());
};
const visible=element=>{
  const box=element?.getBoundingClientRect();
  return box && box.width>0 && box.height>0 && box.top>=0 && box.bottom<=innerHeight;
};
function coordinate(){
  return {runId:workbench()?.dataset.runId, mode:workbench()?.dataset.mode,
    version:workbench()?.dataset.version, sequence:workbench()?.dataset.sequence};
}
'@
$script=@'
await navigate(fixture.parent);
const section=await ready('后续模拟验证');
assert(visible(q('.workbench-toolbar')) && visible(q('.workbench-timeline')), 'five-region viewport');
return {...brief(section), ...coordinate(),userAgent:navigator.userAgent};
'@
Step '01-device-business-1440' "async () => { const fixture=$fixture; $helpers $common $script }" -Image | Out-Null
$script=@'
const section=await ready('研判发现');
const button=await until(()=>q('button.report-location',section));
const label=button.textContent.trim();
button.click();
await until(()=>q('button[aria-pressed=true]',q('.workbench-panels'))?.textContent.trim()==='证据');
await until(()=>q('.wb-canvas-title')?.textContent.includes('#'+label.split('#').at(-1)));
assert(/技术视角/.test(workbench().innerText),'technical switch');
return {viewport:[innerWidth,innerHeight],...coordinate(),location:label,text:q('.workbench-insights').innerText};
'@
Step '02-device-technical-evidence' "async () => { const fixture=$fixture; $helpers $common $script }" -Image | Out-Null
$script=@'
const before=await get('/runs/'+fixture.parent+'/events');
await navigate(fixture.parent,'&event='+fixture.device.cut);
await until(()=>workbench()?.dataset.mode==='history'
  && workbench()?.dataset.sequence===String(fixture.device.cut)
  && q('.wb-canvas-title')?.textContent.includes('#'+fixture.device.cut));
const archived=await ready('实施效果尚未验证');
assert(!archived.innerText.includes('后续模拟验证'),'historical report excludes later branch outcomes');
const after=await get('/runs/'+fixture.parent+'/events');
assert(JSON.stringify(before)===JSON.stringify(after),'report and evidence operations left the journal unchanged');
return {viewport:[innerWidth,innerHeight],...coordinate(),before:before.length,after:after.length, text:archived.innerText};
'@
Step '03-device-historical-report' "async () => { const fixture=$fixture; $helpers $common $script }" -Image | Out-Null
$script=@'
const {control,scheme}=fixture.device;
await navigate(control,'&control='+control+'&scheme='+scheme);
const comparison=await until(()=>q('.branch-comparison'));
await invoke(comparison,['比较当前状态','Compare current states']);
await until(()=>qAll('.comparison-graphs canvas').length>=2);
await until(()=>comparePanel()?.innerText.includes('达到业务条件'));
return {viewport:[innerWidth,innerHeight],...coordinate(),graphs:[...qAll('.comparison-graphs article')].map(a=>a.dataset.runId),text:comparePanel().innerText};
'@
Step '04-device-comparison-1440' "async () => { const fixture=$fixture; $helpers $common $script }" -Image | Out-Null
$script=@'
const graphs=await until(()=>q('.comparison-graphs'));
graphs.scrollIntoView({block:'center'});
await pause(200);
assert(graphs.querySelectorAll('canvas').length>=2 && visible(graphs),'both real device graphs are visible');
return {viewport:[innerWidth,innerHeight],...coordinate(),graphs:[...graphs.querySelectorAll('article')].map(a=>a.dataset.runId)};
'@
Step '04b-device-double-graph-1440' "async () => { const fixture=$fixture; $helpers $common $script }" -Image | Out-Null
$script=@'
const [control,alternative,b,failed]=fixture.propagation;
await navigate(control,'&control='+control+'&scheme='+alternative);
const comparison=await until(()=>q('.branch-comparison'));
await until(()=>qAll('.comparison-toolbar select').length===2);
const report=await until(()=>comparePanel());
const ranking=await until(()=>labeled(report,['按业务指标排名','Ranking metric'],'select'));
const picker=q('form details',report);
picker.open=true;
for(const run of [b,failed,fixture.pending]) await until(()=>q('input[value="'+run+'"]',picker)).then(input=>input.click());
fill(ranking,JSON.stringify(["affected",""]),'change');
await invoke(report,['评价所选方案','Evaluate selected schemes']);
await until(()=>report.innerText.includes('75%') && report.innerText.includes('有限可比') && report.innerText.includes('不可比'));
picker.open=false;
q('.scheme-chart',report).open=true;
return {viewport:[innerWidth,innerHeight],...coordinate(),text:report.innerText};
'@
Step '05-propagation-comparison-1440' "async () => { const fixture=$fixture; $helpers $common $script }" -Image | Out-Null
$script=@'
await navigate(fixture.path);
await invoke(workbench(),['研判分析','Analysis']);
const view=await ready('最高计数');
assert(/最高计数\s*2/.test(view.innerText),'real ranked result');
assert(/并列\s*2/.test(view.innerText),'real tied result');
assert(!view.innerText.includes('行动获准'),'pure path inquiry contains no approved action');
return {...brief(view),...coordinate()};
'@
Step '06-path-report-1440' "async () => { const fixture=$fixture; $helpers $common $script }" -Image | Out-Null
$script=@'
await navigate(fixture.bank);
await invoke(workbench(),['演化推演','Evolution']);
const view=await ready('分币种余额总额');
assert(view.innerText.includes('CNY') && view.innerText.includes('USD'),'currencies are separate');
assert(view.innerText.includes('行动获准'),'observed transfers');
return {...brief(view),...coordinate()};
'@
Step '07-bank-report-1440' "async () => { const fixture=$fixture; $helpers $common $script }" -Image | Out-Null
& $Cli emulate $page --viewport '1920x1080' --output-format=json | Out-Null
$script=@'
await navigate(fixture.parent);
await invoke(workbench(),['研判分析','Analysis']);
const view=await ready('后续模拟验证');
assert(visible(q('.workbench-toolbar')) && visible(q('.workbench-timeline')), 'large viewport');
const switcher=await until(()=>btn(workbench(),['技术视角','Technical view']));
switcher.focus();
assert(document.activeElement===switcher,'keyboard focus');
return {...brief(view),...coordinate()};
'@
Step '08-device-business-1920' "async () => { const fixture=$fixture; $helpers $common $script }" -Image | Out-Null
$script=@'
const [control,alternative]=fixture.propagation;
await navigate(control,'&control='+control+'&scheme='+alternative);
const comparison=await until(()=>q('.branch-comparison'));
await invoke(comparison,['比较当前状态','Compare current states']);
await until(()=>document.querySelectorAll('.comparison-graphs canvas').length>=2);
const graphs=q('.comparison-graphs');
graphs.scrollIntoView({block:'center'});
await pause(200);
assert(visible(graphs),'both real propagation graphs are visible');
return {viewport:[innerWidth,innerHeight],...coordinate(),text:comparePanel().innerText};
'@
Step '09-propagation-double-graph-1920' "async () => { const fixture=$fixture; $helpers $common $script }" -Image | Out-Null
$script=@'
await navigate(fixture.path);
await invoke(workbench(),['研判分析','Analysis']);
await invoke(document,['English']);
const view=await ready('Highest count');
assert(view.innerText.includes('Tied paths'),'English report');
location.hash='/studio?run='+fixture.path;
await until(()=>!workbench() && document.body.innerText.includes('Simulation'));
return {viewport:[innerWidth,innerHeight], oldRoute:location.hash,run:fixture.path};
'@
Step '10-language-and-legacy-route' "async () => { const fixture=$fixture; $helpers $common $script }" -Image | Out-Null
