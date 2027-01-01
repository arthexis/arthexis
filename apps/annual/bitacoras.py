"""Curated, dated biographical timelines separated from the 1967 edition."""
from calendar import monthrange
from datetime import date

from django.db import transaction
from django.db.models import Prefetch
from django.urls import reverse

from .feed import anchor, public_revisions
from .models import Bitacora, BitacoraArticle, BitacoraEditReceipt, BitacoraEntry, Revision, Source
from .tlatelolco import SPEECH_12, TREATY

COLNAL = "https://colnal.mx/integrantes/alfonso-garcia-robles/"
NOBEL = "https://www.nobelpeaceprize.org/laureates/1982"
UNAM = "https://www.gaceta.unam.mx/110-anos-del-nacimiento-de-alfonso-garcia-robles/"
UN_CHARTER = ("https://digitallibrary.un.org/nanna/record/98495/files/"
              "A_C.1_40_PV.3-EN.pdf?registerDownload=1&version=1&withMetadata=0&withWatermark=0#page=8")
BIO = "https://www.vatican.va/content/paul-vi/es/biografia/documents/hf_p-vi_spe_20190722_biografia.html"
PAUL = "https://www.vatican.va/content/paul-vi/"
INDULGENCES = PAUL + "es/apost_constitutions/documents/hf_p-vi_apc_01011967_indulgentiarum-doctrina.html"
POPULORUM = PAUL + "es/encyclicals/documents/hf_p-vi_enc_26031967_populorum.html"
PEACE = PAUL + "es/messages/peace/documents/hf_p-vi_mes_19671208_i-world-day-for-peace.html"
ACF_LISBOA = "https://am-lisboa.pt/303000/1/007796%2C000133/index.htm"
ACF_RTP = "https://www.rtp.pt/programa/tv/p32484"
ACF_UNION = "https://jornalistas.eu/morreu-o-jornalista-e-antifascista-alipio-de-freitas/"
ACF_INAH = "https://con-temporanea.inah.gob.mx/index.php?a=contenidos&c=presentacion&id=OTE3"
ACF_THESIS = ("https://colmich.repositorioinstitucional.mx/jspui/bitstream/1016/167/1/"
              "MoralesMu%C3%B1ozDaniela2016Tesis.pdf#page=83")
ACF_PARLIAMENT = "https://www.parlamento.pt/ActividadeParlamentar/Paginas/DetalheProjetoVoto.aspx?BID=105464"
ATH_BIO = "https://ec-patr.org/people/thinagoras/"
ATH_EDUCATION = "https://www.goarch.org/-/department-of-religious-education-dre-s-did-you-know-athenagoras-the-patriarch"
ATH_AMERICA = "https://prod.goarch.org/web/greek-orthodox-archdiocese-of-america/archbishop-athenagoras"
ATH_CONFERENCES = "https://www.goarch.org/-/the-leadership-of-the-ecumenical-patriarchate-and-the-significance-of-canon-28-of-chalcedon"
ATH_JERUSALEM = "https://apostolicpilgrimage.org/historicmeeting.html"
ATH_GREETING = PAUL + "es/speeches/1964/documents/hf_p-vi_spe_19640105_athenagoras.html"
ATH_DECLARATION = PAUL + "en/speeches/1965/documents/hf_p-vi_spe_19651207_common-declaration.html"
ATH_ISTANBUL = PAUL + "fr/speeches/1967/july/documents/hf_p-vi_spe_19670725_chiesa-san-giorgio.html"
ATH_ROME = PAUL + "it/homilies/1967/documents/hf_p-vi_hom_19671026.html"
ATH_ROME_DECLARATION = "https://apostolicpilgrimage.org/meetings-of-popes-patriarchs.html"

ALVA_BIO = "https://www.skbl.se/en/article/AlvaMyrdal"
ALVA_SIPRI = "https://www.sipri.org/about/history"
ALVA_1967_CHAIR = "https://digitallibrary.un.org/nanna/record/1626805/files/ENDC_PV-302-EN.pdf?registerDownload=1&version=1&withMetadata=0#page=1"
ALVA_1967_JUNE = "https://digitallibrary.un.org/record/1626787/files/ENDC_PV-309-EN.pdf#page=4"
ALVA_1969 = "https://digitallibrary.un.org/record/1626880/files/ENDC_PV-397-EN.pdf#page=29"
UN_YEARBOOK_1967 = "https://digitallibrary.un.org/record/860183/files/1122896-EN.pdf#page=31"
AGR_1967 = "https://digitallibrary.un.org/record/1626741/files/ENDC_PV-287-EN.pdf"

UTHANT_BIO = "https://www.un.org/sg/en/former-sg/u-thant"
UTHANT_ARCHIVE = "https://archives.un.org/en/content/u-thant"
UTHANT_BIRTH = "https://digitallibrary.un.org/record/3835376/files/SG_1059--BIO_116-EN.pdf#page=1"
UTHANT_APPOINT = "https://www.un.org/sg/en/content/selection-and-appointment-of-u-thant-0"
UTHANT_POPE = PAUL + "es/speeches/1965/documents/hf_p-vi_spe_19651004_united-nations.html"
UTHANT_GIFTS = "https://www.un.org/ungifts/en/christ-crucified"
UTHANT_CABLES = "https://digitallibrary.un.org/record/4101472/files/%5EST_DPI_PRESS_%5ESG_SM_376--SG_SM_376-EN.pdf#page=1"
UTHANT_ROME = PAUL + "en/speeches/1969/april/documents/hf_p-vi_spe_19690428_segretario-onu.html"

SAGAN_BIO = "https://news.cornell.edu/stories/1996/12/carl-sagan-cornell-astronomer-dies-today-dec-20-seattle"
SAGAN_CV = "https://tile.loc.gov/storage-services/service/mss/mss85590/012/012.pdf#page=1"
SAGAN_ARCHIVE = "https://findingaids.loc.gov/repositories/19/resources/5583"
SAGAN_NASA = "https://science.nasa.gov/people/carl-sagan/"
DRAKE_BIO = "https://www.seti.org/news/frank-d-drake-1930-2022/"
DRAKE_DATES = "https://www.seti.org/research/postdoctoral-fellowships/frank-drake-fellowship/"
DRAKE_NRAO = "https://science.nrao.edu/enews/15.9/index.shtml"
DRAKE_CORNELL = "https://news.cornell.edu/stories/2022/09/frank-drake-51-astronomy-pioneer-dies-92"
DRAKE_CV = "https://www.seti.org/sites/default/files/Drake%20%20F%20CV%202008.pdf#page=1"
GREEN_BANK = "https://www.nrao.edu/archives/items/show/15837"
PIONEER_PAPER = "https://pubmed.ncbi.nlm.nih.gov/17781060/"
PIONEER_10 = "https://science.nasa.gov/mission/pioneer-10/"
ARECIBO_MESSAGE = "https://news.cornell.edu/stories/1999/11/25th-anniversary-first-attempt-phone-et-0"
VOYAGER_RECORD = "https://science.nasa.gov/missions/voyager-program/voyager-at-30-the-golden-record/"
VOYAGER_DATES = "https://science.nasa.gov/mission/voyager/fact-sheet/"


def event(slug, when, title, summary, source, evidence, *, end=None, place="", links=(), context=False):
    """Year/month values are bounds, not fabricated dates."""
    if len(when) == 4:
        year = int(when)
        start, finish, precision = date(year, 1, 1), date(year, 12, 31), "year"
    elif len(when) == 7:
        year, month = map(int, when.split("-"))
        start, finish = date(year, month, 1), date(year, month, monthrange(year, month)[1])
        precision = "month"
    else:
        start = finish = date.fromisoformat(when)
        precision = "day"
    if end:
        finish = date(int(end), 12, 31) if len(end) == 4 else date.fromisoformat(end)
        precision = "range"
    data = dict(start=start, end=finish, precision=precision, title=title, summary=summary,
                evidence=evidence, place=place, context=context, published=True)
    return slug, data, source, links


