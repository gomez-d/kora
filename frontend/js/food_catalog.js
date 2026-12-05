/**
 * Kora Food Catalog – Professional plates + list view (Palmer-inspired)
 * Loads foods from API Gateway → svc-business and renders interactive plates.
 */
(function () {
  "use strict";

  var platesView = document.getElementById("plates-view");
  var listView = document.getElementById("list-view");
  var listBody = document.getElementById("list-body");
  var emptyEl = document.getElementById("catalog-empty");
  var emptyMessage = document.getElementById("catalog-empty-message");
  var loadingEl = document.getElementById("catalog-loading");
  var statusEl = document.getElementById("catalog-status");
  var searchInput = document.getElementById("catalog-search");
  var sortSelect = document.getElementById("catalog-sort");
  var btnPlates = document.getElementById("view-plates");
  var btnList = document.getElementById("view-list");

  var detailEmpty = document.getElementById("detail-empty");
  var detailContent = document.getElementById("detail-content");
  var detailPlate = document.getElementById("detail-plate");
  var detailImage = document.getElementById("detail-image");
  var detailCategory = document.getElementById("detail-category");
  var detailName = document.getElementById("detail-name");
  var detailPortion = document.getElementById("detail-portion");
  var detailDescription = document.getElementById("detail-description");
  var detailMacros = document.getElementById("detail-macros");
  var detailNutrients = document.getElementById("detail-nutrients");
  var detailRegisterBtn = document.getElementById("detail-register-btn");
  var detailCloseBtn = document.getElementById("detail-close-btn");

  var foods = [];
  var filtered = [];
  var selectedId = null;
  var currentView = "plates";

  var NUTRIENT_LABELS = {
    CALORIES: "Calorías",
    CALORIE: "Calorías",
    ENERGY: "Energía",
    KCAL: "Calorías",
    PROTEIN: "Proteína",
    PROTEINS: "Proteína",
    CARBOHYDRATES: "Carbohidratos",
    CARBOHYDRATE: "Carbohidratos",
    CARBS: "Carbohidratos",
    FAT: "Grasas",
    TOTAL_FAT: "Grasas totales",
    TOTAL_FATS: "Grasas totales",
    FIBER: "Fibra",
    DIETARY_FIBER: "Fibra",
    SUGAR: "Azúcar",
    SUGARS: "Azúcares",
    SODIUM: "Sodio",
    CHOLESTEROL: "Colesterol",
    SATURATED_FAT: "Grasas saturadas"
  };

// Traducciones exclusivamente para la presentación del catálogo.
// Los nombres originales del backend nunca se modifican.
var FOOD_TRANSLATIONS = {
  almond: "Almendra",
  almonds: "Almendras",
  apple: "Manzana",
  avocado: "Aguacate",
  banana: "Plátano",
  beef: "Carne de res",
  beefsteak: "Bistec de res",
  broccoli: "Brócoli",
  butter: "Mantequilla",
  cabbage: "Col",
  carrot: "Zanahoria",
  cauliflower: "Coliflor",
  cheese: "Queso",
  chicken: "Pollo",
  chickenbreast: "Pechuga de pollo",
  chickenegg: "Huevo",
  egg: "Huevo",
  eggs: "Huevos",
  cucumber: "Pepino",
  corn: "Maíz",
  rice: "Arroz",
  whiterice: "Arroz blanco",
  brownrice: "Arroz integral",
  beans: "Frijoles",
  blackbeans: "Frijoles negros",
  lentils: "Lentejas",
  fish: "Pescado",
  salmon: "Salmón",
  tuna: "Atún",
  shrimp: "Camarón",
  pork: "Carne de cerdo",
  potato: "Papa",
  potatoes: "Papas",
  sweetpotato: "Camote",
  tomato: "Tomate",
  lettuce: "Lechuga",
  onion: "Cebolla",
  garlic: "Ajo",
  spinach: "Espinaca",
  mushroom: "Champiñón",
  mushrooms: "Champiñones",
  orange: "Naranja",
  oranges: "Naranjas",
  strawberry: "Fresa",
  strawberries: "Fresas",
  blueberry: "Arándano",
  blueberries: "Arándanos",
  pineapple: "Piña",
  mango: "Mango",
  watermelon: "Sandía",
  melon: "Melón",
  grapes: "Uvas",
  grape: "Uva",
  pear: "Pera",
  peach: "Durazno",
  lemon: "Limón",
  lime: "Limón verde",
  papaya: "Papaya",
  coconut: "Coco",
  oats: "Avena",
  oatmeal: "Avena cocida",
  bread: "Pan",
  wheatbread: "Pan integral",
  pasta: "Pasta",
  spaghetti: "Espagueti",
  flour: "Harina",
  milk: "Leche",
  yogurt: "Yogur",
  naturalyogurt: "Yogur natural",
  honey: "Miel",
  sugar: "Azúcar",
  salt: "Sal",
  oliveoil: "Aceite de oliva",
  oil: "Aceite",
  peanut: "Cacahuate",
  peanuts: "Cacahuates",
  peanutbutter: "Crema de cacahuate",
  walnut: "Nuez",
  walnuts: "Nueces",
  cashew: "Nuez de la India",
  cashews: "Nueces de la India",
  eggplant: "Berenjena",
  zucchini: "Calabacita",
  bellpepper: "Pimiento",
  pepper: "Pimienta",
  peas: "Chícharos",
  greenbeans: "Ejotes",
  celery: "Apio",
  beetroot: "Betabel",
  beet: "Betabel",
  radish: "Rábano",
  asparagus: "Espárragos",
  dates: "Dátiles",
  raisins: "Pasas",
  tofu: "Tofu",
  quinoa: "Quinoa",
  avocadooil: "Aceite de aguacate",
  flaxseeds: "Semillas de sésamo",
  frenchfries: "Papas fritas",
  mashedpotatoes: "Puré de papa",
};

function normalizeFoodName(value) {
  return String(value || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]/g, "");
}

function getFoodDisplayName(food) {
  var originalName = food && food.name ? String(food.name) : "Alimento sin nombre";
  var key = normalizeFoodName(originalName);

  return FOOD_TRANSLATIONS[key] || originalName;
}

function getFoodImage(food) {
  if (!food) return "";

  // Permite corregir nombres de archivos excepcionales.
  var imageOverrides = {
    almond: "almond",
    chickenbreast: "chicken"
  };

  var key = normalizeFoodName(food.name);

  if (!key) return "";

  var filename = imageOverrides[key] || key;

  // Las imágenes locales tienen prioridad.
  return "../images/alimentos/" + filename + ".jpg";
}



  function formatNum(value) {
    if (value === null || value === undefined || value === "") return "—";
    var number = Number(value);
    if (!Number.isFinite(number)) return "—";
    return number % 1 === 0
      ? String(number)
      : number.toFixed(2).replace(/0+$/, "").replace(/\.$/, "");
  }

  function normalizeNutrientType(type) {
    return String(type || "").trim().toUpperCase().replace(/[\s-]+/g, "_");
  }

  function getNutrients(food) {
    return Array.isArray(food.nutrients) ? food.nutrients : [];
  }

  function nutrientValue(food, possibleTypes) {
    var nutrient = getNutrients(food).find(function (item) {
      return possibleTypes.includes(normalizeNutrientType(item.nutrient_type));
    });
    return nutrient ? Number(nutrient.amount) : null;
  }

  function getCalories(food) {
    return nutrientValue(food, ["CALORIES", "CALORIE", "ENERGY", "KCAL"]);
  }

  function getProtein(food) {
    return nutrientValue(food, ["PROTEIN", "PROTEINS"]);
  }

  function getCarbohydrates(food) {
    return nutrientValue(food, ["CARBOHYDRATES", "CARBOHYDRATE", "CARBS"]);
  }

  function getFat(food) {
    return nutrientValue(food, ["FAT", "TOTAL_FAT", "TOTAL_FATS"]);
  }

  function getNutrientLabel(type) {
    var normalized = normalizeNutrientType(type);
    return NUTRIENT_LABELS[normalized] || String(type || "Nutriente").replace(/_/g, " ");
  }

  function getFoodId(food) {
    return food.id || food.food_id || "";
  }

  function plateColorIndex(food, index) {
    
    var id = getFoodId(food) || String(index);
    var hash = 0;
    for (var i = 0; i < id.length; i++) {
      hash = (hash * 31 + id.charCodeAt(i)) | 0;
    }
    return Math.abs(hash) % 10;
  }

  function setStatus(message, isError) {
    if (!statusEl) return;
    statusEl.textContent = message || "";
    statusEl.style.color = isError ? "#b42318" : "";
  }

  function showEmpty(message) {
    if (platesView) platesView.innerHTML = "";
    if (listBody) listBody.innerHTML = "";
    if (emptyMessage) emptyMessage.textContent = message;
    if (emptyEl) emptyEl.hidden = false;
    if (loadingEl) loadingEl.hidden = true;
  }

  function hideStates() {
    if (emptyEl) emptyEl.hidden = true;
    if (loadingEl) loadingEl.hidden = true;
  }

  /* ---------- Detail panel ---------- */
  function clearDetail() {
    selectedId = null;
    if (detailEmpty) detailEmpty.hidden = false;
    if (detailContent) detailContent.hidden = true;
    document.querySelectorAll(".kora-plate.is-selected, .kora-catalog__list-row.is-selected")
      .forEach(function (el) { el.classList.remove("is-selected"); });
  }

  function openDetail(food) {
    if (!food) return;
    selectedId = getFoodId(food);
    var colorIdx = plateColorIndex(food, 0);

    if (detailEmpty) detailEmpty.hidden = true;
    if (detailContent) detailContent.hidden = false;

    
    if (detailPlate) {
      detailPlate.className = "kora-catalog__detail-plate kora-plate--" + colorIdx;
      detailPlate.hidden = false;
    }

    
    var imgSrc = getFoodImage(food);

  if (detailImage) {
    detailImage.onerror = function () {
      detailImage.hidden = true;
      detailImage.removeAttribute("src");

      if (detailPlate) {
        detailPlate.hidden = false;
      }
    };

    if (imgSrc) {
      detailImage.src = imgSrc;
      detailImage.alt = getFoodDisplayName(food);
      detailImage.hidden = false;

      if (detailPlate) detailPlate.hidden = true;
    } else {
      detailImage.hidden = true;
      if (detailPlate) detailPlate.hidden = false;
    }
  }

    if (detailCategory) {
      var cat = getCategoryName(food) || food.food_category || "";
      detailCategory.textContent = cat || "Alimento";
    }
    if (detailName) {
      detailName.textContent = getFoodDisplayName(food);
    }
    if (detailPortion) {
      var portion = food.reference_portion || food.portion || food.serving_size || "";
      var unit = food.portion_unit || food.unit || "g";
      detailPortion.textContent = portion
        ? "Porción de referencia: " + portion + (unit ? " " + unit : "")
        : "Porción de referencia: —";
    }
    if (detailDescription) {
      detailDescription.textContent = food.description || "";
      detailDescription.style.display = food.description ? "" : "none";
    }

    
    if (detailMacros) {
      var macros = [
        { label: "Calorías", value: getCalories(food), unit: "kcal" },
        { label: "Proteína", value: getProtein(food), unit: "g" },
        { label: "Carbohidratos", value: getCarbohydrates(food), unit: "g" },
        { label: "Grasas", value: getFat(food), unit: "g" }
      ];
      detailMacros.innerHTML = macros.map(function (m) {
        return (
          '<div class="kora-catalog__macro">' +
          '<span class="kora-catalog__macro-value">' +
          formatNum(m.value) + (m.value !== null ? " " + m.unit : "") +
          "</span>" +
          '<span class="kora-catalog__macro-label">' + m.label + "</span>" +
          "</div>"
        );
      }).join("");
    }

    
    if (detailNutrients) {
      var nutrients = getNutrients(food);
      if (!nutrients.length) {
        detailNutrients.innerHTML =
          '<p class="kora-catalog__detail-portion">Sin nutrientes registrados.</p>';
      } else {
        detailNutrients.innerHTML = nutrients.map(function (n) {
          var amount = formatNum(n.amount);
          var unit = n.unit || "";
          return (
            '<div class="kora-catalog__nutrient-row">' +
            '<span class="kora-catalog__nutrient-name">' +
            getNutrientLabel(n.nutrient_type) +
            "</span>" +
            '<span class="kora-catalog__nutrient-amount">' +
            amount + (amount !== "—" && unit ? " " + unit : "") +
            "</span>" +
            "</div>"
          );
        }).join("");
      }
    }

    if (detailRegisterBtn) {
      detailRegisterBtn.href =
        "food_intake.html?food_id=" +
        encodeURIComponent(selectedId) +
        "&name=" +
        encodeURIComponent(food.name || "");
    }

    
    document.querySelectorAll(".kora-plate, .kora-catalog__list-row").forEach(function (el) {
      var id = el.getAttribute("data-food-id");
      el.classList.toggle("is-selected", id === selectedId);
    });
  }

  /* ---------- Render plates ---------- */
  function renderPlates(list) {
    if (!platesView) return;
    platesView.innerHTML = "";

    list.forEach(function (food, index) {
      var colorIdx = plateColorIndex(food, index);
      var id = getFoodId(food);
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "kora-plate kora-plate--" + colorIdx;
      btn.setAttribute("data-food-id", id);
      if (id === selectedId) btn.classList.add("is-selected");

      var disc = document.createElement("div");
      disc.className = "kora-plate__disc";
      
      var image = document.createElement("img");
      image.src = getFoodImage(food);
      image.alt = getFoodDisplayName(food);
      image.loading = "lazy";

      image.onerror = function () {
        image.remove();
        disc.classList.add("kora-plate__disc--no-image");
      };

      disc.appendChild(image);

      var label = document.createElement("span");
      label.className = "kora-plate__label";
      label.textContent = getFoodDisplayName(food);

      var kcal = document.createElement("span");
      kcal.className = "kora-plate__kcal";
      var cals = getCalories(food);
      kcal.textContent = cals !== null ? formatNum(cals) + " kcal" : "";

      btn.appendChild(disc);
      btn.appendChild(label);
      

      btn.addEventListener("click", function () {
        openDetail(food);
      });

      platesView.appendChild(btn);
    });
  }

  /* ---------- Render list ---------- */
  function renderList(list) {
    if (!listBody) return;
    listBody.innerHTML = "";

    list.forEach(function (food, index) {
      var colorIdx = plateColorIndex(food, index);
      var id = getFoodId(food);
      var row = document.createElement("button");
      row.type = "button";
      row.className = "kora-catalog__list-row";
      row.setAttribute("data-food-id", id);
      if (id === selectedId) row.classList.add("is-selected");

      var nameCell = document.createElement("span");
      nameCell.className = "kora-catalog__list-name";
      var swatch = document.createElement("span");
      swatch.className = "kora-catalog__list-swatch kora-plate--" + colorIdx;
      nameCell.appendChild(swatch);
      nameCell.appendChild(
        document.createTextNode(getFoodDisplayName(food))
      );
      function cell(val, unit) {
        var s = document.createElement("span");
        s.textContent = val !== null ? formatNum(val) + (unit || "") : "—";
        return s;
      }

      row.appendChild(nameCell);
      row.appendChild(cell(getCalories(food), " kcal"));
      row.appendChild(cell(getProtein(food), " g"));
      row.appendChild(cell(getCarbohydrates(food), " g"));
      row.appendChild(cell(getFat(food), " g"));

      row.addEventListener("click", function () {
        openDetail(food);
      });

      listBody.appendChild(row);
    });
  }

  function render(list) {
    hideStates();
    if (!list.length) {
      showEmpty("No se encontraron alimentos con ese criterio.");
      return;
    }
    if (currentView === "plates") {
      renderPlates(list);
      if (platesView) platesView.hidden = false;
      if (listView) listView.hidden = true;
    } else {
      renderList(list);
      if (platesView) platesView.hidden = true;
      if (listView) listView.hidden = false;
    }
  }

  /* ---------- Filter / sort ---------- */
  function getCategoryName(food) {
    if (!food) return "";
    if (food.category_name) return String(food.category_name);
    if (food.category && typeof food.category === "object") {
      return String(food.category.name || "");
    }
    if (typeof food.category === "string") return food.category;
    return "";
  }

  function filterAndSort() {
    var query = (searchInput && searchInput.value ? searchInput.value : "")
      .trim()
      .toLowerCase();
    var sortBy = (sortSelect && sortSelect.value) || "name";
    var categoryFilter = (document.getElementById("catalog-category") || {}).value || "";

    filtered = foods.filter(function (food) {
      var name = (food.name || "").toLowerCase();
      var translatedName = getFoodDisplayName(food).toLowerCase();
      var cat = getCategoryName(food).toLowerCase();
      if (categoryFilter) {
        var catId = (food.category && food.category.id) || food.category_id || "";
        if (String(catId) !== String(categoryFilter) && cat !== categoryFilter.toLowerCase()) {
          return false;
        }
      }
      if (!query) return true;
      return (
        name.indexOf(query) !== -1 ||
        translatedName.indexOf(query) !== -1 ||
        cat.indexOf(query) !== -1
      );
    });

    filtered.sort(function (a, b) {
      if (sortBy === "calories") {
        return (getCalories(a) || 0) - (getCalories(b) || 0);
      }
      if (sortBy === "protein") {
        return (getProtein(b) || 0) - (getProtein(a) || 0);
      }
      return (a.name || "").localeCompare(b.name || "", "es", { sensitivity: "base" });
    });

    render(filtered);
    setStatus(
      filtered.length +
        (filtered.length === 1 ? " alimento" : " alimentos") +
        (query ? " encontrados" : " en el catálogo")
    );
  }

  /* ---------- View toggle ---------- */
  function setView(view) {
    currentView = view;
    if (btnPlates) btnPlates.classList.toggle("is-active", view === "plates");
    if (btnList) btnList.classList.toggle("is-active", view === "list");
    render(filtered.length ? filtered : foods);
  }

  if (btnPlates) {
    btnPlates.addEventListener("click", function () {
      setView("plates");
    });
  }
  if (btnList) {
    btnList.addEventListener("click", function () {
      setView("list");
    });
  }

  if (detailCloseBtn) {
    detailCloseBtn.addEventListener("click", clearDetail);
  }

  if (searchInput) {
    var searchTimer;
    searchInput.addEventListener("input", function () {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(filterAndSort, 180);
    });
    searchInput.addEventListener("keydown", function (e) {
      if (e.key === "Enter") {
        e.preventDefault();
        filterAndSort();
      }
    });
  }

  var categorySelect = document.getElementById("catalog-category");
  if (categorySelect) {
    categorySelect.addEventListener("change", filterAndSort);
  }

  async function loadCategories() {
    if (!categorySelect || !window.KoraApi || !KoraApi.listFoodCategories) return;
    try {
      var resp = await KoraApi.listFoodCategories();
      var cats = KoraApi.asList ? KoraApi.asList(resp) : (Array.isArray(resp) ? resp : (resp && resp.results) || []);
      cats.sort(function (a, b) {
        return String(a.name || "").localeCompare(String(b.name || ""), "es", { sensitivity: "base" });
      });
      cats.forEach(function (c) {
        var opt = document.createElement("option");
        opt.value = c.id;
        opt.textContent = c.name || ("Categoría " + c.id);
        categorySelect.appendChild(opt);
      });
    } catch (err) {
      console.warn("No se pudieron cargar categorías:", err);
    }
  }
  loadCategories();

  if (sortSelect) {
    sortSelect.addEventListener("change", filterAndSort);
  }

  /* ---------- Load from API ---------- */
  async function loadFromApi() {
    if (loadingEl) loadingEl.hidden = false;
    if (emptyEl) emptyEl.hidden = true;
    if (platesView) platesView.innerHTML = "";
    if (listBody) listBody.innerHTML = "";
    setStatus("Consultando el catálogo…");

    try {
      if (!window.KoraApi || typeof window.KoraApi.listFoods !== "function") {
        throw new Error(
          "No se encontró KoraApi.listFoods(). Verifica que kora-api.js esté cargado."
        );
      }

      
      
      var all = [];
      var page = 1;
      var pageSize = 100;
      var hasMore = true;

      while (hasMore) {
        var response = await window.KoraApi.listFoods({
          page: page,
          page_size: pageSize,
          ordering: "name"
        });
        var list = Array.isArray(response)
          ? response
          : response && Array.isArray(response.results)
            ? response.results
            : response && Array.isArray(response.data)
              ? response.data
              : null;

        if (!list) {
          throw new Error("La respuesta del catálogo no tiene el formato esperado.");
        }

        all = all.concat(list);

        if (Array.isArray(response)) {
          hasMore = false;
        } else if (response && response.next) {
          page += 1;
        } else if (list.length < pageSize) {
          hasMore = false;
        } else {
          
          hasMore = false;
        }
      }

      foods = all;
      if (loadingEl) loadingEl.hidden = true;

      if (!foods.length) {
        showEmpty("El catálogo no contiene alimentos registrados.");
        setStatus("Consulta completada.");

        return;
      }

      filterAndSort();

    } catch (error) {
      if (loadingEl) loadingEl.hidden = true;
      showEmpty(
        "No fue posible cargar el catálogo. Verifica que el API Gateway y svc-business estén activos."
      );
      setStatus("Error al consultar los alimentos.", true);
    
      console.error("Error al consultar svc-business:", error);
    }
  }

  loadFromApi();
})();
