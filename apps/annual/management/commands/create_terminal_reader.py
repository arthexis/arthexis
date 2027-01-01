"""Explicit local provisioning of a reader account, never a web signup."""
import sys
from getpass import getpass

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction


class Command(BaseCommand):
    help = "Crear una cuenta ordinaria de lector de Terminal mediante entrada interactiva local."

    def add_arguments(self, parser):
        parser.add_argument("username")

    def handle(self, *args, **options):
        User = get_user_model()
        username = User.normalize_username(options["username"]).strip()
        if not username or len(username) > User._meta.get_field(User.USERNAME_FIELD).max_length:
            raise CommandError("Nombre de usuario no válido.")
        if User.objects.filter(username__iexact=username).exists():
            raise CommandError("La cuenta ya existe. No se modifica.")
        if not sys.stdin.isatty():
            raise CommandError("Se requiere una terminal interactiva para la contraseña.")
        password = getpass("Contraseña: ")
        repeated = getpass("Repetir contraseña: ")
        if password != repeated or len(password) < 12:
            raise CommandError("Las contraseñas deben coincidir y tener al menos 12 caracteres.")
        user = User(username=username, is_active=True, is_staff=False, is_superuser=False)
        try:
            validate_password(password, user=user)
            user.set_password(password)
            user.full_clean()
            with transaction.atomic():
                user.save(force_insert=True)
        except (ValidationError, IntegrityError) as exc:
            raise CommandError("No se pudo crear la cuenta de lector.") from exc
        self.stdout.write("Cuenta autenticada de lector creada, sin privilegios administrativos.")
