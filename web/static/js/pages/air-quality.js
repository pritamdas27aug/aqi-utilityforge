// Extracted from app.js during ES module split.
import { state } from '../state.js';
import { activeProfile } from '../profiles.js';
import { escapeHtml, icon } from '../formatters.js';
import { pageHeader } from '../ui.js';
import { sourceSnapshot } from '../air-quality.js';

function airQualityPage() {
  const profile = activeProfile();
  const snapshot = state.snapshot;
  const refreshLabel = state.locationSelection?.mode === 'coordinates' ? 'Refresh saved location' : 'Refresh selected city';
  const action = `<button class="button button-secondary" id="refresh-air-quality">${icon('refresh')} ${refreshLabel}</button>`;
  return `${pageHeader('AIR QUALITY MONITOR', 'Understand the air around you', 'Search for any city worldwide, or use your saved device location. Refreshing the page keeps the last selected place. ', action)}<form id="air-form" class="search-form"><div class="form-field"><label for="aqi-city">City or town</label><input id="aqi-city" value="${escapeHtml(profile.city)}" placeholder="e.g. Delhi, London, Toronto" required></div><div class="form-field"><label for="aqi-state">State / region / country</label><input id="aqi-state" value="${escapeHtml(profile.state)}" placeholder="e.g. Delhi, Ontario, Canada, France"></div><button class="button button-primary" type="submit">${icon('search')} Check latest data</button><button class="button button-secondary" id="use-location-air-quality" type="button">${icon('my_location')} Use my location</button><p class="field-hint full-span">Worldwide city search uses Open-Meteo geocoding. For cities with the same name, enter a state, province or country to narrow the result. When you approve location access, the selected coordinates are saved in this browser so future refreshes can reload data for that place. Clear saved location in Settings.</p></form><div id="aqi-results" style="margin-top:19px">${snapshot ? sourceSnapshot(snapshot) : `<div class="empty-state"><div>${icon('air')}</div><strong>No air-quality data checked yet</strong><p>Search for a city anywhere in the world, or select “Use my location” and allow your browser to share location for this check.</p></div>`}</div>`;
}

export { airQualityPage };
