import React, { useCallback, useEffect, useState } from 'react';
import { getJSON, sendJSON } from '../api';
import { Panel, title } from '../ui';

const Bare = ({ children }) => <div className="contacts-panel">{children}</div>;   // inside the setup screen
const EMPTY = { name: '', role: 'electrician', phone: '', escalation_order: '' };

// Escalation contacts: add, edit, delete, and link each one to Telegram with a one-time link.
export default function Contacts({ framed = true }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [editing, setEditing] = useState(null);       // null | 'new' | contact_id
  const [link, setLink] = useState(null);             // { contact_id, url, minutes }
  const [confirmDelete, setConfirmDelete] = useState(null);

  const load = useCallback(() => getJSON('/contacts').then(d => { setData(d); setError(''); })
    .catch(e => setError(e.message)), []);
  useEffect(() => {                                   // refresh: shows "Linked" once the contact presses Start
    load();
    const timer = setInterval(load, link ? 4000 : 20000);
    return () => clearInterval(timer);
  }, [load, link]);
  useEffect(() => {
    if (link && data?.contacts.find(c => c.contact_id === link.contact_id)?.telegram_linked) setLink(null);
  }, [data, link]);

  async function act(fn) {
    setError('');
    try { await fn(); await load(); return true; } catch (e) { setError(e.message); return false; }
  }
  const remove = id => act(() => sendJSON('DELETE', `/contacts/${id}`)).then(() => setConfirmDelete(null));
  const unlink = id => act(() => sendJSON('DELETE', `/contacts/${id}/telegram`));
  const makeLink = id => act(async () => {
    const r = await sendJSON('POST', `/contacts/${id}/telegram-link`);
    setLink({ contact_id: id, ...r });
  });

  if (!data) return <Panel heading="Escalation contacts">
    <p className={error ? 'message error' : 'message'} role="status">{error || 'Loading…'}</p></Panel>;
  const telegram = data.telegram;
  const contacts = data.contacts;
  const edit = data.can_edit;
  const Wrap = framed ? Panel : Bare;
  return <Wrap heading="Escalation contacts" className="contacts-panel">
    <p className="caption">Order 1 is alerted first. If nobody in the chain answers, the next one is alerted after the escalation delay. Guards are alerted at once for Intervene now, even without an order. Other contacts without an order get no alerts.</p>
    {!telegram.enabled && <p className="notice">Telegram is not set up on the server yet, so alerts can't be sent. On the server run <code>api.py telegram-setup</code>, then restart the API.</p>}
    {error && <p className="login-error" role="alert">{error}</p>}

    <ol className="contacts editable">{contacts.map(c => <li key={c.contact_id}>
      {editing === c.contact_id
        ? <ContactForm initial={c} roles={data.roles} onCancel={() => setEditing(null)}
            onSave={body => act(() => sendJSON('PUT', `/contacts/${c.contact_id}`, body)).then(ok => ok && setEditing(null))}/>
        : <>
          <span>{c.escalation_order ?? '—'}</span>
          <div className="contact-info">{c.name}<small>{title(c.role)} · {c.phone}</small>
            <small className={c.telegram_linked ? 'linked' : 'unlinked'}>{c.telegram_linked ? '✓ Telegram linked' : 'Telegram not linked: no alerts'}</small>
            {link?.contact_id === c.contact_id && <LinkBox link={link} name={c.name} onClose={() => setLink(null)}/>}
          </div>
          {edit && <div className="contact-actions">
            <button type="button" className="btn secondary" onClick={() => { setEditing(c.contact_id); setLink(null); }}>Edit</button>
            {telegram.enabled && <button type="button" className="btn secondary" onClick={() => makeLink(c.contact_id)}>{c.telegram_linked ? 'Relink' : 'Link Telegram'}</button>}
            {c.telegram_linked && <button type="button" className="btn secondary" onClick={() => unlink(c.contact_id)}>Unlink</button>}
            {confirmDelete === c.contact_id
              ? <><button type="button" className="btn danger" onClick={() => remove(c.contact_id)}>Delete {c.name}?</button>
                  <button type="button" className="btn secondary" onClick={() => setConfirmDelete(null)}>Keep</button></>
              : <button type="button" className="btn secondary" onClick={() => setConfirmDelete(c.contact_id)}>Delete</button>}
          </div>}
        </>}
    </li>)}</ol>
    {!contacts.length && <p className="message">No contacts yet. Add the people who must be alerted: at least the on-call electrician (order 1) and the guard.</p>}

    {edit && (editing === 'new'
      ? <ContactForm initial={EMPTY} roles={data.roles} onCancel={() => setEditing(null)}
          onSave={body => act(() => sendJSON('POST', '/contacts', body)).then(ok => ok && setEditing(null))}/>
      : <button type="button" className="btn" onClick={() => setEditing('new')}>+ Add contact</button>)}
  </Wrap>;
}

function LinkBox({ link, name, onClose }) {
  const [copied, setCopied] = useState(false);
  const copy = () => navigator.clipboard?.writeText(link.url).then(() => setCopied(true));
  return <div className="link-box" role="status">
    <p>Send this link to <b>{name}</b>. They open it on their phone and press <b>Start</b>. It works once, for {link.minutes} minutes.</p>
    <a href={link.url} target="_blank" rel="noreferrer">{link.url}</a>
    <div className="contact-actions">
      <button type="button" className="btn" onClick={copy}>{copied ? 'Copied' : 'Copy link'}</button>
      <button type="button" className="btn secondary" onClick={onClose}>Close</button>
    </div>
    <small>Waiting for {name} to press Start… this page updates by itself.</small>
  </div>;
}

function ContactForm({ initial, roles, onSave, onCancel }) {
  const [form, setForm] = useState({ ...initial, escalation_order: initial.escalation_order ?? '' });
  const [busy, setBusy] = useState(false);
  const set = key => e => setForm(f => ({ ...f, [key]: e.target.value }));
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    await onSave({ name: form.name.trim(), role: form.role, phone: form.phone.replace(/\s/g, ''),
                   escalation_order: form.escalation_order === '' ? null : Number(form.escalation_order) });
    setBusy(false);
  }
  return <form className="contact-form" onSubmit={submit}>
    <label>Name<input value={form.name} onChange={set('name')} maxLength={80} required autoFocus/></label>
    <label>Role<select value={form.role} onChange={set('role')}>{roles.map(r => <option key={r} value={r}>{title(r)}</option>)}</select></label>
    <label>Phone<input value={form.phone} onChange={set('phone')} placeholder="+21698123456" inputMode="tel"
      pattern="\s*\+[1-9][\d\s]{6,18}" title="International format, e.g. +21698123456" required/></label>
    <label>Order<input type="number" min="1" max="99" value={form.escalation_order} onChange={set('escalation_order')} placeholder="none"/></label>
    <div className="contact-actions">
      <button type="submit" className="btn" disabled={busy}>{busy ? 'Saving…' : 'Save'}</button>
      <button type="button" className="btn secondary" onClick={onCancel}>Cancel</button>
    </div>
  </form>;
}
