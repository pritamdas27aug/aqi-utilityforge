// Extracted from app.js during ES module split.
import { API_TIMEOUT_MS } from './config.js';

function csrfToken() {
  const match = document.cookie.match(/(?:^|; )utilityforge_csrf=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : '';
}

async function api(path, options = {}) {
  const { timeout = API_TIMEOUT_MS, signal, ...requestOptions } = options;
  const headers = new Headers(requestOptions.headers || {});
  if (requestOptions.body !== undefined) headers.set('Content-Type', 'application/json');
  if (!['GET', 'HEAD'].includes((requestOptions.method || 'GET').toUpperCase())) {
    headers.set('X-CSRF-Token', csrfToken());
  }
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeout);
  if (signal) signal.addEventListener('abort', () => controller.abort(), { once: true });
  try {
    const response = await fetch(path, {
      ...requestOptions,
      headers,
      credentials: 'same-origin',
      signal: controller.signal,
    });
    const contentType = response.headers.get('content-type') || '';
    const body = contentType.includes('application/json') ? await response.json() : await response.text();
    if (!response.ok) {
      const message = typeof body === 'object' && body ? body.detail || body.message : body;
      throw new Error(message || `The request failed (${response.status}).`);
    }
    return body;
  } catch (error) {
    if (error.name === 'AbortError') {
      throw new Error('The request took too long. Check your connection and try again.', { cause: error });
    }
    throw error;
  } finally {
    window.clearTimeout(timer);
  }
}

export { csrfToken, api };
