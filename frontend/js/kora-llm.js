/**
 * Kora LLM Chat – async recommendations via business + Redis (HU-044)
 */
(function () {
  "use strict";

  const BUSINESS_BASE =
    (window.KoraConfig && window.KoraConfig.BUSINESS_BASE) ||
    window.KORA_BUSINESS_BASE_URL ||
    "/api/business";
  const POLL_INTERVAL_MS = 1500;
  const POLL_TIMEOUT_MS = 90000;

  function ensureChatPanel() {
    if (document.getElementById("kora-chat-panel")) return;
    const panel = document.createElement("div");
    panel.id = "kora-chat-panel";
    panel.className = "kora-chat-panel";
    panel.setAttribute("aria-hidden", "true");
    panel.innerHTML =
      '<div class="kora-chat-panel__header"><span class="kora-chat-panel__title">Kora AI</span>' +
      '<button type="button" id="kora-chat-close" class="kora-chat-panel__close" aria-label="Cerrar chat">×</button></div>' +
      '<div class="kora-chat-panel__messages" id="kora-chat-messages"><div class="kora-chat-msg kora-chat-msg--bot">' +
      "<p>¡Hola! Soy Kora. ¿En qué puedo ayudarte con tu alimentación?</p></div></div>" +
      '<form class="kora-chat-panel__form" id="kora-chat-form">' +
      '<input type="text" id="kora-chat-input" class="kora-chat-panel__input" placeholder="Escribe tu mensaje…" autocomplete="off" required />' +
      '<button type="submit" id="kora-chat-send" class="kora-chat-panel__send" aria-label="Enviar">➤</button></form>';
    document.body.appendChild(panel);
    if (!document.getElementById("kora-chat-styles")) {
      const style = document.createElement("style");
      style.id = "kora-chat-styles";
      style.textContent =
        ".kora-chat-panel{position:fixed;bottom:90px;right:24px;width:360px;max-width:calc(100vw - 32px);height:480px;max-height:calc(100vh - 120px);background:#fff;border-radius:16px;box-shadow:0 12px 40px rgba(0,0,0,.18);display:flex;flex-direction:column;z-index:9999;opacity:0;transform:translateY(20px) scale(.96);pointer-events:none;transition:opacity .25s ease,transform .25s ease;overflow:hidden;font-family:system-ui,sans-serif}" +
        ".kora-chat-panel.is-open{opacity:1;transform:none;pointer-events:auto}" +
        ".kora-chat-panel__header{display:flex;align-items:center;justify-content:space-between;padding:14px 16px;background:linear-gradient(135deg,#4CAF50,#2E7D32);color:#fff}" +
        ".kora-chat-panel__close{background:transparent;border:none;color:#fff;font-size:1.5rem;cursor:pointer}" +
        ".kora-chat-panel__messages{flex:1;overflow-y:auto;padding:16px;display:flex;flex-direction:column;gap:10px;background:#f7f9f7}" +
        ".kora-chat-msg{max-width:85%;padding:10px 14px;border-radius:14px;font-size:.9rem;line-height:1.4}" +
        ".kora-chat-msg p{margin:0}" +
        ".kora-chat-msg--bot{align-self:flex-start;background:#fff;border:1px solid #e0e0e0}" +
        ".kora-chat-msg--user{align-self:flex-end;background:#4CAF50;color:#fff}" +
        ".kora-chat-msg--error{align-self:center;background:#ffebee;color:#c62828;font-size:.8rem}" +
        ".kora-chat-msg--loading{align-self:flex-start;background:#fff;border:1px solid #e0e0e0;color:#888;font-style:italic}" +
        ".kora-chat-panel__form{display:flex;gap:8px;padding:12px;border-top:1px solid #e8e8e8;background:#fff}" +
        ".kora-chat-panel__input{flex:1;border:1px solid #ccc;border-radius:24px;padding:10px 16px;font-size:.9rem}" +
        ".kora-chat-panel__send{width:42px;height:42px;border-radius:50%;border:none;background:#4CAF50;color:#fff;cursor:pointer}" +
        ".kora-chat-panel__send:disabled{opacity:.5;cursor:not-allowed}";
      document.head.appendChild(style);
    }
  }

  ensureChatPanel();

  const toggleBtn = document.getElementById("kora-ai-toggle");
  const panel = document.getElementById("kora-chat-panel");
  const closeBtn = document.getElementById("kora-chat-close");
  const form = document.getElementById("kora-chat-form");
  const input = document.getElementById("kora-chat-input");
  const messagesBox = document.getElementById("kora-chat-messages");
  const sendBtn = document.getElementById("kora-chat-send");

  function openPanel() {
    if (!panel) return;
    panel.classList.add("is-open");
    panel.setAttribute("aria-hidden", "false");
    if (input) input.focus();
  }
  function closePanel() {
    if (!panel) return;
    panel.classList.remove("is-open");
    panel.setAttribute("aria-hidden", "true");
  }
  if (toggleBtn) toggleBtn.addEventListener("click", function () {
    panel && panel.classList.contains("is-open") ? closePanel() : openPanel();
  });
  if (closeBtn) closeBtn.addEventListener("click", closePanel);

  function authHeaders() {
    const token =
      (window.KoraAuth && window.KoraAuth.getAccessToken && window.KoraAuth.getAccessToken()) ||
      localStorage.getItem("kora_access_token") ||
      sessionStorage.getItem("kora_access_token") ||
      "";
    const headers = { "Content-Type": "application/json" };
    if (token) headers["Authorization"] = "Bearer " + token;
    return headers;
  }

  function getUserContext() {
    try {
      const raw = sessionStorage.getItem("kora_nutritional_profile") || localStorage.getItem("kora_nutritional_profile");
      if (!raw) return null;
      const profile = JSON.parse(raw);
      if (!profile || typeof profile !== "object") return null;
      const allowed = {
        sex: profile.sex,
        age: profile.age,
        weight_kg: profile.weight || profile.weight_kg,
        height_cm: profile.height_cm || (profile.height != null ? Math.round(Number(profile.height) * 100) : undefined),
        activity_level: profile.activity_level,
        goal: profile.goal,
        dietary_restrictions: profile.dietary_restrictions,
        notes: profile.notes,
      };
      const cleaned = {};
      Object.keys(allowed).forEach(function (k) {
        if (allowed[k] !== undefined && allowed[k] !== null && allowed[k] !== "") cleaned[k] = allowed[k];
      });
      return Object.keys(cleaned).length ? cleaned : null;
    } catch (e) {
      return null;
    }
  }

  function sleep(ms) {
    return new Promise(function (resolve) { setTimeout(resolve, ms); });
  }

  async function pollUntilDone(requestId, loadingEl) {
    const started = Date.now();
    while (Date.now() - started < POLL_TIMEOUT_MS) {
      const response = await fetch(
        BUSINESS_BASE + "/nutrition/ai-requests/" + encodeURIComponent(requestId) + "/status/",
        { method: "GET", headers: authHeaders() }
      );
      if (response.status === 404) throw new Error("Solicitud no encontrada.");
      if (!response.ok) throw new Error("Error al consultar estado (HTTP " + response.status + ")");
      const data = await response.json();
      const status = data.status || "unknown";
      if (status === "processing") {
        if (loadingEl) {
          const p = loadingEl.querySelector("p");
          if (p) p.textContent = "Pensando… (" + Math.round((Date.now() - started) / 1000) + "s)";
        }
        await sleep(POLL_INTERVAL_MS);
        continue;
      }
      if (status === "failed") {
        throw new Error((data.error && (data.error.message || data.error.code)) || "El agente no pudo responder.");
      }
      if (status === "completed") return data;
      await sleep(POLL_INTERVAL_MS);
    }
    throw new Error("Tiempo de espera agotado. Intenta de nuevo en unos segundos.");
  }

  function appendMessage(text, type) {
    if (!messagesBox) return null;
    const div = document.createElement("div");
    div.className = "kora-chat-msg kora-chat-msg--" + type;
    const p = document.createElement("p");
    p.textContent = text;
    div.appendChild(p);
    messagesBox.appendChild(div);
    messagesBox.scrollTop = messagesBox.scrollHeight;
    return div;
  }

  function setSending(isSending) {
    if (sendBtn) sendBtn.disabled = isSending;
    if (input) input.disabled = isSending;
  }

  if (form) {
    form.addEventListener("submit", async function (e) {
      e.preventDefault();
      const prompt = (input.value || "").trim();
      if (!prompt) return;
      appendMessage(prompt, "user");
      input.value = "";
      setSending(true);
      const loadingEl = appendMessage("Pensando…", "loading");
      try {
        let conversationId = null;
        try { conversationId = sessionStorage.getItem("kora_llm_conversation_id"); } catch (err) {}
        const body = { prompt: prompt };
        if (conversationId) body.conversation_id = conversationId;
        const userContext = getUserContext();
        if (userContext) body.user_context = userContext;

        const response = await fetch(BUSINESS_BASE + "/nutrition/ai/recommendations/", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify(body),
        });
        if (!response.ok) {
          const errBody = await response.json().catch(function () { return {}; });
          throw new Error(errBody.message || errBody.detail || "Error HTTP " + response.status);
        }
        const accepted = await response.json();
        if (!accepted.request_id) throw new Error("El servidor no devolvió un request_id.");
        const data = await pollUntilDone(accepted.request_id, loadingEl);
        if (loadingEl && loadingEl.parentNode) loadingEl.parentNode.removeChild(loadingEl);
        const result = data.result || {};
        const text = result.response || result.message || result.text || "(sin respuesta)";
        const conv = result.conversation_id || data.conversation_id;
        if (conv) {
          try { sessionStorage.setItem("kora_llm_conversation_id", conv); } catch (err) {}
        }
        appendMessage(text, "bot");
        const disclaimer = result.disclaimer ||
          "Esta información no constituye un diagnóstico médico ni sustituye el consejo de un profesional de la salud.";
        appendMessage(disclaimer, "bot");
      } catch (err) {
        if (loadingEl && loadingEl.parentNode) loadingEl.parentNode.removeChild(loadingEl);
        appendMessage("Error: " + (err.message || err), "error");
      } finally {
        setSending(false);
        if (input) input.focus();
      }
    });
  }
})();
