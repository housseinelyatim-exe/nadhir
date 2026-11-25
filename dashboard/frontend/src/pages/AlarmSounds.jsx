import React, { useCallback, useEffect, useState } from 'react';
import { t } from '../i18n';
import { getJSON, sendJSON, uploadRaw, withSite } from '../api';
import { stamp } from '../ui';

// The alarm sounds the box listens for at this substation (several are allowed).

const RATE = 44100;

// Any audio or video file → 44.1 kHz mono 16-bit WAV, keeping the loudest 15 s (what the box's matcher needs).
async function toWav(file) {
  const ctx = new (window.AudioContext || window.webkitAudioContext)();
  let decoded;
  try { decoded = await ctx.decodeAudioData(await file.arrayBuffer()); }
  catch { throw new Error(t('This file has no sound the browser can read. Try a WAV, MP3, M4A or MP4 file.')); }
  finally { ctx.close(); }
  const offline = new OfflineAudioContext(1, Math.ceil(decoded.duration * RATE), RATE);
  const src = offline.createBufferSource(); src.buffer = decoded; src.connect(offline.destination); src.start();
  let pcm = (await offline.startRendering()).getChannelData(0);
  const keep = 15 * RATE;
  if (pcm.length > keep) {                                      // loudest 15 s, in 0.25 s steps
    let best = 0, bestStart = 0;
    for (let start = 0; start + keep <= pcm.length; start += RATE / 4) {
      let e = 0; for (let i = start; i < start + keep; i += 64) e += pcm[i] * pcm[i];
      if (e > best) { best = e; bestStart = start; }
    }
    pcm = pcm.slice(bestStart, bestStart + keep);
  }
  if (pcm.length < RATE) throw new Error(t('The sound must last at least 1 second.'));
  const buf = new ArrayBuffer(44 + pcm.length * 2), v = new DataView(buf);
  const text = (o, s) => [...s].forEach((c, i) => v.setUint8(o + i, c.charCodeAt(0)));
  text(0, 'RIFF'); v.setUint32(4, 36 + pcm.length * 2, true); text(8, 'WAVE'); text(12, 'fmt ');
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, RATE, true);
  v.setUint32(28, RATE * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); text(36, 'data'); v.setUint32(40, pcm.length * 2, true);
  for (let i = 0; i < pcm.length; i++) v.setInt16(44 + i * 2, Math.max(-1, Math.min(1, pcm[i])) * 0x7fff, true);
  return new Blob([buf], { type: 'audio/wav' });
}

export default function AlarmSounds() {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState('');
  const [name, setName] = useState('');
  const [confirm, setConfirm] = useState(null);
  const load = useCallback(() => getJSON('/alarm-sounds').then(d => { setData(d); setError(''); }).catch(e => setError(e.message)), []);
  useEffect(() => { load(); const t = setInterval(load, data?.record_request ? 5000 : 30000); return () => clearInterval(t); }, [load, data?.record_request]);
  const act = async (label, fn) => { setBusy(label); setError(''); try { await fn(); await load(); } catch (e) { setError(e.message); } finally { setBusy(''); } };
  if (!data) return <p className="message">{error || t('Loading…')}</p>; const edit = data.can_edit; const label = name.trim() || 'Alarm'; return <div className="alarm-sounds">
    <p className="caption">{t("The box listens for every sound in this list. Use the real alarm of this substation: the detector recognises that exact sound, not alarms in general. Best: record it with the box itself.")}</p>
    {error && <p className="login-error" role="alert">{error}</p>}
    <ul className="rows">{data.sounds.map(s => <li key={s.sound_id}>
      <span>{s.name}<small>{s.duration_s} s · {t(s.source === 'box' ? 'recorded by the box' : 'uploaded')} · {stamp(s.created_at, 'day')}</small></span>
      <span className="contact-actions"><audio controls preload="none" src={withSite(`/alarm-sounds/${s.sound_id}/audio`)}/>
        {edit && (confirm === s.sound_id
          ? <><button type="button" className="btn danger" onClick={() => act('del', () => sendJSON('DELETE', `/alarm-sounds/${s.sound_id}`)).then(() => setConfirm(null))}>{t("Delete?")}</button>
              <button type="button" className="btn secondary" onClick={() => setConfirm(null)}>{t("Keep")}</button></>
          : <button type="button" className="btn secondary" onClick={() => setConfirm(s.sound_id)}>{t("Delete")}</button>)}</span>
    </li>)}</ul>
    {!data.sounds.length && <p className="message">{t("No alarm sound yet: the box can't detect the siren until you add one.")}</p>}
    {data.record_request && <div className="link-box" role="status">
      <p><b>{t('Waiting for the box…')}</b> {t('Within a minute it records {s} s with its microphone.', { s: data.record_request.seconds })}
        <b> {t('Sound the alarm now and keep it going until the new sound appears here.')}</b></p>
      {edit && <button type="button" className="btn secondary" onClick={() => act('cancel', () => sendJSON('DELETE', '/alarm-sounds/record'))}>{t("Cancel")}</button>}
    </div>}
    {edit && !data.record_request && <div className="config-form">
      <fieldset><label className="wide">{t("Name of the sound")}<input value={name} onChange={e => setName(e.target.value)} maxLength={60}
        placeholder={t("e.g. Transformer alarm, Fire siren")}/></label></fieldset>
      <div className="contact-actions">
        <button type="button" className="btn" disabled={!!busy} onClick={() => act('rec', () => sendJSON('POST', '/alarm-sounds/record', { name: label }))}>
          {t("🎙 Record from the box")}</button>
        <label className={'btn secondary file-btn' + (busy ? ' disabled' : '')}>{busy === 'upload' ? t('Converting…') : t('Upload a file (audio or video)')}
          <input type="file" accept="audio/*,video/*" disabled={!!busy} onChange={e => {
            const f = e.target.files[0]; e.target.value = '';
            if (f) act('upload', async () => uploadRaw(`/alarm-sounds?name=${encodeURIComponent(name.trim() || f.name.replace(/\.[^.]+$/, ''))}`, await toWav(f)));
          }}/></label>
      </div></div>}
  </div>;
}
