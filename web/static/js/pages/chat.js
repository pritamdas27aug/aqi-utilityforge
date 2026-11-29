// Extracted from app.js during ES module split.
import { state } from '../state.js';
import { $ } from '../dom.js';
import { AI_REQUEST_TIMEOUT_MS } from '../config.js';
import { api } from '../api.js';
import { pageHeader, setBusy, toast, scrollChatToBottom } from '../ui.js';
import { escapeHtml, icon, formatSnapshotSummary } from '../formatters.js';
import { activeProfile, isSelfProfile, chatOutdoorPrompt, chatOutdoorLabel, chatPrivacyOwner, chatConsentText } from '../profiles.js';
import { renderChatBubble } from '../chat-format.js';

function localDateInputValue(date = new Date()) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}
function activeChatDestination() {
  if (!state.destinationResult || state.chatLocationOverride === 'current') return null;
  return state.destinationResult;
}

function chatLocationSummaryText(profile) {
  const destination = activeChatDestination();
  if (destination) {
    const label = [destination.city, destination.region].filter(Boolean).join(', ') || 'your destination';
    return `Using the destination check for ${label} by default. Mention a city in your question to check that city instead.`;
  }
  if (state.currentCoordinates) {
    return 'Using your current location by default. Mention a city in your question to check that city instead.';
  }
  const label = state.snapshotLocationLabel || [profile?.city, profile?.state].filter(Boolean).join(', ') || 'your household city';
  return `Using ${label} by default. Mention a city in your question to check that city instead.`;
}
function chatPage() {
  const profile = activeProfile();
  const selfSelected = isSelfProfile(profile);
  const outdoorPrompt = chatOutdoorPrompt(profile);
  const chatLocationAction = `<button class="button button-secondary" id="use-location-chat">${icon('my_location')} ${state.currentCoordinates ? 'Refresh my location' : 'Use my location'}</button>`;
  const locationSummary = chatLocationSummaryText(profile);
  return `${pageHeader('UtilityForge AI', 'Ask about the air around you', 'Ask about a place, an outdoor activity, commuting or practical home precautions. The assistant uses the available global model estimate and explains its limits.', chatLocationAction)}<div class="chat-location-summary">${icon('location_on')}<span id="chat-location-text">${escapeHtml(locationSummary)}</span></div><div class="notice warning" style="margin-bottom:15px">${icon('privacy_tip')}<span>Your question and public air-quality context are sent to an AI model for monitoring and analysis. <span id="chat-privacy-owner">${escapeHtml(chatPrivacyOwner(profile))} age and health notes are included only when you explicitly select the sharing option for this question.</span> If you use current location, coordinates are sent to Open-Meteo for that one-time data check and are not saved to your profile. Do not enter medical record numbers or other highly sensitive details.</span></div><div class="chat-layout"><aside class="chat-sidebar"><button id="new-chat" class="button button-primary">${icon('add')} New question</button><div class="chat-sidebar-title">SUGGESTED QUESTIONS</div><button class="chat-shortcut" data-prompt="What air-quality information should I check before travelling tomorrow morning?">I'm travelling tomorrow. What should I check?</button><button id="chat-outdoor-shortcut" class="chat-shortcut" data-prompt="${escapeHtml(outdoorPrompt)}">${chatOutdoorLabel(profile)}</button><button class="chat-shortcut" data-prompt="How can I reduce common indoor sources of air pollution at home?">How can I improve indoor air?</button><button class="chat-shortcut" data-prompt="Explain today's AQI estimate and what precautions are reasonable today.">Explain today's AQI estimate.</button></aside><section class="chat-main"><div class="chat-heading"><div><strong>UtilityForge AI</strong><small>General air-quality information, not medical diagnosis or treatment</small></div><span class="pill teal">AI-powered</span></div><div id="chat-messages" class="chat-messages" role="log" aria-label="Conversation" tabindex="0">${state.chat.length ? state.chat.map(renderChatBubble).join('') : `<div class="empty-state"><div>${icon('auto_awesome')}</div><strong>What would you like to understand?</strong><p>Choose a suggested question or type your own. Select the person whose circumstances should guide the answer.</p></div>`}</div><form id="chat-form" class="chat-composer"><div class="chat-context"><div class="form-field"><label id="chat-profile-label" for="chat-profile">${selfSelected ? 'You' : 'Family member'}</label><select id="chat-profile">${state.profiles.map((item) => `<option value="${item.id}" ${item.id === profile.id ? 'selected' : ''}>${escapeHtml(item.member_name)}${isSelfProfile(item) ? ' (you)' : ''}</option>`).join('')}</select></div></div><div class="chat-input-row"><textarea id="chat-question" aria-label="Your air-quality question" placeholder="Ask about the air around you, or mention a city in your question…" rows="2" required></textarea><button class="button button-primary" type="submit" aria-label="Send question">${icon('send')}</button></div><label class="chat-consent"><input id="share-health" type="checkbox"><span id="chat-consent-text">${escapeHtml(chatConsentText(profile))}</span></label></form></section></div>`;
}
async function ensureChatLocation() {
  // Never request geolocation just because the chat page opened. Reuse only
  // coordinates the user already granted elsewhere; the explicit button calls
  // checkBrowserLocation directly.
  return state.currentCoordinates;
}

