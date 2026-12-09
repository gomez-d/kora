
(function (global) {
  "use strict";

  function cfg() {
    return global.KoraConfig || {
      API_BASE: "http://localhost:8000",
      endpoints: {},
      storageKeys: {
        user: "kora_user",
        accessToken: "kora_access_token",
        refreshToken: "kora_refresh_token"
      }
    };
  }

  function url(path) {
    if (!path) return cfg().API_BASE;
    if (/^https?:\/\//i.test(path)) return path;

    return cfg().API_BASE +
      (path.charAt(0) === "/" ? path : "/" + path);
  }

  function getToken() {
    return sessionStorage.getItem(cfg().storageKeys.accessToken) || "";
  }

  function getRefreshToken() {
    return sessionStorage.getItem(cfg().storageKeys.refreshToken) || "";
  }

  function getUser() {
    try {
      var raw = sessionStorage.getItem(cfg().storageKeys.user);
      return raw ? JSON.parse(raw) : null;
    } catch (error) {
      return null;
    }
  }

  function setSession(user, accessToken, refreshToken) {
    if (user) {
      sessionStorage.setItem(
        cfg().storageKeys.user,
        JSON.stringify(user)
      );
    }

    if (accessToken) {
      sessionStorage.setItem(
        cfg().storageKeys.accessToken,
        accessToken
      );
    }

    if (refreshToken) {
      sessionStorage.setItem(
        cfg().storageKeys.refreshToken,
        refreshToken
      );
    }
  }

  function clearSession() {
    var __u = getUser() || {};
    try { localStorage.removeItem("kora_active_goal:" + (__u.user_id || __u.id || "anon")); } catch (e) { /* noop */ }
    sessionStorage.removeItem(cfg().storageKeys.user);
    sessionStorage.removeItem(cfg().storageKeys.accessToken);
    sessionStorage.removeItem(cfg().storageKeys.refreshToken);
  }

  var refreshPromise = null;

  async function refreshSession() {
    if (refreshPromise) {
      return refreshPromise;
    }

    var refreshToken = getRefreshToken();

    if (!refreshToken) {
      clearSession();
      throw new Error("No existe refresh token.");
    }

    refreshPromise = (async function () {
      try {
        var response = await fetch(url(cfg().endpoints.refresh), {
          method: "POST",
          headers: {
            "Content-Type": "application/json"
          },
          body: JSON.stringify({
            refresh: refreshToken
          })
        });

        var data = await response.json().catch(function () {
          return {};
        });

        if (!response.ok || !data.access) {
          throw new Error("No se pudo renovar la sesión.");
        }

        setSession(
          getUser(),
          data.access,
          data.refresh || refreshToken
        );

        return data.access;

      } catch (error) {
        clearSession();
        throw error;

      } finally {
        refreshPromise = null;
      }
    })();

    return refreshPromise;
  }

  function isAccessTokenExpired() {
    var token = getToken();

    if (!token) return true;

    try {
      var payload = JSON.parse(
        atob(token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/"))
      );

      return payload.exp * 1000 <= Date.now() + 30000;
    } catch (error) {
      return true;
    }
  }

  async function ensureAccessToken() {
    if (!getRefreshToken()) {
      return false;
    }

    if (!getToken() || isAccessTokenExpired()) {
      await refreshSession();
    }

    return Boolean(getToken());
  }

  function getSafeErrorMessage(status, data) {
    if (data && (data.message || data.error || data.detail)) {
      return data.message || data.error || data.detail;
    }

    if (status === 400) return "Los datos proporcionados no son válidos.";
    if (status === 401) return "Correo o contraseña incorrectos.";
    if (status === 403) return "No fue posible completar la operación.";
    if (status === 404) return "No se pudo completar la solicitud.";
    if (status === 429) return "Demasiados intentos. Inténtalo nuevamente más tarde.";
    if (status >= 500) return "El servicio no está disponible temporalmente. Inténtalo nuevamente más tarde.";

    return "Ocurrió un error inesperado. Inténtalo nuevamente.";
  }

  async function request(path, options) {
    options = options || {};

    var headers = Object.assign({}, options.headers || {});
    var requestOptions = Object.assign({}, options);

    var skipRefresh = options.skipRefresh === true;
    var skipAuth = options.skipAuth === true;

    delete requestOptions.skipRefresh;
    delete requestOptions.skipAuth;

    if (options.json !== undefined) {
      headers["Content-Type"] = "application/json";
      requestOptions.body = JSON.stringify(options.json);
      delete requestOptions.json;
    }

    var token = getToken();

    if (skipAuth) {
      delete headers.Authorization;
    } else if (token  &&  !headers.Authorization) {
      headers.Authorization = "Bearer " + token;
    }

    requestOptions.headers = headers;

    var response;

    try {
      response = await fetch(url(path), requestOptions);
    } catch (error) {
      var connectionError = new Error(
        "No se pudo conectar con el servicio. Verifica tu conexión e inténtalo nuevamente."
      );

      connectionError.code = "connection_error";
      throw connectionError;
    }

    if (response.status === 401 && !skipAuth && !skipRefresh && getRefreshToken()) {
      try {
        var newToken = await refreshSession();

        headers.Authorization = "Bearer " + newToken;
        requestOptions.headers = headers;

        response = await fetch(url(path), requestOptions);

      } catch (error) {
        clearSession();
        throw error;
      }
    }

    var text = await response.text();
    var data = null;

    if (text) {
      try {
        data = JSON.parse(text);
      } catch (error) {
        data = { raw: text };
      }
    }

    if (!response.ok) {
      var err = new Error(getSafeErrorMessage(response.status, data));
      err.status = response.status;
      err.data = data;
      throw err;
    }

    return data;
  }

  async function logout() {
    var refreshToken = getRefreshToken();

    try {
      if (refreshToken) {
        await request(cfg().endpoints.logout, {
          method: "POST",
          json: {
            refresh: refreshToken
          },
          skipRefresh: true
        });
      }
    } finally {
      clearSession();
    }
  }

  /**
   *  Request password recovery instructions.
   */

  async function requestPasswordReset(email) {
    return request(cfg().endpoints.passwordResetRequest, {
      method: "POST",
      skipAuth: true,
      skipRefresh: true,
      json: {
        email: email
      }
    });
  }

  /**
   *  Confirm password recovery using a valid token.
   */

  async function confirmPasswordReset(token, newPassword) {
    return request(cfg().endpoints.passwordResetConfirm, {
      method: "POST",
      skipAuth: true,
      skipRefresh: true,
      json: {
        token: token,
        new_password: newPassword
      }
    });
  }

  /**
   * Fetch current user profile details (name, email, etc.).
   */
  async function getUserDetail(userId) {
    if (!userId) {
      var current = getUser();
      userId = current && (current.user_id || current.id);
    }
    if (!userId) {
      return Promise.reject({ status: 400, message: "No user id available" });
    }
    var path = cfg().endpoints.userDetail + encodeURIComponent(userId) + "/";
    return request(path, { method: "GET" });
  }

  async function registerUser(payload) {
    return request(cfg().endpoints.register, {
      method: "POST",
      json: payload,
      skipRefresh: true
    });
  }

  async function loginUser(email, password) {
    return request(cfg().endpoints.login, {
      method: "POST",
      json: {
        email: email,
        password: password
      },
      skipRefresh: true
    });
  }

  async function refreshAccessToken() {
    return refreshSession();
  }

  function withQuery(path, params) {
    if (!params) return path;
    var q = [];
    Object.keys(params).forEach(function (key) {
      var val = params[key];
      if (val !== undefined && val !== null && val !== "") {
        q.push(encodeURIComponent(key) + "=" + encodeURIComponent(val));
      }
    });
    if (!q.length) return path;
    return path + (path.indexOf("?") >= 0 ? "&" : "?") + q.join("&");
  }

  /** Normalize list responses (array, paginated { results }, or { success, data }). */
  function asList(data) {
    if (!data) return [];
    if (Array.isArray(data)) return data;
    if (Array.isArray(data.results)) return data.results;
    if (Array.isArray(data.data)) return data.data;
    if (data.data && Array.isArray(data.data.results)) return data.data.results;
    return [];
  }

  /**
   * Return pagination-aware list payload.
   * Keeps count, next, previous when present.
   */
  function asPage(data) {
    if (!data) {
      return { results: [], count: 0, next: null, previous: null };
    }
    if (Array.isArray(data)) {
      return { results: data, count: data.length, next: null, previous: null };
    }
    return {
      results: Array.isArray(data.results) ? data.results : (Array.isArray(data.data) ? data.data : []),
      count: typeof data.count === "number" ? data.count : (Array.isArray(data.results) ? data.results.length : 0),
      next: data.next || null,
      previous: data.previous || null
    };
  }

  async function listFoods(params) {
    return request(withQuery(cfg().endpoints.foods, params || {}), {
      method: "GET"
    });
  }

  async function createFood(payload) {
    return request(cfg().endpoints.foods, {
      method: "POST",
      json: payload
    });
  }

  async function listNutritionalProfiles(userId) {
    var params = userId ? { user_id: userId } : {};
    return request(withQuery(cfg().endpoints.nutritionalProfiles, params), {
      method: "GET"
    });
  }

  async function createNutritionalProfile(payload) {
    return request(cfg().endpoints.nutritionalProfiles, {
      method: "POST",
      json: payload
    });
  }

  async function updateNutritionalProfile(profileId, payload) {
    var path = cfg().endpoints.nutritionalProfiles + profileId + "/";
    return request(path, {
      method: "PATCH",
      json: payload
    });
  }

  async function listConsumptions(params) {
    return request(withQuery(cfg().endpoints.consumptions, params || {}), {
      method: "GET"
    });
  }

  async function createConsumption(payload) {
    return request(cfg().endpoints.consumptions, {
      method: "POST",
      json: payload
    });
  }

  async function getNutritionalProgress(params) {
    return request(
      withQuery(cfg().endpoints.nutritionalProgress, params || {}),
      { method: "GET" }
    );
  }

  async function findFoodByName(name) {
    if (!name) return null;
    var data = await listFoods({ search: name, ordering: "name" });
    var list = asList(data);
    var needle = String(name).trim().toLowerCase();
    var exact = list.find(function (f) {
      return (f.name || "").toLowerCase() === needle;
    });
    return exact || list[0] || null;
  }

  /**
   * Request async LLM recommendation (HU-044).
   * POST /api/business/ai/recommendations/ → 202 { request_id, status }
   */
  async function requestLlmRecommendation(payload) {
    return request(cfg().endpoints.llmRecommendations, {
      method: "POST",
      json: payload || {}
    });
  }

  /**
   * Poll AI request status (shared by LLM and food recognition).
   * GET /api/business/ai-requests/{requestId}/status/
   */
  async function getAiRequestStatus(requestId) {
    var path = cfg().endpoints.aiRequestStatus +
      encodeURIComponent(requestId) + "/status/";
    return request(path, { method: "GET" });
  }

  /**
   * Submit image for async food recognition (HU-042 / HU-045).
   * POST /api/business/food-recognition/ (multipart)
   */
  async function requestFoodRecognition(file) {
    var form = new FormData();
    form.append("image", file);

    // Use common auth + automatic refresh path
    await ensureAccessToken();
    var headers = {};
    var token = getToken();
    if (token) headers["Authorization"] = "Bearer " + token;

    var response;
    try {
      response = await fetch(url(cfg().endpoints.foodRecognition), {
        method: "POST",
        headers: headers,
        body: form
      });
    } catch (error) {
      var connectionError = new Error(
        "No se pudo conectar con el servicio. Verifica tu conexión e inténtalo nuevamente."
      );
      connectionError.code = "connection_error";
      throw connectionError;
    }

    // Retry once on 401 with refreshed token
    if (response.status === 401 && getRefreshToken()) {
      try {
        var newToken = await refreshSession();
        headers["Authorization"] = "Bearer " + newToken;
        response = await fetch(url(cfg().endpoints.foodRecognition), {
          method: "POST",
          headers: headers,
          body: form
        });
      } catch (error) {
        clearSession();
        throw error;
      }
    }

    var text = await response.text();
    var data = null;
    if (text) {
      try { data = JSON.parse(text); } catch (e) { data = { raw: text }; }
    }

    if (!response.ok) {
      var err = new Error(getSafeErrorMessage(response.status, data));
      err.status = response.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  /**
   * Confirm or reject food recognition result (HU-045).
   * POST /api/business/food-recognition/{requestId}/confirm/
   */
  async function confirmFoodRecognition(requestId, payload) {
    var path = cfg().endpoints.foodRecognitionConfirm +
      encodeURIComponent(requestId) + "/confirm/";
    return request(path, {
      method: "POST",
      json: payload || { action: "confirm" }
    });
  }

  /**
   * Legacy-compatible helpers that now go through the gateway.
   * Prefer requestLlmRecommendation + getAiRequestStatus for the async flow.
   */
  async function processLlm(prompt) {
    return request(cfg().endpoints.aiProcess, {
      method: "POST",
      json: { type: "llm", prompt: prompt }
    });
  }

  async function analyzeVision(file) {
    return requestFoodRecognition(file);
  }

  async function listFoodCategories() {
    return request(cfg().endpoints.foodCategories, {
      method: "GET"
    });
  }

  async function createFoodCategory(payload) {
    return request(cfg().endpoints.foodCategories, {
      method: "POST",
      json: payload
    });
  }


  // ---------- User management ----------
  async function updateUser(userId, payload) {
    if (!userId) {
      var current = getUser();
      userId = current && (current.user_id || current.id);
    }
    if (!userId) {
      return Promise.reject({ status: 400, message: "No user id available" });
    }
    var path = cfg().endpoints.userUpdate + encodeURIComponent(userId) + "/update/";
    return request(path, { method: "PATCH", json: payload });
  }

  async function listUsers(params) {
    return request(withQuery(cfg().endpoints.users, params || {}), {
      method: "GET"
    });
  }

  // ---------- Foods CRUD ----------
  async function getFood(foodId) {
    var path = cfg().endpoints.foods + encodeURIComponent(foodId) + "/";
    return request(path, { method: "GET" });
  }

  async function updateFood(foodId, payload) {
    var path = cfg().endpoints.foods + encodeURIComponent(foodId) + "/";
    return request(path, { method: "PATCH", json: payload });
  }

  async function deleteFood(foodId) {
    var path = cfg().endpoints.foods + encodeURIComponent(foodId) + "/";
    return request(path, { method: "DELETE" });
  }

  // ---------- Consumptions ----------
  async function updateConsumption(consumptionId, payload) {
    var path = cfg().endpoints.consumptions + encodeURIComponent(consumptionId) + "/";
    return request(path, { method: "PATCH", json: payload });
  }

  // ---------- Nutritional requirements & goals ----------
  async function getNutritionalRequirements(params) {
    return request(withQuery(cfg().endpoints.nutritionalRequirements, params || {}), {
      method: "GET"
    });
  }

  async function proposeNutritionalGoal(payload) {
    return request(cfg().endpoints.nutritionalGoalProposal, {
      method: "POST",
      json: payload || {}
    });
  }

  async function createNutritionalGoal(payload) {
    return request(cfg().endpoints.nutritionalGoals, {
      method: "POST",
      json: payload || {}
    });
  }

  async function listNutritionalGoals(params) {
    return request(withQuery(cfg().endpoints.nutritionalGoals, params || {}), {
      method: "GET"
    });
  }

  async function listGoalCatalog() {
    return request(cfg().endpoints.nutritionalGoalCatalog, {
      method: "GET"
    });
  }

  // ---------- Objetivo nutricional activo (compartido por inicio y página de objetivo) ----------
  var GOAL_TYPE_LABELS = {
    WEIGHT_LOSS: "Pérdida de peso",
    WEIGHT_MAINTENANCE: "Mantenimiento de peso",
    WEIGHT_GAIN: "Aumento de peso",
    HEALTHY_EATING: "Alimentación saludable"
  };
  var ACTIVE_GOAL_CACHE_KEY = "kora_active_goal";

  function todayLocalIso() {
    var d = new Date();
    return d.getFullYear() + "-" +
      String(d.getMonth() + 1).padStart(2, "0") + "-" +
      String(d.getDate()).padStart(2, "0");
  }

  function goalDateKey(v) {
    return v ? String(v).slice(0, 10) : "";
  }

  /** El objetivo está activo si el backend lo marca así y no está vencido. */
  function isGoalActive(goal) {
    if (!goal || typeof goal !== "object") return false;
    var flag = goal.is_active;
    var active;
    if (flag === true || flag === "true" || flag === 1 || flag === "1") active = true;
    else if (flag === false || flag === "false" || flag === 0 || flag === "0") active = false;
    else if (typeof goal.status === "string") active = goal.status.toUpperCase() === "ACTIVE";
    else active = true; // sin bandera: decidimos por fechas
    if (!active) return false;
    var end = goalDateKey(goal.end_date);
    if (end && end < todayLocalIso()) return false;
    return true;
  }

  /** Nombre legible del tipo de objetivo (tolera goal_name, goal como objeto o como UUID). */
  function goalLabel(goal, catalog) {
    if (!goal) return "Objetivo nutricional";
    var raw = goal.goal_name || goal.goal_type || goal.type_name || null;
    var ref = goal.goal;
    if (!raw && ref && typeof ref === "object") raw = ref.name || ref.description;
    if (!raw && typeof ref === "string" && catalog && catalog.length) {
      var hit = catalog.find(function (g) { return g && g.id === ref; });
      if (hit) raw = hit.name || hit.description;
    }
    if (!raw && goal.goal_id && catalog && catalog.length) {
      var hit2 = catalog.find(function (g) { return g && g.id === goal.goal_id; });
      if (hit2) raw = hit2.name || hit2.description;
    }
    if (!raw && typeof goal.name === "string") raw = goal.name;
    if (!raw) return "Objetivo nutricional";
    return GOAL_TYPE_LABELS[raw] || raw;
  }

  function goalCacheKey() {
    var u = getUser() || {};
    return ACTIVE_GOAL_CACHE_KEY + ":" + (u.user_id || u.id || "anon");
  }

  function cacheActiveGoal(goal) {
    try {
      if (goal) localStorage.setItem(goalCacheKey(), JSON.stringify(goal));
      else localStorage.removeItem(goalCacheKey());
    } catch (e) { /* noop */ }
  }

  function getCachedActiveGoal() {
    try {
      var raw = localStorage.getItem(goalCacheKey());
      var goal = raw ? JSON.parse(raw) : null;
      return isGoalActive(goal) ? goal : null;
    } catch (e) {
      return null;
    }
  }

  /**
   * Devuelve el objetivo nutricional ACTIVO del usuario autenticado o null.
   * - Recorre todas las páginas (el activo puede no estar en la primera).
   * - Si hay varios activos, toma el de inicio más reciente.
   * - Si la consulta falla por red/servidor, usa el último objetivo conocido (cache de sesión).
   * Lanza el error solo si falla y no hay cache.
   */
  async function getActiveNutritionalGoal() {
    var all = [];
    try {
      var page = 1;
      while (page <= 10) {
        var params = page === 1 ? {} : { page: page };
        var data = await listNutritionalGoals(params);
        var batch = asList(data);
        all = all.concat(batch);
        if (!(data && data.next) || batch.length === 0) break;
        page += 1;
      }
    } catch (err) {
      var cached = getCachedActiveGoal();
      if (cached) return cached;
      throw err;
    }
    var actives = all.filter(isGoalActive);
    actives.sort(function (a, b) {
      return goalDateKey(b.start_date || b.created_at).localeCompare(goalDateKey(a.start_date || a.created_at));
    });
    var goal = actives[0] || null;
    cacheActiveGoal(goal);
    return goal;
  }

  // ---------- RBAC ----------
  async function listRoles(params) {
    return request(withQuery(cfg().endpoints.roles, params || {}), {
      method: "GET"
    });
  }

  async function listPermissions(params) {
    return request(withQuery(cfg().endpoints.permissions, params || {}), {
      method: "GET"
    });
  }

  async function listUserRoles(params) {
    return request(withQuery(cfg().endpoints.userRoles, params || {}), {
      method: "GET"
    });
  }

  async function assignUserRole(payload) {
    return request(cfg().endpoints.userRoles, {
      method: "POST",
      json: payload
    });
  }

  async function removeUserRole(assignmentId) {
    var path = cfg().endpoints.userRoles + encodeURIComponent(assignmentId) + "/";
    return request(path, { method: "DELETE" });
  }

  async function listRolePermissions(params) {
    return request(withQuery(cfg().endpoints.rolePermissions, params || {}), {
      method: "GET"
    });
  }

  // ---------- AI results ----------
  async function getAiResult(resultId) {
    var path = cfg().endpoints.aiResults + encodeURIComponent(resultId);
    return request(path, { method: "GET" });
  }

  global.KoraApi = {
    url: url,
    request: request,
    asList: asList,
    asPage: asPage,
    getToken: getToken,
    getRefreshToken: getRefreshToken,
    getUser: getUser,
    setSession: setSession,
    clearSession: clearSession,
    registerUser: registerUser,
    loginUser: loginUser,
    requestPasswordReset: requestPasswordReset,
    confirmPasswordReset: confirmPasswordReset,
    getUserDetail: getUserDetail,
    updateUser: updateUser,
    listUsers: listUsers,
    refreshAccessToken: refreshAccessToken,
    refreshSession: refreshSession,
    ensureAccessToken: ensureAccessToken,
    logout: logout,
    listFoods: listFoods,
    createFood: createFood,
    getFood: getFood,
    updateFood: updateFood,
    deleteFood: deleteFood,
    findFoodByName: findFoodByName,
    listFoodCategories: listFoodCategories,
    createFoodCategory: createFoodCategory,
    listNutritionalProfiles: listNutritionalProfiles,
    createNutritionalProfile: createNutritionalProfile,
    updateNutritionalProfile: updateNutritionalProfile,
    listConsumptions: listConsumptions,
    createConsumption: createConsumption,
    updateConsumption: updateConsumption,
    getNutritionalProgress: getNutritionalProgress,
    getNutritionalRequirements: getNutritionalRequirements,
    proposeNutritionalGoal: proposeNutritionalGoal,
    createNutritionalGoal: createNutritionalGoal,
    listNutritionalGoals: listNutritionalGoals,
    listGoalCatalog: listGoalCatalog,
    getActiveNutritionalGoal: getActiveNutritionalGoal,
    cacheActiveGoal: cacheActiveGoal,
    isGoalActive: isGoalActive,
    goalLabel: goalLabel,
    
    listRoles: listRoles,
    listPermissions: listPermissions,
    listUserRoles: listUserRoles,
    assignUserRole: assignUserRole,
    removeUserRole: removeUserRole,
    listRolePermissions: listRolePermissions,
    
    requestLlmRecommendation: requestLlmRecommendation,
    getAiRequestStatus: getAiRequestStatus,
    requestFoodRecognition: requestFoodRecognition,
    confirmFoodRecognition: confirmFoodRecognition,
    getAiResult: getAiResult,
    
    processLlm: processLlm,
    analyzeVision: analyzeVision
  };

})(window);