# The link tuple is (immutable article seed, reviewed revision number, expected title).
# Sources are original institutional records or identified retrospective biographies.
# No copy from the article bodies is needed in the timeline.
BITACORAS = (
    ("alfonso-garcia-robles", "Alfonso García Robles",
     "Jurista mexicano y diplomático cuya trayectoria une la formación de las Naciones Unidas con los acuerdos regionales de paz.",
     (
        event("nacimiento", "1911-03-20", "Nacimiento en Zamora", "Nace el futuro diplomático en Michoacán.",
              COLNAL, "El Colegio Nacional, semblanza biográfica.", place="Zamora, Michoacán"),
        event("servicio-exterior", "1939", "Ingreso al Servicio Exterior", "Inicia su carrera diplomática mexicana.",
              COLNAL, "El Colegio Nacional, semblanza."),
        event("carta-onu", "1945-06-26", "Conferencia de San Francisco",
              "Integra la delegación mexicana y participa en la ceremonia de apertura a firma de la Carta de las Naciones Unidas.",
              UN_CHARTER, "Intervención de García Robles en la Primera Comisión de la ONU, A/C.1/40/PV.3, p. 11.",
              place="San Francisco"),
        event("secretaria-onu", "1946", "Trabajo en la Secretaría de la ONU",
              "Desempeña funciones de dirección en asuntos políticos hasta 1957.", COLNAL,
              "El Colegio Nacional, trayectoria en Naciones Unidas.", end="1957"),
        event("embajada-brasil", "1961", "Embajador en Brasil",
              "Asume la representación diplomática de México en Brasil, con sede entonces en Río de Janeiro.",
              "https://portales.sre.gob.mx/acervo/embajadores-de-mexico?id=139",
              "Secretaría de Relaciones Exteriores, relación histórica de embajadores.", place="Río de Janeiro"),
        event("asilo-botafogo", "1964-04-09", "Refugio en Botafogo",
              "Ante la afluencia de perseguidos por el golpe militar, se habilita la sede consular para alojar a los asilados.",
              ACF_THESIS, "Daniela Morales Muñoz, El exilio brasileño en México (2016), p. 81; Correio da Manhã, 11/04/1964.",
              place="Botafogo, Río de Janeiro"),
        event("informe-alipio", "1964-04-17", "Informe sobre Alípio de Freitas",
              "Informa a la cancillería de un incidente con la prensa protagonizado el día anterior por el asilado Alípio Cristiano de Freitas.",
              ACF_THESIS, "AHGE–SRE, exp. 2904–8 (I), correo aéreo del 17/04/1964, citado por Morales Muñoz, p. 82, nota 203.",
              place="Río de Janeiro"),
        event("subsecretaria", "1964", "Subsecretario de Relaciones Exteriores",
              "Ejerce como primer subsecretario de la cancillería mexicana durante el periodo 1964–1970.",
              COLNAL, "El Colegio Nacional, cargos diplomáticos.", end="1970", place="México"),
        event("acuerdo-tlatelolco", "1967-02-12", "Aprobación del texto de Tlatelolco",
              "Preside la comisión preparatoria durante la aprobación del proyecto de tratado regional de desarme.",
              SPEECH_12, "Discurso COPREDAL/S/Inf.52, pp. 1–4 y 12–13, archivo del OPANAL.",
              place="Ciudad de México", links=(("862/1967-02-12/0", 2, "Acuerdo en Tlatelolco"),)),
        event("firma-tlatelolco", "1967-02-14", "Apertura a firma del Tratado de Tlatelolco",
              "El acuerdo regional queda abierto a los gobiernos; su labor de negociación contribuye al compromiso de desarme.",
              TREATY, "Texto español registrado en Naciones Unidas, volumen 634, tratado 9068.",
              place="Ciudad de México", links=(("862/1967-02-14/0", 2,
                  "América Latina abre a firma el Tratado de Tlatelolco"),)),
        event("tlatelolco-ginebra", "1967-02-21", "Presentación de Tlatelolco en Ginebra",
              "Expone el acuerdo latinoamericano ante la conferencia de desarme reunida en el Palacio de las Naciones.",
              AGR_1967, "Naciones Unidas, acta ENDC/PV.287, 21 de febrero de 1967.",
              place="Ginebra", links=(("chronicle/1967-02-21/ginebra-febrero", 1,
                  "Vuelven a la mesa de Ginebra las delegaciones del desarme"),)),
        event("no-proliferacion", "1968", "Negociaciones de no proliferación",
              "Después del acuerdo latinoamericano, continúa el trabajo en las negociaciones multilaterales de no proliferación.",
              NOBEL, "Instituto Nobel Noruego, trayectoria del laureado de 1982."),
        event("myrdal-ginebra", "1969-03-25", "Respaldo de Alva Myrdal en Ginebra",
              "La delegada sueca apoya las propuestas mexicanas sobre la eficacia del trabajo del comité y sugiere dedicarles una sesión. García Robles interviene a continuación.",
              ALVA_1969, "Naciones Unidas, acta ENDC/PV.397, p. 29, párrs. 108–109.",
              place="Palacio de las Naciones, Ginebra"),
        event("colegio-nacional", "1972-07-20", "Ingreso a El Colegio Nacional",
              "Se incorpora a la institución y dedica su lección inaugural al desarme en las Naciones Unidas.",
              COLNAL, "El Colegio Nacional, fecha y discurso de ingreso.", place="Ciudad de México"),
        event("cancilleria", "1975", "Secretario de Relaciones Exteriores",
              "Asume la titularidad de la diplomacia mexicana durante el periodo 1975–1976.",
              COLNAL, "El Colegio Nacional, cargos diplomáticos.", end="1976", place="México"),
        event("ginebra", "1977", "Representación mexicana ante el Comité de Desarme",
              "Es nombrado representante permanente de México ante el órgano de desarme en Ginebra.",
              COLNAL, "El Colegio Nacional, nombramiento de 1977.", place="Ginebra"),
        event("nobel", "1982", "Premio Nobel de la Paz",
              "Comparte el reconocimiento con Alva Myrdal por su aportación a la paz y el desarme.",
              NOBEL, "Instituto Nobel Noruego, laureados de 1982."),
        event("fallecimiento", "1991-09-02", "Fallecimiento",
              "Muere en la capital mexicana, tras una carrera dedicada a la diplomacia.",
              UNAM, "Gaceta UNAM, conmemoración de su nacimiento; coincide con El Colegio Nacional.",
              place="Ciudad de México"),
    )),
    ("pablo-vi", "Pablo VI",
     "Giovanni Battista Montini, pontífice durante la conclusión y la puesta en práctica del Concilio Vaticano II.",
     (
        event("nacimiento", "1897-09-26", "Nacimiento en Concesio", "Nace Giovanni Battista Montini en la provincia de Brescia.",
              BIO, "Santa Sede, perfil biográfico.", place="Concesio, Italia"),
        event("ordenacion", "1920-05-29", "Ordenación sacerdotal", "Recibe la ordenación y prosigue estudios en Roma.",
              BIO, "Santa Sede, perfil biográfico."),
        event("secretaria-estado", "1924-10-24", "Servicio en la Secretaría de Estado",
              "Comienza su trabajo en la Secretaría de Estado de la Santa Sede.", BIO, "Santa Sede, perfil biográfico.", place="Roma"),
        event("arzobispo", "1954-11-01", "Nombramiento como arzobispo de Milán",
              "Es designado para dirigir la archidiócesis ambrosiana.", BIO, "Santa Sede, perfil biográfico.", place="Milán"),
        event("cardenal", "1958-12-15", "Creación cardenalicia", "Juan XXIII lo incorpora al Colegio de Cardenales.",
              BIO, "Santa Sede, perfil biográfico."),
        event("eleccion", "1963-06-21", "Elección al pontificado", "Es elegido sucesor de Juan XXIII y elige el nombre de Pablo VI.",
              BIO, "Santa Sede, perfil biográfico.", place="Ciudad del Vaticano"),
        event("jerusalen-atenagoras", "1964-01-05", "Encuentro con Atenágoras I",
              "Recibe al patriarca ecuménico en la Delegación Apostólica de Jerusalén y ambos oran por la reconciliación.",
              ATH_GREETING, "Santa Sede, discurso en Jerusalén del 5 de enero de 1964.", place="Jerusalén"),
        event("jerusalen-segundo", "1964-01-06", "Segunda reunión con Atenágoras",
              "Visita al patriarca en el Monte de los Olivos. Intercambian presentes; recibe un encolpion de oro y una cruz.",
              ATH_JERUSALEM, "Patriarcado Ecuménico, reconstrucción documental del segundo encuentro del 6 de enero.",
              place="Monte de los Olivos, Jerusalén"),
        event("onu-thant", "1965-10-04", "Visita a las Naciones Unidas",
              "Por invitación del secretario general U Thant, pronuncia un discurso de paz ante la Asamblea General en el vigésimo aniversario de la organización.",
              UTHANT_POPE, "Santa Sede, discurso ante Naciones Unidas del 4 de octubre de 1965.", place="Nueva York"),
        event("regalos-onu", "1965-10-04", "Obsequios a las Naciones Unidas",
              "En una recepción en el despacho del secretario general entrega a la organización una obra de Georges Rouault, una cruz y un anillo.",
              UTHANT_GIFTS, "Naciones Unidas, catálogo institucional de obsequios, Christ Crucified.", place="Nueva York"),
        event("telegrama-thant", "1965-10-05", "Agradecimiento a U Thant",
              "Se publica el intercambio de telegramas en el que el pontífice agradece al secretario general su invitación y hospitalidad.",
              UTHANT_CABLES, "Naciones Unidas, comunicado SG/SM/376 del 5 de octubre de 1965."),
        event("declaracion-catolica-ortodoxa", "1965-12-07", "Declaración católica y ortodoxa",
              "Junto con Atenágoras acuerda retirar de la memoria eclesial las sentencias de excomunión de 1054, sin afirmar que se haya alcanzado la plena comunión.",
              ATH_DECLARATION, "Santa Sede, declaración conjunta del 7 de diciembre de 1965.", place="Roma y Constantinopla"),
        event("concilio", "1965-12-08", "Clausura del Concilio Vaticano II",
              "Concluye el concilio reanudado durante su pontificado.", BIO, "Santa Sede, perfil biográfico.", place="Ciudad del Vaticano"),
        event("indulgencias", "1967-01-01", "Indulgentiarum doctrina",
              "Publica una constitución apostólica sobre la disciplina de las indulgencias.",
              INDULGENCES, "Constitución apostólica, fecha de firma.", links=(("review34/1967-01-01", 2, "Nuevas normas sobre las indulgencias"),)),
        event("populorum", "1967-03-26", "Populorum progressio",
              "Fecha la encíclica dedicada al desarrollo integral y solidario de los pueblos. La edición del 28 de marzo recoge su difusión.",
              POPULORUM, "Santa Sede, encíclica fechada el 26 de marzo de 1967.",
              links=(("862/1967-03-28/0", 1, "El Vaticano da a conocer la encíclica"),)),
        event("punta-este", "1967-04-12", "Mensaje a los presidentes de América",
              "Se dirige a los participantes en la conferencia de Punta del Este y enlaza la cuestión del desarrollo con su encíclica reciente.",
              PAUL + "es/letters/1967/documents/hf_p-vi_let_19670412_punta-este.html",
              "Santa Sede, mensaje del 12 de abril.",
              links=(("chronicle/1967-04-12", 1, "Pablo VI ofrece la colaboración de la Iglesia a los presidentes de América"),)),
        event("trabajadores", "1967-05-01", "Audiencia a jóvenes trabajadores",
              "Recibe a los participantes de un congreso de los movimientos juveniles laborales de Acción Católica.",
              PAUL + "it/speeches/1967/may/documents/hf_p-vi_spe_19670501_lavoratori-aci.html",
              "Santa Sede, discurso del primero de mayo.",
              links=(("chronicle/1967-05-01", 1, "Pablo VI recibe a jóvenes trabajadores en la fiesta del primero de mayo"),)),
        event("fatima", "1967-05-13", "Peregrinación a Fátima",
              "Viaja al santuario portugués en el cincuentenario de las apariciones y se reúne con representantes diplomáticos.",
              PAUL + "en/travels/documents/fatima.html", "Santa Sede, índice de actos de la peregrinación.",
              place="Fátima, Portugal",
              links=(("862/1967-05-13/0", 1, "Medio siglo después, el Papa en Fátima"),
                     ("review34/1967-05-13", 1, "Saludo al cuerpo diplomático en Portugal"))),
        event("angelus-asia", "1967-05-21", "Ángelus y preocupación por Asia",
              "Llama la atención sobre la situación de los pueblos de Asia en su alocución dominical.",
              PAUL + "it/angelus/1967/documents/hf_p-vi_ang_19670521.html",
              "Santa Sede, Ángelus del 21 de mayo.", links=(("862/1967-05-21/0", 1, "Pablo VI pide atención para Asia"),)),
        event("estambul", "1967-07-25", "Visita a Constantinopla", "Se encuentra con el patriarca ecuménico Atenágoras en Estambul.",
              PAUL + "en/travels/documents/istanbul.html", "Santa Sede, actos del viaje apostólico.", place="Estambul",
              links=(("862/1967-07-25/0", 1, "El Papa tiende puentes en Estambul"),)),
        event("curia", "1967-08-15", "Reforma de la Curia romana",
              "Fecha la constitución dedicada a reorganizar la Curia. El diario recoge el anuncio el 18 de agosto.",
              "https://www.vatican.va/roman_curia/pontifical_councils/laity/laity_en/presentazione/storia_en.htm",
              "Santa Sede, historia institucional y fecha de Regimini Ecclesiae Universae.",
              links=(("862/1967-08-18/0", 1, "Reforma en la Curia"),)),
        event("setenta", "1967-09-26", "Setenta años", "Cumple setenta años de edad.",
              BIO, "Santa Sede, fecha de nacimiento.", links=(("review34/1967-09-26", 2, "Setenta años de Giovanni Battista Montini"),)),
        event("laicos", "1967-10-15", "Apostolado de los laicos",
              "Dedica una homilía al papel de los laicos en la Iglesia.",
              PAUL + "es/homilies/1967/documents/hf_p-vi_hom_19671015.html", "Santa Sede, homilía del 15 de octubre.",
              links=(("review34/1967-10-15", 1, "El lugar de los laicos en la Iglesia"),)),
        event("atenagoras-roma", "1967-10-26", "Recibe a Atenágoras en Roma",
              "Celebra una oración conjunta junto a la tumba de san Pedro durante la visita del patriarca.",
              ATH_ROME, "Santa Sede, homilía del 26 de octubre de 1967.", place="Ciudad del Vaticano"),
        event("atenagoras-declaracion-roma", "1967-10-28", "Declaración común en Roma",
              "Al concluir la visita del patriarca, ambos reiteran el compromiso con el acercamiento y el diálogo, respetando las diferencias pendientes.",
              ATH_ROME_DECLARATION, "Patriarcado Ecuménico, historia de encuentros y declaración del 28 de octubre.",
              place="Roma"),
        event("jornada-paz", "1967-12-08", "Propuesta de una jornada de paz",
              "Invita a celebrar una jornada de paz el primer día del año siguiente.", PEACE,
              "Santa Sede, mensaje fechado el 8 de diciembre.",
              links=(("review34/1967-12-08", 2, "Una jornada para la paz al comenzar el año"),)),
        event("johnson", "1967-12-23", "Audiencia a Lyndon B. Johnson",
              "El presidente estadounidense declara a la prensa después de reunirse con el pontífice.",
              "https://www.presidency.ucsb.edu/documents/statement-the-president-following-his-meeting-the-vatican-with-pope-paul-vi",
              "American Presidency Project, declaración presidencial del 23 de diciembre.",
              links=(("862/1967-12-23/1", 1, "Johnson habla tras la audiencia"),)),
        event("navidad", "1967-12-25", "Mensaje navideño",
              "Reflexiona sobre la felicidad en su mensaje Urbi et Orbi de Navidad.",
              PAUL + "it/messages/urbi_et_orbi/documents/hf_p-vi_mes_19671225_chrismas-urbi.html",
              "Santa Sede, mensaje del 25 de diciembre.",
              links=(("chronicle/1967-12-25", 1, "El Papa habla de la felicidad en su mensaje de Navidad"),)),
        event("primera-jornada", "1968-01-01", "Primera Jornada Mundial de la Paz",
              "Se celebra la jornada anual de paz propuesta el diciembre anterior.",
              BIO, "Santa Sede, perfil biográfico: celebración anual desde 1968."),
        event("humanae-vitae", "1968-07-25", "Humanae vitae",
              "Fecha la encíclica relativa a la vida matrimonial y la regulación de los nacimientos.",
              PAUL + "en/encyclicals/documents/hf_p-vi_enc_25071968_humanae-vitae.html",
              "Santa Sede, fecha y texto de la encíclica."),
        event("doctoras", "1970", "Doctoras de la Iglesia",
              "Declara doctoras de la Iglesia a Teresa de Ávila y Catalina de Siena.",
              BIO, "Santa Sede, perfil biográfico."),
        event("fallecimiento", "1978-08-06", "Fallecimiento", "Muere en la residencia pontificia de Castel Gandolfo.",
              BIO, "Santa Sede, perfil biográfico.", place="Castel Gandolfo"),
        event("thant-roma", "1969-04-28", "Recibe a U Thant en el Vaticano",
              "Saluda al secretario general y recuerda públicamente su visita a la ONU de 1965.",
              UTHANT_ROME, "Santa Sede, discurso al secretario general y al Comité Administrativo de Coordinación.",
              place="Ciudad del Vaticano"),
        event("canonizacion", "2018-10-14", "Canonización",
              "Francisco lo canoniza en una celebración junto con otros seis beatos.",
              "https://press.vatican.va/content/salastampa/es/bollettino/pubblico/2018/10/14/lon.html",
              "Oficina de Prensa de la Santa Sede, rito de canonización.", place="Ciudad del Vaticano", context=True),
    )),
    ("alipio-cristiano-de-freitas", "Alípio Cristiano de Freitas",
     "Antiguo sacerdote, activista agrario y periodista luso-brasileño; su exilio en 1964 documenta el papel del asilo diplomático mexicano.",
     (
        event("nacimiento", "1929-02-17", "Nacimiento en Portugal",
              "Nace en el distrito de Braganza, al norte de Portugal.",
              ACF_LISBOA, "Asamblea Municipal de Lisboa, voto de pesar 02/145, fecha y región de nacimiento.",
              place="Braganza, Portugal"),
        event("ordenacion", "1952", "Ordenación sacerdotal",
              "Se ordena sacerdote y ejerce su ministerio entre comunidades rurales de la sierra de Montesinho.",
              ACF_UNION, "Sindicato dos Jornalistas, semblanza biográfica.", place="Portugal"),
        event("maranhao", "1957", "Traslado a Brasil",
              "Se instala en São Luís do Maranhão, donde imparte clases y participa en iniciativas sociales.",
              ACF_RTP, "RTP, ficha del documental A Causa e a Sombra, año del traslado.",
              place="São Luís do Maranhão, Brasil"),
        event("ruptura-eclesiastica", "1962", "Abandona el sacerdocio",
              "Se desvincula del sacerdocio en una etapa de creciente actividad social y política.",
              ACF_INAH, "Daniela Morales Muñoz, Con-temporánea, nota 45; abandono del sacerdocio en 1962.",
              place="Brasil"),
        event("asilo-mexicano", "1964-04", "Asilo diplomático mexicano",
              "Tras el golpe militar brasileño, se refugia en la representación mexicana dirigida por Alfonso García Robles.",
              ACF_THESIS, "Morales Muñoz, pp. 81–82; su presencia consta el 16 de abril; no se conoce el día de ingreso.",
              place="Río de Janeiro"),
        event("ventana-botafogo", "1964-04-16", "Incidente en la ventana del consulado",
              "Se muestra a los reporteros con sombrero y manta, caracterizado como mexicano durante su estancia de asilo.",
              ACF_THESIS, "O Jornal, Río de Janeiro, 16/04/1964, citado por Morales Muñoz, p. 82, nota 202.",
              place="Botafogo, Río de Janeiro"),
        event("informe-agr", "1964-04-17", "García Robles informa a la cancillería",
              "El embajador comunica las circunstancias del episodio del día anterior y la advertencia dirigida al asilado.",
              ACF_THESIS, "AHGE–SRE, exp. 2904–8 (I), correo aéreo del 17/04/1964, citado por Morales Muñoz, p. 82, nota 203.",
              place="Río de Janeiro"),
        event("exilio", "1964", "Exilio en México",
              "Se encuentra entre los asilados de la dictadura que llegan a México; su trayectoria de exilio continúa en Cuba.",
              ACF_INAH, "Con-temporánea, Exilio en tránsito, trayectoria de Alípio Cristiano de Freitas.",
              place="México"),
        event("regreso-brasil", "1966", "Regreso a Brasil",
              "Vuelve al país y participa en la oposición al régimen militar.",
              ACF_INAH, "Con-temporánea, retorno a Brasil en 1966.", place="Brasil"),
        event("costa-e-silva", "1967-03-15", "Cambio presidencial en Brasil",
              "Artur da Costa e Silva sucede a Castelo Branco; continúa el régimen al que Alípio se opone. No se documenta su presencia en la ceremonia.",
              "https://www.gov.br/arquivonacional/pt-br/servicos/publicacoes/OspresidenteseaRepblica_DeodoroDilma.pdf#page=44",
              "Arquivo Nacional de Brasil, Os presidentes e a República, fecha de toma de posesión.",
              place="Brasilia", context=True, links=(("862/1967-03-15/0", 1, "Cambio de mando en Brasil"),)),
        event("detencion", "1970-05", "Detención política",
              "Es detenido durante la dictadura militar y permanece privado de libertad durante varios años.",
              ACF_LISBOA, "Asamblea Municipal de Lisboa, voto de pesar 02/145, mes de detención.",
              place="Brasil"),
        event("libertad", "1979", "Salida de prisión",
              "Recupera la libertad; después de salir escribe el testimonio Resistir é preciso.",
              ACF_UNION, "Sindicato dos Jornalistas, liberación y posterior testimonio.", place="Brasil"),
        event("mozambique", "1981", "Cooperación en Mozambique",
              "Se traslada a Mozambique y trabaja con comunidades agrícolas.",
              ACF_LISBOA, "Asamblea Municipal de Lisboa, voto de pesar 02/145, año de traslado.", place="Mozambique"),
        event("portugal", "1984", "Regreso a Portugal",
              "Se establece en Portugal y desarrolla su actividad periodística y cívica.",
              "https://ciberduvidas.iscte-iul.pt/aberturas/alipio-de-freitas-1929-2017/2305",
              "Ciberdúvidas, homenaje del 16/06/2017; residencia en Portugal desde 1984.", place="Portugal"),
        event("rtp", "1994", "Fin de su etapa laboral en RTP",
              "Concluye su trabajo en la radiotelevisión pública portuguesa, donde colaboró en varios programas.",
              ACF_LISBOA, "Asamblea Municipal de Lisboa, voto de pesar 02/145, trayectoria en RTP.",
              place="Portugal"),
        event("bloco", "1999", "Fundación del Bloco de Esquerda",
              "Figura entre los fundadores de la formación política portuguesa.",
              ACF_PARLIAMENT, "Asamblea de la República, voto 339/XIII/2, trayectoria cívica.", place="Portugal"),
        event("entrevista-rtp", "2011-06-07", "Entrevista biográfica en RTP",
              "Participa en Bairro Alto, donde relata su trayectoria personal; el archivo conserva la emisión.",
              "https://arquivos.rtp.pt/conteudos/alipio-de-freitas/",
              "RTP Arquivos, ficha de emisión del 07/06/2011.", place="Lisboa"),
        event("fallecimiento", "2017-06-13", "Fallecimiento",
              "Muere en Lisboa a los 88 años.",
              ACF_RTP, "RTP, ficha de A Causa e a Sombra; corroborada por el voto municipal de Lisboa.",
              place="Lisboa"),
        event("homenaje-parlamento", "2017-06-14", "Homenaje de la Asamblea de la República",
              "El Parlamento portugués aprueba un voto de pesar por su fallecimiento.",
              ACF_PARLIAMENT, "Asamblea de la República, voto 339/XIII/2, aprobado el 14/06/2017.",
              place="Lisboa", context=True),
    )),
    ("atenagoras-i", "Atenágoras I",
     "Aristocles Spyrou fue arzobispo ortodoxo en América y patriarca ecuménico de Constantinopla. Su labor de diálogo incluyó los encuentros con Pablo VI.",
     (
        event("nacimiento", "1886-03-25", "Nacimiento en Epiro",
              "Nace Aristocles Spyrou en Vasilikó, en la región de Epiro.",
              ATH_BIO, "Patriarcado Ecuménico, biografía oficial: fecha y localidad de nacimiento.",
              place="Vasilikó, Epiro"),
        event("escuela-halki", "1903", "Ingreso en la Escuela de Halki",
              "Comienza sus estudios teológicos en la escuela del Patriarcado.",
              ATH_BIO, "Patriarcado Ecuménico, ingreso en 1903.", place="Halki"),
        event("diaconado", "1910-03", "Ordenación diaconal",
              "Es tonsurado monje y recibe el diaconado; adopta el nombre de Atenágoras.",
              ATH_BIO, "Patriarcado Ecuménico, marzo de 1910.", place="Halki"),
        event("graduacion", "1910-07", "Concluye estudios en Halki",
              "Finaliza la formación teológica e inicia su servicio en la metrópolis de Pelagonia.",
              ATH_BIO, "Patriarcado Ecuménico, graduación y primer destino en julio de 1910."),
        event("atenas", "1919", "Servicio eclesiástico en Atenas",
              "Trabaja como diácono y secretario en la metrópolis de Atenas.",
              ATH_AMERICA, "Archidiócesis Ortodoxa Griega de América, trayectoria inicial.",
              place="Atenas"),
        event("corfu", "1922-12", "Metropolitano de Corfú y Paxos",
              "Es elegido para esta metrópolis y recibe las ordenaciones sacerdotal y episcopal.",
              ATH_BIO, "Patriarcado Ecuménico, elección y ordenaciones en diciembre de 1922.",
              place="Corfú, Grecia"),
        event("arzobispado-america", "1930-08-12", "Elección como arzobispo de América",
              "El sínodo de Constantinopla lo elige para dirigir la archidiócesis ortodoxa griega de América del Norte y del Sur.",
              ATH_BIO, "Patriarcado Ecuménico, elección del 12 de agosto de 1930."),
        event("llegada-america", "1931", "Inicio de su servicio en América",
              "Llega a América para asumir sus nuevas responsabilidades pastorales.",
              ATH_AMERICA, "Archidiócesis Ortodoxa Griega, trayectoria del arzobispo.", place="Estados Unidos"),
        event("educacion-religiosa", "1932", "Departamento de educación religiosa",
              "Establece un departamento de educación religiosa para la archidiócesis.",
              ATH_EDUCATION, "Archidiócesis Ortodoxa Griega de América, historia del departamento."),
        event("federacion", "1943", "Cooperación ortodoxa en América",
              "Impulsa la federación de iglesias ortodoxas cristianas en Estados Unidos.",
              ATH_AMERICA, "Archidiócesis Ortodoxa Griega, iniciativa de 1943."),
        event("eleccion-patriarca", "1948-11-01", "Elección como patriarca ecuménico",
              "El sínodo lo elige sucesor de Máximo V en la sede de Constantinopla.",
              ATH_BIO, "Patriarcado Ecuménico, elección del 1 de noviembre de 1948.", place="Estambul"),
        event("entronizacion", "1949-01-27", "Entronización patriarcal",
              "Asume solemnemente el cargo en la iglesia patriarcal de San Jorge.",
              ATH_BIO, "Patriarcado Ecuménico, ceremonia del 27 de enero de 1949.", place="El Fanar, Estambul"),
        event("iakovos-roma", "1959-03-17", "Acercamiento a Juan XXIII",
              "El arzobispo Iakovos, enviado por el patriarca, visita al papa Juan XXIII como parte de un acercamiento entre ambas sedes.",
              "https://www.goarch.org/-/fordham-lecture-elpidophoros-2020",
              "Archidiócesis Ortodoxa Griega, conferencia de Elpidophoros sobre las relaciones ecuménicas.",
              place="Roma"),
        event("rodas", "1961", "Primera conferencia panortodoxa",
              "Impulsa una reunión interortodoxa en Rodas como parte de la preparación de un futuro concilio.",
              ATH_CONFERENCES, "Archidiócesis Ortodoxa Griega, historia de las conferencias panortodoxas.",
              place="Rodas, Grecia"),
        event("monte-athos", "1963", "Milenario del Monte Athos",
              "Participa en las celebraciones del milenario de la comunidad monástica del Monte Athos.",
              ATH_BIO, "Patriarcado Ecuménico, viajes de 1963.", place="Monte Athos"),
        event("jerusalen-1964", "1964-01-05", "Encuentro con Pablo VI en Jerusalén",
              "Se reúne con el pontífice en la Delegación Apostólica; ambos intercambian un abrazo y rezan juntos.",
              ATH_GREETING, "Santa Sede, discurso del 5 de enero; primera reunión documentada.",
              place="Jerusalén"),
        event("encolpion", "1964-01-06", "Segundo encuentro e intercambio de presentes",
              "Recibe al papa en el Monte de los Olivos y le ofrece un encolpion de oro y una cruz. La reunión incluye una conversación privada y oración.",
              ATH_JERUSALEM, "Patriarcado Ecuménico, reconstrucción de los archivos del encuentro del 6 de enero.",
              place="Monte de los Olivos, Jerusalén"),
        event("declaracion-1965", "1965-12-07", "Declaración conjunta de reconciliación",
              "Pablo VI y Atenágoras, con su sínodo, levantan las respectivas sentencias de excomunión de 1054; no queda resuelta la separación eclesial.",
              ATH_DECLARATION, "Santa Sede, declaración común del 7 de diciembre de 1965.",
              place="Roma y Constantinopla"),
        event("chambesy", "1966", "Centro ortodoxo de Chambésy",
              "Se funda el centro ortodoxo del Patriarcado Ecuménico cerca de Ginebra.",
              ATH_BIO, "Patriarcado Ecuménico, centros académicos fundados durante su mandato.",
              place="Chambésy, Suiza"),
        event("estambul-1967", "1967-07-25", "Recibe a Pablo VI en El Fanar",
              "Recibe al papa en la iglesia patriarcal de San Jorge y ambos continúan el diálogo entre sus Iglesias.",
              ATH_ISTANBUL, "Santa Sede, saludo del 25 de julio de 1967 en la iglesia patriarcal.",
              place="Estambul", links=(("862/1967-07-25/0", 1, "El Papa tiende puentes en Estambul"),)),
        event("roma-1967", "1967-10-26", "Visita a Pablo VI en Roma",
              "Participa en una celebración solemne de oración junto a la tumba de san Pedro.",
              ATH_ROME, "Santa Sede, homilía del 26 de octubre de 1967.", place="Ciudad del Vaticano"),
        event("roma-declaracion", "1967-10-28", "Declaración común de Roma",
              "Ambos dirigentes reafirman su voluntad de diálogo y colaboración manteniendo la identidad de sus respectivas Iglesias.",
              ATH_ROME_DECLARATION, "Patriarcado Ecuménico, declaración común del 28 de octubre de 1967.",
              place="Roma"),
        event("conferencias-1968", "1968", "Continuidad de la preparación panortodoxa",
              "Continúa la serie de conferencias para preparar un futuro concilio de las Iglesias ortodoxas.",
              ATH_CONFERENCES, "Archidiócesis Ortodoxa Griega, conferencias de 1961, 1963, 1964 y 1968."),
        event("fallecimiento", "1972-07-07", "Fallecimiento",
              "Muere tras ejercer el patriarcado ecuménico desde 1948.",
              "https://ec-patr.org/10/07/23/54/pentikontaetes-mnimosyno-aoidimoy-o/",
              "Patriarcado Ecuménico, oficio conmemorativo del cincuentenario del fallecimiento.",
              place="Estambul"),
        event("cincuentenario", "2014-05-25", "Cincuenta años del encuentro de Jerusalén",
              "Francisco y Bartolomé I conmemoran el acercamiento de sus predecesores en Jerusalén.",
              "https://www.vatican.va/content/francesco/en/speeches/2014/may/documents/papa-francesco_20140525_terra-santa-celebrazione-ecumenica.html",
              "Santa Sede, celebración ecuménica del 25 de mayo de 2014.", place="Jerusalén", context=True),
    )),

    ("alva-myrdal", "Alva Myrdal",
     "Intelectual, diplomática y política sueca, dedicada a la política social y a la negociación internacional del desarme.",
     (
        event("nacimiento", "1902-01-31", "Nacimiento en Uppsala",
              "Nace Alva Reimer, futura investigadora y diplomática sueca.",
              ALVA_BIO, "Maria Sjöberg, Svenskt kvinnobiografiskt lexikon (SKBL), semblanza.", place="Uppsala"),
        event("bachillerato", "1922-06", "Estudios en Estocolmo",
              "Completa sus estudios secundarios en Estocolmo.",
              ALVA_BIO, "Maria Sjöberg, SKBL, trayectoria educativa.", place="Estocolmo"),
        event("matrimonio", "1924-10", "Matrimonio con Gunnar Myrdal",
              "Contrae matrimonio con el economista Gunnar Myrdal, con quien colaborará en investigaciones sociales.",
              ALVA_BIO, "Maria Sjöberg, SKBL, biografía familiar."),
        event("estados-unidos", "1929", "Estudios en Estados Unidos",
              "Continúa su formación en el extranjero junto con Gunnar Myrdal.",
              ALVA_BIO, "Maria Sjöberg, SKBL, periodo de formación.", place="Estados Unidos"),
        event("demografia", "1934", "Crisis de la cuestión demográfica",
              "Publica con Gunnar Myrdal un libro que relaciona la demografía de Suecia con la política social.",
              ALVA_BIO, "Maria Sjöberg, SKBL, Kris i befolkningsfrågan (1934)."),
        event("educacion-preescolar", "1936", "Formación de educadoras",
              "Dirige el seminario socialpedagógico de formación de docentes preescolares hasta 1948.",
              ALVA_BIO, "Maria Sjöberg, SKBL, dirección del Socialpedagogiska seminariet.", end="1948"),
        event("onu-social", "1949", "Asuntos sociales en la ONU",
              "Ejerce la dirección de asuntos sociales de Naciones Unidas durante el periodo 1949–1950.",
              ALVA_BIO, "Maria Sjöberg, SKBL, cargos internacionales.", place="Nueva York", end="1950"),
        event("unesco", "1951", "Ciencias sociales de la UNESCO",
              "Dirige el área de ciencias sociales durante su etapa en París.",
              ALVA_BIO, "Maria Sjöberg, SKBL, cargos internacionales, 1951–1955.", place="París", end="1955"),
        event("india", "1955", "Representación diplomática en India",
              "Asume la representación sueca ante India.",
              ALVA_BIO, "Maria Sjöberg, SKBL, servicio diplomático.", place="Nueva Delhi"),
        event("parlamento", "1962", "Ingreso al Parlamento sueco",
              "Ejerce como parlamentaria durante el periodo 1962–1970.",
              ALVA_BIO, "Maria Sjöberg, SKBL, trayectoria parlamentaria.", end="1970"),
        event("desarme", "1962", "Delegación de Suecia en Ginebra",
              "Encabeza la representación sueca en las negociaciones multilaterales de desarme.",
              ALVA_BIO, "Maria Sjöberg, SKBL, trabajo de desarme.", place="Ginebra"),
        event("sipri", "1966-07-01", "Fundación de SIPRI",
              "El Parlamento sueco funda el instituto de investigación de la paz tras los trabajos de una comisión presidida por Myrdal.",
              ALVA_SIPRI, "SIPRI, historia institucional y fecha de fundación.", place="Estocolmo"),
        event("ministerio", "1967", "Responsabilidades ministeriales",
              "Desempeña responsabilidades de gobierno relacionadas con el desarme y la política eclesiástica durante el periodo 1967–1973.",
              ALVA_BIO, "Maria Sjöberg, SKBL, periodo ministerial consignado en la biografía.", end="1973"),
        event("ginebra-febrero", "1967-02-21", "Reanudación de las negociaciones en Ginebra",
              "La conferencia de desarme retoma sus debates, marco institucional del trabajo de la delegación sueca. La referencia no acredita su presencia en esa sesión.",
              AGR_1967, "Naciones Unidas, acta ENDC/PV.287, fecha y sede.",
              place="Ginebra", context=True, links=(("chronicle/1967-02-21/ginebra-febrero", 1,
                  "Vuelven a la mesa de Ginebra las delegaciones del desarme"),)),
        event("presidencia-ginebra", "1967-06-06", "Preside la sesión de desarme",
              "Preside una sesión plenaria de la conferencia de desarme en el Palacio de las Naciones.",
              ALVA_1967_CHAIR, "Naciones Unidas, acta ENDC/PV.302, portada.", place="Ginebra"),
        event("intervencion-junio", "1967-06-29", "Intervención sobre los ensayos nucleares",
              "Defiende avanzar hacia la prohibición integral de los ensayos y la cooperación internacional para el desarme.",
              ALVA_1967_JUNE, "Naciones Unidas, acta ENDC/PV.309, intervención de la representante sueca.",
              place="Ginebra"),
        event("asamblea-ensayos", "1967-12-19", "Debate internacional sobre los ensayos",
              "La Asamblea General pide suspender todos los ensayos nucleares, cuestión defendida por Myrdal en junio. No se afirma su asistencia a la Asamblea.",
              UN_YEARBOOK_1967, "Naciones Unidas, Yearbook 1967; contexto de desarme.",
              place="Nueva York", context=True, links=(("chronicle/1967-12-19/asamblea-ensayos", 1,
                  "La Asamblea pide la suspensión de todos los ensayos nucleares"),)),
        event("igualdad", "1968", "Trabajo sobre igualdad",
              "Participa en la dirección de un grupo de trabajo sobre igualdad.",
              ALVA_BIO, "Maria Sjöberg, SKBL, actividad política de 1968."),
        event("garcia-robles", "1969-03-25", "Apoyo a la propuesta de García Robles",
              "Respalda las recomendaciones mexicanas sobre la eficacia de las sesiones y propone una reunión dedicada a ellas. García Robles toma la palabra después.",
              ALVA_1969, "Naciones Unidas, acta ENDC/PV.397, p. 29, párrs. 108–109.",
              place="Palacio de las Naciones, Ginebra"),
        event("nobel", "1982", "Premio Nobel de la Paz",
              "Comparte el reconocimiento con Alfonso García Robles por su labor en favor del desarme.",
              NOBEL, "Instituto Nobel Noruego, laureados de 1982."),
        event("fallecimiento", "1986-02-01", "Fallecimiento",
              "Muere en Estocolmo, tras una trayectoria de investigación social y diplomacia.",
              ALVA_BIO, "Maria Sjöberg, SKBL, datos biográficos.", place="Estocolmo"),
    )),

    ("u-thant", "U Thant",
     "Educador y diplomático birmano, tercer secretario general de las Naciones Unidas, durante una etapa de crisis internacionales y mediación.",
     (
        event("nacimiento", "1909-01-22", "Nacimiento en Pantanaw",
              "Nace en Pantanaw, en la actual Myanmar.",
              UTHANT_BIRTH, "Naciones Unidas, perfil biográfico SG/1059–BIO/116.", place="Pantanaw, Birmania"),
        event("direccion-escuela", "1931", "Director de escuela",
              "Asume la dirección de la escuela secundaria en la que había estudiado.",
              UTHANT_BIRTH, "Naciones Unidas, perfil biográfico SG/1059–BIO/116.", place="Pantanaw"),
        event("reorganizacion-educativa", "1942", "Reorganización educativa",
              "Se desempeña como secretario de un comité de reorganización de la educación birmana.",
              UTHANT_ARCHIVE, "Archivos de las Naciones Unidas, trayectoria anterior a su mandato."),
        event("prensa", "1947", "Dirección de prensa del gobierno",
              "Es nombrado responsable de prensa del gobierno birmano.",
              UTHANT_ARCHIVE, "Archivos de las Naciones Unidas, trayectoria profesional."),
        event("informacion", "1948", "Ministerio de Información",
              "Pasa a ejercer funciones de secretaría gubernamental en el Ministerio de Información.",
              UTHANT_ARCHIVE, "Archivos de las Naciones Unidas, cargos de 1948."),
        event("primer-ministro", "1953", "Servicio en la oficina del primer ministro",
              "Trabaja en la coordinación de proyectos del gobierno.",
              UTHANT_BIO, "Naciones Unidas, perfil de exsecretarios generales."),
        event("consejo-economico", "1955", "Consejo económico y social de Birmania",
              "Asume responsabilidades adicionales en el consejo económico y social birmano.",
              UTHANT_BIO, "Naciones Unidas, perfil de exsecretarios generales."),
        event("representacion-onu", "1957", "Representante de Birmania ante la ONU",
              "Encabeza la misión permanente de Birmania ante las Naciones Unidas.",
              UTHANT_ARCHIVE, "Archivos de las Naciones Unidas, periodo 1957–1961.", end="1961", place="Nueva York"),
        event("secretario-interino", "1961-11-03", "Nombramiento como secretario general interino",
              "La Asamblea General lo elige para suceder provisionalmente a Dag Hammarskjöld.",
              UTHANT_APPOINT, "Naciones Unidas, documentación de selección y nombramiento.", place="Nueva York"),
        event("crisis-caribe", "1962-10-28", "Gestiones diplomáticas en la crisis del Caribe",
              "Responde al gobierno cubano y acepta una invitación para discutir una salida negociada a la crisis.",
              "https://digitallibrary.un.org/record/4000238/files/SG_1360-EN.pdf#page=1",
              "Naciones Unidas, comunicado SG/1360, carta de 28 de octubre.", place="Nueva York"),
        event("habana", "1962-10-31", "Reunión en La Habana",
              "Se reúne con el presidente Osvaldo Dorticós, Fidel Castro y otros representantes cubanos para discutir la cooperación de la ONU en la solución de la crisis.",
              "https://digitallibrary.un.org/record/4000243/files/SG_1367-EN.pdf#page=1",
              "Naciones Unidas, comunicado SG/1367 del 31 de octubre.", place="La Habana"),
        event("nombramiento", "1962-11-30", "Nombramiento como secretario general",
              "La Asamblea General confirma su nombramiento para completar un periodo ordinario.",
              UTHANT_APPOINT, "Naciones Unidas, resolución A/RES/1771 (XVII).", place="Nueva York"),
        event("pablo-vi-onu", "1965-10-04", "Recibe a Pablo VI en las Naciones Unidas",
              "Su invitación permite al pontífice dirigir un discurso a la Asamblea General en el vigésimo aniversario de la ONU.",
              UTHANT_POPE, "Santa Sede, discurso ante Naciones Unidas del 4 de octubre.", place="Nueva York"),
        event("regalos-pablo-vi", "1965-10-04", "Recepción y obsequios a la ONU",
              "En su despacho se celebra una recepción en la que Pablo VI entrega a la organización una pintura de Georges Rouault, una cruz y un anillo.",
              UTHANT_GIFTS, "Naciones Unidas, catálogo institucional de obsequios, Christ Crucified.", place="Nueva York"),
        event("telegramas-pablo-vi", "1965-10-05", "Intercambio de telegramas con Pablo VI",
              "Se publica la correspondencia de agradecimiento entre el pontífice y el secretario general por la visita.",
              UTHANT_CABLES, "Naciones Unidas, comunicado SG/SM/376 del 5 de octubre."),
        event("segundo-periodo", "1966-12-02", "Segundo mandato",
              "La Asamblea General lo designa para un segundo periodo por recomendación unánime del Consejo de Seguridad.",
              UTHANT_APPOINT, "Naciones Unidas, documentación de selección y nombramiento.", place="Nueva York"),
        event("racismo", "1967-03-21", "Primera jornada contra la discriminación racial",
              "Su mensaje se difunde por radio y televisión en la primera conmemoración internacional contra la discriminación racial.",
              "https://digitallibrary.un.org/record/860183/files/1122896-EN.pdf#page=496",
              "Naciones Unidas, Yearbook 1967, p. 485.",
              links=(("chronicle/1967-03-21/jornada-discriminacion", 1,
                  "Primera jornada mundial contra la discriminación racial"),)),
        event("cairo", "1967-05-24", "Consultas diplomáticas en El Cairo",
              "Se reúne con Gamal Abdel Nasser y Mahmoud Riad para examinar la crisis regional y la retirada de la fuerza de paz de las Naciones Unidas.",
              "https://search.archives.un.org/downloads/ag-005.pdf#page=72",
              "Archivos de las Naciones Unidas, inventario AG-005, S-0865-0001-01-00001; notas de reuniones del 24 de mayo.",
              place="El Cairo"),
        event("plan-ilpes", "1967-06-02", "Plan de trabajo para la planificación latinoamericana",
              "El secretario general figura entre quienes suscriben el plan de operaciones para la segunda etapa del ILPES.",
              "https://digitallibrary.un.org/record/860183/files/1122896-EN.pdf#page=441",
              "Naciones Unidas, Yearbook 1967, p. 430.",
              links=(("chronicle/1967-06-02/plan-instituto", 1,
                  "Ocho países acuerdan un nuevo plan de trabajo con las Naciones Unidas"),)),
        event("tlatelolco-agenda", "1967-07-11", "Solicitud de incluir Tlatelolco en la agenda de la ONU",
              "México y otras representaciones latinoamericanas dirigen al secretario general una petición para incluir el tratado regional en el temario de la Asamblea General.",
              "https://documents.un.org/doc/undoc/gen/n67/171/22/pdf/n6717122.pdf#page=1",
              "Naciones Unidas, A/6676, carta del 11 de julio; distribución posterior.", place="Nueva York",
              links=(("chronicle/1967-07-11/tlatelolco-agenda", 1,
                  "México pide llevar el Tratado de Tlatelolco a la Asamblea General"),)),
        event("guinea-mediacion", "1967-08-14", "Informe sobre gestiones en África occidental",
              "Presenta al Consejo de Seguridad un informe sobre la mediación entre Guinea y Costa de Marfil, realizada mediante su representante personal.",
              "https://digitallibrary.un.org/record/520696/files/S_8120-EN.pdf",
              "Naciones Unidas, informe del secretario general S/8120, del 14 de agosto.",
              links=(("chronicle/1967-08-14/guinea-mediacion", 1,
                  "Las gestiones por los detenidos en dos países africanos llegan al Consejo"),)),
        event("informe-desarme", "1967-10-10", "Informe sobre las consecuencias humanas y económicas de las armas nucleares",
              "Presenta a la Asamblea General un estudio de expertos que examina los costos humanos y económicos de las armas nucleares.",
              "https://digitallibrary.un.org/record/860183/files/1122896-EN.pdf#page=18",
              "Naciones Unidas, Yearbook 1967, pp. 7–9; informe A/6858.",
              links=(("chronicle/1967-10-10/informe-6858", 1,
                  "El costo humano y económico de las armas nucleares llega a la Asamblea"),)),
        event("chipre", "1967-12-22", "Prórroga de la misión de paz en Chipre",
              "El Consejo de Seguridad amplía la misión de paz tras los llamamientos del secretario general y su informe de diciembre. La decisión corresponde al Consejo.",
              "https://digitallibrary.un.org/record/90814/files/S_RES_244%281967%29-EN.pdf#page=1",
              "Naciones Unidas, resolución 244 (1967).", context=True,
              links=(("chronicle/1967-12-22/chipre-prorroga", 1,
                  "Tres meses más para la fuerza de paz en Chipre"),)),
        event("roma-pablo", "1969-04-28", "Visita a Pablo VI en Roma",
              "Es recibido por el pontífice junto con el Comité Administrativo de Coordinación y recuerda la cooperación con la Santa Sede.",
              UTHANT_ROME, "Santa Sede, discurso al secretario general del 28 de abril de 1969.",
              place="Ciudad del Vaticano"),
        event("retiro", "1971-12", "Conclusión del mandato",
              "Concluye su segundo mandato al frente de las Naciones Unidas.",
              UTHANT_APPOINT, "Naciones Unidas, periodo de servicio 1961–1971.", place="Nueva York"),
        event("fallecimiento", "1974-11-25", "Fallecimiento",
              "Muere tras una larga enfermedad, tres años después de su retiro.",
              UTHANT_BIO, "Naciones Unidas, perfil de exsecretarios generales."),
    )),

    ("carl-sagan", "Carl Sagan",
     "Astrónomo, investigador de los planetas y divulgador científico, participante en los proyectos de exploración del sistema solar y comunicación interestelar.",
     (
        event("nacimiento", "1934-11-09", "Nacimiento en Nueva York",
              "Nace Carl Edward Sagan en Brooklyn.",
              SAGAN_CV, "Biblioteca del Congreso, currículum de Carl Sagan, p. 1.", place="Nueva York"),
        event("licenciatura", "1955", "Estudios de física en Chicago",
              "Completa sus estudios universitarios de física.",
              SAGAN_BIO, "Cornell Chronicle, semblanza de 1996, formación universitaria.", place="Chicago"),
        event("maestria", "1956", "Maestría en física",
              "Obtiene la maestría en la Universidad de Chicago.",
              SAGAN_BIO, "Cornell Chronicle, semblanza de 1996.", place="Chicago"),
        event("doctorado", "1960", "Doctorado en astronomía y astrofísica",
              "Concluye el doctorado en la Universidad de Chicago.",
              SAGAN_BIO, "Cornell Chronicle, trayectoria universitaria.", place="Chicago"),
        event("venus", "1961-03", "Investigación sobre Venus",
              "Publica un trabajo científico sobre Venus.",
              "https://scixplorer.org/abs/1961Sci...133..849S/abstract",
              "Science 133, núm. 3456, The Planet Venus, registro bibliográfico."),
        event("green-bank", "1961-11-01", "Encuentro de Green Bank",
              "Participa con Frank Drake y otros investigadores en la reunión dedicada a la posible detección de inteligencia extraterrestre.",
              GREEN_BANK, "NRAO/AUI Archives, programa y lista de participantes del 1–2 de noviembre de 1961.",
              end="1961-11-02", place="Green Bank, Virginia Occidental"),
        event("mariner-2", "1962", "Exploración de Venus con Mariner 2",
              "Colabora como científico visitante del Jet Propulsion Laboratory en el programa Mariner.",
              SAGAN_NASA, "NASA Science, perfil de Carl Sagan y su participación en Mariner 2."),
        event("apollo-biologia", "1967", "Propuesta de formación biológica para Apolo",
              "Participa en la preparación de un programa de formación científica de astronautas sobre posibles materiales orgánicos lunares.",
              "https://www.loc.gov/item/cosmos000025/",
              "Biblioteca del Congreso, propuesta de formación biológica de 1967."),
        event("apollo-carta", "1967", "Correspondencia sobre formación de astronautas",
              "Charles A. Berry agradece su aportación al programa de formación y le invita a continuar colaborando.",
              "https://www.loc.gov/item/cosmos000024/",
              "Biblioteca del Congreso, carta de Charles A. Berry a Carl Sagan, año 1967."),
        event("oleary", "1967-10-05", "Un futuro colaborador en el cuerpo de astronautas",
              "Brian O’Leary, científico seleccionado por la NASA, entra al profesorado de Texas; en 1969 publicará un estudio con Sagan y Malcolm Campbell.",
              "https://www.nasa.gov/wp-content/uploads/2016/01/oleary_brian.pdf#page=1",
              "NASA, biografía y bibliografía de O’Leary; noticia de 1967 como contexto, sin afirmar colaboración en esa fecha.",
              context=True, links=(("chronicle/1967-10-05/oleary-astronomia", 1,
                  "Un astronauta se incorpora al profesorado de Texas"),)),
        event("venus-observaciones", "1967-10-27", "Observaciones astronómicas de Venus",
              "La NASA intenta observar Venus desde White Sands. La noticia ofrece contexto al trabajo de Sagan sobre el planeta; no acredita su participación.",
              "https://www.nasa.gov/wp-content/uploads/2023/04/1967.pdf#page=331",
              "NASA, Astronautics and Aeronautics, 1967, p. 320.", place="Nuevo México",
              context=True, links=(("chronicle/1967-10-27/rigel-venus", 1,
                  "Rigel se deja observar, Venus escapa al registro"),)),
        event("venus-vida", "1967-12", "¿Vida en la superficie de Venus?",
              "Examina hipótesis sobre las condiciones de la superficie y la posibilidad de vida en Venus.",
              "https://scixplorer.org/abs/1967Natur.216.1198S/abstract",
              "Nature 216, p. 1198, Life on the Surface of Venus?, registro bibliográfico."),
        event("cornell", "1968", "Universidad Cornell",
              "Ingresa al profesorado y dirige el Laboratorio de Estudios Planetarios.",
              SAGAN_ARCHIVE, "Biblioteca del Congreso, inventario de la colección Sagan/Druyan.", end="1996", place="Ithaca"),
        event("mariner-9", "1971", "Mariner 9 y Marte",
              "Participa en la investigación planetaria vinculada con Mariner 9.",
              SAGAN_NASA, "NASA Science, perfil y misiones de exploración."),
        event("pioneer-articulo", "1972-02-25", "A Message from Earth",
              "Publica con Linda Salzman Sagan y Frank Drake la explicación de la placa que acompañará a Pioneer 10.",
              PIONEER_PAPER, "Science 175, núm. 4024, 25 de febrero de 1972; registro de autores y fecha."),
        event("pioneer-10", "1972-03-02", "Lanzamiento de Pioneer 10",
              "La sonda parte llevando la placa concebida por Sagan, Drake y Linda Salzman Sagan.",
              PIONEER_10, "NASA, ficha de misión; fecha UTC de lanzamiento.", place="Florida"),
        event("arecibo", "1974-11-16", "Mensaje de Arecibo",
              "Contribuye al mensaje desarrollado por Drake y otros colaboradores, transmitido desde el observatorio puertorriqueño.",
              ARECIBO_MESSAGE, "Cornell Chronicle, conmemoración del 25.º aniversario de la transmisión.", place="Arecibo, Puerto Rico"),
        event("viking", "1976", "Exploración de Marte con Viking",
              "Participa en los proyectos científicos de las misiones Viking.",
              SAGAN_NASA, "NASA Science, perfil y participación en Viking 1 y 2."),
        event("disco-oro", "1977", "Disco de oro de Voyager",
              "Coordina el equipo responsable de seleccionar el contenido de los discos que llevarán las sondas Voyager; Drake colabora en el proyecto.",
              VOYAGER_RECORD, "NASA Science, historia del Golden Record."),
        event("voyager-2", "1977-08-20", "Lanzamiento de Voyager 2",
              "La primera de las dos sondas parte con uno de los discos de oro.",
              VOYAGER_DATES, "NASA, ficha de Voyager y fechas de lanzamiento.", place="Florida"),
        event("voyager-1", "1977-09-05", "Lanzamiento de Voyager 1",
              "Se lanza la segunda sonda con la otra copia del disco.",
              VOYAGER_DATES, "NASA, ficha de Voyager y fechas de lanzamiento.", place="Florida"),
        event("pulitzer", "1978", "Premio Pulitzer",
              "Recibe el Premio Pulitzer de no ficción por The Dragons of Eden.",
              SAGAN_BIO, "Cornell Chronicle, semblanza y reconocimiento de 1978."),
        event("sociedad-planetaria", "1980", "Fundación de The Planetary Society",
              "Funda con Bruce Murray y Louis Friedman una organización dedicada a la exploración planetaria y la divulgación.",
              "https://www.planetary.org/about/our-founders", "The Planetary Society, historia de sus fundadores."),
        event("cosmos", "1980", "Cosmos",
              "Difunde la ciencia y la exploración del universo mediante la serie televisiva y el libro Cosmos.",
              "https://olinuris.library.cornell.edu/news-events/exhibitions/past-exhibitions/parallax/sagan",
              "Cornell University Library, semblanza de Carl Sagan."),
        event("pale-blue-dot", "1990-02-14", "Fotografía de la Tierra desde Voyager 1",
              "Voyager 1 fotografía la Tierra como parte del retrato del sistema solar propuesto por Sagan y otros miembros del equipo.",
              "https://science.nasa.gov/mission/voyager/voyager-1s-pale-blue-dot/",
              "NASA Science, fecha de la imagen y antecedentes de la propuesta."),
        event("fallecimiento", "1996-12-20", "Fallecimiento",
              "Muere en Seattle después de una extensa carrera científica y de divulgación.",
              SAGAN_BIO, "Cornell Chronicle, noticia del 20 de diciembre de 1996.", place="Seattle"),
    )),
    ("frank-drake", "Frank Drake",
     "Radioastrónomo estadounidense, pionero de la búsqueda científica de inteligencia extraterrestre y de los mensajes enviados fuera de la Tierra.",
     (
        event("nacimiento", "1930-05-28", "Nacimiento",
              "Nace Frank Donald Drake, futuro radioastrónomo estadounidense.",
              DRAKE_DATES, "SETI Institute, fechas biográficas.", place="Chicago"),
        event("cornell-estudios", "1951", "Graduación en Cornell",
              "Concluye sus estudios universitarios en Cornell.",
              DRAKE_CORNELL, "Cornell Chronicle, semblanza académica de Frank Drake ’51.", place="Ithaca"),
        event("doctorado", "1958", "Doctorado en Harvard",
              "Completa el doctorado en astronomía.",
              "https://www.gb.nrao.edu/fgdocs/tatel/ozma.htm",
              "NRAO, memoria de Project Ozma y nota biográfica del autor.", place="Cambridge"),
        event("green-bank-nrao", "1958", "Investigación radioastronómica en Green Bank",
              "Se incorpora al National Radio Astronomy Observatory tras sus estudios.",
              DRAKE_BIO, "SETI Institute, semblanza de Frank Drake.", place="Green Bank, Virginia Occidental"),
        event("ozma", "1960", "Proyecto Ozma",
              "Organiza una búsqueda científica de señales de otras estrellas con el radiotelescopio de Green Bank.",
              DRAKE_CORNELL, "Cornell Chronicle, trayectoria y comienzo de Project Ozma en 1960.",
              place="Green Bank, Virginia Occidental"),
        event("green-bank", "1961-11-01", "Reunión sobre inteligencia extraterrestre",
              "Organiza la reunión sobre la detección de inteligencia extraterrestre en la que presenta su ecuación; Carl Sagan participa entre los invitados.",
              GREEN_BANK, "NRAO/AUI Archives, programa y documentación de la reunión del 1–2 de noviembre.",
              end="1961-11-02", place="Green Bank, Virginia Occidental"),
        event("jpl", "1963", "Jet Propulsion Laboratory",
              "Deja el NRAO para incorporarse al laboratorio de Pasadena.",
              DRAKE_NRAO, "NRAO eNews, trayectoria profesional de Drake.", place="Pasadena"),
        event("cornell", "1964", "Docencia e investigación en Cornell",
              "Se incorpora al profesorado de astronomía de Cornell University.",
              DRAKE_CV, "SETI Institute, currículum de Frank Drake, cargos académicos.", end="1984", place="Ithaca"),
        event("arecibo-direccion", "1966", "Dirección del Observatorio de Arecibo",
              "Asume la dirección del observatorio de Cornell en Puerto Rico.",
              DRAKE_NRAO, "NRAO eNews, designación en 1966.", place="Arecibo, Puerto Rico"),
        event("cuasar", "1967-01-23", "Investigación contemporánea de cuásares",
              "Allan Sandage comunica resultados sobre un cuásar en Nueva York. Se incluye como contexto del estudio de las fuentes de radio extragalácticas, sin afirmar que Drake asistiera.",
              "https://www.nasa.gov/wp-content/uploads/2023/04/1967.pdf#page=27",
              "NASA, Astronautics and Aeronautics, 1967, p. 16.", context=True, place="Nueva York",
              links=(("chronicle/1967-01-23/sandage-simposio", 1,
                  "Un cuásar multiplicó por veinte su brillo"),)),
        event("radiofuentes", "1967-09-30", "Investigación sobre fuentes de radio intensas",
              "Publica con M. Simon un estudio que propone una secuencia evolutiva para fuentes de radio extragalácticas.",
              "https://www.nature.com/articles/2151457a0",
              "Nature 215, An Evolutionary Sequence for Strong Radio Sources, 30 de septiembre de 1967."),
        event("naic", "1970", "Dirección del centro nacional de astronomía",
              "Dirige el National Astronomy and Ionosphere Center durante el periodo 1970–1981.",
              "https://www.seti.org/people/frank-drake/", "SETI Institute, cargos y periodos.", end="1981"),
        event("pioneer-articulo", "1972-02-25", "A Message from Earth",
              "Publica con Carl Sagan y Linda Salzman Sagan el diseño del mensaje destinado a Pioneer 10.",
              PIONEER_PAPER, "Science 175, núm. 4024, 25 de febrero de 1972; registro de autores y fecha."),
        event("pioneer-10", "1972-03-02", "Lanzamiento de Pioneer 10",
              "La sonda parte con la placa diseñada por Drake y los Sagan.",
              PIONEER_10, "NASA, ficha de misión; fecha UTC de lanzamiento.", place="Florida"),
        event("arecibo", "1974-11-16", "Mensaje de Arecibo",
              "Desarrolla con aportaciones de Carl Sagan y otros colaboradores el mensaje transmitido desde el observatorio en Puerto Rico.",
              ARECIBO_MESSAGE, "Cornell Chronicle, conmemoración del 25.º aniversario.", place="Arecibo, Puerto Rico"),
        event("disco-oro", "1977", "Colaboración en el disco de oro de Voyager",
              "Colabora con Sagan y el equipo de Voyager; propone un soporte capaz de transmitir imágenes y sonidos.",
              VOYAGER_RECORD, "NASA Science, historia del Golden Record y aportación de Drake."),
        event("voyager-2", "1977-08-20", "Lanzamiento de Voyager 2",
              "La sonda parte con el primer disco de oro.",
              VOYAGER_DATES, "NASA, fechas de lanzamiento.", place="Florida"),
        event("voyager-1", "1977-09-05", "Lanzamiento de Voyager 1",
              "La segunda sonda lleva la otra copia del disco.",
              VOYAGER_DATES, "NASA, fechas de lanzamiento.", place="Florida"),
        event("santa-cruz", "1984", "Universidad de California en Santa Cruz y SETI",
              "Se incorpora a la Universidad de California en Santa Cruz y participa en la dirección del recién fundado instituto SETI.",
              DRAKE_NRAO, "NRAO eNews, trayectoria posterior a Cornell.", place="Santa Cruz"),
        event("libro", "1992", "Is Anyone Out There?",
              "Publica con Dava Sobel un libro sobre la búsqueda de inteligencia extraterrestre.",
              DRAKE_BIO, "SETI Institute, semblanza y bibliografía de Drake."),
        event("centro-sagan", "2004", "Dirección del Carl Sagan Center",
              "Dirige el centro dedicado a investigar la vida en el universo en el SETI Institute.",
              DRAKE_CV, "SETI Institute, currículum, dirección desde 2004."),
        event("fallecimiento", "2022-09-02", "Fallecimiento",
              "Muere a los 92 años, tras décadas de trabajo radioastronómico.",
              DRAKE_DATES, "SETI Institute, fechas biográficas."),
    )),
)


