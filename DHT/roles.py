"""
Rôles et responsabilités
========================
- Technicien  : intervient sur place -> valide le niveau 1 (accusé + action menée)
- Responsable : supervise -> valide les niveaux 2 et 3 (escalade) et SIGNE la clôture
                du dossier d'incident (décision sur les produits)
- Administrateur (superuser) : tous les droits
- Compte sans rôle : consultation seule (ex. compte de démonstration pour le jury)
"""
TECH = "Technicien"
RESP = "Responsable"

# niveau d'escalade -> rôle autorisé à valider
LEVEL_ROLE = {1: TECH, 2: RESP, 3: RESP}


def role_of(user):
    if not user or not user.is_authenticated:
        return None
    if user.is_superuser:
        return "Administrateur"
    names = set(user.groups.values_list("name", flat=True))
    if RESP in names:
        return RESP
    if TECH in names:
        return TECH
    return "Lecteur"


def can_validate(user, level):
    r = role_of(user)
    return r == "Administrateur" or r == LEVEL_ROLE.get(level)


def can_sign(user):
    return role_of(user) in ("Administrateur", RESP)


def display_name(user):
    if not user:
        return "-"
    return user.get_full_name() or user.username
