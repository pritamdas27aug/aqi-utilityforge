// Extracted from app.js during ES module split.
import { AUTO_REFRESH_MS } from './config.js';
import { state } from './state.js';
import { $ } from './dom.js';
import { api } from './api.js';
import { escapeHtml, icon, refreshCountdownText, snapshotStatus, locationMeta } from './formatters.js';
import { toast } from './ui.js';
import { setTopbarState } from './topbar.js';
import { saveLocationSelection } from './location.js';
import { activeProfile } from './profiles.js';
import { renderCurrentPage } from './router.js';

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
function sourceSnapshot(snapshot) {
  if (!snapshot) return '';
  const model = snapshot.model || {};
  const isCached = snapshot === state.snapshot && state.snapshotIsCached;
  const location = model.location || snapshot.resolved_location || {};
  const locationLabel =
    snapshot.location_mode === 'browser_geolocation' ? 'Your saved device location' : [location.name || snapshot.city, location.state || snapshot.state, location.country].filter(Boolean).join(', ');
  const current = model.current || {};
  const modelAqi = current.us_aqi;
  const modelTime = current.time || 'Time not supplied';
  const hasAqi = modelAqi !== null && modelAqi !== undefined;
  const category = model.current_category || 'Category not available';
  const tone = model.current_tone || 'neutral';
  const conditionCopy =
    tone === 'bad'
      ? 'The model estimate is in an unhealthy range. Consider reducing prolonged or strenuous outdoor activity and review local public-health guidance.'
      : tone === 'warn'
        ? 'The model estimate is elevated. People who are unusually sensitive to air pollution may wish to take extra care with prolonged outdoor exertion.'
        : tone === 'good'
          ? 'The model estimate is in the good range. Continue checking conditions because air quality can change through the day.'
          : 'Review the latest model data and its timestamp before making outdoor plans.';
  const alertIcon = tone === 'bad' ? 'warning' : tone === 'warn' ? 'info' : tone === 'good' ? 'check_circle' : 'air';
  const alertMarkup = hasAqi
    ? `<div class="aqi-condition-banner ${tone}">${icon(alertIcon)}<div><strong>${escapeHtml(category)} · US AQI ${escapeHtml(modelAqi)}</strong><p>${escapeHtml(conditionCopy)}</p></div></div>`
    : '';
  const forecast = (model.forecast || []).filter((item) => !modelTime || item.time >= modelTime).slice(0, 10);
  const forecastMarkup = forecast.length
    ? `<section class="card forecast-card" style="margin-top:16px"><div class="card-title-row"><div><h3 class="card-title">Upcoming air-quality outlook</h3><p class="card-subtitle">Model forecast · US AQI scale · not station measurements</p></div><span class="pill teal">${escapeHtml(model.model_domain || 'CAMS model')}</span></div><div class="forecast-strip" role="region" aria-label="Air-quality forecast" tabindex="0">${forecast.map((item) => `<div class="forecast-hour"><strong>${escapeHtml((item.time || '').replace('T', ' '))}</strong><span>${item.us_aqi === null || item.us_aqi === undefined ? '—' : escapeHtml(item.us_aqi)}</span><small>US AQI</small>${item.pm2_5 === null || item.pm2_5 === undefined ? '' : `<small>PM2.5 ${escapeHtml(item.pm2_5)}</small>`}</div>`).join('')}</div></section>`
    : '';
  const metricCards = [
    ['PM2.5', current.pm2_5, model.current_units?.pm2_5],
    ['PM10', current.pm10, model.current_units?.pm10],
    ['NO₂', current.nitrogen_dioxide, model.current_units?.nitrogen_dioxide],
    ['O₃', current.ozone, model.current_units?.ozone],
    ['SO₂', current.sulphur_dioxide, model.current_units?.sulphur_dioxide],
    ['CO', current.carbon_monoxide, model.current_units?.carbon_monoxide],
  ]
    .filter(([, value]) => value !== null && value !== undefined)
    .slice(0, 6)
    .map(
      ([label, value, unit]) =>
        `<div class="metric-card"><div class="metric-label">${label}</div><div class="metric-value" style="font-size:20px">${escapeHtml(value)}</div><div class="metric-note">${escapeHtml(unit || 'Unit not supplied')}</div></div>`
    )
    .join('');
  const accuracyNote =
    snapshot.location_mode === 'browser_geolocation'
      ? `Device coordinates saved in this browser for refreshes${location.accuracy ? ` · reported accuracy ${Math.round(Number(location.accuracy))} m` : ''}. This is a model estimate, not an indoor reading.`
      : model.location_note || 'A city-level model estimate. Local conditions can differ from the city-centre model point.';
  const cachedAt = state.snapshotCachedAt ? new Date(state.snapshotCachedAt) : null;
  const cachedLabel = cachedAt && !Number.isNaN(cachedAt.getTime()) ? cachedAt.toLocaleString() : '';
  const cachedNote = isCached ? `Showing your last saved result${cachedLabel ? ` from ${cachedLabel}` : ''} while UtilityForge checks for an update.` : '';
  const modelPanel = `<section class="data-source-card model-source-card tone-${escapeHtml(tone)}">
      <div class="data-source-head"><div><span class="eyebrow-pill">GLOBAL MODEL ESTIMATE</span><h3 style="margin-top:9px">Air quality near ${escapeHtml(locationLabel || 'the selected location')}</h3><p class="location-coordinate-note">${escapeHtml(accuracyNote)}</p></div><span class="pill ${hasAqi ? tone : 'warn'}">${hasAqi ? (isCached ? 'Saved estimate · updating' : 'Estimate available') : 'No estimate'}</span></div>
      ${hasAqi ? `<div class="model-aqi-summary ${tone}"><div><div class="metric-caption">Modelled US AQI</div><div class="metric-value model-aqi-large">${escapeHtml(modelAqi)}</div><span class="pill ${tone}">${escapeHtml(category)}</span><div class="metric-note" style="margin-top:9px">Model timestamp: ${escapeHtml(modelTime)}</div>${cachedNote ? `<div class="cached-reading-note">${escapeHtml(cachedNote)}</div>` : ''}</div><div class="aqi-meter aqi-meter-${escapeHtml(tone)}"><div class="aqi-meter-inner"><strong>${escapeHtml(modelAqi)}</strong><span>US AQI</span></div></div></div>${alertMarkup}` : `<div class="empty-state"><div>${icon('cloud_off')}</div><strong>No model reading returned</strong><p>${escapeHtml(snapshot.model_error || 'The global model did not return a current value for this location. Try again shortly or choose a nearby larger city.')}</p></div>`}
      ${metricCards ? `<div class="grid grid-3 pollutant-grid">${metricCards}</div>` : ''}
      <div class="source-meta">Source: ${escapeHtml(model.source || 'Open-Meteo Air Quality API / CAMS')}. The value uses the US AQI scale; it is a model estimate, not an official national AQI or a station measurement. <a href="${escapeHtml(model.source_url || 'https://open-meteo.com/en/docs/air-quality-api')}" target="_blank" rel="noopener">Source details</a>.</div>
    </section>`;
  return `${modelPanel}${forecastMarkup}`;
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

export {
  updateRefreshCountdown,
  noteAutoRefresh,
  ensureAutoRefresh,
  stopAutoRefresh,
  runAutoRefresh,
  refreshAirQualityViews,
  sourceSnapshot,
  loadSnapshot,
  loadSnapshotForCoordinates,
  refreshSelectedAirQuality,
};
