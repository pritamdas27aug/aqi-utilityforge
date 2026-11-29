// Extracted from app.js during ES module split.
import { $ } from './dom.js';
import { PAGE_LABELS } from './config.js';
import { state } from './state.js';
import { refreshCountdownText } from './formatters.js';
import { isCompactLayout } from './navigation.js';

function renderTopbar() {
  const context = $('#topbar-page-context');
  if (context) context.textContent = PAGE_LABELS[state.activePage] || 'Overview';

  const statusText = state.topbarStatus || 'No air data yet';
  const compact = isCompactLayout();
  const metaText = compact ? statusText : state.topbarMeta || '';
  const label = state.snapshotLocationLabel || 'Set your location';
  const labelNode = $('#topbar-location-label');
  if (labelNode) {
    labelNode.textContent = label;
    labelNode.title = label;
  }
  const chip = $('#topbar-location-button');
  if (chip) {
    chip.classList.toggle('is-empty', !state.snapshotLocationLabel);
    chip.classList.toggle('is-busy', Boolean(state.topbarBusy));
    chip.setAttribute('aria-busy', String(Boolean(state.topbarBusy)));
    chip.setAttribute('aria-label', `Choose a location. ${label}${metaText ? `, ${metaText}` : ''}`);
  }
  const meta = $('#topbar-location-meta');
  if (meta) meta.textContent = metaText;

  const status = $('#aqi-status');
  if (status) {
    status.dataset.tone = state.topbarTone || 'neutral';
    status.setAttribute('aria-label', statusText);
  }
  const statusLabel = $('#aqi-status-label');
  if (statusLabel) statusLabel.textContent = statusText;
  const countdown = $('#aqi-refresh-countdown');
  if (countdown) {
    const text = refreshCountdownText();
    countdown.textContent = text;
    countdown.hidden = !text;
  }

  const userName = state.user?.display_name || 'User';
  if ($('#topbar-user-name')) $('#topbar-user-name').textContent = userName;
  if ($('#topbar-user-avatar')) $('#topbar-user-avatar').textContent = userName.trim().slice(0, 1).toUpperCase();
  if ($('#account-display-name')) $('#account-display-name').textContent = userName;
}

function setTopbarState({ status, tone, busy, meta } = {}) {
  if (status !== undefined) state.topbarStatus = status;
  if (tone !== undefined) state.topbarTone = tone;
  if (busy !== undefined) state.topbarBusy = busy;
  if (meta !== undefined) state.topbarMeta = meta;
  renderTopbar();
}

export { renderTopbar, setTopbarState };
