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
const notificationStorageKey = () => `utilityforge:notifications:v1:${state.user?.id ?? 'anon'}`;
let signingOut = false;
const toastTimers = new Set();

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

const THEME_STORAGE_KEY = 'utilityforge:theme:v1';
function storedTheme() {
  try { return localStorage.getItem(THEME_STORAGE_KEY); } catch (_error) { return null; }
}
function applyTheme(value, persist = false) {
  const systemDark = window.matchMedia?.('(prefers-color-scheme: dark)').matches === true;
  const theme = value === 'dark' || value === 'light' ? value : (systemDark ? 'dark' : 'light');
  document.documentElement.dataset.theme = theme;
  const themeMeta = $('meta[name="theme-color"]');
  if (themeMeta) themeMeta.content = theme === 'dark' ? '#0a101c' : '#faf8ff';
  const next = theme === 'dark' ? 'light' : 'dark';
  const label = `Switch to ${next} mode`;
  $$('[data-theme-toggle]').forEach(button => {
    button.setAttribute('aria-label', label);
    button.setAttribute('title', label);
    button.setAttribute('aria-pressed', String(theme === 'dark'));
    const labelNode = $('[data-theme-toggle-label]', button);
    if (labelNode) labelNode.textContent = label;
    const iconNode = $('.material-symbols-outlined', button);
    if (iconNode) iconNode.textContent = theme === 'dark' ? 'light_mode' : 'dark_mode';
  });
  if (persist) {
    try { localStorage.setItem(THEME_STORAGE_KEY, theme); } catch (_error) {}
  }
}
applyTheme(storedTheme());

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, char => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[char]));
}

function csrfToken() {
  const match = document.cookie.match(/(?:^|; )utilityforge_csrf=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : '';
}

async function api(path, options = {}) {
  const { timeout = API_TIMEOUT_MS, signal, ...requestOptions } = options;
  const headers = new Headers(requestOptions.headers || {});
  if (requestOptions.body !== undefined) headers.set('Content-Type', 'application/json');
  if (!['GET', 'HEAD'].includes((requestOptions.method || 'GET').toUpperCase())) {
    headers.set('X-CSRF-Token', csrfToken());
  }
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeout);
  if (signal) signal.addEventListener('abort', () => controller.abort(), { once: true });
  try {
    const response = await fetch(path, {
      ...requestOptions,
      headers,
      credentials: 'same-origin',
      signal: controller.signal,
    });
    const contentType = response.headers.get('content-type') || '';
    const body = contentType.includes('application/json') ? await response.json() : await response.text();
    if (!response.ok) {
      const message = typeof body === 'object' && body ? (body.detail || body.message) : body;
      throw new Error(message || `The request failed (${response.status}).`);
    }
    return body;
  } catch (error) {
    if (error.name === 'AbortError') throw new Error('The request took too long. Check your connection and try again.');
    throw error;
  } finally {
    window.clearTimeout(timer);
  }
}

function toast(message, type = 'info') {
  const region = $('#toast-region');
  const item = document.createElement('div');
  item.className = `toast ${type}`;
  item.textContent = message;
  region.appendChild(item);
  const timer = window.setTimeout(() => {
    toastTimers.delete(timer);
    item.remove();
  }, 4300);
  toastTimers.add(timer);
}

function clearToasts() {
  toastTimers.forEach(timer => window.clearTimeout(timer));
  toastTimers.clear();
  const region = $('#toast-region');
  if (region) region.replaceChildren();
}

function setBusy(button, busy, label = 'Please wait…') {
  if (!button) return;
  if (busy) {
    button.dataset.hadFocus = document.activeElement === button ? 'true' : '';
    button.dataset.originalText = button.innerHTML;
    button.disabled = true;
    button.setAttribute('aria-busy', 'true');
    button.innerHTML = `<span class="spinner"></span><span>${escapeHtml(label)}</span>`;
  } else {
    button.disabled = false;
    button.removeAttribute('aria-busy');
    if (button.dataset.originalText) button.innerHTML = button.dataset.originalText;
    if (button.dataset.hadFocus === 'true' && button.isConnected) {
      button.focus({ preventScroll: true });
    }
    delete button.dataset.hadFocus;
  }
}

function showAuthMessage(message, success = false) {
  const box = $('#auth-message');
  box.textContent = message;
  box.classList.remove('hidden', 'success');
  if (success) box.classList.add('success');
}

function clearAuthMessage() {
  $('#auth-message').classList.add('hidden');
}

function setAuthTab(tab) {
  const isLogin = tab === 'login';
  const isForgot = tab === 'forgot';
  const isReset = tab === 'reset';
  const isRegister = tab === 'register';
  const loginTabActive = isLogin || isForgot || isReset;
  $('#login-tab').classList.toggle('active', loginTabActive);
  $('#register-tab').classList.toggle('active', isRegister);
  $('#login-tab').setAttribute('aria-pressed', String(loginTabActive));
  $('#register-tab').setAttribute('aria-pressed', String(isRegister));
  $('#login-form').classList.toggle('hidden', !isLogin);
  $('#forgot-password-form').classList.toggle('hidden', !isForgot);
  $('#reset-password-form').classList.toggle('hidden', !isReset);
  $('#register-form').classList.toggle('hidden', !isRegister);
  $('#auth-title').textContent = isForgot ? 'Recover your password' : isReset ? 'Answer your recovery question' : isLogin ? 'Welcome back' : 'Create your household account';
  $('#auth-subtitle').textContent = isForgot
    ? 'Enter your username to see your recovery question.'
    : isReset
      ? 'Answer correctly, then choose a strong new password.'
      : isLogin
        ? 'Sign in to continue to your household dashboard.'
        : 'Set up your profile first. You can add family members later.';
  clearAuthMessage();
  if (!isReset) {
    const questionBox = $('#reset-question');
    if (questionBox) {
      questionBox.textContent = '';
      questionBox.classList.add('hidden');
    }
    const tokenInput = $('#reset-token');
    if (tokenInput) tokenInput.value = '';
  }
}

function clearAuthForms() {
  ['#login-form', '#forgot-password-form', '#reset-password-form', '#register-form'].forEach(selector => $(selector)?.reset());
  const tokenInput = $('#reset-token');
  if (tokenInput) tokenInput.value = '';
  const questionBox = $('#reset-question');
  if (questionBox) {
    questionBox.textContent = '';
    questionBox.classList.add('hidden');
  }
  $$('[data-toggle-password]').forEach(button => {
    const input = document.getElementById(button.dataset.togglePassword);
    if (input) input.type = 'password';
    button.textContent = 'Show password';
  });
}

function showApp() {
  $('#auth-screen').classList.add('hidden');
  $('#app-shell').classList.remove('hidden');
  $('#sidebar-user-name').textContent = state.user.display_name;
  $('#sidebar-avatar').textContent = (state.user.display_name || 'U').trim().slice(0, 1).toUpperCase();
  renderProfileSelector();
  closeAccountMenu();
  navigate(state.activePage, false);
}

function showAuth() {
  closeMobileNav();
  closeAccountMenu();
  $('#app-shell').classList.add('hidden');
  $('#auth-screen').classList.remove('hidden');
  document.title = APP_TITLE;
  setAuthTab('login');
}

function activeProfile() {
  return state.profiles.find(profile => profile.id === Number(state.activeProfileId)) || state.profiles[0] || null;
}

function isSelfProfile(profile = activeProfile()) {
  return Boolean(profile?.is_primary);
}

function profileRelationship(profile) {
  if (isSelfProfile(profile)) return 'You';
  return profile?.relationship || 'Family member';
}

function selectedChatProfile() {
  const selectedId = Number($('#chat-profile')?.value);
  return state.profiles.find(item => item.id === selectedId) || activeProfile();
}

function chatOutdoorPrompt(profile) {
  if (isSelfProfile(profile)) return 'Should I play outdoors today? What information should I review first?';
  return `For ${profile?.member_name || 'the selected person'}, should they play outdoors today? What information should I review first?`;
}

function chatOutdoorLabel(profile) {
  return isSelfProfile(profile) ? 'Should I play outdoors?' : 'Should they play outdoors?';
}

function chatPrivacyOwner(profile) {
  if (isSelfProfile(profile)) return 'Your';
  return profile?.member_name ? `${profile.member_name}’s` : "The selected family member's";
}

function chatConsentText(profile) {
  const owner = isSelfProfile(profile)
    ? 'your'
    : `${profile?.member_name || 'the selected family member'}’s`;
  return `For this answer only, share ${owner} age and optional health notes with the AI model to tailor the general information. This does not provide a diagnosis.`;
}

function updateChatIdentityCopy() {
  const profile = selectedChatProfile();
  const selfSelected = isSelfProfile(profile);
  const setText = (selector, text) => {
    const node = $(selector);
    if (node) node.textContent = text;
  };
  setText('#chat-profile-label', selfSelected ? 'You' : 'Family member');
  setText(
    '#chat-privacy-owner',
    `${chatPrivacyOwner(profile)} age and health notes are included only when you explicitly select the sharing option for this question.`,
  );
  const outdoor = $('#chat-outdoor-shortcut');
  if (outdoor) {
    outdoor.dataset.prompt = chatOutdoorPrompt(profile);
    outdoor.textContent = chatOutdoorLabel(profile);
  }
  setText('#chat-consent-text', chatConsentText(profile));
}

const PAGE_LABELS = {
  overview: 'Overview', chat: 'Ask UtilityForge AI', 'air-quality': 'Air Quality Monitor',
  destination: 'Destination Checker', planner: 'Daily Planner', indoor: 'Indoor Air Quality',
  family: 'Family Members', notifications: 'Notifications', settings: 'Settings & Privacy',
};

function renderTopbar() {
  const context = $('#topbar-page-context');
  if (context) context.textContent = PAGE_LABELS[state.activePage] || 'Overview';

  const statusText = state.topbarStatus || 'No air data yet';
  const compact = isCompactLayout();
  const metaText = compact ? statusText : (state.topbarMeta || '');
  const label = state.snapshotLocationLabel || 'Set your location';
  const labelNode = $('#topbar-location-label');
  if (labelNode) {
    labelNode.textContent = label;
    labelNode.title = label;
  }
  const chip = $('#topbar-location-button');
  if (chip) {
    chip.classList.toggle('is-empty', !state.snapshotLocationLabel);
    chip.classList.toggle('is-busy', Boolean(state.topbarBusy));
    chip.setAttribute('aria-busy', String(Boolean(state.topbarBusy)));
    chip.setAttribute('aria-label', `Choose a location. ${label}${metaText ? `, ${metaText}` : ''}`);
  }
  const meta = $('#topbar-location-meta');
  if (meta) meta.textContent = metaText;

  const status = $('#aqi-status');
  if (status) {
    status.dataset.tone = state.topbarTone || 'neutral';
    status.setAttribute('aria-label', statusText);
  }
  const statusLabel = $('#aqi-status-label');
  if (statusLabel) statusLabel.textContent = statusText;
  const countdown = $('#aqi-refresh-countdown');
  if (countdown) {
    const text = refreshCountdownText();
    countdown.textContent = text;
    countdown.hidden = !text;
  }

  const userName = state.user?.display_name || 'User';
  if ($('#topbar-user-name')) $('#topbar-user-name').textContent = userName;
  if ($('#topbar-user-avatar')) $('#topbar-user-avatar').textContent = userName.trim().slice(0, 1).toUpperCase();
  if ($('#account-display-name')) $('#account-display-name').textContent = userName;
}

function setTopbarState({ status, tone, busy, meta } = {}) {
  if (status !== undefined) state.topbarStatus = status;
  if (tone !== undefined) state.topbarTone = tone;
  if (busy !== undefined) state.topbarBusy = busy;
  if (meta !== undefined) state.topbarMeta = meta;
  renderTopbar();
}

function snapshotStatus(snapshot) {
  const current = snapshot?.model?.current || {};
  const aqi = current.us_aqi;
  const match = String(current.time || '').match(/T(\d{2}:\d{2})/);
  if (state.snapshotIsCached) return { status: 'Saved · updating', tone: 'warn', busy: false };
  return {
    status: aqi === null || aqi === undefined ? 'No model AQI returned' : `Updated${match ? ` ${match[1]}` : ''}`,
    tone: snapshot?.model?.current_tone || 'neutral',
    busy: false,
  };
}

function locationMeta() {
  const base = state.locationSelection?.mode === 'coordinates'
    ? 'Device location'
    : state.locationSelection?.mode === 'city' ? 'Search result' : '';
  if (state.snapshotIsCached && state.snapshotCachedAt) {
    const savedAt = new Date(state.snapshotCachedAt);
    if (!Number.isNaN(savedAt.getTime())) {
      const time = savedAt.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
      return `${base ? `${base} · ` : ''}Saved ${time}`;
    }
  }
  return base;
}

function providerLabel(value) {
  return String(value || '').toLowerCase() === 'local_fallback' ? 'Local fallback' : 'AI model';
}

function formatCountdown(milliseconds) {
  const total = Math.max(0, Math.ceil(milliseconds / 1000));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const seconds = total % 60;
  return hours
    ? `${hours}:${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`
    : `${minutes}:${String(seconds).padStart(2, '0')}`;
}

function refreshCountdownText() {
  if (state.autoRefreshBusy) return 'updating…';
  if (!state.nextRefreshAt) return '';
  return `next update in ${formatCountdown(state.nextRefreshAt - Date.now())}`;
}

function updateRefreshCountdown() {
  const countdown = $('#aqi-refresh-countdown');
  if (!countdown) return;
  const text = refreshCountdownText();
  countdown.textContent = text;
  countdown.hidden = !text;
  countdown.title = `Air quality refreshes automatically every hour${text ? `. ${text}` : ''}.`;
}

function noteAutoRefresh() {
  state.nextRefreshAt = Date.now() + AUTO_REFRESH_MS;
  updateRefreshCountdown();
}

function ensureAutoRefresh() {
  if (state.autoRefreshTimer) return;
  noteAutoRefresh();
  state.countdownTimer = window.setInterval(updateRefreshCountdown, 1000);
  state.autoRefreshTimer = window.setInterval(runAutoRefresh, AUTO_REFRESH_MS);
}

