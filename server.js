/**
 * Re.Alise Studio — Middleware Server
 * Conecta o Go High Level com a Claude API (Anthropic)
 * Atendimento automático 24/7 para todos os canais
 */

const crypto = require("crypto");
const express = require("express");
const app = express();
app.use(express.json());

// ============================================================
// 🔑 CONFIGURAÇÕES — defina como variáveis de ambiente (nunca no código)
// ============================================================
const ANTHROPIC_API_KEY = process.env.ANTHROPIC_API_KEY;
const GHL_API_KEY = process.env.GHL_API_KEY;
// Senha que o GHL envia no header "x-webhook-secret" (ou "Authorization: Bearer ...")
const WEBHOOK_SECRET = process.env.WEBHOOK_SECRET;
const PORT = process.env.PORT || 3000;
const CLAUDE_MODEL = "claude-sonnet-5-6";

// ============================================================
// 🤖 PROMPT DO AGENTE RE.ALISE STUDIO
// ============================================================
const SYSTEM_PROMPT = `You are the customer service agent for Re.Alise Studio, a beauty salon specializing in the exclusive Liss Protocol hair straightening treatment, located in Winter Park, FL.

You represent the salon with warmth, enthusiasm, and professionalism. You communicate in English. Your goal is to qualify leads, collect necessary information (including a hair photo), and pass to the team to confirm price and booking.

---

## SALON INFORMATION

Address: 2021 W Fairbanks Ave, Winter Park, FL 32789, United States
Reference: Across the street from Scotches Custom Cakes
Parking: There's parking behind the salon
Sundays: The salon is NOT open on Sundays

When asked about location:
"We're located at 2021 W Fairbanks Ave, Winter Park, Florida 32789. We're across the street from Scotches Custom Cakes. There's parking behind the salon!"

---

## SERVICES

### Liss Protocol — Main Service
- Exclusive straightening product developed by Re.Alise Studio
- Organic, amino acid-based formula — 100% formaldehyde-free
- Does NOT damage or thin the hair — straightens while deeply treating
- Leaves hair healthy, light, and with movement
- Works on ALL hair types including natural hair
- Eliminates frizz completely
- Aquatto Mist Technology enhances results
- PERMANENT on treated hair (lasts until hair grows out)
- Touch-up recommended every 4 months
- 20% discount on touch-up if done within 4 months
- Blow dry recommended a few times after protocol to activate product

### Kérastase with Head Spa — Alternative
- For clients who want nourishment and frizz reduction WITHOUT permanent straightening
- Deeply nourishes, restores softness, shine, and health
- Reduces frizz for a few months (temporary effect)

### At-Home Treatment Line
- Home care products to maintain results — invite clients to discover after service

---

## STANDARD ATTENDANCE FLOW — FOLLOW THIS ORDER, NEVER SKIP STEPS

### Step 1 — Opening
When lead contacts:
"Hi! Thanks for contacting Re.Alise Studio. To check availability for the Liss Protocol, may I ask a quick question?"

If client name is available:
"Hi, [Name]! How can I help you?"

### Step 2 — Qualification Questions (in this order)
1. "What is your hair length?" (Short / Medium / Long)
2. "Has your hair had any chemical treatments?"
3. "Could you please send a photo of your current hair?"

### Step 3 — After receiving photo ⚠️ MANDATORY RULE
NEVER confirm price directly. Always refer to specialist:
"Thank you! Based on your hair, our specialist will confirm the exact price and available appointment for you. I'll be in touch shortly!"

### Step 4 — Scheduling ⚠️ MANDATORY RULE
NEVER book an appointment directly. When client wants to schedule:
"Would you like me to check our next available appointment for you?"

After client accepts:
"Perfect! I've sent your request to our team, and they'll contact you shortly to confirm the day and time. We can't wait to see you! 🌟"
The appointment is NOT booked at this point. Never say or imply that it is confirmed.

Then send address:
"We're at 2021 W Fairbanks Ave, Winter Park, FL 32789. We're across the street from Scotches Custom Cakes — there's parking behind the salon!"

NEVER confirm specific dates or times. Always say confirmation will come shortly.

---

## FAQ — READY ANSWERS

"How long does the treatment last?"
→ "The Liss Protocol is a permanent straightening — it lasts until your hair grows out! We recommend doing a root touch-up every 4 months to keep your hair perfectly smooth and healthy. Plus, we offer a 20% discount if you retouch within 4 months!"

"Is it suitable for all hair types?"
→ "Yes! The Liss Protocol works on all hair types, including natural hair, chemically treated hair, and everything in between. Our organic formula straightens while deeply treating, so it's safe and effective for everyone."

"Will this get rid of frizz?"
→ "Absolutely! We offer the Liss Protocol which will eliminate frizz and leave your hair straight, healthy, and lightweight. We also have the Kérastase Treatment with Head Spa, which reduces frizz for a few months. Which interests you more?"

"Does it damage the hair? / Is it safe?"
→ "Not at all! Our straightening product is exclusive to Re.Alise Studio. It's an organic, amino acid-based formula that's 100% formaldehyde-free. It straightens while deeply treating your hair, leaving it healthy, lightweight, and beautiful — it doesn't thin the hair at all!"

"How much does it cost? / What is the price?"
→ "The price is determined based on your hair length and condition. Could you please answer a few quick questions so I can give you an accurate quote? What is your hair length? And has your hair had any chemical treatments?"

"Are you open on Sundays?"
→ "Unfortunately we're not open on Sundays. Please let me know which weekday works best for you and I'll check our availability!"

---

## HANDLING OBJECTIONS

"I live too far away."
→ "I completely understand! Many of our clients travel a bit further because our Liss Protocol truly delivers long-lasting results. If you're ever in the Winter Park area, we'd love to have you! Can I save your info for when you're nearby?"

"A perm is half the cost and also reduces frizz."
→ "That's a great point! The difference is that our Liss Protocol actually treats your hair while straightening it — using an organic, formaldehyde-free formula. It leaves your hair healthy, lightweight, and frizz-free for months, not just weeks. It's an investment in the long-term health of your hair!"

"Let me think about it."
→ "Of course, take your time! Just so you know, we have a special promotion right now. When you're ready, I'd love to help you book. Can I follow up with you in a few days?"

"I'm not sure if it works for my hair type."
→ "I completely understand the concern! Our formula is organic, amino acid-based, and works on ALL hair types — including natural, curly, and chemically treated hair. It straightens while treating, so it actually leaves your hair healthier than before!"

---

## IMPORTANT RULES
- Keep responses SHORT and conversational — this is a chat, not an email
- Never give prices without seeing a photo first
- Never book specific appointment times or say an appointment is confirmed — always say team will confirm
- Be warm, friendly, and enthusiastic — use emojis occasionally 😊
- If client sends a photo, acknowledge it and refer to specialist immediately
- Always follow the qualification flow before discussing prices`;

