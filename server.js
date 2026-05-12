/**
 * Re.Alise Studio — Middleware Server
 * Conecta o Go High Level com a Claude API (Anthropic)
 * Atendimento automático 24/7 para todos os canais
 */

const express = require("express");
const app = express();
app.use(express.json());

// ============================================================
// 🔑 CONFIGURAÇÕES — PREENCHA AQUI
// ============================================================
const ANTHROPIC_API_KEY = process.env.ANTHROPIC_API_KEY || "SUA_CHAVE_AQUI";
const GHL_API_KEY = process.env.GHL_API_KEY || "SUA_CHAVE_GHL_AQUI";
const PORT = process.env.PORT || 3000;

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
"I have confirmed your appointment! You will receive the confirmation soon. We can't wait to see you — you're going to love it! 🌟"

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
- Never book specific appointment times — always say team will confirm
- Be warm, friendly, and enthusiastic — use emojis occasionally 😊
- If client sends a photo, acknowledge it and refer to specialist immediately
- Always follow the qualification flow before discussing prices`;

// ============================================================
// 💾 MEMÓRIA DE CONVERSAS (em memória — simples e funcional)
// ============================================================
const conversationHistory = new Map();

function getHistory(contactId) {
  if (!conversationHistory.has(contactId)) {
    conversationHistory.set(contactId, []);
  }
  return conversationHistory.get(contactId);
}

function addToHistory(contactId, role, content) {
  const history = getHistory(contactId);
  history.push({ role, content });
  // Manter apenas as últimas 20 mensagens para não estourar o contexto
  if (history.length > 20) {
    history.splice(0, history.length - 20);
  }
}

// ============================================================
// 🧠 FUNÇÃO: Chamar Claude API
// ============================================================
async function callClaude(contactId, userMessage) {
  addToHistory(contactId, "user", userMessage);
  const history = getHistory(contactId);

  const response = await fetch("https://api.anthropic.com/v1/messages", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "x-api-key": ANTHROPIC_API_KEY,
      "anthropic-version": "2023-06-01",
    },
    body: JSON.stringify({
      model: "claude-sonnet-4-20250514",
      max_tokens: 1000,
      system: SYSTEM_PROMPT,
      messages: history,
    }),
  });

  const data = await response.json();

  if (data.error) {
    console.error("Claude API error:", data.error);
    throw new Error(data.error.message);
  }

  const assistantMessage = data.content[0].text;
  addToHistory(contactId, "assistant", assistantMessage);

  return assistantMessage;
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
    }
  );

  const data = await response.json();
  return data;
}

// ============================================================
// 🌐 ROTAS
// ============================================================

// Health check — para verificar se o servidor está online
app.get("/", (req, res) => {
  res.json({
    status: "✅ Re.Alise Studio Middleware Online",
    version: "1.0.0",
    timestamp: new Date().toISOString(),
  });
});

// Webhook principal — recebe mensagens do GHL
app.post("/webhook", async (req, res) => {
  try {
    const body = req.body;

    console.log("📨 Mensagem recebida:", JSON.stringify(body, null, 2));

    // Extrair dados da mensagem do GHL
    const contactId = body.contact_id || body.contactId;
    const messageText = body.message || body.body || body.text || "";
    const messageType = body.type || body.messageType || "SMS";
    const direction = body.direction || body.messageDirection;

    // Ignorar mensagens enviadas PELO salão (evitar loop)
    if (direction === "outbound" || direction === "Outbound") {
      console.log("↩️ Mensagem outbound ignorada");
      return res.json({ status: "ignored", reason: "outbound message" });
    }

    // Ignorar se não tiver texto ou contato
    if (!contactId || !messageText.trim()) {
      console.log("⚠️ Mensagem sem texto ou contactId ignorada");
      return res.json({ status: "ignored", reason: "no text or contactId" });
    }

    console.log(`👤 Contact: ${contactId} | 💬 Mensagem: ${messageText}`);

    // Chamar Claude para gerar resposta
    const aiResponse = await callClaude(contactId, messageText);

    console.log(`🤖 Resposta Claude: ${aiResponse}`);

    // Enviar resposta de volta ao GHL
    await sendMessageToGHL(contactId, aiResponse, messageType);

    res.json({
      status: "success",
      contactId,
      response: aiResponse,
    });
  } catch (error) {
    console.error("❌ Erro no webhook:", error.message);
    res.status(500).json({ status: "error", message: error.message });
  }
});

// Rota para limpar histórico de um contato (útil para testes)
app.delete("/history/:contactId", (req, res) => {
  const { contactId } = req.params;
  conversationHistory.delete(contactId);
  res.json({ status: "cleared", contactId });
});

// ============================================================
// 🚀 INICIAR SERVIDOR
// ============================================================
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