function stopAutoRefresh() {
  if (state.autoRefreshTimer) window.clearInterval(state.autoRefreshTimer);
  if (state.countdownTimer) window.clearInterval(state.countdownTimer);
  state.autoRefreshTimer = null;
  state.countdownTimer = null;
  state.nextRefreshAt = null;
  state.autoRefreshBusy = false;
  updateRefreshCountdown();
}

async function runAutoRefresh() {
  if (state.autoRefreshBusy) return;
  state.autoRefreshBusy = true;
  updateRefreshCountdown();
  try {
    await refreshSelectedAirQuality({ quiet: true });
  } catch (_error) {
    // The load function already marked the topbar as failed; keep the saved reading visible.
  } finally {
    state.autoRefreshBusy = false;
    if (state.autoRefreshTimer) noteAutoRefresh();
    else updateRefreshCountdown();
  }
}

function refreshAirQualityViews() {
  // Auto-refresh should not rebuild pages that do not consume the air-quality
  // snapshot, and must not wipe a field the user is currently editing.
  if (!['overview', 'air-quality'].includes(state.activePage)) {
    updateRefreshCountdown();
    return;
  }
  const active = document.activeElement;
  const editing = active && $('#page-view')?.contains(active) && ['INPUT', 'TEXTAREA', 'SELECT'].includes(active.tagName);
  if (editing && state.activePage === 'air-quality') {
    // Keep the field the user is typing in, but still show the freshly fetched
    // snapshot in the results panel instead of leaving the old timestamp visible.
    const target = $('#aqi-results');
    if (target && state.snapshot) target.innerHTML = sourceSnapshot(state.snapshot);
    updateRefreshCountdown();
    return;
  }
  if (editing) {
    updateRefreshCountdown();
    return;
  }
  renderCurrentPage();
}

function renderProfileSelector() {
  const select = $('#active-profile-select');
  if (!select) return;
  select.setAttribute('aria-label', 'Guidance for: select a household profile');
  select.innerHTML = state.profiles.map(profile =>
    `<option value="${profile.id}">${escapeHtml(profile.member_name)} · ${escapeHtml(isSelfProfile(profile) ? 'You' : (profile.relationship || 'Family'))}</option>`
  ).join('');
  if (state.activeProfileId) select.value = String(state.activeProfileId);
  if (!state.profiles.length) {
    select.innerHTML = '<option value="" disabled>No family profiles available</option>';
    select.disabled = true;
  } else {
    select.disabled = false;
  }
  renderTopbar();
}

async function loadProfiles() {
  const data = await api('/api/profiles');
  state.profiles = data.profiles || [];
  if (!state.profiles.length) throw new Error('No household profile is attached to this account. Contact support before changing your database.');
  if (!state.profiles.some(profile => profile.id === Number(state.activeProfileId))) {
    state.activeProfileId = state.profiles[0].id;
  }
  renderProfileSelector();
}

function locationStorageKey() {
  return `utilityforge:last-location:v1:${state.user?.id || 'guest'}`;
}

function readSavedLocation() {
  try {
    const saved = JSON.parse(localStorage.getItem(locationStorageKey()) || 'null');
    if (!saved || !['city', 'coordinates'].includes(saved.mode)) return null;
    if (saved.mode === 'coordinates') {
      const latitude = Number(saved.latitude), longitude = Number(saved.longitude);
      if (!Number.isFinite(latitude) || !Number.isFinite(longitude) || Math.abs(latitude) > 90 || Math.abs(longitude) > 180) return null;
    } else if (!String(saved.city || '').trim()) return null;
    return saved;
  } catch (_error) {
    return null;
  }
}

function saveLocationSelection(selection, snapshot = state.snapshot) {
  // Store only the user-selected place and the last public air-quality response in this browser.
  // Coordinates are never sent to the account database and are not used for continuous tracking.
  try {
    const savedAt = snapshot && state.snapshotIsCached && state.snapshotCachedAt
      ? state.snapshotCachedAt
      : new Date().toISOString();
    const saved = {
      ...selection,
      snapshot: snapshot || null,
      saved_at: savedAt,
    };
    localStorage.setItem(locationStorageKey(), JSON.stringify(saved));
  } catch (_error) {
    toast('Your browser could not save the selected location. Allow site storage to keep it after refresh.', 'warning');
  }
}

function restoreCachedLocationState() {
  const saved = readSavedLocation();
  if (!saved) return null;

  state.locationSelection = saved;
  state.snapshotLocationLabel = saved.label || (saved.mode === 'coordinates'
    ? 'Your saved device location'
    : `${saved.city}, ${saved.region || ''}`.replace(/,\s*$/, ''));

  if (saved.mode === 'coordinates') {
    state.currentCoordinates = {
      latitude: Number(saved.latitude),
      longitude: Number(saved.longitude),
      accuracy: saved.accuracy ?? null,
    };
    state.snapshotLocation = `gps:${Number(saved.latitude).toFixed(4)}:${Number(saved.longitude).toFixed(4)}`;
  } else {
    state.currentCoordinates = null;
    state.snapshotLocation = `${String(saved.city).trim().toLowerCase()}|${String(saved.region || '').trim().toLowerCase()}`;
  }

  if (saved.snapshot && saved.snapshot.model) {
    const savedAt = Date.parse(saved.saved_at || '');
    const isFresh = Number.isFinite(savedAt) && Date.now() - savedAt <= CACHED_SNAPSHOT_MAX_AGE_MS;
    if (isFresh) {
      state.snapshot = saved.snapshot;
      state.snapshotIsCached = true;
      state.snapshotCachedAt = new Date(savedAt).toISOString();
    } else {
      state.snapshot = null;
      state.snapshotIsCached = false;
      state.snapshotCachedAt = null;
    }
  }
  return saved;
}

function clearSavedLocation() {
  try { localStorage.removeItem(locationStorageKey()); } catch (_error) {}
  state.locationSelection = null;
  state.currentCoordinates = null;
  state.snapshot = null;
  state.snapshotIsCached = false;
  state.snapshotCachedAt = null;
  state.snapshotLocation = '';
  state.snapshotLocationLabel = '';
  setTopbarState({ status: 'No air data yet', tone: 'neutral', busy: false, meta: '' });
  renderProfileSelector();
  renderCurrentPage();
  toast('Saved device location cleared. Your household city remains available.', 'success');
}

async function restorePreferredLocation() {
  const saved = readSavedLocation();
  if (saved?.mode === 'coordinates') {
    const coordinates = { latitude: Number(saved.latitude), longitude: Number(saved.longitude), accuracy: saved.accuracy ?? null };
    state.locationSelection = saved;
    state.currentCoordinates = coordinates;
    await loadSnapshotForCoordinates(coordinates, { quiet: true, persist: true, label: saved.label || 'Your saved device location', preserveCachedOnEmpty: true });
    return;
  }
  if (saved?.mode === 'city') {
    state.locationSelection = saved;
    await loadSnapshot(saved.city, saved.region || '', { quiet: true, force: true, persist: true, preserveCachedOnEmpty: true });
    return;
  }
  const profile = activeProfile();
  if (profile) await loadSnapshot(profile.city, profile.state, { quiet: true, force: true, persist: false });
}

async function startSignedInSession(user) {
  // Reset account-scoped UI state before restoring this account's saved location.
  state.user = user;
  state.snapshot = null;
  state.snapshotIsCached = false;
  state.snapshotCachedAt = null;
  state.snapshotLocation = '';
  state.snapshotLocationLabel = '';
  state.currentCoordinates = null;
  state.locationSelection = null;
  state.destinationResult = null;
  state.chatLocationOverride = null;
  state.chat = [];
  state.plannerResult = null;
  state.plannerChecks.clear();
  await loadProfiles();
  // Restore the last successful result before the background refresh begins.
  restoreCachedLocationState();
  if (state.snapshot) {
    setTopbarState({ ...snapshotStatus(state.snapshot), meta: locationMeta(), busy: true });
  } else {
    setTopbarState({ status: 'Checking air data', tone: 'neutral', busy: true, meta: '' });
  }
  showApp();
  // Notification setup does not depend on the air-quality refresh, so start it
  // before any slow geocoding or model request.
  restoreNotificationPreference();
  registerNotificationWorker().then(() => {
    if (state.notificationsEnabled) startHourlyNotifications();
  }).catch(() => {});
  if (state.notificationsEnabled) startHourlyNotifications();
  try {
    await restorePreferredLocation();
  } catch (error) {
    if (state.snapshot) {
      setTopbarState({ status: 'Saved · refresh failed', tone: 'bad', busy: false, meta: 'Last saved' });
      toast(`Showing your last saved air-quality result. The latest refresh failed: ${error.message}`, 'warning');
      renderCurrentPage();
    } else {
      setTopbarState({ status: 'Refresh failed', tone: 'bad', busy: false, meta: '' });
      toast(`Location refresh failed: ${error.message}. Showing your household city instead.`, 'warning');
      const profile = activeProfile();
      if (profile) loadSnapshot(profile.city, profile.state, { quiet: true, persist: false }).catch(() => {});
    }
  }
  ensureAutoRefresh();
}

async function boot() {
  try {
    const result = await api('/api/me');
    await startSignedInSession(result.user);
    const requestedPage = new URLSearchParams(window.location.search).get('page');
    if (requestedPage && PAGE_LABELS[requestedPage]) navigate(requestedPage);
  } catch (_error) {
    showAuth();
  }
}

if ('serviceWorker' in navigator) {
  navigator.serviceWorker.addEventListener('message', event => {
    if (event.data?.type === 'utilityforge:open-notifications' && state.user) navigate('notifications');
  });
}

$('#login-tab').addEventListener('click', () => setAuthTab('login'));
$('#register-tab').addEventListener('click', () => setAuthTab('register'));

$$('[data-toggle-password]').forEach(button => {
  button.addEventListener('click', () => {
    const input = document.getElementById(button.dataset.togglePassword);
    const show = input.type === 'password';
    input.type = show ? 'text' : 'password';
    button.textContent = show ? 'Hide password' : 'Show password';
  });
});

$('#login-form').addEventListener('submit', async event => {
  event.preventDefault();
  clearAuthMessage();
  const button = $('button[type="submit"]', event.currentTarget);
  setBusy(button, true, 'Signing in');
  const form = new FormData(event.currentTarget);
  try {
    const result = await api('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({
        username: form.get('username'),
        password: form.get('password'),
        remember_me: $('#remember-me').checked,
      }),
    });
    await startSignedInSession(result.user);
    toast('Welcome back to UtilityForge.', 'success');
  } catch (error) {
    showAuthMessage(error.message);
  } finally {
    setBusy(button, false);
  }
});

$('#forgot-password-link')?.addEventListener('click', () => {
  setAuthTab('forgot');
  $('#forgot-username')?.focus();
});
$('#forgot-back')?.addEventListener('click', () => setAuthTab('login'));
$('#reset-back')?.addEventListener('click', () => setAuthTab('login'));

$('#forgot-password-form').addEventListener('submit', async event => {
  event.preventDefault();
  clearAuthMessage();
  const formElement = event.currentTarget;
  const button = $('button[type="submit"]', formElement);
  const username = new FormData(formElement).get('username');
  setBusy(button, true, 'Finding question');
  try {
    const result = await api('/api/auth/recovery-question', {
      method: 'POST',
      body: JSON.stringify({ username }),
    });
    formElement.reset();
    $('#reset-token').value = result.reset_token;
    const questionBox = $('#reset-question');
    if (questionBox) {
      questionBox.textContent = `Recovery question: ${result.question}`;
      questionBox.classList.remove('hidden');
    }
    setAuthTab('reset');
    showAuthMessage(result.message, true);
    $('#reset-answer')?.focus();
  } catch (error) {
    showAuthMessage(error.message);
  } finally {
    setBusy(button, false);
  }
});

$('#reset-password-form').addEventListener('submit', async event => {
  event.preventDefault();
  clearAuthMessage();
  const button = $('button[type="submit"]', event.currentTarget);
  const form = new FormData(event.currentTarget);
  const password = String(form.get('password') || '');
  const answer = String(form.get('answer') || '');
  const token = String($('#reset-token')?.value || '');
  if (password !== String(form.get('confirm_password') || '')) {
    showAuthMessage('The passwords do not match. Please check both fields.');
    return;
  }
  if (!token) {
    showAuthMessage('This reset session is missing. Return to sign in and try again.');
    return;
  }
  setBusy(button, true, 'Saving password');
  try {
    const result = await api('/api/auth/reset-password', {
      method: 'POST',
      body: JSON.stringify({ token, answer, password, confirm_password: form.get('confirm_password') }),
    });
    clearAuthForms();
    setAuthTab('login');
    showAuthMessage(result.message, true);
    $('#login-username')?.focus();
  } catch (error) {
    showAuthMessage(error.message);
  } finally {
    setBusy(button?.isConnected ? button : null, false);
  }
});

$('#register-form').addEventListener('submit', async event => {
  event.preventDefault();
  clearAuthMessage();
  const button = $('button[type="submit"]', event.currentTarget);
  const form = new FormData(event.currentTarget);
  const password = String(form.get('password') || '');
  if (password !== String(form.get('confirm_password') || '')) {
    showAuthMessage('The passwords do not match. Please check both fields.');
    return;
  }
  setBusy(button, true, 'Creating account');
  try {
    const result = await api('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify({
        display_name: form.get('display_name'), username: form.get('username'),
        password, confirm_password: form.get('confirm_password'),
        age: Number(form.get('age')), city: form.get('city'), state: form.get('state'),
        medical_notes: form.get('medical_notes'),
        recovery_question: form.get('recovery_question'), recovery_answer: form.get('recovery_answer'),
      }),
    });
    await startSignedInSession(result.user);
    toast('Your UtilityForge account is ready.', 'success');
  } catch (error) {
    showAuthMessage(error.message);
  } finally {
    setBusy(button, false);
  }
});

