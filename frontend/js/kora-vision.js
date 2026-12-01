/**
 * Kora Vision – Asynchronous food recognition via Redis (HU-042 / HU-045 / HU-051)
 *
 * Flow:
 *  1. Upload image → POST /api/business/nutrition/food-recognition/ → 202 + request_id
 *  2. Poll GET  /api/business/nutrition/ai-requests/{request_id}/status/
 *  3. When completed, show detections and allow confirm/reject
 */
(function () {
  "use strict";

  const BUSINESS_BASE =
    (window.KoraConfig && window.KoraConfig.BUSINESS_BASE) ||
    window.KORA_BUSINESS_BASE_URL ||
    "/api/business";

  const fileInput = document.getElementById("alimento-file");
  const previewBox = document.getElementById("alimento-preview");
  const previewImg = document.getElementById("alimento-preview-img");
  const previewPlaceholder = previewBox
    ? previewBox.querySelector(".s-alimento__preview-placeholder")
    : null;
  const btnObtener = document.getElementById("btn-obtener-ingredientes");
  const textareaIngredientes = document.getElementById("alimento-detecciones");
  const btnModificar = document.getElementById("btn-usar-deteccion");
  const inputNombre = document.getElementById("alimento-nombre");
  const statusEl = document.getElementById("alimento-status");

  let selectedFile = null;
  let currentRequestId = null;
  let pollTimer = null;

  function authHeaders() {
    const token =
      (window.KoraAuth && window.KoraAuth.getAccessToken && window.KoraAuth.getAccessToken()) ||
      localStorage.getItem("kora_access_token") ||
      sessionStorage.getItem("kora_access_token") ||
      "";
    const headers = {};
    if (token) {
      headers["Authorization"] = `Bearer ${token}`;
    }
    return headers;
  }

  function setStatus(msg, isError) {
    if (statusEl) {
      statusEl.textContent = msg || "";
      statusEl.style.color = isError ? "#c0392b" : "#2c3e50";
    } else if (msg) {
      console.log("[kora-vision]", msg);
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

  async function pollStatus(requestId) {
    try {
      const response = await fetch(
        `${BUSINESS_BASE}/nutrition/ai-requests/${requestId}/status/`,
        {
          method: "GET",
          headers: authHeaders(),
        }
      );

      if (response.status === 404) {
        setStatus("Solicitud no encontrada.", true);
        stopPolling();
        setLoading(false);
        return;
      }

      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }

      const data = await response.json();

      if (data.status === "processing") {
        setStatus("Procesando imagen con IA… (esto puede tardar unos segundos)");
        return;
      }

      stopPolling();
      setLoading(false);

      if (data.status === "failed") {
        const errMsg =
          (data.error && data.error.message) || "El análisis falló.";
        setStatus(errMsg, true);
        if (textareaIngredientes) {
          textareaIngredientes.value = "";
        }
        return;
      }

      if (data.status === "completed" && data.result) {
        const detections = data.result.detections || [];
        currentRequestId = requestId;

        if (detections.length === 0) {
          if (textareaIngredientes) {
            textareaIngredientes.value =
              "No se detectaron alimentos en la imagen.";
            textareaIngredientes.disabled = false;
          }
          setStatus("Análisis completado. No se detectaron alimentos.");
          return;
        }

        const sorted = detections
          .slice()
          .sort((a, b) => (b.confidence || 0) - (a.confidence || 0));

        const text = sorted
          .map((d) => {
            const conf = Math.round((d.confidence || 0) * 100);
            return `• ${capitalize(d.food)} (${conf}%)`;
          })
          .join("\n");

        if (textareaIngredientes) {
          textareaIngredientes.value = text;
          textareaIngredientes.disabled = false;
        }

        setStatus(
          "Análisis completado. Revisa los alimentos y confírmalos antes de registrar el consumo."
        );

        // Optionally auto-confirm all for convenience; user can still modify
        // via the confirm endpoint if a confirm button exists.
      }
    } catch (err) {
      console.error("[kora-vision] poll error", err);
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

      const reader = new FileReader();
      reader.onload = function (ev) {
        if (previewImg) {
          previewImg.src = ev.target.result;
          previewImg.style.display = "block";
        }
        if (previewPlaceholder) {
          previewPlaceholder.style.display = "none";
        }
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
      setLoading(true);
      setStatus("Enviando imagen para análisis asíncrono…");

      try {
        const formData = new FormData();
        formData.append("image", selectedFile);

        const response = await fetch(
          `${BUSINESS_BASE}/nutrition/food-recognition/`,
          {
            method: "POST",
            headers: authHeaders(),
            body: formData,
          }
        );

        if (!response.ok) {
          const errBody = await response.json().catch(() => ({}));
          throw new Error(
            errBody.message ||
              errBody.detail ||
              errBody.error ||
              `Error HTTP ${response.status}`
          );
        }

        const data = await response.json();
        const requestId = data.request_id;

        if (!requestId) {
          throw new Error("El servidor no devolvió un request_id.");
        }

        currentRequestId = requestId;
        setStatus(
          "Solicitud aceptada. Procesamiento asíncrono en curso… (request_id: " +
            requestId.slice(0, 8) +
            "…)"
        );

        // Start polling every 2 seconds
        pollTimer = setInterval(function () {
          pollStatus(requestId);
        }, 2000);

        // Immediate first poll after a short delay
        setTimeout(function () {
          pollStatus(requestId);
        }, 800);
      } catch (err) {
        console.error("[kora-vision]", err);
        setStatus("Error al enviar la imagen: " + (err.message || err), true);
        setLoading(false);
      }
    });
  }

  // Confirm button support (optional element with id="btn-confirmar-deteccion")
  const btnConfirmar = document.getElementById("btn-confirmar-deteccion");
  if (btnConfirmar) {
    btnConfirmar.addEventListener("click", async function () {
      if (!currentRequestId) {
        alert("Primero realiza un análisis de imagen.");
        return;
      }

      try {
        const response = await fetch(
          `${BUSINESS_BASE}/nutrition/food-recognition/${currentRequestId}/confirm/`,
          {
            method: "POST",
            headers: {
              ...authHeaders(),
              "Content-Type": "application/json",
            },
            body: JSON.stringify({ action: "confirm" }),
          }
        );

        if (!response.ok) {
          const errBody = await response.json().catch(() => ({}));
          throw new Error(errBody.message || `HTTP ${response.status}`);
        }

        const data = await response.json();
        setStatus(
          data.message ||
            "Alimentos confirmados. Ya puedes registrar el consumo."
        );
      } catch (err) {
        console.error("[kora-vision] confirm", err);
        alert("Error al confirmar: " + (err.message || err));
      }
    });
  }

  if (btnModificar && textareaIngredientes && inputNombre) {
    btnModificar.addEventListener("click", function () {
      const seleccion = window.getSelection().toString().trim();

      if (!seleccion) {
        alert("Selecciona con el cursor el alimento que deseas utilizar.");
        return;
      }

      const alimento = seleccion
        .replace(/^•\s*/, "")
        .replace(/\s*\(\d+(?:\.\d+)?%\)\s*$/, "")
        .trim();

      if (!alimento) {
        alert("Selecciona un alimento válido.");
        return;
      }

      inputNombre.value = alimento;
      inputNombre.dispatchEvent(new Event("input", { bubbles: true }));
    });
  }
})();
