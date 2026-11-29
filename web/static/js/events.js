// Extracted from app.js during ES module split.
import { state } from './state.js';
import { $, $$ } from './dom.js';
import { api } from './api.js';
import { toast, setBusy } from './ui.js';
import { icon, escapeHtml } from './formatters.js';
import { applyTheme } from './theme.js';
import { navigate } from './navigation.js';
import { renderCurrentPage } from './router.js';
import { activeProfile, loadProfiles, openProfileDialog, updateChatIdentityCopy, renderProfileSelector } from './profiles.js';
import { signOut } from './auth.js';
import { clearSavedLocation, checkBrowserLocation } from './location.js';
import { refreshSelectedAirQuality, loadSnapshot, sourceSnapshot } from './air-quality.js';
import { sendChatMessage, ensureChatLocation } from './pages/chat.js';
import { renderDestinationResult } from './pages/destination.js';
import { renderPlannerResult, bindPlannerChecks } from './pages/planner.js';
import { loadIndoorReadings, loadHomeAssistantReadings } from './pages/indoor.js';
import { enableBrowserNotifications, disableBrowserNotifications, generateHourlyNotification } from './notifications.js';

// Switching the guidance profile keeps the selected location so the air-quality
// result the user chose is not silently discarded.
$('#active-profile-select')?.addEventListener('change', (event) => {
  state.activeProfileId = Number(event.target.value);
  renderProfileSelector();
  const profile = activeProfile();
  if (profile) toast(`Viewing guidance for ${profile.member_name}.`, 'info');
  renderCurrentPage();
});

document.addEventListener('click', (event) => {
  if (!event.target.closest('[data-theme-toggle]')) return;
  const current = document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light';
  applyTheme(current === 'dark' ? 'light' : 'dark', true);
});

