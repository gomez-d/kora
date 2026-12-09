
(function (global) {
  "use strict";

  function $(id) {
    return document.getElementById(id);
  }

  function setText(id, value) {
    var el = $(id);
    if (!el) return;
    el.textContent = value == null || value === "" ? "—" : String(value);
  }

  function formatNum(n) {
    var x = Number(n);
    if (isNaN(x)) return "—";
    if (Math.abs(x - Math.round(x)) < 0.05) return String(Math.round(x));
    return String(Math.round(x * 10) / 10);
  }

  function num(v) {
    var n = Number(v);
    return isNaN(n) ? 0 : n;
  }

  function isoDate(d) {
    return (
      d.getFullYear() +
      "-" +
      String(d.getMonth() + 1).padStart(2, "0") +
      "-" +
      String(d.getDate()).padStart(2, "0")
    );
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

  function dateKeyFromValue(when) {
    if (!when) return null;
    var s = String(when);
    return s.length >= 10 ? s.slice(0, 10) : null;
  }

  function normText(s) {
    return String(s || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, " ")
      .trim();
  }
function resolveUserId() {
    var user = (global.KoraApi && KoraApi.getUser && KoraApi.getUser()) || {};
    return user.user_id || user.id || null;
  }

  function resolveUserName() {
    var user = (global.KoraApi && KoraApi.getUser && KoraApi.getUser()) || {};
    var full = [user.first_name, user.last_name].filter(Boolean).join(" ").trim();
    if (full) return full;
    if (user.email) return String(user.email).split("@")[0];
    return "usuario";
  }

  async function ensureReady() {
    if (!global.KoraApi) throw new Error("KoraApi no está disponible");
    if (global.KoraSession && typeof KoraSession.requireAuth === "function") {
      return Boolean(await KoraSession.requireAuth());
    }
    if (typeof KoraApi.ensureAccessToken === "function") {
      var valid = await KoraApi.ensureAccessToken();
      if (!valid) {
        var path = window.location.pathname || "";
        window.location.replace(
          path.indexOf("/app/") !== -1 ? "../login.html" : "login.html"
        );
        return false;
      }
      document.documentElement.style.visibility = "visible";
      return true;
    }
    document.documentElement.style.visibility = "visible";
    return true;
  }

  function waitForChart(maxMs) {
    maxMs = maxMs || 4000;
    return new Promise(function (resolve) {
      if (typeof global.Chart !== "undefined") {
        resolve(true);
        return;
      }
      var started = Date.now();
      var t = setInterval(function () {
        if (typeof global.Chart !== "undefined") {
          clearInterval(t);
          resolve(true);
        } else if (Date.now() - started > maxMs) {
          clearInterval(t);
          resolve(false);
        }
      }, 50);
    });
  }
  var catalogById = {};
  var catalogByName = {};
  var catalogPromise = null;

  function categoryFromFood(food) {
    if (!food) return null;
    if (typeof food.category === "string" && food.category) return food.category;
    if (food.category && typeof food.category === "object" && food.category.name) {
      return food.category.name;
    }
    if (food.category_name) return food.category_name;
    return null;
  }

  function publishCatalog(list) {
    catalogById = {};
    catalogByName = {};
    (list || []).forEach(function (f) {
      if (!f) return;
      if (f.id) catalogById[f.id] = f;
      if (f.name) catalogByName[normText(f.name)] = f;
    });
    
    global.KoraNutritionCatalog = catalogById;
    global.KoraNutritionCatalogByName = catalogByName;
  }

  async function loadCatalog() {
    if (catalogPromise) return catalogPromise;

    
    if (
      global.KoraNutritionCatalogByName &&
      Object.keys(global.KoraNutritionCatalogByName).length
    ) {
      catalogById = global.KoraNutritionCatalog || {};
      catalogByName = global.KoraNutritionCatalogByName;
      catalogPromise = Promise.resolve(Object.keys(catalogByName).length);
      return catalogPromise;
    }

    catalogPromise = (async function () {
      if (!global.KoraApi || !KoraApi.listFoods) return 0;
      var all = [];
      var page = 1;
      while (page <= 30) {
        var data = await KoraApi.listFoods({
          page: page,
          page_size: 100,
          ordering: "name"
        });
        var batch = KoraApi.asList
          ? KoraApi.asList(data)
          : Array.isArray(data)
            ? data
            : (data && data.results) || [];
        all = all.concat(batch);
        if (!(data && data.next) || batch.length === 0) break;
        page += 1;
      }
      publishCatalog(all);
      return all.length;
    })().catch(function (err) {
      catalogPromise = null;
      console.warn("[main-panel] catálogo:", (err && err.message) || err);
      return 0;
    });

    return catalogPromise;
  }

  function resolveCategory(it, foodName) {
    
    if (it.category_name) return it.category_name;
    if (typeof it.category === "string" && it.category) return it.category;
    if (it.category && it.category.name) return it.category.name;

    
    if (it.food && typeof it.food === "object") {
      var fromObj = categoryFromFood(it.food);
      if (fromObj) return fromObj;
      if (it.food.id && catalogById[it.food.id]) {
        fromObj = categoryFromFood(catalogById[it.food.id]);
        if (fromObj) return fromObj;
      }
    }

    
    if (it.food_id && catalogById[it.food_id]) {
      var fromId = categoryFromFood(catalogById[it.food_id]);
      if (fromId) return fromId;
    }

    
    var key = normText(foodName);
    if (key && catalogByName[key]) {
      var fromName = categoryFromFood(catalogByName[key]);
      if (fromName) return fromName;
    }

    return "Sin categoría";
  }

  function extractItemsFromConsumptions(records) {
    var out = [];
    (records || []).forEach(function (rec) {
      var when = rec.consumed_at || rec.created_at;
      var items = rec.consumption_items || rec.items || [];

      if (!items.length) {
        out.push({
          name: rec.notes || "Consumo",
          calories: num(rec.calories),
          protein: num(rec.protein),
          carbohydrates: num(rec.carbohydrates),
          fat: num(rec.fat),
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
            : it.food && it.food.name
              ? it.food.name
              : it.food_name || it.name || "Alimento";

        var calories = it.calories;
        if (calories == null && Array.isArray(it.nutrients)) {
          var calN = it.nutrients.find(function (n) {
            return (n.nutrient_type || n.type) === "CALORIES";
          });
          calories = calN ? calN.value || calN.amount : 0;
        }

        out.push({
          name: foodName,
          calories: num(calories),
          protein: num(it.protein),
          carbohydrates: num(it.carbohydrates),
          fat: num(it.fat),
          category: resolveCategory(it, foodName),
          when: when,
          recordId: rec.id,
          quantity: it.quantity,
          unit:
            it.serving_unit ||
            (it.food && typeof it.food === "object" ? it.food.serving_unit : "") ||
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
    var ring = $("cal-ring");
    if (!ring) return;
    var C = 2 * Math.PI * 52;
    var p = Math.max(0, Math.min(100, pct || 0));
    ring.style.strokeDasharray = String(C);
    ring.style.strokeDashoffset = String(C * (1 - p / 100));
  }

  function setBar(id, value, goal) {
    var el = $(id);
    if (!el) return;
    el.style.width = (goal > 0 ? Math.min(100, (value / goal) * 100) : 0) + "%";
  }

  var _catChart = null;
  var _actChart = null;

  function destroyChart(ch) {
    if (ch && typeof ch.destroy === "function") {
      try {
        ch.destroy();
      } catch (e) {}
    }
  }

  function renderCategoryChart(counts) {
    var canvas = $("chart-categories");
    var empty = $("chart-categories-empty");
    if (!canvas) return;

    var labels = Object.keys(counts || {});
    var values = labels.map(function (k) {
      return counts[k];
    });

    if (!labels.length || typeof global.Chart === "undefined") {
      if (empty) empty.hidden = false;
      destroyChart(_catChart);
      _catChart = null;
      return;
    }
    if (empty) empty.hidden = true;
    destroyChart(_catChart);

    var colors = [
      "#c93f1d",
      "#1b381d",
      "#595968",
      "#aa112e",
      "#365902",
      "#D97904",
      "#544d48",
      "#92877d",
      "#2a2724",
      "#7d746b"
    ];

    _catChart = new Chart(canvas, {
      type: "doughnut",
      data: {
        labels: labels,
        datasets: [
          {
            data: values,
            backgroundColor: labels.map(function (_, i) {
              return colors[i % colors.length];
            }),
            borderWidth: 0
          }
        ]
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
    var canvas = $("chart-activity");
    var empty = $("chart-activity-empty");
    if (!canvas) return;

    var labels = [];
    var values = [];
    for (var i = days - 1; i >= 0; i--) {
      var d = daysAgo(i);
      labels.push(
        d.toLocaleDateString("es-MX", { weekday: "short", day: "numeric" })
      );
      values.push(dayMap[isoDate(d)] || 0);
    }

    var hasData = values.some(function (v) {
      return v > 0;
    });

    if (!hasData || typeof global.Chart === "undefined") {
      if (empty) empty.hidden = false;
      destroyChart(_actChart);
      _actChart = null;
      if (typeof global.Chart === "undefined") return;
    } else if (empty) {
      empty.hidden = true;
    }

    destroyChart(_actChart);
    _actChart = new Chart(canvas, {
      type: "bar",
      data: {
        labels: labels,
        datasets: [
          {
            label: "Registros",
            data: values,
            backgroundColor: values.map(function (v) {
              return v > 0 ? "#c93f1d" : "#f1ece8";
            }),
            borderRadius: 4,
            maxBarThickness: 28
          }
        ]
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
    var strip = $("streak-strip");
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
    var list = $("recent-consumptions");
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
      icon.textContent = (it.name || "?").charAt(0).toUpperCase();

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
  async function fetchTodayProgress(today) {
    try {
      // Progreso del DÍA (hoy → hoy) con fecha local, no UTC.
      return await KoraApi.getNutritionalProgress({
        start_date: today,
        end_date: today
      });
    } catch (err) {
      // 404 "no goals found" es normal cuando aún no hay objetivo.
      console.warn("[main-panel] progress:", (err && err.message) || err);
      return null;
    }
  }

  /** Objetivo activo del usuario: { goal, error }. Nunca lanza. */
  async function fetchActiveNutritionalGoal() {
    if (!global.KoraApi || typeof KoraApi.getActiveNutritionalGoal !== "function") {
      return { goal: null, error: new Error("API de objetivos no disponible") };
    }
    try {
      return { goal: await KoraApi.getActiveNutritionalGoal(), error: null };
    } catch (err) {
      console.error(
        "[main-panel] No se pudo recuperar el objetivo activo:",
        (err && (err.data || err.message)) || err
      );
      return { goal: null, error: err };
    }
  }

  var goalCatalogCache = null;

  /** Nombre legible del objetivo; consulta el catálogo solo si el backend devuelve un id. */
  async function resolveGoalName(goal) {
    var name = KoraApi.goalLabel(goal);
    if (name !== "Objetivo nutricional" || !(goal.goal || goal.goal_id)) return name;
    try {
      if (!goalCatalogCache) {
        goalCatalogCache = KoraApi.asList(await KoraApi.listGoalCatalog());
      }
      return KoraApi.goalLabel(goal, goalCatalogCache);
    } catch (e) {
      return name;
    }
  }

  function parseLocalDate(v) {
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(v || ""));
    return m ? new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3])) : null;
  }

  function renderGoalPeriod(goal) {
    var wrap = $("current-goal-period");
    var bar = $("current-goal-period-bar");
    var label = $("current-goal-period-label");
    if (!wrap) return;
    var start = parseLocalDate(goal && goal.start_date);
    var end = parseLocalDate(goal && goal.end_date);
    if (!start || !end || end < start) {
      wrap.hidden = true;
      return;
    }
    var dayMs = 24 * 60 * 60 * 1000;
    var today = startOfDay(new Date());
    var total = Math.round((end - start) / dayMs) + 1;
    var elapsed = Math.min(total, Math.max(0, Math.round((today - start) / dayMs) + 1));
    var left = Math.max(0, Math.round((end - today) / dayMs));
    if (bar) bar.style.width = Math.round((elapsed / total) * 100) + "%";
    if (label) {
      label.textContent =
        "Día " + elapsed + " de " + total +
        (left === 0 ? " · termina hoy" : " · te quedan " + left + (left === 1 ? " día" : " días"));
    }
    wrap.hidden = false;
  }

  /** Pinta la tarjeta "Mi objetivo nutricional actual". state: null | Error */
  async function renderCurrentGoal(goal, loadError) {
    var card = $("current-nutritional-goal");
    var empty = $("current-goal-empty");
    if (!card) return;

    var keys = ["calories", "protein", "carbs", "fat", "fiber", "sugar", "sodium"];

    if (!goal) {
      keys.forEach(function (key) {
        setText("current-goal-" + key, "—");
      });
      setText("current-goal-dates", "");
      var periodWrap = $("current-goal-period");
      if (periodWrap) periodWrap.hidden = true;
      if (loadError) {
        setText("current-goal-name", "No pudimos cargar tu objetivo en este momento. Recarga la página para reintentar.");
        if (empty) empty.hidden = true;
      } else {
        setText("current-goal-name", "Sin objetivo activo");
        if (empty) empty.hidden = false;
      }
      return;
    }

    setText("current-goal-calories", formatNum(goal.calories));
    setText("current-goal-protein", formatNum(goal.protein));
    setText("current-goal-carbs", formatNum(goal.carbohydrates));
    setText("current-goal-fat", formatNum(goal.fat));
    setText("current-goal-fiber", formatNum(goal.fiber));
    setText("current-goal-sugar", formatNum(goal.sugar));
    setText("current-goal-sodium", formatNum(goal.sodium));
    setText(
      "current-goal-dates",
      "Vigencia: " + (dateKeyFromValue(goal.start_date) || "—") + " a " + (dateKeyFromValue(goal.end_date) || "—")
    );
    setText("current-goal-name", KoraApi.goalLabel(goal));
    renderGoalPeriod(goal);
    if (empty) empty.hidden = true;

    // Si el backend solo mandó el id del tipo, resolvemos el nombre sin bloquear lo demás.
    var resolved = await resolveGoalName(goal);
    setText("current-goal-name", resolved);
  }

  async function fetchConsumptions(userId, from, to) {
    if (!userId) {
      console.warn("[main-panel] user_id ausente; no se pueden listar consumos.");
      return [];
    }

    var all = [];
    var page = 1;
    var pageSize = 100;

    while (page <= 20) {
      var params = {
        user_id: userId,
        page_size: pageSize,
        page: page,
        ordering: "-consumed_at"
      };
      if (from) params.start_date = from;
      if (to) params.end_date = to;

      try {
        var data = await KoraApi.listConsumptions(params);
        var batch = KoraApi.asList(data);
        all = all.concat(batch);
        if (!(data && data.next) || batch.length === 0) break;
        page += 1;
      } catch (err) {
        console.warn(
          "[main-panel] consumptions página " + page + ":",
          (err && err.message) || err
        );
        if (page === 1 && (from || to)) {
          try {
            var data2 = await KoraApi.listConsumptions({
              user_id: userId,
              page_size: pageSize,
              ordering: "-consumed_at"
            });
            return KoraApi.asList(data2);
          } catch (e2) {
            console.warn(
              "[main-panel] consumptions sin filtro:",
              (e2 && e2.message) || e2
            );
            return [];
          }
        }
        break;
      }
    }
    return all;
  }

  function totalsFromItemsForDay(flatItems, dayKey) {
    var t = { calories: 0, protein: 0, carbohydrates: 0, fat: 0 };
    (flatItems || []).forEach(function (it) {
      if (dateKeyFromValue(it.when) !== dayKey) return;
      t.calories += num(it.calories);
      t.protein += num(it.protein);
      t.carbohydrates += num(it.carbohydrates);
      t.fat += num(it.fat);
    });
    return t;
  }

  function progressStatus(pct, hasGoal) {
    if (!hasGoal) {
      return {
        badge: "Sin objetivo",
        label: "Sin meta diaria configurada",
        hint: "Crea un objetivo nutricional",
        cls: "is-empty"
      };
    }
    if (pct < 80) {
      return {
        badge: "Bajo meta",
        label: pct + "% de tu meta diaria · aún puedes avanzar",
        hint: "según tu objetivo activo",
        cls: "is-low"
      };
    }
    if (pct <= 110) {
      return {
        badge: "En meta",
        label: pct + "% de tu meta diaria · buen ritmo",
        hint: "según tu objetivo activo",
        cls: "is-ok"
      };
    }
    return {
      badge: "Sobre meta",
      label: pct + "% de tu meta diaria · por encima del objetivo",
      hint: "según tu objetivo activo",
      cls: "is-over"
    };
  }

  function applyProgressToUI(
  progress,
  fallbackConsumed,
  activeGoal
) {
    // CONSUMIDO: lo que devuelve el endpoint de progreso (hoy); si viene vacío,
    // usamos lo calculado localmente a partir de los consumos de hoy.
    var apiConsumed = (progress && (progress.consumed || progress.totals)) || null;
    var consumed =
      apiConsumed && num(apiConsumed.calories) > 0
        ? apiConsumed
        : fallbackConsumed || apiConsumed || {};

    // META: el objetivo activo del usuario es la fuente de verdad; el target del
    // endpoint de progreso solo se usa si no pudimos obtener el objetivo.
    var target = {};
    if (activeGoal && num(activeGoal.calories) > 0) {
      target = activeGoal;
    } else {
      target = (progress && (progress.target || progress.goals)) || {};
    }

    var cal = num(consumed.calories);
    var calGoal = num(target.calories);
    var prot = num(consumed.protein);
    var protGoal = num(target.protein);
    var carbs = num(consumed.carbohydrates);
    var carbsGoal = num(target.carbohydrates);
    var fat = num(consumed.fat);
    var fatGoal = num(target.fat);
    var hasGoal = calGoal > 0;

    setText("calories-consumed", formatNum(cal));
    setText("calories-goal", hasGoal ? formatNum(calGoal) : "—");
    setText("protein-consumed", formatNum(prot));
    setText("protein-goal", protGoal > 0 ? formatNum(protGoal) : "—");
    setText("carbs-consumed", formatNum(carbs));
    setText("carbs-goal", carbsGoal > 0 ? formatNum(carbsGoal) : "—");
    setText("fat-consumed", formatNum(fat));
    setText("fat-goal", fatGoal > 0 ? formatNum(fatGoal) : "—");
    setText("kpi-goal-kcal", hasGoal ? formatNum(calGoal) : "—");

    var pct = hasGoal ? Math.round((cal / calGoal) * 100) : 0;

    var status = progressStatus(pct, hasGoal);

    var hintEl = $("kpi-goal-hint");
    if (hintEl) {
      if (hasGoal) {
        hintEl.textContent = status.hint;
      } else {
        hintEl.innerHTML =
          '<a href="nutritional_goal.html" class="dash-link">Crea un objetivo nutricional →</a>';
      }
    }

    setRingProgress(hasGoal ? Math.min(100, Math.max(0, pct)) : 0);
    setText("calories-progress-label", status.label);

    var badgeEl = $("today-badge");
    if (badgeEl) {
      badgeEl.textContent = status.badge;
      badgeEl.classList.remove("is-low", "is-ok", "is-over", "is-empty");
      if (status.cls) badgeEl.classList.add(status.cls);
    }

    var statusEl = $("goal-progress-status");
    if (statusEl) {
      statusEl.hidden = false;
      statusEl.classList.remove("is-low", "is-ok", "is-over", "is-empty");
      if (status.cls) statusEl.classList.add(status.cls);
      if (hasGoal) {
        statusEl.innerHTML =
          "<strong>" +
          status.badge +
          "</strong> · " +
          formatNum(cal) +
          " / " +
          formatNum(calGoal) +
          " kcal (" +
          pct +
          "%)";
      } else {
        statusEl.innerHTML =
          'Aún no tienes un objetivo activo. <a href="nutritional_goal.html" class="dash-link">Crear objetivo →</a>';
      }
    }

    var ctaEl = $("kpi-goal-cta");
    if (ctaEl) {
      ctaEl.hidden = hasGoal;
    }

    setBar("protein-bar", prot, protGoal);
    setBar("carbs-bar", carbs, carbsGoal);
    setBar("fat-bar", fat, fatGoal);
  }

  function applyConsumptionsToUI(records) {
    var flatItems = extractItemsFromConsumptions(records);

    var dateSet = new Set();
    var dayCountMap = {};
    records.forEach(function (rec) {
      var key = dateKeyFromValue(rec.consumed_at || rec.created_at);
      if (!key) return;
      dateSet.add(key);
      dayCountMap[key] = (dayCountMap[key] || 0) + 1;
    });

    var streak = computeStreak(dateSet);
    setText("kpi-streak", String(streak));
    setText(
      "kpi-streak-hint",
      streak > 0
        ? streak === 1
          ? "¡Buen comienzo!"
          : "¡Sigue así!"
        : "Empieza a registrar hoy"
    );

    var logged30 = 0;
    for (var i = 0; i < 30; i++) {
      if (dateSet.has(isoDate(daysAgo(i)))) logged30 += 1;
    }
    setText("kpi-days-logged", String(logged30));

    var kcalByDay = {};
    flatItems.forEach(function (it) {
      var key = dateKeyFromValue(it.when);
      if (!key) return;
      kcalByDay[key] = (kcalByDay[key] || 0) + num(it.calories);
    });
    var last7Keys = [];
    for (var j = 0; j < 7; j++) {
      var k = isoDate(daysAgo(j));
      if (kcalByDay[k] != null) last7Keys.push(k);
    }
    var avg = 0;
    if (last7Keys.length) {
      avg =
        last7Keys.reduce(function (s, key) {
          return s + kcalByDay[key];
        }, 0) / last7Keys.length;
    }
    setText("kpi-avg-kcal", last7Keys.length ? formatNum(avg) : "—");

    var catCounts = {};
    flatItems.forEach(function (it) {
      var c = it.category || "Sin categoría";
      catCounts[c] = (catCounts[c] || 0) + 1;
    });
    renderCategoryChart(catCounts);
    renderActivityChart(dayCountMap, 14);
    renderStreakStrip(dateSet, 14);

    flatItems.sort(function (a, b) {
      return String(b.when || "").localeCompare(String(a.when || ""));
    });
    renderRecentFeed(flatItems);

    return flatItems;
  }
  async function loadMainPanel() {
    if (!$("kpi-streak") && !$("cal-ring")) return;

    var ready = false;
    try {
      ready = await ensureReady();
    } catch (e) {
      console.error("[main-panel] auth:", e);
      document.documentElement.style.visibility = "visible";
      setText("today-badge", "Error de sesión");
      return;
    }
    if (!ready) return;

    setText("dash-user-name", resolveUserName());
    setText("dash-date", greetingDateLabel());
    await waitForChart(3000);

    var userId = resolveUserId();
    if (!userId) {
      console.error("[main-panel] No hay user_id en sesión.");
      setText("today-badge", "Sesión incompleta");
      return;
    }

    var today = isoDate(new Date());
    var from30 = isoDate(daysAgo(29));
    setText("today-badge", "Cargando…");


    // Objetivo y progreso se piden de inmediato y en paralelo con el catálogo y los consumos.
    var goalTask = fetchActiveNutritionalGoal();
    var progressTask = fetchTodayProgress(today);
    var catalogTask = loadCatalog();
    var recordsTask = fetchConsumptions(userId, from30, today);

    // 1) La tarjeta del objetivo se pinta en cuanto llega, sin esperar al resto.
    var goalResult = await goalTask;
    var activeGoal = goalResult.goal;
    renderCurrentGoal(activeGoal, goalResult.error);

    // 2) Consumos y gráficas
    await catalogTask;
    var records = await recordsTask;
    var flatItems = applyConsumptionsToUI(records);

    // 3) Avance de hoy contra el objetivo activo
    var progress = await progressTask;
    applyProgressToUI(
      progress,
      totalsFromItemsForDay(flatItems, today),
      activeGoal
    );
  }

  function boot() {
    if (global.__KORA_MAIN_PANEL_BOOTED__) return;
    global.__KORA_MAIN_PANEL_BOOTED__ = true;
    loadMainPanel().catch(function (err) {
      console.error("[main-panel] load failed:", err);
      setText("today-badge", "Error al cargar");
      document.documentElement.style.visibility = "visible";
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }

  // Al volver desde nutritional_goal.html (botón atrás / bfcache) refrescamos los datos.
  window.addEventListener("pageshow", function (ev) {
    if (ev.persisted && global.KoraMainPanel) global.KoraMainPanel.reload();
  });

  global.KoraMainPanel = {
    reload: function () {
      global.__KORA_MAIN_PANEL_BOOTED__ = false;
      catalogPromise = null;
      boot();
    },
    load: loadMainPanel,
    computeStreak: computeStreak
  };
})(window);
