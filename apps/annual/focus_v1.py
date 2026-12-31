"""Frozen first location review. Referenced by migration 0004 and the seed."""

from hashlib import sha256

# Canonical name, Natural Earth NAME, city latitude and longitude to 0.01°.
CITIES = {
    "los-angeles": ("Los Ángeles, California", "Los Angeles", "34.05", "-118.23"),
    "tijuana": ("Tijuana, Baja California", "Tijuana", "32.50", "-117.08"),
    "monterrey": ("Monterrey, Nuevo León", "Monterrey", "25.67", "-100.33"),
    "mexico": ("Ciudad de México", "Mexico City", "19.44", "-99.13"),
    "guadalajara": ("Guadalajara, Jalisco", "Guadalajara", "20.67", "-103.33"),
    "acapulco": ("Acapulco, Guerrero", "Acapulco", "16.85", "-99.92"),
    "houston": ("Houston, Texas", "Houston", "29.74", "-95.35"),
    "orleans": ("Nueva Orleans, Luisiana", "New Orleans", "29.97", "-90.09"),
    "habana": ("La Habana, Cuba", "Havana", "23.13", "-82.37"),
    "kingston": ("Kingston, Jamaica", "Kingston", "17.98", "-76.77"),
    "londres": ("Londres, Reino Unido", "London", "51.50", "-0.12"),
}

# Seed, version, place, title and body checks prevent transfer to corrections.
REVIEWED = {
    "862/1967-01-15/0": ("los-angeles", 1, "Los Ángeles",
        "dba652de83e3821203952c54d0e8ab3ac74bccbb18f4b6e0474d5f2ca36552c5"),
    "862/1967-04-12/0": ("los-angeles", 1, "Los Ángeles",
        "85bf22990bcafe359ba8ca496e50e17514b6db667b1b4e55d5c27460a385be20"),
    "862/1967-02-27/0": ("tijuana", 1, "Tijuana",
        "c63f597a58efdeaa702a50100b643c5082f8c2adebea7862067f596f40042d96"),
    "862/1967-09-25/0": ("tijuana", 1, "Tijuana",
        "848028f022e94bb58652e8e6d6f041352deedb84bc67dc90d8549ef513569388"),
    "862/1967-10-07/0": ("tijuana", 1, "Tijuana",
        "e2c9163ec5fa9152f9c296d90c77d977667dde9ee0a6ec48c94a63ab930f23e1"),
    "chronicle/1967-01-09": ("monterrey", 1, "Monterrey",
        "3fa1ee83326dc2cf8a0451057a410886eaa727e758a9b6b03a498a4467dfdc48"),
    "chronicle/1967-02-23": ("monterrey", 1, "Monterrey",
        "75b22c6c1fc6e78b90c277295c6c1adff955ba0e046b138be35da2da31f3f110"),
    "chronicle/1967-04-15": ("monterrey", 1, "Monterrey",
        "db2e3e4a4234e633b87185d2803c6bd3af7c3407a968a726423d5e00d4d77ef8"),
    "chronicle/1967-07-06/estrellas": ("monterrey", 1, "Monterrey",
        "c3f5e0d85826bd140906742ec1c9868dbb3445edecfd66efbcad0dc9c907cc1c"),
    "chronicle/1967-10-28/rayados-pachuca": ("monterrey", 1, "Monterrey",
        "0a8aaba384b8bd31ecd96a8fad30c48b84fe3553484eaf0bda8db3ab9f70e7ea"),
    "862/1967-04-29/1": ("mexico", 1, "Ciudad de México",
        "2e5a2c63ea41742af379f88e180c6b148bc2cc50b43d689953b9587a9471e8ab"),
    "862/1967-06-19/0": ("mexico", 1, "Ciudad de México",
        "ad601bead3a9445f8df639a9f91169511c0b55dd6d637241aa17d2fd217524a4"),
    "862/1967-12-15/0": ("mexico", 1, "Ciudad de México",
        "79af79dbd9c9f692ff1b26ecdafda50f385b2009e2a528d2bba0c6fa7fe2dd34"),
    "862/1967-12-15/1": ("mexico", 1, "Ciudad de México",
        "26282d26f4eb4690e87e9db9edc7482c25eb7f040422a831689c05ecec56aee0"),
    "chronicle/1967-09-29": ("guadalajara", 1, "Guadalajara",
        "13487c9a6c0b341f344147b06c26c28c54aa2289f561f4623f83046304b5ed0b"),
    "862/1967-08-20/1": ("acapulco", 1, "Acapulco",
        "0514ebf0bf28c3a7ff1ffcd269f8066855bf6ab447b3b03372fd96a171e6fb4d"),
    "chronicle/1967-11-25": ("acapulco", 1, "Acapulco",
        "9cc4dd96af31c46a1a13904834ed1fc298a2e2f5313841a591473cf675ac3414"),
    "chronicle/1967-04-05/santo-acapulco": ("acapulco", 1, "Acapulco, Guerrero",
        "8b353d608e47bc01428a81f2f2a994cb76a726fa20ac769093fb8667d9156e39"),
    "chronicle/1967-04-27/morgan-triple": ("houston", 1, "Houston, Texas",
        "1c7e0ea3d6b3932f4c0a50d75aabfac48e275c41cab4f6f659b56908e346d547"),
    "chronicle/1967-05-09/dierker-raymond": ("houston", 1, "Houston, Texas",
        "a6cdae112a041f73ecef78537a6662784c3059c8557c064c099537d2194688fe"),
    "chronicle/1967-05-31/giusti-mets": ("houston", 1, "Houston, Texas",
        "0686000894d16901dba9195b0e3c9a92f94cfa2ab69b58f77ad07413e59b1c44"),
    "chronicle/1967-06-17/mathews-bravos": ("houston", 1, "Houston, Texas",
        "6f337efb5ab920f2ebfc3e28a4563cb571805464114e322ede29aeb56de988ef"),
    "chronicle/1967-08-16/singer-houston": ("houston", 1, "Houston, Texas",
        "cb5f58c3b02a0d2a346242b57d7e483422bf7da2e42019746343be3c78c0d030"),
    "chronicle/1967-08-21/houston-san-luis": ("houston", 1, "Houston, Texas",
        "fef05c9ffd6bc201430658503648955c664fc2bc7cd1df3a91e86ccc5a877580"),
    "chronicle/1967-09-11/astros-cachorros": ("houston", 1, "Houston, Texas",
        "7ab044141d638482ba5e2e5318d040df6e388b616a524f31638dcab58e74917e"),
    "chronicle/1967-04-26/romano-brock": ("houston", 1, "Houston, Texas",
        "a870569d61e1152a092d5e05b870043af8e188bac7f871474ff8bae4a428a97c"),
    "862/1967-12-20/0": ("orleans", 1, "Nueva Orleans",
        "a34ddaf934d18345223d34336662639d0cba9ebfdf668523efdcce19acac3830"),
    "862/1967-07-17/0": ("habana", 1, "La Habana",
        "6d762ff01cbd86b6f375db80e2ce1a0efe9e496ddbe43f6cccc89bbe785ca38a"),
    "chronicle/1967-01-13/trinidad-antillas": ("kingston", 1, "Kingston",
        "57ab857fded8b8673e601761e80654c663fa164f20490f93030f3906e86757a4"),
    "862/1967-01-14/0": ("londres", 1, "Londres",
        "b5185233c3a160d8f612e740a3ec5f83de9034a6cb1f36c4ddc96a78b6f443a9"),
}


