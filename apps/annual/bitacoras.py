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
        event("no-proliferacion", "1968", "Negociaciones de no proliferación",
              "Después del acuerdo latinoamericano, continúa el trabajo en las negociaciones multilaterales de no proliferación.",
              NOBEL, "Instituto Nobel Noruego, trayectoria del laureado de 1982."),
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
