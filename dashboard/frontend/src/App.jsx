import React, { useCallback, useEffect, useRef, useState } from 'react';
import { setLang, t } from './i18n';
import Sidebar, { visiblePages } from './Sidebar';
import { getJSON, postJSON, sendJSON, setSite, useAPI } from './api';
import Login from './Login';
import { Badge, Icon, stamp } from './ui';
import Overview from './pages/Overview';
import Instrument from './pages/Instrument';
import { AlertDetail, AlertLog } from './pages/Alerts';
import { Settings, MorningReview } from './pages/Summaries';
import Setup from './pages/Setup';
import Vendor from './pages/Vendor';
import Report from './pages/Report';

export default function App() {
  const [me, setMe] = useState(undefined);              // undefined = checking, null = logged out
  const [setupOpen, setSetupOpen] = useState(false);
  const loadMe = useCallback(() => getJSON('/me').then(d => { setSite(d.site); setLang(d.language); applyBrand(d.brand); setMe(d); setSetupOpen(false); })
    .catch(() => setMe(null)), []);
  useEffect(() => {
    loadMe();
    const out = () => setMe(null);
    window.addEventListener('nadhir:logged-out', out);
    return () => window.removeEventListener('nadhir:logged-out', out);
  }, [loadMe]);
  if (me === undefined) return <main className="login-screen"><p className="message" role="status">{t("Loading…")}</p></main>; if (!me) return <Login onLogin={loadMe}/>;
  const logout = () => postJSON('/logout').finally(() => setMe(null));
  if (!me.sites.length) return <main className="login-screen"><div className="login-card">
    <h1>{t("No substation yet")}</h1>
    <p className="caption">{t('Your account ({user}) is not linked to a substation. Contact your NADHIR supplier.', { user: me.user })}</p>
    <button type="button" onClick={logout}>{t("Log out")}</button></div></main>;
  const site = me.sites.find(x => x.site_id === me.site) || me.sites[0];
  // A customer's administrator sets the site up on first login; vendor staff and viewers get a banner instead.
  if (me.can_edit && (setupOpen || (!site.setup_done && !me.vendor)))
    return <Setup siteName={site.name} user={me.user} onDone={loadMe} onLogout={logout}/>;
  const switchSite = id => { setSite(id); loadMe(); };
  const changeLanguage = lang => { setLang(lang); sendJSON('PUT', '/me/language', { language: lang }).finally(loadMe); };
  return <Dashboard key={site.site_id + me.language + (me.brand?.color || '') + (me.brand?.logo ? 'l' : '')} me={me} site={site}
    onSwitch={switchSite} onLanguage={changeLanguage} onLogout={logout} onSetup={() => setSetupOpen(true)} onBrand={loadMe}/>;
}

// The customer's main colour replaces the NADHIR blue (buttons, active menu, links).
function applyBrand(brand) {
  const root = document.documentElement.style;
  if (brand?.color) root.setProperty('--accent', brand.color); else root.removeProperty('--accent');
}

function Dashboard({ me, site, onSwitch, onLanguage, onLogout, onSetup, onBrand }) {
  const [hash, setHash] = useState(window.location.hash);
  const [route, query] = hash.replace(/^#\/?/, '').split('?');
  const pages = visiblePages(me.vendor);
  const [page, name] = pages.find(([id]) => id === route) || pages[0];
  const params = new URLSearchParams(query);
  const state = useAPI('/state');
  const heading = useRef(null);
  const previousRoute = useRef(hash);

  useEffect(() => {
    const navigate = () => setHash(window.location.hash);
    window.addEventListener('hashchange', navigate);
    return () => window.removeEventListener('hashchange', navigate);
  }, []);
  useEffect(() => {
    document.title = `${t(name)} · NADHIR`;
    if (hash !== previousRoute.current && page !== previousRoute.current.slice(1).split('?')[0]) {
      heading.current?.focus();
      window.scrollTo(0, 0);
    }
    previousRoute.current = hash;
  }, [hash, page, name]);

  const system = state.data?.system_state;
  return <div className="shell">
    <Sidebar page={page} user={me.user} sites={me.sites} site={site.site_id} vendor={me.vendor} brand={me.brand}
      onSwitch={onSwitch} onLanguage={onLanguage} onLogout={onLogout}/>
    <main className={'workspace page-' + page}>
      <header className="mast">
        <div><h1 ref={heading} tabIndex="-1">{t(name)}</h1>
          <div className="subtitle"><span>{site.name}{me.vendor && site.customer ? ' · ' + site.customer : ''}</span><span className="chip">{t(import.meta.env.VITE_DATA_SOURCE || 'Simulator')}</span></div>
        </div>
        <div className="header-action">
          {page === 'overview' && !state.error && <Badge large value={state.loading ? 'Connecting' : system}/>}
          {page === 'instrument-detail' && <>{state.data?.last_signal_at && <time><Icon name="calendar"/>{stamp(state.data.last_signal_at)}</time>}<a href="#overview">{t("← Back to Overview")}</a></>}
          {page === 'alert-detail' && <a href="#alert-log">{t("← Back to Alert Log")}</a>}
          {page === 'settings' && !me.can_edit && <span className="read-only">{t("Read only")}</span>}
        </div>
      </header>
      {!site.setup_done && <p className="notice" role="status">{t('Setup of this substation is not finished, so alerts may not reach anyone.')}
        {me.can_edit ? <> <button type="button" className="btn secondary" onClick={onSetup}>{t('Open setup')}</button></> : ' ' + t('Ask your administrator to complete it.')}</p>}
      {state.error && <p className="notice error" role="alert">{t("API unavailable. Check that the API is running on port 8080. Reconnecting…")}</p>}
      {system === 'SYSTEM_OFFLINE' && ['overview','instrument-detail'].includes(page) && <p className="notice" role="status">{t('Showing last recorded readings. Last signal {at}.', { at: stamp(state.data.last_signal_at) })}</p>}
      {page === 'overview' && <Overview/>}
      {page === 'instrument-detail' && <Instrument offlineTimeout={state.data?.offline_timeout_s} requested={params.get('dial')}/>}
      {page === 'alert-log' && <AlertLog/>}
      {page === 'alert-detail' && <AlertDetail id={params.get('id')} canEdit={me.can_edit}/>}
      {page === 'settings' && <Settings canEdit={me.can_edit} brand={me.brand} onBrand={onBrand}/>}
      {page === 'morning-review' && <MorningReview/>}
      {page === 'customers' && <Vendor/>}
      {page === 'report' && <Report brand={me.brand}/>}
    </main>
  </div>;
}
