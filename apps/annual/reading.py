"""Public reading aids. Never change source text, credits or editorial timestamps."""

import re
from urllib.parse import urlsplit

from django.urls import reverse

from .atlas import RESOURCES
from .reading_catalog import MENTIONS, PLACES, TARGETS

_CONVENTION = "https://search.itu.int/history/HistoryDigitalCollectionDocLibrary/4.10.43.es.300.pdf"
_FLIGHT = "nota-862-1967-01-01-0"
_MONTREUX = "nota-chronicle-1967-01-01-montreux-vigencia"
_SIGNING = "nota-862-1967-02-14-0"
_APPROVAL = "nota-862-1967-02-12-0"

# Explicit textual connections. Resolve only within the reader's public edition.
_PRECEDENTS = {
    "nota-chronicle-1967-01-28-junta-apolo": ("incendio ocurrido ayer", "nota-862-1967-01-27-0"),
    "nota-chronicle-1967-01-29-chaffee-houston": ("incendio de la nave Apolo", "nota-862-1967-01-27-0"),
    "nota-chronicle-1967-01-30-servicios-houston": ("incendio de la nave Apolo", "nota-862-1967-01-27-0"),
    "nota-chronicle-1967-02-20-acta-comision": ("abierto a firma", _SIGNING),
    "nota-chronicle-1967-06-12-loving": ("Mildred Jeter y Richard Loving", "nota-862-1967-04-10-0"),
    "nota-chronicle-1967-07-13": ("se abrieron las puertas", "nota-chronicle-1967-05-30"),
    _SIGNING: ("texto aprobado el domingo", _APPROVAL),
    "nota-chronicle-1967-02-07-surveyor-jaffe": ("Surveyor I", "nota-chronicle-1967-01-06-surveyormovimiento"),
    "nota-chronicle-1967-03-14-orbiter-surveyor-foto": ("Surveyor I", "nota-chronicle-1967-02-07-surveyor-jaffe"),
    "nota-862-1967-04-19-1": ("Surveyor 3", "nota-review34-1967-04-17"),
    "nota-chronicle-1967-07-17": ("Surveyor IV", "nota-chronicle-1967-07-14"),
    "nota-chronicle-1967-09-21": ("Beulah", "nota-862-1967-09-05-1"),
    "nota-862-1967-11-10-0": ("Surveyor 6", "nota-chronicle-1967-11-07-sale-surveyor-6"),
}


# Only references to the treaty itself, never the neighbourhood or the cinema.
for _day, _slug, _phrase in (
    ("02-21", "ginebra-febrero", "Tlatelolco"),
    ("04-26", "firma-paraguay", "acuerdo de Tlatelolco"),
    ("05-09", "firma-brasil", "acuerdo de Tlatelolco"),
    ("09-27", "firma-argentina", "Tratado de Tlatelolco"),
    ("11-17", "garantias-regionales", "acuerdo de Tlatelolco"),
    ("11-27", "esperanza-latinoamericana", "texto de Tlatelolco"),
    ("12-05", "onu-tlatelolco", "Tratado de Tlatelolco"),
    ("12-20", "pacto-britanico", "Tratado de Tlatelolco"),
):
    _PRECEDENTS[f"nota-chronicle-1967-{_day}-{_slug}"] = (_phrase, _SIGNING)


def _external(url):
    parts = urlsplit(url)
    return parts.scheme == "https" and parts.hostname and parts.username is None


def reading_links(days, anchors, contexts):
    """Return only selected references for visible historical articles, keyed by stable fragment."""
    public = {
        fragment: (day, item)
        for day, articles in days.items()
        for fragment, item in zip(anchors.get(day, ()), articles, strict=True)
        if fragment and not item.get("kind") and isinstance(item["body"], str)
    }
    cards = {entry.slug: entry for entry in RESOURCES}
    output = {}
    for fragment, (day, item) in public.items():
        links = dict(contexts.get(day, {}).get(item["title"], {}))
        extra = []
        if fragment in _PRECEDENTS:
            phrase, previous = _PRECEDENTS[fragment]
            if previous in public and public[previous][0] < day:
                links[phrase] = reverse("annual-day", args=public[previous][0].split("-")) + "#" + previous
        if fragment == _FLIGHT:
            extra.append((
                "Bridgeport Telegram · portada del 2 de enero, cobertura posterior (acceso limitado)",
                "https://newspaperarchive.com/bridgeport-telegram-jan-02-1967-p-1/",
            ))
            if _MONTREUX in public and public[_MONTREUX][0] == day:
                extra.append((
                    "Tema afín · el convenio de Montreux y la seguridad en las comunicaciones",
                    reverse("annual-day", args=day.split("-")) + "#" + _MONTREUX,
                ))
        if fragment == _MONTREUX:
            links["convenio"] = _CONVENTION + "#page=57"
            extra.append(("Convenio de Montreux · art. 39, prioridad de los mensajes de socorro",
                          _CONVENTION + "#page=51"))
        if fragment == "nota-review34-1967-01-01":
            for url in item["refs"]:
                if urlsplit(url).hostname == "www.vatican.va" and "indulgentiarum-doctrina" in url and _external(url):
                    links["constitución sobre las indulgencias"] = url
        for name in MENTIONS.get(fragment, ()):
            target = TARGETS[name]
            if target.startswith("#"):
                card = cards[target[1:]]
                if card.known and card.known <= "1967-" + day and card.status == "Existente":
                    links[name] = reverse("annual-day-atlas", args=day.split("-")) + target
            elif target == "dof":
                for url in item["refs"]:
                    if _external(url) and urlsplit(url).hostname == "dof.gob.mx":
                        links[name] = url
                        break
            elif _external(target):
                links[name] = target

        # The approved words must still be present. Prefer the first, most specific
        # match and never use a surname to discover new articles automatically.
        matches = []
        for phrase, url in links.items():
            match = re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", item["body"])
            if match:
                matches.append((match.start(), -len(phrase), phrase, url))
        selected = []
        seen = set()
        cursor = 0
        for start, _, phrase, url in sorted(matches):
            if start >= cursor and url not in seen and len(selected) < 3:
                selected.append((start, phrase, url))
                seen.add(url)
                cursor = start + len(phrase)
        place = PLACES.get(item["place"])
        row = {}
        if selected:
            row["text"] = selected
        if place and len(selected) < 2 and place not in seen and _external(place):
            row["place"] = place
        if extra:
            row["sources"] = extra
        if row:
            output[fragment] = row
    return output
