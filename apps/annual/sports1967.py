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
# Dated results and performances. The key is the day of play, not the
# publication date of the archive. Keep announcements independent of scores.
REPORTS = {
    "02-22": ("libertadores", "Deportivo Italia 0–3 Cruzeiro"),
    "02-24": ("basket", "Wilt Chamberlain, de Filadelfia, encestó sus 18 tiros de campo ante Baltimore."),
    "02-26": ("libertadores", "Cerro Porteño 1–0 Guaraní"),
    "03-04": ("libertadores", "Universitario 1–0 Sport Boys"),
    "03-06": ("concacaf", "México 4–0 Nicaragua"),
    "03-10": ("concacaf", "México 0–1 Guatemala"),
    "03-12": ("concacaf", "México 4–0 Trinidad y Tobago"),
    "03-14": ("concacaf", "México 1–0 Haití"),
    "03-19": ("concacaf", "Honduras 0–1 México"),
    "04-02": ("cup", "Guadalajara 0–1 Cruz Azul"),
    "05-14": ("cup", "Atlas 1–1 Toluca"),
    "05-17": ("selection", "México 0–1 Cruzeiro en León"),
    "05-18": ("cup", "Final en el Azteca · Atlas 2–1 Veracruz"),
    "05-21": ("selection", "México 4–0 Benfica"),
    "05-28": ("selection", "Unión Soviética 2–0 México"),
    "05-30": ("stadium", "Inauguración del Estadio Universitario · Monterrey 1–1 Atlético de Madrid"),
    "06-11": ("tournament", "México 5–0 Sheffield Wednesday"),
    "06-15": ("tournament", "México 1–0 América"),
    "06-20": ("tournament", "México 2–0 Toluca"),
    "06-22": ("tournament", "México 1–2 Bologna"),
    "06-29": ("tournament", "México 3–0 Espanyol"),
    "08-03": ("league2", "Guadalajara 2–1 Necaxa"),
    "08-19": ("league2", "Nuevo León 2–0 Irapuato"),
    "09-07": ("league2", "UNAM 1–1 Atlas"),
    "09-21": ("league2", "Necaxa 2–0 Morelia"),
    "09-24": ("league2", "UNAM 2–1 Toluca"),
    "09-30": ("league2", "Nuevo León 0–2 Guadalajara"),
    "10-11": ("league2", "Atlante 3–0 América"),
    "11-02": ("league2", "Necaxa 1–1 Toluca"),
    "11-30": ("league2", "Necaxa 3–1 León"),
    "12-09": ("packers", "Los Ángeles 27–24 Green Bay"),
    "12-23": ("league2", "Nuevo León 1–1 Veracruz"),
    "12-24": ("league2", "Atlas 0–1 UNAM"),
}
SOURCES = {
    "libertadores": ("Copa Libertadores", "https://rsssf.org/sacups/copa67.html"),
    "basket": ("Baloncesto · NBA", "https://www.nba.com/news/history-this-date-in-nba-feb"),
    "concacaf": ("Concacaf · Tegucigalpa", "https://www.rsssf.org/tablesm/mex-intres6069.html"),
    "selection": ("Futbol · Amistoso", "https://rsssf.org/tablesm/mex-intres.html"),
    "stadium": ("Monterrey · Archivo UANL", "https://www.uanl.mx/noticias/estadio-universitario-50-anos-de-grandes-historias-2/"),
    "tournament": ("Torneo Ciudad de México", "https://rsssf.org/tablesm/mex-intres.html"),
    "packers": ("NFL · Archivo de Green Bay", "https://www.packers.com/news/letters-to-lee-remmel-2459862"),
    "notice-west": ("AP · The Taylor Daily Press · 21/12, p. 7", "https://texashistory.unt.edu/ark:/67531/metapth1782256/m1/7/"),
    "notice-nfl": ("Green Bay Press-Gazette · 26/12, transcripción", "https://www.packershistory.net/_files/ugd/9213bc_095cd4ed66e84a678de3e5bf0fcfc44e.pdf#page=13"),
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
        if key in REPORTS:
            items.append((key, *REPORTS[key]))
        if key in MONTERREY:
            competition = "league" if key < "03-01" else "cup" if key < "07-01" else "league2"
            items.append((key, competition, MONTERREY[key]))
        if key in GRANDS_PRIX:
            items.append((key, "race", GRANDS_PRIX[key]))
        if key == "12-23":
            items.append((key, "packers", "Final del Oeste · Green Bay 28–7 Los Ángeles"))
        if key == "01-15":
            items.append((key, "football", "Green Bay 35–10 Kansas City"))
    if date(1967, 1, 3) <= day < date(1967, 1, 15):
        items.append(("01-15", "notice", "Green Bay y Kansas City en Los Ángeles"))
    if date(1967, 12, 21) <= day < date(1967, 12, 23):
        items.append(("12-23", "notice-west", "Final del Oeste de la NFL · Green Bay y Los Ángeles en Milwaukee"))
    if date(1967, 12, 26) <= day < date(1967, 12, 31):
        items.append(("12-31", "notice-nfl", "Final de la NFL · Green Bay y Dallas en Lambeau Field"))
    return items
