"""
Crée les groupes Technicien / Responsable et, si demandé, les comptes du binôme.

    python manage.py init_roles
    python manage.py init_roles --tech meryem --tech-name "Meryem AMMARI" \
                                --resp ayman  --resp-name "Ayman Bouama" \
                                --tech-email moi@gmail.com --resp-email ayman@gmail.com
    python manage.py init_roles --viewer jury     # compte consultation seule (pour le prof)

Le mot de passe de chaque nouveau compte est demandé au clavier (rien n'est écrit dans le code).
"""
from getpass import getpass

from django.contrib.auth.models import Group, User
from django.core.management.base import BaseCommand

from DHT.roles import RESP, TECH


class Command(BaseCommand):
    help = "Crée les rôles Technicien / Responsable et les comptes du binôme"

    def add_arguments(self, parser):
        parser.add_argument("--tech", help="nom d'utilisateur du technicien")
        parser.add_argument("--tech-name", default="")
        parser.add_argument("--tech-email", default="")
        parser.add_argument("--resp", help="nom d'utilisateur du responsable")
        parser.add_argument("--resp-name", default="")
        parser.add_argument("--resp-email", default="")
        parser.add_argument("--viewer", help="compte consultation seule (jury)")

    def _user(self, username, full_name, group, email=""):
        user, created = User.objects.get_or_create(username=username)
        if full_name:
            parts = full_name.split(" ", 1)
            user.first_name, user.last_name = parts[0], (parts[1] if len(parts) > 1 else "")
        if email:
            user.email = email
        if created or not user.has_usable_password():
            while True:
                pw = getpass(f"Mot de passe pour {username} : ")
                if pw and pw == getpass("Confirmer : "):
                    break
                self.stderr.write("Les mots de passe ne correspondent pas, recommencez.")
            user.set_password(pw)
        user.save()
        user.groups.clear()
        if group:
            user.groups.add(group)
        state = "créé" if created else "mis à jour"
        self.stdout.write(self.style.SUCCESS(
            f"Compte {username} {state} – rôle : {group.name if group else 'Lecteur'}"))

    def handle(self, *args, **o):
        tech, _ = Group.objects.get_or_create(name=TECH)
        resp, _ = Group.objects.get_or_create(name=RESP)
        self.stdout.write(self.style.SUCCESS("Groupes Technicien et Responsable prêts."))
        if o["tech"]:
            self._user(o["tech"], o["tech_name"], tech, o["tech_email"])
        if o["resp"]:
            self._user(o["resp"], o["resp_name"], resp, o["resp_email"])
        if o["viewer"]:
            self._user(o["viewer"], "", None)
