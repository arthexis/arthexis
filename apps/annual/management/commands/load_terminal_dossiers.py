"""Import an explicitly supplied private fiction catalogue, never bundled in source."""
import json
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.annual.models import Bitacora, TerminalAbility, TerminalDossier


def load_manifest(path):
    try:
        with Path(path).open("rb") as stream:
            raw = stream.read(1_000_001)
        if len(raw) > 1_000_000:
            raise ValueError
        data = json.loads(raw)
    except (OSError, UnicodeError, ValueError) as exc:
        raise CommandError("No se pudo leer un manifiesto privado válido.") from exc
    if not isinstance(data, dict) or set(data) != {"version", "dossiers"} or data["version"] != 1:
        raise CommandError("Formato de manifiesto no reconocido.")
    if not isinstance(data["dossiers"], list) or not 1 <= len(data["dossiers"]) <= 500:
        raise CommandError("Cantidad de expedientes no válida.")
    return data["dossiers"]


def clean_text(value, size):
    if not isinstance(value, str) or not value.strip() or len(value) > size:
        raise ValueError
    return value.strip()


@transaction.atomic
def import_manifest(rows, *, apply, publish):
    seen = set()
    created = unchanged = abilities = 0
    for row in rows:
        try:
            if not isinstance(row, dict) or set(row) != {"bitacora", "restriction", "abilities"}:
                raise ValueError
            slug = clean_text(row["bitacora"], 80)
            if slug in seen:
                raise ValueError
            seen.add(slug)
            restriction = clean_text(row["restriction"], 2000)
            if not isinstance(row["abilities"], list) or not 1 <= len(row["abilities"]) <= 40:
                raise ValueError
            log = Bitacora.objects.get(slug=slug)
            dossier = TerminalDossier.objects.filter(bitacora=log).first()
            desired = TerminalDossier(bitacora=log, restriction=restriction, published=publish)
            desired.clean_fields()
            values = []
            names = set()
            slots = set()
            for item in row["abilities"]:
                if not isinstance(item, dict) or set(item) != {"name", "description", "siddhi", "level"}:
                    raise ValueError
                name = clean_text(item["name"], 180)
                description = clean_text(item["description"], 2000)
                code, level = item["siddhi"], item["level"]
                if (not isinstance(code, str) or code not in dict(TerminalAbility.CLASSIFICATIONS)
                        or type(level) is not int or not 1 <= level <= 5 or name in names
                        or (code, level) in slots):
                    raise ValueError
                names.add(name)
                slots.add((code, level))
                values.append(dict(name=name, description=description, siddhi=code, level=level))
            if dossier:
                actual = list(dossier.abilities.values("name", "description", "siddhi", "level"))
                key = lambda item: (item["siddhi"], item["level"], item["name"])
                if dossier.restriction != restriction or sorted(actual, key=key) != sorted(values, key=key):
                    raise CommandError("El manifiesto difiere de un expediente existente; no se sobreescribirá.")
                if publish and not dossier.published and apply:
                    dossier.published = True
                    dossier.save()
                unchanged += 1
            else:
                if apply:
                    desired.save()
                    for value in values:
                        TerminalAbility.objects.create(dossier=desired, **value)
                created += 1
            abilities += len(values)
        except (ValueError, ValidationError, Bitacora.DoesNotExist) as exc:
            raise CommandError("Expediente inválido o bitácora inexistente; no se guardaron cambios.") from exc
    return created, unchanged, abilities


class Command(BaseCommand):
    help = "Validar o importar expedientes de Terminal desde un manifiesto privado explícito."

    def add_arguments(self, parser):
        parser.add_argument("manifest")
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--publish", action="store_true", help="Autorizar visibilidad solo a lectores autenticados.")

    def handle(self, *args, **options):
        counts = import_manifest(load_manifest(options["manifest"]), apply=options["apply"], publish=options["publish"])
        mode = "Aplicado" if options["apply"] else "Vista previa (sin escrituras)"
        self.stdout.write(f"{mode}: {counts[0]} expedientes nuevos, {counts[1]} existentes, {counts[2]} habilidades.")
