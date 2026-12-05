/**
 * Kora nutrition UI wiring — profiles, consumptions, progress.
 * Depends on: kora-config.js, kora-api.js, kora-session.js
 */
(function () {
  "use strict";

  function getUserId() {
    var user = (window.KoraApi && KoraApi.getUser()) || {};
    return user.user_id || user.id || null;
  }

  function cmFromMeters(m) {
    var n = parseFloat(m);
    if (isNaN(n)) return "";
    return n > 3 ? n : Math.round(n * 1000) / 10; 
  }

  function metersFromCm(cm) {
    var n = parseFloat(cm);
    if (isNaN(n)) return n;
    return n > 3 ? n / 100 : n;
  }

  function showMsg(el, text, isError) {
    if (!el) return;
    el.textContent = text || "";
    el.style.color = isError ? "#c0392b" : "#2e7d32";
  }

  
  async function initNutritionalProfilePage() {
    var form = document.getElementById("form-perfil-nutricional");
    if (!form || !window.KoraApi) return;

    var userId = getUserId();
    if (!userId) return;

    var msgEl = document.getElementById("profile-message");
    var profileId = null;

    
    try {
      var data = await KoraApi.listNutritionalProfiles(userId);
      var list = KoraApi.asList(data);
      if (list.length) {
        var p = list[0];
        profileId = p.id;
        var sexEl = document.getElementById("profile-sex");
        var weightEl = document.getElementById("profile-weight");
        var heightEl = document.getElementById("profile-height");
        var activityEl = document.getElementById("profile-activity");
        if (sexEl) sexEl.value = p.sex || "";
        if (weightEl) weightEl.value = p.weight != null ? p.weight : "";
        if (heightEl) heightEl.value = cmFromMeters(p.height);
        if (activityEl) activityEl.value = p.activity_level || "";
        
        try {
          var cached = JSON.parse(sessionStorage.getItem("kora_nutritional_profile") || "{}");
          var ageEl = document.getElementById("profile-age");
          if (ageEl && cached.age) ageEl.value = cached.age;
        } catch (e) {}
      }
    } catch (err) {
      showMsg(msgEl, err.message || "No se pudo cargar el perfil.", true);
    }

    form.addEventListener("submit", async function (e) {
      e.preventDefault();
      var heightCm = parseFloat(document.getElementById("profile-height").value);
      var payload = {
        sex: document.getElementById("profile-sex").value,
        weight: document.getElementById("profile-weight").value,
        height: String(metersFromCm(heightCm)),
        activity_level: document.getElementById("profile-activity").value
      };

      var ageEl = document.getElementById("profile-age");
      var age = ageEl ? parseInt(ageEl.value, 10) : null;

      try {
        var saved;
        if (profileId) {
          saved = await KoraApi.updateNutritionalProfile(profileId, payload);
        } else {
          payload.user_id = userId;
          saved = await KoraApi.createNutritionalProfile(payload);
          profileId = saved && (saved.id || (saved.data && saved.data.id));
        }

        var cached = Object.assign({}, payload, {
          id: profileId,
          user_id: userId,
          age: age,
          height_cm: heightCm,
          weight_kg: payload.weight
        });
        try {
          sessionStorage.setItem("kora_nutritional_profile", JSON.stringify(cached));
        } catch (err) {}

        showMsg(msgEl, "Perfil guardado correctamente.", false);
      } catch (err) {
        showMsg(msgEl, err.message || "No se pudo guardar el perfil.", true);
      }
    });
  }

  
  // ======================================================================
  // Utilidades compartidas (registro de consumo + historial)
  // ======================================================================

  function normText(s) {
    return String(s || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, " ")
      .trim();
  }

  function singularize(word) {
    if (word.length > 4 && /ies$/.test(word)) return word.slice(0, -3) + "y";
    if (word.length > 4 && /oes$/.test(word)) return word.slice(0, -2);
    if (word.length > 3 && /s$/.test(word) && !/ss$/.test(word)) return word.slice(0, -1);
    return word;
  }

  function tokensOf(s) {
    return normText(s).split(" ").filter(Boolean).map(singularize);
  }

  function titleCase(s) {
    return String(s || "")
      .toLowerCase()
      .replace(/(^|\s)(\S)/g, function (m, sp, ch) { return sp + ch.toUpperCase(); });
  }

  function pad2(n) {
    return String(n).padStart(2, "0");
  }

  function localDateStr(d) {
    return d.getFullYear() + "-" + pad2(d.getMonth() + 1) + "-" + pad2(d.getDate());
  }

  function localTimeStr(d) {
    return pad2(d.getHours()) + ":" + pad2(d.getMinutes());
  }

  function round1(n) {
    var x = Number(n);
    return isNaN(x) ? null : Math.round(x * 10) / 10;
  }

  /** Convierte errores del backend (incluidos los de validación DRF) en texto legible. */
  function errorMessage(err, fallback) {
    var data = err && err.data;
    if (data && typeof data === "object") {
      if (typeof data.message === "string" && data.message) return data.message;
      var parts = [];
      var walk = function (v, key) {
        if (v == null) return;
        if (typeof v === "string") parts.push(v);
        else if (Array.isArray(v)) v.forEach(function (x) { walk(x, key); });
        else if (typeof v === "object") {
          Object.keys(v).forEach(function (k) {
            if (k === "success" || k === "code") return;
            walk(v[k], k);
          });
        }
      };
      walk(data);
      if (parts.length) return parts.join(" ").slice(0, 220);
    }
    return (err && err.message) || fallback || "Ocurrió un error inesperado.";
  }

  // Catálogo de alimentos (se carga una sola vez, con todas sus páginas).
  var catalogPromise = null;

  function loadCatalog() {
    if (!catalogPromise) {
      catalogPromise = (async function () {
        var all = [];
        var page = 1;
        while (page <= 20) {
          var data = await KoraApi.listFoods({ page: page, page_size: 100, ordering: "name" });
          var pg = KoraApi.asPage(data);
          all = all.concat(pg.results);
          if (!pg.next) break;
          page += 1;
        }
        return all;
      })().catch(function (err) {
        catalogPromise = null;
        throw err;
      });
    }
    return catalogPromise;
  }

  /**
   * Relaciona un nombre detectado por la IA (p. ej. "chicken") con un alimento
   * del catálogo. Solo acepta coincidencias seguras (mismo nombre, singular/plural
   * o mismas palabras en otro orden); si no hay, devuelve null y el usuario elige.
   */
  function matchCatalogFood(catalog, detectedName) {
    var n = normText(detectedName);
    if (!n) return null;
    var nTokens = tokensOf(detectedName);
    var nSingular = nTokens.join(" ");
    var nSorted = nTokens.slice().sort().join(" ");
    var i, f;

    for (i = 0; i < catalog.length; i++) {
      if (normText(catalog[i].name) === n) return catalog[i];
    }
    for (i = 0; i < catalog.length; i++) {
      f = catalog[i];
      if (tokensOf(f.name).join(" ") === nSingular) return f;
    }
    for (i = 0; i < catalog.length; i++) {
      f = catalog[i];
      if (tokensOf(f.name).sort().join(" ") === nSorted) return f;
    }
    return null;
  }

  function unitLabel(food) {
    return food && String(food.serving_unit).toUpperCase() === "ML" ? "ml" : "g";
  }

  function nutrientPer(food, type, quantity) {
    if (!food || !Array.isArray(food.nutrients)) return null;
    for (var i = 0; i < food.nutrients.length; i++) {
      if (food.nutrients[i].nutrient_type === type) {
        var v = (parseFloat(food.nutrients[i].amount) * quantity) / 100;
        return isNaN(v) ? null : v;
      }
    }
    return null;
  }

  // ======================================================================
  // Registrar consumo: foto → tarjetas por alimento → un registro por alimento
  // ======================================================================

  function initFoodIntakePage() {
    var form = document.getElementById("form-registro-consumo");
    if (!form || !window.KoraApi) return;

    var cardsEl = document.getElementById("intake-cards");
    var fechaInput = document.getElementById("alimento-fecha");
    var horaInput = document.getElementById("alimento-hora");
    var notesInput = document.getElementById("alimento-notas");
    var summaryEl = document.getElementById("intake-summary");
    var btnRegister = document.getElementById("btn-registrar-consumos");
    var btnDiscard = document.getElementById("btn-descartar-analisis");
    var addSelect = document.getElementById("intake-add-food");
    var btnAdd = document.getElementById("btn-agregar-alimento");

    var catalogList = [];
    var catalogById = {};
    var cards = [];
    var uidSeq = 0;
    var submitting = false;

    // Fecha y hora compartidas: por defecto, ahora mismo (hora local).
    var now = new Date();
    if (fechaInput && !fechaInput.value) fechaInput.value = localDateStr(now);
    if (horaInput && !horaInput.value) horaInput.value = localTimeStr(now);

    function setSummary(text, isError) {
      if (!summaryEl) return;
      summaryEl.textContent = text || "";
      summaryEl.style.color = isError ? "#c0392b" : "#2e7d32";
    }

    function showResults() {
      form.style.display = "block";
    }

    function hideResultsIfEmpty() {
      if (!cards.length) {
        form.style.display = "none";
        setSummary("");
      }
    }

    function defaultQuantity(food) {
      var s = food ? parseFloat(food.serving_size) : NaN;
      return s > 0 ? s : 100;
    }

    function pendingCount() {
      return cards.filter(function (c) { return c.status !== "done"; }).length;
    }

    function refreshButtons() {
      if (!btnRegister) return;
      var anyDone = cards.some(function (c) { return c.status === "done"; });
      btnRegister.disabled = submitting || cards.length === 0;
      btnRegister.textContent = submitting
        ? "Registrando…"
        : anyDone && pendingCount() > 0
          ? "Reintentar los que faltan"
          : cards.length === 1
            ? "Registrar consumo"
            : "Registrar consumos";
      if (btnDiscard) {
        btnDiscard.style.display = anyDone ? "none" : "";
        btnDiscard.disabled = submitting;
      }
    }

    function setCardState(card, status, message) {
      card.status = status;
      var el = card.els;
      el.li.classList.toggle("is-done", status === "done");
      el.li.classList.toggle("is-error", status === "error");
      el.state.textContent = message || "";
      el.state.className = "s-intake__state" +
        (status === "done" ? " is-ok" : status === "error" ? " is-error" : ""); co
      var lock = status === "done" || status === "saving";
      el.qty.disabled = lock;
      el.select.disabled = lock;
      el.remove.disabled = lock;
      refreshButtons();
    }

    function updateNutrition(card) {
      var q = card.quantity;
      var el = card.els;
      el.unit.textContent = unitLabel(card.food);
      if (!card.food || !(q > 0)) {
        el.nutrition.textContent = card.food ? "" : "Elige el alimento del catálogo para ver sus nutrientes.";
        return;
      }
      var kcal = nutrientPer(card.food, "CALORIES", q);
      var p = nutrientPer(card.food, "PROTEIN", q);
      var c = nutrientPer(card.food, "CARBOHYDRATES", q);
      var f = nutrientPer(card.food, "FAT", q);
      if (kcal == null) {
        el.nutrition.textContent = "";
        return;
      }
      el.nutrition.textContent =
        "≈ " + round1(kcal) + " kcal · Proteína " + round1(p) +
        " g · Carbohidratos " + round1(c) + " g · Grasas " + round1(f) + " g";
    }

    function buildCard(card) {
      var li = document.createElement("li");
      li.className = "s-intake__card";

      var head = document.createElement("div");
      head.className = "s-intake__card-head";

      var titleWrap = document.createElement("div");
      var title = document.createElement("h4");
      title.className = "s-intake__food-name";
      title.textContent = titleCase(card.detected || (card.food && card.food.name) || "Alimento");
      var badge = document.createElement("span");
      badge.className = "s-intake__badge";
      badge.textContent = card.source === "ai"
        ? "Alimento detectado por IA · " + Math.round((card.confidence || 0) * 100) + " % de confianza"
        : "Agregado desde el catálogo";
      titleWrap.appendChild(title);
      titleWrap.appendChild(badge);

      var remove = document.createElement("button");
      remove.type = "button";
      remove.className = "s-intake__remove";
      remove.textContent = "×";
      remove.setAttribute("aria-label", "Quitar " + title.textContent);
      remove.addEventListener("click", function () {
        var idx = cards.indexOf(card);
        if (idx >= 0) cards.splice(idx, 1);
        li.remove();
        refreshButtons();
        hideResultsIfEmpty();
      });

      head.appendChild(titleWrap);
      head.appendChild(remove);

      var fields = document.createElement("div");
      fields.className = "s-intake__card-fields";

      // Alimento del catálogo (aporta el UUID que exige el backend)
      var foodLabel = document.createElement("label");
      foodLabel.textContent = "Alimento del catálogo";
      var select = document.createElement("select");
      select.className = "s-alimento__input s-alimento__select";
      var ph = document.createElement("option");
      ph.value = "";
      ph.textContent = "Elige un alimento…";
      select.appendChild(ph);
      catalogList.forEach(function (f) {
        var o = document.createElement("option");
        o.value = f.id;
        o.textContent = titleCase(f.name);
        select.appendChild(o);
      });
      select.value = card.food ? card.food.id : "";
      foodLabel.appendChild(select);

      // Cantidad consumida
      var qtyLabel = document.createElement("label");
      qtyLabel.textContent = "Cantidad consumida";
      var qtyWrap = document.createElement("div");
      qtyWrap.className = "s-intake__qty";
      var qty = document.createElement("input");
      qty.type = "number";
      qty.className = "s-alimento__input s-intake__qty-input";
      qty.min = "0.1";
      qty.max = "100000";
      qty.step = "any";
      qty.inputMode = "decimal";
      qty.value = card.quantity > 0 ? card.quantity : "";
      var unit = document.createElement("span");
      unit.className = "s-intake__qty-unit";
      qtyWrap.appendChild(qty);
      qtyWrap.appendChild(unit);
      qtyLabel.appendChild(qtyWrap);

      fields.appendChild(foodLabel);
      fields.appendChild(qtyLabel);

      var nutrition = document.createElement("p");
      nutrition.className = "s-intake__nutrition";

      var state = document.createElement("p");
      state.className = "s-intake__state";
      state.setAttribute("role", "status");

      li.appendChild(head);
      li.appendChild(fields);
      li.appendChild(nutrition);
      li.appendChild(state);

      card.els = {
        li: li, select: select, qty: qty, unit: unit,
        nutrition: nutrition, state: state, remove: remove
      };

      select.addEventListener("change", function () {
        card.food = catalogById[select.value] || null;
        if (card.food && !(card.quantity > 0)) {
          card.quantity = defaultQuantity(card.food);
          qty.value = card.quantity;
        }
        if (card.status === "error") setCardState(card, "pending", "");
        updateNutrition(card);
      });

      qty.addEventListener("input", function () {
        var v = parseFloat(qty.value);
        card.quantity = isNaN(v) ? 0 : v;
        if (card.status === "error") setCardState(card, "pending", "");
        updateNutrition(card);
      });

      updateNutrition(card);
      return li;
    }

    function addCard(opts) {
      var card = {
        uid: ++uidSeq,
        detected: opts.detected || "",
        confidence: opts.confidence || 0,
        source: opts.source,
        food: opts.food || null,
        quantity: opts.quantity > 0 ? opts.quantity : defaultQuantity(opts.food),
        status: "pending",
        els: null
      };
      cards.push(card);
      cardsEl.appendChild(buildCard(card));
      refreshButtons();
      return card;
    }

    function removeCardsBySource(source) {
      cards = cards.filter(function (c) {
        if (c.source === source) {
          c.els.li.remove();
          return false;
        }
        return true;
      });
      refreshButtons();
    }

    function populateAddSelect() {
      if (!addSelect) return;
      while (addSelect.options.length > 1) addSelect.remove(1);
      catalogList.forEach(function (f) {
        var o = document.createElement("option");
        o.value = f.id;
        o.textContent = titleCase(f.name);
        addSelect.appendChild(o);
      });
    }

    async function ensureCatalog() {
      try {
        catalogList = await loadCatalog();
        catalogById = {};
        catalogList.forEach(function (f) { catalogById[f.id] = f; });
        populateAddSelect();
        return true;
      } catch (err) {
        setSummary(
          "No se pudo cargar el catálogo de alimentos: " + errorMessage(err) +
          " Sin catálogo no es posible registrar el consumo.",
          true
        );
        return false;
      }
    }

    // --- Resultados de la IA (kora-vision.js) ---------------------------

    document.addEventListener("kora:vision:reset", function () {
      removeCardsBySource("ai");
      hideResultsIfEmpty();
    });

    document.addEventListener("kora:vision:empty", async function () {
      await ensureCatalog();
      showResults();
      setSummary("No se detectaron alimentos. Puedes agregarlos manualmente desde el catálogo.", false);
    });

    document.addEventListener("kora:vision:detections", async function (ev) {
      var detections = (ev.detail && ev.detail.detections) || [];
      await ensureCatalog();
      removeCardsBySource("ai");

      // Une detecciones repetidas conservando la de mayor confianza.
      var seen = {};
      var unique = [];
      detections.forEach(function (d) {
        var key = normText(d.food);
        if (!key) return;
        if (seen[key]) {
          if (d.confidence > seen[key].confidence) seen[key].confidence = d.confidence;
          return;
        }
        seen[key] = { food: d.food, confidence: d.confidence };
        unique.push(seen[key]);
      });

      var unmatched = 0;
      unique.forEach(function (d) {
        var food = matchCatalogFood(catalogList, d.food);
        if (!food) unmatched += 1;
        addCard({ source: "ai", detected: d.food, confidence: d.confidence, food: food });
      });

      showResults();
      setSummary(
        unmatched
          ? unmatched + (unmatched === 1 ? " alimento no está" : " alimentos no están") +
            " en el catálogo con ese nombre. Elige el equivalente en su tarjeta."
          : "",
        unmatched > 0
      );
      if (form.scrollIntoView) {
        var reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
        form.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
      }
    });

    // --- Agregar un alimento que la IA no vio ---------------------------

    if (btnAdd) {
      btnAdd.addEventListener("click", function () {
        var food = catalogById[addSelect.value];
        if (!food) {
          setSummary("Elige un alimento del catálogo para agregarlo.", true);
          return;
        }
        addCard({ source: "catalog", detected: food.name, food: food });
        addSelect.value = "";
        setSummary("");
      });
    }

    // --- Descartar análisis ---------------------------------------------

    if (btnDiscard) {
      btnDiscard.addEventListener("click", async function () {
        if (submitting) return;
        try {
          if (window.KoraVision && KoraVision.getCurrentRequestId()) {
            await KoraVision.reject(); // emite kora:vision:reset y limpia las tarjetas de IA
          } else {
            removeCardsBySource("ai");
          }
          removeCardsBySource("catalog");
          hideResultsIfEmpty();
        } catch (err) {
          setSummary("No se pudo descartar el análisis: " + errorMessage(err), true);
        }
      });
    }

    // --- Registrar: un POST independiente por alimento ------------------

    function goToHistory() {
      window.location.href = "food_intake_history.html";
    }

    form.addEventListener("submit", async function (e) {
      e.preventDefault();
      if (submitting) return;

      var userId = getUserId();
      if (!userId) {
        setSummary("Sesión no válida. Inicia sesión de nuevo.", true);
        return;
      }
      if (!cards.length) {
        setSummary("Agrega al menos un alimento.", true);
        return;
      }

      var pending = cards.filter(function (c) { return c.status !== "done"; });
      if (!pending.length) {
        goToHistory();
        return;
      }

      // 1) Validar todo antes de enviar nada.
      var firstInvalid = null;
      pending.forEach(function (c) {
        if (c.status === "error") setCardState(c, "pending", "");
        if (!c.food) {
          setCardState(c, "error", "Elige el alimento del catálogo.");
          firstInvalid = firstInvalid || c.els.select;
        } else if (!(c.quantity > 0) || c.quantity > 100000) {
          setCardState(c, "error", "Indica una cantidad válida mayor a 0.");
          firstInvalid = firstInvalid || c.els.qty;
        }
      });
      if (firstInvalid) {
        setSummary("Revisa los alimentos marcados antes de registrar.", true);
        firstInvalid.focus();
        return;
      }

      var dateStr = fechaInput && fechaInput.value;
      var timeStr = horaInput && horaInput.value;
      if (!dateStr || !timeStr) {
        setSummary("Indica la fecha y la hora de consumo.", true);
        return;
      }
      var consumedAt = new Date(dateStr + "T" + timeStr + ":00");
      if (isNaN(consumedAt.getTime())) {
        setSummary("La fecha u hora de consumo no es válida.", true);
        return;
      }
      if (consumedAt.getTime() > Date.now()) {
        setSummary("La fecha y hora de consumo no pueden estar en el futuro.", true);
        return;
      }

      submitting = true;
      refreshButtons();
      setSummary("");

      // 2) Confirmar ante el backend los alimentos de la IA (HU-045).
      var recognitionId = null;
      var aiPending = pending.filter(function (c) { return c.source === "ai"; });
      if (aiPending.length && window.KoraVision && KoraVision.getCurrentRequestId()) {
        try {
          await KoraVision.confirm(
            cards
              .filter(function (c) { return c.source === "ai" && c.food; })
              .map(function (c) { return { food: c.food.name, confidence: c.confidence }; })
          );
          recognitionId = KoraVision.getCurrentRequestId();
        } catch (err) {
          submitting = false;
          refreshButtons();
          setSummary("No se pudo confirmar el análisis de IA: " + errorMessage(err), true);
          return;
        }
      }

      // 3) Un registro por alimento, en orden. Si uno falla, los demás siguen.
      var notes = ((notesInput && notesInput.value) || "").trim();
      var ok = 0;
      var failed = 0;

      for (var i = 0; i < pending.length; i++) {
        var card = pending[i];
        setCardState(card, "saving", "Registrando…");

        var payload = {
          user_id: userId,
          consumed_at: consumedAt.toISOString(),
          notes: notes,
          consumption_items: [
            {
              food_id: card.food.id,
              quantity: Math.round(card.quantity * 100) / 100
            }
          ]
        };
        if (card.source === "ai" && recognitionId) {
          payload.recognition_request_id = recognitionId;
        }

        try {
          await KoraApi.createConsumption(payload);
          setCardState(card, "done", "✓ Registrado");
          ok += 1;
        } catch (err) {
          setCardState(card, "error", errorMessage(err, "No se pudo registrar este alimento."));
          failed += 1;
        }
      }

      submitting = false;
      refreshButtons();

      if (failed === 0) {
        var msg = ok === 1
          ? "Consumo registrado. Abriendo tu historial…"
          : ok + " consumos registrados. Abriendo tu historial…";
        setSummary(msg, false);
        if (window.KoraAlerts && window.KoraAlerts.success) window.KoraAlerts.success(msg);
        if (btnRegister) btnRegister.disabled = true;
        setTimeout(goToHistory, 1200);
      } else {
        setSummary(
          (ok ? ok + " registrado" + (ok === 1 ? "" : "s") + ", " : "") +
          failed + " con error. Corrige los marcados y vuelve a pulsar el botón; " +
          "los ya registrados no se repiten.",
          true
        );
        var firstErr = cards.filter(function (c) { return c.status === "error"; })[0];
        if (firstErr) firstErr.els.li.scrollIntoView({ block: "center" });
      }
    });

    // --- Arranque ---------------------------------------------------------

    refreshButtons();

    // Precarga el catálogo y, si se llegó desde el Catálogo con ?food_id=…, agrega ese alimento.
    (async function () {
      var params = new URLSearchParams(window.location.search);
      var paramId = params.get("food_id");
      var paramName = params.get("name");

      var loaded = await ensureCatalog();
      if (!paramId && !paramName) return;

      var food = null;
      if (loaded) {
        food = paramId ? catalogById[paramId] : matchCatalogFood(catalogList, paramName);
      }
      if (!food && paramId) {
        try { food = await KoraApi.getFood(paramId); } catch (err) {}
      }
      if (food) {
        if (!catalogById[food.id]) {
          catalogById[food.id] = food;
          catalogList.push(food);
        }
        addCard({ source: "catalog", detected: food.name, food: food });
        showResults();
      }
    })();
  }

  // ======================================================================
  // Historial de consumo
  //
  // GET /api/business/consumptions/?user_id=…  (paginado, 10 por página por defecto)
  // Cada registro: { id, consumed_at, notes, consumption_items: [
  //   { id, food: "NOMBRE", quantity, serving_unit: "G"|"ML", calories, protein, … } ] }
  // ======================================================================

  async function initFoodIntakeHistoryPage() {
    var tbody = document.getElementById("history-tbody") ||
      document.querySelector("#history-table tbody");
    var cardsEl = document.getElementById("history-cards");
    var emptyEl = document.getElementById("history-empty");
    var emptyMsg = document.getElementById("history-empty-msg");
    if (!window.KoraApi) return;
    if (!tbody && !cardsEl) return;

    var userId = getUserId();
    if (!userId) return;

    var fromEl = document.getElementById("history-date-from");
    var toEl = document.getElementById("history-date-to");
    var foodEl = document.getElementById("history-food-filter");
    var btnFilter = document.getElementById("btn-history-filter");

    var modal = document.getElementById("history-detail-modal");
    var allRows = [];

    // Registros ocultos mediante borrado lógico visual (localStorage)
    var hiddenStorageKey = "kora_hidden_consumptions_" + userId;
    var hiddenConsumptions = {};

    function loadHiddenConsumptions() {
      try {
        hiddenConsumptions = JSON.parse(
          localStorage.getItem(hiddenStorageKey) || "{}"
        );
      } catch (err) {
        hiddenConsumptions = {};
      }
    }

    function saveHiddenConsumptions() {
      try {
        localStorage.setItem(
          hiddenStorageKey,
          JSON.stringify(hiddenConsumptions)
        );
      } catch (err) {
        console.warn("No se pudieron guardar los registros ocultos:", err);
      }
    }

    function hideConsumption(row) {
      var confirmed = window.confirm(
        "¿Estás seguro de que deseas eliminar este registro del historial? "
      );
      if (!confirmed) return;

      hiddenConsumptions[row.hiddenKey] = true;
      saveHiddenConsumptions();
      render();
    }

    var EMPTY_DEFAULT = "No hay registros de consumo en el periodo seleccionado.";

    function formatNum(n) {
      if (n == null || n === "") return "—";
      var x = Number(n);
      return isNaN(x) ? "—" : Math.round(x * 10) / 10;
    }

    function whenText(d) {
      return localDateStr(d) + " " + localTimeStr(d);
    }

    function showEmpty(text, isError) {
      if (emptyMsg) {
        emptyMsg.textContent = text || EMPTY_DEFAULT;
        emptyMsg.style.color = isError ? "#c0392b" : "";
      }
      if (emptyEl) emptyEl.style.display = "block";
    }

    function flatten(records) {
      var rows = [];

      records.forEach(function (rec) {
        var when = new Date(rec.consumed_at);
        var items = rec.consumption_items || rec.items || [];

        items.forEach(function (it, index) {
          var foodName = typeof it.food === "string"
            ? it.food
            : (it.food && it.food.name) || it.food_name || "Alimento";

          // Clave única para poder ocultar cada item individualmente
          var hiddenKey = it.id
            ? "item_" + it.id
            : "consumption_" + rec.id + "_item_" + index;

          rows.push({
            id: it.id || rec.id,
            hiddenKey: hiddenKey,
            when: when,
            notes: rec.notes || "",
            food_name: foodName,
            quantity: it.quantity,
            unit: String(it.serving_unit || "G").toLowerCase(),
            calories: it.calories,
            protein: it.protein,
            carbohydrates: it.carbohydrates,
            fat: it.fat,
            fiber: it.fiber,
            sugar: it.sugar,
            sodium: it.sodium
          });
        });
      });

      return rows;
    }

    async function fetchAll() {
      var params = { user_id: userId, ordering: "-consumed_at", page_size: 100 };
      if (fromEl && fromEl.value) params.start_date = fromEl.value;
      if (toEl && toEl.value) params.end_date = toEl.value;

      var records = [];
      var page = 1;
      while (page <= 30) {
        params.page = page;
        var data = await KoraApi.listConsumptions(params);
        var pg = KoraApi.asPage(data);
        records = records.concat(pg.results);
        if (!pg.next) break;
        page += 1;
      }
      return records;
    }

    function openDetail(row) {
      if (!modal) return;
      var set = function (id, value) {
        var el = document.getElementById(id);
        if (el) el.textContent = value;
      };
      set("history-detail-title", titleCase(row.food_name));
      set(
        "history-detail-datetime",
        whenText(row.when) + (row.notes ? " · " + row.notes : "")
      );
      set("history-detail-quantity", formatNum(row.quantity) + " " + row.unit);
      set("hd-calories", formatNum(row.calories));
      set("hd-protein", formatNum(row.protein));
      set("hd-carbs", formatNum(row.carbohydrates));
      set("hd-fat", formatNum(row.fat));
      set("hd-fiber", formatNum(row.fiber));
      set("hd-sugar", formatNum(row.sugar));
      set("hd-sodium", formatNum(row.sodium));
      modal.classList.add("is-open");
      modal.setAttribute("aria-hidden", "false");
      var closeBtn = modal.querySelector(".kora-modal__close");
      if (closeBtn) closeBtn.focus();
    }

    function closeDetail() {
      if (!modal) return;
      modal.classList.remove("is-open");
      modal.setAttribute("aria-hidden", "true");
    }

    if (modal) {
      modal.querySelectorAll("[data-close-history-modal]").forEach(function (el) {
        el.addEventListener("click", closeDetail);
      });
      document.addEventListener("keydown", function (e) {
        if (e.key === "Escape") closeDetail();
      });
    }

    function render() {
      var needle = foodEl ? normText(foodEl.value) : "";
      var rows = allRows.filter(function (r) {
        return !hiddenConsumptions[r.hiddenKey] &&
          (!needle || normText(r.food_name).indexOf(needle) !== -1);
      });

      if (tbody) tbody.innerHTML = "";
      if (cardsEl) cardsEl.innerHTML = "";

      if (!rows.length) {
        showEmpty(
          allRows.length ? "Ningún registro coincide con ese alimento." : EMPTY_DEFAULT,
          false
        );
        return;
      }
      if (emptyEl) emptyEl.style.display = "none";

      rows.forEach(function (item) {
        var name = titleCase(item.food_name);
        var qty = formatNum(item.quantity) + " " + item.unit;

        // ---------- Versión tabla ----------
        if (tbody) {
          var tr = document.createElement("tr");
          [
            whenText(item.when),
            name,
            qty,
            formatNum(item.calories),
            formatNum(item.protein),
            formatNum(item.carbohydrates),
            formatNum(item.fat)
          ].forEach(function (text) {
            var td = document.createElement("td");
            td.textContent = text;
            tr.appendChild(td);
          });

          var tdBtn = document.createElement("td");

          var btn = document.createElement("button");
          btn.type = "button";
          btn.className = "s-history__link-detail s-history__delete";
          btn.textContent = "Eliminar";
          btn.addEventListener("click", function () {
            hideConsumption(item);
          });

          tdBtn.appendChild(btn);
          tr.appendChild(tdBtn);
          tbody.appendChild(tr);
        }

        // ---------- Versión tarjetas (móvil) ----------
        if (cardsEl) {
          var card = document.createElement("article");
          card.className = "s-history__card";

          var header = document.createElement("div");
          header.className = "s-history__card-header";
          var strong = document.createElement("strong");
          strong.textContent = name;
          var when = document.createElement("span");
          when.textContent = whenText(item.when);
          header.appendChild(strong);
          header.appendChild(when);

          var body = document.createElement("div");
          body.className = "s-history__card-body";
          [
            qty,
            formatNum(item.calories) + " kcal",
            "P " + formatNum(item.protein) + " · C " + formatNum(item.carbohydrates) +
              " · G " + formatNum(item.fat)
          ].forEach(function (text) {
            var s = document.createElement("span");
            s.textContent = text;
            body.appendChild(s);
          });
          var deleteBtn = document.createElement("button");
          deleteBtn.type = "button";
          deleteBtn.className = "s-history__delete";
          deleteBtn.textContent = "Eliminar";
          deleteBtn.addEventListener("click", function () {
            hideConsumption(item);
          });

          card.appendChild(header);
          card.appendChild(body);
          card.appendChild(deleteBtn);
          cardsEl.appendChild(card);
        }
      });
    }

    async function load() {
      if (fromEl && toEl && fromEl.value && toEl.value && fromEl.value > toEl.value) {
        if (tbody) tbody.innerHTML = "";
        if (cardsEl) cardsEl.innerHTML = "";
        showEmpty("La fecha «Desde» no puede ser posterior a «Hasta».", true);
        return;
      }
      if (btnFilter) btnFilter.disabled = true;
      try {
        allRows = flatten(await fetchAll());
        render();
      } catch (err) {
        allRows = [];
        if (tbody) tbody.innerHTML = "";
        if (cardsEl) cardsEl.innerHTML = "";
        showEmpty(errorMessage(err, "No se pudo cargar el historial."), true);
      } finally {
        if (btnFilter) btnFilter.disabled = false;
      }
    }

    if (btnFilter) btnFilter.addEventListener("click", load);
    if (foodEl) foodEl.addEventListener("input", render);

    loadHiddenConsumptions();
    await load();
  }

  async function initNutritionalSummaryPage() {
    if (!window.KoraApi) return;
    if (!document.getElementById("sum-calories") &&
        !document.getElementById("chart-calories")) {
      return;
    }

    var end = new Date();
    var start = new Date();
    start.setDate(end.getDate() - 6);

    function iso(d) {
      return localDateStr(d);
    }

    function formatNum(n) {
      if (n == null || n === "") return "—";
      var x = Number(n);
      return isNaN(x) ? "—" : (Math.round(x * 10) / 10);
    }

    try {
      var progress = await KoraApi.getNutritionalProgress({
        start_date: iso(start),
        end_date: iso(end)
      });

      
      var totals = progress.totals || progress.consumed || progress.summary || progress;
      var goals = progress.goals || progress.target || {};

      var calEl = document.getElementById("sum-calories");
      var protEl = document.getElementById("sum-protein");
      var carbEl = document.getElementById("sum-carbs");
      var fatEl = document.getElementById("sum-fat");
      var goalEl = document.getElementById("sum-calories-goal");
      var barEl = document.getElementById("sum-calories-bar");
      var pctEl = document.getElementById("sum-calories-pct");

      var calories = Number(totals.calories || totals.energy || 0);
      var goalCal = Number(
        (goals.calories != null ? goals.calories : totals.goal_calories) || 2000
      );

      if (calEl) calEl.textContent = formatNum(calories);
      if (protEl) protEl.textContent = formatNum(totals.protein);
      if (carbEl) carbEl.textContent = formatNum(totals.carbohydrates || totals.carbs);
      if (fatEl) fatEl.textContent = formatNum(totals.fat);
      if (goalEl) goalEl.textContent = formatNum(goalCal);

      var pct = goalCal > 0 ? Math.min(100, Math.round((calories / goalCal) * 100)) : 0;
      if (barEl) barEl.style.width = pct + "%";
      if (pctEl) pctEl.textContent = pct + "%";
    } catch (err) {
      
      console.warn("Nutritional progress:", err.message || err);
    }
  }

  
  async function initAccountSettingsPage() {
    var nameEl = document.getElementById("account-name");
    var emailEl = document.getElementById("account-email");
    if (!nameEl && !emailEl) return;
    if (!window.KoraApi) return;

    var user = KoraApi.getUser() || {};
    var displayName = [user.first_name, user.last_name].filter(Boolean).join(" ").trim();
    var displayEmail = user.email || "";

    if (nameEl && displayName) nameEl.textContent = displayName;
    if (emailEl && displayEmail) emailEl.textContent = displayEmail;

    try {
      var detailResp = await KoraApi.getUserDetail(user.user_id || user.id);
      var detail = (detailResp && detailResp.data) || detailResp || {};
      if (detail.email) {
        displayEmail = detail.email;
        if (emailEl) emailEl.textContent = displayEmail;
      }
      var fullName = [detail.first_name, detail.last_name]
        .filter(Boolean)
        .join(" ")
        .trim();
      if (fullName) {
        displayName = fullName;
        if (nameEl) nameEl.textContent = displayName;
      }
      if (displayEmail || fullName) {
        KoraApi.setSession(
          Object.assign({}, user, {
            email: displayEmail || user.email,
            first_name: detail.first_name || user.first_name,
            last_name: detail.last_name || user.last_name
          }),
          null,
          null
        );
      }
    } catch (err) {
      console.warn("No se pudieron cargar los datos de cuenta:", err.message || err);
      if (nameEl && !String(nameEl.textContent || "").trim()) nameEl.textContent = "—";
      if (emailEl && !String(emailEl.textContent || "").trim()) emailEl.textContent = "—";
    }
  }

  

  // ---------- Requirements & Goals ----------
  async function getRequirements(params) {
    if (!window.KoraApi || !KoraApi.getNutritionalRequirements) {
      return Promise.reject(new Error("API de requerimientos no disponible"));
    }
    return KoraApi.getNutritionalRequirements(params || {});
  }

  async function loadAvailableGoals(params) {
    if (!window.KoraApi || !KoraApi.listNutritionalGoals) {
      return [];
    }
    try {
      var data = await KoraApi.listNutritionalGoals(params || {});
      return KoraApi.asList(data);
    } catch (e) {
      console.warn("Catálogo de objetivos no disponible aún:", e.message);
      return [];
    }
  }

  async function requestGoalProposal(payload) {
    if (!window.KoraApi || !KoraApi.proposeNutritionalGoal) {
      return Promise.reject(new Error("Propuesta de objetivo no disponible"));
    }
    return KoraApi.proposeNutritionalGoal(payload || {});
  }

  async function saveNutritionalGoal(payload) {
    if (!window.KoraApi || !KoraApi.createNutritionalGoal) {
      return Promise.reject(new Error("Creación de objetivo no disponible"));
    }
    return KoraApi.createNutritionalGoal(payload || {});
  }

  async function loadCurrentGoal(userId) {
    var goals = await loadAvailableGoals(userId ? { user_id: userId, active: true } : { active: true });
    return goals[0] || null;
  }

  // ---------- Dashboard & Summary helpers ----------
  async function loadDashboard() {
    var userId = getUserId();
    var progress = null;
    var consumptions = [];
    try {
      var endD = new Date();
      var startD = new Date();
      startD.setDate(endD.getDate() - 6);
      progress = await KoraApi.getNutritionalProgress({
        start_date: localDateStr(startD),
        end_date: localDateStr(endD)
      });
    } catch (e) { console.warn(e); }
    try {
      var cData = await KoraApi.listConsumptions(userId ? { user_id: userId, page_size: 10 } : { page_size: 10 });
      consumptions = KoraApi.asList(cData);
    } catch (e) { console.warn(e); }
    return { progress: progress, recentConsumptions: consumptions };
  }

  async function applyHistoryFilters(params) {
    return KoraApi.listConsumptions(params || {});
  }

  async function openConsumptionDetail(consumptionId) {
    // Best effort: list and find, or use a dedicated GET if available later
    var data = await KoraApi.listConsumptions({ id: consumptionId });
    var list = KoraApi.asList(data);
    return list.find(function (c) { return String(c.id) === String(consumptionId); }) || list[0] || null;
  }

  async function updateConsumption(consumptionId, payload) {
    if (!KoraApi.updateConsumption) {
      return Promise.reject(new Error("Actualización de consumo no disponible"));
    }
    return KoraApi.updateConsumption(consumptionId, payload);
  }

  async function loadSummaryByDateRange(from, to) {
    var params = {};
    if (from) params.start_date = from;
    if (to) params.end_date = to;
    return KoraApi.getNutritionalProgress(params);
  }

  function renderNutrientProgress(container, progressData) {
    if (!container) return;
    // Simple text rendering; real charts can be added later
    container.innerHTML = "";
    if (!progressData) {
      container.textContent = "Sin datos de progreso.";
      return;
    }
    var pre = document.createElement("pre");
    pre.textContent = JSON.stringify(progressData, null, 2);
    container.appendChild(pre);
  }

  // Expose for pages
  window.KoraNutrition = window.KoraNutrition || {};
  Object.assign(window.KoraNutrition, {
    getRequirements: getRequirements,
    loadAvailableGoals: loadAvailableGoals,
    requestGoalProposal: requestGoalProposal,
    saveNutritionalGoal: saveNutritionalGoal,
    loadCurrentGoal: loadCurrentGoal,
    loadDashboard: loadDashboard,
    applyHistoryFilters: applyHistoryFilters,
    openConsumptionDetail: openConsumptionDetail,
    updateConsumption: updateConsumption,
    loadSummaryByDateRange: loadSummaryByDateRange,
    renderNutrientProgress: renderNutrientProgress
  });

  document.addEventListener("DOMContentLoaded", function () {
    initNutritionalProfilePage();
    initFoodIntakePage();
    initFoodIntakeHistoryPage();
    initNutritionalSummaryPage();
    initAccountSettingsPage();
  });
})();