// The destination result is inserted dynamically, so delegate its assistant
// shortcut rather than binding it after every check.
document.addEventListener('click', (event) => {
  if (!event.target.closest('[data-ask-destination]') || !state.destinationResult) return;
  state.chatLocationOverride = 'destination';
  navigate('chat');
  const input = $('#chat-question');
  if (input) {
    input.value = 'Before travelling there, what should I check about the air quality and what precautions are reasonable?';
    input.focus();
  }
});
function bindPageEvents() {
  $('#refresh-dashboard')?.addEventListener('click', async () => {
    const button = $('#refresh-dashboard');
    setBusy(button, true, 'Refreshing air data');
    try {
      await refreshSelectedAirQuality();
    } catch (error) {
      toast(error.message, 'error');
    } finally {
      setBusy(button.isConnected ? button : null, false);
    }
  });
  $('#refresh-air-quality')?.addEventListener('click', async (event) => {
    const button = event.currentTarget;
    setBusy(button, true, 'Refreshing');
    try {
      await refreshSelectedAirQuality();
    } catch (error) {
      toast(error.message, 'error');
    } finally {
      setBusy(button.isConnected ? button : null, false);
    }
  });
  $('#use-location-dashboard')?.addEventListener('click', (event) => checkBrowserLocation(event.currentTarget));
  $('#use-location-dashboard-empty')?.addEventListener('click', (event) => checkBrowserLocation(event.currentTarget));
  $('#use-location-air-quality')?.addEventListener('click', (event) => checkBrowserLocation(event.currentTarget));
  $('#use-location-chat')?.addEventListener('click', (event) => checkBrowserLocation(event.currentTarget));
  $('#manage-family')?.addEventListener('click', () => navigate('family'));
  $('#enable-notifications')?.addEventListener('click', (event) => enableBrowserNotifications(event.currentTarget));
  $('#disable-notifications')?.addEventListener('click', disableBrowserNotifications);
  $('#send-test-notification')?.addEventListener('click', async (event) => {
    const button = event.currentTarget;
    setBusy(button, true, 'Preparing');
    try {
      await generateHourlyNotification();
    } finally {
      setBusy(button.isConnected ? button : null, false);
    }
  });
  $('#notifications-read-all')?.addEventListener('click', async () => {
    try {
      await api('/api/notifications/read-all', { method: 'POST', body: '{}' });
      renderCurrentPage();
    } catch (error) {
      toast(error.message, 'error');
    }
  });
  $('#retry-notifications')?.addEventListener('click', () => renderCurrentPage());
  $('#retry-settings')?.addEventListener('click', () => renderCurrentPage());
  $('#recovery-question-form')?.addEventListener('submit', async (event) => {
    event.preventDefault();
    const formElement = event.currentTarget;
    const button = $('button[type="submit"]', formElement);
    const form = new FormData(formElement);
    const questionInput = $('#recovery-question');
    const answerInput = $('#recovery-answer');
    const passwordInput = $('#recovery-current-password');
    const status = $('#recovery-question-status');
    setBusy(button, true, 'Saving');
    try {
      const result = await api('/api/account/recovery-question', {
        method: 'POST',
        body: JSON.stringify({ question: form.get('question'), answer: form.get('answer'), current_password: form.get('current_password') }),
      });
      if (questionInput) questionInput.value = result.question;
      if (answerInput) answerInput.value = '';
      if (passwordInput) passwordInput.value = '';
      if (status) status.textContent = result.message;
      toast(result.message, 'success');
    } catch (error) {
      if (status) status.textContent = error.message;
      toast(error.message, 'error');
    } finally {
      setBusy(button?.isConnected ? button : null, false);
    }
  });
  $$('[data-go]').forEach((button) => button.addEventListener('click', () => navigate(button.dataset.go)));

  $('#air-form')?.addEventListener('submit', async (event) => {
    event.preventDefault();
    const city = $('#aqi-city').value.trim(),
      region = $('#aqi-state').value.trim();
    const button = $('button[type="submit"]', event.currentTarget);
    setBusy(button, true, 'Checking sources');
    try {
      const snapshot = await loadSnapshot(city, region, { force: true, render: false });
      const target = $('#aqi-results');
      if (target) target.innerHTML = sourceSnapshot(snapshot);
    } catch (error) {
      const target = $('#aqi-results');
      if (target) target.innerHTML = `<div class="notice danger">${icon('error')}<span>${escapeHtml(error.message)}</span></div>`;
    } finally {
      setBusy(button, false);
    }
  });

  $('#destination-form')?.addEventListener('submit', async (event) => {
    event.preventDefault();
    const city = $('#dest-city').value.trim(),
      region = $('#dest-state').value.trim();
    const button = $('button[type="submit"]', event.currentTarget);
    setBusy(button, true, 'Checking destination');
    try {
      const snapshot = await loadSnapshot(city, region, { force: true, render: false, transient: true });
      const travelDate = $('#dest-date').value;
      const mode = $('#dest-mode').value;
      state.destinationResult = { snapshot, city, region, travelDate, mode };
      state.chatLocationOverride = 'destination';
      const target = $('#destination-results');
      if (target) target.innerHTML = renderDestinationResult(state.destinationResult);
    } catch (error) {
      const target = $('#destination-results');
      if (target) target.innerHTML = `<div class="notice danger">${icon('error')}<span>${escapeHtml(error.message)}</span></div>`;
    } finally {
      setBusy(button, false);
    }
  });

  $('#planner-form')?.addEventListener('submit', async (event) => {
    event.preventDefault();
    const button = $('button[type="submit"]', event.currentTarget);
    setBusy(button, true, 'Building your plan');
    try {
      const result = await api('/api/daily-plan', {
        method: 'POST',
        body: JSON.stringify({
          profile_id: activeProfile().id,
          city: $('#planner-city').value.trim(),
          state: $('#planner-state').value.trim(),
          trip_count: Number($('#planner-trips').value),
          travel_mode: $('#planner-mode').value,
        }),
      });
      state.plannerResult = result;
      state.plannerChecks.clear();
      $('#planner-results').innerHTML = renderPlannerResult(result);
      toast('Your daily plan is ready.', 'success');
      bindPlannerChecks();
    } catch (error) {
      toast(error.message, 'error');
    } finally {
      setBusy(button, false);
    }
  });

  $$('[data-room]').forEach((button) =>
    button.addEventListener('click', () => {
      state.room = button.dataset.room;
      renderCurrentPage();
    })
  );

  $('#indoor-location-name')?.addEventListener('change', () => loadIndoorReadings());
  $('#refresh-indoor-history')?.addEventListener('click', () => {
    loadIndoorReadings();
    loadHomeAssistantReadings();
  });
  $('#indoor-reading-form')?.addEventListener('submit', async (event) => {
    event.preventDefault();
    const formElement = event.currentTarget;
    const button = $('button[type="submit"]', formElement);
    const optionalNumber = (selector) => ($(selector).value.trim() === '' ? null : Number($(selector).value));
    const locationName = $('#indoor-location-name').value;
    const payload = {
      location_name: locationName,
      location_type: locationName === 'Car' ? 'car' : locationName === 'Other' ? 'other' : 'room',
      pm25: optionalNumber('#indoor-pm25'),
      pm10: optionalNumber('#indoor-pm10'),
      device_aqi: optionalNumber('#indoor-device-aqi'),
      source_label: $('#indoor-source').value,
      notes: $('#indoor-notes').value.trim(),
    };
    if (payload.pm25 === null && payload.pm10 === null && payload.device_aqi === null) {
      toast('Enter at least one reading from your monitor or device.', 'warning');
      return;
    }
    setBusy(button, true, 'Saving reading');
    try {
      await api('/api/indoor-readings', { method: 'POST', body: JSON.stringify(payload) });
      formElement.reset();
      $('#indoor-location-name').value = locationName;
      toast('Indoor reading saved to your household history.', 'success');
      await loadIndoorReadings();
    } catch (error) {
      toast(error.message, 'error');
    } finally {
      setBusy(button, false);
    }
  });

  $('#new-chat')?.addEventListener('click', () => {
    state.chat = [];
    renderCurrentPage();
  });
  $$('[data-prompt]').forEach((button) =>
    button.addEventListener('click', () => {
      const input = $('#chat-question');
      if (!input) return;
      input.value = button.dataset.prompt;
      input.focus();
    })
  );
  $('#chat-profile')?.addEventListener('change', updateChatIdentityCopy);
  updateChatIdentityCopy();
  $('#chat-form')?.addEventListener('submit', sendChatMessage);
  if (state.activePage === 'chat') ensureChatLocation();

  $('#add-family')?.addEventListener('click', () => openProfileDialog());
  $$('[data-edit-profile]').forEach((button) =>
    button.addEventListener('click', () => {
      const profile = state.profiles.find((item) => item.id === Number(button.dataset.editProfile));
      if (profile) openProfileDialog(profile);
    })
  );
  $$('[data-remove-profile]').forEach((button) =>
    button.addEventListener('click', async () => {
      const id = Number(button.dataset.removeProfile);
      const profile = state.profiles.find((item) => item.id === id);
      if (!profile || !window.confirm(`Remove ${profile.member_name} from your household?`)) return;
      try {
        await api(`/api/profiles/${id}`, { method: 'DELETE' });
        await loadProfiles();
        toast('Family profile removed.', 'success');
        renderCurrentPage();
      } catch (error) {
        toast(error.message, 'error');
      }
    })
  );
  $('#settings-signout')?.addEventListener('click', signOut);
  $('#clear-saved-location')?.addEventListener('click', clearSavedLocation);
}
window.addEventListener('hashchange', () => {
  const page = location.hash.replace('#', '');
  if (page && page !== state.activePage) navigate(page, false);
});

export { bindPageEvents };
