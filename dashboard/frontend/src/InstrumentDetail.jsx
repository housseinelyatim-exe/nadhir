import React from 'react';

function Icon({ name, ...props }) {
  const paths = {
    calendar: <><rect x="3" y="5" width="18" height="16" rx="1"/><path d="M7 2v6M17 2v6M3 10h18M7 14h1m3 0h1m3 0h1M7 17h1m3 0h1m3 0h1"/></>,
    arrow: <path d="m10 6-6 6 6 6M4 12h16"/>,
    bell: <><path d="M5 16h14l-2-3V9a5 5 0 0 0-10 0v4z" fill="currentColor"/><path d="M10 20h4M12 2v2"/></>,
    gear: <><path d="m9 3 1-2h4l1 2 2 1 2-1 2 3-1 2 1 2 2 1v4l-2 1-1 2 1 2-3 2-2-1-2 1-1 2h-4l-1-2-2-1-2 1-2-3 1-2-1-2-2-1v-4l2-1 1-2-1-2 3-2 2 1z" fill="currentColor" stroke="none"/><circle cx="12" cy="12" r="4" fill="#f6f3ed" stroke="none"/></>,
  };
  return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" {...props}>{paths[name]}</svg>;
}

function Placeholder({ width = '60%' }) {
  return <span className="placeholder" style={{ width }} aria-hidden="true" />;
}

/** Reference-faithful presentation shell. Blank areas intentionally match the photo.
 * Pass onBack/onViewAll callbacks when integrating with your application's router.
 * The date is fixed to the reference; replace timestamp with your own display value.
 */
export default function InstrumentDetail({
  timestamp = '10/11/2025 • 21:00',
  transformer = 'Transformer T-01',
  embedded = false,
  onBack,
  onViewAll,
}) {
  return (
    <div className={embedded ? "instrument-embedded" : "dashboard"}>
      {!embedded && <aside className="sidebar" aria-label="NADHIR brand">
        <div className="brand"><img src="./assets/nadhir-logo.png" alt="NADHIR" /></div>
        <div className="sidebar-rule" />
      </aside>}
      <main className="main">
        <div className="topbar"><div className="timestamp"><Icon name="calendar" />{timestamp}</div></div>
        <header className="page-header">
          <div><h1 tabIndex={-1}>Instrument detail</h1><p>Detailed monitoring for {transformer}</p></div>
          <a className="back-button" href="#overview" onClick={onBack ? e => { e.preventDefault(); onBack(); } : undefined}><Icon name="arrow" />Back to Overview</a>
        </header>
        <div className="header-rule" />
        <section className="summary-grid" aria-label="Instrument summary placeholders">
          {[0, 1, 2, 3].map(i => <div key={i} className="panel summary-card" />)}
        </section>
        <div className="monitor-grid">
          <section className="panel instrument-panel" aria-label="Instrument visualization placeholder" />
          <div className="readings-column">
            <section className="panel readings"><h2>Live Readings</h2><div className="reading-rows">
              {['58%', '62%', '58%', '75%'].map((width, i) => <div className="reading-row" key={i}><Placeholder width={width} /></div>)}
            </div></section>
            <section className="panel secondary-panel" aria-label="Additional instrument information placeholder" />
          </div>
        </div>
        <div className="bottom-grid">
          <section className="panel thresholds">
            <h2><Icon name="gear" />Thresholds Configuration</h2>
            <div className="threshold-columns">{[0, 1, 2].map(i => <div className="threshold-column" key={i}>
              <Placeholder width={i === 0 ? '72%' : '62%'} /><Placeholder width="77%" /><Placeholder width={i === 2 ? '72%' : '48%'} />
            </div>)}</div>
          </section>
          <section className="panel events" id="events">
            <div className="events-heading"><h2><Icon name="bell" />Recent Events</h2><a href="#events" onClick={onViewAll ? e => { e.preventDefault(); onViewAll(); } : undefined}>View All <span aria-hidden="true">→</span></a></div>
            <table aria-label="Recent events placeholders"><thead><tr><th>Date &amp; Time</th><th>Event</th><th>Status</th></tr></thead><tbody>
              {['80%', '54%', '63%'].map((width, i) => <tr key={i}><td><Placeholder width="80%" /></td><td><Placeholder width={width} /></td><td /></tr>)}
            </tbody></table>
          </section>
        </div>
      </main>
    </div>
  );
}
