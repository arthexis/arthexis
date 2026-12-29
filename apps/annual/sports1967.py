"""A dated, seven-day sports digest. Advance notices need separate contemporary evidence."""

from datetime import date, timedelta

MONTERREY = {
    "01-01": "Monterrey 2–2 Oro",
    "01-15": "Nuevo León 0–3 Monterrey",
    "01-22": "Monterrey 1–1 Necaxa",
    "01-29": "Ciudad Madero 1–2 Monterrey",
    "02-05": "Monterrey 2–1 Atlas",
    "02-12": "Morelia 1–0 Monterrey",
    "02-16": "Monterrey 1–1 UNAM",
    "03-25": "Monterrey 2–2 Necaxa",
    "04-01": "León 1–2 Monterrey",
    "04-09": "Atlas 2–1 Monterrey",
    "04-16": "Necaxa 1–1 Monterrey",
    "04-22": "Monterrey 1–0 León",
    "04-29": "Monterrey 1–0 Atlas",
    "05-02": "Monterrey 1–4 Atlas",
    "07-08": "Monterrey 1–2 UNAM",
    "07-16": "Pachuca 2–1 Monterrey",
    "07-22": "Monterrey 3–2 Veracruz",
    "07-27": "Necaxa 3–1 Monterrey",
    "08-06": "Toluca 4–1 Monterrey",
    "08-12": "Monterrey 1–1 Guadalajara",
    "08-20": "Cruz Azul 1–1 Monterrey",
    "08-27": "Monterrey 1–2 León",
    "08-31": "América 0–1 Monterrey",
    "09-09": "Monterrey 2–0 Oro",
    "09-14": "Atlante 1–1 Monterrey",
    "10-01": "Morelia 1–0 Monterrey",
    "10-07": "Monterrey 0–1 Atlas",
    "10-15": "Irapuato 2–1 Monterrey",
    "10-19": "UNAM 1–1 Monterrey",
    "10-28": "Monterrey 3–2 Pachuca",
    "11-05": "Veracruz 1–0 Monterrey",
    "11-12": "Monterrey 0–0 Necaxa",
    "11-19": "Monterrey 3–2 Toluca",
    "11-23": "Guadalajara 1–1 Monterrey",
    "12-03": "Monterrey 1–1 Cruz Azul",
    "12-10": "León 1–0 Monterrey",
    "12-17": "Monterrey 1–0 América",
    "12-21": "Oro 3–2 Monterrey",
    "12-31": "Monterrey 1–2 Atlante",
}
GRANDS_PRIX = {
    "01-02": "Sudáfrica · Pedro Rodríguez",
    "05-07": "Mónaco · Denny Hulme",
    "06-04": "Países Bajos · Jim Clark",
    "06-18": "Bélgica · Dan Gurney",
    "07-02": "Francia · Jack Brabham",
    "07-15": "Gran Bretaña · Jim Clark",
    "08-06": "Alemania · Denny Hulme",
    "08-27": "Canadá · Jack Brabham",
    "09-10": "Italia · John Surtees",
    "10-01": "Estados Unidos · Jim Clark",
    "10-22": "México · Jim Clark",
}
SOURCES = {
    "league": ("Liga", "https://rsssf.org/tablesm/mex67.html"),
    "cup": ("Copa México", "https://rsssf.org/tablesm/mex68.html"),
    "league2": ("Liga", "https://rsssf.org/tablesm/mex68.html"),
    "race": ("Fórmula 1 · vencedor", "https://www.formula1.com/en/results/1967/races"),
    "football": ("Futbol americano", "https://static.www.nfl.com/image/upload/league/apps/league-site/media-guides/2025/KC.pdf#page=698"),
    "notice": ("Anuncio del 3 de enero · AP", "https://our.oakland.edu/server/api/core/bitstreams/29425d8e-7eb4-49de-b27f-71493fd58208/content#page=28"),
}


def sports(day):
    items = []
    for age in range(7):
        played = day - timedelta(days=age)
        if played.year != 1967:
            break
        key = played.strftime("%m-%d")
        if key in MONTERREY:
            competition = "league" if key < "03-01" else "cup" if key < "07-01" else "league2"
            items.append((key, competition, MONTERREY[key]))
        if key in GRANDS_PRIX:
            items.append((key, "race", GRANDS_PRIX[key]))
        if key == "01-15":
            items.append((key, "football", "Green Bay 35–10 Kansas City"))
    if date(1967, 1, 3) <= day < date(1967, 1, 15):
        items.append(("01-15", "notice", "Green Bay y Kansas City en Los Ángeles"))
    return items
