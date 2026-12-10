param(
  [string]$Session='nl-review',
  [Parameter(Mandatory=$true)][string]$Cli
)
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath "backend/target/stage7a/$Session").Path
$obs=Join-Path $root 'browser'
New-Item -ItemType Directory -Path $obs -Force | Out-Null
$runs=Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $root 'inputs.json') | ConvertFrom-Json -Depth 100
$origin=$runs.url
$ctx="gass-7a-$Session"
& $Cli new_page ($origin+'/#/') --isolatedContext $ctx --output-format=json | Out-Null
if ($LASTEXITCODE) {throw 'Could not create isolated Chromium tab'}
$list=& $Cli list_pages --output-format=json | ConvertFrom-Json
$page=($list.pages | Where-Object {$_.isolatedContext -eq $ctx -and $_.url.StartsWith($origin)} | Select-Object -Last 1).id
if (!$page) {throw 'Chromium tab identity unavailable'}
function Step($name,$code,[switch]$Image,[switch]$Sensitive) {
  $source=Join-Path $obs "$name.js"
  [IO.File]::WriteAllText($source, $code, [Text.UTF8Encoding]::new($false))
  try {
    $result=& $Cli evaluate_script --pageId $page --sourcePath $source --output-format=json
    if ($LASTEXITCODE -or ($result -join ' ') -match 'Error:|Assertion:|Timed out|Script evaluation error') {
      if ($Sensitive) {throw 'Could not authenticate isolated fixture'}
      throw "Chromium observation $name failed: $($result -join ' ')"
    }
    if (!$Sensitive) {
      $result | Set-Content -Encoding utf8NoBOM -LiteralPath (Join-Path $obs "$name.json")
      if ($Image) {
        & $Cli take_screenshot $page --format png --filePath (Join-Path $obs "$name.png") --output-format=json | Out-Null
        if ($LASTEXITCODE) {throw "Could not record Chromium screenshot $name"}
      }
    }
    return $result
  } finally {
    if ($Sensitive -and (Test-Path -LiteralPath $source)) {Remove-Item -LiteralPath $source}
  }
}
& $Cli emulate $page --viewport '1440x900' --output-format=json | Out-Null
$local=Get-Content -Encoding UTF8 -LiteralPath (Join-Path $root 'access.local.txt')
$cred=@{username=(($local | Where-Object {$_.StartsWith('Username ')}).Substring(9)); password=(($local | Where-Object {$_.StartsWith('Password ')}).Substring(9))} | ConvertTo-Json -Compress
$auth=Step 'local-auth' "async () => ({ status: (await fetch('/api/auth/login', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify($cred)})).status })" -Sensitive
if (($auth -join ' ') -notmatch '200') {throw 'Isolated authentication rejected'}
& $Cli navigate_page $page --type reload --ignoreCache true --output-format=json | Out-Null
$helpers=@'
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const q=(s,n=document)=>n.querySelector(s);
const assert=(b,msg)=>{if(!b)throw Error("Assertion: "+msg);};
const until=async fn=>{for(let attempt=0;attempt<160;attempt++){const v=fn(); if(v)return v; await pause(75);} throw Error("Timed out: "+document.body.innerText.slice(-1500));};
const btn=(n,labels)=>[...n.querySelectorAll("button")].find(b=>labels.includes(b.textContent.trim()));
const invoke=async(n,labels)=>{const b=await until(()=>btn(n,labels)&&!btn(n,labels).disabled&&btn(n,labels)); b.click(); await pause(50);};
const labeled=(n,labels,kind)=>[...n.querySelectorAll("label")].find(l=>labels.some(s=>l.firstChild?.textContent.trim()===s))?.querySelector(kind);
const fill=(el,s,event="input")=>{assert(el,"form control"); el.value=String(s); el.dispatchEvent(new Event(event,{bubbles:true}));};
const get=async path=>{const r=await fetch("/api"+path); assert(r.ok,"HTTP "+r.status+" "+path); return r.json();};
const brief=(node)=>({viewport:[innerWidth,innerHeight],text:node.innerText,run:q("[data-testid=simulation-workbench]")?.dataset.runId});
'@

