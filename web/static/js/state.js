// Extracted from app.js during ES module split.
const state = {
  user: null,
  profiles: [],
  activeProfileId: null,
  activePage: 'overview',
  snapshot: null,
  snapshotLocation: '',
  snapshotLocationLabel: '',
  currentCoordinates: null,
  locationSelection: null,
  snapshotIsCached: false,
  snapshotCachedAt: null,
  destinationResult: null,
  // 'destination' follows a destination check; 'current' is set when the user
  // explicitly detects their device location. Null uses the normal fallback.
  chatLocationOverride: null,
  renderGeneration: 0,
  autoRefreshTimer: null,
  countdownTimer: null,
  nextRefreshAt: null,
  autoRefreshBusy: false,
  silentRefresh: false,
  notifications: [],
  notificationsEnabled: false,
  notificationTimer: null,
  notificationBusy: false,
  chat: [],
  room: 'Living room',
  plannerResult: null,
  plannerChecks: new Set(),
  topbarStatus: 'Checking air data',
  topbarTone: 'neutral',
  topbarBusy: false,
  topbarMeta: '',
};
const notificationStorageKey = () => `utilityforge:notifications:v1:${state.user?.id ?? 'anon'}`;
let signingOut = false;
const toastTimers = new Set();

export function getSigningOut() {
  return signingOut;
}

export function setSigningOut(value) {
  signingOut = value;
}

export { state, notificationStorageKey, signingOut, toastTimers };
