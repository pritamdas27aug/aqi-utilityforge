// Extracted from app.js during ES module split.
import { $ } from '../dom.js';
import { state } from '../state.js';
import { api } from '../api.js';
import { escapeHtml, icon } from '../formatters.js';
import { pageHeader } from '../ui.js';

function indoorPage() {
  const locations = ['Living room', 'Bedroom', "Children's room", 'Kitchen', 'Home office', 'Car', 'Other'];
  return `${pageHeader('INDOOR AIR QUALITY', 'Monitor rooms and your car', 'Record readings from an indoor monitor or air-purifier display, review recent history, and connect Home Assistant sensors if you have them.')}<section class="card indoor-device-card"><div class="card-title-row"><div><h2 class="card-title">${icon('sensors')} Live smart-device readings</h2><p class="card-subtitle">Optional · Read-only connection through Home Assistant</p></div><span id="indoor-device-status" class="pill neutral">Checking connection…</span></div><div id="indoor-device-readings" class="indoor-device-grid"><div class="loading"><span class="spinner"></span>Checking configured sensor entities…</div></div><div class="source-meta">A purifier is not automatically a sensor. The device must expose PM2.5, PM10 or AQI readings through a supported integration or bridge. UtilityForge will not claim to measure indoor air without a connected sensor or a reading you enter.</div></section><div class="indoor-workspace"><section class="card"><div class="card-title-row"><div><h2 class="card-title">${icon('edit_note')} Record a reading</h2><p class="card-subtitle">Enter values shown on your indoor monitor, purifier or vehicle sensor.</p></div></div><form id="indoor-reading-form" class="form-grid two-col"><div class="field full-span"><label class="field-label" for="indoor-location-name">Room or vehicle</label><select id="indoor-location-name">${locations.map((name) => `<option ${name === state.room ? 'selected' : ''}>${escapeHtml(name)}</option>`).join('')}</select></div><div class="field"><label class="field-label" for="indoor-pm25">PM2.5 reading (µg/m³)</label><input id="indoor-pm25" type="number" min="0" max="5000" step="0.1" placeholder="e.g. 12.5"></div><div class="field"><label class="field-label" for="indoor-pm10">PM10 reading (µg/m³)</label><input id="indoor-pm10" type="number" min="0" max="5000" step="0.1" placeholder="e.g. 25"></div><div class="field"><label class="field-label" for="indoor-device-aqi">AQI shown by device (optional)</label><input id="indoor-device-aqi" type="number" min="0" max="1000" step="1" placeholder="Keep the device's scale"></div><div class="field"><label class="field-label" for="indoor-source">Reading source</label><select id="indoor-source"><option>Air purifier display</option><option>Indoor air-quality monitor</option><option>Portable PM sensor</option><option>Vehicle air-quality sensor</option><option>Other device</option></select></div><div class="field full-span"><label class="field-label" for="indoor-notes">Notes (optional)</label><input id="indoor-notes" maxlength="500" placeholder="e.g. purifier on high mode, windows closed"></div><div class="full-span"><button class="button button-primary" type="submit">${icon('save')} Save reading</button><p class="field-hint">UtilityForge stores the numbers exactly as entered. It does not convert a device's AQI scale or infer an indoor AQI from PM values.</p></div></form></section><section class="card"><div class="card-title-row"><div><h2 class="card-title">${icon('history')} Recent readings</h2><p class="card-subtitle">Saved locally for this household.</p></div><button class="button button-secondary" id="refresh-indoor-history" type="button">${icon('refresh')} Refresh</button></div><div id="indoor-reading-history" class="indoor-history"><div class="empty-state compact-empty"><strong>No indoor readings saved yet</strong><p>Enter a reading from a compatible monitor or purifier display to start building history.</p></div></div></section></div><section class="card indoor-guidance-card"><div class="card-title-row"><div><h2 class="card-title">${icon('home_health')} Practical indoor-air guidance</h2><p class="card-subtitle">General actions that can help reduce common pollution sources indoors.</p></div><span class="pill neutral">Guidance · not a measurement</span></div><div class="room-tabs">${locations.map((room) => `<button class="room-tab ${state.room === room ? 'active' : ''}" data-room="${escapeHtml(room)}">${escapeHtml(room)}</button>`).join('')}</div><div id="indoor-guidance" class="stack" style="margin-top:17px"><div class="loading"><span class="spinner"></span>Loading practical guidance…</div></div></section><div class="notice warning" style="margin-top:17px">${icon('info')}<span>For automatic readings, a compatible sensor must be connected through Home Assistant or the manufacturer's supported integration. Home Assistant can expose sensor states through its authenticated REST API. Device control is not enabled by UtilityForge.</span></div>`;
}

function renderIndoorHistory(readings) {
  const target = $('#indoor-reading-history');
  if (!target) return;
  if (!readings.length) {
    target.innerHTML = `<div class="empty-state compact-empty"><strong>No readings saved for this household yet</strong><p>Enter a reading from a compatible monitor or purifier display to start building history.</p></div>`;
    return;
  }
  target.innerHTML = readings
    .map((item) => {
      const values = [];
      if (item.pm25 !== null && item.pm25 !== undefined) values.push(`<span><strong>PM2.5</strong> ${escapeHtml(item.pm25)} <small>µg/m³</small></span>`);
      if (item.pm10 !== null && item.pm10 !== undefined) values.push(`<span><strong>PM10</strong> ${escapeHtml(item.pm10)} <small>µg/m³</small></span>`);
      if (item.device_aqi !== null && item.device_aqi !== undefined) values.push(`<span><strong>Device AQI</strong> ${escapeHtml(item.device_aqi)}</span>`);
      return `<article class="indoor-history-item"><div class="indoor-history-head"><strong>${escapeHtml(item.location_name)}</strong><span class="pill neutral">${escapeHtml(item.source_label)}</span></div><div class="indoor-reading-values">${values.join('')}</div><small>${escapeHtml(item.recorded_at)}${item.notes ? ` · ${escapeHtml(item.notes)}` : ''}</small></article>`;
    })
    .join('');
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
    target.innerHTML = result.readings
      .map((item) => {
        const readings = [
          ['PM2.5', item.pm25, 'µg/m³'],
          ['PM10', item.pm10, 'µg/m³'],
          ['Device AQI', item.device_aqi, 'device scale'],
        ].filter(([, value]) => value !== null && value !== undefined);
        return `<article class="indoor-device-reading"><div class="indoor-history-head"><strong>${escapeHtml(item.location_name)}</strong><span class="pill good">Live sensor</span></div><div class="indoor-reading-values">${readings.map(([name, value, unit]) => `<span><strong>${name}</strong> ${escapeHtml(value)} <small>${unit}</small></span>`).join('')}</div><small>Last updated: ${escapeHtml(item.observed_at || 'Not supplied')} · ${escapeHtml(item.source_label)}</small></article>`;
      })
      .join('');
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
    target.innerHTML = data.guidance
      .map(
        (item, index) =>
          `<label class="checklist-item"><input type="checkbox"><span><strong>${index + 1}. ${escapeHtml(item.step)}</strong><p>${escapeHtml(item.what_to_do)}</p><p><strong>Why it matters:</strong> ${escapeHtml(item.why_it_matters)}</p></span></label>`
      )
      .join('');
  } catch (error) {
    target.innerHTML = `<div class="notice danger">${escapeHtml(error.message)}</div>`;
  }
}

export { indoorPage, renderIndoorHistory, loadIndoorReadings, loadHomeAssistantReadings, loadIndoorGuidance };
