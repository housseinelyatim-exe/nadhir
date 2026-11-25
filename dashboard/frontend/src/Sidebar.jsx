import React from 'react';
import { LANGS, getLang, t } from './i18n';
import { withSite } from './api';
import { Icon } from './ui';
export const pages = [
  ['overview', 'Overview', 'home'], ['instrument-detail', 'Instrument Detail', 'pulse'],
  ['alert-log', 'Alert Log', 'bell'], ['alert-detail', 'Alert Detail', 'paper'],
  ['settings', 'Settings', 'gear'], ['morning-review', 'Morning Review', 'calendar'],
  ['report', 'Monthly Report', 'paper'],
  ['customers', 'Customers', 'people'],                  // vendor staff only
];
export const visiblePages = vendor => pages.filter(([id]) => vendor || id !== 'customers');
export default function Sidebar({ page, user, sites = [], site, vendor, brand, onSwitch, onLanguage, onLogout }) {
  return <aside className="rail">
    {brand?.logo
      ? <a href="#overview" className="brand customer-logo" aria-label={brand.name}><img src={withSite('/branding/logo')} alt={brand.name}/></a>
      : <a href="#overview" className="brand" aria-label={t("NADHIR overview")}><img src="./assets/nadhir-logo.png" alt="NADHIR"/></a>}
    <nav aria-label={t("Main navigation")}>{visiblePages(vendor).map(([id, name, icon]) =>
      <a key={id} href={'#' + id} aria-current={page === id ? 'page' : undefined}><Icon name={icon}/><span>{t(name)}</span></a>
    )}</nav>
    {sites.length > 1 && <label className="site-picker"><span>{t("Substation")}</span>
      <select value={site} onChange={e => onSwitch(e.target.value)}>{sites.map(x =>
        <option key={x.site_id} value={x.site_id}>{vendor ? `${x.customer} · ${x.name}` : x.name}</option>)}</select></label>}
    <label className="site-picker lang-picker"><span>{t('Language')}</span>
      <select value={getLang()} onChange={e => onLanguage(e.target.value)}>{LANGS.map(([id, label]) =>
        <option key={id} value={id}>{label}</option>)}</select></label>
    {user && <div className="account"><span title={user}><Icon name="people"/><span>{user}</span></span>
      <button type="button" onClick={onLogout}><Icon name="power"/><span>{t("Log out")}</span></button></div>}
  </aside>;
}