$payload=ConvertTo-Json -Depth 15 -Compress -InputObject $runs
$common = @'
const setup=async (key)=>{
  location.hash='/worlds'; await pause(125); location.hash='/scenarios';
  const form=await until(()=>q('form')&&[...document.forms].find(f=>labeled(f,['场景名称','Scenario name'],'input')));
  const world=labeled(form,['世界','World'],'select');
  await until(()=>[...world.options].some(o=>o.value===fixture.worlds[key]));
  fill(world,fixture.worlds[key],'change');
  fill(labeled(form,['模型','Model'],'select'),fixture.model,'change');
  fill(labeled(form,['场景名称','Scenario name'],'input'),fixture.names[key]);
  const objective=labeled(form,['推演目标','Simulation objective','Objective'],'textarea');
  fill(objective,''); await pause(100); fill(objective,fixture.goals[key]);
  const draft=await until(()=>q('section[aria-label="业务目标草案"], section[aria-label="Business objective draft"]',form));
  assert(draft,'draft is in original scenario form');
  if(key==='device'){
    const grant=[...form.querySelectorAll('fieldset label')].find(l=>l.textContent.includes('ENABLE_BACKUP'));
    assert(grant,'registered authorized backup Action'); if(!q('input',grant).checked) q('input',grant).click();
  }
  if(key==='bank'&&!q('input[type=checkbox]',draft).checked)q('input[type=checkbox]',draft).click();
  await invoke(draft,['生成业务评价草案','Draft business evaluation']);
  const clarification=await until(()=>q('textarea',draft)&&q('[role=status]',draft)&&q('textarea',draft));
  if(fixture.clarifications[key]){
    fill(clarification,fixture.clarifications[key]);
    await invoke(draft,['生成业务评价草案','Draft business evaluation']);
    await until(()=>btn(draft,['确认业务草案','Confirm business draft']));
  }
  draft.scrollIntoView({block:'center'});
  if(key==='impact')assert(!btn(draft,['确认业务草案','Confirm business draft'])&&draft.innerText.includes('受到传播影响'),'impact clarification visible');
  return {key,form,draft};
};
const publish=async (key)=>{
  const {form,draft}=await setup(key);
  await invoke(draft,['确认业务草案','Confirm business draft']);
  const view=draft.innerText;
  await invoke(form,['创建主从 Agent 场景','Create hierarchical scenario']);
  const item=await until(()=>{const selected=new URLSearchParams(location.hash.split('?')[1]).get('scene'); return selected && document.getElementById('scenario-'+selected);});
  assert(!item.querySelector('section[aria-label]'),'advanced form initially closed');
  const scene=item.id.replace('scenario-','');
  await invoke(item,['创建暂停运行','Create paused run']);
  const run=await until(()=>new URLSearchParams(location.hash.split('?')[1]).get('run'));
  const [wb,definition,events]=await Promise.all([get('/runs/'+run+'/workbench'),get('/scenarios/'+scene),get('/runs/'+run+'/events')]);
  assert(definition.objective===fixture.goals[key] && definition.name===fixture.names[key],'preserved original objective');
  if(key==='path'){
    assert(wb.evaluationPolicy.objectiveContract.proof==='PATH_RANKING'&&wb.evaluationPolicy.objectiveContract.binding.from===fixture.pathStart,'frozen bound graph proof');
    assert(!events.some(e=>e.eventType.includes('ACTION'))&&wb.stateVersion===0,'no implicit instrument or Action');
    await until(()=>q('[data-testid=simulation-workbench]'));
    return {key,run,scene,summary:view,proof:wb.evaluationPolicy.objectiveContract,events:events.map(e=>e.eventType)};
  }
  const result=await get('/runs/'+run+'/business-evaluation');
  assert(result.contract.revision===1&&result.contract.objective===fixture.goals[key],'confirmed revision frozen at run creation');
  if(key==='bank'){
    const currency=fixture.account.properties.currency;
    const balance=fixture.account.properties.balanceMinor;
    assert(result.values.some(v=>v.group===currency&&Number(v.value)===balance),'independently rechecked grouped opening balance '+JSON.stringify(result.values));
  }
  if(key==='device') assert(result.status==='NOT_REACHED'&&result.contract.tick===3,'future observation not preempted');
  location.hash='/workbench?run='+run;
  await until(()=>q('[data-testid=simulation-workbench]'));
  return {key,run,scene,summary:view,contract:result.contract,status:result.status,values:result.values};
};
'@
$points=@(
  @{name='01-device-draft';key='device';operation='setup';image=$true},
  @{name='02-device-run';key='device';operation='publish';image=$true},
  @{name='03-path-draft';key='path';operation='setup';image=$true},
  @{name='04-path-run';key='path';operation='publish';image=$true},
  @{name='05-impact-clarification';key='impact';operation='setup';image=$true},
  @{name='06-bank-draft';key='bank';operation='setup';image=$true},
  @{name='07-bank-run';key='bank';operation='publish';image=$true}
)
foreach($point in $points){
  $key=$point.key
  if($point.operation -eq 'setup'){
    $end="const built=await setup('$key'); return {viewport:[innerWidth,innerHeight], draft:built.draft.innerText};"
  }else{
    $end="return await publish('$key');"
  }
  Step $point.name "async () => { const fixture=$payload; $helpers $common $end }" -Image:$point.image | Out-Null
}