async function signOut() {
  if (signingOut) return;
  signingOut = true;
  closeAccountMenu();
  try { await api('/api/auth/logout', { method: 'POST', body: '{}' }); }
  catch (error) { toast(error.message, 'error'); }
  stopAutoRefresh();
  stopHourlyNotifications();
  state.user = null;
  state.profiles = [];
  state.activeProfileId = null;
  state.snapshot = null;
  state.snapshotIsCached = false;
  state.snapshotCachedAt = null;
  state.snapshotLocation = '';
  state.snapshotLocationLabel = '';
  state.topbarStatus = 'No air data yet';
  state.topbarTone = 'neutral';
  state.topbarBusy = false;
  state.topbarMeta = '';
  state.currentCoordinates = null;
  state.locationSelection = null;
  state.destinationResult = null;
  state.chatLocationOverride = null;
  state.chat = [];
  state.activePage = 'overview';
  clearAuthForms();
  clearToasts();
  showAuth();
  toast('You have signed out.', 'success');
  signingOut = false;
  $('#login-username')?.focus();
}
$('#account-signout')?.addEventListener('click', signOut);

function openAccountMenu() {
  const menu = $('#account-dropdown');
  if (!menu) return;
  menu.hidden = false;
  $('#account-button')?.setAttribute('aria-expanded', 'true');
  menu.querySelector('button')?.focus();
}

function closeAccountMenu({ returnFocus = false } = {}) {
  const menu = $('#account-dropdown');
  if (!menu) return;
  const wasOpen = !menu.hidden;
  menu.hidden = true;
  $('#account-button')?.setAttribute('aria-expanded', 'false');
  if (returnFocus && wasOpen) $('#account-button')?.focus();
}

$('#account-button')?.addEventListener('click', () => {
  const menu = $('#account-dropdown');
  if (menu.hidden) openAccountMenu(); else closeAccountMenu();
});
$('#account-settings')?.addEventListener('click', () => {
  closeAccountMenu();
  navigate('settings');
});
$('#account-menu')?.addEventListener('focusout', event => {
  if (!$('#account-menu').contains(event.relatedTarget)) closeAccountMenu();
});
$('#account-dropdown')?.addEventListener('keydown', event => {
  const items = $$('[role="menuitem"]', event.currentTarget);
  if (!items.length) return;
  const index = items.indexOf(document.activeElement);
  let next = null;
  if (event.key === 'ArrowDown') next = items[(index + 1 + items.length) % items.length];
  else if (event.key === 'ArrowUp') next = items[(index - 1 + items.length) % items.length];
  else if (event.key === 'Home') next = items[0];
  else if (event.key === 'End') next = items[items.length - 1];
  if (next) {
    event.preventDefault();
    next.focus();
  }
});
document.addEventListener('click', event => {
  if (!$('#account-menu').contains(event.target)) closeAccountMenu();
});

// Switching the guidance profile keeps the selected location so the air-quality
// result the user chose is not silently discarded.
$('#active-profile-select')?.addEventListener('change', event => {
  state.activeProfileId = Number(event.target.value);
  renderProfileSelector();
  const profile = activeProfile();
  if (profile) toast(`Viewing guidance for ${profile.member_name}.`, 'info');
  renderCurrentPage();
});

document.addEventListener('click', event => {
  if (!event.target.closest('[data-theme-toggle]')) return;
  const current = document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light';
  applyTheme(current === 'dark' ? 'light' : 'dark', true);
});

// The destination result is inserted dynamically, so delegate its assistant
// shortcut rather than binding it after every check.
document.addEventListener('click', event => {
  if (!event.target.closest('[data-ask-destination]') || !state.destinationResult) return;
  state.chatLocationOverride = 'destination';
  navigate('chat');
  const input = $('#chat-question');
  if (input) {
    input.value = 'Before travelling there, what should I check about the air quality and what precautions are reasonable?';
    input.focus();
  }
});

function navigate(page, updateHash = true) {
  const allowed = ['overview', 'chat', 'air-quality', 'destination', 'planner', 'indoor', 'family', 'notifications', 'settings'];
  state.activePage = allowed.includes(page) ? page : 'overview';
  $$('.nav-link').forEach(button => button.classList.toggle('active', button.dataset.page === state.activePage || (state.activePage === 'family' && button.dataset.page === 'family')));
  if (updateHash) history.replaceState(null, '', `#${state.activePage}`);
  document.title = APP_TITLE;
  closeMobileNav();
  closeAccountMenu();
  renderTopbar();
  renderCurrentPage({ focusHeading: true });
}

function isCompactLayout() {
  return window.matchMedia('(max-width: 900px)').matches;
}

function syncSidebarAccessibility() {
  const sidebar = $('#sidebar');
  if (!sidebar) return;
  if (isCompactLayout() && !sidebar.classList.contains('open')) {
    sidebar.setAttribute('inert', '');
    sidebar.setAttribute('aria-hidden', 'true');
  } else {
    sidebar.removeAttribute('inert');
    sidebar.removeAttribute('aria-hidden');
  }
}

function openMobileNav() {
  const sidebar = $('#sidebar');
  if (!sidebar) return;
  sidebar.classList.add('open');
  $('#mobile-scrim')?.classList.add('visible');
  syncSidebarAccessibility();
  $('#mobile-menu')?.setAttribute('aria-expanded', 'true');
  sidebar.querySelector('.nav-link')?.focus();
}

function closeMobileNav({ returnFocus = false } = {}) {
  const sidebar = $('#sidebar');
  if (!sidebar) return;
  const wasOpen = sidebar.classList.contains('open');
  sidebar.classList.remove('open');
  $('#mobile-scrim')?.classList.remove('visible');
  syncSidebarAccessibility();
  $('#mobile-menu')?.setAttribute('aria-expanded', 'false');
  if (returnFocus && wasOpen) $('#mobile-menu')?.focus();
}

$$('.nav-link').forEach(button => button.addEventListener('click', () => navigate(button.dataset.page)));
$('#mobile-menu')?.addEventListener('click', () => {
  if ($('#sidebar').classList.contains('open')) closeMobileNav({ returnFocus: true });
  else openMobileNav();
});
$('#mobile-scrim')?.addEventListener('click', () => closeMobileNav({ returnFocus: true }));
$('#topbar-location-button')?.addEventListener('click', () => navigate('air-quality'));

document.addEventListener('keydown', event => {
  if (event.key === 'Escape') {
    if (!$('#account-dropdown').hidden) {
      closeAccountMenu({ returnFocus: true });
      event.preventDefault();
      return;
    }
    if ($('#sidebar').classList.contains('open')) {
      closeMobileNav({ returnFocus: true });
      event.preventDefault();
    }
    return;
  }
  if (event.key !== 'Tab') return;
  const sidebar = $('#sidebar');
  if (!sidebar?.classList.contains('open')) return;
  const focusable = $$('a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])', sidebar);
  if (!focusable.length) return;
  const first = focusable[0];
  const last = focusable[focusable.length - 1];
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first.focus();
  }
});

window.addEventListener('resize', () => { syncSidebarAccessibility(); renderTopbar(); });
syncSidebarAccessibility();

function pageHeader(kicker, title, subtitle, action = '') {
  return `<div class="page-heading"><div class="page-heading-copy"><span class="eyebrow">${escapeHtml(kicker)}</span><h1>${escapeHtml(title)}</h1><p>${escapeHtml(subtitle)}</p></div>${action ? `<div class="heading-actions">${action}</div>` : ''}</div>`;
}

function icon(name) { return `<span class="material-symbols-outlined" aria-hidden="true">${name}</span>`; }

function sourceSnapshot(snapshot) {
  if (!snapshot) return '';
  const model = snapshot.model || {};
  const isCached = snapshot === state.snapshot && state.snapshotIsCached;
  const location = model.location || snapshot.resolved_location || {};
  const locationLabel = snapshot.location_mode === 'browser_geolocation'
    ? 'Your saved device location'
    : [location.name || snapshot.city, location.state || snapshot.state, location.country].filter(Boolean).join(', ');
  const current = model.current || {};
  const modelAqi = current.us_aqi;
  const modelTime = current.time || 'Time not supplied';
  const hasAqi = modelAqi !== null && modelAqi !== undefined;
  const category = model.current_category || 'Category not available';
  const tone = model.current_tone || 'neutral';
  const conditionCopy = tone === 'bad'
    ? 'The model estimate is in an unhealthy range. Consider reducing prolonged or strenuous outdoor activity and review local public-health guidance.'
    : tone === 'warn'
      ? 'The model estimate is elevated. People who are unusually sensitive to air pollution may wish to take extra care with prolonged outdoor exertion.'
      : tone === 'good'
        ? 'The model estimate is in the good range. Continue checking conditions because air quality can change through the day.'
        : 'Review the latest model data and its timestamp before making outdoor plans.';
  const alertIcon = tone === 'bad' ? 'warning' : tone === 'warn' ? 'info' : tone === 'good' ? 'check_circle' : 'air';
  const alertMarkup = hasAqi ? `<div class="aqi-condition-banner ${tone}">${icon(alertIcon)}<div><strong>${escapeHtml(category)} · US AQI ${escapeHtml(modelAqi)}</strong><p>${escapeHtml(conditionCopy)}</p></div></div>` : '';
  const forecast = (model.forecast || []).filter(item => !modelTime || item.time >= modelTime).slice(0, 10);
  const forecastMarkup = forecast.length ? `<section class="card forecast-card" style="margin-top:16px"><div class="card-title-row"><div><h3 class="card-title">Upcoming air-quality outlook</h3><p class="card-subtitle">Model forecast · US AQI scale · not station measurements</p></div><span class="pill teal">${escapeHtml(model.model_domain || 'CAMS model')}</span></div><div class="forecast-strip" role="region" aria-label="Air-quality forecast" tabindex="0">${forecast.map(item => `<div class="forecast-hour"><strong>${escapeHtml((item.time || '').replace('T', ' '))}</strong><span>${item.us_aqi === null || item.us_aqi === undefined ? '—' : escapeHtml(item.us_aqi)}</span><small>US AQI</small>${item.pm2_5 === null || item.pm2_5 === undefined ? '' : `<small>PM2.5 ${escapeHtml(item.pm2_5)}</small>`}</div>`).join('')}</div></section>` : '';
  const metricCards = [['PM2.5', current.pm2_5, model.current_units?.pm2_5], ['PM10', current.pm10, model.current_units?.pm10], ['NO₂', current.nitrogen_dioxide, model.current_units?.nitrogen_dioxide], ['O₃', current.ozone, model.current_units?.ozone], ['SO₂', current.sulphur_dioxide, model.current_units?.sulphur_dioxide], ['CO', current.carbon_monoxide, model.current_units?.carbon_monoxide]]
    .filter(([, value]) => value !== null && value !== undefined)
    .slice(0, 6)
    .map(([label, value, unit]) => `<div class="metric-card"><div class="metric-label">${label}</div><div class="metric-value" style="font-size:20px">${escapeHtml(value)}</div><div class="metric-note">${escapeHtml(unit || 'Unit not supplied')}</div></div>`).join('');
  const accuracyNote = snapshot.location_mode === 'browser_geolocation'
    ? `Device coordinates saved in this browser for refreshes${location.accuracy ? ` · reported accuracy ${Math.round(Number(location.accuracy))} m` : ''}. This is a model estimate, not an indoor reading.`
    : (model.location_note || 'A city-level model estimate. Local conditions can differ from the city-centre model point.');
  const cachedAt = state.snapshotCachedAt ? new Date(state.snapshotCachedAt) : null;
  const cachedLabel = cachedAt && !Number.isNaN(cachedAt.getTime()) ? cachedAt.toLocaleString() : '';
  const cachedNote = isCached
    ? `Showing your last saved result${cachedLabel ? ` from ${cachedLabel}` : ''} while UtilityForge checks for an update.`
    : '';
  const modelPanel = `<section class="data-source-card model-source-card tone-${escapeHtml(tone)}">
      <div class="data-source-head"><div><span class="eyebrow-pill">GLOBAL MODEL ESTIMATE</span><h3 style="margin-top:9px">Air quality near ${escapeHtml(locationLabel || 'the selected location')}</h3><p class="location-coordinate-note">${escapeHtml(accuracyNote)}</p></div><span class="pill ${hasAqi ? tone : 'warn'}">${hasAqi ? (isCached ? 'Saved estimate · updating' : 'Estimate available') : 'No estimate'}</span></div>
      ${hasAqi ? `<div class="model-aqi-summary ${tone}"><div><div class="metric-caption">Modelled US AQI</div><div class="metric-value model-aqi-large">${escapeHtml(modelAqi)}</div><span class="pill ${tone}">${escapeHtml(category)}</span><div class="metric-note" style="margin-top:9px">Model timestamp: ${escapeHtml(modelTime)}</div>${cachedNote ? `<div class="cached-reading-note">${escapeHtml(cachedNote)}</div>` : ''}</div><div class="aqi-meter aqi-meter-${escapeHtml(tone)}"><div class="aqi-meter-inner"><strong>${escapeHtml(modelAqi)}</strong><span>US AQI</span></div></div></div>${alertMarkup}` : `<div class="empty-state"><div>${icon('cloud_off')}</div><strong>No model reading returned</strong><p>${escapeHtml(snapshot.model_error || 'The global model did not return a current value for this location. Try again shortly or choose a nearby larger city.')}</p></div>`}
      ${metricCards ? `<div class="grid grid-3 pollutant-grid">${metricCards}</div>` : ''}
      <div class="source-meta">Source: ${escapeHtml(model.source || 'Open-Meteo Air Quality API / CAMS')}. The value uses the US AQI scale; it is a model estimate, not an official national AQI or a station measurement. <a href="${escapeHtml(model.source_url || 'https://open-meteo.com/en/docs/air-quality-api')}" target="_blank" rel="noopener">Source details</a>.</div>
    </section>`;
  return `${modelPanel}${forecastMarkup}`;
}

function formatSnapshotSummary(snapshot) {
  if (!snapshot) return 'No air-quality data has been checked yet.';
  const current = snapshot.model?.current || {};
  if (current.us_aqi === null || current.us_aqi === undefined) return 'No model AQI estimate returned';
  return `Modelled US AQI ${current.us_aqi} · ${snapshot.model?.current_category || 'Category unavailable'} · ${current.time || 'Timestamp unavailable'}`;
}

