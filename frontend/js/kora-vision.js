/**
 * Kora Vision – reconocimiento asíncrono de alimentos (HU-042 / HU-045)
 *
 * Responsabilidad única: subir la foto, esperar el resultado de la IA y
 * AVISAR a la pantalla mediante eventos. No toca campos de alimentos ni
 * registra consumos (eso lo hace kora-nutrition.js).
 *
 * Flujo con el backend (svc-business, vía gateway):
 *   POST /api/business/food-recognition/                  → 202 { request_id }
 *   GET  /api/business/ai-requests/{id}/status/           → processing | completed | failed
 *   POST /api/business/food-recognition/{id}/confirm/     → confirma / rechaza
 *
 * Eventos que emite (document):
 *   kora:vision:reset        – se eligió otra foto; hay que limpiar resultados
 *   kora:vision:detections   – detail: { requestId, detections: [{food, confidence}] }
 *   kora:vision:empty        – el análisis terminó sin alimentos
 *
 * Depende de: kora-config.js, kora-api.js
 */
(function () {
  "use strict";

  var POLL_INTERVAL_MS = 2000;
  var MAX_POLLS = 90; // ~3 minutos

  var fileInput = document.getElementById("alimento-file");
  var previewImg = document.getElementById("alimento-preview-img");
  var previewBox = document.getElementById("alimento-preview");
  var previewPlaceholder = previewBox
    ? previewBox.querySelector(".s-alimento__preview-placeholder")
    : null;
  var btnAnalyze = document.getElementById("btn-obtener-ingredientes");
  var statusEl = document.getElementById("alimento-status");

  // Si la página no tiene el bloque de foto, el módulo no hace nada.
  if (!fileInput && !btnAnalyze) {
    window.KoraVision = {
      getCurrentRequestId: function () { return null; },
      isConfirmed: function () { return false; },
      confirm: function () { return Promise.resolve(false); },
      reject: function () { return Promise.resolve(false); },
      reset: function () {},
      setStatus: function () {}
    };
    return;
  }

  var selectedFile = null;
  var currentRequestId = null;
  var pollTimer = null;
  var pollCount = 0;
  var polling = false;
  var confirmed = false;

  function emit(name, detail) {
    document.dispatchEvent(new CustomEvent(name, { detail: detail || {} }));
  }

  function setStatus(msg, isError) {
    if (!statusEl) return;
    statusEl.textContent = msg || "";
    statusEl.style.color = isError ? "#c0392b" : "#2c3e50";
  }

  function setLoading(isLoading) {
    if (!btnAnalyze) return;
    btnAnalyze.disabled = isLoading;
    btnAnalyze.textContent = isLoading ? "Analizando…" : "Analizar alimentos";
  }

  function stopPolling() {
    if (pollTimer) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
    polling = false;
  }

  function storeConfirmedId(id) {
    try {
      if (id) sessionStorage.setItem("kora_last_confirmed_recognition", id);
      else sessionStorage.removeItem("kora_last_confirmed_recognition");
    } catch (e) {}
  }

  function normalizeDetections(list) {
    return (Array.isArray(list) ? list : [])
      .map(function (d) {
        var conf = typeof d.confidence === "number" ? d.confidence : 0;
        return {
          food: String(d.food || "").trim(),
          confidence: Math.min(1, Math.max(0, conf))
        };
      })
      .filter(function (d) { return d.food; })
      .sort(function (a, b) { return b.confidence - a.confidence; });
  }

  async function pollOnce() {
    // Evita solapar peticiones si el backend tarda más que el intervalo.
    if (polling || !currentRequestId) return;
    polling = true;
    var requestId = currentRequestId;

    try {
      pollCount += 1;
      var data = await KoraApi.getAiRequestStatus(requestId);

      // El usuario cambió de foto mientras esperábamos.
      if (requestId !== currentRequestId) return;

      if (data.status === "processing" || data.status === "pending") {
        if (pollCount >= MAX_POLLS) {
          stopPolling();
          setLoading(false);
          setStatus("El análisis tardó demasiado. Inténtalo de nuevo.", true);
        } else {
          setStatus("Analizando la imagen con IA…");
        }
        return;
      }

      stopPolling();
      setLoading(false);

      if (data.status === "failed") {
        setStatus(
          (data.error && data.error.message) || "El análisis falló. Inténtalo de nuevo.",
          true
        );
        return;
      }

      if (data.status === "completed") {
        var detections = normalizeDetections(data.result && data.result.detections);
        if (!detections.length) {
          setStatus("No se detectaron alimentos en la imagen.");
          emit("kora:vision:empty", { requestId: requestId });
          return;
        }
        setStatus("Alimentos detectados. Revisa las cantidades y registra tu consumo.");
        emit("kora:vision:detections", {
          requestId: requestId,
          detections: detections
        });
      }
    } catch (err) {
      if (requestId !== currentRequestId) return;
      stopPolling();
      setLoading(false);
      if (err && err.status === 404) {
        setStatus("No se encontró la solicitud de análisis.", true);
      } else {
        setStatus("Error al consultar el análisis: " + (err.message || err), true);
      }
    } finally {
      polling = false;
    }
  }

  function resetAnalysis() {
    stopPolling();
    currentRequestId = null;
    confirmed = false;
    pollCount = 0;
    storeConfirmedId(null);
    setLoading(false);
    emit("kora:vision:reset");
  }

  if (fileInput) {
    fileInput.addEventListener("change", function (e) {
      var file = e.target.files && e.target.files[0];
      if (!file) return;
      if (!file.type || file.type.indexOf("image/") !== 0) {
        setStatus("El archivo debe ser una imagen.", true);
        fileInput.value = "";
        return;
      }
      selectedFile = file;
      resetAnalysis();
      setStatus("Foto lista. Pulsa «Analizar alimentos».");

      var reader = new FileReader();
      reader.onload = function (ev) {
        if (previewImg) {
          previewImg.src = ev.target.result;
          previewImg.style.display = "block";
        }
        if (previewPlaceholder) previewPlaceholder.style.display = "none";
      };
      reader.readAsDataURL(file);
    });
  }

  if (btnAnalyze) {
    btnAnalyze.addEventListener("click", async function () {
      if (!selectedFile) {
        setStatus("Primero elige o toma una foto de tu comida.", true);
        return;
      }
      resetAnalysis();
      setLoading(true);
      setStatus("Enviando la imagen…");

      try {
        var data = await KoraApi.requestFoodRecognition(selectedFile);
        if (!data || !data.request_id) {
          throw new Error("El servidor no devolvió un identificador de análisis.");
        }
        currentRequestId = data.request_id;
        pollCount = 0;
        setStatus("Imagen recibida. Analizando…");
        pollTimer = setInterval(pollOnce, POLL_INTERVAL_MS);
        setTimeout(pollOnce, 800);
      } catch (err) {
        setLoading(false);
        setStatus("No se pudo enviar la imagen: " + (err.message || err), true);
      }
    });
  }

  /**
   * Confirma ante el backend los alimentos que el usuario revisó.
   * El backend exige la confirmación antes de aceptar un consumo con
   * `recognition_request_id` (HU-045). Es idempotente: si ya estaba
   * confirmado (409 already_confirmed) se considera correcto.
   *
   * @param {Array<{food:string, confidence:number}>} foods
   */
  async function confirm(foods) {
    if (!currentRequestId) return false;
    if (confirmed) return true;

    var list = (foods || [])
      .map(function (f) {
        return { food: String(f.food || "").trim(), confidence: f.confidence };
      })
      .filter(function (f) { return f.food; });
    if (!list.length) throw new Error("No hay alimentos para confirmar.");

    try {
      await KoraApi.confirmFoodRecognition(currentRequestId, {
        action: "confirm",
        confirmed_foods: list
      });
    } catch (err) {
      var code = err && err.data && err.data.code;
      if (!(err && err.status === 409 && code === "already_confirmed")) {
        throw err;
      }
    }
    confirmed = true;
    storeConfirmedId(currentRequestId);
    return true;
  }

  /** Rechaza el resultado de la IA (el backend lo marca como rechazado). */
  async function reject() {
    if (!currentRequestId) return false;
    try {
      await KoraApi.confirmFoodRecognition(currentRequestId, { action: "reject" });
    } catch (err) {
      var code = err && err.data && err.data.code;
      if (!(err && err.status === 409 && code === "already_rejected")) {
        throw err;
      }
    }
    resetAnalysis();
    setStatus("Análisis descartado.");
    return true;
  }

  window.KoraVision = {
    getCurrentRequestId: function () { return currentRequestId; },
    isConfirmed: function () { return confirmed; },
    confirm: confirm,
    reject: reject,
    reset: resetAnalysis,
    setStatus: setStatus
  };
})();
