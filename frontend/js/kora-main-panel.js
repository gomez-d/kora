/**
 * kora-main-panel.js
 * Dashboard (main_panel.html) con datos reales del backend Business.
 *
 * Contrato backend:
 * - GET /consumptions/?user_id=<UUID> (obligatorio)
 *   opcionales: start_date, end_date, ordering, page_size (máx 100)
 * - Historial: consumption_items[].food es STRING (nombre), sin categoría
 * - GET /foods/ incluye category { id, name, ... } → se usa para enriquecer
 * - GET /nutritional-progress/?start_date=&end_date=
 *   404 sin objetivos → se calculan macros del día desde consumos
 */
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

  // ---------------------------------------------------------------------------
  // Usuario / auth
  // ---------------------------------------------------------------------------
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

  // ---------------------------------------------------------------------------
  // Catálogo (para resolver categoría cuando el historial solo trae el nombre)
  // ---------------------------------------------------------------------------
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
    // Compartido con otras páginas si hace falta
    global.KoraNutritionCatalog = catalogById;
    global.KoraNutritionCatalogByName = catalogByName;
  }

  async function loadCatalog() {
    if (catalogPromise) return catalogPromise;

    // Reutilizar catálogo ya publicado (p. ej. tras visitar registro)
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
    // 1) Campos directos del item
    if (it.category_name) return it.category_name;
    if (typeof it.category === "string" && it.category) return it.category;
    if (it.category && it.category.name) return it.category.name;

    // 2) food como objeto embebido
    if (it.food && typeof it.food === "object") {
      var fromObj = categoryFromFood(it.food);
      if (fromObj) return fromObj;
      if (it.food.id && catalogById[it.food.id]) {
        fromObj = categoryFromFood(catalogById[it.food.id]);
        if (fromObj) return fromObj;
      }
    }

    // 3) food_id
    if (it.food_id && catalogById[it.food_id]) {
      var fromId = categoryFromFood(catalogById[it.food_id]);
      if (fromId) return fromId;
    }

    // 4) Nombre (historial: food es string)
    var key = normText(foodName);
    if (key && catalogByName[key]) {
      var fromName = categoryFromFood(catalogByName[key]);
      if (fromName) return fromName;
    }

    return "Sin categoría";
  }

  // ---------------------------------------------------------------------------
  // Parseo consumos
  // ---------------------------------------------------------------------------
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

  // ---------------------------------------------------------------------------
  // UI
  // ---------------------------------------------------------------------------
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

  // ---------------------------------------------------------------------------
  // API
  // ---------------------------------------------------------------------------
  async function fetchTodayProgress(today) {
    try {
      return await KoraApi.getNutritionalProgress({
        start_date: today,
        end_date: today
      });
    } catch (err) {
      var status = err && err.status;
      var msg = (err && err.message) || "";
      if (status === 404 || /goals were found|profile not found/i.test(msg)) {
        console.info(
          "[main-panel] Sin objetivo/perfil para el periodo; se usarán solo consumos."
        );
        return null;
      }
      console.warn("[main-panel] progress:", msg || err);
      return null;
    }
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

  function applyProgressToUI(progress, fallbackConsumed) {
    var consumed =
      (progress && (progress.consumed || progress.totals)) ||
      fallbackConsumed ||
      {};
    var target = (progress && (progress.target || progress.goals)) || {};

    var pctFromApi = null;
    if (progress && progress.progress && progress.progress.calories) {
      pctFromApi = num(progress.progress.calories.percentage);
    }

    var cal = num(consumed.calories);
    var calGoal = num(target.calories);
    var prot = num(consumed.protein);
    var protGoal = num(target.protein);
    var carbs = num(consumed.carbohydrates);
    var carbsGoal = num(target.carbohydrates);
    var fat = num(consumed.fat);
    var fatGoal = num(target.fat);

    setText("calories-consumed", formatNum(cal));
    setText("calories-goal", calGoal > 0 ? formatNum(calGoal) : "—");
    setText("protein-consumed", formatNum(prot));
    setText("protein-goal", protGoal > 0 ? formatNum(protGoal) : "—");
    setText("carbs-consumed", formatNum(carbs));
    setText("carbs-goal", carbsGoal > 0 ? formatNum(carbsGoal) : "—");
    setText("fat-consumed", formatNum(fat));
    setText("fat-goal", fatGoal > 0 ? formatNum(fatGoal) : "—");
    setText("kpi-goal-kcal", calGoal > 0 ? formatNum(calGoal) : "—");
    setText(
      "kpi-goal-hint",
      calGoal > 0 ? "según tu objetivo activo" : "Crea un objetivo nutricional"
    );

    var pct =
      pctFromApi != null && !isNaN(pctFromApi) && pctFromApi > 0
        ? Math.min(100, Math.round(pctFromApi))
        : calGoal > 0
          ? Math.min(100, Math.round((cal / calGoal) * 100))
          : 0;

    setRingProgress(pct);
    setText(
      "calories-progress-label",
      calGoal > 0 ? pct + "% de tu meta diaria" : "Sin meta diaria configurada"
    );
    setText("today-badge", cal > 0 ? "En curso" : "Sin registros");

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

  // ---------------------------------------------------------------------------
  // Boot
  // ---------------------------------------------------------------------------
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

    // Catálogo en paralelo con consumos (necesario para categorías)
    var catalogTask = loadCatalog();
    var recordsTask = fetchConsumptions(userId, from30, today);

    await catalogTask;
    var records = await recordsTask;
    var flatItems = applyConsumptionsToUI(records);

    var progress = await fetchTodayProgress(today);
    applyProgressToUI(progress, totalsFromItemsForDay(flatItems, today));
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
