// Extracted from app.js during ES module split.
import { $ } from './dom.js';
import { state } from './state.js';
import { api } from './api.js';
import { escapeHtml } from './formatters.js';
import { toast, setBusy } from './ui.js';
import { renderCurrentPage } from './router.js';
import { renderTopbar } from './topbar.js';

function activeProfile() {
  return state.profiles.find((profile) => profile.id === Number(state.activeProfileId)) || state.profiles[0] || null;
}

function isSelfProfile(profile = activeProfile()) {
  return Boolean(profile?.is_primary);
}

function profileRelationship(profile) {
  if (isSelfProfile(profile)) return 'You';
  return profile?.relationship || 'Family member';
}

function selectedChatProfile() {
  const selectedId = Number($('#chat-profile')?.value);
  return state.profiles.find((item) => item.id === selectedId) || activeProfile();
}

function chatOutdoorPrompt(profile) {
  if (isSelfProfile(profile)) return 'Should I play outdoors today? What information should I review first?';
  return `For ${profile?.member_name || 'the selected person'}, should they play outdoors today? What information should I review first?`;
}

function chatOutdoorLabel(profile) {
  return isSelfProfile(profile) ? 'Should I play outdoors?' : 'Should they play outdoors?';
}

function chatPrivacyOwner(profile) {
  if (isSelfProfile(profile)) return 'Your';
  return profile?.member_name ? `${profile.member_name}’s` : "The selected family member's";
}

function chatConsentText(profile) {
  const owner = isSelfProfile(profile) ? 'your' : `${profile?.member_name || 'the selected family member'}’s`;
  return `For this answer only, share ${owner} age and optional health notes with the AI model to tailor the general information. This does not provide a diagnosis.`;
}

function updateChatIdentityCopy() {
  const profile = selectedChatProfile();
  const selfSelected = isSelfProfile(profile);
  const setText = (selector, text) => {
    const node = $(selector);
    if (node) node.textContent = text;
  };
  setText('#chat-profile-label', selfSelected ? 'You' : 'Family member');
  setText('#chat-privacy-owner', `${chatPrivacyOwner(profile)} age and health notes are included only when you explicitly select the sharing option for this question.`);
  const outdoor = $('#chat-outdoor-shortcut');
  if (outdoor) {
    outdoor.dataset.prompt = chatOutdoorPrompt(profile);
    outdoor.textContent = chatOutdoorLabel(profile);
  }
  setText('#chat-consent-text', chatConsentText(profile));
}
function renderProfileSelector() {
  const select = $('#active-profile-select');
  if (!select) return;
  select.setAttribute('aria-label', 'Guidance for: select a household profile');
  select.innerHTML = state.profiles
    .map((profile) => `<option value="${profile.id}">${escapeHtml(profile.member_name)} · ${escapeHtml(isSelfProfile(profile) ? 'You' : profile.relationship || 'Family')}</option>`)
    .join('');
  if (state.activeProfileId) select.value = String(state.activeProfileId);
  if (!state.profiles.length) {
    select.innerHTML = '<option value="" disabled>No family profiles available</option>';
    select.disabled = true;
  } else {
    select.disabled = false;
  }
  renderTopbar();
}

async function loadProfiles() {
  const data = await api('/api/profiles');
  state.profiles = data.profiles || [];
  if (!state.profiles.length) throw new Error('No household profile is attached to this account. Contact support before changing your database.');
  if (!state.profiles.some((profile) => profile.id === Number(state.activeProfileId))) {
    state.activeProfileId = state.profiles[0].id;
  }
  renderProfileSelector();
}
const profileDialog = $('#profile-dialog');
function openProfileDialog(profile = null) {
  const editingSelf = isSelfProfile(profile);
  $('#profile-dialog-title').textContent = editingSelf ? 'Edit your profile' : profile ? 'Edit family member' : 'Add family member';
  $('#profile-id').value = profile?.id || '';
  $('#profile-name').value = profile?.member_name || '';
  const relationship = $('#profile-relationship');
  const youOption = relationship.querySelector('option[value="You"]');
  if (youOption) {
    youOption.hidden = !editingSelf;
    youOption.disabled = !editingSelf;
  }
  const relationshipValue = editingSelf ? 'You' : profile?.relationship || 'Family member';
  relationship.value = !editingSelf && String(relationshipValue).trim().toLowerCase() === 'you' ? 'Family member' : relationshipValue;
  $('#profile-gender').value = profile?.gender || 'Prefer not to say';
  $('#profile-age').value = profile?.age || 10;
  $('#profile-city').value = profile?.city || activeProfile()?.city || '';
  $('#profile-state').value = profile?.state || activeProfile()?.state || '';
  $('#profile-health').value = profile?.medical_notes || '';
  $('#save-profile-button').textContent = profile ? 'Save changes' : 'Add family member';
  profileDialog.showModal();
}
function closeProfileDialog() {
  profileDialog.close();
}
$('#close-profile-dialog').addEventListener('click', closeProfileDialog);
$('#cancel-profile').addEventListener('click', closeProfileDialog);
profileDialog.addEventListener('click', (event) => {
  // Native dialog backdrop clicks target the dialog element itself. Avoid
  // treating keyboard-generated clicks (clientX/Y = 0) as backdrop clicks.
  if (event.target === profileDialog) closeProfileDialog();
});
$('#profile-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const id = $('#profile-id').value;
  const editedProfile = id ? state.profiles.find((profile) => profile.id === Number(id)) : null;
  const button = $('#save-profile-button');
  const payload = {
    member_name: $('#profile-name').value.trim(),
    relationship: $('#profile-relationship').value,
    gender: $('#profile-gender').value,
    age: Number($('#profile-age').value),
    city: $('#profile-city').value.trim(),
    state: $('#profile-state').value.trim(),
    medical_notes: $('#profile-health').value.trim(),
  };
  setBusy(button, true, 'Saving profile');
  try {
    if (id) await api(`/api/profiles/${id}`, { method: 'PUT', body: JSON.stringify(payload) });
    else await api('/api/profiles', { method: 'POST', body: JSON.stringify(payload) });
    await loadProfiles();
    closeProfileDialog();
    toast(id ? (isSelfProfile(editedProfile) ? 'Your profile updated.' : 'Family profile updated.') : 'Family member added.', 'success');
    renderCurrentPage();
  } catch (error) {
    toast(error.message, 'error');
  } finally {
    setBusy(button, false);
  }
});

export {
  activeProfile,
  isSelfProfile,
  profileRelationship,
  selectedChatProfile,
  chatOutdoorPrompt,
  chatOutdoorLabel,
  chatPrivacyOwner,
  chatConsentText,
  updateChatIdentityCopy,
  renderProfileSelector,
  loadProfiles,
  profileDialog,
  openProfileDialog,
  closeProfileDialog,
};
