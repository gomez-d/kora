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

  
  function initFoodIntakePage() {
    var form = document.getElementById("form-registro-consumo");
    if (!form || !window.KoraApi) return;

    
    var foodIdInput = document.getElementById("alimento-food-id");
    if (!foodIdInput) {
      foodIdInput = document.createElement("input");
      foodIdInput.type = "hidden";
      foodIdInput.id = "alimento-food-id";
      form.appendChild(foodIdInput);
    }

    
    try {
      var params = new URLSearchParams(window.location.search);
      if (params.get("food_id")) foodIdInput.value = params.get("food_id");
      if (params.get("name")) {
        var nameInput = document.getElementById("alimento-nombre");
        if (nameInput && !nameInput.value) nameInput.value = decodeURIComponent(params.get("name"));
      }
    } catch (e) {}

    form.addEventListener("submit", async function (e) {
      e.preventDefault();
      var userId = getUserId();
      if (!userId) {
        alert("Sesión no válida. Inicia sesión de nuevo.");
        return;
      }

      var nameInput = document.getElementById("alimento-nombre");
      var qtyInput = document.getElementById("alimento-cantidad");
      var fechaInput = document.getElementById("alimento-fecha");
      var horaInput = document.getElementById("alimento-hora");
      var notesInput = document.getElementById("alimento-notas");
      var submitBtn = form.querySelector('[type="submit"]') ||
        document.querySelector('button[form="form-registro-consumo"]');

      var foodName = (nameInput && nameInput.value || "").trim();
      var quantity = parseFloat(qtyInput && qtyInput.value);
      if (!foodName || !quantity || quantity <= 0) {
        alert("Indica un alimento y una cantidad válida.");
        return;
      }

      if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.textContent = "Registrando…";
      }

      try {
        var foodId = foodIdInput.value || null;
        if (!foodId) {
          var found = await KoraApi.findFoodByName(foodName);
          if (!found || !found.id) {
            throw new Error(
              'No se encontró "' + foodName + '" en el catálogo. Elígelo desde Catálogo o créalo como admin.'
            );
          }
          foodId = found.id;
          foodIdInput.value = foodId;
        }

        var dateStr = (fechaInput && fechaInput.value) || new Date().toISOString().slice(0, 10);
        var timeStr = (horaInput && horaInput.value) || "12:00";
        var consumedAt = new Date(dateStr + "T" + timeStr + ":00");
        if (isNaN(consumedAt.getTime())) consumedAt = new Date();

        var payload = {
          user_id: userId,
          consumed_at: consumedAt.toISOString(),
          notes: (notesInput && notesInput.value) || "",
          consumption_items: [
            { food_id: foodId, quantity: quantity }
          ]
        };

        
        try {
          var rid = sessionStorage.getItem("kora_last_confirmed_recognition");
          if (rid && window.KoraVision && KoraVision.isConfirmed && KoraVision.isConfirmed()) {
            payload.recognition_request_id = rid;
          }
        } catch (err) {}

        await KoraApi.createConsumption(payload);

        if (window.KoraAlerts && KoraAlerts.success) {
          KoraAlerts.success("Consumo registrado correctamente.");
        } else {
          alert("Consumo registrado correctamente.");
        }

        form.reset();
        foodIdInput.value = "";
        
        if (fechaInput) fechaInput.value = new Date().toISOString().slice(0, 10);
        if (horaInput) horaInput.value = new Date().toTimeString().slice(0, 5);
      } catch (err) {
        alert(err.message || "No se pudo registrar el consumo.");
      } finally {
        if (submitBtn) {
          submitBtn.disabled = false;
          submitBtn.textContent = "Registrar consumo";
        }
      }
    });
  }

  
  async function initFoodIntakeHistoryPage() {
    var tbody = document.querySelector("#history-table tbody") ||
      document.getElementById("history-tbody");
    var cards = document.getElementById("history-cards");
    var emptyEl = document.getElementById("history-empty");
    if (!window.KoraApi) return;
    if (!tbody && !cards) return;

    var userId = getUserId();
    if (!userId) return;

    function formatNum(n) {
      if (n == null || n === "") return "—";
      var x = Number(n);
      return isNaN(x) ? "—" : (Math.round(x * 10) / 10);
    }

    function escapeHtml(s) {
      return String(s || "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }

    try {
      var data = await KoraApi.listConsumptions({
        user_id: userId,
        ordering: "-consumed_at"
      });
      var records = KoraApi.asList(data);

      
      var rows = [];
      records.forEach(function (rec) {
        var items = rec.consumption_items || rec.items || [];
        if (!items.length) {
          rows.push({
            date: (rec.consumed_at || "").slice(0, 10),
            time: (rec.consumed_at || "").slice(11, 16),
            food_name: "(sin ítems)",
            quantity: "—",
            unit: "",
            calories: null,
            protein: null,
            carbohydrates: null,
            fat: null,
            raw: rec
          });
          return;
        }
        items.forEach(function (it) {
          var food = it.food || {};
          rows.push({
            date: (rec.consumed_at || "").slice(0, 10),
            time: (rec.consumed_at || "").slice(11, 16),
            food_name: food.name || it.food_name || "Alimento",
            quantity: it.quantity,
            unit: (food.serving_unit || it.unit || "g"),
            calories: it.calories,
            protein: it.protein,
            carbohydrates: it.carbohydrates,
            fat: it.fat,
            raw: rec
          });
        });
      });

      if (tbody) tbody.innerHTML = "";
      if (cards) cards.innerHTML = "";

      if (!rows.length) {
        if (emptyEl) emptyEl.style.display = "block";
        return;
      }
      if (emptyEl) emptyEl.style.display = "none";

      rows.forEach(function (item) {
        if (tbody) {
          var tr = document.createElement("tr");
          tr.innerHTML =
            "<td>" + escapeHtml(item.date + " " + item.time) + "</td>" +
            "<td>" + escapeHtml(item.food_name) + "</td>" +
            "<td>" + escapeHtml(item.quantity + " " + item.unit) + "</td>" +
            "<td>" + formatNum(item.calories) + "</td>" +
            "<td>" + formatNum(item.protein) + "</td>" +
            "<td>" + formatNum(item.carbohydrates) + "</td>" +
            "<td>" + formatNum(item.fat) + "</td>";
          tbody.appendChild(tr);
        }
        if (cards) {
          var card = document.createElement("article");
          card.className = "s-history__card";
          card.innerHTML =
            "<div class=\"s-history__card-header\">" +
            "<strong>" + escapeHtml(item.food_name) + "</strong>" +
            "<span>" + escapeHtml(item.date + " · " + item.time) + "</span></div>" +
            "<div class=\"s-history__card-body\">" +
            "<span>" + escapeHtml(item.quantity + " " + item.unit) + "</span>" +
            "<span>" + formatNum(item.calories) + " kcal</span>" +
            "<span>P " + formatNum(item.protein) + " · C " + formatNum(item.carbohydrates) +
            " · G " + formatNum(item.fat) + "</span></div>";
          cards.appendChild(card);
        }
      });
    } catch (err) {
      if (emptyEl) {
        emptyEl.style.display = "block";
        emptyEl.textContent = err.message || "No se pudo cargar el historial.";
      }
    }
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
      return d.toISOString().slice(0, 10);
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

  
  document.addEventListener("DOMContentLoaded", function () {
    initNutritionalProfilePage();
    initFoodIntakePage();
    initFoodIntakeHistoryPage();
    initNutritionalSummaryPage();
    initAccountSettingsPage();
  });
})();
