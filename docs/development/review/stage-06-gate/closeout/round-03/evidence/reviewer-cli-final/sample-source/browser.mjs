
import { createHash } from "node:crypto"
import { access, writeFile } from "node:fs/promises"
import { join } from "node:path"

const env = process.env
const browser = env.STAGE6_BROWSER_URL
const version = await (await fetch(browser + "/json/version")).json()
const targets = await (await fetch(browser + "/json/list")).json()
const tab = targets.find(target => target.id === env.STAGE6_BROWSER_TARGET)
if (!tab) throw Error("independent DevTools target not available")
const socket = new WebSocket(tab.webSocketDebuggerUrl)
const pending = new Map()
const responses = new Map()
const messages = []
let id = 0
socket.addEventListener("message", ({data}) => {
  const event = JSON.parse(data)
  if (event.method === "Network.responseReceived") {
    responses.set(event.params.requestId, event.params.response)
  }
  if (event.method === "Network.eventSourceMessageReceived") {
    messages.push(event.params)
  }
  if (pending.has(event.id)) {
    const [resolve, reject] = pending.get(event.id)
    pending.delete(event.id)
    event.error ? reject(Error(event.error.message)) : resolve(event.result)
  }
})
function call(method, params = {}) {
  return new Promise((resolve, reject) => {
    const request = ++id
    pending.set(request, [resolve, reject])
    socket.send(JSON.stringify({id: request, method, params}))
  })
}
const timeout = setTimeout(() => process.exit(1), 25000)
const hasFile = path => access(path).then(() => true, () => false)
try {
  await new Promise((resolve, reject) => {
    socket.addEventListener("open", resolve, {once: true})
    socket.addEventListener("error", reject, {once: true})
  })
  await call("Network.enable")
  await call("Page.enable")
  async function observeScene(number) {
  responses.clear()
  messages.length = 0
  const front = env.STAGE6_FRONTEND_URL + "/?scene=" + number + "&backend=" + encodeURIComponent(env.STAGE6_BACKEND_URL)
  await call("Page.navigate", {url: front})
  let outcome
  for (let attempt = 0; attempt < 80; attempt++) {
    const {result} = await call("Runtime.evaluate", {
      expression: "document.querySelector('#proof')?.dataset.state",
      returnByValue: true
    })
    outcome = JSON.parse(result.value ?? "{}")
    if (outcome.rows === 1 && outcome.pid === Number(env.STAGE6_BACKEND_PID)) break
    await new Promise(resolve => setTimeout(resolve, 150))
  }
  const http = [...responses].find(([, row]) => row.status === 200 && row.url === env.STAGE6_BACKEND_URL + "/state")
  const sse = messages.find(row => row.eventName === "proof" && responses.get(row.requestId)?.url === env.STAGE6_BACKEND_URL + "/events")
  if (outcome.rows !== 1 || outcome.pid !== Number(env.STAGE6_BACKEND_PID) || !http || !sse) {
    throw Error("Browser did not render the managed backend response")
  }
  const [httpID, response] = http
  const httpBody = JSON.parse((await call("Network.getResponseBody", {requestId: httpID})).body)
  const sseResponse = responses.get(sse.requestId)
  const messageID = "message:" + sse.requestId + ":" + sse.eventId
  const checkpoints = env.STAGE6_BROWSER_CHECKPOINTS
  await writeFile(join(checkpoints, "checkpoint-" + (number - 1)), "", {flag: "wx"})
  while (!await hasFile(join(checkpoints, "observed-" + (number - 1)))) {
    await new Promise(resolve => setTimeout(resolve, 30))
  }
  return {httpRef: httpID, sseRef: messageID, rendered: outcome, network: [
    {id: httpID, kind: "HTTP", method: "GET", address: response.url, status: response.status, body: httpBody},
    {id: messageID, kind: "SSE", address: sseResponse.url, status: sseResponse.status,
     mimeType: sseResponse.mimeType, event: sse.eventName, eventId: sse.eventId, requestId: sse.requestId, data: JSON.parse(sse.data)}
  ]}
  }
  const device = process.argv.includes("device")
  const single = process.argv.includes("single-navigation")
  const before = device ? await (await fetch(env.STAGE6_BACKEND_URL + "/state")).json() : null
  const first = await observeScene(1)
  const second = device || single ? first : await observeScene(2)
  const screenshot = Buffer.from((await call("Page.captureScreenshot")).data, "base64")
  const output = env.STAGE6_CYCLE_OUTPUT
  const services = Object.fromEntries(["backend", "frontend", "browser"].map(role =>
    [role, {address: env["STAGE6_" + role.toUpperCase() + "_URL"],
            pid: Number(env["STAGE6_" + role.toUpperCase() + "_PID"])}]))
  const trace = {runId: env.STAGE6_RUN_ID, sourceCommit: env.STAGE6_SOURCE_SHA, cycle: 1, services}
  const firstId = "browser-reads-managed-backend"
  const scenes = [[firstId, first, firstId]]
  if (!device) scenes.push(["browser-navigation-two", second, "browser-navigation-two"], ["browser-shares-first", first, firstId])
  const observations = scenes.map(([id, {httpRef, sseRef, rendered}]) => ({id, httpRef, sseRef, rendered}))
  const assertions = scenes.map(([id, scene, slot]) => ({
    id, status: "PASSED", observationRefs: ["browser:" + slot, scene.httpRef, scene.sseRef, ...(device ? ["state:" + slot] : [])]
  }))
  await writeFile(join(output, "screen.png"), screenshot)
  await writeFile(join(output, "browser.json"), JSON.stringify({...trace,
    observations,
    browserVersion: version.Browser, screenshotSha256: createHash("sha256").update(screenshot).digest("hex")}))
  await writeFile(join(output, "http.json"), JSON.stringify({...trace, observations: first === second ? first.network : [...first.network, ...second.network]}))
  await writeFile(join(output, "assertions.json"), JSON.stringify({...trace, assertions}))
  if (device) {
    const proof = JSON.stringify({...trace, observations: [{id: firstId, before, after: first.rendered}]})
    // Keep the collector's file identity as JSON to preserve Windows 64-bit inode values.
    await writeFile(join(output, "device-state.json"), proof.slice(0, -1) + ',"database":' + env.STAGE6_DATABASE_IDENTITY + "}")
  }
  console.log("Real browser navigations:", first === second ? 1 : 2)
} finally {
  clearTimeout(timeout)
  socket.close()
}
