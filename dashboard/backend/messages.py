"""Texts the alert bot sends, in French and English (each contact has a language).

t(lang, key, **values) returns the text; missing keys fall back to English.
The French was written for NADHIR: have it checked before a customer goes live,
especially the guard's safety instruction.
"""

import re

TEXT = {
    "en": {
        "level.WATCH": "WATCH", "level.INTERVENE_NOW": "INTERVENE NOW", "level.SYSTEM_OFFLINE": "SYSTEM OFFLINE",
        "role.electrician": "electrician", "role.guard": "guard",
        "role.maintenance_manager": "maintenance manager", "role.plant_manager": "plant manager",
        "head": "{icon} NADHIR · {level} · {site}",
        "guard": "Alarm at the substation.\nDo NOT enter the room. Check from the outside.\n\nSmoke, smell or noise?\n"
                 "2 = YES: clear the area and call Civil Protection (198)\n1 = nothing visible from outside",
        "reminder": "⏰ URGENT, 2nd attempt: no acknowledgment after {m} min.",
        "escalated": "Escalated to you: the on-call electrician has not acknowledged.",
        "delayed": "⏳ Delayed by a network cut: this happened at {t} UTC, {m} min ago.",
        "watch_note": "No emergency: check the trend and time to limit, and plan a daytime visit.",
        "alert_line": "Alert {id} · {t} UTC",
        "live": "Live dials: {url}",
        "prompt": "Reply 1 to acknowledge, then decide:",
        "r.value": "• {name}: {value} {unit}", "r.rate": ", {sign}{rate} {unit}/min",
        "r.above": ", ABOVE the {limit} {unit} limit", "r.eta": ", limit {limit} {unit} in ~{m} min",
        "r.limit": " (limit {limit} {unit})", "r.unreadable": "• {name}: unreadable (check needed)",
        "r.lamp_on": "• {name}: ON", "r.siren": "• Siren: detected",
        "i.oil_temp": "Oil temperature", "i.winding_temp": "Winding temperature", "i.pressure": "Pressure",
        "i.alarm_red": "Red alarm lamp", "i.alarm_orange": "Orange alarm lamp", "i.run_green": "Green run lamp",
        "b.guard2": "2 · Smoke, smell or noise → clear the area, call 198", "b.guard1": "1 · Nothing visible from outside",
        "b.ack": "1 · Acknowledge", "b.COMING": "COMING · on site (lockout + PPE)",
        "b.WATCH": "WATCH · keep watching remotely", "b.FALSE ALARM": "FALSE ALARM · helps recalibrate",
        "news.guard2": "⚠️ Alert {id}: guard {name} reports SMOKE, SMELL OR NOISE. Area being cleared, Civil Protection (198) called.",
        "ans.guard2": "Recorded. Clear the area now and call Civil Protection: 198. Do NOT enter the room.",
        "news.guard1": "Alert {id}: guard {name} sees nothing from outside (reply 1).",
        "ans.guard1": "Recorded: nothing visible from outside. Stay out of the room.",
        "news.ack": "Alert {id}: {who} acknowledged and is deciding.",
        "ans.ack": "Acknowledged. Escalation stopped. Now choose COMING, WATCH or FALSE ALARM.",
        "news.decision": "Alert {id}: {who} decided {reply}.", "ans.decision": "Recorded: {reply}.",
        "replied": "✓ {label} ({t} UTC)", "decide": "Now decide:",
        "already": "Already recorded.", "unknown": "Unknown button.", "not_yours": "This alert is not linked to your contact.",
        "not_linked": "This chat is not linked to a NADHIR contact.\nAsk the administrator for your link: dashboard → Settings → "
                      "Escalation contacts → Link Telegram. Open it on this phone and press Start.",
        "who_am_i": "You are {name}, alert contact for: {where}. NADHIR alerts arrive in this chat.",
        "how_answer": "To answer alert {id}, use its buttons or type {answers}.",
        "nothing_waiting": "No alert is waiting for your answer.",
        "link_expired": "This link has expired or was already used. Ask the administrator for a new one on the dashboard's Settings page.",
        "linked": "✅ Linked: you are {name} ({role}) for {site}.\nAlerts will arrive in this chat, in English. "
                  "Answer them with the buttons under each message.",
        "back_online": "✅ NADHIR back online: readings received again (alert {id}).",
    },
    "fr": {
        "level.WATCH": "SURVEILLANCE", "level.INTERVENE_NOW": "INTERVENIR MAINTENANT", "level.SYSTEM_OFFLINE": "SYSTÈME HORS LIGNE",
        "role.electrician": "électricien", "role.guard": "gardien",
        "role.maintenance_manager": "responsable maintenance", "role.plant_manager": "directeur d'usine",
        "guard": "Alarme au poste de transformation.\nN'entrez PAS dans le local. Vérifiez depuis l'extérieur.\n\n"
                 "Fumée, odeur ou bruit ?\n2 = OUI : évacuez la zone et appelez la Protection civile (198)\n"
                 "1 = rien de visible depuis l'extérieur",
        "reminder": "⏰ URGENT, 2e tentative : aucun accusé de réception après {m} min.",
        "escalated": "Transmis à vous : l'électricien d'astreinte n'a pas répondu.",
        "delayed": "⏳ Retardé par une coupure réseau : survenu à {t} UTC, il y a {m} min.",
        "watch_note": "Pas d'urgence : vérifiez la tendance et le temps avant la limite, et prévoyez une visite de jour.",
        "alert_line": "Alerte {id} · {t} UTC",
        "live": "Cadrans en direct : {url}",
        "prompt": "Répondez 1 pour accuser réception, puis décidez :",
        "r.rate": ", {sign}{rate} {unit}/min",
        "r.above": ", AU-DESSUS de la limite de {limit} {unit}", "r.eta": ", limite {limit} {unit} dans ~{m} min",
        "r.limit": " (limite {limit} {unit})", "r.unreadable": "• {name} : illisible (à vérifier)",
        "r.value": "• {name} : {value} {unit}", "r.lamp_on": "• {name} : ALLUMÉ", "r.siren": "• Sirène : détectée",
        "i.oil_temp": "Température d'huile", "i.winding_temp": "Température d'enroulement", "i.pressure": "Pression",
        "i.alarm_red": "Voyant d'alarme rouge", "i.alarm_orange": "Voyant d'alarme orange", "i.run_green": "Voyant de marche vert",
        "b.guard2": "2 · Fumée, odeur ou bruit → évacuer, appeler le 198", "b.guard1": "1 · Rien de visible de l'extérieur",
        "b.ack": "1 · Accuser réception", "b.COMING": "J'ARRIVE · sur place (consignation + EPI)",
        "b.WATCH": "SURVEILLER · à distance", "b.FALSE ALARM": "FAUSSE ALERTE · aide au réglage",
        "news.guard2": "⚠️ Alerte {id} : le gardien {name} signale FUMÉE, ODEUR OU BRUIT. Zone évacuée, Protection civile (198) appelée.",
        "ans.guard2": "Enregistré. Évacuez la zone maintenant et appelez la Protection civile : 198. N'entrez PAS dans le local.",
        "news.guard1": "Alerte {id} : le gardien {name} ne voit rien depuis l'extérieur (réponse 1).",
        "ans.guard1": "Enregistré : rien de visible de l'extérieur. Restez hors du local.",
        "news.ack": "Alerte {id} : {who} a accusé réception et décide.",
        "ans.ack": "Reçu. L'escalade est arrêtée. Choisissez maintenant J'ARRIVE, SURVEILLER ou FAUSSE ALERTE.",
        "news.decision": "Alerte {id} : {who} a décidé {reply}.", "ans.decision": "Enregistré : {reply}.",
        "replied": "✓ {label} ({t} UTC)", "decide": "Décidez maintenant :",
        "already": "Déjà enregistré.", "unknown": "Bouton inconnu.", "not_yours": "Cette alerte n'est pas liée à votre contact.",
        "not_linked": "Ce chat n'est lié à aucun contact NADHIR.\nDemandez votre lien à l'administrateur : tableau de bord → "
                      "Paramètres → Contacts d'alerte → Lier Telegram. Ouvrez-le sur ce téléphone et appuyez sur Démarrer.",
        "who_am_i": "Vous êtes {name}, contact d'alerte pour : {where}. Les alertes NADHIR arrivent dans ce chat.",
        "how_answer": "Pour répondre à l'alerte {id}, utilisez ses boutons ou tapez {answers}.",
        "nothing_waiting": "Aucune alerte n'attend votre réponse.",
        "link_expired": "Ce lien a expiré ou a déjà servi. Demandez-en un nouveau à l'administrateur (page Paramètres du tableau de bord).",
        "linked": "✅ Lié : vous êtes {name} ({role}) pour {site}.\nLes alertes arriveront dans ce chat, en français. "
                  "Répondez avec les boutons sous chaque message.",
        "back_online": "✅ NADHIR de nouveau en ligne : relevés reçus à nouveau (alerte {id}).",
    },
}

