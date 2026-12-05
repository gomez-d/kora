/**
 * Static route-alignment checks for Kora frontend.
 * Run with: node tests/route-alignment-check.js
 * (from the frontend/ directory)
 */
const fs = require("fs");
const path = require("path");

const ROOT = path.join(__dirname, "..");
const jsDir = path.join(ROOT, "js");

function read(file) {
  return fs.readFileSync(path.join(jsDir, file), "utf8");
}

const config = read("kora-config.js");
const llm = read("kora-llm.js");
const vision = read("kora-vision.js");
const api = read("kora-api.js");

const expected = {
  llmPost: "/api/business/ai/recommendations/",
  status: "/api/business/ai-requests/",
  foodRec: "/api/business/food-recognition/",
  login: "/api/identity/users/login/",
  register: "/api/identity/users/register/",
  foods: "/api/business/foods/",
};

let failed = 0;

function assert(cond, msg) {
  if (!cond) {
    console.error("FAIL:", msg);
    failed++;
  } else {
    console.log("OK  :", msg);
  }
}

// Config endpoints
assert(config.includes('llmRecommendations: "/api/business/ai/recommendations/"'), "config llmRecommendations");
assert(config.includes('aiRequestStatus: "/api/business/ai-requests/"'), "config aiRequestStatus");
assert(config.includes('foodRecognition: "/api/business/food-recognition/"'), "config foodRecognition");
assert(config.includes('login: "/api/identity/users/login/"'), "config login");
assert(config.includes('register: "/api/identity/users/register/"'), "config register");
assert(config.includes('foods: "/api/business/foods/"'), "config foods");
assert(!config.includes('"/api/business/nutrition/'), "config has no /nutrition/ prefix");

// LLM module uses correct paths (no /nutrition/)
assert(llm.includes("/api/business/ai/recommendations/"), "llm uses correct recommendations path");
assert(llm.includes("/api/business/ai-requests/"), "llm uses correct status path");
assert(!llm.includes("/nutrition/ai/"), "llm has no /nutrition/ai/ path");
assert(!llm.includes("localhost:8004"), "llm does not hardcode AI port");

// Vision module
assert(vision.includes("/api/business/food-recognition/"), "vision uses correct food-recognition path");
assert(vision.includes("/api/business/ai-requests/"), "vision uses correct status path");
assert(!vision.includes("/nutrition/food-recognition"), "vision has no /nutrition/food-recognition");
assert(!vision.includes("/nutrition/ai-requests"), "vision has no /nutrition/ai-requests");

// API module exposes new helpers and no longer uses AI_BASE
assert(api.includes("requestLlmRecommendation"), "api exposes requestLlmRecommendation");
assert(api.includes("getAiRequestStatus"), "api exposes getAiRequestStatus");
assert(api.includes("requestFoodRecognition"), "api exposes requestFoodRecognition");
assert(api.includes("confirmFoodRecognition"), "api exposes confirmFoodRecognition");
assert(!api.includes("cfg().AI_BASE"), "api no longer uses cfg().AI_BASE");

console.log("\n" + (failed === 0 ? "All route-alignment checks passed." : failed + " check(s) failed."));
process.exit(failed === 0 ? 0 : 1);
