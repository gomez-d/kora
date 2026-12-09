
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
      nutritionalGoalCatalog: "/api/business/nutritional-goals/catalog/",

      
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
