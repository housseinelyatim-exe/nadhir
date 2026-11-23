import React, { useEffect, useRef, useState } from 'react';
import Sidebar, { pages } from './Sidebar';
import { useAPI } from './api';
import { Badge, Icon, stamp } from './ui';
import Overview from './pages/Overview';
import Instrument from './pages/Instrument';
import { AlertDetail, AlertLog } from './pages/Alerts';
import { Settings, MorningReview } from './pages/Summaries';

export default function App() {
  const [hash, setHash] = useState(window.location.hash);
  const [route, query] = hash.replace(/^#\/?/, '').split('?');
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
    document.title = `${name} · NADHIR`;
    if (hash !== previousRoute.current && page !== previousRoute.current.slice(1).split('?')[0]) {
      heading.current?.focus();
      window.scrollTo(0, 0);
    }
    previousRoute.current = hash;
  }, [hash, page, name]);

  const system = state.data?.system_state;
  return <div className="shell">
    <Sidebar page={page}/>
    <main className={'workspace page-' + page}>
      <header className="mast">
        <div><h1 ref={heading} tabIndex="-1">{name}</h1>
          <div className="subtitle"><span>Transformer monitoring{state.data?.site_id && ' · ' + state.data.site_id}</span><span className="chip">{import.meta.env.VITE_DATA_SOURCE || 'Simulator'}</span></div>
        </div>
        <div className="header-action">
          {page === 'overview' && !state.error && <Badge large value={state.loading ? 'Connecting' : system}/>}
          {page === 'instrument-detail' && <>{state.data?.last_signal_at && <time><Icon name="calendar"/>{stamp(state.data.last_signal_at)}</time>}<a href="#overview">← Back to Overview</a></>}
          {page === 'alert-detail' && <a href="#alert-log">← Back to Alert Log</a>}
          {page === 'settings' && <span className="read-only">Read only</span>}
        </div>
      </header>
      {state.error && <p className="notice error" role="alert">API unavailable. Check that the API is running on port 8080. Reconnecting…</p>}
      {system === 'SYSTEM_OFFLINE' && ['overview','instrument-detail'].includes(page) && <p className="notice" role="status">Showing last recorded readings. Last signal {stamp(state.data.last_signal_at)}.</p>}
      {page === 'overview' && <Overview/>}
      {page === 'instrument-detail' && <Instrument offlineTimeout={state.data?.offline_timeout_s} requested={params.get('dial')}/>}
      {page === 'alert-log' && <AlertLog/>}
      {page === 'alert-detail' && <AlertDetail id={params.get('id')}/>}
      {page === 'settings' && <Settings/>}
      {page === 'morning-review' && <MorningReview/>}
    </main>
  </div>;
}
