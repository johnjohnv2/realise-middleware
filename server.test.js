process.env.ANTHROPIC_API_KEY = "a";
process.env.GHL_API_KEY = "g";
process.env.WEBHOOK_SECRET = "segredo-de-teste";
const { test, before, after, beforeEach } = require("node:test");
const assert = require("node:assert");
const { spawnSync } = require("node:child_process");
const { app, SYSTEM_PROMPT } = require("./server");

const realFetch = global.fetch;
const logs = [];
let server, url, claude, ghl, claudeCalls, sent;
const json = (status, body) => new Response(JSON.stringify(body), { status });
const answer = (text) => json(200, { stop_reason: "end_turn", content: [{ type: "thinking", thinking: "" }, { type: "text", text }] });

before(async () => {
  for (const m of ["log", "warn", "error"]) console[m] = (...a) => logs.push(a.join(" "));
  global.fetch = async (u, o) => {
    const body = JSON.parse(o.body);
    if (u.includes("anthropic")) { claudeCalls.push(body); return claude(body); }
    sent.push(body); return ghl(body);
  };
  server = app.listen(0); await new Promise((r) => server.once("listening", r));
  url = `http://127.0.0.1:${server.address().port}`;
});
after(() => server.close());
beforeEach(() => { claude = () => answer("Hi!"); ghl = () => json(201, {}); claudeCalls = []; sent = []; logs.length = 0; });

const post = (body, headers = { "x-webhook-secret": "segredo-de-teste" }) =>
  realFetch(`${url}/webhook`, { method: "POST", headers: { "Content-Type": "application/json", ...headers }, body: JSON.stringify(body) });

test("recusa sem senha ou com senha errada, sem gastar IA", async () => {
  assert.equal((await post({ contactId: "c1", message: "x" }, {})).status, 401);
  assert.equal((await post({ contactId: "c1", message: "x" }, { "x-webhook-secret": "errada" })).status, 401);
  assert.equal((await realFetch(`${url}/history/c1`, { method: "DELETE" })).status, 401);
  assert.equal(claudeCalls.length + sent.length, 0);
});
test("aceita Bearer e responde ao cliente", async () => {
  const r = await post({ contact_id: "c2", message: "Hello", type: "SMS" }, { Authorization: "Bearer segredo-de-teste" });
  assert.equal(r.status, 200); assert.deepEqual(sent, [{ type: "SMS", contactId: "c2", message: "Hi!" }]);
});
test("não registra o texto do cliente nem da resposta", async () => {
  claude = () => answer("RESPOSTA-PRIVADA"); await post({ contactId: "c3", message: "TEXTO-PRIVADO", phone: "407-555" });
  assert.ok(logs.length); assert.doesNotMatch(logs.join(), /PRIVAD|407-555/);
});
test("falha do GHL vira erro, não entra no histórico e pode ser repetida", async () => {
  ghl = () => json(401, {}); const m = { contactId: "c4", message: "oi", messageId: "m4" };
  assert.equal((await post(m)).status, 500); ghl = () => json(201, {});
  assert.equal((await post(m)).status, 200); assert.equal(claudeCalls[1].messages.length, 1);
});
test("timeout no envio não repete a mensagem ao cliente", async () => {
  ghl = () => { throw new Error("timeout"); }; const m = { contactId: "c5", message: "oi", messageId: "m5" };
  assert.equal((await post(m)).status, 500); ghl = () => json(201, {});
  assert.equal((await (await post(m)).json()).reason, "duplicate"); assert.equal(sent.length, 1);
});
test("webhook duplicado gera uma resposta só, com e sem ID", async () => {
  const m = { contactId: "c6", message: "oi", messageId: "m6" }; await Promise.all([post(m), post(m)]);
  await post({ contactId: "c6", message: "sem id" }); await post({ contactId: "c6", message: "sem id" });
  assert.equal(sent.length, 2);
});
test("mensagens seguidas do mesmo contato ficam em ordem", async () => {
  claude = async (b) => { await new Promise((r) => setTimeout(r, 30)); return answer(`r${b.messages.length}`); };
  await Promise.all([post({ contactId: "c7", message: "a" }), post({ contactId: "c7", message: "b" })]);
  assert.deepEqual(claudeCalls.map((c) => c.messages.length), [1, 3]);
});
test("histórico tem limite e começa pelo cliente", async () => {
  for (let i = 0; i < 13; i++) await post({ contactId: "c8", message: `m${i}` });
  const h = claudeCalls.at(-1).messages; assert.equal(h.length, 21); assert.equal(h[0].role, "user");
});
test("foto sem texto recebe resposta", async () => {
  await post({ contactId: "c9", attachments: ["https://x/foto.jpg"] });
  assert.equal(sent.length, 1); assert.match(claudeCalls[0].messages[0].content, /sent a photo/);
});
test("ignora mensagens do salão e vazias", async () => {
  await post({ contactId: "c10", message: "x", direction: "outbound" }); await post({ contactId: "c10", message: " " }); await post({ message: "x" });
  assert.equal(claudeCalls.length, 0);
});
test("instabilidade da IA: tenta de novo; recusa não vai ao cliente", async () => {
  let n = 0; claude = () => (n++ ? answer("ok") : json(529, {})); assert.equal((await post({ contactId: "c11", message: "x" })).status, 200);
  claude = () => json(200, { stop_reason: "refusal", content: [] }); assert.equal((await post({ contactId: "c11", message: "y" })).status, 500);
  assert.equal(sent.length, 1);
});
test("o agente não afirma que o horário está confirmado", () => assert.doesNotMatch(SYSTEM_PROMPT, /I have confirmed your appointment/));
test("não inicia sem as chaves", () => {
  const r = spawnSync(process.execPath, ["server.js"], { cwd: __dirname, env: { PATH: process.env.PATH } });
  assert.equal(r.status, 1); assert.match(r.stderr.toString(), /WEBHOOK_SECRET/);
});
