// Alert triggers are written by the rules in English; translate the known phrases
// (same table as dashboard/backend/messages.py, used for Telegram).
import { getLang } from './i18n';

const TRIGGER = {
  fr: [[/oil_temp/g, "température d'huile"], [/winding_temp/g, "température d'enroulement"], [/pressure/g, 'pression'],
       [/alarm_red lit/g, 'voyant rouge allumé'], [/alarm_orange lit/g, 'voyant orange allumé'],
       [/above watch threshold/g, 'au-dessus du seuil de surveillance'], [/above limit/g, 'au-dessus de la limite'],
       [/siren detected/g, 'sirène détectée'], [/rising/g, 'en hausse de'],
       [/no reading from the box for (.+?): the substation is not being watched/g, "aucun relevé du boîtier depuis $1 : le poste n'est plus surveillé"],
       [/TEST alert/g, 'Alerte de TEST']],
};

export function translateTrigger(text = '') {
  let out = text;
  for (const [pattern, repl] of TRIGGER[getLang()] || []) out = out.replace(pattern, repl);
  return out;
}

// Box health problems come from the server in English (also sent to the vendor on Telegram).
const PROBLEMS = {
  fr: [[/^silent for (\d+) min$/, 'silencieux depuis $1 min'], [/^CPU at (.+) °C$/, 'CPU à $1 °C'],
       [/^under-voltage or throttling$/, 'sous-tension ou bridage'], [/^only (\d+) MB of disk left$/, 'plus que $1 Mo de disque'],
       [/^no image from the camera$/, "pas d'image de la caméra"], [/^microphone not working$/, 'microphone en panne'],
       [/^(\d+) readings waiting to be sent$/, "$1 relevés en attente d'envoi"]],
};

export function translateProblem(text = '') {
  for (const [pattern, repl] of PROBLEMS[getLang()] || []) if (pattern.test(text)) return text.replace(pattern, repl);
  return text;
}
