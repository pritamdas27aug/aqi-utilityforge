// Extracted from app.js during ES module split.
import { state } from './state.js';
import { api } from './api.js';
import { PAGE_LABELS } from './config.js';
import { loadProfiles, activeProfile } from './profiles.js';
import { setTopbarState } from './topbar.js';
import { snapshotStatus, locationMeta } from './formatters.js';
import { toast } from './ui.js';
import { showApp, showAuth } from './auth.js';
import { restoreNotificationPreference, registerNotificationWorker, startHourlyNotifications } from './notifications.js';
import { restoreCachedLocationState, restorePreferredLocation } from './location.js';
import { loadSnapshot, ensureAutoRefresh } from './air-quality.js';
import { navigate } from './navigation.js';
import { renderCurrentPage } from './router.js';

async function startSignedInSession(user) {
  // Reset account-scoped UI state before restoring this account's saved location.
  state.user = user;
  state.snapshot = null;
  state.snapshotIsCached = false;
  state.snapshotCachedAt = null;
  state.snapshotLocation = '';
  state.snapshotLocationLabel = '';
  state.currentCoordinates = null;
  state.locationSelection = null;
  state.destinationResult = null;
  state.chatLocationOverride = null;
  state.chat = [];
  state.plannerResult = null;
  state.plannerChecks.clear();
  await loadProfiles();
  // Restore the last successful result before the background refresh begins.
  restoreCachedLocationState();
  if (state.snapshot) {
    setTopbarState({ ...snapshotStatus(state.snapshot), meta: locationMeta(), busy: true });
  } else {
    setTopbarState({ status: 'Checking air data', tone: 'neutral', busy: true, meta: '' });
  }
  showApp();
  // Notification setup does not depend on the air-quality refresh, so start it
  // before any slow geocoding or model request.
  restoreNotificationPreference();
  registerNotificationWorker()
    .then(() => {
      if (state.notificationsEnabled) startHourlyNotifications();
    })
    .catch(() => {});
  if (state.notificationsEnabled) startHourlyNotifications();
  try {
    await restorePreferredLocation();
  } catch (error) {
    if (state.snapshot) {
      setTopbarState({ status: 'Saved · refresh failed', tone: 'bad', busy: false, meta: 'Last saved' });
      toast(`Showing your last saved air-quality result. The latest refresh failed: ${error.message}`, 'warning');
      renderCurrentPage();
    } else {
      setTopbarState({ status: 'Refresh failed', tone: 'bad', busy: false, meta: '' });
      toast(`Location refresh failed: ${error.message}. Showing your household city instead.`, 'warning');
      const profile = activeProfile();
      if (profile) loadSnapshot(profile.city, profile.state, { quiet: true, persist: false }).catch(() => {});
    }
  }
  ensureAutoRefresh();
}

async function boot() {
  try {
    const result = await api('/api/me');
    await startSignedInSession(result.user);
    const requestedPage = new URLSearchParams(window.location.search).get('page');
    if (requestedPage && PAGE_LABELS[requestedPage]) navigate(requestedPage);
  } catch (_error) {
    showAuth();
  }
}

export { startSignedInSession, boot };