async function loadSnapshot(city, region, options = {}) {
  const quiet = options.quiet === true || state.silentRefresh === true;
  const key = `${city.trim().toLowerCase()}|${region.trim().toLowerCase()}`;
  if (!options.transient && !options.force && state.snapshot && state.snapshotLocation === key) return state.snapshot;
  if (!options.transient) setTopbarState({ busy: true, status: 'Checking air data', tone: 'neutral' });
  if (!quiet) toast(`Checking model air-quality data for ${city}, ${region}…`, 'info');
  try {
    const snapshot = await api('/api/air-quality', { method: 'POST', body: JSON.stringify({ city, state: region }) });
    // A transient check (for example the destination page) must not replace the
    // user's selected location or the shared air-quality snapshot.
    if (options.transient) {
      if (!quiet) toast('Air-quality model check completed. Review the source and timestamp.', 'success');
      return snapshot;
    }
    const hasCurrentEstimate = snapshot?.model?.current?.us_aqi !== null && snapshot?.model?.current?.us_aqi !== undefined;
    const hasPreviousEstimate = state.snapshot?.model?.current?.us_aqi !== null && state.snapshot?.model?.current?.us_aqi !== undefined;
    if (!(options.preserveCachedOnEmpty && !hasCurrentEstimate && hasPreviousEstimate && state.snapshotLocation === key)) {
      state.snapshot = snapshot;
      state.snapshotIsCached = false;
      state.snapshotCachedAt = null;
    } else {
      state.snapshotIsCached = true;
      if (!quiet) toast('The latest model response had no AQI value. Keeping the last successful reading visible.', 'warning');
    }
    state.snapshotLocation = key;
    state.currentCoordinates = null;
    state.locationSelection = { mode: 'city', city: city.trim(), region: region.trim() };
    state.snapshotLocationLabel = `${city}, ${region}`.replace(/,\s*$/, '');
    setTopbarState({ ...snapshotStatus(state.snapshot), meta: locationMeta() });
    noteAutoRefresh();
    if (options.persist !== false) saveLocationSelection(state.locationSelection, state.snapshot);
    if (!quiet) toast('Air-quality model check completed. Review the source and timestamp.', 'success');
    if (options.render !== false) refreshAirQualityViews();
    return snapshot;
  } catch (error) {
    setTopbarState({ status: state.snapshot ? 'Saved · refresh failed' : 'Refresh failed', tone: 'bad', busy: false });
    if (!quiet) toast(error.message, 'error');
    throw error;
  }
}

async function loadSnapshotForCoordinates(coordinates, options = {}) {
  const clean = {
    latitude: Number(coordinates.latitude),
    longitude: Number(coordinates.longitude),
    accuracy: coordinates.accuracy === null || coordinates.accuracy === undefined ? null : Number(coordinates.accuracy),
  };
  if (!Number.isFinite(clean.latitude) || !Number.isFinite(clean.longitude)) throw new Error('The saved device location is invalid. Please detect your location again.');
  const key = `gps:${clean.latitude.toFixed(4)}:${clean.longitude.toFixed(4)}`;
  const previousSnapshot = state.snapshot;
  const previousKey = state.snapshotLocation;
  const previousHasEstimate = previousSnapshot?.model?.current?.us_aqi !== null && previousSnapshot?.model?.current?.us_aqi !== undefined;
  state.currentCoordinates = clean;
  state.locationSelection = { mode: 'coordinates', ...clean, label: options.label || 'Your saved device location' };
  state.snapshotLocation = key;
  state.snapshotLocationLabel = options.label || 'Your saved device location';
  setTopbarState({ busy: true, status: 'Refreshing device location', tone: 'neutral', meta: locationMeta() });
  // Save the user's explicit location choice before the network request so it survives a temporary API outage.
  if (options.persist !== false && !options.quiet) saveLocationSelection(state.locationSelection, null);
  try {
    const snapshot = await api('/api/air-quality/coordinates', { method: 'POST', body: JSON.stringify(clean) });
    const hasCurrentEstimate = snapshot?.model?.current?.us_aqi !== null && snapshot?.model?.current?.us_aqi !== undefined;
    if (!(options.preserveCachedOnEmpty && !hasCurrentEstimate && previousHasEstimate && previousKey === key)) {
      state.snapshot = snapshot;
      state.snapshotIsCached = false;
      state.snapshotCachedAt = null;
    } else {
      state.snapshot = previousSnapshot;
      state.snapshotIsCached = true;
      if (!options.quiet) toast('The latest model response had no AQI value. Keeping the last successful reading visible.', 'warning');
    }
    if (options.persist !== false) saveLocationSelection(state.locationSelection, state.snapshot);
    setTopbarState({ ...snapshotStatus(state.snapshot), meta: locationMeta() });
    noteAutoRefresh();
    if (options.render !== false) refreshAirQualityViews();
    if (!options.quiet) toast('Your saved device location has been refreshed with the latest available model data.', 'success');
    return snapshot;
  } catch (error) {
    if (previousKey !== key) {
      state.snapshot = null;
      state.snapshotIsCached = false;
      state.snapshotCachedAt = null;
    } else if (state.snapshot) {
      state.snapshotIsCached = true;
    }
    setTopbarState({ status: state.snapshot ? 'Saved · refresh failed' : 'Refresh failed', tone: 'bad', busy: false, meta: state.snapshot ? 'Last saved' : '' });
    if (!options.quiet) toast(error.message, 'error');
    throw error;
  }
}

async function refreshSelectedAirQuality(options = {}) {
  const quiet = options.quiet === true;
  if (state.locationSelection?.mode === 'coordinates' && state.currentCoordinates) {
    return loadSnapshotForCoordinates(state.currentCoordinates, { force: true, quiet, persist: true, label: 'Your saved device location', preserveCachedOnEmpty: true });
  }
  const selected = state.locationSelection?.mode === 'city' ? state.locationSelection : null;
  const profile = activeProfile();
  const city = selected?.city || profile?.city;
  const region = selected?.region ?? profile?.state ?? '';
  if (!city) throw new Error('Choose a city or detect your device location first.');
  state.silentRefresh = quiet;
  try {
    return await loadSnapshot(city, region, { force: true, preserveCachedOnEmpty: true });
  } finally {
    state.silentRefresh = false;
  }
}

function dashboardPage() {
  const profile = activeProfile();
  if (!profile) return '<div class="empty-state">No household profile found.</div>';
  const greeting = new Date().getHours() < 12 ? 'Good morning' : new Date().getHours() < 17 ? 'Good afternoon' : 'Good evening';
  const snapshot = state.snapshot;
  const modelAqi = snapshot?.model?.current?.us_aqi;
  const hasModel = modelAqi !== undefined && modelAqi !== null;
  const locationLabel = state.snapshotLocationLabel || `${profile.city}, ${profile.state}`;
  const action = `<button class="button button-secondary" id="use-location-dashboard">${icon('my_location')} Use my location</button><button class="button button-primary" id="refresh-dashboard">${icon('refresh')} Refresh air data</button>`;
  return `${pageHeader('HOUSEHOLD AIR-QUALITY OVERVIEW', `${greeting}, ${profile.member_name.split(' ')[0]}!`, 'Check local conditions anywhere in the world, then decide what is practical for your household.', action)}
    <div class="dashboard-hero"><section class="welcome-panel"><span class="eyebrow-pill">YOUR FAMILY AIR-QUALITY COMPANION</span><h1>Breathe smarter. Live healthier.</h1><p>Use your saved device location or search for any city worldwide. UtilityForge shows the global model estimate, pollutant values and the time of the model update.</p></section><section class="last-sync-card tone-${escapeHtml(snapshot?.model?.current_tone || 'neutral')}"><div class="sync-top">${icon('public')} SELECTED LOCATION</div><strong>${escapeHtml(locationLabel)}</strong><small>${snapshot ? formatSnapshotSummary(snapshot) : 'No air-quality check has been completed yet.'}</small><div style="margin-top:13px"><span class="pill ${hasModel ? (snapshot?.model?.current_tone || 'good') : 'warn'}">${hasModel ? 'Global model estimate available' : 'Check air quality to load data'}</span></div><p class="small muted" style="margin-top:10px">When you grant location permission, the coordinates are saved only in this browser so a refresh can request fresh air-quality data for the same place. Clear them in Settings at any time.</p></section></div>
    ${snapshot ? sourceSnapshot(snapshot) : `<section class="card location-start-card"><div class="empty-state"><div>${icon('air')}</div><strong>Get air quality for your area</strong><p>Use the location button to request permission from your browser, or search for a city in India or anywhere else in the world.</p><div class="inline-actions"><button class="button button-primary" id="use-location-dashboard-empty">${icon('my_location')} Detect my location</button><button class="button button-secondary" data-go="air-quality">${icon('search')} Search a city</button></div></div></section>`}
    <div class="section-row"><div><h2>Practical actions for today</h2><p>General suggestions; check current local data before making plans.</p></div></div><div class="grid grid-3"><article class="recommendation-card"><span class="recommendation-icon">${icon('schedule')}</span><h3>Check before outdoor activity</h3><p>Review the latest model estimate and timestamp before exercising or planning children's outdoor activities. Conditions can vary across neighbourhoods.</p></article><article class="recommendation-card"><span class="recommendation-icon">${icon('home')}</span><h3>Reduce indoor pollution sources</h3><p>Use kitchen exhaust while cooking, avoid indoor smoking or burning, and clean settled dust with damp methods.</p></article><article class="recommendation-card"><span class="recommendation-icon">${icon('commute')}</span><h3>Plan fewer separate journeys</h3><p>Combine errands where practical and consider shared or public transport. Choose active travel only when outdoor conditions and the route are suitable.</p></article></div>
    <div class="section-row"><div><h2>Family wellness profiles</h2><p>Choose a household member to tailor your questions and daily guidance.</p></div><button class="button button-secondary" id="manage-family">${icon('group_add')} Manage family</button></div><div class="grid grid-4">${state.profiles.map(profileCardMini).join('')}</div>
    <div class="section-row"><div><h2>Quick actions</h2><p>Go directly to the tool you need.</p></div></div><div class="grid grid-4"><button class="quick-action" data-go="chat">${icon('auto_awesome')}<strong>Ask UtilityForge AI</strong><small>Ask about a place, activity or precaution.</small></button><button class="quick-action" data-go="destination">${icon('near_me')}<strong>Check destination</strong><small>Review city-level air-quality data worldwide.</small></button><button class="quick-action" data-go="planner">${icon('calendar_month')}<strong>Plan my day</strong><small>Get routine and lower-emission suggestions.</small></button><button class="quick-action" data-go="indoor">${icon('home_health')}<strong>Indoor air guide</strong><small>Explore practical room-by-room steps.</small></button></div>`;
}
function profileCardMini(profile) {
  return `<article class="family-mini-card"><div class="family-mini-head"><div class="avatar">${escapeHtml(profile.member_name.slice(0,1).toUpperCase())}</div><div><strong>${escapeHtml(profile.member_name)}</strong><small>${escapeHtml(profileRelationship(profile))} · ${escapeHtml(profile.age)} years</small></div></div><p>${escapeHtml(profile.city)}, ${escapeHtml(profile.state)}</p></article>`;
}

function airQualityPage() {
  const profile = activeProfile();
  const snapshot = state.snapshot;
  const refreshLabel = state.locationSelection?.mode === 'coordinates' ? 'Refresh saved location' : 'Refresh selected city';
  const action = `<button class="button button-secondary" id="refresh-air-quality">${icon('refresh')} ${refreshLabel}</button>`;
  return `${pageHeader('AIR QUALITY MONITOR', 'Understand the air around you', 'Search for any city worldwide, or use your saved device location. Refreshing the page keeps the last selected place. ', action)}<form id="air-form" class="search-form"><div class="form-field"><label for="aqi-city">City or town</label><input id="aqi-city" value="${escapeHtml(profile.city)}" placeholder="e.g. Delhi, London, Toronto" required></div><div class="form-field"><label for="aqi-state">State / region / country</label><input id="aqi-state" value="${escapeHtml(profile.state)}" placeholder="e.g. Delhi, Ontario, Canada, France"></div><button class="button button-primary" type="submit">${icon('search')} Check latest data</button><button class="button button-secondary" id="use-location-air-quality" type="button">${icon('my_location')} Use my location</button><p class="field-hint full-span">Worldwide city search uses Open-Meteo geocoding. For cities with the same name, enter a state, province or country to narrow the result. When you approve location access, the selected coordinates are saved in this browser so future refreshes can reload data for that place. Clear saved location in Settings.</p></form><div id="aqi-results" style="margin-top:19px">${snapshot ? sourceSnapshot(snapshot) : `<div class="empty-state"><div>${icon('air')}</div><strong>No air-quality data checked yet</strong><p>Search for a city anywhere in the world, or select “Use my location” and allow your browser to share location for this check.</p></div>`}</div>`;
}
function localDateInputValue(date = new Date()) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}
function activeChatDestination() {
  if (!state.destinationResult || state.chatLocationOverride === 'current') return null;
  return state.destinationResult;
}

function chatLocationSummaryText(profile) {
  const destination = activeChatDestination();
  if (destination) {
    const label = [destination.city, destination.region].filter(Boolean).join(', ') || 'your destination';
    return `Using the destination check for ${label} by default. Mention a city in your question to check that city instead.`;
  }
  if (state.currentCoordinates) {
    return 'Using your current location by default. Mention a city in your question to check that city instead.';
  }
  const label = state.snapshotLocationLabel || [profile?.city, profile?.state].filter(Boolean).join(', ') || 'your household city';
  return `Using ${label} by default. Mention a city in your question to check that city instead.`;
}

