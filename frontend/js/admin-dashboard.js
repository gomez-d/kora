/**
 * Kora Admin Dashboard — indicadores reales desde Identity + Business.
 * Depende de: kora-config.js, kora-api.js, kora-session.js
 */
(function () {
  "use strict";

  var api = window.KoraApi;

  function setText(id, value) {
    var el = document.getElementById(id);
    if (el) el.textContent = value != null && value !== "" ? String(value) : "—";
  }

  function setActivity(items) {
    var list = document.getElementById("recent-activity");
    if (!list) return;
    list.innerHTML = "";
    if (!items || !items.length) {
      list.innerHTML =
        '<li><span class="admin-activity-list__text">No hay actividad reciente disponible desde el backend.</span></li>';
      return;
    }
    items.forEach(function (item) {
      var li = document.createElement("li");
      li.innerHTML =
        '<span class="admin-activity-list__time">' +
        (item.time || "") +
        '</span><span class="admin-activity-list__text">' +
        (item.text || "") +
        "</span>";
      list.appendChild(li);
    });
  }

  async function loadStats() {
    if (!api) return;

    setText("kpi-foods", "…");
    setText("kpi-users", "…");
    setText("kpi-users-active", "…");
    setText("kpi-audit", "—");

    var activity = [];

    try {
      var usersData = await api.listUsers().catch(function () {
        return null;
      });
      var users = api.asList(usersData);
      setText("kpi-users", users.length);
      setText("kpi-users-active", users.length);

      if (users.length) {
        activity.push({
          time: "Ahora",
          text:
            "<strong>Usuarios activos consultados:</strong> " +
            users.length +
            " cuenta(s)"
        });
      }
    } catch (err) {
      console.error("admin-dashboard users", err);
      setText("kpi-users", "—");
      setText("kpi-users-active", "—");
    }

    try {
      var foodsData = await api.listFoods({ page_size: 1 }).catch(function () {
        return null;
      });
      var foodsPage = api.asPage(foodsData);
      setText("kpi-foods", foodsPage.count != null ? foodsPage.count : "—");

      if (foodsPage.count != null) {
        activity.push({
          time: "Ahora",
          text:
            "<strong>Catálogo de alimentos:</strong> " +
            foodsPage.count +
            " registro(s)"
        });
      }
    } catch (err) {
      console.error("admin-dashboard foods", err);
      setText("kpi-foods", "—");
    }

    setText("kpi-audit", "N/D");
    activity.push({
      time: "—",
      text:
        "<strong>Auditoría:</strong> consulta de eventos no expuesta públicamente en el Gateway."
    });

    setActivity(activity);

    var updated = document.getElementById("stat-last-updated");
    if (updated) {
      updated.textContent = new Date().toLocaleString("es");
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    if (window.KoraSession && KoraSession.requireAuth) {
      KoraSession.requireAuth().then(function (ok) {
        if (ok) loadStats();
      });
    } else {
      loadStats();
    }
  });

  window.KoraAdminDashboard = { loadStats: loadStats };
})();
