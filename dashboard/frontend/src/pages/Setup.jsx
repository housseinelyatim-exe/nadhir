import React, { useState } from 'react';
import { t } from '../i18n';
import { sendJSON } from '../api';
import Contacts from './Contacts';
import AlarmSounds from './AlarmSounds';
import { Boxes, SiteForm, ThresholdsForm, useConfig } from './SiteConfig';

const STEPS = [
  { title: 'Your substation', intro: 'Name the substation as your team knows it. The name appears in every alert message.' },
  { title: 'Alarm thresholds', intro: 'Set the levels for each gauge. You can change them at any time in Settings.' },
  { title: 'Who gets the alerts', intro: 'Add the people to alert, then link each one to Telegram so the messages reach their phone.' },
  { title: 'Box and alarm sound', intro: 'The box (Raspberry Pi) reads the gauges, listens for the alarm and sends everything here.' },
];

// First login of a customer administrator: everything needed before alerts can work.
export default function Setup({ siteName, user, onDone, onLogout }) {
  const [step, setStep] = useState(0);
  const [finishing, setFinishing] = useState(false);
  const [error, setError] = useState('');
  const { config, error: loadError, reload } = useConfig();
  const next = () => { reload(); setStep(s => s + 1); window.scrollTo(0, 0); };
  async function finish() {
    setFinishing(true); setError('');
    try { await sendJSON('POST', '/setup/complete'); onDone(); }
    catch (e) { setError(e.message); setFinishing(false); }
  }
  const s = STEPS[step];
  return <main className="setup-screen">
    <header className="setup-head">
      <div className="login-brand"><img src="./assets/nadhir-logo.png" alt=""/></div>
      <div><h1>{t('Set up {name}', { name: config?.site.name || siteName })}</h1><p className="caption">{t('Signed in as {user} · about 5 minutes', { user })}</p></div>
      <button type="button" className="btn secondary" onClick={onLogout}>{t("Log out")}</button>
    </header>
    <ol className="setup-steps" aria-label={t("Setup steps")}>{STEPS.map((x, i) =>
      <li key={x.title} aria-current={i === step ? 'step' : undefined} className={i < step ? 'done' : ''}>
        <span>{i < step ? '✓' : i + 1}</span>{t(x.title)}</li>)}</ol>
    <section className="panel setup-card">
      <h2>{t(s.title)}</h2>
      <p className="caption">{t(s.intro)}</p>
      {!config ? <p className="message">{loadError || t('Loading…')}</p> : <>
        {step === 0 && <SiteForm key="site" config={config} submitLabel={t('Save and continue')} onSaved={next}/>}
        {step === 1 && <ThresholdsForm key="thr" config={config} submitLabel={t('Save and continue')} onSaved={next}/>}
        {step === 2 && <>
          <Contacts framed={false}/>
          <p className="caption setup-hint">{t("Recommended: the on-call electrician as order 1, the maintenance manager as 2, the plant manager as 3, and the night guard without an order (guards get every INTERVENE NOW at once).")}</p>
          <div className="setup-nav"><button type="button" className="btn secondary" onClick={() => setStep(1)}>{t("Back")}</button>
            <button type="button" className="btn" onClick={next}>{t("Continue")}</button></div>
        </>}
        {step === 3 && <>
          <Boxes/>
          <h3 className="setup-sub">{t("Alarm sound")}</h3>
          <AlarmSounds/>
          <p className="caption setup-hint">{t("Your box may already be prepared by your supplier: it shows as Connected once it is powered on and online. You can finish now and connect it later from Settings.")}</p>
          {error && <p className="login-error" role="alert">{error}</p>}
          <div className="setup-nav"><button type="button" className="btn secondary" onClick={() => setStep(2)}>{t("Back")}</button>
            <button type="button" className="btn" onClick={finish} disabled={finishing}>{finishing ? t('Finishing…') : t('Finish setup')}</button></div>
        </>}
        {step > 0 && step < 2 && <div className="setup-nav"><button type="button" className="btn secondary" onClick={() => setStep(step - 1)}>{t("Back")}</button></div>}
      </>}
    </section>
  </main>;
}
