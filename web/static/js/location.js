// Extracted from app.js during ES module split.
import { state } from './state.js';
import { CACHED_SNAPSHOT_MAX_AGE_MS } from './config.js';
import { $ } from './dom.js';
import { toast, setBusy } from './ui.js';
import { escapeHtml, icon } from './formatters.js';
import { activeProfile, renderProfileSelector } from './profiles.js';
import { setTopbarState } from './topbar.js';
import { loadSnapshot, loadSnapshotForCoordinates } from './air-quality.js';
import { renderCurrentPage } from './router.js';
import { chatLocationSummaryText } from './pages/chat.js';

function locationStorageKey() {
  return `utilityforge:last-location:v1:${state.user?.id || 'guest'}`;
}

function readSavedLocation() {
  try {
    const saved = JSON.parse(localStorage.getItem(locationStorageKey()) || 'null');
    if (!saved || !['city', 'coordinates'].includes(saved.mode)) return null;
    if (saved.mode === 'coordinates') {
      const latitude = Number(saved.latitude),
        longitude = Number(saved.longitude);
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
    const savedAt = snapshot && state.snapshotIsCached && state.snapshotCachedAt ? state.snapshotCachedAt : new Date().toISOString();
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
  state.snapshotLocationLabel = saved.label || (saved.mode === 'coordinates' ? 'Your saved device location' : `${saved.city}, ${saved.region || ''}`.replace(/,\s*$/, ''));

  if (saved.mode === 'coordinates') {
    state.currentCoordinates = {
      latitude: Number(saved.latitude),
      longitude: Number(saved.longitude),
      accuracy: saved.accuracy ?? null,
    };
    state.snapshotLocation = `gps:${Number(saved.latitude).toFixed(4)}:${Number(saved.longitude).toFixed(4)}`;
  } else {
    state.currentCoordinates = null;
    state.snapshotLocation = `${String(saved.city).trim().toLowerCase()}|${String(saved.region || '')
      .trim()
      .toLowerCase()}`;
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
  try {
    localStorage.removeItem(locationStorageKey());
  } catch (_error) {}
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
function browserPosition() {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) {
      reject(new Error('This browser does not support location detection. Please search for your city instead.'));
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (position) => resolve(position),
      (error) => {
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
      results.insertAdjacentHTML(
        'afterbegin',
        `<div class="notice warning" style="margin-bottom:14px">${icon('location_disabled')}<span>${escapeHtml(error.message)} Location access works on localhost or an HTTPS website.</span></div>`
      );
    }
  } finally {
    setBusy(button.isConnected ? button : null, false);
  }
  // The chat page is not re-rendered by the air-quality refresh (to preserve a
  // typed question), so update its location status directly.
  if (state.activePage === 'chat' && state.currentCoordinates) {
    const summary = $('#chat-location-text');
    if (summary) summary.textContent = chatLocationSummaryText(activeProfile());
    const chatLocationButton = $('#use-location-chat');
    if (chatLocationButton) chatLocationButton.innerHTML = `${icon('my_location')} Refresh my location`;
  }
}

export { locationStorageKey, readSavedLocation, saveLocationSelection, restoreCachedLocationState, clearSavedLocation, restorePreferredLocation, browserPosition, checkBrowserLocation };
