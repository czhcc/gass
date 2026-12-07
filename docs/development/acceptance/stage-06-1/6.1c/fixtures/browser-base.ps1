param([string]$Cli, [string]$RunDirectory='backend/target/stage61-6c/checkpoint', [switch]$Reuse)
$ErrorActionPreference='Stop'
$OutputEncoding=[Text.Encoding]::UTF8
[Console]::OutputEncoding=[Text.Encoding]::UTF8
$preview=(Resolve-Path $RunDirectory).Path
$out=Join-Path $preview 'browser'
New-Item -ItemType Directory -Force $out | Out-Null
$run=Get-Content (Join-Path $preview 'runs.json') -Raw -Encoding utf8 | ConvertFrom-Json
$origin=$run.frontend
$context='stage61c-'+([uri]$origin).Port
$url=$origin+'/#/workbench?run='+$run.device.parent
if (!$Reuse) {
  & $Cli new_page ($origin+'/#/') --isolatedContext $context --output-format=json | Out-Null
  if ($LASTEXITCODE) {throw 'Create Chromium page failed'}
}
$list=(& $Cli list_pages --output-format=json | ConvertFrom-Json)
$page=($list.pages | Where-Object {$_.url.StartsWith($origin) -and $_.isolatedContext -eq $context} | Select-Object -Last 1).id
if (!$page) {throw 'No isolated Chromium page'}
& $Cli emulate $page --viewport '1440x900' --output-format=json | Out-Null
if ($LASTEXITCODE) {throw 'Set Chromium viewport failed'}
function Read-Browser($script, $label, $Sensitive=$false) {
  if ($Sensitive) {
    $source=Join-Path $out 'auth.local.js'
  } else {
    $source=Join-Path $out ($label+'.js')
  }
  [IO.File]::WriteAllText($source, $script, [Text.UTF8Encoding]::new($false))
  try {
    $output = & $Cli evaluate_script --pageId $page --sourcePath $source --output-format=json
    if ($LASTEXITCODE -or ($output -join ' ') -match '"text":"(?:Error|TypeError|ReferenceError|SyntaxError|DOMException):|Stage61C assertion|Timed out|Script evaluation error') {
      if ($Sensitive) {throw 'Preview authentication failed'}
      throw "Browser step $label failed $($output -join ' ')"
    }
    return ($output | ConvertFrom-Json -Depth 100)
  } finally {
    if ($Sensitive -and (Test-Path -LiteralPath $source)) { Remove-Item -LiteralPath $source }
  }
}
$creds=ConvertTo-Json -Compress @{username=$run.device.operator; password=(Get-Content (Join-Path $preview 'access.local.txt') | Where-Object {$_.StartsWith('Password ')}).Substring(9)}
if (!$Reuse) {
  $auth=Read-Browser "async () => ({ status: (await fetch('/api/auth/login', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify($creds)})).status })" 'auth' $true
  if (($auth | ConvertTo-Json -Depth 10) -notmatch '200') {throw 'Local authentication failed'}
  & $Cli navigate_page $page --type reload --ignoreCache true --output-format=json | Out-Null
}
$helpers=@'
const q=(selector)=>document.querySelector(selector);
const root=()=>q('[data-testid="simulation-workbench"]');
const assert=(ok, detail)=>{if(!ok)throw Error('Stage61C assertion: '+detail)};
const wait=async (fn)=>{for(let i=0;i<170;i++){const v=fn();if(v)return v;await new Promise(r=>setTimeout(r,65))}throw Error('Timed out: '+document.body.innerText.slice(-1800))};
const button=(name, node=root()||document)=>[...node.querySelectorAll('button')].find(b=>b.textContent.trim()===name);
const click=(name)=>{const b=button(name);assert(b&&!b.disabled,'enabled button '+name);b.click()};
const choose=(selector,value)=>{const p=q(selector);assert(p,selector);p.value=value;p.dispatchEvent(new Event('change',{bubbles:true}))};
const fill=(selector,value)=>{const p=q(selector);assert(p,selector);p.value=value;p.dispatchEvent(new Event('input',{bubbles:true}))};
const receipt=()=>({position:{...root()?.dataset},toolbar:q('.workbench-status')?.innerText,canvas:[...document.querySelectorAll('.workbench-cytoscape')].map(n=>({...n.dataset})),
  timeline:[...document.querySelectorAll('.timeline-event')].map(n=>({track:n.dataset.track,sequence:n.dataset.sequence,type:n.title})),
  viewport:[innerWidth,innerHeight],height:document.documentElement.scrollHeight,
  panels:[...document.querySelectorAll('.workbench-graph, .workbench-insights, .workbench-timeline')].map(n=>[n.className,n.getBoundingClientRect().toJSON()])});
const go=async(id)=>{location.hash='/workbench?run='+id;await wait(()=>root()?.dataset.runId===id&&root()?.dataset.version!==undefined)};
const read=async(path)=>{const result=await fetch('/api'+path); assert(result.ok,path); return result.json()};
'@
function Step($name,$script,[switch]$NoImage) {
  $nl=[Environment]::NewLine
  $obs=Read-Browser ("async () => {"+$nl+$helpers+$nl+$script+$nl+"}") $name
  $obs | ConvertTo-Json -Depth 100 | Set-Content -LiteralPath (Join-Path $out ($name+'.json')) -Encoding utf8NoBOM
  if (!$NoImage) {
    & $Cli take_screenshot $page --format png --filePath (Join-Path $out ($name+'.png')) --output-format=json | Out-Null
    if ($LASTEXITCODE) {throw "Screenshot $name failed"}
  }
  Write-Output $name
}
