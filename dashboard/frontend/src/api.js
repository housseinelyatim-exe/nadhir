import { useEffect, useState } from 'react';

export async function getJSON(path, signal) {
  const response = await fetch(`/api${path}`, { signal, credentials: 'same-origin', headers: { Accept: 'application/json' } });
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

export async function postJSON(path, body) {
  const response = await fetch(`/api${path}`, {
    method: 'POST', credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify(body || {}),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status}).`);
  return data;
}
