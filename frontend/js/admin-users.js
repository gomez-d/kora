/**
 * Kora Admin Users — listado, búsqueda, detalle, desactivación y roles.
 * Backend: Identity /api/identity/users/users/ y /api/identity/rbac/*
 * Depende de: kora-config.js, kora-api.js, kora-session.js, kora-alerts.js
 */
(function () {
  "use strict";

  var api = window.KoraApi;
  var tbody = document.getElementById("users-tbody");
  var searchInput = document.getElementById("user-search");
  var roleFilter = document.getElementById("user-filter-role");
  var statusFilter = document.getElementById("user-filter-status");
  var detailPanel = document.getElementById("user-detail-panel");
  var msgEl = document.getElementById("admin-users-message");

  if (!api || !tbody) {
    console.warn("admin-users.js: KoraApi o #users-tbody no disponibles");
    return;
  }

  var currentUsers = [];
  var rolesCache = {};

  function showMsg(text, isError) {
    if (!msgEl) {
      if (window.KoraAlerts) {
        if (isError) KoraAlerts.error(text);
        else KoraAlerts.success(text);
      }
      return;
    }
    msgEl.textContent = text || "";
    msgEl.style.color = isError ? "#c0392b" : "#2e7d32";
    msgEl.hidden = !text;
  }

  function userIdOf(u) {
    return u.user_id || u.id || "";
  }

  function displayName(u) {
    var name = ((u.first_name || "") + " " + (u.last_name || "")).trim();
    return name || u.email || "—";
  }

  function renderUsers(list) {
    tbody.innerHTML = "";
    if (!list || !list.length) {
      tbody.innerHTML =
        '<tr><td colspan="6">No se encontraron usuarios.</td></tr>';
      return;
    }

    list.forEach(function (u) {
      var id = userIdOf(u);
      var roles = rolesCache[id] || [];
      var rolesText =
        roles
          .map(function (r) {
            return typeof r === "string"
              ? r
              : r.role_name || r.name || r.role || "";
          })
          .filter(Boolean)
          .join(", ") || "—";

      var tr = document.createElement("tr");
      tr.setAttribute("data-id", id);
      tr.innerHTML =
        "<td>" +
        displayName(u) +
        "</td>" +
        "<td>" +
        (u.email || "—") +
        "</td>" +
        "<td>" +
        rolesText +
        "</td>" +
        "<td>Activo</td>" +
        "<td>" +
        (u.date_of_birth || "—") +
        "</td>" +
        "<td class=\"actions\">" +
        '<button type="button" class="admin-btn admin-btn--ghost admin-btn--sm" data-action="detail" data-id="' +
        id +
        '">Consultar</button> ' +
        '<button type="button" class="admin-btn admin-btn--secondary admin-btn--sm" data-action="role" data-id="' +
        id +
        '">Roles</button> ' +
        '<button type="button" class="admin-btn admin-btn--danger admin-btn--sm" data-action="deactivate" data-id="' +
        id +
        '">Desactivar</button>' +
        "</td>";
      tbody.appendChild(tr);
    });
  }

  function applyClientFilters() {
    var q = (searchInput && searchInput.value ? searchInput.value : "")
      .trim()
      .toLowerCase();
    var roleVal = roleFilter && roleFilter.value ? roleFilter.value.toLowerCase() : "";
    var statusVal =
      statusFilter && statusFilter.value ? statusFilter.value.toLowerCase() : "";

    var filtered = currentUsers.filter(function (u) {
      var id = userIdOf(u);
      var name = displayName(u).toLowerCase();
      var email = (u.email || "").toLowerCase();
      var roles = (rolesCache[id] || [])
        .map(function (r) {
          return (typeof r === "string"
            ? r
            : r.role_name || r.name || r.role || ""
          ).toLowerCase();
        })
        .join(" ");

      var matchQ = !q || name.indexOf(q) !== -1 || email.indexOf(q) !== -1;
      var matchR = !roleVal || roles.indexOf(roleVal) !== -1;
      // Endpoint solo lista activos; el filtro "inactivo" no devolverá filas
      var matchS =
        !statusVal ||
        statusVal === "activo" ||
        (statusVal === "inactivo" && false);

      return matchQ && matchR && matchS;
    });

    renderUsers(filtered);
  }

  async function loadRolesForUsers(users) {
    rolesCache = {};
    await Promise.all(
      users.map(async function (u) {
        var id = userIdOf(u);
        if (!id) return;
        try {
          var data = await api.listUserRoles({ user: id });
          rolesCache[id] = api.asList(data);
        } catch (e) {
          rolesCache[id] = [];
        }
      })
    );
  }

  async function loadUsers() {
    showMsg("Cargando usuarios…");
    try {
      var data = await api.listUsers();
      currentUsers = api.asList(data);
      await loadRolesForUsers(currentUsers);
      applyClientFilters();
      showMsg(
        currentUsers.length
          ? currentUsers.length + " usuario(s) activo(s)."
          : "No hay usuarios activos."
      );
    } catch (err) {
      console.error(err);
      showMsg(err.message || "Error al cargar usuarios", true);
      if (err.status === 403) {
        showMsg(
          "No tienes permisos (users.read_any) para consultar usuarios.",
          true
        );
      }
      tbody.innerHTML =
        '<tr><td colspan="6">Error al cargar. Verifica permisos de administrador.</td></tr>';
    }
  }

  async function openUserDetail(userId) {
    if (!detailPanel) return;
    detailPanel.hidden = false;
    detailPanel.scrollIntoView({ behavior: "smooth", block: "nearest" });

    var set = function (id, val) {
      var el = document.getElementById(id);
      if (el) el.textContent = val != null && val !== "" ? String(val) : "—";
    };

    set("detail-name", "Cargando…");
    set("detail-email", "—");
    set("detail-role", "—");
    set("detail-status", "—");
    set("detail-date", "—");

    try {
      var user = await api.getUserDetail(userId);
      var rolesData = await api
        .listUserRoles({ user: userId })
        .catch(function () {
          return [];
        });
      var roles = api.asList(rolesData);
      var rolesText =
        roles
          .map(function (r) {
            return r.role_name || r.name || r.role || JSON.stringify(r);
          })
          .filter(Boolean)
          .join(", ") || "Sin roles";

      set(
        "detail-name",
        displayName(user) || ((user.first_name || "") + " " + (user.last_name || "")).trim()
      );
      set("detail-email", user.email);
      set("detail-role", rolesText);
      set("detail-status", "Activo");
      set("detail-date", user.date_of_birth || "—");

      // Panel de asignación de roles si existe contenedor extra
      var rolesBox = document.getElementById("detail-roles-actions");
      if (rolesBox) {
        rolesBox.innerHTML = "";
        var allRoles = [];
        try {
          allRoles = api.asList(await api.listRoles());
        } catch (e) {}
        if (allRoles.length) {
          var select = document.createElement("select");
          select.id = "assign-role-select";
          select.innerHTML =
            '<option value="">Asignar rol…</option>' +
            allRoles
              .map(function (r) {
                return (
                  '<option value="' +
                  (r.id || r.role_id || "") +
                  '">' +
                  (r.name || r.code || r.id) +
                  "</option>"
                );
              })
              .join("");
          var btn = document.createElement("button");
          btn.type = "button";
          btn.className = "admin-btn admin-btn--secondary admin-btn--sm";
          btn.textContent = "Asignar";
          btn.addEventListener("click", async function () {
            var roleId = select.value;
            if (!roleId) return;
            try {
              await api.assignUserRole({
                user: userId,
                role: roleId
              });
              showMsg("Rol asignado.");
              openUserDetail(userId);
              loadUsers();
            } catch (err) {
              showMsg(err.message || "No se pudo asignar el rol", true);
            }
          });
          rolesBox.appendChild(select);
          rolesBox.appendChild(btn);
        }
      }
    } catch (err) {
      set("detail-name", "Error");
      showMsg(err.message || "Error al cargar detalle", true);
    }
  }

  async function deactivateUser(userId) {
    if (!confirm("¿Desactivar este usuario? (DELETE lógico en Identity)")) return;
    try {
      // DELETE /api/identity/users/users/{id}/
      var path =
        (window.KoraConfig &&
          window.KoraConfig.endpoints &&
          window.KoraConfig.endpoints.users) ||
        "/api/identity/users/users/";
      await api.request(path + encodeURIComponent(userId) + "/", {
        method: "DELETE"
      });
      showMsg("Usuario desactivado.");
      if (detailPanel) detailPanel.hidden = true;
      loadUsers();
    } catch (err) {
      // Fallback PATCH is_active si el backend lo aceptara
      try {
        await api.updateUser(userId, { is_active: false });
        showMsg("Usuario desactivado.");
        loadUsers();
      } catch (e2) {
        showMsg(e2.message || err.message || "No se pudo desactivar", true);
      }
    }
  }

  // Eventos
  tbody.addEventListener("click", function (e) {
    var btn = e.target.closest("[data-action]");
    if (!btn) return;
    var id = btn.getAttribute("data-id");
    var action = btn.getAttribute("data-action");
    if (action === "detail" || action === "role") {
      openUserDetail(id);
    } else if (action === "deactivate") {
      deactivateUser(id);
    }
  });

  var closeBtn = document.getElementById("btn-close-detail");
  if (closeBtn) {
    closeBtn.addEventListener("click", function () {
      if (detailPanel) detailPanel.hidden = true;
    });
  }

  ["user-search", "user-filter-role", "user-filter-status"].forEach(function (
    id
  ) {
    var el = document.getElementById(id);
    if (el) {
      el.addEventListener("input", applyClientFilters);
      el.addEventListener("change", applyClientFilters);
    }
  });

  document.addEventListener("DOMContentLoaded", function () {
    if (window.KoraSession && KoraSession.requireAuth) {
      KoraSession.requireAuth().then(function (ok) {
        if (ok) loadUsers();
      });
    } else {
      loadUsers();
    }
  });

  // Si el script se carga después de DOMContentLoaded
  if (document.readyState !== "loading") {
    if (window.KoraSession && KoraSession.requireAuth) {
      KoraSession.requireAuth().then(function (ok) {
        if (ok) loadUsers();
      });
    } else {
      loadUsers();
    }
  }

  window.KoraAdminUsers = { loadUsers: loadUsers, openUserDetail: openUserDetail };
})();
