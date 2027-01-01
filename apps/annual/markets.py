"""Nominal local references. The selector never estimates a daily price."""

from datetime import date

BANXICO = "https://www.banxico.org.mx/mercados/d/%7BC260B142-835E-2F6B-D7BD-3C9E182BB8B9%7D.pdf#page=2"
DOF = "https://sidof.segob.gob.mx/notas/getNewsletter/30-12-1965/Matutina/200016#page=155"
TIN = "https://www.inegi.org.mx/contenidos/productos/prod_serv/contenidos/espanol/bvinegi/productos/integracion/pais/historicas10/Tema6_Salarios.pdf#page=95"
SILVER = "https://www.inegi.org.mx/contenidos/productos/prod_serv/contenidos/espanol/bvinegi/productos/integracion/pais/historicas10/Tema6_Salarios.pdf#page=97"
PEMEX = "https://www.pemex.com/ri/Publicaciones/Anuario%20Estadistico%20Archivos/1988_ae_00_vc_e.pdf#page=127"
ERS = "https://ageconsearch.umn.edu/record/278344/files/ers-report-479.pdf#page=37"
DOL = "https://www.dol.gov/agencies/whd/minimum-wage/history/chart"
BRIDGE = "https://www.goldengate.org/bridge/history-research/statistics-data/traffic-toll-data/"
USPS = "https://about.usps.com/who/profile/history/domestic-letter-rates-since-1863.htm"


def rate(group, label, place, amount, unit, source, url, period="1966–67",
         start="1966-01-01", end="1967-12-31", currency="pesos mexicanos"):
    # Bounds are inclusive and may be clipped to the publication year.
    return dict(group=group, label=label, place=place, amount=amount, currency=currency,
                unit=unit, source=source, url=url, period=period, start=start, end=end)


def snapshot(group, label, place, amount, unit, year, source, url):
    annual = group == "food"
    cutoff = f"{year}-12-31"
    return rate(group, label, place, amount, unit, source, url,
                f"Referencia anual {year}" if annual else f"Cierre 31 dic. {year}",
                start=cutoff, end="1967-12-30" if year == 1966 else cutoff) | {"observed": cutoff}


QUOTES = [
    rate("exchange", "Paridad fija", "México", "12.50", "USD", "Banxico · p. 2", BANXICO,
         "desde 1954", start="1967-01-01"),
    rate("minimum", "Mínimo general", "Área metropolitana de Monterrey", "24.25", "día",
         "DOF · zona 25 · p. 155", DOF),
    rate("minimum", "Mínimo federal · cobertura FLSA de 1938", "EE. UU.", "1.25", "hora",
         "DOL · ley de 1938", DOL, "desde 3 sep. 1963", "1963-09-03", "1967-01-31", "USD"),
    rate("minimum", "Mínimo federal · cobertura FLSA de 1938", "EE. UU.", "1.40", "hora",
         "DOL · ley de 1938", DOL, "desde 1 feb. 1967", "1967-02-01", currency="USD"),
    *[rate("trade", "Mínimo · oficial hojalatero de autos y camiones", city, price,
           "jornada", "INEGI · p. 95", TIN)
      for city, price in (("Monterrey", "31.50"), ("D. F.", "32.50"))],
    *[rate("trade", "Mínimo · oficial joyero-platero", city, price,
           "jornada", "INEGI · p. 97", SILVER)
      for city, price in (("Guadalajara", "29.25"), ("Monterrey", "31.50"), ("D. F.", "32.50"))],
    *[snapshot("fuel", label, "D. F.", price, "litro", year, "Pemex · p. 127", PEMEX)
      for year in (1966, 1967) for label, price in (("Mexolina", "0.55"), ("Diésel", "0.32"))],
    *[snapshot("food", label, "México", price, unit, year, "ERS · cuadro 4", ERS)
      for year, bread in ((1966, "2.63"), (1967, "2.50"))
      for label, price, unit in (("Tortilla de maíz", "1.15", "kg"), ("Bolillo", bread, "kg equivalente"))],
    rate("service", "Peaje Golden Gate · dos ejes", "California, EE. UU.", "0.25", "cruce",
         "Golden Gate Bridge District", BRIDGE, "desde 1 oct. 1955", "1955-10-01", currency="USD"),
    rate("service", "Carta nacional", "EE. UU.", "0.05", "onza",
         "USPS", USPS, "desde 7 ene. 1963", "1963-01-07", currency="USD"),
]


def selection(day):
    stamp = day.isoformat()
    offset = (day - date(1967, 1, 1)).days
    groups = {}
    for index, item in enumerate(QUOTES):
        if item["start"] <= stamp <= item["end"]:
            groups.setdefault(item["group"], []).append(index)
    # Space references of each family evenly around one circular list.
    # Consecutive days consume four slots. No frequency weighting by price.
    ring = [i for _, i in sorted(((j + .5) / len(ids), i)
                                 for ids in groups.values() for j, i in enumerate(ids))]
    if len(ring) <= 4:
        return ring
    at = offset * 4 % len(ring)
    order = ring[at:] + ring[:at]
    # A closing observation eligible just once would otherwise miss its turn.
    return sorted(order, key=lambda i: QUOTES[i]["start"] != stamp or QUOTES[i]["end"] != stamp)[:4]
