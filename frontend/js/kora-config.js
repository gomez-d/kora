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

  
  var API_BASE = (typeof global.KORA_API_BASE_URL === "string"
    ? global.KORA_API_BASE_URL
    : "").replace(/\/$/, "");

  global.KoraConfig = {
    API_BASE: API_BASE,

    
    BUSINESS_BASE: (API_BASE + "/api/business").replace(/\/$/, ""),

    endpoints: {
      
      identityHealth: "/api/identity/users/health/",
      register: "/api/identity/users/register/",
      login: "/api/identity/users/login/",
      refresh: "/api/identity/users/token/refresh/",
      logout: "/api/identity/users/logout/",
      passwordResetRequest: "/api/identity/users/password-reset/",
      passwordResetConfirm: "/api/identity/users/password-reset/confirm/",
      userDetail: "/api/identity/users/users/",
      userUpdate: "/api/identity/users/users/",
      users: "/api/identity/users/users/",

      // RBAC
      roles: "/api/identity/rbac/roles/",
      permissions: "/api/identity/rbac/permissions/",
      userRoles: "/api/identity/rbac/user-roles/",
      rolePermissions: "/api/identity/rbac/role-permissions/",

      
      businessHealth: "/api/business/health/",
      nutritionalProfiles: "/api/business/nutritional-profiles/",
      foods: "/api/business/foods/",
      foodCategories: "/api/business/food-categories/",
      consumptions: "/api/business/consumptions/",
      nutritionalProgress: "/api/business/nutritional-progress/",
      nutritionalRequirements: "/api/business/nutritional-requirements/",
      nutritionalGoalProposal: "/api/business/nutritional-goals/proposal/",
      nutritionalGoals: "/api/business/nutritional-goals/",

      
      llmRecommendations: "/api/business/ai/recommendations/",
      aiRequestStatus: "/api/business/ai-requests/",          
      foodRecognition: "/api/business/food-recognition/",
      foodRecognitionConfirm: "/api/business/food-recognition/", 

      
      aiProcess: "/api/ai/process",
      aiVisionAnalyze: "/api/ai/vision/analyze",
      aiResults: "/api/ai/results/"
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

  
  global.KORA_API_BASE_URL = global.KoraConfig.API_BASE;
  global.KORA_BUSINESS_BASE_URL = global.KoraConfig.BUSINESS_BASE;

})(window);