def reviewed(seed, number, place, title, body):
    """Resolve only an exact item on the first review sheet."""
    record = REVIEWED.get(seed)
    if not record or record[1:3] != (number, place):
        return None
    if sha256((title + "\n" + body).encode()).hexdigest() != record[3]:
        return None
    canonical, name, lat, lon = CITIES[record[0]]
    return dict(canonical=canonical, precision="city", latitude=lat, longitude=lon,
                provenance=f"Natural Earth 50m Populated Places Simple 5.1.2 · {name}")


def backfill(registry, alias="default"):
    """Add reviewed metadata once, without editing any revision or override."""
    from django.db.models import F

    revision = registry.get_model("annual", "Revision")
    focus = registry.get_model("annual", "NewsFocus")
    rows = revision._base_manager.using(alias).filter(
        article__seed__in=REVIEWED, number=F("article__published"),
        article__campaign__isnull=True, article__original__isnull=True,
        review__isnull=False, review__reviewer__isnull=True, author__isnull=True,
        focus__isnull=True,
    ).select_related("article", "place")
    additions = []
    for row in rows:
        seed = row.article.seed
        data = reviewed(seed, row.number, row.place.name, row.title, row.body)
        if data and seed.split("/")[1] == row.article.edition_id.isoformat():
            additions.append(focus(revision_id=row.pk, **data))
    focus._base_manager.using(alias).bulk_create(additions)


def migrate(registry, schema_editor):
    backfill(registry, schema_editor.connection.alias)