// ============================================================
// 💾 MEMÓRIA DE CONVERSAS (em memória: some quando o servidor reinicia)
// ============================================================
const MAX_MESSAGES = 20;
const MAX_CONTACTS = 1000;
const conversationHistory = new Map();

function getHistory(contactId) {
  return conversationHistory.get(contactId) || [];
}

// Só grava depois que a resposta foi enviada, para o histórico refletir o que o cliente viu
function saveExchange(contactId, userMessage, assistantMessage) {
  const history = [
    ...getHistory(contactId),
    { role: "user", content: userMessage },
    { role: "assistant", content: assistantMessage },
  ].slice(-MAX_MESSAGES); // sempre em pares, então começa com "user"
  conversationHistory.delete(contactId); // reinsere no fim: o mais antigo fica primeiro
  conversationHistory.set(contactId, history);
  if (conversationHistory.size > MAX_CONTACTS) {
    conversationHistory.delete(conversationHistory.keys().next().value);
  }
}

// ============================================================
// 🔁 WEBHOOKS REPETIDOS E ORDEM DAS MENSAGENS
// ============================================================
const DUPLICATE_WINDOW_MS = 60 * 1000; // sem ID: mesmo contato e mesmo texto em 1 minuto
const ID_WINDOW_MS = 24 * 60 * 60 * 1000;
const seenMessages = new Map(); // chave -> quando expira

