param(
  [Parameter(Mandatory=$true)][string]$Session,
  [Parameter(Mandatory=$true)][string]$Cli
)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
# Reuse the isolated browser and local authentication from the 7A driver.
$driver=[IO.File]::ReadAllText((Resolve-Path 'docs/development/acceptance/stage-07/7a/fixtures/replacement-browser.ps1').Path)
$init=$driver.Split([string[]]@('$fixture=ConvertTo-Json'),[StringSplitOptions]::None)[0]
. ([ScriptBlock]::Create($init)) -Session $Session -Cli $Cli
$fixture=ConvertTo-Json -Depth 12 -Compress -InputObject $runs
$script=@'
location.hash='/workbench?run='+fixture.parent;
const workspace=await until(()=>q("[data-testid=simulation-workbench]")?.dataset.runId===fixture.parent && q("[data-testid=simulation-workbench]"));
await invoke(workspace,['验证此方案','Validate this scheme']);
const dialog=await until(()=>q('section[aria-label="模拟验证提案"],section[aria-label="Simulation validation proposal"]'));
await until(()=>labeled(dialog,['评价时点（模拟刻）','Evaluation tick'],'input'));
fill(labeled(dialog,['评价时点（模拟刻）','Evaluation tick'],'input'),3);
return {...brief(dialog),userAgent:navigator.userAgent};
'@
Step '01-confirmation-proposal' "async () => { const fixture=$fixture; $helpers $script }" -Image | Out-Null
$script=@'
const dialog=q('section[aria-label="模拟验证提案"],section[aria-label="Simulation validation proposal"]');
await invoke(dialog,['确认并创建两支','Confirm and create both schemes']);
await invoke(dialog,['打开干预与对照方案','Open intervention and control']);
const compare=await until(()=>q('.branch-comparison'));
await invoke(compare,['运行两支至评价时点','Run both schemes to evaluation']);
const outcome=await until(()=>q('[aria-label="实际业务效果"],[aria-label="Observed business effects"]')?.innerText.includes('NO_CONDITIONS')
  && q('[aria-label="实际业务效果"],[aria-label="Observed business effects"]'));
await until(()=>compare.querySelectorAll('.comparison-graphs canvas').length>=2);
const [left,right]=[...compare.querySelectorAll('.comparison-toolbar select')].map(select=>select.value);
const data=await get('/runs/business-comparison?control='+left+'&scheme='+right+'&metric=restored-0');
assert(data.schemes.map(x=>x.criteria).join(',')==='CRITERIA_NOT_MET,CRITERIA_MET','independent outcomes');
assert(data.schemes.every(x=>x.evaluation.tick===3 && x.comparability==='COMPARABLE'),'same observed T3');
return {viewport:[innerWidth,innerHeight],left,right,observations:data.schemes.map(x=>({status:x.criteria,rank:x.rank,tick:x.evaluation.tick,version:x.evaluation.version})),summary:outcome.innerText};
'@
Step '02-device-double-graph' "async () => { const fixture=$fixture; $helpers $script }" -Image | Out-Null
$script=@'
const outcome=q('[aria-label="实际业务效果"],[aria-label="Observed business effects"]');
outcome.scrollIntoView({block:'start'});
await pause(350);
return brief(outcome);
'@
Step '03-device-actual-effects' "async () => { const fixture=$fixture; $helpers $script }" -Image | Out-Null
$script=@'
const link=q('[aria-label="实际业务效果"] a[href*="&event="],[aria-label="Observed business effects"] a[href*="&event="]');
assert(link,"historical evidence link");
const target=new URLSearchParams(link.hash.split('?')[1]);
const prior=await get('/runs/'+target.get('run')+'/events');
link.click();
await until(()=>q('[data-testid="simulation-workbench"]')?.dataset.runId===target.get('run'));
const history=await until(()=>q('[data-testid="simulation-workbench"][data-mode="history"][data-sequence="'+target.get('event')+'"]'));
await pause(300);
const after=await get('/runs/'+target.get('run')+'/events');
assert(JSON.stringify(prior)===JSON.stringify(after),"historical read emitted no events");
return {viewport:[innerWidth,innerHeight],id:target.get('run'),sequence:+target.get('event'),version:+history.dataset.version,
  mode:history.dataset.mode,before:prior.length,after:after.length,visible:document.body.innerText.slice(0,1800)};
'@
Step '04-readonly-reference' "async () => { const fixture=$fixture; $helpers $script }" -Image | Out-Null
$script=@'
const [control,alternative,b,failed]=fixture.propagation;
location.hash='/workbench?run='+control+'&control='+control+'&scheme='+alternative;
const compare=await until(()=>q('.branch-comparison'));
await until(()=>[...compare.querySelectorAll('.comparison-toolbar select')].map(s=>s.value).join(',')===control+','+alternative);
const panel=await until(()=>q('[aria-label="实际业务效果"],[aria-label="Observed business effects"]'));
const ranking=await until(()=>labeled(panel,['按业务指标排名','Ranking metric'],'select'));
q('details',panel).open=true;
for(const run of [b,failed,fixture.pending]) await until(()=>q('input[type=checkbox][value="'+run+'"]',panel)).then(element=>element.click());
fill(ranking,JSON.stringify(["affected",""]),'change');
await invoke(panel,['评价所选方案','Evaluate selected schemes']);
await until(()=>panel.innerText.includes('75%') && /有限可比|Limited comparison/.test(panel.innerText));
q('details',panel).open=false;
panel.scrollIntoView({block:'start'});
await pause(350);
const witness=await get('/runs/business-comparison?control='+control+'&scheme='+alternative+'&scheme='+b+'&scheme='+failed+'&scheme='+fixture.pending+'&metric=affected');
assert(witness.schemes.map(x=>x.rank??'-').join(',')==='2,1,2,-,-','rank and ties');
return {viewport:[innerWidth,innerHeight],runs:witness.schemes.map(x=>[x.runId,x.rank,x.comparability]),visible:panel.innerText};
'@
Step '05-propagation-ranking' "async () => { const fixture=$fixture; $helpers $script }" -Image | Out-Null
$script=@'
const panel=q('[aria-label="实际业务效果"],[aria-label="Observed business effects"]');
const limited=[...panel.querySelectorAll('strong')].find(item=>/失败方案|Failed/.test(item.textContent));
assert(limited,'failure is visible with evidence');
limited.scrollIntoView({block:'center'});
await pause(350);
return {viewport:[innerWidth,innerHeight],results:panel.innerText};
'@
Step '06-limited-schemes' "async () => { const fixture=$fixture; $helpers $script }" -Image | Out-Null
$script=@'
const {control}=fixture.device, other=fixture.differentTickRun;
location.hash='/workbench?run='+control+'&control='+control+'&scheme='+other;
const panel=await until(()=>q('[aria-label="实际业务效果"],[aria-label="Observed business effects"]'));
await until(()=>/实际评价时点不同|Different observation time/.test(panel.innerText));
panel.scrollIntoView({block:'start'});
await pause(350);
return {viewport:[innerWidth,innerHeight],control,other,results:panel.innerText};
'@
Step '07-incompatible-observation-tick' "async () => { const fixture=$fixture; $helpers $script }" -Image | Out-Null
