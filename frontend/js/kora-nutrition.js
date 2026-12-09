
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
    // Account settings page has its own enhanced handler for the same form
    if (document.getElementById("section-restrictions")) return;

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
        (status === "done" ? " is-ok" : status === "error" ? " is-error" : ""); 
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
        window.KoraNutritionCatalog = window.KoraNutritionCatalog || {};
        window.KoraNutritionCatalogByName = window.KoraNutritionCatalogByName || {};
        catalogList.forEach(function (f) {
          catalogById[f.id] = f;
          window.KoraNutritionCatalog[f.id] = f;
          if (f.name) {
            window.KoraNutritionCatalogByName[normText(f.name)] = f;
          }
        });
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


    refreshButtons();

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

  
function ageFromDateOfBirth(dob) {
    if (!dob) return null;
    var d;
    try {
      // YYYY-MM-DD or ISO
      var s = String(dob).slice(0, 10);
      var parts = s.split("-");
      if (parts.length !== 3) return null;
      d = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]));
    } catch (e) {
      return null;
    }
    if (isNaN(d.getTime())) return null;
    var today = new Date();
    var age = today.getFullYear() - d.getFullYear();
    var m = today.getMonth() - d.getMonth();
    if (m < 0 || (m === 0 && today.getDate() < d.getDate())) age -= 1;
    return age >= 0 && age < 150 ? age : null;
  }

  function formatDobDisplay(dob) {
    if (!dob) return "—";
    try {
      var s = String(dob).slice(0, 10);
      var parts = s.split("-");
      if (parts.length !== 3) return s;
      var d = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]));
      return d.toLocaleDateString("es-MX", {
        day: "numeric",
        month: "long",
        year: "numeric"
      });
    } catch (e) {
      return String(dob).slice(0, 10);
    }
  }

  /**
   * Backend GET /nutritional-profiles/ returns ONE profile object for the
   * authenticated user (not a list). 404 if none exists.
   */
  async function fetchOwnNutritionalProfile() {
    if (!window.KoraApi || !KoraApi.listNutritionalProfiles) return null;
    try {
      var data = await KoraApi.listNutritionalProfiles();
      if (!data) return null;
      // Envelope { success, data: {…} }
      if (data.data && !Array.isArray(data.data) && data.data.id) return data.data;
      // Direct profile object
      if (data.id && (data.sex != null || data.weight != null || data.height != null)) {
        return data;
      }
      // Legacy list shapes
      var list = KoraApi.asList(data);
      return list.length ? list[0] : null;
    } catch (err) {
      if (err && err.status === 404) return null;
      throw err;
    }
  }

  async function initAccountSettingsPage() {
    var nameEl = document.getElementById("account-name");
    var emailEl = document.getElementById("account-email");
    var dobEl = document.getElementById("account-dob");
    var ageEl = document.getElementById("profile-age");
    var formProfile = document.getElementById("form-perfil-nutricional");
    if (!nameEl && !emailEl && !formProfile && !document.getElementById("section-restrictions")) {
      return;
    }
    if (!window.KoraApi) return;

    // Require auth first when possible
    if (window.KoraSession && typeof KoraSession.requireAuth === "function") {
      try {
        var ok = await KoraSession.requireAuth();
        if (!ok) return;
      } catch (e) {
        console.warn("Auth ajustes:", e);
      }
    }

    var user = KoraApi.getUser() || {};
    var userId = user.user_id || user.id || null;
    var displayName = [user.first_name, user.last_name].filter(Boolean).join(" ").trim();
    var displayEmail = user.email || "";
    var dateOfBirth = user.date_of_birth || null;

    if (nameEl && displayName) nameEl.textContent = displayName;
    if (emailEl && displayEmail) emailEl.textContent = displayEmail;

    try {
      var detailResp = await KoraApi.getUserDetail(userId);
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
      if (detail.date_of_birth) {
        dateOfBirth = detail.date_of_birth;
      }
      if (dobEl) dobEl.textContent = formatDobDisplay(dateOfBirth);
      if (ageEl) {
        var age = ageFromDateOfBirth(dateOfBirth);
        ageEl.value = age != null ? age : "";
        ageEl.readOnly = true;
        ageEl.title = dateOfBirth
          ? "Calculada desde tu fecha de nacimiento"
          : "No hay fecha de nacimiento en la cuenta";
      }
      KoraApi.setSession(
        Object.assign({}, user, {
          email: displayEmail || user.email,
          first_name: detail.first_name || user.first_name,
          last_name: detail.last_name || user.last_name,
          date_of_birth: dateOfBirth || user.date_of_birth
        }),
        null,
        null
      );
    } catch (err) {
      console.warn("No se pudieron cargar los datos de cuenta:", err.message || err);
      if (nameEl && !String(nameEl.textContent || "").trim()) nameEl.textContent = "—";
      if (emailEl && !String(emailEl.textContent || "").trim()) emailEl.textContent = "—";
      if (dobEl) dobEl.textContent = formatDobDisplay(dateOfBirth);
      if (ageEl && dateOfBirth) {
        var ageCached = ageFromDateOfBirth(dateOfBirth);
        if (ageCached != null) ageEl.value = ageCached;
        ageEl.readOnly = true;
      }
    }

    var profileId = null;
    var state = {
      medical_conditions: [],
      dietary_preferences: [],
      restrictions: []
    };

    function showSettingsMsg(el, text, isError) {
      if (!el) return;
      el.textContent = text || "";
      el.classList.toggle("is-error", !!isError);
      el.classList.toggle("is-ok", !isError && !!text);
      el.style.color = isError ? "#c0392b" : "#2e7d32";
    }

    function typeLabel(t) {
      if (t === "ALLERGY") return "Alergia";
      if (t === "UNAVAILABLE") return "No disponible";
      if (t === "DISLIKE") return "Disgusto";
      return t || "";
    }

    function renderChips(listId, items, kind) {
      var list = document.getElementById(listId);
      if (!list) return;
      list.innerHTML = "";
      (items || []).forEach(function (item, idx) {
        var chip = document.createElement("span");
        chip.className = "chip";
        var label = item.name || "";
        if (kind === "restriction" && item.type) {
          label = typeLabel(item.type) + ": " + label;
        }
        chip.textContent = label;
        var btn = document.createElement("button");
        btn.type = "button";
        btn.className = "chip__remove";
        btn.setAttribute("aria-label", "Quitar");
        btn.textContent = "×";
        btn.addEventListener("click", function () {
          items.splice(idx, 1);
          renderChips(listId, items, kind);
        });
        chip.appendChild(btn);
        list.appendChild(chip);
      });
    }

    try {
      var p = await fetchOwnNutritionalProfile();
      if (p) {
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
          sessionStorage.setItem(
            "kora_nutritional_profile",
            JSON.stringify({
              id: profileId,
              user_id: userId,
              sex: p.sex,
              weight: p.weight,
              height: p.height,
              activity_level: p.activity_level,
              age: ageFromDateOfBirth(dateOfBirth)
            })
          );
        } catch (e) {}

        state.medical_conditions = (p.medical_conditions || []).map(function (m) {
          return {
            id: m.id,
            name: m.name,
            description: m.description || "Sin descripción"
          };
        });
        state.dietary_preferences = (p.dietary_preferences || []).map(function (d) {
          return {
            id: d.id,
            name: d.name,
            description: d.description || "Sin descripción"
          };
        });
        state.restrictions = (p.restrictions || []).map(function (r) {
          return {
            id: r.id,
            name: r.name,
            description: r.description || "Sin descripción",
            type: r.type || (r.restriction && r.restriction.type) || "ALLERGY"
          };
        });
        renderChips("medical-list", state.medical_conditions, "medical");
        renderChips("preferences-list", state.dietary_preferences, "preference");
        renderChips("restrictions-list", state.restrictions, "restriction");
      }
    } catch (err) {
      console.warn("Perfil nutricional:", err.message || err);
    }

    // Basic profile form submit
    if (formProfile) {
      formProfile.addEventListener("submit", async function (e) {
        e.preventDefault();
        var msgEl = document.getElementById("profile-message");
        var heightCm = parseFloat(document.getElementById("profile-height").value);
        var payload = {
          sex: document.getElementById("profile-sex").value,
          weight: document.getElementById("profile-weight").value,
          height: String(metersFromCm(heightCm)),
          activity_level: document.getElementById("profile-activity").value
        };
        // Age is derived from Identity date_of_birth — not stored on profile

        try {
          var saved;
          if (profileId) {
            saved = await KoraApi.updateNutritionalProfile(profileId, payload);
          } else {
            // Backend assigns user_id from the JWT — do NOT send user_id
            saved = await KoraApi.createNutritionalProfile(payload);
            var savedObj = (saved && saved.data) || saved || {};
            profileId = savedObj.id || null;
          }
          var src = (saved && saved.data) || saved || {};
          if (src.id) profileId = src.id;

          try {
            sessionStorage.setItem(
              "kora_nutritional_profile",
              JSON.stringify({
                id: profileId,
                user_id: userId,
                sex: payload.sex,
                weight: payload.weight,
                height: payload.height,
                activity_level: payload.activity_level,
                age: ageFromDateOfBirth(dateOfBirth),
                height_cm: heightCm
              })
            );
          } catch (err) {}

          showSettingsMsg(msgEl, "Perfil guardado correctamente.", false);
        } catch (err) {
          showSettingsMsg(msgEl, err.message || "No se pudo guardar el perfil.", true);
        }
      });
    }

    // Add restriction
    var formRest = document.getElementById("form-add-restriction");
    if (formRest) {
      formRest.addEventListener("submit", function (e) {
        e.preventDefault();
        var type = document.getElementById("restriction-type").value;
        var name = (document.getElementById("restriction-name").value || "").trim();
        var desc =
          (document.getElementById("restriction-desc").value || "").trim() ||
          "Sin descripción";
        if (!name) return;
        state.restrictions.push({ name: name, description: desc, type: type });
        renderChips("restrictions-list", state.restrictions, "restriction");
        formRest.reset();
        document.getElementById("restriction-type").value = "ALLERGY";
        document.getElementById("restriction-desc").value = "Sin descripción";
      });
    }

    // Add medical
    var formMed = document.getElementById("form-add-medical");
    if (formMed) {
      formMed.addEventListener("submit", function (e) {
        e.preventDefault();
        var name = (document.getElementById("medical-name").value || "").trim();
        var desc =
          (document.getElementById("medical-desc").value || "").trim() ||
          "Sin descripción";
        if (!name) return;
        state.medical_conditions.push({ name: name, description: desc });
        renderChips("medical-list", state.medical_conditions, "medical");
        formMed.reset();
        document.getElementById("medical-desc").value = "Sin descripción";
      });
    }

    // Add preference
    var formPref = document.getElementById("form-add-preference");
    if (formPref) {
      formPref.addEventListener("submit", function (e) {
        e.preventDefault();
        var name = (document.getElementById("preference-name").value || "").trim();
        var desc =
          (document.getElementById("preference-desc").value || "").trim() ||
          "Sin descripción";
        if (!name) return;
        state.dietary_preferences.push({ name: name, description: desc });
        renderChips("preferences-list", state.dietary_preferences, "preference");
        formPref.reset();
        document.getElementById("preference-desc").value = "Sin descripción";
      });
    }

    // Persist complementary arrays via profile update
    var btnComp = document.getElementById("btn-save-complementary");
    if (btnComp) {
      btnComp.addEventListener("click", async function () {
        var msgEl = document.getElementById("complementary-message");
        if (!profileId) {
          showSettingsMsg(
            msgEl,
            "Primero guarda tu perfil nutricional básico (sexo, peso, altura y actividad).",
            true
          );
          return;
        }
        var payload = {
          medical_conditions: state.medical_conditions.map(function (m) {
            var o = { name: m.name, description: m.description || "Sin descripción" };
            if (m.id) o.id = m.id;
            return o;
          }),
          dietary_preferences: state.dietary_preferences.map(function (d) {
            var o = { name: d.name, description: d.description || "Sin descripción" };
            if (d.id) o.id = d.id;
            return o;
          }),
          restrictions: state.restrictions.map(function (r) {
            var o = {
              name: r.name,
              description: r.description || "Sin descripción",
              type: r.type || "ALLERGY"
            };
            if (r.id) o.id = r.id;
            return o;
          })
        };
        btnComp.disabled = true;
        try {
          var saved = await KoraApi.updateNutritionalProfile(profileId, payload);
          var src = (saved && saved.data) || saved || {};
          if (src.medical_conditions) {
            state.medical_conditions = src.medical_conditions.map(function (m) {
              return {
                id: m.id,
                name: m.name,
                description: m.description || "Sin descripción"
              };
            });
          }
          if (src.dietary_preferences) {
            state.dietary_preferences = src.dietary_preferences.map(function (d) {
              return {
                id: d.id,
                name: d.name,
                description: d.description || "Sin descripción"
              };
            });
          }
          if (src.restrictions) {
            state.restrictions = src.restrictions.map(function (r) {
              return {
                id: r.id,
                name: r.name,
                description: r.description || "Sin descripción",
                type: r.type || (r.restriction && r.restriction.type) || "ALLERGY"
              };
            });
          }
          renderChips("medical-list", state.medical_conditions, "medical");
          renderChips("preferences-list", state.dietary_preferences, "preference");
          renderChips("restrictions-list", state.restrictions, "restriction");
          showSettingsMsg(msgEl, "Alergias, condiciones y preferencias guardadas.", false);
        } catch (err) {
          showSettingsMsg(msgEl, err.message || "No se pudo guardar.", true);
        } finally {
          btnComp.disabled = false;
        }
      });
    }
  }

  function formatNum(n) {
    var x = Number(n);
    if (isNaN(x)) return "—";
    return Math.round(x * 10) / 10;
  }

  function isoDate(d) {
    var y = d.getFullYear();
    var m = String(d.getMonth() + 1).padStart(2, "0");
    var day = String(d.getDate()).padStart(2, "0");
    return y + "-" + m + "-" + day;
  }

  function startOfDay(d) {
    return new Date(d.getFullYear(), d.getMonth(), d.getDate());
  }

  function daysAgo(n) {
    var d = new Date();
    d.setDate(d.getDate() - n);
    return startOfDay(d);
  }

  function greetingDateLabel() {
    try {
      return new Date().toLocaleDateString("es-MX", {
        weekday: "long",
        day: "numeric",
        month: "long"
      });
    } catch (e) {
      return isoDate(new Date());
    }
  }

  function setText(id, value) {
    var el = document.getElementById(id);
    if (el) el.textContent = value;
  }

  function extractItemsFromConsumptions(records) {
    var out = [];
    var byId = window.KoraNutritionCatalog || {};
    var byName = window.KoraNutritionCatalogByName || {};

    function normName(s) {
      return String(s || "")
        .normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "")
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, " ")
        .trim();
    }

    function categoryFromCatalogFood(food) {
      if (!food) return null;
      if (typeof food.category === "string" && food.category) return food.category;
      if (food.category && food.category.name) return food.category.name;
      if (food.category_name) return food.category_name;
      return null;
    }

    function resolveCategory(it, foodName) {
      if (it.category_name) return it.category_name;
      if (typeof it.category === "string" && it.category) return it.category;
      if (it.category && it.category.name) return it.category.name;

      if (it.food && typeof it.food === "object") {
        var c = categoryFromCatalogFood(it.food);
        if (c) return c;
        if (it.food.id && byId[it.food.id]) {
          c = categoryFromCatalogFood(byId[it.food.id]);
          if (c) return c;
        }
      }
      if (it.food_id && byId[it.food_id]) {
        var c2 = categoryFromCatalogFood(byId[it.food_id]);
        if (c2) return c2;
      }
      var key = normName(foodName);
      if (key && byName[key]) {
        var c3 = categoryFromCatalogFood(byName[key]);
        if (c3) return c3;
      }
      return "Sin categoría";
    }

    (records || []).forEach(function (rec) {
      var when = rec.consumed_at || rec.created_at;
      var items = rec.consumption_items || rec.items || [];
      if (!items.length) {
        out.push({
          name: rec.notes || "Consumo",
          calories: rec.calories || 0,
          category:
            (rec.category && (rec.category.name || rec.category)) ||
            rec.category_name ||
            "Sin categoría",
          when: when,
          recordId: rec.id
        });
        return;
      }
      items.forEach(function (it) {
        var foodName =
          typeof it.food === "string"
            ? it.food
            : (it.food && it.food.name) || it.food_name || it.name || "Alimento";

        var cals = it.calories;
        if (cals == null && Array.isArray(it.nutrients)) {
          var calN = it.nutrients.find(function (n) {
            return (n.nutrient_type || n.type) === "CALORIES";
          });
          cals = calN ? calN.value || calN.amount : 0;
        }

        out.push({
          name: foodName,
          calories: Number(cals) || 0,
          category: resolveCategory(it, foodName),
          when: when,
          recordId: rec.id,
          quantity: it.quantity,
          unit:
            it.serving_unit ||
            (it.food && typeof it.food === "object" ? it.food.serving_unit : null) ||
            ""
        });
      });
    });
    return out;
  }

  function computeStreak(dateSet) {
    var streak = 0;
    var cursor = startOfDay(new Date());
    while (dateSet.has(isoDate(cursor))) {
      streak += 1;
      cursor.setDate(cursor.getDate() - 1);
    }
    return streak;
  }

  function setRingProgress(pct) {
    var ring = document.getElementById("cal-ring");
    if (!ring) return;
    var C = 2 * Math.PI * 52; // ~326.73
    var p = Math.max(0, Math.min(100, pct || 0));
    ring.style.strokeDasharray = String(C);
    ring.style.strokeDashoffset = String(C * (1 - p / 100));
  }

  var _catChart = null;
  var _actChart = null;

  function destroyChart(ch) {
    if (ch && typeof ch.destroy === "function") {
      try { ch.destroy(); } catch (e) {}
    }
  }

  function renderCategoryChart(counts) {
    var canvas = document.getElementById("chart-categories");
    var empty = document.getElementById("chart-categories-empty");
    if (!canvas || typeof Chart === "undefined") {
      if (empty) empty.hidden = false;
      return;
    }
    var labels = Object.keys(counts);
    var values = labels.map(function (k) { return counts[k]; });
    if (!labels.length) {
      if (empty) empty.hidden = false;
      destroyChart(_catChart);
      _catChart = null;
      return;
    }
    if (empty) empty.hidden = true;
    destroyChart(_catChart);
    var colors = [
      "#c93f1d", "#1b381d", "#595968", "#aa112e", "#365902",
      "#D97904", "#544d48", "#92877d", "#2a2724", "#7d746b"
    ];
    _catChart = new Chart(canvas, {
      type: "doughnut",
      data: {
        labels: labels,
        datasets: [{
          data: values,
          backgroundColor: labels.map(function (_, i) { return colors[i % colors.length]; }),
          borderWidth: 0
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: {
            position: "bottom",
            labels: { boxWidth: 12, padding: 12, font: { size: 11 } }
          }
        },
        cutout: "58%"
      }
    });
  }

  function renderActivityChart(dayMap, days) {
    var canvas = document.getElementById("chart-activity");
    var empty = document.getElementById("chart-activity-empty");
    if (!canvas || typeof Chart === "undefined") {
      if (empty) empty.hidden = false;
      return;
    }
    var labels = [];
    var values = [];
    for (var i = days - 1; i >= 0; i--) {
      var d = daysAgo(i);
      var key = isoDate(d);
      labels.push(
        d.toLocaleDateString("es-MX", { weekday: "short", day: "numeric" })
      );
      values.push(dayMap[key] || 0);
    }
    var hasData = values.some(function (v) { return v > 0; });
    if (!hasData) {
      if (empty) empty.hidden = false;
      destroyChart(_actChart);
      _actChart = null;
    } else if (empty) {
      empty.hidden = true;
    }
    destroyChart(_actChart);
    _actChart = new Chart(canvas, {
      type: "bar",
      data: {
        labels: labels,
        datasets: [{
          label: "Registros",
          data: values,
          backgroundColor: values.map(function (v) {
            return v > 0 ? "#c93f1d" : "#f1ece8";
          }),
          borderRadius: 6,
          maxBarThickness: 28
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          x: { grid: { display: false }, ticks: { font: { size: 10 } } },
          y: {
            beginAtZero: true,
            ticks: { stepSize: 1, font: { size: 10 } },
            grid: { color: "rgba(0,0,0,0.04)" }
          }
        }
      }
    });
  }

  function renderStreakStrip(dateSet, days) {
    var strip = document.getElementById("streak-strip");
    if (!strip) return;
    strip.innerHTML = "";
    var todayKey = isoDate(new Date());
    for (var i = days - 1; i >= 0; i--) {
      var d = daysAgo(i);
      var key = isoDate(d);
      var cell = document.createElement("div");
      cell.className = "dash-streak-day";
      if (dateSet.has(key)) cell.classList.add("is-logged");
      if (key === todayKey) cell.classList.add("is-today");
      cell.title = key;
      cell.textContent = String(d.getDate());
      strip.appendChild(cell);
    }
  }

  function renderRecentFeed(items) {
    var list = document.getElementById("recent-consumptions");
    if (!list) return;
    list.innerHTML = "";
    if (!items.length) {
      var empty = document.createElement("li");
      empty.className = "dash-feed__empty";
      empty.id = "empty-state";
      empty.textContent = "Aún no has registrado ningún consumo. ¡Empieza ahora!";
      list.appendChild(empty);
      return;
    }
    items.slice(0, 8).forEach(function (it) {
      var li = document.createElement("li");
      li.className = "dash-feed__item";
      var icon = document.createElement("div");
      icon.className = "dash-feed__icon";
      icon.textContent = "🍽️";
      var body = document.createElement("div");
      body.className = "dash-feed__body";
      var title = document.createElement("div");
      title.className = "dash-feed__title";
      title.textContent = it.name;
      var meta = document.createElement("div");
      meta.className = "dash-feed__meta";
      var whenStr = "";
      try {
        whenStr = it.when
          ? new Date(it.when).toLocaleString("es-MX", {
              day: "numeric",
              month: "short",
              hour: "2-digit",
              minute: "2-digit"
            })
          : "";
      } catch (e) {
        whenStr = it.when || "";
      }
      meta.textContent = [it.category, whenStr].filter(Boolean).join(" · ");
      body.appendChild(title);
      body.appendChild(meta);
      var kcal = document.createElement("div");
      kcal.className = "dash-feed__kcal";
      kcal.textContent = formatNum(it.calories) + " kcal";
      li.appendChild(icon);
      li.appendChild(body);
      li.appendChild(kcal);
      list.appendChild(li);
    });
  }

  async function initMainPanelPage() {
    // Dedicated module owns the dashboard when present
    if (window.KoraMainPanel) {
      return;
    }
    // Detect dashboard by unique elements
    if (!document.getElementById("cal-ring") && !document.getElementById("kpi-streak")) {
      return;
    }
    if (!window.KoraApi) return;

    var user = KoraApi.getUser() || {};
    var userId = user.user_id || user.id || null;
    var name =
      [user.first_name, user.last_name].filter(Boolean).join(" ").trim() ||
      (user.email ? user.email.split("@")[0] : "usuario");
    setText("dash-user-name", name);
    setText("dash-date", greetingDateLabel());

    var today = isoDate(new Date());
    var from30 = isoDate(daysAgo(29));
    var from14 = isoDate(daysAgo(13));

    // Progress for today
    var progress = null;
    try {
      progress = await KoraApi.getNutritionalProgress({
        start_date: today,
        end_date: today
      });
    } catch (err) {
      console.warn("Progress hoy:", err.message || err);
    }

    var consumed = (progress && (progress.consumed || progress.totals)) || {};
    var target = (progress && (progress.target || progress.goals)) || {};
    // progress payload shape: { consumed: {calories: ".."}, target: {...}, progress: {calories: {percentage}} }
    if (progress && progress.progress && !progress.consumed) {
      // fallback already handled
    }

    function num(v) {
      var n = Number(v);
      return isNaN(n) ? 0 : n;
    }

    var cal = num(consumed.calories);
    var calGoal = num(target.calories) || 2000;
    var prot = num(consumed.protein);
    var protGoal = num(target.protein);
    var carbs = num(consumed.carbohydrates);
    var carbsGoal = num(target.carbohydrates);
    var fat = num(consumed.fat);
    var fatGoal = num(target.fat);

    setText("calories-consumed", formatNum(cal));
    setText("calories-goal", formatNum(calGoal));
    setText("protein-consumed", formatNum(prot));
    setText("protein-goal", formatNum(protGoal) || "—");
    setText("carbs-consumed", formatNum(carbs));
    setText("carbs-goal", formatNum(carbsGoal) || "—");
    setText("fat-consumed", formatNum(fat));
    setText("fat-goal", formatNum(fatGoal) || "—");
    setText("kpi-goal-kcal", formatNum(calGoal));

    var pct = calGoal > 0 ? Math.min(100, Math.round((cal / calGoal) * 100)) : 0;
    setRingProgress(pct);
    setText("calories-progress-label", pct + "% de tu meta diaria");
    setText("today-badge", cal > 0 ? "En curso" : "Sin registros");

    function setBar(id, value, goal) {
      var el = document.getElementById(id);
      if (!el) return;
      var p = goal > 0 ? Math.min(100, (value / goal) * 100) : 0;
      el.style.width = p + "%";
    }
    setBar("protein-bar", prot, protGoal);
    setBar("carbs-bar", carbs, carbsGoal);
    setBar("fat-bar", fat, fatGoal);

    // Consumptions for charts / streak / feed
    // Backend REQUIRES user_id; page_size max 100
    var records = [];
    try {
      var cParams = {
        start_date: from30,
        end_date: today,
        page_size: 100,
        ordering: "-consumed_at"
      };
      if (userId) cParams.user_id = userId;
      var cData = await KoraApi.listConsumptions(cParams);
      records = KoraApi.asList(cData);
    } catch (err) {
      try {
        var cParams2 = { page_size: 100, ordering: "-consumed_at" };
        if (userId) cParams2.user_id = userId;
        var cData2 = await KoraApi.listConsumptions(cParams2);
        records = KoraApi.asList(cData2);
      } catch (e2) {
        console.warn("Consumos:", e2.message || e2);
      }
    }

    var flatItems = extractItemsFromConsumptions(records);

    // Date set of days with at least one record
    var dateSet = new Set();
    var dayCountMap = {}; // date -> number of records
    records.forEach(function (rec) {
      var when = rec.consumed_at || rec.created_at;
      if (!when) return;
      var key = String(when).slice(0, 10);
      dateSet.add(key);
      dayCountMap[key] = (dayCountMap[key] || 0) + 1;
    });

    var streak = computeStreak(dateSet);
    setText("kpi-streak", String(streak));
    setText(
      "kpi-streak-hint",
      streak > 0
        ? (streak === 1 ? "¡Buen comienzo!" : "¡Sigue así!")
        : "Empieza a registrar hoy"
    );

    var logged30 = 0;
    for (var i = 0; i < 30; i++) {
      if (dateSet.has(isoDate(daysAgo(i)))) logged30 += 1;
    }
    setText("kpi-days-logged", String(logged30));

    // Average kcal last 7 days with data
    var kcalByDay = {};
    flatItems.forEach(function (it) {
      if (!it.when) return;
      var key = String(it.when).slice(0, 10);
      kcalByDay[key] = (kcalByDay[key] || 0) + (Number(it.calories) || 0);
    });
    var last7Keys = [];
    for (var j = 0; j < 7; j++) {
      var k = isoDate(daysAgo(j));
      if (kcalByDay[k] != null) last7Keys.push(k);
    }
    var avg = 0;
    if (last7Keys.length) {
      avg =
        last7Keys.reduce(function (s, k) {
          return s + kcalByDay[k];
        }, 0) / last7Keys.length;
    }
    setText("kpi-avg-kcal", last7Keys.length ? formatNum(avg) : "—");

    // Categories aggregation
    var catCounts = {};
    flatItems.forEach(function (it) {
      var c = it.category || "Sin categoría";
      catCounts[c] = (catCounts[c] || 0) + 1;
    });
    renderCategoryChart(catCounts);
    renderActivityChart(dayCountMap, 14);
    renderStreakStrip(dateSet, 14);

    // Recent feed: sort by when desc
    flatItems.sort(function (a, b) {
      return String(b.when || "").localeCompare(String(a.when || ""));
    });
    renderRecentFeed(flatItems);
  }

  // ---------- Requirements & Goals ----------
  async function getRequirements(params) {
    if (!window.KoraApi || !KoraApi.getNutritionalRequirements) {
      return Promise.reject(new Error("API de requerimientos no disponible"));
    }
    return KoraApi.getNutritionalRequirements(params || {});
  }

  /**
   * Catálogo Goal (WEIGHT_LOSS, etc.) — NO son los NutritionalGoal del usuario.
   * Usa GET /api/business/nutritional-goals/catalog/
   */
  async function loadAvailableGoals() {
    if (!window.KoraApi || !KoraApi.listGoalCatalog) {
      throw new Error("El endpoint del catálogo de objetivos no está disponible.");
    }
    var data = await KoraApi.listGoalCatalog();
    return Array.isArray(data) ? data : KoraApi.asList(data);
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

  /** Objetivos ya creados por el usuario (NutritionalGoal), no el catálogo. */
  async function loadCurrentGoal(userId) {
    if (!window.KoraApi || !KoraApi.getActiveNutritionalGoal) {
      return null;
    }
    try {
      return await KoraApi.getActiveNutritionalGoal();
    } catch (e) {
      console.warn("No se pudo cargar el objetivo activo del usuario:", e.message);
      return null;
    }
  }

  // ---------- Dashboard & Summary helpers ----------
  async function loadDashboard() {
    var userId = getUserId();
    var progress = null;
    var consumptions = [];
    var today = isoDate(new Date());
    try {
      progress = await KoraApi.getNutritionalProgress({
        start_date: today,
        end_date: today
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
    container.innerHTML = "";
    if (!progressData) {
      container.textContent = "Sin datos de progreso.";
      return;
    }
    var pre = document.createElement("pre");
    pre.textContent = JSON.stringify(progressData, null, 2);
    container.appendChild(pre);
  }

  // ---------- HU-049 Nutritional Goal page ----------
  var GOAL_LABELS = {
    WEIGHT_LOSS: "Pérdida de peso",
    WEIGHT_MAINTENANCE: "Mantenimiento de peso",
    WEIGHT_GAIN: "Aumento de peso",
    HEALTHY_EATING: "Alimentación saludable"
  };

  function setMsg(el, text, isError) {
    if (!el) return;
    el.textContent = text || "";
    el.classList.remove("settings-msg--error", "settings-msg--ok");
    if (text) {
      el.classList.add(isError ? "settings-msg--error" : "settings-msg--ok");
    }
  }

  function enableCard(card, enabled) {
    if (!card) return;
    if (enabled) card.classList.remove("is-disabled");
    else card.classList.add("is-disabled");
  }

  function fillProposalFields(data) {
    var map = {
      "prop-calories": data.calories,
      "prop-protein": data.protein,
      "prop-carbs": data.carbohydrates,
      "prop-fat": data.fat,
      "prop-fiber": data.fiber,
      "prop-sodium": data.sodium,
      "prop-sugar": data.sugar != null ? data.sugar : ""
    };
    Object.keys(map).forEach(function (id) {
      var el = document.getElementById(id);
      if (el) el.value = map[id] != null && map[id] !== "" ? map[id] : "";
    });
  }

  function readProposalPayload(goalId) {
    function dec(id) {
      var el = document.getElementById(id);
      var raw = el ? String(el.value || "").trim().replace(",", ".") : "";
      if (raw === "") return null;
      var n = Number(raw);
      if (isNaN(n)) return null;
      // Backend espera Decimal serializable; enviamos string con 2 decimales
      return (Math.round(n * 100) / 100).toFixed(2);
    }
    var endEl = document.getElementById("goal-end-date");
    return {
      goal_id: goalId,
      calories: dec("prop-calories"),
      protein: dec("prop-protein"),
      carbohydrates: dec("prop-carbs"),
      fat: dec("prop-fat"),
      fiber: dec("prop-fiber"),
      sodium: dec("prop-sodium"),
      sugar: dec("prop-sugar"),
      end_date: endEl ? String(endEl.value || "").trim() : ""
    };
  }

  function todayIso() {
    return localDateStr(new Date());
  }

  /** Carga el progreso de hoy; si hay target, el usuario tiene objetivo activo en el periodo. */
  async function fetchTodayGoalProgress() {
    if (!window.KoraApi || !KoraApi.getNutritionalProgress) return null;
    var today = todayIso();
    try {
      return await KoraApi.getNutritionalProgress({
        start_date: today,
        end_date: today
      });
    } catch (err) {
      var status = err && err.status;
      var msg = (err && err.message) || "";
      if (status === 404 || /goals were found|profile not found/i.test(msg)) {
        return null;
      }
      console.warn("[goal-page] progress:", msg || err);
      return null;
    }
  }

  async function initNutritionalGoalPage() {
    var selectEl = document.getElementById("goal-select");
    if (!selectEl || !window.KoraApi) return;

    var reqMsg = document.getElementById("req-message");
    var propMsg = document.getElementById("proposal-message");
    var confMsg = document.getElementById("confirm-message");
    var cardProposal = document.getElementById("card-proposal");
    var cardConfirm = document.getElementById("card-confirm");
    var selectedGoalId = null;
    var catalogList = [];
    var currentGoal = null;
    var activeMsg = document.getElementById("active-goal-message");
    var wizardEl = document.getElementById("goal-wizard");
    var bannerEl = document.getElementById("current-goal-banner");
    var btnCancel = document.getElementById("btn-cancel-change");

    // Min end_date = today
    var endDateEl = document.getElementById("goal-end-date");
    if (endDateEl) {
      endDateEl.min = localDateStr(new Date());
    }

    // 0) Objetivo activo guardado: se consulta primero y en paralelo con lo demás.
    var activeLoad = loadActiveGoal();

    // 1) Load energy requirements
    try {
      var req = await getRequirements();
      var er = (req && req.energy_requirements) || {};
      var reeEl = document.getElementById("req-ree");
      var tdeeEl = document.getElementById("req-tdee");
      var metaEl = document.getElementById("req-meta");
      if (reeEl) reeEl.textContent = er.ree_kcal_per_day != null ? er.ree_kcal_per_day : "—";
      if (tdeeEl) tdeeEl.textContent = er.tdee_kcal_per_day != null ? er.tdee_kcal_per_day : "—";
      if (metaEl) {
        var parts = [];
        if (req.age != null) parts.push("Edad: " + req.age + " años");
        if (req.sex) parts.push("Sexo: " + (req.sex === "MALE" ? "Hombre" : "Mujer"));
        if (req.activity_level) parts.push("Actividad: " + req.activity_level);
        if (req.activity_factor) parts.push("Factor: " + req.activity_factor);
        metaEl.textContent = parts.join(" · ");
      }
      setMsg(reqMsg, "", false);
    } catch (err) {
      setMsg(reqMsg, errorMessage(err, "No se pudieron calcular los requerimientos energéticos. Completa tu perfil y fecha de nacimiento."), true);
    }

    // Catalog for select — Goal (catálogo), NO NutritionalGoal del usuario
    // Fallback con UUID reales del seed de este entorno (docker shell).
    var FALLBACK_CATALOG = [
      { id: "1b861558-14d9-4ad9-82fa-5b68f35ade20", name: "WEIGHT_LOSS", description: "Pérdida de peso" },
      { id: "d0aca8c9-4c41-4780-8080-47f5ccb63c78", name: "WEIGHT_MAINTENANCE", description: "Mantenimiento de peso" },
      { id: "2e203c4f-d713-4f05-a6a4-4be0e4d2d5f2", name: "WEIGHT_GAIN", description: "Aumento de peso" },
      { id: "03588c93-4f1b-436b-bfa2-445b70c9c1b0", name: "HEALTHY_EATING", description: "Alimentación saludable" }
    ];

    function populateGoalSelect(catalog) {
      catalogList = catalog || [];
      selectEl.innerHTML = '<option value="">Seleccionar objetivo…</option>';
      catalog.forEach(function (g) {
        var opt = document.createElement("option");
        opt.value = g.id;
        opt.textContent = GOAL_LABELS[g.name] || g.description || g.name || "Objetivo";
        opt.dataset.name = g.name || "";
        selectEl.appendChild(opt);
      });
    }

    selectEl.innerHTML = '<option value="">Cargando objetivos…</option>';
    selectEl.disabled = true;
    try {
      var catalog = await loadAvailableGoals();
      if (!catalog || !catalog.length) {
        console.warn("Catálogo vacío desde API; usando fallback local.");
        catalog = FALLBACK_CATALOG;
      }
      populateGoalSelect(catalog);
    } catch (err) {
      console.error("Error cargando catálogo de objetivos:", err);
      // Si el endpoint falla (404/403/etc.), usamos los UUID conocidos del seed
      populateGoalSelect(FALLBACK_CATALOG);
      setMsg(
        propMsg,
        "Catálogo por API no disponible; se usan los objetivos locales del entorno. " +
          (err && err.message ? err.message : ""),
        false
      );
    } finally {
      selectEl.disabled = false;
    }
    if (currentGoal) renderActiveGoal(currentGoal); // resuelve el nombre del tipo con el catálogo

    // 2) Generate proposal
    var btnProp = document.getElementById("btn-generate-proposal");
    if (btnProp) {
      btnProp.addEventListener("click", async function () {
        var goalId = selectEl.value;
        if (!goalId) {
          setMsg(propMsg, "Selecciona un objetivo del catálogo.", true);
          return;
        }
        setMsg(propMsg, "Generando propuesta…", false);
        btnProp.disabled = true;
        try {
          var proposal = await requestGoalProposal({ goal_id: goalId });
          selectedGoalId = goalId;
          fillProposalFields(proposal);
          enableCard(cardProposal, true);
          enableCard(cardConfirm, true);
          setMsg(propMsg, "Propuesta generada. Puedes editar los valores y confirmar.", false);
        } catch (err) {
          setMsg(propMsg, errorMessage(err, "No se pudo generar la propuesta."), true);
          enableCard(cardProposal, false);
          enableCard(cardConfirm, false);
        } finally {
          btnProp.disabled = false;
        }
      });
    }

    // ---------- Objetivo activo guardado ----------
    function fmtVal(v) {
      var n = Number(v);
      if (isNaN(n)) return String(v);
      return String(Math.round(n * 10) / 10);
    }

    function setAg(id, value, suffix) {
      var el = document.getElementById(id);
      if (!el) return;
      if (value == null || value === "") {
        el.textContent = "—";
        return;
      }
      el.textContent = suffix ? fmtVal(value) + " " + suffix : String(value);
    }

    function goalCatalogId(goal) {
      if (!goal) return null;
      if (goal.goal_id) return goal.goal_id;
      if (goal.goal && typeof goal.goal === "object") return goal.goal.id || null;
      if (typeof goal.goal === "string") return goal.goal;
      return null;
    }

    function renderActiveGoal(goal) {
      var card = document.getElementById("card-active-goal");
      currentGoal = goal || null;
      if (bannerEl) bannerEl.hidden = true;
      if (!goal) {
        if (card) card.hidden = true;
        if (wizardEl) wizardEl.hidden = false;
        if (btnCancel) btnCancel.hidden = true;
        return;
      }
      setAg("ag-type", KoraApi.goalLabel(goal, catalogList));
      setAg("ag-calories", goal.calories, "kcal");
      setAg("ag-protein", goal.protein, "g");
      setAg("ag-carbs", goal.carbohydrates, "g");
      setAg("ag-fat", goal.fat, "g");
      setAg("ag-fiber", goal.fiber, "g");
      setAg("ag-sodium", goal.sodium, "mg");
      setAg("ag-sugar", goal.sugar, "g");
      setAg("ag-start", goal.start_date ? String(goal.start_date).slice(0, 10) : "");
      setAg("ag-end", goal.end_date ? String(goal.end_date).slice(0, 10) : "");
      setAg("ag-status", KoraApi.isGoalActive(goal) ? "Activo" : "Histórico");
      if (card) card.hidden = false;
      // Con un objetivo guardado mostramos sus valores, no el formulario vacío.
      if (wizardEl) wizardEl.hidden = true;
    }

    /** Abre el asistente; si hay objetivo activo lo precarga para poder ajustarlo. */
    function openWizardForChange() {
      if (!wizardEl) return;
      wizardEl.hidden = false;
      if (btnCancel) btnCancel.hidden = !currentGoal;

      if (currentGoal) {
        var gid = goalCatalogId(currentGoal);
        if (!gid) {
          // Resolver por nombre del tipo contra las opciones del select
          var nm = currentGoal.goal_name || (currentGoal.goal && currentGoal.goal.name) || "";
          Array.prototype.forEach.call(selectEl.options, function (o) {
            if (nm && o.dataset && o.dataset.name === nm) gid = o.value;
          });
        }
        if (gid) {
          selectEl.value = gid;
          selectedGoalId = gid;
          fillProposalFields(currentGoal);
          enableCard(cardProposal, true);
          enableCard(cardConfirm, true);
          if (endDateEl && currentGoal.end_date) {
            var e = String(currentGoal.end_date).slice(0, 10);
            if (e >= localDateStr(new Date())) endDateEl.value = e;
          }
          setMsg(propMsg, "Estos son tus valores actuales. Ajústalos, o elige otro objetivo y genera una nueva propuesta.", false);
        }
      }
      wizardEl.scrollIntoView({ behavior: "smooth", block: "start" });
    }

    function closeWizard() {
      if (!wizardEl || !currentGoal) return;
      wizardEl.hidden = true;
      setMsg(propMsg, "", false);
      setMsg(confMsg, "", false);
    }

    async function loadActiveGoal() {
      if (wizardEl) wizardEl.hidden = true;
      if (bannerEl) {
        bannerEl.hidden = false;
        bannerEl.textContent = "Cargando tu objetivo actual…";
      }
      try {
        var goal = await KoraApi.getActiveNutritionalGoal();
        renderActiveGoal(goal);
        if (!goal) {
          setMsg(propMsg, "No tienes un objetivo activo. Crea uno para empezar a medir tu avance.", false);
        }
      } catch (e) {
        console.warn("[goal-page] no se pudo consultar el objetivo activo:", e);
        // Respaldo: el endpoint de progreso expone el target del periodo.
        var fallbackGoal = null;
        try {
          var existing = await fetchTodayGoalProgress();
          var target = existing && (existing.target || existing.goals);
          if (target && num(target.calories) > 0) {
            fallbackGoal = {
              goal_name: "Objetivo activo",
              calories: target.calories,
              protein: target.protein,
              carbohydrates: target.carbohydrates,
              fat: target.fat,
              fiber: target.fiber,
              sugar: target.sugar,
              sodium: target.sodium,
              is_active: true
            };
          }
        } catch (e2) {
          console.warn("[goal-page] progress fallback:", e2);
        }
        renderActiveGoal(fallbackGoal);
        if (!fallbackGoal) {
          setMsg(propMsg, errorMessage(e, "No se pudo consultar tu objetivo actual."), true);
        }
      }
    }

    var btnChange = document.getElementById("btn-change-goal");
    if (btnChange) btnChange.addEventListener("click", openWizardForChange);
    if (btnCancel) btnCancel.addEventListener("click", closeWizard);

    // 4) Confirm
    var btnConfirm = document.getElementById("btn-confirm-goal");
    if (btnConfirm) {
      btnConfirm.addEventListener("click", async function () {
        if (!selectedGoalId) {
          setMsg(confMsg, "Primero genera una propuesta.", true);
          return;
        }
        var payload = readProposalPayload(selectedGoalId);

        var missing = [];
        ["calories", "protein", "carbohydrates", "fat", "fiber", "sodium", "sugar"].forEach(function (k) {
          if (payload[k] === null || payload[k] === "") missing.push(k);
        });
        if (!payload.end_date) missing.push("end_date");
        if (missing.length) {
          setMsg(confMsg, "Completa los campos: " + missing.join(", "), true);
          return;
        }
        if (Number(payload.sugar) < 0) {
          setMsg(confMsg, "El azúcar no puede ser negativo.", true);
          return;
        }

        // end_date no puede ser anterior a hoy (cliente)
        if (payload.end_date < todayIso()) {
          setMsg(confMsg, "La fecha de finalización no puede estar en el pasado.", true);
          return;
        }

        setMsg(confMsg, "Confirmando objetivo…", false);
        btnConfirm.disabled = true;
        try {
          var created = await saveNutritionalGoal(payload);

          if (!created || !created.id) {
            setMsg(
              confMsg,
              "El servidor no devolvió un objetivo creado. Revisa la pestaña Network (POST nutritional-goals).",
              true
            );
            return;
          }

          // Mostrar de inmediato lo creado y guardarlo para que Inicio lo vea al instante.
          var shown = Object.assign({ is_active: true }, created);
          KoraApi.cacheActiveGoal(shown);
          renderActiveGoal(shown);

          // Reiniciar el asistente para el próximo cambio.
          selectedGoalId = null;
          enableCard(cardProposal, false);
          enableCard(cardConfirm, false);
          setMsg(confMsg, "", false);
          setMsg(propMsg, "", false);

          // El registro persistido en el backend es la fuente de verdad.
          try {
            var persisted = await KoraApi.getActiveNutritionalGoal();
            if (persisted) renderActiveGoal(persisted);
          } catch (refreshError) {
            console.warn("[goal-page] no se pudo refrescar el objetivo guardado:", refreshError);
          }

          setMsg(
            activeMsg,
            "Objetivo guardado correctamente. El anterior (si había) pasó a histórico y ya se refleja en Inicio.",
            false
          );
          var activeCard = document.getElementById("card-active-goal");
          if (activeCard) activeCard.scrollIntoView({ behavior: "smooth", block: "start" });
        } catch (err) {
          console.error("[goal-page] error al confirmar:", err, err && err.data);
          setMsg(confMsg, errorMessage(err, "No se pudo confirmar el objetivo."), true);
        } finally {
          btnConfirm.disabled = false;
        }
      });
    }
  }

  function num(v) {
    var n = Number(v);
    return isNaN(n) ? 0 : n;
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
    renderNutrientProgress: renderNutrientProgress,
    initMainPanelPage: initMainPanelPage,
    initAccountSettingsPage: initAccountSettingsPage,
    initNutritionalGoalPage: initNutritionalGoalPage
  });

  document.addEventListener("DOMContentLoaded", function () {
    initNutritionalProfilePage();
    initFoodIntakePage();
    initFoodIntakeHistoryPage();
    initNutritionalSummaryPage();
    initAccountSettingsPage();
    initMainPanelPage();
    initNutritionalGoalPage();
  });
})();
