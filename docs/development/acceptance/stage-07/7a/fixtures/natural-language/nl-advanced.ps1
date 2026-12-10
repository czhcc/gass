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


$script=@'
location.hash='/scenarios';
const card=await until(()=>[...document.querySelectorAll('article')].find(a=>a.querySelector('h3')?.innerText==='7A 账户资金观察'));
assert(!q('section[aria-label]',card),'technical editor initially hidden');
await invoke(card,['高级业务评价配置','Advanced business evaluation']);
const editor=await until(()=>q('section[aria-label]',card));
assert(editor.innerText.includes('业务评价'),'existing editor can be opened');
const read=await get('/scenarios/'+card.id.replace('scenario-','')+'/business-evaluation');
assert(read.contract.revision===1 && read.contract.criteria.length===0,'read confirmed revision without changing it');
editor.scrollIntoView({block:'start'});
return {viewport:[innerWidth,innerHeight],browser:navigator.userAgent,revision:read.contract.revision,advancedVisible:true};
'@
Step '08-advanced' "async () => { $helpers $script }" -Image | Out-Null