@transaction.atomic
def seed_bitacoras():
    """Insert reviewed identities once; do not overwrite an editor's corrections."""
    pending = []
    for slug, name, summary, facts in BITACORAS:
        log, _ = Bitacora.objects.get_or_create(slug=slug, defaults=dict(name=name, summary=summary, published=True))
        for key, content, url, links in facts:
            if BitacoraEditReceipt.objects.filter(bitacora_slug=slug, entry_slug=key).exists():
                continue
            source, _ = Source.objects.get_or_create(url=url)
            entry, _ = BitacoraEntry.objects.get_or_create(bitacora=log, slug=key,
                                                           defaults={**content, "source": source})
            # Do not append new seed relationships to a manually changed claim.
            if any(getattr(entry, name) != value for name, value in content.items()) or entry.source_id != source.pk:
                continue
            for seed, number, title in links:
                rev = Revision.objects.filter(article__seed=seed, article__campaign__isnull=True,
                    article__original__isnull=True, number=number, title=title, review__isnull=False).first()
                if not rev:
                    pending.append((slug, key, seed, number))
                    continue
                BitacoraArticle.objects.get_or_create(entry=entry, revision=rev)
    return pending


def published_entries():
    return BitacoraEntry.objects.filter(published=True, bitacora__published=True,
                                        source__url__startswith="https://").select_related("source", "bitacora")


