// Extracted from app.js during ES module split.
import { state } from './state.js';

function escapeHtml(value) {
  return String(value ?? '').replace(
    /[&<>"']/g,
    (char) =>
      ({
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#39;',
      })[char]
  );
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
  const base = state.locationSelection?.mode === 'coordinates' ? 'Device location' : state.locationSelection?.mode === 'city' ? 'Search result' : '';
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
  return hours ? `${hours}:${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}` : `${minutes}:${String(seconds).padStart(2, '0')}`;
}

function refreshCountdownText() {
  if (state.autoRefreshBusy) return 'updating…';
  if (!state.nextRefreshAt) return '';
  return `next update in ${formatCountdown(state.nextRefreshAt - Date.now())}`;
}
function icon(name) {
  return `<span class="material-symbols-outlined" aria-hidden="true">${name}</span>`;
}
function formatSnapshotSummary(snapshot) {
  if (!snapshot) return 'No air-quality data has been checked yet.';
  const current = snapshot.model?.current || {};
  if (current.us_aqi === null || current.us_aqi === undefined) return 'No model AQI estimate returned';
  return `Modelled US AQI ${current.us_aqi} · ${snapshot.model?.current_category || 'Category unavailable'} · ${current.time || 'Timestamp unavailable'}`;
}

export { escapeHtml, snapshotStatus, locationMeta, providerLabel, formatCountdown, refreshCountdownText, icon, formatSnapshotSummary };
