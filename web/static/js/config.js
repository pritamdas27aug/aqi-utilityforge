// Extracted from app.js during ES module split.
// The CAMS/Open-Meteo current model slot updates about hourly, so a shorter
// interval only re-fetches the same timestamp.
const AUTO_REFRESH_MS = 60 * 60 * 1000;
const NOTIFICATION_INTERVAL_MS = 60 * 60 * 1000;
const CACHED_SNAPSHOT_MAX_AGE_MS = 6 * 60 * 60 * 1000;
const API_TIMEOUT_MS = 45000;
// AI answers may wait for a local model up to OLLAMA_TIMEOUT_SECONDS (300s by
// default), so these calls need a longer budget than regular API requests.
const AI_REQUEST_TIMEOUT_MS = 6 * 60 * 1000;
const APP_TITLE = 'UtilityForge | Urban Air Quality Assistant';
const THEME_STORAGE_KEY = 'utilityforge:theme:v1';
const PAGE_LABELS = {
  overview: 'Overview',
  chat: 'Ask UtilityForge AI',
  'air-quality': 'Air Quality Monitor',
  destination: 'Destination Checker',
  planner: 'Daily Planner',
  indoor: 'Indoor Air Quality',
  family: 'Family Members',
  notifications: 'Notifications',
  settings: 'Settings & Privacy',
};

export { AUTO_REFRESH_MS, NOTIFICATION_INTERVAL_MS, CACHED_SNAPSHOT_MAX_AGE_MS, API_TIMEOUT_MS, AI_REQUEST_TIMEOUT_MS, APP_TITLE, THEME_STORAGE_KEY, PAGE_LABELS };