async function sendChatMessage(event) {
  event.preventDefault();
  const question = $('#chat-question').value.trim();
  if (!question) return;
  const profileId = Number($('#chat-profile').value);
  const guidanceProfile = state.profiles.find((item) => item.id === profileId) || activeProfile();
  const destination = activeChatDestination();
  const city = destination?.city || guidanceProfile?.city || '';
  const region = destination?.region ?? guidanceProfile?.state ?? '';
  const shareHealth = $('#share-health').checked;
  state.chat.push({ role: 'user', text: question });
  const messages = $('#chat-messages');
  messages.innerHTML =
    state.chat.map(renderChatBubble).join('') +
    `<div class="chat-bubble assistant" id="chat-pending"><span class="bubble-label">UtilityForge AI</span><span class="loading"><span class="spinner"></span>Checking sources and preparing an answer…</span></div>`;
  $('#chat-question').value = '';
  $('#share-health').checked = false;
  scrollChatToBottom();
  const button = $('button[type="submit"]', event.currentTarget);
  setBusy(button, true, 'Sending');
  try {
    // A destination check is an explicit place choice, so it takes priority
    // over previously saved GPS coordinates unless the user re-detects location.
    const coordinates = destination ? null : await ensureChatLocation();
    const result = await api('/api/chat', {
      method: 'POST',
      timeout: AI_REQUEST_TIMEOUT_MS,
      body: JSON.stringify({
        question,
        profile_id: profileId,
        city,
        state: region,
        share_health_details: shareHealth,
        latitude: coordinates?.latitude ?? null,
        longitude: coordinates?.longitude ?? null,
        accuracy: coordinates?.accuracy ?? null,
      }),
    });
    state.chat.push({ role: 'assistant', text: result.answer });
    const pending = $('#chat-pending');
    if (pending) pending.remove();
    messages.innerHTML = state.chat.map(renderChatBubble).join('');
    const sourceNote = formatSnapshotSummary(result.snapshot);
    const note = document.createElement('div');
    note.className = 'chat-bubble assistant';
    const providerNote =
      result.provider === 'local_fallback'
        ? `<p class="small"><strong>Local fallback used:</strong> ${escapeHtml(result.notice || 'The AI model was unavailable.')}</p>`
        : `<p class="small"><strong>Generated by the AI model.</strong></p>`;
    const healthOwner = isSelfProfile(guidanceProfile) ? 'Your' : guidanceProfile?.member_name ? `${guidanceProfile.member_name}’s` : 'The selected profile’s';
    const healthNote = result.health_details_shared
      ? `${healthOwner} age and optional health notes were sent to the AI model for this answer because you enabled sharing.`
      : 'No health notes were sent to the AI model for this answer.';
    note.innerHTML = `<span class="bubble-label">DATA CONTEXT</span>${providerNote}<p class="small">${escapeHtml(sourceNote)}</p><p class="small">${escapeHtml(healthNote)}</p>`;
    messages.appendChild(note);
    scrollChatToBottom();
  } catch (error) {
    const pending = $('#chat-pending');
    if (pending) pending.remove();
    state.chat.push({ role: 'assistant', text: `I couldn't complete that request. ${error.message}\n\nYour question is still available in the conversation. Please try again later.` });
    messages.innerHTML = state.chat.map(renderChatBubble).join('');
    toast(error.message, 'error');
    scrollChatToBottom();
  } finally {
    setBusy(button, false);
  }
}

export { localDateInputValue, activeChatDestination, chatLocationSummaryText, chatPage, ensureChatLocation, sendChatMessage };
