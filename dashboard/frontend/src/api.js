import { useEffect, useState } from 'react';

// The substation this browser is looking at. Sent with every request; the API only accepts
// sites of the signed-in user's customer (vendor staff: any site).
let currentSite = localStorage.getItem('nadhir.site') || '';
export function setSite(id) {
  currentSite = id || '';
  if (id) localStorage.setItem('nadhir.site', id);
}
const siteHeader = () => currentSite ? { 'X-Site': currentSite } : {};
// For URLs used directly by the browser (an <audio> src can't send headers).
export const withSite = path => `/api${path}${path.includes('?') ? '&' : '?'}site=${encodeURIComponent(currentSite)}`;

export async function uploadRaw(path, blob) {
  const response = await fetch(`/api${path}`, { method: 'POST', credentials: 'same-origin', body: blob,
    headers: { 'Content-Type': blob.type || 'application/octet-stream', Accept: 'application/json', ...siteHeader() } });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `Upload failed (${response.status}).`);
  return data;
}

export async function getJSON(path, signal) {
  const response = await fetch(`/api${path}`, { signal, credentials: 'same-origin', headers: { Accept: 'application/json', ...siteHeader() } });
  if (response.status === 401) { window.dispatchEvent(new Event('nadhir:logged-out')); throw new Error('Login required.'); }
  if (!response.ok) throw new Error(`API request failed (${response.status}). Check that your Flask API is running.`);
  const type = response.headers.get('content-type') || '';
  if (!type.includes('application/json')) throw new Error('The server did not return JSON. Check API_TARGET and restart Vite.');
  return response.json();
}

// Serial polling prevents overlapping requests. Aborts on navigation/unmount and timeout.
export function useAPI(path, interval = 5000) {
  const [result, setResult] = useState({ path, data: null, error: '', loading: true });
  useEffect(() => {
    if (!path) { setResult({path, data:null, error:'', loading:false}); return; }
    let disposed = false, next, controller;
    setResult({ path, data:null, error:'', loading:true });
    async function load() {
      controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 10000);
      try {
        const data = await getJSON(path, controller.signal);
        if (!disposed) setResult({ path, data, error:'', loading:false });
      } catch (e) {
        if (!disposed) setResult({path, data:null, error:e.name === 'AbortError' ? 'API request timed out.' : e.message, loading:false});
      } finally {
        clearTimeout(timeout);
        if (!disposed) next = setTimeout(load, interval);
      }
    }
    load();
    return () => { disposed = true; clearTimeout(next); controller?.abort(); };
  }, [path, interval]);
  return result.path === path ? result : { path, data:null, error:'', loading:true };
}

export const postJSON = (path, body) => sendJSON('POST', path, body);

export async function sendJSON(method, path, body) {
  const response = await fetch(`/api${path}`, {
    method, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json', ...siteHeader() },
    body: JSON.stringify(body || {}),
  });
  const isJSON = (response.headers.get('content-type') || '').includes('application/json');
  const data = isJSON ? await response.json().catch(() => ({})) : {};
  if (!response.ok && !isJSON) {
    // Not an answer from the NADHIR API: the /api proxy is missing or another program has the port.
    throw new Error(`The NADHIR API did not answer (HTTP ${response.status}). Open http://127.0.0.1:8080/api/health: `
      + 'it must show {"app":"nadhir"}. If not, start dashboard/backend/api.py (latest code) or free port 8080, '
      + 'then restart "npm run dev" from dashboard/frontend.');
  }
  if (!response.ok) throw new Error(data.error || (data.errors || []).join(' ') || `Request failed (${response.status}).`);
  return data;
}
