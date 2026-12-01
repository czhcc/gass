import { pathToFileURL } from "node:url";
const { default: WebSocket } = await import(pathToFileURL(process.env.GASS_REVIEW_WS_MODULE).href);
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { createServer } from 'node:http';
import { createReadStream } from 'node:fs';
import { readFile, writeFile, mkdir } from 'node:fs/promises';
import { dirname, extname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { setTimeout as wait } from 'node:timers/promises';

const root = dirname(fileURLToPath(import.meta.url));
const chrome = process.env.GASS_REVIEW_CHROME;
const runFor = id => ({ id, objective: 'Explain the document review', scenarioId: id,
  status: 'COMPLETED', step: 2, maxSteps: 5, version: 1, terminationReason: 'OBJECTIVE_REVIEW_COMPLETED' });
const stateFor = (id, seq) => ({ runId: id, version: seq > 0 ? 1 : 0, simulationTime: seq >= 2 ? 2 : seq,
  entities: [{ id: 'evidence_doc_17', type: 'DOCUMENT', name: 'Reviewer document', properties: {} }], relations: [] });
function eventsFor(id) {
  const event = (sequence, eventType, payload) => ({ runId: id, sequence, eventType, payload,
    simulationTime: sequence === 1 ? 1 : 2, agentId: null });
  const review = { conclusion: 'Source evidence_doc_17 was inspected.', evidenceSequences: [1], limitations: 'Fixture only.' };
  if (id === 'modern') Object.assign(review, { history: 'Reviewer applied the operation.',
    finalState: 'The resulting relationship is disabled.' });
  return [
    event(1, 'ACTION_ACCEPTED', { actionType: 'MARK_REVIEWED', targetId: 'evidence_doc_17', code: 'ACCEPTED' }),
    event(2, 'SCENARIO_EVALUATED', { outcome: { result: 'NO_CONDITIONS', evaluatedRound: 2, version: 1, conditions: [] } }),
    event(3, 'OBJECTIVE_REVIEWED', { review, status: 'AVAILABLE', mode: 'MOCK' }),
    event(4, 'RUN_COMPLETED', { reasonCode: 'OBJECTIVE_REVIEW_COMPLETED' }),
  ];
}
const findButton = label => '[...document.querySelectorAll("button")].find(b=>b.textContent.trim()==='+JSON.stringify(label)+')';
const panelText = 'document.querySelector("[aria-label=\'Objective results\']")?.innerText';
const position = 'Number(document.querySelector("input[type=range]").value)';
const evs = '[...document.querySelectorAll("[aria-label=\'Event list\'] button")].map(b=>b.textContent.trim())';

async function browser(version) {
  const requests = [];
  const streams = new Set();
  const dist = join(root, version, 'frontend', 'dist');
  const server = createServer((req, res) => {
    const url = new URL(req.url, 'http://localhost');
    if (!url.pathname.startsWith('/api/')) {
      const file = join(dist, url.pathname === '/' ? 'index.html' : url.pathname.slice(1));
      const mime = { '.html': 'text/html', '.css': 'text/css', '.js': 'text/javascript' }[extname(file)];
      if (!mime) return res.writeHead(404).end();
      res.setHeader('Content-Type', mime);
      const stream = createReadStream(file);
      stream.on('error', () => res.writeHead(404).end());
      stream.pipe(res);
      return;
    }
    requests.push([req.method, url.pathname + url.search]);
    const json = data => res.writeHead(200, { 'Content-Type': 'application/json' }).end(JSON.stringify(data));
    if (url.pathname === '/api/auth/me') return json({ username: 'reviewer-fixture' });
    if (url.pathname === '/api/branches') return json([]);
    if (url.pathname === '/api/runs') return json(['modern','legacy'].map(runFor));
    const [, id, endpoint] = url.pathname.match(/^\/api\/runs\/(modern|legacy)(?:\/([^/]+))?$/) ?? [];
    if (!id) return json([]);
    const events = eventsFor(id);
    switch(endpoint) {
      case 'events': return json(events.slice(0,3));
      case 'state': return json(stateFor(id, 3));
      case 'replay': return json(stateFor(id, Number(url.searchParams.get('sequence'))));
      case 'agents': case 'tasks': return json([]);
      case 'action-capabilities': return json({ version: 1, agents: [] });
      case 'evaluation': return json({});
      case 'stream':
        res.writeHead(200, { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-cache' });
        res.flushHeaders();
        for (const event of [events[2], events[3], events[3]]) {
          res.write('id: ' + event.sequence + '\nevent: simulation\ndata: ' + JSON.stringify(event) + '\n\n');
        }
        streams.add(res);
        res.on('close', () => streams.delete(res));
        return;
      default: return json(runFor(id));
    }
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const port = server.address().port;
  const profile = join(root, version, 'browser-profile-'+Date.now());
  await mkdir(profile, { recursive: true });
  const launch = spawn(chrome, ['--headless=new','--remote-debugging-port=0','--no-first-run','--disable-gpu','--no-sandbox','--disable-extensions','--disable-background-networking',
    '--no-proxy-server','--user-data-dir='+profile,'about:blank'], { stdio: ['ignore','ignore','pipe'], windowsHide: true });
  launch.stderr.on('data',chunk=>process.stderr.write(chunk));
  let ws;
  const started = new Date().toISOString();
  const log = [];
  let exitCode = 1;
  try {
    let cdpPort;
    for(let i=0;i<100 && !cdpPort;i++) {
      try { cdpPort = (await readFile(join(profile,'DevToolsActivePort'),'utf8')).split('\n')[0]; }
      catch { await wait(100); }
    }
    assert(cdpPort, 'Chromium did not expose DevTools');
    const cdpUrl = 'http://127.0.0.1:' + cdpPort;
    const [target] = await (await fetch(cdpUrl + '/json/list', { signal: AbortSignal.timeout(5000) })).json(); console.log(version+' DevTools target established');
    console.log(target); ws = new WebSocket(target.webSocketDebuggerUrl);
    await new Promise((resolve,reject) => {
      ws.addEventListener('open', () => { console.log('WS open'); resolve(); }, { once:true }); setTimeout(() => reject(Error('WS open timed out')), 5000).unref();
      ws.addEventListener('error', reject, { once:true });
    });
    let key = 0;
    const pending = new Map();
    ws.addEventListener('message', ({data}) => {
      const {id,result,error} = JSON.parse(data);
      const finish = pending.get(id);
      if(finish) { pending.delete(id); error ? finish.reject(error) : finish.resolve(result); }
    });
    const cdp = (method,params={}) => new Promise((resolve,reject) => {
      const id = ++key;
      pending.set(id,{resolve,reject}); setTimeout(() => reject(Error(method+' timeout')), 5000).unref();
      ws.send(JSON.stringify({id,method,params}));
    });
    const js = async expression => {
      const response = await cdp('Runtime.evaluate',{expression,returnByValue:true});
      if(response.exceptionDetails) throw Error(response.result.description);
      return response.result.value;
    };
    const until = async (expression, label) => {
      for (let i=0;i<90;i++) {
        if(await js(expression)) { log.push('PASS '+label); console.log(version+' PASS '+label); return; }
        await wait(100);
      }
      throw Error('Timed out: '+label+' '+String(await js('document.body.innerText')).slice(0,1600));
    };
    await cdp('Page.navigate',{url:'http://127.0.0.1:'+port+'/#/studio'});
    await until('!!'+findButton('English'), 'production build shown in Chromium');
    await js(findButton('English')+'?.click()');
    await until('document.querySelector("[aria-label=\'Objective results\']")?.innerText.includes("Graph at the end")', 'modern review displays separate action history and graph');
    await until(panelText+'.includes("Evaluated after round 2") && '+panelText+'.includes("No engine conditions") && '+panelText+'.includes("Source Reviewer document was inspected.")', 'actual round, NO_CONDITIONS and readable label shown');
    const original = 'document.querySelector("[aria-label=\'Objective results\'] details")';
    assert.equal(await js(original+'.open'),false);
    await js(original+'.querySelector("summary").click()');
    assert(await js(original+'.open && '+original+'.innerText.includes("evidence_doc_17")'));
    log.push('PASS original review opens and preserves the raw object ID');
    await until(position+'===4 && '+evs+'.filter(text => text.startsWith("#4 ")).length===1','duplicate SSE sequence appears exactly once');
    const screenshot = await cdp('Page.captureScreenshot',{format:'png'});
    await writeFile(join(root,version+'-browser.png'),Buffer.from(screenshot.data,'base64'));
    await js('document.querySelector("[aria-label=\'Cited evidence\'] button").click()');
    await until(position+'===1 && '+panelText+'.includes("Not evaluated at this position") && document.querySelector("[data-testid=selected-event-details]")?.innerText.includes("Action accepted")','citation seeks persisted #1 and hides later verdict');
    await js(findButton('Play')+'.click()');
    await until(position+'===4 && !!'+findButton('Play'),'playback advances to the last event and stops');
    const switched = await js('(()=>{const s=[...document.querySelectorAll("select")].find(s=>[...s.options].some(o=>o.value==="legacy")); if(!s)return false; s.value="legacy";s.dispatchEvent(new Event("change",{bubbles:true}));return true})()');
    assert(switched);
    await until(panelText+'.includes("Source Reviewer document was inspected.") && !'+panelText+'.includes("Graph at the end")','legacy report renders without optional history/finalState');
    assert(requests.some(([,path])=>path==='/api/runs/modern/replay?sequence=1'));
    assert(requests.some(([,path])=>path==='/api/runs/modern/replay?sequence=4'));
    assert(requests.every(([method,path])=>method==='GET' && !path.includes('/step')));
    log.push('PASS citation and playback used GET replay endpoints and no computation');
    exitCode = 0;
  } catch(error) {
    log.push(String(error.stack ?? error));
  } finally {
    ws?.close();
    launch.kill();
    for (const response of streams) response.end();
    server.close(); server.closeAllConnections();
    await writeFile(join(root,version+'-browser-verified.log'),log.join('\n')+'\n');
    await writeFile(join(root,version+'-browser-verified-meta.json'),JSON.stringify({started,ended:new Date().toISOString(),exitCode,requests},null,2)+'\n');
    console.log(log.join('\n'));
  }
  assert.equal(exitCode,0,version+' browser fixture failed');
}
for (const version of ['baseline','candidate']) { try { await browser(version); } catch(error) { console.error(error); process.exitCode = 1; } }