function renderDestinationResult(result) {
  if (!result?.snapshot) return '';
  const dateNote = result.travelDate ? ` on ${escapeHtml(result.travelDate)}` : '';
  const modeNote = result.mode ? ` · Travel mode: ${escapeHtml(result.mode)}` : '';
  return `<div class="notice">${icon('fact_check')}<span>Destination check for <strong>${escapeHtml(result.city)}, ${escapeHtml(result.region)}</strong>${dateNote}${modeNote}. The result describes city-level data retrieved now, not a forecast or route exposure measurement.</span></div><div style="margin-top:15px">${sourceSnapshot(result.snapshot)}</div><div style="margin-top:14px"><button class="button button-secondary" type="button" data-ask-destination>${icon('chat_spark')} Ask UtilityForge AI about this destination</button></div>`;
}
function destinationPage() {
  const profile = activeProfile();
  const result = state.destinationResult;
  return `${pageHeader('DESTINATION CHECKER', 'Check before you travel', 'Review available air-quality information for a destination. This is a city-level model estimate, not a route-by-route exposure measurement.')}<section class="card"><form id="destination-form" class="grid grid-2"><div class="form-field"><label for="dest-city">Destination city</label><input id="dest-city" value="${escapeHtml(profile.city)}" placeholder="e.g. Gurugram" required></div><div class="form-field"><label for="dest-state">State / region / country</label><input id="dest-state" value="${escapeHtml(profile.state)}" required></div><div class="form-field"><label for="dest-date">Travel date</label><input id="dest-date" type="date" value="${localDateInputValue()}"></div><div class="form-field"><label for="dest-mode">Travel mode</label><select id="dest-mode"><option>Not decided</option><option>Public transport</option><option>Private car</option><option>Taxi or ride-hailing</option><option>Motorcycle or scooter</option><option>Walking</option><option>Cycling</option></select></div><div class="full-span"><button class="button button-primary" type="submit">${icon('travel_explore')} Check destination air quality</button></div></form></section><div id="destination-results" style="margin-top:19px">${result ? renderDestinationResult(result) : `<div class="empty-state"><div>${icon('map')}</div><strong>Your destination check will appear here</strong><p>Enter the destination above. UtilityForge will query the available sources at the time you ask.</p></div>`}</div><div class="notice warning" style="margin-top:16px">${icon('info')}<span>Travel date and mode help frame your question, but the current data integration does not provide forecasts for a precise route or calculate personal exposure during the journey.</span></div>`;
}

function plannerPage() {
  const profile = activeProfile();
  return `${pageHeader('DAILY PLANNER', 'Build a more considered daily routine', 'Use available air-quality context and practical travel choices to plan your day.')}<section class="card"><form id="planner-form" class="grid grid-3"><div class="form-field"><label for="planner-city">City</label><input id="planner-city" value="${escapeHtml(profile.city)}" required></div><div class="form-field"><label for="planner-state">State / region / country</label><input id="planner-state" value="${escapeHtml(profile.state)}" placeholder="e.g. California, USA or France" required></div><div class="form-field"><label for="planner-trips">Separate journeys planned</label><input id="planner-trips" type="number" min="0" max="30" value="2" required></div><div class="form-field"><label for="planner-mode">Usual travel method</label><select id="planner-mode"><option>Not decided</option><option>Public transport</option><option>Private car</option><option>Taxi or ride-hailing</option><option>Motorcycle or scooter</option><option>Walking</option><option>Cycling</option></select></div><div class="full-span"><button class="button button-primary" type="submit">${icon('event_available')} Build my daily plan</button></div></form></section><div id="planner-results" style="margin-top:20px">${state.plannerResult ? renderPlannerResult(state.plannerResult) : `<div class="empty-state"><div>${icon('calendar_month')}</div><strong>Your daily plan will appear here</strong><p>Build a plan to see morning, afternoon and evening suggestions.</p></div>`}</div>`;
}

function renderPlannerResult(result) {
  const plan = result.plan || {};
  const routine = plan.routine || [];
  return `<section class="card"><div class="card-title-row"><h2 class="card-title">${icon('today')} Today's plan for ${escapeHtml(plan.member || 'your household')}</h2><span class="pill teal">${escapeHtml(plan.location || '')}</span></div><div class="notice">${icon('info')}<span>${escapeHtml(plan.model_category || 'No model AQI category available')}: ${escapeHtml(plan.model_guidance || 'Use the source timestamps to guide decisions.')}</span></div><div class="grid grid-3" style="margin-top:15px">${routine.map((item,index) => `<label class="checklist-item ${state.plannerChecks.has(String(index)) ? 'completed' : ''}"><input type="checkbox" data-plan-check="${index}" ${state.plannerChecks.has(String(index)) ? 'checked' : ''}><span><strong>${escapeHtml(item.time)} · ${escapeHtml(item.action)}</strong><p>Why: ${escapeHtml(item.reason)}</p></span></label>`).join('')}</div><p class="source-meta">${escapeHtml(plan.data_note || '')}</p></section><div class="section-row"><div><h2>Lower-emission alternatives</h2><p>Practical options that may reduce unnecessary vehicle journeys.</p></div></div><div class="grid grid-2">${(result.alternatives || []).map(item => `<article class="recommendation-card"><span class="recommendation-icon">${icon('eco')}</span><h3>${escapeHtml(item.idea)}</h3><p>${escapeHtml(item.reason)}</p></article>`).join('')}</div>${sourceSnapshot(result.snapshot)}`;
}

function indoorPage() {
  const locations = ['Living room', 'Bedroom', "Children's room", 'Kitchen', 'Home office', 'Car', 'Other'];
  return `${pageHeader('INDOOR AIR QUALITY', 'Monitor rooms and your car', 'Record readings from an indoor monitor or air-purifier display, review recent history, and connect Home Assistant sensors if you have them.')}<section class="card indoor-device-card"><div class="card-title-row"><div><h2 class="card-title">${icon('sensors')} Live smart-device readings</h2><p class="card-subtitle">Optional · Read-only connection through Home Assistant</p></div><span id="indoor-device-status" class="pill neutral">Checking connection…</span></div><div id="indoor-device-readings" class="indoor-device-grid"><div class="loading"><span class="spinner"></span>Checking configured sensor entities…</div></div><div class="source-meta">A purifier is not automatically a sensor. The device must expose PM2.5, PM10 or AQI readings through a supported integration or bridge. UtilityForge will not claim to measure indoor air without a connected sensor or a reading you enter.</div></section><div class="indoor-workspace"><section class="card"><div class="card-title-row"><div><h2 class="card-title">${icon('edit_note')} Record a reading</h2><p class="card-subtitle">Enter values shown on your indoor monitor, purifier or vehicle sensor.</p></div></div><form id="indoor-reading-form" class="form-grid two-col"><div class="field full-span"><label class="field-label" for="indoor-location-name">Room or vehicle</label><select id="indoor-location-name">${locations.map(name => `<option ${name === state.room ? 'selected' : ''}>${escapeHtml(name)}</option>`).join('')}</select></div><div class="field"><label class="field-label" for="indoor-pm25">PM2.5 reading (µg/m³)</label><input id="indoor-pm25" type="number" min="0" max="5000" step="0.1" placeholder="e.g. 12.5"></div><div class="field"><label class="field-label" for="indoor-pm10">PM10 reading (µg/m³)</label><input id="indoor-pm10" type="number" min="0" max="5000" step="0.1" placeholder="e.g. 25"></div><div class="field"><label class="field-label" for="indoor-device-aqi">AQI shown by device (optional)</label><input id="indoor-device-aqi" type="number" min="0" max="1000" step="1" placeholder="Keep the device's scale"></div><div class="field"><label class="field-label" for="indoor-source">Reading source</label><select id="indoor-source"><option>Air purifier display</option><option>Indoor air-quality monitor</option><option>Portable PM sensor</option><option>Vehicle air-quality sensor</option><option>Other device</option></select></div><div class="field full-span"><label class="field-label" for="indoor-notes">Notes (optional)</label><input id="indoor-notes" maxlength="500" placeholder="e.g. purifier on high mode, windows closed"></div><div class="full-span"><button class="button button-primary" type="submit">${icon('save')} Save reading</button><p class="field-hint">UtilityForge stores the numbers exactly as entered. It does not convert a device's AQI scale or infer an indoor AQI from PM values.</p></div></form></section><section class="card"><div class="card-title-row"><div><h2 class="card-title">${icon('history')} Recent readings</h2><p class="card-subtitle">Saved locally for this household.</p></div><button class="button button-secondary" id="refresh-indoor-history" type="button">${icon('refresh')} Refresh</button></div><div id="indoor-reading-history" class="indoor-history"><div class="empty-state compact-empty"><strong>No indoor readings saved yet</strong><p>Enter a reading from a compatible monitor or purifier display to start building history.</p></div></div></section></div><section class="card indoor-guidance-card"><div class="card-title-row"><div><h2 class="card-title">${icon('home_health')} Practical indoor-air guidance</h2><p class="card-subtitle">General actions that can help reduce common pollution sources indoors.</p></div><span class="pill neutral">Guidance · not a measurement</span></div><div class="room-tabs">${locations.map(room => `<button class="room-tab ${state.room === room ? 'active' : ''}" data-room="${escapeHtml(room)}">${escapeHtml(room)}</button>`).join('')}</div><div id="indoor-guidance" class="stack" style="margin-top:17px"><div class="loading"><span class="spinner"></span>Loading practical guidance…</div></div></section><div class="notice warning" style="margin-top:17px">${icon('info')}<span>For automatic readings, a compatible sensor must be connected through Home Assistant or the manufacturer's supported integration. Home Assistant can expose sensor states through its authenticated REST API. Device control is not enabled by UtilityForge.</span></div>`;
}

function renderIndoorHistory(readings) {
  const target = $('#indoor-reading-history');
  if (!target) return;
  if (!readings.length) {
    target.innerHTML = `<div class="empty-state compact-empty"><strong>No readings saved for this household yet</strong><p>Enter a reading from a compatible monitor or purifier display to start building history.</p></div>`;
    return;
  }
  target.innerHTML = readings.map(item => {
    const values = [];
    if (item.pm25 !== null && item.pm25 !== undefined) values.push(`<span><strong>PM2.5</strong> ${escapeHtml(item.pm25)} <small>µg/m³</small></span>`);
    if (item.pm10 !== null && item.pm10 !== undefined) values.push(`<span><strong>PM10</strong> ${escapeHtml(item.pm10)} <small>µg/m³</small></span>`);
    if (item.device_aqi !== null && item.device_aqi !== undefined) values.push(`<span><strong>Device AQI</strong> ${escapeHtml(item.device_aqi)}</span>`);
    return `<article class="indoor-history-item"><div class="indoor-history-head"><strong>${escapeHtml(item.location_name)}</strong><span class="pill neutral">${escapeHtml(item.source_label)}</span></div><div class="indoor-reading-values">${values.join('')}</div><small>${escapeHtml(item.recorded_at)}${item.notes ? ` · ${escapeHtml(item.notes)}` : ''}</small></article>`;
  }).join('');
}

async function loadIndoorReadings() {
  const location = $('#indoor-location-name')?.value || '';
  try {
    const result = await api(`/api/indoor-readings${location ? `?location_name=${encodeURIComponent(location)}` : ''}`);
    renderIndoorHistory(result.readings || []);
  } catch (error) {
    const target = $('#indoor-reading-history');
    if (target) target.innerHTML = `<div class="notice danger">${escapeHtml(error.message)}</div>`;
  }
}

async function loadHomeAssistantReadings() {
  const status = $('#indoor-device-status');
  const target = $('#indoor-device-readings');
  if (!status || !target) return;
  try {
    const result = await api('/api/indoor-device/readings');
    if (!result.configured) {
      status.className = 'pill neutral';
      status.textContent = 'Not connected';
      target.innerHTML = `<div class="empty-state compact-empty"><div>${icon('sensors_off')}</div><strong>No smart-device bridge configured</strong><p>${escapeHtml(result.message)}</p><p>When you have a supported air-quality sensor in Home Assistant, add its entity IDs to the local .env configuration. Manual readings can be recorded in the meantime.</p><a href="https://www.home-assistant.io/docs/configuration/templating/" target="_blank" rel="noopener">Home Assistant sensor documentation</a></div>`;
      return;
    }
    status.className = 'pill good';
    status.textContent = 'Home Assistant connected';
    if (!(result.readings || []).length) {
      target.innerHTML = `<div class="empty-state compact-empty"><strong>Connected, but no numeric sensor values were returned</strong><p>Check the configured entity IDs and confirm that their current states are numeric.</p></div>`;
      return;
    }
    target.innerHTML = result.readings.map(item => {
      const readings = [['PM2.5', item.pm25, 'µg/m³'], ['PM10', item.pm10, 'µg/m³'], ['Device AQI', item.device_aqi, 'device scale']].filter(([, value]) => value !== null && value !== undefined);
      return `<article class="indoor-device-reading"><div class="indoor-history-head"><strong>${escapeHtml(item.location_name)}</strong><span class="pill good">Live sensor</span></div><div class="indoor-reading-values">${readings.map(([name, value, unit]) => `<span><strong>${name}</strong> ${escapeHtml(value)} <small>${unit}</small></span>`).join('')}</div><small>Last updated: ${escapeHtml(item.observed_at || 'Not supplied')} · ${escapeHtml(item.source_label)}</small></article>`;
    }).join('');
  } catch (error) {
    status.className = 'pill warn';
    status.textContent = 'Connection error';
    target.innerHTML = `<div class="notice danger">${escapeHtml(error.message)}</div>`;
  }
}

async function loadIndoorGuidance() {
  const target = $('#indoor-guidance');
  if (!target) return;
  try {
    const data = await api(`/api/indoor-guidance?room=${encodeURIComponent(state.room)}`);
    target.innerHTML = data.guidance.map((item,index) => `<label class="checklist-item"><input type="checkbox"><span><strong>${index + 1}. ${escapeHtml(item.step)}</strong><p>${escapeHtml(item.what_to_do)}</p><p><strong>Why it matters:</strong> ${escapeHtml(item.why_it_matters)}</p></span></label>`).join('');
  } catch (error) {
    target.innerHTML = `<div class="notice danger">${escapeHtml(error.message)}</div>`;
  }
}

