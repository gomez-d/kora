/**
 * Kora Admin Roles & Permissions
 * Backend: Identity RBAC /api/identity/rbac/roles/, permissions/, role-permissions/
 */
(function () {
  "use strict";

  var api = window.KoraApi;
  var rolesListEl = document.getElementById("roles-list");
  var permissionsListEl = document.getElementById("permissions-list");
  var roleDetailEl = document.getElementById("role-detail-panel");
  var msgEl = document.getElementById("admin-roles-message");

  if (!api) {
    console.warn("admin-roles.js: KoraApi missing");
    return;
  }

  function showMsg(text, isError) {
    if (!msgEl) return;
    msgEl.textContent = text || "";
    msgEl.style.color = isError ? "#c0392b" : "#2e7d32";
  }

  async function loadRoles() {
    if (!rolesListEl) return;
    rolesListEl.innerHTML = "<li>Cargando…</li>";
    try {
      var data = await api.listRoles();
      var roles = api.asList(data);
      if (!roles.length) {
        rolesListEl.innerHTML = "<li>No hay roles definidos.</li>";
        return;
      }
      rolesListEl.innerHTML = "";
      roles.forEach(function (r) {
        var li = document.createElement("li");
        var btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn-select-role admin-btn admin-btn--ghost";
        btn.setAttribute("data-id", r.id || r.role_id || "");
        btn.textContent = r.name || r.code || r.id;
        btn.addEventListener("click", function () {
          showRoleDetail(r);
        });
        li.appendChild(btn);
        rolesListEl.appendChild(li);
      });
    } catch (err) {
      showMsg(err.message || "Error al cargar roles", true);
      rolesListEl.innerHTML = "<li>Error (¿permiso rbac?)</li>";
    }
  }

  async function loadPermissions() {
    if (!permissionsListEl) return;
    permissionsListEl.innerHTML = "<li>Cargando…</li>";
    try {
      var data = await api.listPermissions();
      var perms = api.asList(data);
      if (!perms.length) {
        permissionsListEl.innerHTML = "<li>No hay permisos definidos.</li>";
        return;
      }
      permissionsListEl.innerHTML = "";
      perms.forEach(function (p) {
        var li = document.createElement("li");
        li.textContent =
          (p.code || p.name || p.id) +
          (p.description ? " — " + p.description : "");
        permissionsListEl.appendChild(li);
      });
    } catch (err) {
      showMsg(err.message || "Error al cargar permisos", true);
      permissionsListEl.innerHTML = "<li>Error</li>";
    }
  }

  async function showRoleDetail(role) {
    if (!roleDetailEl) return;
    var id = role.id || role.role_id;
    roleDetailEl.innerHTML = "<p>Cargando permisos del rol…</p>";
    try {
      var data = await api
        .listRolePermissions({ role: id })
        .catch(function () {
          return [];
        });
      var list = api.asList(data);
      var html =
        "<h3>" +
        (role.name || role.code || id) +
        "</h3>" +
        "<p>" +
        (role.description || "") +
        "</p>" +
        "<h4>Permisos asignados</h4><ul>";
      if (!list.length) {
        html += "<li>Sin permisos listados o endpoint no disponible.</li>";
      } else {
        list.forEach(function (rp) {
          html +=
            "<li>" +
            (rp.permission_code ||
              rp.permission_name ||
              rp.name ||
              rp.code ||
              JSON.stringify(rp)) +
            "</li>";
        });
      }
      html += "</ul>";
      roleDetailEl.innerHTML = html;
    } catch (err) {
      roleDetailEl.innerHTML =
        "<p class='error'>" + (err.message || "Error") + "</p>";
    }
  }

  function boot() {
    loadRoles();
    loadPermissions();
  }

  document.addEventListener("DOMContentLoaded", function () {
    if (window.KoraSession && KoraSession.requireAuth) {
      KoraSession.requireAuth().then(function (ok) {
        if (ok) boot();
      });
    } else {
      boot();
    }
  });

  if (document.readyState !== "loading") {
    if (window.KoraSession && KoraSession.requireAuth) {
      KoraSession.requireAuth().then(function (ok) {
        if (ok) boot();
      });
    } else {
      boot();
    }
  }

  window.KoraAdminRoles = {
    loadRoles: loadRoles,
    loadPermissions: loadPermissions
  };
})();
