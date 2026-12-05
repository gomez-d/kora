/**
 * Kora Admin Foods — CRUD de catálogo de alimentos.
 * Backend: Business /api/business/foods/ y /api/business/food-categories/
 * Depende de: kora-config.js, kora-api.js, kora-session.js, kora-alerts.js
 */
(function () {
  "use strict";

  var api = window.KoraApi;
  var modal = document.getElementById("food-form-modal");
  var form = document.getElementById("food-form");
  var tbody = document.getElementById("foods-tbody");
  var openButton = document.getElementById("btn-open-food-form");
  var categorySelect = document.getElementById("food-category");
  var formTitle = document.getElementById("food-form-title");
  var editingId = null;

  if (!api) {
    console.error("KoraApi no está cargado.");
    return;
  }
  if (!tbody) {
    console.error("admin-foods: #foods-tbody no encontrado");
    return;
  }

  var foods = [];
  var categories = [];

  function normalizeList(data) {
    if (!data) return [];
    if (Array.isArray(data)) return data;
    if (Array.isArray(data.results)) return data.results;
    if (Array.isArray(data.data)) return data.data;
    return [];
  }

  function getNutrient(food, type) {
    var list = food.nutrients || [];
    var n = list.find(function (item) {
      return (item.nutrient_type || item.name || "").toUpperCase() === type;
    });
    return n ? Number(n.amount) : 0;
  }

  function showError(error) {
    var message = (error && error.message) || "No se pudo completar la operación.";
    if (window.KoraAlerts) {
      window.KoraAlerts.error(message);
    } else {
      console.error(message);
      alert(message);
    }
  }

  function showSuccess(msg) {
    if (window.KoraAlerts) {
      window.KoraAlerts.success(msg);
    }
  }

  function openModal(isEdit) {
    if (!modal || !form) return;
    if (!isEdit) {
      form.reset();
      editingId = null;
      if (formTitle) formTitle.textContent = "Registrar alimento";
    }
    modal.hidden = false;
    modal.classList.add("is-open");
  }

  function closeModal() {
    if (!modal) return;
    modal.classList.remove("is-open");
    window.setTimeout(function () {
      modal.hidden = true;
    }, 200);
    editingId = null;
  }

  async function loadCategories() {
    if (!categorySelect) return;
    categorySelect.innerHTML = '<option value="">Cargando categorías...</option>';
    try {
      categories = normalizeList(await api.listFoodCategories());
      categorySelect.innerHTML =
        '<option value="">Seleccionar categoría...</option>';
      categories.forEach(function (category) {
        var option = document.createElement("option");
        option.value = category.id;
        option.textContent = category.name;
        categorySelect.appendChild(option);
      });
      // También llenar filtro de categoría de la tabla
      var filterCat = document.getElementById("food-filter-category");
      if (filterCat) {
        var current = filterCat.value;
        filterCat.innerHTML = '<option value="">Todas las categorías</option>';
        categories.forEach(function (c) {
          var o = document.createElement("option");
          o.value = c.name || "";
          o.textContent = c.name;
          filterCat.appendChild(o);
        });
        if (current) filterCat.value = current;
      }
    } catch (error) {
      categorySelect.innerHTML =
        '<option value="">Error al cargar categorías</option>';
      showError(error);
    }
  }

  function renderFoods() {
    var queryEl = document.getElementById("food-search");
    var query = (queryEl && queryEl.value ? queryEl.value : "").trim().toLowerCase();
    var categoryFilterEl = document.getElementById("food-filter-category");
    var categoryFilter =
      categoryFilterEl && categoryFilterEl.value ? categoryFilterEl.value : "";

    tbody.innerHTML = "";

    var filtered = foods.filter(function (food) {
      var nameMatches = (food.name || "").toLowerCase().indexOf(query) !== -1;
      var catName =
        (food.category && food.category.name) ||
        food.category_name ||
        "";
      var categoryMatches =
        !categoryFilter ||
        catName.toLowerCase() === categoryFilter.toLowerCase();
      return nameMatches && categoryMatches;
    });

    if (!filtered.length) {
      var row = document.createElement("tr");
      var cell = document.createElement("td");
      cell.colSpan = 9;
      cell.textContent = "No se encontraron alimentos.";
      row.appendChild(cell);
      tbody.appendChild(row);
      return;
    }

    filtered.forEach(function (food) {
      var row = document.createElement("tr");
      row.setAttribute("data-id", food.id);

      var catName =
        (food.category && food.category.name) ||
        food.category_name ||
        "Sin categoría";

      var values = [
        food.name || "—",
        catName,
        (food.serving_size != null ? food.serving_size : "—") +
          " " +
          (food.serving_unit || ""),
        getNutrient(food, "CALORIES") + " kcal",
        getNutrient(food, "PROTEIN") + " g",
        getNutrient(food, "CARBOHYDRATES") + " g",
        getNutrient(food, "FAT") + " g"
      ];

      values.forEach(function (value) {
        var cell = document.createElement("td");
        cell.textContent = value;
        row.appendChild(cell);
      });

      var statusCell = document.createElement("td");
      statusCell.textContent = "Activo";
      row.appendChild(statusCell);

      var actionsCell = document.createElement("td");
      actionsCell.className = "actions";

      var viewBtn = document.createElement("button");
      viewBtn.type = "button";
      viewBtn.className = "admin-btn admin-btn--ghost admin-btn--sm";
      viewBtn.textContent = "Ver";
      viewBtn.addEventListener("click", function () {
        openFoodDetail(food.id);
      });

      var editBtn = document.createElement("button");
      editBtn.type = "button";
      editBtn.className = "admin-btn admin-btn--secondary admin-btn--sm";
      editBtn.textContent = "Editar";
      editBtn.addEventListener("click", function () {
        fillFormForEdit(food);
      });

      var delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "admin-btn admin-btn--danger admin-btn--sm";
      delBtn.textContent = "Eliminar";
      delBtn.addEventListener("click", function () {
        deleteFood(food.id, food.name);
      });

      actionsCell.appendChild(viewBtn);
      actionsCell.appendChild(document.createTextNode(" "));
      actionsCell.appendChild(editBtn);
      actionsCell.appendChild(document.createTextNode(" "));
      actionsCell.appendChild(delBtn);
      row.appendChild(actionsCell);
      tbody.appendChild(row);
    });
  }

  async function loadFoods() {
    try {
      // Pedir página grande o todas si el backend pagina
      var data = await api.listFoods({ page_size: 200 });
      var page = api.asPage(data);
      foods = page.results || normalizeList(data);
      // Si hay más páginas, intentar cargar el resto (best-effort)
      if (page.next && foods.length < (page.count || 0)) {
        try {
          var more = await api.listFoods({ page_size: page.count || 500 });
          foods = api.asPage(more).results || foods;
        } catch (e) {}
      }
      renderFoods();
    } catch (error) {
      showError(error);
      tbody.innerHTML =
        '<tr><td colspan="9">Error al cargar alimentos. Verifica permisos (foods.read).</td></tr>';
    }
  }

  function setField(id, value) {
    var el = document.getElementById(id);
    if (el) el.value = value != null ? value : "";
  }

  function fillFormForEdit(food) {
    if (!form) return;
    editingId = food.id;
    if (formTitle) formTitle.textContent = "Editar alimento";
    setField("food-name", food.name);
    setField("food-description", food.description);
    setField("food-portion-size", food.serving_size);
    setField("food-portion-unit", food.serving_unit);
    if (categorySelect) {
      var catId =
        (food.category && food.category.id) || food.category_id || "";
      categorySelect.value = catId;
    }
    setField("food-calories", getNutrient(food, "CALORIES"));
    setField("food-protein", getNutrient(food, "PROTEIN"));
    setField("food-carbs", getNutrient(food, "CARBOHYDRATES"));
    setField("food-fat", getNutrient(food, "FAT"));
    setField("food-fiber", getNutrient(food, "FIBER"));
    setField("food-sugar", getNutrient(food, "SUGAR"));
    setField("food-sodium", getNutrient(food, "SODIUM"));
    openModal(true);
  }

  function buildNutrients() {
    return [
      {
        nutrient_type: "CALORIES",
        amount: Number(document.getElementById("food-calories").value) || 0,
        unit: "KCAL"
      },
      {
        nutrient_type: "PROTEIN",
        amount: Number(document.getElementById("food-protein").value) || 0,
        unit: "G"
      },
      {
        nutrient_type: "CARBOHYDRATES",
        amount: Number(document.getElementById("food-carbs").value) || 0,
        unit: "G"
      },
      {
        nutrient_type: "FAT",
        amount: Number(document.getElementById("food-fat").value) || 0,
        unit: "G"
      },
      {
        nutrient_type: "FIBER",
        amount: Number(document.getElementById("food-fiber").value) || 0,
        unit: "G"
      },
      {
        nutrient_type: "SUGAR",
        amount: Number(document.getElementById("food-sugar").value) || 0,
        unit: "G"
      },
      {
        nutrient_type: "SODIUM",
        amount: Number(document.getElementById("food-sodium").value) || 0,
        unit: "MG"
      }
    ];
  }

  async function openFoodDetail(foodId) {
    try {
      var food = await api.getFood(foodId);
      var nutrients = (food.nutrients || [])
        .map(function (n) {
          return (
            (n.nutrient_type || n.name) +
            ": " +
            n.amount +
            (n.unit || "")
          );
        })
        .join("\n") || "Sin nutrientes";
      var cat =
        (food.category && food.category.name) ||
        food.category_name ||
        "—";
      var msg =
        "Nombre: " +
        (food.name || "—") +
        "\nCategoría: " +
        cat +
        "\nDescripción: " +
        (food.description || "—") +
        "\nPorción: " +
        food.serving_size +
        " " +
        (food.serving_unit || "") +
        "\n\nNutrientes:\n" +
        nutrients;
      if (window.KoraAlerts) {
        window.KoraAlerts.info
          ? window.KoraAlerts.info(msg)
          : window.KoraAlerts.success(msg);
      } else {
        alert(msg);
      }
    } catch (error) {
      showError(error);
    }
  }

  async function deleteFood(foodId, name) {
    if (
      !confirm(
        '¿Eliminar el alimento "' +
          (name || foodId) +
          '"? Si el backend no permite borrado físico puede fallar.'
      )
    ) {
      return;
    }
    try {
      await api.deleteFood(foodId);
      showSuccess("Alimento eliminado.");
      await loadFoods();
    } catch (error) {
      showError(error);
    }
  }

  if (form) {
    form.addEventListener("submit", async function (event) {
      event.preventDefault();
      if (!form.reportValidity()) return;

      var name = (document.getElementById("food-name").value || "").trim();
      var description = (
        document.getElementById("food-description").value || ""
      ).trim();
      var servingSize = Number(
        document.getElementById("food-portion-size").value
      );

      if (!name || servingSize <= 0) {
        showError({
          message: "Completa nombre y tamaño de porción correctamente."
        });
        return;
      }
      if (!categorySelect || !categorySelect.value) {
        showError({ message: "Selecciona una categoría." });
        return;
      }

      var submitButton = form.querySelector('[type="submit"]');
      if (submitButton) submitButton.disabled = true;

      var payload = {
        category_id: categorySelect.value,
        name: name,
        description: description || name,
        serving_size: servingSize,
        serving_unit:
          (document.getElementById("food-portion-unit") &&
            document.getElementById("food-portion-unit").value) ||
          "g",
        nutrients: buildNutrients()
      };

      try {
        if (editingId) {
          await api.updateFood(editingId, payload);
          showSuccess("Alimento actualizado correctamente.");
        } else {
          await api.createFood(payload);
          showSuccess("Alimento registrado correctamente.");
        }
        closeModal();
        await loadFoods();
      } catch (error) {
        showError(error);
      } finally {
        if (submitButton) submitButton.disabled = false;
      }
    });
  }

  if (openButton) {
    openButton.addEventListener("click", function () {
      openModal(false);
    });
  }

  if (modal) {
    modal.querySelectorAll("[data-close-modal]").forEach(function (element) {
      element.addEventListener("click", closeModal);
    });
  }

  ["food-search", "food-filter-category"].forEach(function (id) {
    var element = document.getElementById(id);
    if (element) {
      element.addEventListener("input", renderFoods);
      element.addEventListener("change", renderFoods);
    }
  });

  var statusFilter = document.getElementById("food-filter-status");
  if (statusFilter) {
    statusFilter.disabled = true;
    statusFilter.title =
      "El backend no expone estado activo/inactivo para alimentos.";
  }

  function boot() {
    Promise.all([loadCategories(), loadFoods()]);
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

  window.KoraAdminFoods = {
    loadFoods: loadFoods,
    loadCategories: loadCategories
  };
})();
