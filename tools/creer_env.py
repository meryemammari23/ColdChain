r"""
Crée (ou complète) le fichier .env du projet, sans rien afficher de secret.

    python tools\creer_env.py
    python tools\creer_env.py C:\Users\EMI\Desktop\Projet_IOT\projet\settings.py

- Part de .env.example (ou du .env existant, dont les valeurs sont conservées).
- Si l'ancien settings.py (Projet_IOT) est donné, récupère Gmail, Telegram et ntfy.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
env_path, example = ROOT / ".env", ROOT / ".env.example"


def parse(text):
    out = {}
    for line in text.splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


lines = example.read_text(encoding="utf-8").splitlines()
values = parse(env_path.read_text(encoding="utf-8")) if env_path.exists() else {}

if len(sys.argv) > 1:
    old = Path(sys.argv[1])
    if old.exists():
        src = old.read_text(encoding="utf-8")
        found = {
            "EMAIL_HOST_USER": r'"username"\s*:\s*"([^"]+)"',
            "EMAIL_HOST_PASSWORD": r'"password"\s*:\s*"([^"]+)"',
            "TELEGRAM_TOKEN": r'TELEGRAM_TOKEN\s*=\s*"([^"]+)"',
            "TELEGRAM_CHAT_ID": r'TELEGRAM_CHAT_ID\s*=\s*"([^"]+)"',
            "NTFY_TOPIC": r'NTFY_TOPIC\s*=\s*"([^"]+)"',
        }
        for key, pat in found.items():
            m = re.search(pat, src)
            if m and not values.get(key):
                values[key] = m.group(1)
        if values.get("EMAIL_HOST_USER") and not values.get("ALERT_EMAIL_TO"):
            values["ALERT_EMAIL_TO"] = values["EMAIL_HOST_USER"]
        print("Paramètres récupérés depuis", old)
    else:
        print("Ancien settings.py introuvable :", old, "(on continue sans)")

# canaux personnels par défaut : l'opérateur 1 utilise les canaux communs
for op_key, common in (("OP1_TELEGRAM_CHAT_ID", "TELEGRAM_CHAT_ID"), ("OP1_NTFY_TOPIC", "NTFY_TOPIC")):
    if not values.get(op_key):
        values[op_key] = values.get(common, "")

out = []
for line in lines:
    if "=" in line and not line.lstrip().startswith("#"):
        k = line.split("=", 1)[0].strip()
        if values.get(k):
            line = f"{k}={values[k]}"
    out.append(line)
env_path.write_text("\n".join(out) + "\n", encoding="utf-8")
ok = [k for k in ("EMAIL_HOST_USER", "EMAIL_HOST_PASSWORD", "TELEGRAM_TOKEN", "TELEGRAM_CHAT_ID", "NTFY_TOPIC")
      if values.get(k)]
print(".env écrit :", env_path)
print("Canaux configurés :", ", ".join(ok) if ok else "aucun (alertes désactivées)")
