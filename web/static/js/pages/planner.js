// Extracted from app.js during ES module split.
import { $$ } from '../dom.js';
import { state } from '../state.js';
import { activeProfile } from '../profiles.js';
import { escapeHtml, icon } from '../formatters.js';
import { pageHeader } from '../ui.js';
import { sourceSnapshot } from '../air-quality.js';

function plannerPage() {
  const profile = activeProfile();
  return `${pageHeader('DAILY PLANNER', 'Build a more considered daily routine', 'Use available air-quality context and practical travel choices to plan your day.')}<section class="card"><form id="planner-form" class="grid grid-3"><div class="form-field"><label for="planner-city">City</label><input id="planner-city" value="${escapeHtml(profile.city)}" required></div><div class="form-field"><label for="planner-state">State / region / country</label><input id="planner-state" value="${escapeHtml(profile.state)}" placeholder="e.g. California, USA or France" required></div><div class="form-field"><label for="planner-trips">Separate journeys planned</label><input id="planner-trips" type="number" min="0" max="30" value="2" required></div><div class="form-field"><label for="planner-mode">Usual travel method</label><select id="planner-mode"><option>Not decided</option><option>Public transport</option><option>Private car</option><option>Taxi or ride-hailing</option><option>Motorcycle or scooter</option><option>Walking</option><option>Cycling</option></select></div><div class="full-span"><button class="button button-primary" type="submit">${icon('event_available')} Build my daily plan</button></div></form></section><div id="planner-results" style="margin-top:20px">${state.plannerResult ? renderPlannerResult(state.plannerResult) : `<div class="empty-state"><div>${icon('calendar_month')}</div><strong>Your daily plan will appear here</strong><p>Build a plan to see morning, afternoon and evening suggestions.</p></div>`}</div>`;
}

function renderPlannerResult(result) {
  const plan = result.plan || {};
  const routine = plan.routine || [];
  return `<section class="card"><div class="card-title-row"><h2 class="card-title">${icon('today')} Today's plan for ${escapeHtml(plan.member || 'your household')}</h2><span class="pill teal">${escapeHtml(plan.location || '')}</span></div><div class="notice">${icon('info')}<span>${escapeHtml(plan.model_category || 'No model AQI category available')}: ${escapeHtml(plan.model_guidance || 'Use the source timestamps to guide decisions.')}</span></div><div class="grid grid-3" style="margin-top:15px">${routine.map((item, index) => `<label class="checklist-item ${state.plannerChecks.has(String(index)) ? 'completed' : ''}"><input type="checkbox" data-plan-check="${index}" ${state.plannerChecks.has(String(index)) ? 'checked' : ''}><span><strong>${escapeHtml(item.time)} · ${escapeHtml(item.action)}</strong><p>Why: ${escapeHtml(item.reason)}</p></span></label>`).join('')}</div><p class="source-meta">${escapeHtml(plan.data_note || '')}</p></section><div class="section-row"><div><h2>Lower-emission alternatives</h2><p>Practical options that may reduce unnecessary vehicle journeys.</p></div></div><div class="grid grid-2">${(result.alternatives || []).map((item) => `<article class="recommendation-card"><span class="recommendation-icon">${icon('eco')}</span><h3>${escapeHtml(item.idea)}</h3><p>${escapeHtml(item.reason)}</p></article>`).join('')}</div>${sourceSnapshot(result.snapshot)}`;
}
function bindPlannerChecks() {
  $$('[data-plan-check]').forEach((input) =>
    input.addEventListener('change', () => {
      const key = input.dataset.planCheck;
      if (input.checked) state.plannerChecks.add(key);
      else state.plannerChecks.delete(key);
      input.closest('.checklist-item').classList.toggle('completed', input.checked);
    })
  );
}

export { plannerPage, renderPlannerResult, bindPlannerChecks };
