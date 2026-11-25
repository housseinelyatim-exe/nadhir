// Dashboard languages: English (source) and French.
// t('English text', { values }) → the text in the current language; missing translations fall back to English.
import fr from './i18n/fr.json';

const DICTS = { fr };
export const LANGS = [['en', 'English'], ['fr', 'Français']];
const LOCALES = { en: 'en-GB', fr: 'fr-FR' };

let lang = localStorage.getItem('nadhir.lang') || 'en';

export function getLang() { return lang; }
export const locale = () => LOCALES[lang] || 'en-GB';

export function setLang(next) {
  lang = DICTS[next] || next === 'en' ? next : 'en';
  localStorage.setItem('nadhir.lang', lang);
  document.documentElement.lang = lang;
}
setLang(lang);

export function t(text, values) {
  let out = (DICTS[lang] && DICTS[lang][text]) || text;
  if (values) for (const [k, v] of Object.entries(values)) out = out.replaceAll(`{${k}}`, v);
  return out;
}
