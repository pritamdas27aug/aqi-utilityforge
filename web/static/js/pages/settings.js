// Extracted from app.js during ES module split.
import { api } from '../api.js';
import { escapeHtml, icon } from '../formatters.js';
import { pageHeader } from '../ui.js';

async function settingsPage() {
  let settings = null;
  let integrations = null;
  let settingsError = '';
  try {
    settings = await api('/api/settings-summary');
  } catch (error) {
    settingsError = error.message;
  }
  try {
    integrations = await api('/api/status');
  } catch (error) {
    settingsError = settingsError || error.message;
  }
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
  return `${pageHeader('PREFERENCES', 'Settings & privacy', 'Understand where information is stored and what leaves this computer.')}${settingsErrorNotice}<div class="grid grid-2"><section class="card"><div class="card-title-row"><h2 class="card-title">${icon('security')} Account and data</h2></div>${entries
    .slice(0, 4)
    .map(([symbol, title, body]) => `<div class="setting-row">${icon(symbol)}<div><strong>${escapeHtml(title)}</strong><p>${escapeHtml(body)}</p></div></div>`)
    .join('')}</section><section class="card"><div class="card-title-row"><h2 class="card-title">${icon('privacy_tip')} Privacy and AI</h2></div>${entries
    .slice(4)
    .map(([symbol, title, body]) => `<div class="setting-row">${icon(symbol)}<div><strong>${escapeHtml(title)}</strong><p>${escapeHtml(body)}</p></div></div>`)
    .join(
      ''
    )}<div class="setting-row">${icon('dark_mode')}<div><strong>Appearance</strong><p>Use light or dark mode. Your choice is saved in this browser and applies to every page.</p><button class="button button-secondary" type="button" data-theme-toggle style="margin-top:9px"><span data-theme-toggle-label>Switch to dark mode</span></button></div></div><div class="setting-row">${icon('logout')}<div><strong>Sign out</strong><p>End the current browser session on this device.</p><button class="button button-secondary" id="settings-signout" type="button" style="margin-top:9px">Sign out</button></div></div></section></div>${recoveryQuestionCard}${integrationsCard}<div class="notice warning" style="margin-top:17px">${icon('warning')}<span>Do not expose this local prototype directly to the public internet or use it for emergency decisions. Keep a secure backup of your original .env file, especially APP_ENCRYPTION_KEY.</span></div>`;
}

export { settingsPage };
