// Extracted from app.js during ES module split.
import { state } from '../state.js';
import { profileRelationship } from '../profiles.js';
import { escapeHtml, icon } from '../formatters.js';
import { pageHeader } from '../ui.js';

function familyPage() {
  const cards = state.profiles
    .map(
      (profile) =>
        `<article class="profile-card"><div class="profile-card-top"><div class="avatar">${escapeHtml(profile.member_name.slice(0, 1).toUpperCase())}</div><div style="flex:1;min-width:0"><strong>${escapeHtml(profile.member_name)}</strong><small>${escapeHtml(profileRelationship(profile))} · ${escapeHtml(profile.age)} years old · ${escapeHtml(profile.gender || 'Gender not specified')} ${profile.is_primary ? '· Primary profile' : ''}</small></div>${profile.is_primary ? '<span class="pill good">Primary</span>' : ''}</div><div class="profile-card-content"><div class="profile-location">${icon('location_on')} ${escapeHtml(profile.city)}, ${escapeHtml(profile.state)}</div><div class="profile-health"><strong>Optional health notes</strong>${profile.medical_notes ? escapeHtml(profile.medical_notes) : 'No health notes provided.'}</div></div><div class="profile-card-footer"><button type="button" data-edit-profile="${profile.id}">${icon('edit')} Edit details</button>${profile.is_primary ? '<span class="small muted">Account owner</span>' : `<button type="button" data-remove-profile="${profile.id}" class="danger-link">Remove member</button>`}</div></article>`
    )
    .join('');
  return `${pageHeader('FAMILY MEMBERS', 'Your household, one place', 'Create a separate age, location and optional health-notes profile for each family member.', `<button class="button button-primary" id="add-family">${icon('person_add')} Add family member</button>`)}<div class="notice">${icon('lock')}<span>Family profile details are encrypted in the local SQLite database. Health notes are not sent to the AI unless you enable the separate sharing option in the chat.</span></div><div class="section-row"><div><h2>Family members</h2><p>${state.profiles.length} profile${state.profiles.length === 1 ? '' : 's'} in this household</p></div></div><div class="grid grid-3">${cards}</div>`;
}

export { familyPage };
