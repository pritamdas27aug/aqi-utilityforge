// Extracted from app.js during ES module split.
import { $ } from './dom.js';
import { state } from './state.js';
import { applyTheme } from './theme.js';
import { icon, escapeHtml } from './formatters.js';
import { scrollChatToBottom } from './ui.js';
import { dashboardPage } from './pages/overview.js';
import { airQualityPage } from './pages/air-quality.js';
import { destinationPage } from './pages/destination.js';
import { plannerPage, bindPlannerChecks } from './pages/planner.js';
import { indoorPage, loadIndoorGuidance, loadIndoorReadings, loadHomeAssistantReadings } from './pages/indoor.js';
import { chatPage } from './pages/chat.js';
import { familyPage } from './pages/family.js';
import { notificationsPage } from './pages/notifications.js';
import { settingsPage } from './pages/settings.js';
import { bindPageEvents } from './events.js';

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
    if (page === 'indoor') {
      loadIndoorGuidance();
      loadIndoorReadings();
      loadHomeAssistantReadings();
    }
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

export { renderCurrentPage };
