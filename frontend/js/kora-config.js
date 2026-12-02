/**
 * Kora frontend configuration.
 *
 * Routes are aligned with the API Gateway:
 *   /api/identity/*  → svc-identity  (/api/users/*)
 *   /api/business/*  → svc-business  (/api/*)
 *   /api/ai/*        → svc-ai
 *
 * Preferred AI flow (HU-041..045): Frontend → Gateway → Business → Redis → AI
 *   POST /api/business/ai/recommendations/
 *   GET  /api/business/ai-requests/{id}/status/
 *   POST /api/business/food-recognition/
 *   POST /api/business/food-recognition/{id}/confirm/
 *
 * When served behind nginx (same origin), API_BASE is empty so requests use
 * relative /api/... paths that the gateway proxies correctly.
 */
(function (global) {
  "use strict";

  // Prefer same-origin (works with nginx proxy). Fallback for local dev without proxy.
  var API_BASE = (typeof global.KORA_API_BASE_URL === "string"
    ? global.KORA_API_BASE_URL
    : "").replace(/\/$/, "");

  global.KoraConfig = {
    API_BASE: API_BASE,

    // Convenience base for business routes (used by llm / vision modules)
    BUSINESS_BASE: (API_BASE + "/api/business").replace(/\/$/, ""),

    endpoints: {
      // ── Identity (gateway /api/identity/users/* → identity /api/users/*)
      identityHealth: "/api/identity/users/health/",
      register: "/api/identity/users/register/",
      login: "/api/identity/users/login/",
      refresh: "/api/identity/users/token/refresh/",
      logout: "/api/identity/users/logout/",
      passwordResetRequest: "/api/identity/users/password-reset/",
      passwordResetConfirm: "/api/identity/users/password-reset/confirm/",

      // ── Business (gateway /api/business/* → business /api/*)
      businessHealth: "/api/business/health/",
      nutritionalProfiles: "/api/business/nutritional-profiles/",
      foods: "/api/business/foods/",
      foodCategories: "/api/business/food-categories/",
      consumptions: "/api/business/consumptions/",
      nutritionalProgress: "/api/business/nutritional-progress/",

      // Async AI via business + Redis (correct paths – NO /nutrition/ prefix)
      llmRecommendations: "/api/business/ai/recommendations/",
      aiRequestStatus: "/api/business/ai-requests/",          // + {id}/status/
      foodRecognition: "/api/business/food-recognition/",
      foodRecognitionConfirm: "/api/business/food-recognition/", // + {id}/confirm/

      // Direct AI through gateway (fallback only; prefer async business flow)
      aiProcess: "/api/ai/process",
      aiVisionAnalyze: "/api/ai/vision/analyze"
    },

    storageKeys: {
      user: "kora_user",
      accessToken: "kora_access_token",
      refreshToken: "kora_refresh_token",
      conversationId: "kora_llm_conversation_id",
      nutritionalProfile: "kora_nutritional_profile",
      lastConfirmedRecognition: "kora_last_confirmed_recognition"
    }
  };

  // Backwards-compatible globals
  global.KORA_API_BASE_URL = global.KoraConfig.API_BASE;
  global.KORA_BUSINESS_BASE_URL = global.KoraConfig.BUSINESS_BASE;

})(window);
