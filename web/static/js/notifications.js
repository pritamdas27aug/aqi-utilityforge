// Extracted from app.js during ES module split.
import { state, notificationStorageKey } from './state.js';
import { NOTIFICATION_INTERVAL_MS, AI_REQUEST_TIMEOUT_MS } from './config.js';
import { api } from './api.js';
import { toast, setBusy } from './ui.js';
import { activeProfile } from './profiles.js';
import { renderCurrentPage } from './router.js';

function notificationPermission() {
  if (!('Notification' in window)) return 'unsupported';
  return Notification.permission;
}

function restoreNotificationPreference() {
  let saved = false;
  try {
    saved = localStorage.getItem(notificationStorageKey()) === 'enabled';
  } catch (_error) {}
  state.notificationsEnabled = saved && notificationPermission() === 'granted';
}

async function registerNotificationWorker() {
  if (!('serviceWorker' in navigator)) return null;
  try {
    return await navigator.serviceWorker.register('/sw.js', { scope: '/' });
  } catch (_error) {
    return null;
  }
}

function startHourlyNotifications() {
  if (!state.notificationsEnabled || state.notificationTimer) return;
  state.notificationTimer = window.setInterval(() => generateHourlyNotification(), NOTIFICATION_INTERVAL_MS);
}

function stopHourlyNotifications() {
  if (state.notificationTimer) window.clearInterval(state.notificationTimer);
  state.notificationTimer = null;
}

async function showBrowserNotification(notification) {
  const raw = String(notification?.body || '');
  const body = raw.length > 190 ? `${raw.slice(0, 187).trimEnd()}…` : raw;
  const title = String(notification?.title || 'UtilityForge air-quality update');
  const options = {
    body,
    icon: '/static/favicon.svg',
    badge: '/static/favicon.svg',
    tag: 'utilityforge-aqi',
    renotify: true,
    data: { url: '/?page=notifications' },
  };
  try {
    const registration = navigator.serviceWorker ? await navigator.serviceWorker.getRegistration('/') : null;
    if (registration?.showNotification) {
      await registration.showNotification(title, options);
      return;
    }
    new Notification(title, options);
  } catch (_error) {
    try {
      new Notification(title, options);
    } catch (_ignored) {}
  }
}

async function generateHourlyNotification(options = {}) {
  if (!state.notificationsEnabled || notificationPermission() !== 'granted') return null;
  if (state.notificationBusy) return null;
  state.notificationBusy = true;
  try {
    const coordinates = state.currentCoordinates;
    const selection = state.locationSelection?.mode === 'city' ? state.locationSelection : null;
    const result = await api('/api/notifications/check', {
      method: 'POST',
      timeout: AI_REQUEST_TIMEOUT_MS,
      body: JSON.stringify({
        profile_id: activeProfile()?.id ?? null,
        city: selection?.city || '',
        state: selection?.region || '',
        latitude: coordinates?.latitude ?? null,
        longitude: coordinates?.longitude ?? null,
        accuracy: coordinates?.accuracy ?? null,
      }),
    });
    await showBrowserNotification(result);
    if (state.activePage === 'notifications') renderCurrentPage();
    else toast('New hourly air-quality update received.', 'success');
    return result;
  } catch (error) {
    if (!options.quiet) toast(`Hourly update failed: ${error.message}`, 'error');
    return null;
  } finally {
    state.notificationBusy = false;
  }
}

async function enableBrowserNotifications(button) {
  if (notificationPermission() === 'unsupported') {
    toast('This browser does not support notifications.', 'error');
    return;
  }
  setBusy(button, true, 'Enabling');
  try {
    const permission = await Notification.requestPermission();
    if (permission !== 'granted') {
      toast('Notification permission was not granted. Allow notifications in your browser settings to use hourly updates.', 'warning');
      return;
    }
    await registerNotificationWorker();
    state.notificationsEnabled = true;
    try {
      localStorage.setItem(notificationStorageKey(), 'enabled');
    } catch (_error) {}
    startHourlyNotifications();
    toast('Hourly notifications are on. Your first AI-generated update is on its way.', 'success');
    await generateHourlyNotification();
    renderCurrentPage();
  } finally {
    setBusy(button?.isConnected ? button : null, false);
  }
}

function disableBrowserNotifications() {
  stopHourlyNotifications();
  state.notificationsEnabled = false;
  try {
    localStorage.removeItem(notificationStorageKey());
  } catch (_error) {}
  toast('Hourly notifications turned off.', 'success');
  renderCurrentPage();
}

export {
  notificationPermission,
  restoreNotificationPreference,
  registerNotificationWorker,
  startHourlyNotifications,
  stopHourlyNotifications,
  showBrowserNotification,
  generateHourlyNotification,
  enableBrowserNotifications,
  disableBrowserNotifications,
};
