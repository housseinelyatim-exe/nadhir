import React from 'react';
import { Icon } from './ui';
export const pages = [
  ['overview', 'Overview', 'home'], ['instrument-detail', 'Instrument Detail', 'pulse'],
  ['alert-log', 'Alert Log', 'bell'], ['alert-detail', 'Alert Detail', 'paper'],
  ['settings', 'Settings', 'gear'], ['morning-review', 'Morning Review', 'calendar'],
];
export default function Sidebar({ page, user, onLogout }) {
  return <aside className="rail">
    <a href="#overview" className="brand" aria-label="NADHIR overview"><img src="./assets/nadhir-logo.png" alt="NADHIR"/></a>
    <nav aria-label="Main navigation">{pages.map(([id, name, icon]) =>
      <a key={id} href={'#' + id} aria-current={page === id ? 'page' : undefined}><Icon name={icon}/><span>{name}</span></a>
    )}</nav>
    {user && <div className="account"><span title={user}><Icon name="people"/><span>{user}</span></span>
      <button type="button" onClick={onLogout}><Icon name="power"/><span>Log out</span></button></div>}
  </aside>;
}