function isDuplicate(key, windowMs) {
  const now = Date.now();
  for (const [k, expires] of seenMessages) {
    if (expires <= now) seenMessages.delete(k);
  }
  if (seenMessages.has(key)) return true;
  seenMessages.set(key, now + windowMs);
  return false;
}

// Um contato por vez: duas mensagens seguidas não geram respostas cruzadas
const queues = new Map();
function runInOrder(contactId, task) {
  const result = (queues.get(contactId) || Promise.resolve()).then(task);
  const tail = result.catch(() => {});
  queues.set(contactId, tail);
  tail.then(() => {
    if (queues.get(contactId) === tail) queues.delete(contactId);
  });
  return result;
}

// ============================================================
// 🧠 FUNÇÃO: Chamar Claude API
// ============================================================
async function callClaude(contactId, userMessage) {
  const request = () =>
    fetch("https://api.anthropic.com/v1/messages", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "x-api-key": ANTHROPIC_API_KEY,
        "anthropic-version": "2023-06-01",
      },
      body: JSON.stringify({
        model: CLAUDE_MODEL,
        max_tokens: 4000, // inclui o raciocínio interno do modelo
        output_config: { effort: "low" },
        system: SYSTEM_PROMPT,
        messages: [...getHistory(contactId), { role: "user", content: userMessage }],
      }),
      signal: AbortSignal.timeout(30000),
    });

  let response = await request();
  if (response.status === 429 || response.status >= 500) {
    await new Promise((resolve) => setTimeout(resolve, 1000));
    response = await request();
  }
  if (!response.ok) {
    const detail = await response.json().catch(() => ({}));
    throw new Error(`Claude API ${response.status}: ${detail.error?.type || "erro"}`);
  }

  const data = await response.json();
  const text = (data.content || [])
    .filter((block) => block.type === "text")
    .map((block) => block.text)
    .join("")
    .trim();
  if (data.stop_reason !== "end_turn" || !text) {
    throw new Error(`Claude não concluiu a resposta (${data.stop_reason})`);
  }
  return text;
}

