
(function () {
  "use strict";

  var tbody = document.getElementById("audit-tbody");
  var msgEl = document.getElementById("admin-audit-message");
  var filterForm = document.getElementById("audit-filter-form");

  function showMsg(text, isError) {
    if (!msgEl) return;
    msgEl.textContent = text || "";
    msgEl.style.color = isError ? "#c0392b" : "#2e7d32";
    msgEl.hidden = !text;
  }

  function loadAudit() {
    if (!tbody) return;
    showMsg(
      "La consulta administrativa de auditoría no está expuesta en el API Gateway. " +
        "Los eventos se escriben internamente en svc-unstructured-data " +
        "(POST /api/documents/identity-events/ y colección logs), " +
        "pero no existe proxy autorizado Frontend → Gateway → Unstructured para listarlos.",
      true
    );
    tbody.innerHTML =
      '<tr><td colspan="6">' +
      "Endpoint de consulta de auditoría pendiente. " +
      "Arquitectura actual: solo escritura interna desde Identity/Gateway. " +
      "No se muestran datos de ejemplo." +
      "</td></tr>";
  }

  if (filterForm) {
    filterForm.addEventListener("submit", function (e) {
      e.preventDefault();
      loadAudit();
    });
  }

  function boot() {
    loadAudit();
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

  window.KoraAdminAudit = { loadAudit: loadAudit };
})();