# Words a contact may type instead of pressing a button, per language → stored reply
TYPED = {
    "fr": {"J'ARRIVE": "COMING", "ARRIVE": "COMING", "SURVEILLER": "WATCH", "FAUSSE ALERTE": "FALSE ALARM"},
}


def typed_reply(text):
    """A typed answer in French or English → stored reply (e.g. "j'arrive" → COMING)."""
    word = text.strip().upper()
    for lang in TEXT:
        for stored in ("COMING", "WATCH", "FALSE ALARM"):
            if word == TEXT[lang][f"b.{stored}"].split(" · ")[0].upper():
                return stored
    for table in TYPED.values():
        for alias, stored in table.items():
            if word == alias.upper():
                return stored
    return word                                   # "1", "2", "COMING" ...


def t(lang, key, **values):
    text = TEXT.get(lang, {}).get(key) or TEXT["en"].get(key, key)
    return text.format(**values) if values else text


def instrument(lang, instrument_id, label):
    """The site's own label, unless it is still the default English one: then the translation."""
    default = TEXT["en"].get(f"i.{instrument_id}")
    if label and label != default:
        return label
    return t(lang, f"i.{instrument_id}") if default else (label or instrument_id.replace("_", " "))


# Alert triggers come from the rules in English; translate the known phrases.
TRIGGER = {
    "fr": [(r"oil_temp", "température d'huile"), (r"winding_temp", "température d'enroulement"), (r"pressure", "pression"),
           (r"alarm_red lit", "voyant rouge allumé"), (r"alarm_orange lit", "voyant orange allumé"),
           (r"above watch threshold", "au-dessus du seuil de surveillance"), (r"above limit", "au-dessus de la limite"),
           (r"siren detected", "sirène détectée"), (r"rising", "en hausse de"),
           (r"no reading from the box for (.+?): the substation is not being watched",
            r"aucun relevé du boîtier depuis \1 : le poste n'est plus surveillé"), (r"TEST alert", "Alerte de TEST")],
}


def trigger(lang, text):
    for pattern, repl in TRIGGER.get(lang, []):
        text = re.sub(pattern, repl, text)
    return text