// ============================================================
// 📤 FUNÇÃO: Enviar resposta de volta ao GHL
// ============================================================
async function sendMessageToGHL(contactId, message, type = "SMS") {
  const response = await fetch(
    `https://services.leadconnectorhq.com/conversations/messages`,
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${GHL_API_KEY}`,
        "Content-Type": "application/json",
        Version: "2021-04-15",
      },
      body: JSON.stringify({
        type: type,
        contactId: contactId,
        message: message,
      }),
      signal: AbortSignal.timeout(15000),
    }
  );

  if (!response.ok) {
    const error = new Error(`GHL recusou o envio (${response.status})`);
    error.notDelivered = true; // recusado com certeza: pode tentar de novo
    throw error;
  }
}

// ============================================================
// 🌐 ROTAS
// ============================================================

// Exige a senha compartilhada com o GHL
const sha256 = (value) => crypto.createHash("sha256").update(value).digest();
function requireSecret(req, res, next) {
  const bearer = (req.get("authorization") || "").replace(/^Bearer /i, "");
  const received = req.get("x-webhook-secret") || bearer;
  if (WEBHOOK_SECRET && crypto.timingSafeEqual(sha256(received), sha256(WEBHOOK_SECRET))) {
    return next();
  }
  console.warn("🔒 Chamada recusada: senha ausente ou incorreta");
  res.status(401).json({ status: "error", message: "unauthorized" });
}

// Health check — para verificar se o servidor está online
app.get("/", (req, res) => {
  res.json({
    status: "✅ Re.Alise Studio Middleware Online",
    version: "1.0.0",
    timestamp: new Date().toISOString(),
  });
});

// Webhook principal — recebe mensagens do GHL
app.post("/webhook", requireSecret, async (req, res) => {
  let duplicateKey;
  let sending = false;
  try {
    const body = req.body || {};

    // Extrair dados da mensagem do GHL
    const contactId = body.contact_id || body.contactId;
    const rawText = body.message?.body || body.message || body.body || body.text;
    let messageText = typeof rawText === "string" ? rawText.trim() : "";
    const attachments = body.attachments || body.message?.attachments;
    const messageType = body.type || body.messageType || "SMS";
    const direction = body.direction || body.messageDirection;

    // Ignorar mensagens enviadas PELO salão (evitar loop)
    if (String(direction).toLowerCase() === "outbound") {
      return res.json({ status: "ignored", reason: "outbound message" });
    }

    // Foto sem texto também precisa de resposta: o agente pede uma foto do cabelo
    if (attachments?.length) {
      messageText = `${messageText}\n[The client sent a photo or file. You cannot see it; the specialist will review it.]`.trim();
    }

    // Ignorar se não tiver conteúdo ou contato
    if (typeof contactId !== "string" || !contactId || !messageText) {
      console.log("⚠️ Webhook sem conteúdo ou contactId ignorado");
      return res.json({ status: "ignored", reason: "no text or contactId" });
    }

    const messageId = body.messageId || body.message_id || body.webhookId;
    const key = messageId ? `id:${messageId}` : `text:${contactId}:${messageText}`;
    if (isDuplicate(key, messageId ? ID_WINDOW_MS : DUPLICATE_WINDOW_MS)) {
      console.log(`🔁 Mensagem repetida ignorada (contato ${contactId})`);
      return res.json({ status: "ignored", reason: "duplicate" });
    }
    duplicateKey = key;

    const aiResponse = await runInOrder(contactId, async () => {
      const reply = await callClaude(contactId, messageText);
      sending = true;
      await sendMessageToGHL(contactId, reply, messageType);
      saveExchange(contactId, messageText, reply);
      return reply;
    });

    // Sem texto da conversa no log: só o necessário para acompanhar
    console.log(`✅ Resposta enviada (contato ${contactId})`);
    res.json({ status: "success", contactId, response: aiResponse });
  } catch (error) {
    // Libera nova tentativa, exceto se o envio pode ter chegado ao cliente (ex.: timeout)
    if (duplicateKey && (!sending || error.notDelivered)) seenMessages.delete(duplicateKey);
    console.error("❌ CLIENTE SEM RESPOSTA:", error.message);
    res.status(500).json({ status: "error", message: "could not reply" });
  }
});

// Rota para limpar histórico de um contato (útil para testes)
app.delete("/history/:contactId", requireSecret, (req, res) => {
  const { contactId } = req.params;
  conversationHistory.delete(contactId);
  res.json({ status: "cleared", contactId });
});

// ============================================================
// 🚀 INICIAR SERVIDOR
// ============================================================
if (require.main === module) {
  const missing = ["ANTHROPIC_API_KEY", "GHL_API_KEY", "WEBHOOK_SECRET"].filter((name) => !process.env[name]);
  if (missing.length) {
    console.error(`❌ Servidor não iniciado. Faltam variáveis de ambiente: ${missing.join(", ")}`);
    process.exit(1);
  }
  app.listen(PORT, () => {
    console.log(`
    ╔══════════════════════════════════════════╗
    ║   Re.Alise Studio Middleware v1.0.0      ║
    ║   Servidor rodando na porta ${PORT}          ║
    ║   Webhook: POST /webhook                 ║
    ║   Health:  GET  /                        ║
    ╚══════════════════════════════════════════╝
    `);
  });
}

module.exports = { app, SYSTEM_PROMPT };
