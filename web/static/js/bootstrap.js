// Loads the side-effect modules and starts the application.
import './auth.js';
import './navigation.js';
import './profiles.js';
import './events.js';
import { state } from './state.js';
import { navigate } from './navigation.js';
import { boot } from './session.js';

if ('serviceWorker' in navigator) {
  navigator.serviceWorker.addEventListener('message', (event) => {
    if (event.data?.type === 'utilityforge:open-notifications' && state.user) navigate('notifications');
  });
}

boot();