def current_links():
    """No private, unpublished or superseded article revision can escape."""
    return BitacoraArticle.objects.filter(
        entry__in=published_entries().values("pk"),
        revision__in=public_revisions().values("pk"),
    ).select_related("entry__bitacora", "revision__article")


def article_url(revision):
    article = revision.article
    day = article.edition_id
    return reverse("annual-day", args=(day.strftime("%m"), day.strftime("%d"))) + "#" + anchor(article.seed, article.pk)


def reader_complete():
    # An incomplete database uses a bundled newspaper and cannot attest that
    # a link still points at its exact current reviewed revision.
    return public_revisions().values("article__edition_id").distinct().count() == 365


def entries_for(log):
    relations = current_links() if reader_complete() else BitacoraArticle.objects.none()
    items = published_entries().filter(bitacora=log).prefetch_related(
        Prefetch("article_links", queryset=relations.order_by("revision__article__edition_id", "pk"),
                 to_attr="visible_articles"))
    for entry in items:
        entry.links = [{"title": link.revision.title, "date": link.revision.article.edition_id,
                        "url": article_url(link.revision)} for link in entry.visible_articles]
    return items


def links_for_reader():
    """Reader uses exact article anchors, never a character-name text search."""
    if not reader_complete():
        return {}
    links = {}
    for relation in current_links().order_by("entry__bitacora__name", "entry__start", "entry__slug"):
        article = relation.revision.article
        entry = relation.entry
        links.setdefault(anchor(article.seed, article.pk), []).append({
            "name": entry.bitacora.name, "title": relation.revision.title,
            "url": reverse("annual-bitacora", args=(entry.bitacora.slug,)) + "#" + entry.slug,
        })
    return links
