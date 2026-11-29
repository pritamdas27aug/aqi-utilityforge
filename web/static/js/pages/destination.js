// Extracted from app.js during ES module split.
import { state } from '../state.js';
import { activeProfile } from '../profiles.js';
import { escapeHtml, icon } from '../formatters.js';
import { pageHeader } from '../ui.js';
import { sourceSnapshot } from '../air-quality.js';
import { localDateInputValue } from './chat.js';

function renderDestinationResult(result) {
  if (!result?.snapshot) return '';
  const dateNote = result.travelDate ? ` on ${escapeHtml(result.travelDate)}` : '';
  const modeNote = result.mode ? ` · Travel mode: ${escapeHtml(result.mode)}` : '';
  return `<div class="notice">${icon('fact_check')}<span>Destination check for <strong>${escapeHtml(result.city)}, ${escapeHtml(result.region)}</strong>${dateNote}${modeNote}. The result describes city-level data retrieved now, not a forecast or route exposure measurement.</span></div><div style="margin-top:15px">${sourceSnapshot(result.snapshot)}</div><div style="margin-top:14px"><button class="button button-secondary" type="button" data-ask-destination>${icon('auto_awesome')} Ask UtilityForge AI about this destination</button></div>`;
}
function destinationPage() {
  const profile = activeProfile();
  const result = state.destinationResult;
  return `${pageHeader('DESTINATION CHECKER', 'Check before you travel', 'Review available air-quality information for a destination. This is a city-level model estimate, not a route-by-route exposure measurement.')}<section class="card"><form id="destination-form" class="grid grid-2"><div class="form-field"><label for="dest-city">Destination city</label><input id="dest-city" value="${escapeHtml(profile.city)}" placeholder="e.g. Gurugram" required></div><div class="form-field"><label for="dest-state">State / region / country</label><input id="dest-state" value="${escapeHtml(profile.state)}" required></div><div class="form-field"><label for="dest-date">Travel date</label><input id="dest-date" type="date" value="${localDateInputValue()}"></div><div class="form-field"><label for="dest-mode">Travel mode</label><select id="dest-mode"><option>Not decided</option><option>Public transport</option><option>Private car</option><option>Taxi or ride-hailing</option><option>Motorcycle or scooter</option><option>Walking</option><option>Cycling</option></select></div><div class="full-span"><button class="button button-primary" type="submit">${icon('travel_explore')} Check destination air quality</button></div></form></section><div id="destination-results" style="margin-top:19px">${result ? renderDestinationResult(result) : `<div class="empty-state"><div>${icon('map')}</div><strong>Your destination check will appear here</strong><p>Enter the destination above. UtilityForge will query the available sources at the time you ask.</p></div>`}</div><div class="notice warning" style="margin-top:16px">${icon('info')}<span>Travel date and mode help frame your question, but the current data integration does not provide forecasts for a precise route or calculate personal exposure during the journey.</span></div>`;
}

export { renderDestinationResult, destinationPage };
