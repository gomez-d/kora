
(function () {
  "use strict";

  var cfg = window.KoraConfig || {};
  var API_BASE = (cfg.API_BASE || "").replace(/\/$/, "");
  var ENDPOINTS = cfg.endpoints || {};
  var STORAGE = cfg.storageKeys || {};

  var LLM_URL = API_BASE +
    (ENDPOINTS.llmRecommendations || "/api/business/ai/recommendations/");

  var STATUS_BASE = API_BASE +
    (ENDPOINTS.aiRequestStatus || "/api/business/ai-requests/");

  var POLL_INTERVAL_MS = 1500;
  var POLL_TIMEOUT_MS = 90000;

  function authHeaders() {
    var token = "";

    if (window.KoraApi &&
        typeof window.KoraApi.getToken === "function") {
      token = window.KoraApi.getToken() || "";
    }

    if (!token) {
      try {
        token = sessionStorage.getItem(
          STORAGE.accessToken || "kora_access_token"
        ) || "";
      } catch (e) {}
    }

    var headers = {
      "Content-Type": "application/json"
    };

    if (token) {
      headers.Authorization = "Bearer " + token;
    }

    return headers;
  }

  function getUserContext() {
    try {
      var key = STORAGE.nutritionalProfile ||
        "kora_nutritional_profile";

      var raw = sessionStorage.getItem(key) ||
        localStorage.getItem(key);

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

      Object.keys(allowed).forEach(function (key) {
        var value = allowed[key];

        if (value !== undefined && value !== null && value !== "") {
          cleaned[key] = value;
        }
      });

      return Object.keys(cleaned).length ? cleaned : null;

    } catch (error) {
      return null;
    }
  }

  function sleep(ms) {
    return new Promise(function (resolve) {
      setTimeout(resolve, ms);
    });
  }

  async function pollUntilDone(requestId, loadingEl) {
    var started = Date.now();

    while (Date.now() - started < POLL_TIMEOUT_MS) {
      var statusUrl = STATUS_BASE +
        encodeURIComponent(requestId) + "/status/";

      var response = await fetch(statusUrl, {
        method: "GET",
        headers: authHeaders()
      });

      if (response.status === 404) {
        throw new Error("Solicitud no encontrada.");
      }

      if (!response.ok) {
        throw new Error(
          "Error al consultar estado (HTTP " + response.status + ")"
        );
      }

      var data = await response.json();
      var status = data.status || "unknown";

      if (status === "processing") {
        if (loadingEl) {
          var p = loadingEl.querySelector("p");

          if (p) {
            var seconds = Math.round((Date.now() - started) / 1000);
            p.textContent = "Pensando… (" + seconds + "s)";
          }
        }

        await sleep(POLL_INTERVAL_MS);
        continue;
      }

      if (status === "failed") {
        throw new Error(
          (data.error &&
            (data.error.message || data.error.code)) ||
          "El agente no pudo responder."
        );
      }

      if (status === "completed") return data;

      await sleep(POLL_INTERVAL_MS);
    }

    throw new Error(
      "Tiempo de espera agotado. Intenta de nuevo en unos segundos."
    );
  }

  function removeMessage(element) {
    if (element && element.parentNode) {
      element.parentNode.removeChild(element);
    }
  }

  function initChatEvents() {
    var form = document.getElementById("kora-chat-form");
    var input = document.getElementById("kora-chat-input");

    if (!form || !input || !window.KoraChatUI) {
      console.error("No se pudo inicializar Kora Chat.");
      return;
    }

    form.addEventListener("submit", async function (event) {
      event.preventDefault();

      var prompt = (input.value || "").trim();
      if (!prompt) return;

      window.KoraChatUI.appendMessage(prompt, "user");
      input.value = "";

      window.KoraChatUI.setSending(true);

      var loadingEl = window.KoraChatUI.appendMessage(
        "Pensando…",
        "loading"
      );

      try {
        var conversationId = null;

        try {
          conversationId = sessionStorage.getItem(
            STORAGE.conversationId || "kora_llm_conversation_id"
          );
        } catch (error) {}

        var body = {
          prompt: prompt
        };

        if (conversationId) {
          body.conversation_id = conversationId;
        }

        var userContext = getUserContext();

        if (userContext) {
          body.user_context = userContext;
        }

        var response = await fetch(LLM_URL, {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify(body)
        });

        if (!response.ok) {
          var errorBody = await response.json().catch(function () {
            return {};
          });

          throw new Error(
            errorBody.message ||
            errorBody.detail ||
            "Error HTTP " + response.status
          );
        }

        var accepted = await response.json();

        if (!accepted.request_id) {
          throw new Error(
            "El servidor no devolvió un request_id."
          );
        }

        var data = await pollUntilDone(
          accepted.request_id,
          loadingEl
        );

        removeMessage(loadingEl);

        var result = data.result || {};

        var answer = result.response ||
          result.message ||
          result.text ||
          "(sin respuesta)";

        var conv = result.conversation_id ||
          data.conversation_id;

        if (conv) {
          try {
            sessionStorage.setItem(
              STORAGE.conversationId || "kora_llm_conversation_id",
              conv
            );
          } catch (error) {}
        }

        window.KoraChatUI.appendMessage(answer, "bot");

        var disclaimer = result.disclaimer ||
          "Esta información no constituye un diagnóstico médico ni sustituye el consejo de un profesional de la salud.";

        window.KoraChatUI.appendMessage(disclaimer, "bot");

      } catch (error) {
        removeMessage(loadingEl);

        window.KoraChatUI.appendMessage(
          "Error: " + (error.message || error),
          "error"
        );

      } finally {
        window.KoraChatUI.setSending(false);
        input.focus();
      }
    });
  }

  initChatEvents();
})();