function chatPage() {
  const profile = activeProfile();
  const selfSelected = isSelfProfile(profile);
  const outdoorPrompt = chatOutdoorPrompt(profile);
  const chatLocationAction = `<button class="button button-secondary" id="use-location-chat">${icon('my_location')} ${state.currentCoordinates ? 'Refresh my location' : 'Use my location'}</button>`;
  const locationSummary = chatLocationSummaryText(profile);
  return `${pageHeader('UtilityForge AI', 'Ask about the air around you', 'Ask about a place, an outdoor activity, commuting or practical home precautions. The assistant uses the available global model estimate and explains its limits.', chatLocationAction)}<div class="chat-location-summary">${icon('location_on')}<span>${escapeHtml(locationSummary)}</span></div><div class="notice warning" style="margin-bottom:15px">${icon('privacy_tip')}<span>Your question and public air-quality context are sent to an AI model for monitoring and analysis. <span id="chat-privacy-owner">${escapeHtml(chatPrivacyOwner(profile))} age and health notes are included only when you explicitly select the sharing option for this question.</span> If you use current location, coordinates are sent to Open-Meteo for that one-time data check and are not saved to your profile. Do not enter medical record numbers or other highly sensitive details.</span></div><div class="chat-layout"><aside class="chat-sidebar"><button id="new-chat" class="button button-primary">${icon('add')} New question</button><div class="chat-sidebar-title">SUGGESTED QUESTIONS</div><button class="chat-shortcut" data-prompt="What air-quality information should I check before travelling tomorrow morning?">I'm travelling tomorrow. What should I check?</button><button id="chat-outdoor-shortcut" class="chat-shortcut" data-prompt="${escapeHtml(outdoorPrompt)}">${chatOutdoorLabel(profile)}</button><button class="chat-shortcut" data-prompt="How can I reduce common indoor sources of air pollution at home?">How can I improve indoor air?</button><button class="chat-shortcut" data-prompt="Explain today's AQI estimate and what precautions are reasonable today.">Explain today's AQI estimate.</button></aside><section class="chat-main"><div class="chat-heading"><div><strong>UtilityForge AI</strong><small>General air-quality information, not medical diagnosis or treatment</small></div><span class="pill teal">AI-powered</span></div><div id="chat-messages" class="chat-messages" role="log" aria-label="Conversation" tabindex="0">${state.chat.length ? state.chat.map(renderChatBubble).join('') : `<div class="empty-state"><div>${icon('chat_spark')}</div><strong>What would you like to understand?</strong><p>Choose a suggested question or type your own. Select the person whose circumstances should guide the answer.</p></div>`}</div><form id="chat-form" class="chat-composer"><div class="chat-context"><div class="form-field"><label id="chat-profile-label" for="chat-profile">${selfSelected ? 'You' : 'Family member'}</label><select id="chat-profile">${state.profiles.map(item => `<option value="${item.id}" ${item.id === profile.id ? 'selected' : ''}>${escapeHtml(item.member_name)}${isSelfProfile(item) ? ' (you)' : ''}</option>`).join('')}</select></div></div><div class="chat-input-row"><textarea id="chat-question" aria-label="Your air-quality question" placeholder="Ask about the air around you, or mention a city in your question…" rows="2" required></textarea><button class="button button-primary" type="submit" aria-label="Send question">${icon('send')}</button></div><label class="chat-consent"><input id="share-health" type="checkbox"><span id="chat-consent-text">${escapeHtml(chatConsentText(profile))}</span></label></form></section></div>`;
}

const ASSISTANT_SECTION_LABELS = new Set([
  'summary', 'assessment', 'current situation', 'air quality', 'air quality context',
  'how to check', 'what to check', 'where to check', 'when to check',
  'practical next steps', 'recommendations', 'precautions', 'why this matters',
  'suggested alternatives', 'important limitations', 'conclusion', 'explanation',
  'source information', 'data source', 'health guidance', 'additional information',
  'short assessment', 'remember', 'key takeaways',
]);

function isAssistantTableSeparator(line) {
  const cells = String(line).trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(cell => cell.trim());
  return cells.length > 0 && cells.every(cell => /^:?-{3,}:?$/.test(cell));
}

function normalizeAssistantLines(lines) {
  const normalized = [];
  let index = 0;
  while (index < lines.length) {
    const line = lines[index];
    if (line.startsWith('|') && index + 1 < lines.length && isAssistantTableSeparator(lines[index + 1])) {
      const cells = row => row.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(cell => cell.trim());
      const headers = cells(line);
      index += 2;
      while (index < lines.length && lines[index].startsWith('|')) {
        const values = cells(lines[index]);
        const pieces = values
          .map((value, position) => {
            if (!value) return '';
            return headers[position] ? `${headers[position]}: ${value}` : value;
          })
          .filter(Boolean);
        if (pieces.length) normalized.push(`• ${pieces.join(' ')}`);
        index += 1;
      }
      continue;
    }
    if (!/^\s*(?:-{3,}|\*{3,}|_{3,})\s*$/.test(line)) normalized.push(line);
    index += 1;
  }
  return normalized;
}

function formatAssistantText(text) {
  const rawLines = String(text ?? '').replace(/\r\n?/g, '\n').split('\n').map(line => line.trim());
  const lines = normalizeAssistantLines(rawLines);
  const blocks = [];
  let paragraph = [];
  let bullets = [];
  let steps = [];

  const flushParagraph = () => {
    if (paragraph.length) {
      blocks.push(`<p>${escapeHtml(paragraph.join(' '))}</p>`);
      paragraph = [];
    }
  };
  const flushBullets = () => {
    if (bullets.length) {
      blocks.push(`<ul>${bullets.map(item => `<li>${escapeHtml(item)}</li>`).join('')}</ul>`);
      bullets = [];
    }
  };
  const flushSteps = () => {
    if (!steps.length) return;
    blocks.push(`<ol class="assistant-steps">${steps.map(step => {
      const nested = step.items.length
        ? `<ul>${step.items.map(item => `<li>${escapeHtml(item)}</li>`).join('')}</ul>`
        : '';
      return `<li><strong>${escapeHtml(step.text)}</strong>${nested}</li>`;
    }).join('')}</ol>`);
    steps = [];
  };

  for (const line of lines) {
    if (!line) {
      flushParagraph();
      flushBullets();
      continue;
    }
    const numbered = line.match(/^\d{1,2}[.)]\s+(.+)$/);
    if (numbered) {
      flushParagraph();
      flushBullets();
      steps.push({ text: numbered[1], items: [] });
      continue;
    }
    const bullet = line.match(/^[•\-*]\s+(.*)$/);
    if (bullet) {
      flushParagraph();
      if (steps.length) steps[steps.length - 1].items.push(bullet[1]);
      else bullets.push(bullet[1]);
      continue;
    }
    flushBullets();
    flushSteps();
    const labelledText = line.match(/^([^.!?]{2,60}:)\s+(.+)$/);
    if (labelledText) {
      flushParagraph();
      const label = labelledText[1].replace(/:$/, '').trim();
      if (ASSISTANT_SECTION_LABELS.has(label.toLowerCase())) {
        blocks.push(`<h4>${escapeHtml(label)}</h4><p>${escapeHtml(labelledText[2])}</p>`);
      } else {
        blocks.push(`<p><strong>${escapeHtml(labelledText[1])}</strong> ${escapeHtml(labelledText[2])}</p>`);
      }
      continue;
    }
    const sectionHeading = /^[^.!?]{2,80}:$/.test(line)
      || (line.length <= 60 && !/[.!?:]$/.test(line) && /^[A-Z]/.test(line) && !/^(No|This|Use|For|The|If|Check|Ask|Review|Based|Always|Never|When|Keep|Do|Your|Our)\b/.test(line));
    if (sectionHeading) {
      flushParagraph();
      blocks.push(`<h4>${escapeHtml(line.replace(/:$/, ''))}</h4>`);
    } else {
      paragraph.push(line);
    }
  }
  flushParagraph();
  flushBullets();
  flushSteps();
  return blocks.join('') || `<p>${escapeHtml(String(text ?? '').trim())}</p>`;
}

function renderChatBubble(message) {
  return `<div class="chat-bubble ${message.role === 'user' ? 'user' : 'assistant'}"><span class="bubble-label">${message.role === 'user' ? 'YOU' : 'UtilityForge AI'}</span>${formatAssistantText(message.text)}</div>`;
}

function familyPage() {
  const cards = state.profiles.map(profile => `<article class="profile-card"><div class="profile-card-top"><div class="avatar">${escapeHtml(profile.member_name.slice(0,1).toUpperCase())}</div><div style="flex:1;min-width:0"><strong>${escapeHtml(profile.member_name)}</strong><small>${escapeHtml(profileRelationship(profile))} · ${escapeHtml(profile.age)} years old · ${escapeHtml(profile.gender || 'Gender not specified')} ${profile.is_primary ? '· Primary profile' : ''}</small></div>${profile.is_primary ? '<span class="pill good">Primary</span>' : ''}</div><div class="profile-card-content"><div class="profile-location">${icon('location_on')} ${escapeHtml(profile.city)}, ${escapeHtml(profile.state)}</div><div class="profile-health"><strong>Optional health notes</strong>${profile.medical_notes ? escapeHtml(profile.medical_notes) : 'No health notes provided.'}</div></div><div class="profile-card-footer"><button type="button" data-edit-profile="${profile.id}">${icon('edit')} Edit details</button>${profile.is_primary ? '<span class="small muted">Account owner</span>' : `<button type="button" data-remove-profile="${profile.id}" class="danger-link">Remove member</button>`}</div></article>`).join('');
  return `${pageHeader('FAMILY MEMBERS', 'Your household, one place', 'Create a separate age, location and optional health-notes profile for each family member.', `<button class="button button-primary" id="add-family">${icon('person_add')} Add family member</button>`)}<div class="notice">${icon('lock')}<span>Family profile details are encrypted in the local SQLite database. Health notes are not sent to the AI unless you enable the separate sharing option in the chat.</span></div><div class="section-row"><div><h2>Family members</h2><p>${state.profiles.length} profile${state.profiles.length === 1 ? '' : 's'} in this household</p></div></div><div class="grid grid-3">${cards}</div>`;
}

function notificationPermission() {
  if (!('Notification' in window)) return 'unsupported';
  return Notification.permission;
}

function restoreNotificationPreference() {
  let saved = false;
  try { saved = localStorage.getItem(notificationStorageKey()) === 'enabled'; } catch (_error) {}
  state.notificationsEnabled = saved && notificationPermission() === 'granted';
}

async function registerNotificationWorker() {
  if (!('serviceWorker' in navigator)) return null;
  try {
    return await navigator.serviceWorker.register('/sw.js', { scope: '/' });
  } catch (_error) {
    return null;
  }
}

function startHourlyNotifications() {
  if (!state.notificationsEnabled || state.notificationTimer) return;
  state.notificationTimer = window.setInterval(() => generateHourlyNotification(), NOTIFICATION_INTERVAL_MS);
}

function stopHourlyNotifications() {
  if (state.notificationTimer) window.clearInterval(state.notificationTimer);
  state.notificationTimer = null;
}

async function showBrowserNotification(notification) {
  const raw = String(notification?.body || '');
  const body = raw.length > 190 ? `${raw.slice(0, 187).trimEnd()}…` : raw;
  const title = String(notification?.title || 'UtilityForge air-quality update');
  const options = {
    body,
    icon: '/static/favicon.svg',
    badge: '/static/favicon.svg',
    tag: 'utilityforge-aqi',
    renotify: true,
    data: { url: '/?page=notifications' },
  };
  try {
    const registration = navigator.serviceWorker ? await navigator.serviceWorker.getRegistration('/') : null;
    if (registration?.showNotification) {
      await registration.showNotification(title, options);
      return;
    }
    new Notification(title, options);
  } catch (_error) {
    try { new Notification(title, options); } catch (_ignored) {}
  }
}

async function generateHourlyNotification(options = {}) {
  if (!state.notificationsEnabled || notificationPermission() !== 'granted') return null;
  if (state.notificationBusy) return null;
  state.notificationBusy = true;
  try {
    const coordinates = state.currentCoordinates;
    const selection = state.locationSelection?.mode === 'city' ? state.locationSelection : null;
    const result = await api('/api/notifications/check', {
      method: 'POST',
      timeout: AI_REQUEST_TIMEOUT_MS,
      body: JSON.stringify({
        profile_id: activeProfile()?.id ?? null,
        city: selection?.city || '',
        state: selection?.region || '',
        latitude: coordinates?.latitude ?? null,
        longitude: coordinates?.longitude ?? null,
        accuracy: coordinates?.accuracy ?? null,
      }),
    });
    await showBrowserNotification(result);
    if (state.activePage === 'notifications') renderCurrentPage();
    else toast('New hourly air-quality update received.', 'success');
    return result;
  } catch (error) {
    if (!options.quiet) toast(`Hourly update failed: ${error.message}`, 'error');
    return null;
  } finally {
    state.notificationBusy = false;
  }
}

async function enableBrowserNotifications(button) {
  if (notificationPermission() === 'unsupported') {
    toast('This browser does not support notifications.', 'error');
    return;
  }
  setBusy(button, true, 'Enabling');
  try {
    const permission = await Notification.requestPermission();
    if (permission !== 'granted') {
      toast('Notification permission was not granted. Allow notifications in your browser settings to use hourly updates.', 'warning');
      return;
    }
    await registerNotificationWorker();
    state.notificationsEnabled = true;
    try { localStorage.setItem(notificationStorageKey(), 'enabled'); } catch (_error) {}
    startHourlyNotifications();
    toast('Hourly notifications are on. Your first AI-generated update is on its way.', 'success');
    await generateHourlyNotification();
    renderCurrentPage();
  } finally {
    setBusy(button?.isConnected ? button : null, false);
  }
}

function disableBrowserNotifications() {
  stopHourlyNotifications();
  state.notificationsEnabled = false;
  try { localStorage.removeItem(notificationStorageKey()); } catch (_error) {}
  toast('Hourly notifications turned off.', 'success');
  renderCurrentPage();
}

