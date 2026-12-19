# ❄️ Cold Chain – Supervision Température & Humidité (DHT11)

Projet IoT GI5 : supervision d'une chaîne du froid (plage autorisée **2–8 °C**) avec un ESP8266 + DHT11,
une application Django (API REST + dashboard), la gestion des incidents par opérateurs,
des alertes multicanal et une **partie Intelligence Artificielle**.

---

## 0. Nouveautés de la version 2

| Nouveauté | Détail |
|---|---|
| **Nouvelle interface** | Menu latéral, bandeau d'état coloré (conforme / risque IA / incident / capteur muet), jauge 2–8 °C, page **Architecture** avec schéma |
| **Graphique clair** | Axe temporel réel, fenêtre 15 min / 1 h / 6 h / 24 h, **courbe coupée** quand il manque des mesures (> 2 min), zone verte = plage autorisée, tendance IA en violet |
| **Comptes et responsabilités** | Connexion obligatoire. **Technicien** : valide le niveau 1. **Responsable** : valide les niveaux 2–3 et **signe la clôture** du dossier (produits conformes / sous surveillance / à détruire). Chaque validation enregistre *qui* a signé et *quand*. |
| **IA – Assistant conversationnel** | Questions en langage naturel sur les données (« Combien d'incidents cette semaine ? »). LLM (Gemini/Groq) si une clé est configurée, sinon moteur local. |
| **IA – Alerte prédictive** | Envoyée au technicien si un dépassement est prévu dans moins de 15 min (max 1 toutes les 10 min) |

### Créer les comptes (une seule fois, après `migrate`)

```powershell
python manage.py migrate
python manage.py init_roles --tech meryem --tech-name "Meryem AMMARI" --resp ayman --resp-name "Ayman Bouama"
python manage.py init_roles --viewer jury        # compte consultation seule pour le professeur
```
Le mot de passe de chaque compte est demandé au clavier. Le superutilisateur `admin` garde tous les droits.

| URL ajoutée | Rôle |
|---|---|
| `/login/`, `/logout/` | Connexion / déconnexion |
| `/architecture/` | Schéma du système |
| `POST /incident/<id>/sign/` | Signature du responsable |
| `POST /ai/chat/` | Assistant IA |
| `GET /api/?minutes=60` | Mesures sur une fenêtre de temps |

L'API de l'ESP8266 (`POST /api/post`) reste accessible sans connexion (protégée par `API_KEY` si définie).

---

## 1. Architecture

```
 ┌──────────────┐  HTTP POST JSON {"temp","hum"}   ┌──────────────────────────────────────────┐
 │ ESP8266      │ ───────────────────────────────▶ │ Django (local ou PythonAnywhere)          │
 │ + DHT11      │        /api/post                 │                                          │
 └──────────────┘                                  │  services.ingest_measure()               │
        │  (variante locale)                       │   ├─ enregistre la mesure (SQLite)        │
        │  MQTT sensors/+/dht11                    │   ├─ ouvre / met à jour / ferme l'incident│
        ▼                                          │   └─ alertes email · Telegram · ntfy      │
 ┌──────────────┐  mqtt_subscriber ───────────────▶│                                          │
 │ Mosquitto    │◀── LED ON/OFF (devices/.../led)──│  ai.py : prédiction · anomalies · rapport │
 └──────────────┘                                  │  Dashboard HTML/JS · Archives · Admin     │
                                                   └──────────────────────────────────────────┘
```

Les deux voies d'entrée (HTTP et MQTT) appellent **la même fonction** `ingest_measure()` :
le comportement (incidents, alertes) est identique quel que soit le protocole.

## 2. Fonctionnalités

| Étape | Fonctionnalité | Où |
|---|---|---|
| TP1 | Réception des mesures ESP8266 par API REST (`POST /api/post` → **201**) | `api.py` |
| TP MQTT | Subscriber MQTT + commande LED (local, optionnel) | `management/commands/mqtt_subscriber.py`, `POST /led/` |
| Étape 1 | Détection d'incident (T < 2 ou T > 8), compteur, affichage des opérateurs (>0, >3, >6) | `services.py`, dashboard |
| Étape 2 | Accusé de réception + commentaire + Valider ; brouillon conservé (localStorage) | dashboard |
| Étape 3 | Modèle `Incident` en base (début, fin, compteur, T max/min, opérateurs) | `models.py` |
| Étape 4 | Archive `/incident/archive/` + page détails | templates |
| Bonus | Alertes email / Telegram / ntfy à chaque palier d'escalade et à la fin de l'incident | `alerts.py` |
| **IA A** | **Alerte prédictive** : régression linéaire → tendance, prévision +10/+30 min, temps avant dépassement, niveau de risque | `ai.py` → `GET /ai/prediction/` |
| **IA B** | **Détection d'anomalies capteur** : z-score (valeur aberrante), saut brutal, capteur muet | `ai.py` |
| **IA C** | **Rapport d'incident** généré par LLM (Gemini ou Groq) avec repli sur un système expert local | `ai.py` → `POST /incident/<id>/report/` |
| Prod | Configuration par `.env`, clé API pour l'ESP, fichiers statiques, prêt pour PythonAnywhere | `settings.py` |

### Détail de la partie IA (à expliquer à l'oral)

- **Prédiction** : sur les 20 dernières mesures, on ajuste `T(t) = a·t + b` par moindres carrés.
  `a` = tendance en °C/min ; `R²` = qualité de l'ajustement. Si la tendance est significative
  (R² ≥ 0,5 et variation ≥ 0,5 °C), on calcule le temps avant d'atteindre 8 °C (ou 2 °C) :
  `t = (seuil − T_actuelle) / a`. Risque **Élevé** si < 15 min, **Moyen** si < 60 min.
  Intérêt : prévenir l'opérateur **avant** la rupture de la chaîne du froid.
- **Anomalies** : z-score `(x − moyenne) / écart-type` de la dernière mesure (|z| > 3 → valeur
  aberrante), saut > 5 °C entre deux mesures, aucune mesure depuis 2 min → capteur muet.
  Intérêt : distinguer une vraie panne de froid d'un capteur défaillant.
- **Rapport IA** : les faits de l'incident (durée, T max/min, compteur, commentaires des opérateurs)
  sont envoyés à un LLM avec un prompt d'expert qualité ; sans clé API ou sans Internet,
  un **système expert à base de règles** produit le rapport → la démo ne plante jamais.

## 3. URLs

| URL | Rôle |
|---|---|
| `/` | Dashboard (mesures, incident + opérateurs, IA, LED si MQTT) |
| `/graph_temp/`, `/graph_hum/` | Historiques |
| `/incident/archive/`, `/incident/<id>/` | Archives + détail + rapport IA |
| `POST /api/post` | Réception ESP8266 `{"temp": 5.2, "hum": 60}` (accepte aussi `temperature`/`humidity`) |
| `GET /api/?limit=200` | Mesures JSON `{"data": [...]}` |
| `GET /latest/` | Dernière mesure |
| `GET /incident/status/`, `POST /incident/update/` | Incident courant / validation opérateur |
| `GET /ai/prediction/` | Prédiction IA + anomalies |
| `POST /incident/<id>/report/` | Génère le rapport IA |
| `POST /led/` | `{"state": "ON"}` → MQTT (si `MQTT_ENABLED=1`) |
| `/admin/` | Administration Django |

---

## 4. Démarrage en local (Windows + PyCharm)

1. Extraire le ZIP, par ex. dans `C:\Users\EMI\Desktop\ColdChain_Final`, et l'ouvrir dans PyCharm
   (File → Open → dossier qui contient `manage.py`).
2. Dans le terminal PyCharm :
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   copy .env.example .env
   python manage.py migrate
   python manage.py createsuperuser
   python manage.py runserver 0.0.0.0:8000
   ```
3. Ouvrir **http://127.0.0.1:8000/**
4. Générer des données sans carte (2ᵉ terminal, venv activé) :
   ```powershell
   python manage.py simulate
   ```
   → scénario normal → dérive → **incident** → retour à la normale (une mesure toutes les 5 s).
   Regarder le dashboard : prédiction IA, apparition des opérateurs, puis archive + rapport.
5. Avec l'ESP8266 en local : `arduino/esp8266_http/esp8266_http.ino`,
   `SERVER_URL = "http://IP_DU_PC:8000/api/post"` (IP via `ipconfig`, même Wi-Fi 2,4 GHz).

### Activer les options (fichier `.env`)

| Option | Variables |
|---|---|
| Email Gmail | `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` (mot de passe d'application), `ALERT_EMAIL_TO` |
| Telegram | `TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID` |
| ntfy | `NTFY_TOPIC` |
| Rapport par LLM | `GEMINI_API_KEY` (aistudio.google.com) **ou** `GROQ_API_KEY` (console.groq.com) |
| Clé API ESP | `API_KEY` (+ même valeur dans le `.ino`) |
| MQTT local | `MQTT_ENABLED=1`, Mosquitto lancé, puis `python manage.py mqtt_subscriber` |

---

## 5. Mise en ligne sur PythonAnywhere (gratuit)

1. Créer un compte **Beginner** sur pythonanywhere.com → l'adresse sera `https://PSEUDO.pythonanywhere.com`.
2. **Files** → uploader le ZIP du projet (sans `venv`) → ouvrir une **Bash console** :
   ```bash
   unzip ColdChain_Final.zip
   cd ColdChain_Final
   mkvirtualenv --python=/usr/bin/python3.11 coldchain
   pip install -r requirements.txt
   cp .env.example .env
   python -c "import secrets; print(secrets.token_urlsafe(50))"   # copier la valeur pour SECRET_KEY
   nano .env
   ```
   Dans `.env` :
   ```
   SECRET_KEY=<valeur générée>
   DEBUG=0
   ALLOWED_HOSTS=PSEUDO.pythonanywhere.com
   CSRF_TRUSTED_ORIGINS=https://PSEUDO.pythonanywhere.com
   API_KEY=<une clé de votre choix>
   ```
   Puis :
   ```bash
   python manage.py migrate
   python manage.py createsuperuser
   python manage.py collectstatic --noinput
   ```
3. Onglet **Web** → *Add a new web app* → *Manual configuration* → **Python 3.11**.
   - **Source code** : `/home/PSEUDO/ColdChain_Final`
   - **Virtualenv** : `/home/PSEUDO/.virtualenvs/coldchain`
   - **Static files** : URL `/static/` → Directory `/home/PSEUDO/ColdChain_Final/staticfiles`
   - Cliquer sur le lien du **WSGI configuration file**, tout remplacer par :
     ```python
     import os, sys
     path = "/home/PSEUDO/ColdChain_Final"
     if path not in sys.path:
         sys.path.insert(0, path)
     os.environ["DJANGO_SETTINGS_MODULE"] = "projet.settings"
     from django.core.wsgi import get_wsgi_application
     application = get_wsgi_application()
     ```
   - **Reload** → ouvrir `https://PSEUDO.pythonanywhere.com/`
4. Test depuis votre PC :
   ```powershell
   python tools/simulateur_esp.py https://PSEUDO.pythonanywhere.com --key VOTRE_CLE
   ```
5. ESP8266 : dans `esp8266_http.ino` → `SERVER_URL = "http://PSEUDO.pythonanywhere.com/api/post"`
   et `API_KEY = "VOTRE_CLE"`. L'ESP a seulement besoin d'un Wi-Fi 2,4 GHz avec Internet
   (plus besoin d'être sur le même réseau que le PC).
6. En cas d'erreur : onglet **Web** → *Error log*. Après toute modification : **Reload**.

> Compte gratuit : l'accès Internet sortant est limité à une liste de sites autorisés.
> Si un canal d'alerte ou l'API LLM est bloqué, l'application continue de fonctionner
> (le rapport bascule sur le moteur local). Penser à cliquer « Run until 3 months from today ».
> MQTT n'est pas utilisé en ligne (pas de broker ni de processus permanent en gratuit) :
> il reste la variante locale, présentée en comparaison avec HTTP.

---

## 6. Structure

```
ColdChain_Final/
├── manage.py · requirements.txt · .env.example · README.md
├── projet/            settings.py (config .env), urls.py, wsgi.py
├── DHT/
│   ├── models.py      Dht11, Incident
│   ├── services.py    logique métier commune HTTP/MQTT (incidents + escalade)
│   ├── alerts.py      email, Telegram, ntfy
│   ├── ai.py          prédiction, anomalies, rapport IA
│   ├── api.py         API REST    · views.py pages · urls.py
│   ├── management/commands/  simulate.py, mqtt_subscriber.py
│   └── templates/     base, dashboard, graphes, archives, détail
├── static/            css/style.css, js/dashboard.js, js/graph.js, js/chart.umd.min.js
├── tools/simulateur_esp.py   simulateur HTTP (local ou en ligne)
└── arduino/           esp8266_http (version finale) · esp8266_mqtt (variante locale)
```

## 7. Corrections par rapport au code fourni (à mentionner à l'oral)

- Templates d'archives : `created_at`/`ended_at` n'existaient pas (`start_at`/`end_at`) → dates vides.
- Étape 3 : `/api/` renvoyait une liste alors que les graphes attendaient `{"data": [...]}`.
- Compteur d'incident : calculé côté serveur (une seule source de vérité) au lieu de deux compteurs JS/serveur.
- `max_temp` démarrait à 0 et ne gérait pas les excursions froides → ajout de `min_temp`.
- API sans authentification par session → plus d'erreur CSRF 403 sur « Valider » ; clé API optionnelle pour l'ESP.
- Secrets (Gmail, Telegram) sortis du code vers `.env`.
