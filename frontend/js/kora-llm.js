/**
 * Kora LLM Chat – async recommendations via business + Redis (HU-044)
 *
 * Correct flow:
 *   Frontend → API Gateway → svc-business (POST /api/business/ai/recommendations/)
 *            → Redis → svc-ai → Redis (status)
 *            → Frontend polls GET /api/business/ai-requests/{id}/status/
 */
(function () {
  "use strict";

  var cfg = window.KoraConfig || {};
  var API_BASE = (cfg.API_BASE || "").replace(/\/$/, "");
  var ENDPOINTS = cfg.endpoints || {};
  var STORAGE = cfg.storageKeys || {};

  var LLM_URL = API_BASE + (ENDPOINTS.llmRecommendations || "/api/business/ai/recommendations/");
  var STATUS_BASE = API_BASE + (ENDPOINTS.aiRequestStatus || "/api/business/ai-requests/");

  var POLL_INTERVAL_MS = 1500;
  var POLL_TIMEOUT_MS = 90000;

  function ensureChatPanel() {
    if (document.getElementById("kora-chat-panel")) return;
    var panel = document.createElement("div");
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
      var style = document.createElement("style");
      style.id = "kora-chat-styles";
      style.textContent =
        ".kora-chat-panel{position:fixed;bottom:90px;right:24px;width:360px;max-width:calc(100vw - 32px);height:480px;max-height:calc(100vh - 120px);background:#fff;border-radius:16px;box-shadow:0 12px 40px rgba(0,0,0,.18);display:flex;flex-direction:column;z-index:9999;opacity:0;transform:translateY(20px) scale(.96);pointer-events:none;transition:opacity .25s ease,transform .25s ease;overflow:hidden;font-family:system-ui,sans-serif}" +
        ".kora-chat-panel.is-open{opacity:1;transform:none;pointer-events:auto}" +
        ".kora-chat-panel__header{display:flex;align-items:center;justify-content:space-between;padding:14px 16px;background:linear-gradient(135deg,#4CAF50,#2E7D32);color:#fff}" +
        ".kora-chat-panel__close{background:transparent;border:none;color:#fff;font-size:1.5rem;cursor:pointer;line-height:1}" +
        ".kora-chat-panel__messages{flex:1;overflow-y:auto;padding:12px 14px;display:flex;flex-direction:column;gap:10px;background:#f7faf7}" +
        ".kora-chat-msg{max-width:88%;padding:10px 12px;border-radius:12px;font-size:.92rem;line-height:1.4}" +
        ".kora-chat-msg--user{align-self:flex-end;background:#4CAF50;color:#fff;border-bottom-right-radius:4px}" +
        ".kora-chat-msg--bot{align-self:flex-start;background:#fff;color:#222;border:1px solid #e0e8e0;border-bottom-left-radius:4px}" +
        ".kora-chat-msg--loading{align-self:flex-start;background:#e8f5e9;color:#2e7d32;font-style:italic}" +
        ".kora-chat-msg--error{align-self:flex-start;background:#fdecea;color:#c0392b}" +
        ".kora-chat-msg p{margin:0}" +
        ".kora-chat-panel__form{display:flex;gap:8px;padding:10px 12px;border-top:1px solid #e0e8e0;background:#fff}" +
        ".kora-chat-panel__input{flex:1;border:1px solid #cfd8cf;border-radius:20px;padding:10px 14px;font-size:.95rem;outline:none}" +
        ".kora-chat-panel__input:focus{border-color:#4CAF50}" +
        ".kora-chat-panel__send{width:40px;height:40px;border:none;border-radius:50%;background:#4CAF50;color:#fff;font-size:1.1rem;cursor:pointer}" +
        ".kora-chat-panel__send:disabled{opacity:.55;cursor:not-allowed}" +
        ".kora-chat-toggle{position:fixed;bottom:24px;right:24px;width:56px;height:56px;border-radius:50%;border:none;background:linear-gradient(135deg,#4CAF50,#2E7D32);color:#fff;font-size:1.4rem;box-shadow:0 6px 20px rgba(46,125,50,.4);cursor:pointer;z-index:9998}";
      document.head.appendChild(style);
    }
  }

  function openPanel() {
    ensureChatPanel();
    var panel = document.getElementById("kora-chat-panel");
    if (panel) {
      panel.classList.add("is-open");
      panel.setAttribute("aria-hidden", "false");
    }
  }

  function closePanel() {
    var panel = document.getElementById("kora-chat-panel");
    if (panel) {
      panel.classList.remove("is-open");
      panel.setAttribute("aria-hidden", "true");
    }
  }

  var toggleBtn = document.getElementById("kora-chat-toggle");
  if (!toggleBtn) {
    toggleBtn = document.createElement("button");
    toggleBtn.id = "kora-chat-toggle";
    toggleBtn.className = "kora-chat-toggle";
    toggleBtn.type = "button";
    toggleBtn.setAttribute("aria-label", "Abrir chat Kora AI");
    toggleBtn.textContent = "💬";
    document.body.appendChild(toggleBtn);
  }
  toggleBtn.addEventListener("click", function () {
    var panel = document.getElementById("kora-chat-panel");
    if (panel && panel.classList.contains("is-open")) closePanel();
    else openPanel();
  });

  ensureChatPanel();
  var messagesBox = document.getElementById("kora-chat-messages");
  var form = document.getElementById("kora-chat-form");
  var input = document.getElementById("kora-chat-input");
  var sendBtn = document.getElementById("kora-chat-send");
  var closeBtn = document.getElementById("kora-chat-close");
  if (closeBtn) closeBtn.addEventListener("click", closePanel);

  function authHeaders() {
    var token = "";
    if (window.KoraApi && typeof window.KoraApi.getToken === "function") {
      token = window.KoraApi.getToken() || "";
    }
    if (!token) {
      try {
        token = sessionStorage.getItem(STORAGE.accessToken || "kora_access_token") || "";
      } catch (e) {}
    }
    var headers = { "Content-Type": "application/json" };
    if (token) headers["Authorization"] = "Bearer " + token;
    return headers;
  }

  function getUserContext() {
    try {
      var key = STORAGE.nutritionalProfile || "kora_nutritional_profile";
      var raw = sessionStorage.getItem(key) || localStorage.getItem(key);
      if (!raw) return null;
      var profile = JSON.parse(raw);
      var allowed = {
        sex: profile.sex,
        age: profile.age,
        weight: profile.weight || profile.weight_kg,
        height: profile.height || profile.height_cm,
        activity_level: profile.activity_level,
        goal: profile.goal,
        dietary_restrictions: profile.dietary_restrictions,
        notes: profile.notes
      };
      var cleaned = {};
      Object.keys(allowed).forEach(function (k) {
        if (allowed[k] !== undefined && allowed[k] !== null && allowed[k] !== "") {
          cleaned[k] = allowed[k];
        }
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
    var started = Date.now();
    while (Date.now() - started < POLL_TIMEOUT_MS) {
      var statusUrl = STATUS_BASE + encodeURIComponent(requestId) + "/status/";
      var response = await fetch(statusUrl, {
        method: "GET",
        headers: authHeaders()
      });
      if (response.status === 404) throw new Error("Solicitud no encontrada.");
      if (!response.ok) throw new Error("Error al consultar estado (HTTP " + response.status + ")");
      var data = await response.json();
      var status = data.status || "unknown";
      if (status === "processing") {
        if (loadingEl) {
          var p = loadingEl.querySelector("p");
          if (p) p.textContent = "Pensando… (" + Math.round((Date.now() - started) / 1000) + "s)";
        }
        await sleep(POLL_INTERVAL_MS);
        continue;
      }
      if (status === "failed") {
        throw new Error(
          (data.error && (data.error.message || data.error.code)) ||
          "El agente no pudo responder."
        );
      }
      if (status === "completed") return data;
      await sleep(POLL_INTERVAL_MS);
    }
    throw new Error("Tiempo de espera agotado. Intenta de nuevo en unos segundos.");
  }

  function appendMessage(text, type) {
    if (!messagesBox) return null;
    var div = document.createElement("div");
    div.className = "kora-chat-msg kora-chat-msg--" + type;
    var p = document.createElement("p");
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
      var prompt = (input.value || "").trim();
      if (!prompt) return;
      appendMessage(prompt, "user");
      input.value = "";
      setSending(true);
      var loadingEl = appendMessage("Pensando…", "loading");
      try {
        var conversationId = null;
        try {
          conversationId = sessionStorage.getItem(
            STORAGE.conversationId || "kora_llm_conversation_id"
          );
        } catch (err) {}

        var body = { prompt: prompt };
        if (conversationId) body.conversation_id = conversationId;
        var userContext = getUserContext();
        if (userContext) body.user_context = userContext;

        var response = await fetch(LLM_URL, {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify(body)
        });
        if (!response.ok) {
          var errBody = await response.json().catch(function () { return {}; });
          throw new Error(
            errBody.message || errBody.detail || "Error HTTP " + response.status
          );
        }
        var accepted = await response.json();
        if (!accepted.request_id) {
          throw new Error("El servidor no devolvió un request_id.");
        }

        var data = await pollUntilDone(accepted.request_id, loadingEl);
        if (loadingEl && loadingEl.parentNode) loadingEl.parentNode.removeChild(loadingEl);

        var result = data.result || {};
        var text = result.response || result.message || result.text || "(sin respuesta)";
        var conv = result.conversation_id || data.conversation_id;
        if (conv) {
          try {
            sessionStorage.setItem(
              STORAGE.conversationId || "kora_llm_conversation_id",
              conv
            );
          } catch (err) {}
        }
        appendMessage(text, "bot");
        var disclaimer =
          result.disclaimer ||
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