async function notificationsPage() {
  let items = [];
  let loadError = '';
  try { items = (await api('/api/notifications')).notifications || []; } catch (error) { loadError = error.message; }
  const permission = notificationPermission();
  let control;
  if (permission === 'unsupported') {
    control = `<div class="notice danger">${icon('error')}<span>This browser does not support notifications. Use a current version of Chrome, Edge, Firefox or Safari on localhost or HTTPS.</span></div>`;
  } else if (permission === 'denied') {
    control = `<div class="notice warning">${icon('notifications_paused')}<span>Notifications are blocked for this site. Allow them in your browser's site settings, then reload this page.</span></div>`;
  } else if (state.notificationsEnabled) {
    control = `<div class="notice success">${icon('notifications_active')}<span>Browser notifications are enabled. UtilityForge prepares an AI-generated AQI update every hour while this tab is open, using the air-quality data already being refreshed for your selected location.</span><div class="inline-actions" style="margin-top:10px"><button id="send-test-notification" class="button button-primary" type="button">${icon('auto_awesome')} Send a test update</button><button id="disable-notifications" class="button button-secondary" type="button">Turn off</button></div></div>`;
  } else {
    control = `<div class="notice">${icon('notifications')}<span>Allow browser notifications to receive hourly air-quality guidance: whether it is reasonable to go outside, when a mask is advisable, and precautions to reduce exposure at home.</span><div class="inline-actions" style="margin-top:10px"><button id="enable-notifications" class="button button-primary" type="button">${icon('notifications_active')} Enable browser notifications</button></div></div>`;
  }
  const history = items.length
    ? `<div class="notification-list">${items.map(item => `<article class="notification-item ${item.is_read ? '' : 'unread'}"><div class="notification-item-top"><strong>${escapeHtml(item.title)}</strong><span class="pill ${item.is_read ? 'neutral' : 'teal'}">${item.is_read ? 'Read' : 'New'}</span></div><p>${escapeHtml(item.body)}</p><div class="notification-item-meta">${icon('location_on')} ${escapeHtml(item.location_label || 'Selected location')} · ${escapeHtml(item.category || 'Category unavailable')} · ${escapeHtml(providerLabel(item.provider))} · ${escapeHtml(item.created_at || '')}</div></article>`).join('')}</div>`
    : `<div class="empty-state"><div>${icon('notifications_none')}</div><strong>No updates yet</strong><p>Enable notifications to receive your first AI-generated air-quality update.</p></div>`;
  const errorNotice = loadError
    ? `<div class="notice danger" style="margin-bottom:17px">${icon('error')}<span>Could not load notification history: ${escapeHtml(loadError)}</span><button id="retry-notifications" class="button button-secondary" type="button">Retry</button></div>`
    : '';
  return `${pageHeader('NOTIFICATIONS', 'Hourly air-quality guidance', 'AI-generated updates based on the air-quality data UtilityForge is already refreshing for your selected location.')}${errorNotice}<section class="card">${control}</section><section class="card" style="margin-top:17px"><div class="card-title-row"><h2 class="card-title">${icon('history')} Update history</h2>${items.some(item => !item.is_read) ? '<button id="notifications-read-all" class="button button-secondary" type="button">Mark all read</button>' : ''}</div>${history}</section><div class="notice warning" style="margin-top:17px">${icon('info')}<span>Hourly updates are delivered while this app tab is open. Closing the tab stops them; this local prototype does not use a background push service. Health notes are never included in notifications.</span></div>`;
}

async function settingsPage() {
  let settings = null;
  let integrations = null;
  let settingsError = '';
  try { settings = await api('/api/settings-summary'); } catch (error) { settingsError = error.message; }
  try { integrations = await api('/api/status'); } catch (error) { settingsError = settingsError || error.message; }
  const entries = [
    ['database', 'Stored on this computer', settings?.storage || 'Account and family profile data are kept locally.'],
    ['password', 'Password protection', settings?.passwords || 'Passwords are stored as salted password hashes.'],
    ['devices', 'Sign-in session', settings?.sessions || 'The browser uses a persistent session cookie.'],
    ['help', 'Password recovery', settings?.recovery_question ? 'A recovery question is set for password resets.' : 'No recovery question is set. Add one in the card below.'],
    ['neurology', 'AI data sharing', settings?.ai || 'Questions and public air-quality context are sent to an AI model for monitoring and analysis. Health details are optional for each question.'],
    ['info', 'Prototype limitations', settings?.prototype || 'This application is not a medical device or a production enterprise identity service.'],
  ];
  const aiConfigured = Boolean(integrations?.assistant?.configured);
  const indoorConfigured = integrations?.indoor_monitoring?.home_assistant_configured;
  const integrationsCard = `<section class="card" style="margin-top:17px"><div class="card-title-row"><h2 class="card-title">${icon('hub')} Data and AI connections</h2></div><div class="setting-row">${icon('air')}<div><strong>Open-Meteo / CAMS global air-quality model</strong><p>Worldwide city and current-location checks without a personal API key. Values are model estimates using the US AQI scale.</p><span class="pill good">Enabled</span></div></div><div class="setting-row">${icon('sensors')}<div><strong>Indoor / vehicle sensors</strong><p>${indoorConfigured ? 'Home Assistant sensor mapping is configured. UtilityForge can read the configured PM2.5, PM10 and device-AQI entities.' : 'No smart-device bridge is configured. You can record readings manually; automatic readings need a compatible sensor integration.'}</p><span class="pill ${indoorConfigured ? 'good' : 'neutral'}">${indoorConfigured ? 'Home Assistant configured' : 'Manual readings available'}</span></div></div><div class="setting-row">${icon('my_location')}<div><strong>Saved device location</strong><p>When you grant browser permission, the last selected coordinates are saved locally in this browser so refreshing the page can request fresh model data for the same place.</p><button id="clear-saved-location" class="button button-secondary" type="button" style="margin-top:9px">Clear saved location</button></div></div><div class="setting-row">${icon('auto_awesome')}<div><strong>AI assistant</strong><p>${aiConfigured ? 'A configured AI provider is available. If the AI model is temporarily unavailable, the app can prepare a clearly labelled local fallback answer.' : 'No cloud AI provider key is configured. The assistant will provide a clearly labelled local fallback from available data.'}</p><span class="pill ${aiConfigured ? 'good' : 'warn'}">${aiConfigured ? 'AI provider configured' : 'Local fallback available'}</span></div></div></section>`;
  const recoveryQuestion = String(settings?.recovery_question || '');
  const settingsErrorNotice = settingsError
    ? `<div class="notice danger" style="margin-bottom:17px">${icon('error')}<span>Some settings could not be loaded: ${escapeHtml(settingsError)}</span><button id="retry-settings" class="button button-secondary" type="button">Retry</button></div>`
    : '';
  const recoveryQuestionCard = `<section class="card" style="margin-top:17px"><div class="card-title-row"><h2 class="card-title">${icon('help')} Recovery question</h2></div><div class="setting-row">${icon('question_answer')}<div><strong>${recoveryQuestion ? escapeHtml(recoveryQuestion) : 'Set a recovery question'}</strong><p>Used only when you forget your password. Choose an answer you will remember; it is stored as a salted hash, not plain text.</p><form id="recovery-question-form" class="inline-form"><label class="sr-only" for="recovery-question">Recovery question</label><input id="recovery-question" name="question" type="text" value="${escapeHtml(recoveryQuestion)}" placeholder="e.g. What was your first pet's name?" required minlength="5" maxlength="200"><label class="sr-only" for="recovery-answer">New recovery answer</label><input id="recovery-answer" name="answer" type="text" placeholder="New answer" autocomplete="off" required minlength="2" maxlength="200"><label class="sr-only" for="recovery-current-password">Current password</label><input id="recovery-current-password" name="current_password" type="password" placeholder="Current password" autocomplete="current-password" required><button class="button button-primary" type="submit">Save question</button></form><small id="recovery-question-status" class="small muted" role="status">${recoveryQuestion ? 'Saving again replaces both the question and the answer.' : 'Add one before using “Forgot your password?”.'}</small></div></div></section>`;
  return `${pageHeader('PREFERENCES', 'Settings & privacy', 'Understand where information is stored and what leaves this computer.')}${settingsErrorNotice}<div class="grid grid-2"><section class="card"><div class="card-title-row"><h2 class="card-title">${icon('security')} Account and data</h2></div>${entries.slice(0,4).map(([symbol,title,body]) => `<div class="setting-row">${icon(symbol)}<div><strong>${escapeHtml(title)}</strong><p>${escapeHtml(body)}</p></div></div>`).join('')}</section><section class="card"><div class="card-title-row"><h2 class="card-title">${icon('privacy_tip')} Privacy and AI</h2></div>${entries.slice(4).map(([symbol,title,body]) => `<div class="setting-row">${icon(symbol)}<div><strong>${escapeHtml(title)}</strong><p>${escapeHtml(body)}</p></div></div>`).join('')}<div class="setting-row">${icon('dark_mode')}<div><strong>Appearance</strong><p>Use light or dark mode. Your choice is saved in this browser and applies to every page.</p><button class="button button-secondary" type="button" data-theme-toggle style="margin-top:9px"><span data-theme-toggle-label>Switch to dark mode</span></button></div></div><div class="setting-row">${icon('logout')}<div><strong>Sign out</strong><p>End the current browser session on this device.</p><button class="button button-secondary" id="settings-signout" type="button" style="margin-top:9px">Sign out</button></div></div></section></div>${recoveryQuestionCard}${integrationsCard}<div class="notice warning" style="margin-top:17px">${icon('warning')}<span>Do not expose this local prototype directly to the public internet or use it for emergency decisions. Keep a secure backup of your original .env file, especially APP_ENCRYPTION_KEY.</span></div>`;
}

async function renderCurrentPage(options = {}) {
  const view = $('#page-view');
  if (!view || !state.user) return;
  const page = state.activePage;
  const generation = ++state.renderGeneration;
  view.innerHTML = '<div class="loading"><span class="spinner"></span>Loading UtilityForge…</div>';
  try {
    let markup;
    if (page === 'overview') markup = dashboardPage();
    else if (page === 'air-quality') markup = airQualityPage();
    else if (page === 'destination') markup = destinationPage();
    else if (page === 'planner') markup = plannerPage();
    else if (page === 'indoor') markup = indoorPage();
    else if (page === 'chat') markup = chatPage();
    else if (page === 'family') markup = familyPage();
    else if (page === 'notifications') markup = await notificationsPage();
    else if (page === 'settings') markup = await settingsPage();
    else markup = dashboardPage();
    // A slower page fetch must not overwrite a newer navigation.
    if (generation !== state.renderGeneration || page !== state.activePage) return;
    view.innerHTML = markup;
    bindPageEvents();
    applyTheme(document.documentElement.dataset.theme);
    if (page === 'indoor') { loadIndoorGuidance(); loadIndoorReadings(); loadHomeAssistantReadings(); }
    if (page === 'planner' && state.plannerResult) bindPlannerChecks();
    if (page === 'chat') scrollChatToBottom();
    if (options.focusHeading) {
      const heading = view.querySelector('h1');
      if (heading) {
        heading.setAttribute('tabindex', '-1');
        heading.focus({ preventScroll: true });
      }
    }
  } catch (error) {
    if (generation !== state.renderGeneration || page !== state.activePage) return;
    view.innerHTML = `<div class="notice danger">${icon('error')}<span>${escapeHtml(error.message)}</span></div>`;
  }
}

function scrollChatToBottom() {
  const messages = $('#chat-messages');
  if (messages) messages.scrollTop = messages.scrollHeight;
}

function browserPosition() {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) {
      reject(new Error('This browser does not support location detection. Please search for your city instead.'));
      return;
    }
    navigator.geolocation.getCurrentPosition(
      position => resolve(position),
      error => {
        const messages = {
          1: 'Location permission was denied. Allow location access in your browser, or search for your city manually.',
          2: 'Your device could not determine its location. Try again or search for your city.',
          3: 'The location request timed out. Try again or search for your city.',
        };
        reject(new Error(messages[error.code] || 'Could not detect your location. Please search for your city.'));
      },
      { enableHighAccuracy: false, timeout: 15000, maximumAge: 300000 }
    );
  });
}

async function checkBrowserLocation(button) {
  setBusy(button, true, 'Requesting location');
  try {
    const position = await browserPosition();
    const coordinates = { latitude: position.coords.latitude, longitude: position.coords.longitude, accuracy: position.coords.accuracy };
    saveLocationSelection({ mode: 'coordinates', ...coordinates, label: 'Your saved device location' }, null);
    state.chatLocationOverride = 'current';
    await loadSnapshotForCoordinates(coordinates, { label: 'Your saved device location', persist: true, quiet: false });
  } catch (error) {
    toast(error.message, 'error');
    const results = $('#aqi-results');
    if (results && /location|permission|browser/i.test(error.message)) {
      results.insertAdjacentHTML('afterbegin', `<div class="notice warning" style="margin-bottom:14px">${icon('location_disabled')}<span>${escapeHtml(error.message)} Location access works on localhost or an HTTPS website.</span></div>`);
    }
  } finally {
    setBusy(button.isConnected ? button : null, false);
  }
  // The chat page is not re-rendered by the air-quality refresh (to preserve a
  // typed question), so update its location status directly.
  if (state.activePage === 'chat' && state.currentCoordinates) {
    const summary = $('.chat-location-summary span');
    if (summary) summary.textContent = chatLocationSummaryText(activeProfile());
    const chatLocationButton = $('#use-location-chat');
    if (chatLocationButton) chatLocationButton.innerHTML = `${icon('my_location')} Refresh my location`;
  }
}

