// Extracted from app.js during ES module split.
import { state } from '../state.js';
import { api } from '../api.js';
import { escapeHtml, icon, providerLabel } from '../formatters.js';
import { pageHeader } from '../ui.js';
import { notificationPermission } from '../notifications.js';

async function notificationsPage() {
  let items = [];
  let loadError = '';
  try {
    items = (await api('/api/notifications')).notifications || [];
  } catch (error) {
    loadError = error.message;
  }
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
    ? `<div class="notification-list">${items.map((item) => `<article class="notification-item ${item.is_read ? '' : 'unread'}"><div class="notification-item-top"><strong>${escapeHtml(item.title)}</strong><span class="pill ${item.is_read ? 'neutral' : 'teal'}">${item.is_read ? 'Read' : 'New'}</span></div><p>${escapeHtml(item.body)}</p><div class="notification-item-meta">${icon('location_on')} ${escapeHtml(item.location_label || 'Selected location')} · ${escapeHtml(item.category || 'Category unavailable')} · ${escapeHtml(providerLabel(item.provider))} · ${escapeHtml(item.created_at || '')}</div></article>`).join('')}</div>`
    : `<div class="empty-state"><div>${icon('notifications_none')}</div><strong>No updates yet</strong><p>Enable notifications to receive your first AI-generated air-quality update.</p></div>`;
  const errorNotice = loadError
    ? `<div class="notice danger" style="margin-bottom:17px">${icon('error')}<span>Could not load notification history: ${escapeHtml(loadError)}</span><button id="retry-notifications" class="button button-secondary" type="button">Retry</button></div>`
    : '';
  return `${pageHeader('NOTIFICATIONS', 'Hourly air-quality guidance', 'AI-generated updates based on the air-quality data UtilityForge is already refreshing for your selected location.')}${errorNotice}<section class="card">${control}</section><section class="card" style="margin-top:17px"><div class="card-title-row"><h2 class="card-title">${icon('history')} Update history</h2>${items.some((item) => !item.is_read) ? '<button id="notifications-read-all" class="button button-secondary" type="button">Mark all read</button>' : ''}</div>${history}</section><div class="notice warning" style="margin-top:17px">${icon('info')}<span>Hourly updates are delivered while this app tab is open. Closing the tab stops them; this local prototype does not use a background push service. Health notes are never included in notifications.</span></div>`;
}

export { notificationsPage };
