/**
 * Kora Vision – Asynchronous food recognition (HU-042 / HU-045 / HU-051)
 */
(function () {
  "use strict";

  // Align with gateway: /api/business/* → svc-business /api/*
  // Correct paths (NO /nutrition/ prefix):
  //   POST /api/business/food-recognition/
  //   GET  /api/business/ai-requests/{id}/status/
  //   POST /api/business/food-recognition/{id}/confirm/
  const cfg = window.KoraConfig || {};
  const API_BASE = (cfg.API_BASE || "").replace(/\/$/, "");
  const ENDPOINTS = cfg.endpoints || {};
  const FOOD_RECOGNITION_URL =
    API_BASE + (ENDPOINTS.foodRecognition || "/api/business/food-recognition/");
  const STATUS_BASE =
    API_BASE + (ENDPOINTS.aiRequestStatus || "/api/business/ai-requests/");
  const CONFIRM_BASE =
    API_BASE + (ENDPOINTS.foodRecognitionConfirm || "/api/business/food-recognition/");

  const fileInput = document.getElementById("alimento-file");
  const previewBox = document.getElementById("alimento-preview");
  const previewImg = document.getElementById("alimento-preview-img");
  const previewPlaceholder = previewBox
    ? previewBox.querySelector(".s-alimento__preview-placeholder")
    : null;
  const btnObtener = document.getElementById("btn-obtener-ingredientes");
  const textareaIngredientes = document.getElementById("alimento-detecciones");
  const inputNombre = document.getElementById("alimento-nombre");
  const statusEl = document.getElementById("alimento-status");
  const confirmationPanel = document.getElementById("ai-confirmation-panel");
  const detectionsList = document.getElementById("ai-detections-list");
  const btnConfirmar = document.getElementById("btn-confirmar-deteccion");
  const btnRechazar = document.getElementById("btn-rechazar-deteccion");
  const btnUsar = document.getElementById("btn-usar-deteccion");

  let selectedFile = null;
  let currentRequestId = null;
  let pollTimer = null;
  let currentDetections = [];
  let isConfirmed = false;

  function authHeaders() {
    let token = "";
    if (window.KoraApi && typeof window.KoraApi.getToken === "function") {
      token = window.KoraApi.getToken() || "";
    }
    if (!token) {
      try {
        token =
          sessionStorage.getItem("kora_access_token") ||
          localStorage.getItem("kora_access_token") ||
          "";
      } catch (e) {}
    }
    const headers = {};
    if (token) headers["Authorization"] = "Bearer " + token;
    return headers;
  }

  function setStatus(msg, isError) {
    if (statusEl) {
      statusEl.textContent = msg || "";
      statusEl.style.color = isError ? "#c0392b" : "#2c3e50";
    }
  }

  function setLoading(isLoading) {
    if (!btnObtener) return;
    btnObtener.disabled = isLoading;
    btnObtener.textContent = isLoading ? "Procesando..." : "Analizar imagen";
  }

  function capitalize(str) {
    if (!str) return "";
    return str.charAt(0).toUpperCase() + str.slice(1);
  }

  function stopPolling() {
    if (pollTimer) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  }

  function hideConfirmationPanel() {
    if (confirmationPanel) confirmationPanel.style.display = "none";
    currentDetections = [];
    isConfirmed = false;
  }

  function syncTextarea() {
    if (!textareaIngredientes) return;
    if (currentDetections.length === 0) {
      textareaIngredientes.value = "No hay detecciones.";
      return;
    }
    textareaIngredientes.value = currentDetections
      .map(function (d) {
        const conf = Math.round((d.confidence || 0) * 100);
        return "• " + capitalize(d.food) + " (" + conf + "%)";
      })
      .join("\n");
    textareaIngredientes.disabled = false;
  }

  function renderDetectionsList() {
    if (!detectionsList) return;
    detectionsList.innerHTML = "";
    if (currentDetections.length === 0) {
      const empty = document.createElement("li");
      empty.textContent = "No hay detecciones para confirmar.";
      detectionsList.appendChild(empty);
      return;
    }
    currentDetections.forEach(function (det, index) {
      const li = document.createElement("li");
      li.style.cssText = "display:flex;align-items:center;gap:.5rem;margin-bottom:.5rem;flex-wrap:wrap;";
      const nameInput = document.createElement("input");
      nameInput.type = "text";
      nameInput.value = capitalize(det.food || "");
      nameInput.className = "s-alimento__input";
      nameInput.style.cssText = "flex:1;min-width:120px;";
      nameInput.dataset.index = String(index);
      nameInput.addEventListener("input", function () {
        const i = parseInt(nameInput.dataset.index, 10);
        if (!isNaN(i) && currentDetections[i]) currentDetections[i].food = nameInput.value.trim();
      });
      const confSpan = document.createElement("span");
      confSpan.textContent = Math.round((det.confidence || 0) * 100) + "%";
      const removeBtn = document.createElement("button");
      removeBtn.type = "button";
      removeBtn.textContent = "Eliminar";
      removeBtn.className = "s-alimento__btn s-alimento__btn--secondary";
      removeBtn.addEventListener("click", function () {
        currentDetections.splice(index, 1);
        renderDetectionsList();
        syncTextarea();
      });
      li.appendChild(nameInput);
      li.appendChild(confSpan);
      li.appendChild(removeBtn);
      detectionsList.appendChild(li);
    });
  }

  function showConfirmationPanel(detections) {
    currentDetections = detections.map(function (d) {
      return {
        food: (d.food || "").toString(),
        confidence: typeof d.confidence === "number" ? Math.min(1, Math.max(0, d.confidence)) : 0,
      };
    });
    isConfirmed = false;
    syncTextarea();
    renderDetectionsList();
    if (confirmationPanel) confirmationPanel.style.display = "block";
  }

  async function pollStatus(requestId) {
    try {
      const response = await fetch(
        STATUS_BASE + encodeURIComponent(requestId) + "/status/",
        { method: "GET", headers: authHeaders() }
      );
      if (response.status === 404) {
        setStatus("Solicitud no encontrada.", true);
        stopPolling();
        setLoading(false);
        return;
      }
      if (!response.ok) throw new Error("HTTP " + response.status);
      const data = await response.json();
      if (data.status === "processing") {
        setStatus("Procesando imagen con IA…");
        return;
      }
      stopPolling();
      setLoading(false);
      if (data.status === "failed") {
        setStatus((data.error && data.error.message) || "El análisis falló.", true);
        hideConfirmationPanel();
        return;
      }
      if (data.status === "completed" && data.result) {
        const detections = data.result.detections || [];
        currentRequestId = requestId;
        if (!detections.length) {
          if (textareaIngredientes) textareaIngredientes.value = "No se detectaron alimentos en la imagen.";
          setStatus("Análisis completado. No se detectaron alimentos.");
          hideConfirmationPanel();
          return;
        }
        const sorted = detections.slice().sort(function (a, b) {
          return (b.confidence || 0) - (a.confidence || 0);
        });
        showConfirmationPanel(sorted);
        setStatus("Análisis completado. Revisa, modifica y confirma antes de registrar el consumo.");
      }
    } catch (err) {
      setStatus("Error al consultar el estado: " + (err.message || err), true);
      stopPolling();
      setLoading(false);
    }
  }

  if (fileInput) {
    fileInput.addEventListener("change", function (e) {
      const file = e.target.files && e.target.files[0];
      if (!file) return;
      if (!file.type.startsWith("image/")) {
        alert("El archivo debe ser una imagen.");
        fileInput.value = "";
        return;
      }
      selectedFile = file;
      stopPolling();
      currentRequestId = null;
      hideConfirmationPanel();
      const reader = new FileReader();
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

  if (btnObtener) {
    btnObtener.addEventListener("click", async function () {
      if (!selectedFile) {
        alert("Primero agrega una imagen del alimento.");
        return;
      }
      stopPolling();
      hideConfirmationPanel();
      setLoading(true);
      setStatus("Enviando imagen para análisis asíncrono…");
      try {
        const formData = new FormData();
        formData.append("image", selectedFile);
        const response = await fetch(FOOD_RECOGNITION_URL, {
          method: "POST",
          headers: authHeaders(),
          body: formData,
        });
        if (!response.ok) {
          const errBody = await response.json().catch(function () { return {}; });
          throw new Error(errBody.message || errBody.detail || "Error HTTP " + response.status);
        }
        const data = await response.json();
        if (!data.request_id) throw new Error("El servidor no devolvió un request_id.");
        currentRequestId = data.request_id;
        setStatus("Solicitud aceptada. Procesamiento asíncrono en curso…");
        pollTimer = setInterval(function () { pollStatus(currentRequestId); }, 2000);
        setTimeout(function () { pollStatus(currentRequestId); }, 800);
      } catch (err) {
        setStatus("Error al enviar la imagen: " + (err.message || err), true);
        setLoading(false);
      }
    });
  }

  if (btnConfirmar) {
    btnConfirmar.addEventListener("click", async function () {
      if (!currentRequestId) {
        alert("Primero realiza un análisis de imagen.");
        return;
      }
      if (detectionsList) {
        detectionsList.querySelectorAll("input[type='text']").forEach(function (inp) {
          const i = parseInt(inp.dataset.index, 10);
          if (!isNaN(i) && currentDetections[i]) currentDetections[i].food = inp.value.trim();
        });
      }
      const toConfirm = currentDetections.filter(function (d) { return d.food && d.food.trim(); });
      if (!toConfirm.length) {
        alert("No hay alimentos válidos para confirmar.");
        return;
      }
      btnConfirmar.disabled = true;
      try {
        const response = await fetch(
          CONFIRM_BASE + encodeURIComponent(currentRequestId) + "/confirm/",
          {
            method: "POST",
            headers: Object.assign({ "Content-Type": "application/json" }, authHeaders()),
            body: JSON.stringify({
              action: "confirm",
              confirmed_foods: toConfirm.map(function (d) {
                return { food: d.food.trim(), confidence: d.confidence };
              }),
            }),
          }
        );
        if (!response.ok) {
          const errBody = await response.json().catch(function () { return {}; });
          throw new Error(errBody.message || "HTTP " + response.status);
        }
        const data = await response.json();
        isConfirmed = true;
        currentDetections = data.confirmed_foods || toConfirm;
        renderDetectionsList();
        syncTextarea();
        setStatus(data.message || "Alimentos confirmados.");
        try { sessionStorage.setItem("kora_last_confirmed_recognition", currentRequestId); } catch (e) {}
      } catch (err) {
        alert("Error al confirmar: " + (err.message || err));
        setStatus("Error al confirmar: " + (err.message || err), true);
      } finally {
        btnConfirmar.disabled = false;
      }
    });
  }

  if (btnRechazar) {
    btnRechazar.addEventListener("click", async function () {
      if (!currentRequestId) {
        alert("Primero realiza un análisis de imagen.");
        return;
      }
      if (!confirm("¿Seguro que deseas rechazar todas las detecciones?")) return;
      btnRechazar.disabled = true;
      try {
        const response = await fetch(
          CONFIRM_BASE + encodeURIComponent(currentRequestId) + "/confirm/",
          {
            method: "POST",
            headers: Object.assign({ "Content-Type": "application/json" }, authHeaders()),
            body: JSON.stringify({ action: "reject" }),
          }
        );
        if (!response.ok) {
          const errBody = await response.json().catch(function () { return {}; });
          throw new Error(errBody.message || "HTTP " + response.status);
        }
        const data = await response.json();
        isConfirmed = false;
        hideConfirmationPanel();
        if (textareaIngredientes) textareaIngredientes.value = "Resultado rechazado por el usuario.";
        setStatus(data.message || "Resultado rechazado.");
        try { sessionStorage.removeItem("kora_last_confirmed_recognition"); } catch (e) {}
      } catch (err) {
        alert("Error al rechazar: " + (err.message || err));
      } finally {
        btnRechazar.disabled = false;
      }
    });
  }

  if (btnUsar && inputNombre) {
    btnUsar.addEventListener("click", function () {
      if (!currentDetections.length) {
        alert("No hay detecciones disponibles.");
        return;
      }
      const seleccion = window.getSelection().toString().trim();
      let alimento = "";
      if (seleccion) {
        alimento = seleccion.replace(/^•\s*/, "").replace(/\s*\(\d+(?:\.\d+)?%\)\s*$/, "").trim();
      }
      if (!alimento && currentDetections[0]) alimento = currentDetections[0].food;
      if (!alimento) {
        alert("Selecciona un alimento válido.");
        return;
      }
      inputNombre.value = capitalize(alimento);
      inputNombre.dispatchEvent(new Event("input", { bubbles: true }));
    });
  }

  window.KoraVision = {
    getCurrentRequestId: function () { return currentRequestId; },
    isConfirmed: function () { return isConfirmed; },
    getConfirmedFoods: function () { return currentDetections.slice(); },
  };
})();