function bindPageEvents() {
  $('#refresh-dashboard')?.addEventListener('click', async () => {
    const button = $('#refresh-dashboard');
    setBusy(button, true, 'Refreshing air data');
    try { await refreshSelectedAirQuality(); } catch (error) { toast(error.message, 'error'); }
    finally { setBusy(button.isConnected ? button : null, false); }
  });
  $('#refresh-air-quality')?.addEventListener('click', async event => {
    const button = event.currentTarget;
    setBusy(button, true, 'Refreshing');
    try { await refreshSelectedAirQuality(); } catch (error) { toast(error.message, 'error'); }
    finally { setBusy(button.isConnected ? button : null, false); }
  });
  $('#use-location-dashboard')?.addEventListener('click', event => checkBrowserLocation(event.currentTarget));
  $('#use-location-dashboard-empty')?.addEventListener('click', event => checkBrowserLocation(event.currentTarget));
  $('#use-location-air-quality')?.addEventListener('click', event => checkBrowserLocation(event.currentTarget));
  $('#use-location-chat')?.addEventListener('click', event => checkBrowserLocation(event.currentTarget));
  $('#manage-family')?.addEventListener('click', () => navigate('family'));
  $('#enable-notifications')?.addEventListener('click', event => enableBrowserNotifications(event.currentTarget));
  $('#disable-notifications')?.addEventListener('click', disableBrowserNotifications);
  $('#send-test-notification')?.addEventListener('click', async event => {
    const button = event.currentTarget;
    setBusy(button, true, 'Preparing');
    try { await generateHourlyNotification(); }
    finally { setBusy(button.isConnected ? button : null, false); }
  });
  $('#notifications-read-all')?.addEventListener('click', async () => {
    try {
      await api('/api/notifications/read-all', { method: 'POST', body: '{}' });
      renderCurrentPage();
    } catch (error) { toast(error.message, 'error'); }
  });
  $('#retry-notifications')?.addEventListener('click', () => renderCurrentPage());
  $('#retry-settings')?.addEventListener('click', () => renderCurrentPage());
  $('#recovery-question-form')?.addEventListener('submit', async event => {
    event.preventDefault();
    const formElement = event.currentTarget;
    const button = $('button[type="submit"]', formElement);
    const form = new FormData(formElement);
    const questionInput = $('#recovery-question');
    const answerInput = $('#recovery-answer');
    const passwordInput = $('#recovery-current-password');
    const status = $('#recovery-question-status');
    setBusy(button, true, 'Saving');
    try {
      const result = await api('/api/account/recovery-question', {
        method: 'POST',
        body: JSON.stringify({ question: form.get('question'), answer: form.get('answer'), current_password: form.get('current_password') }),
      });
      if (questionInput) questionInput.value = result.question;
      if (answerInput) answerInput.value = '';
      if (passwordInput) passwordInput.value = '';
      if (status) status.textContent = result.message;
      toast(result.message, 'success');
    } catch (error) {
      if (status) status.textContent = error.message;
      toast(error.message, 'error');
    } finally {
      setBusy(button?.isConnected ? button : null, false);
    }
  });
  $$('[data-go]').forEach(button => button.addEventListener('click', () => navigate(button.dataset.go)));

  $('#air-form')?.addEventListener('submit', async event => {
    event.preventDefault();
    const city = $('#aqi-city').value.trim(), region = $('#aqi-state').value.trim();
    const button = $('button[type="submit"]', event.currentTarget);
    setBusy(button, true, 'Checking sources');
    try {
      const snapshot = await loadSnapshot(city, region, { force: true, render: false });
      const target = $('#aqi-results'); if (target) target.innerHTML = sourceSnapshot(snapshot);
    } catch (error) {
      const target = $('#aqi-results'); if (target) target.innerHTML = `<div class="notice danger">${icon('error')}<span>${escapeHtml(error.message)}</span></div>`;
    } finally { setBusy(button, false); }
  });

  $('#destination-form')?.addEventListener('submit', async event => {
    event.preventDefault();
    const city = $('#dest-city').value.trim(), region = $('#dest-state').value.trim();
    const button = $('button[type="submit"]', event.currentTarget);
    setBusy(button, true, 'Checking destination');
    try {
      const snapshot = await loadSnapshot(city, region, { force: true, render: false, transient: true });
      const travelDate = $('#dest-date').value;
      const mode = $('#dest-mode').value;
      state.destinationResult = { snapshot, city, region, travelDate, mode };
      state.chatLocationOverride = 'destination';
      const target = $('#destination-results');
      if (target) target.innerHTML = renderDestinationResult(state.destinationResult);
    } catch (error) {
      const target = $('#destination-results'); if (target) target.innerHTML = `<div class="notice danger">${icon('error')}<span>${escapeHtml(error.message)}</span></div>`;
    } finally { setBusy(button, false); }
  });

  $('#planner-form')?.addEventListener('submit', async event => {
    event.preventDefault();
    const button = $('button[type="submit"]', event.currentTarget);
    setBusy(button, true, 'Building your plan');
    try {
      const result = await api('/api/daily-plan', { method: 'POST', body: JSON.stringify({
        profile_id: activeProfile().id,
        city: $('#planner-city').value.trim(), state: $('#planner-state').value.trim(),
        trip_count: Number($('#planner-trips').value), travel_mode: $('#planner-mode').value,
      }) });
      state.plannerResult = result;
      state.plannerChecks.clear();
      $('#planner-results').innerHTML = renderPlannerResult(result);
      toast('Your daily plan is ready.', 'success');
      bindPlannerChecks();
    } catch (error) { toast(error.message, 'error'); }
    finally { setBusy(button, false); }
  });

  $$('[data-room]').forEach(button => button.addEventListener('click', () => {
    state.room = button.dataset.room;
    renderCurrentPage();
  }));

  $('#indoor-location-name')?.addEventListener('change', () => loadIndoorReadings());
  $('#refresh-indoor-history')?.addEventListener('click', () => { loadIndoorReadings(); loadHomeAssistantReadings(); });
  $('#indoor-reading-form')?.addEventListener('submit', async event => {
    event.preventDefault();
    const formElement = event.currentTarget;
    const button = $('button[type="submit"]', formElement);
    const optionalNumber = selector => $(selector).value.trim() === '' ? null : Number($(selector).value);
    const locationName = $('#indoor-location-name').value;
    const payload = {
      location_name: locationName,
      location_type: locationName === 'Car' ? 'car' : locationName === 'Other' ? 'other' : 'room',
      pm25: optionalNumber('#indoor-pm25'),
      pm10: optionalNumber('#indoor-pm10'),
      device_aqi: optionalNumber('#indoor-device-aqi'),
      source_label: $('#indoor-source').value,
      notes: $('#indoor-notes').value.trim(),
    };
    if (payload.pm25 === null && payload.pm10 === null && payload.device_aqi === null) {
      toast('Enter at least one reading from your monitor or device.', 'warning');
      return;
    }
    setBusy(button, true, 'Saving reading');
    try {
      await api('/api/indoor-readings', { method: 'POST', body: JSON.stringify(payload) });
      formElement.reset();
      $('#indoor-location-name').value = locationName;
      toast('Indoor reading saved to your household history.', 'success');
      await loadIndoorReadings();
    } catch (error) { toast(error.message, 'error'); }
    finally { setBusy(button, false); }
  });

  $('#new-chat')?.addEventListener('click', () => { state.chat = []; renderCurrentPage(); });
  $$('[data-prompt]').forEach(button => button.addEventListener('click', () => {
    const input = $('#chat-question');
    if (!input) return;
    input.value = button.dataset.prompt;
    input.focus();
  }));
  $('#chat-profile')?.addEventListener('change', updateChatIdentityCopy);
  updateChatIdentityCopy();
  $('#chat-form')?.addEventListener('submit', sendChatMessage);
  if (state.activePage === 'chat') ensureChatLocation();

  $('#add-family')?.addEventListener('click', () => openProfileDialog());
  $$('[data-edit-profile]').forEach(button => button.addEventListener('click', () => {
    const profile = state.profiles.find(item => item.id === Number(button.dataset.editProfile));
    if (profile) openProfileDialog(profile);
  }));
  $$('[data-remove-profile]').forEach(button => button.addEventListener('click', async () => {
    const id = Number(button.dataset.removeProfile);
    const profile = state.profiles.find(item => item.id === id);
    if (!profile || !window.confirm(`Remove ${profile.member_name} from your household?`)) return;
    try {
      await api(`/api/profiles/${id}`, { method: 'DELETE' });
      await loadProfiles();
      toast('Family profile removed.', 'success');
      renderCurrentPage();
    } catch (error) { toast(error.message, 'error'); }
  }));
  $('#settings-signout')?.addEventListener('click', signOut);
  $('#clear-saved-location')?.addEventListener('click', clearSavedLocation);
}

function bindPlannerChecks() {
  $$('[data-plan-check]').forEach(input => input.addEventListener('change', () => {
    const key = input.dataset.planCheck;
    if (input.checked) state.plannerChecks.add(key); else state.plannerChecks.delete(key);
    input.closest('.checklist-item').classList.toggle('completed', input.checked);
  }));
}

async function ensureChatLocation() {
  // Never request geolocation just because the chat page opened. Reuse only
  // coordinates the user already granted elsewhere; the explicit button calls
  // checkBrowserLocation directly.
  return state.currentCoordinates;
}

async function sendChatMessage(event) {
  event.preventDefault();
  const question = $('#chat-question').value.trim();
  if (!question) return;
  const profileId = Number($('#chat-profile').value);
  const guidanceProfile = state.profiles.find(item => item.id === profileId) || activeProfile();
  const destination = activeChatDestination();
  const city = destination?.city || guidanceProfile?.city || '';
  const region = destination?.region ?? guidanceProfile?.state ?? '';
  const shareHealth = $('#share-health').checked;
  state.chat.push({ role: 'user', text: question });
  const messages = $('#chat-messages');
  messages.innerHTML = state.chat.map(renderChatBubble).join('') + `<div class="chat-bubble assistant" id="chat-pending"><span class="bubble-label">UtilityForge AI</span><span class="loading"><span class="spinner"></span>Checking sources and preparing an answer…</span></div>`;
  $('#chat-question').value = '';
  $('#share-health').checked = false;
  scrollChatToBottom();
  const button = $('button[type="submit"]', event.currentTarget);
  setBusy(button, true, 'Sending');
  try {
    // A destination check is an explicit place choice, so it takes priority
    // over previously saved GPS coordinates unless the user re-detects location.
    const coordinates = destination ? null : await ensureChatLocation();
    const result = await api('/api/chat', { method: 'POST', timeout: AI_REQUEST_TIMEOUT_MS, body: JSON.stringify({
      question, profile_id: profileId, city, state: region, share_health_details: shareHealth,
      latitude: coordinates?.latitude ?? null,
      longitude: coordinates?.longitude ?? null,
      accuracy: coordinates?.accuracy ?? null,
    }) });
    state.chat.push({ role: 'assistant', text: result.answer });
    const pending = $('#chat-pending'); if (pending) pending.remove();
    messages.innerHTML = state.chat.map(renderChatBubble).join('');
    const sourceNote = formatSnapshotSummary(result.snapshot);
    const note = document.createElement('div');
    note.className = 'chat-bubble assistant';
    const providerNote = result.provider === 'local_fallback'
      ? `<p class="small"><strong>Local fallback used:</strong> ${escapeHtml(result.notice || 'The AI model was unavailable.')}</p>`
      : `<p class="small"><strong>Generated by the AI model.</strong></p>`;
    const healthOwner = isSelfProfile(guidanceProfile)
      ? 'Your'
      : guidanceProfile?.member_name
        ? `${guidanceProfile.member_name}’s`
        : 'The selected profile’s';
    const healthNote = result.health_details_shared
      ? `${healthOwner} age and optional health notes were sent to the AI model for this answer because you enabled sharing.`
      : 'No health notes were sent to the AI model for this answer.';
    note.innerHTML = `<span class="bubble-label">DATA CONTEXT</span>${providerNote}<p class="small">${escapeHtml(sourceNote)}</p><p class="small">${escapeHtml(healthNote)}</p>`;
    messages.appendChild(note);
    scrollChatToBottom();
  } catch (error) {
    const pending = $('#chat-pending'); if (pending) pending.remove();
    state.chat.push({ role: 'assistant', text: `I couldn't complete that request. ${error.message}\n\nYour question is still available in the conversation. Please try again later.` });
    messages.innerHTML = state.chat.map(renderChatBubble).join('');
    toast(error.message, 'error');
    scrollChatToBottom();
  } finally {
    setBusy(button, false);
  }
}

const profileDialog = $('#profile-dialog');
function openProfileDialog(profile = null) {
  const editingSelf = isSelfProfile(profile);
  $('#profile-dialog-title').textContent = editingSelf ? 'Edit your profile' : (profile ? 'Edit family member' : 'Add family member');
  $('#profile-id').value = profile?.id || '';
  $('#profile-name').value = profile?.member_name || '';
  const relationship = $('#profile-relationship');
  const youOption = relationship.querySelector('option[value="You"]');
  if (youOption) {
    youOption.hidden = !editingSelf;
    youOption.disabled = !editingSelf;
  }
  const relationshipValue = editingSelf ? 'You' : (profile?.relationship || 'Family member');
  relationship.value = !editingSelf && String(relationshipValue).trim().toLowerCase() === 'you' ? 'Family member' : relationshipValue;
  $('#profile-gender').value = profile?.gender || 'Prefer not to say';
  $('#profile-age').value = profile?.age || 10;
  $('#profile-city').value = profile?.city || activeProfile()?.city || '';
  $('#profile-state').value = profile?.state || activeProfile()?.state || '';
  $('#profile-health').value = profile?.medical_notes || '';
  $('#save-profile-button').textContent = profile ? 'Save changes' : 'Add family member';
  profileDialog.showModal();
}
function closeProfileDialog() { profileDialog.close(); }
$('#close-profile-dialog').addEventListener('click', closeProfileDialog);
$('#cancel-profile').addEventListener('click', closeProfileDialog);
profileDialog.addEventListener('click', event => {
  // Native dialog backdrop clicks target the dialog element itself. Avoid
  // treating keyboard-generated clicks (clientX/Y = 0) as backdrop clicks.
  if (event.target === profileDialog) closeProfileDialog();
});
$('#profile-form').addEventListener('submit', async event => {
  event.preventDefault();
  const id = $('#profile-id').value;
  const editedProfile = id ? state.profiles.find(profile => profile.id === Number(id)) : null;
  const button = $('#save-profile-button');
  const payload = {
    member_name: $('#profile-name').value.trim(), relationship: $('#profile-relationship').value,
    gender: $('#profile-gender').value,
    age: Number($('#profile-age').value), city: $('#profile-city').value.trim(),
    state: $('#profile-state').value.trim(), medical_notes: $('#profile-health').value.trim(),
  };
  setBusy(button, true, 'Saving profile');
  try {
    if (id) await api(`/api/profiles/${id}`, { method: 'PUT', body: JSON.stringify(payload) });
    else await api('/api/profiles', { method: 'POST', body: JSON.stringify(payload) });
    await loadProfiles();
    closeProfileDialog();
    toast(id ? (isSelfProfile(editedProfile) ? 'Your profile updated.' : 'Family profile updated.') : 'Family member added.', 'success');
    renderCurrentPage();
  } catch (error) { toast(error.message, 'error'); }
  finally { setBusy(button, false); }
});

window.addEventListener('hashchange', () => {
  const page = location.hash.replace('#', '');
  if (page && page !== state.activePage) navigate(page, false);
});

boot();
