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
const workbench=()=>q("[data-testid=simulation-workbench]");
const report=()=>q('section[aria-label="业务报告"]');
const comparison=()=>q('section[aria-label="实际业务效果"]');
const navigate=async (run, query="")=>{
  location.hash="/workbench?run="+run+query;
  await until(()=>workbench()?.dataset.runId===run);
};
const ready=async phrase=>{
  await invoke(workbench(),["业务视角","Business view"]);
  return until(()=>report()?.innerText.includes(phrase) && report());
};
const businessText=node=>({viewport:[innerWidth,innerHeight],run:workbench().dataset.runId,
  sequence:+workbench().dataset.sequence,version:+workbench().dataset.version,text:node.innerText});
'@
$script=@'
await navigate(fixture.parent);
await invoke(workbench(),["研判分析","Analysis"]);
const view=await ready("干预后仍需关注");
const headline=q(".report-conclusion",view).innerText;
assert(/设备 D.*T3.*流程 C.*运行中.*流程 C.*已停机/.test(headline),"named action and both evaluated process states");
const remaining=q('section[aria-label="剩余问题及风险标记"]',view).innerText;
assert(remaining.includes("设备 A") && remaining.includes("设备 B") && !remaining.includes("流程 C"),"post-intervention issues, not parent issues");
assert(view.innerText.includes("状态证据") && view.innerText.includes("措施收据"),"available state and receipt links");
return {...businessText(view),headline,remaining};
'@
Step '01-device-business' "async () => { const fixture=$fixture; $helpers $common $script }" -Image | Out-Null
$script=@'
const before=await get("/runs/"+fixture.parent+"/events");
await navigate(fixture.parent,"&event="+fixture.device.cut);
await until(()=>workbench()?.dataset.mode==="history"
  && workbench()?.dataset.sequence===String(fixture.device.cut)
  && q(".wb-canvas-title")?.textContent.includes("#"+fixture.device.cut));
const view=await ready("实施效果待验证");
assert(!view.innerText.includes("干预后仍需关注") && !view.innerText.includes("后续模拟验证"),"historical candidate stays unverified");
assert(JSON.stringify(before)===JSON.stringify(await get("/runs/"+fixture.parent+"/events")),"no journal write");
return {...businessText(view),journalCount:before.length};
'@
Step '02-device-historical' "async () => { const fixture=$fixture; $helpers $common $script }" -Image | Out-Null
$script=@'
const view=await ready("实施效果待验证");
const location=await until(()=>[...view.querySelectorAll("button")].find(b=>/T1\/v3 #42/.test(b.textContent)));
location.click();
await until(()=>workbench()?.dataset.sequence==="42"
  && q(".workbench-panels button[aria-pressed=true]")?.textContent.trim()==="证据");
assert(q(".wb-canvas-title").textContent.includes("#42"),"authored technical evidence and exact graph snapshot");
return businessText(q(".workbench-insights"));
'@
Step '03-technical-evidence' "async () => { const fixture=$fixture; $helpers $common $script }" -Image | Out-Null
$script=@'
const [control,scheme,b,failed]=fixture.propagation;
await navigate(control,"&control="+control+"&scheme="+scheme);
const panel=await until(()=>comparison());
const rank=await until(()=>labeled(panel,["按业务指标排名"],"select"));
const picker=q("form details",panel);
picker.open=true;
for(const run of [b,failed,fixture.pending]) await until(()=>q('input[value="'+run+'"]',picker)).then(input=>input.click());
fill(rank,JSON.stringify(["affected",""]),"change");
await invoke(panel,["评价所选方案"]);
await until(()=>q(".scheme-conclusion",panel).innerText.includes("75%") && panel.innerText.includes("C → D"));
const headline=q(".scheme-conclusion",panel).innerText;
assert(/控制 A.*减少 3.*75%/.test(headline),"authoritative count and percentage");
assert(panel.innerText.includes("有限可比") && panel.innerText.includes("不可比"),"failed and pending schemes remain excluded");
const cause=[...panel.querySelectorAll("a")].find(a=>a.innerText.includes("起因"));
const effect=[...panel.querySelectorAll("a")].find(a=>a.innerText.includes("实际影响"));
assert(cause?.hash.includes(b) && effect?.hash.includes(b),"both evidence links belong to the actual alternative");
picker.open=false;
return {...businessText(panel),headline, cause:cause.hash, effect:effect.hash};
'@
Step '04-propagation-business' "async () => { const fixture=$fixture; $helpers $common $script }" -Image | Out-Null
$script=@'
await navigate(fixture.path);
await invoke(workbench(),["研判分析"]);
const view=await ready("最多涉及 2 名人员");
const headline=q(".report-conclusion",view).innerText;
assert(headline.includes("2 条并列路径") && headline.includes("授权图谱"),"path answer is bounded with the actual ties");
return {...businessText(view),headline};
'@
Step '05-path-business' "async () => { const fixture=$fixture; $helpers $common $script }" -Image | Out-Null
$script=@'
await navigate(fixture.bank);
await invoke(workbench(),["演化推演"]);
const view=await ready("CNY 0.01");
const headline=q(".report-conclusion",view).innerText;
assert(headline.includes("USD 2.25") && headline.includes("2 笔") && headline.includes("同币种借贷相抵"),"exact transfers and balancing");
assert(view.innerText.includes("CNY 12,000,000.00") && view.innerText.includes("USD 12,000,000.00"),"totals by currency");
assert(!view.innerText.includes("1200000000") && view.textContent.includes("1200000000"),"raw amounts kept in the collapsed detail");
return {...businessText(view),headline};
'@
Step '06-bank-business' "async () => { const fixture=$fixture; $helpers $common $script }" -Image | Out-Null
