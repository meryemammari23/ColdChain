"""
Simulateur d'ESP8266 par HTTP (fonctionne en local ET sur le site hébergé) :

    python tools/simulateur_esp.py http://127.0.0.1:8000
    python tools/simulateur_esp.py https://PSEUDO.pythonanywhere.com --key MA_CLE_API --interval 5

Envoie exactement la même requête que l'ESP8266 : POST /api/post {"temp": .., "hum": ..}
Scénario : normal -> dérive -> incident (> 8 °C) -> retour à la normale.
Aucune dépendance : uniquement la bibliothèque standard Python.
"""
import argparse
import json
import random
import time
import urllib.error
import urllib.request


def scenario():
    """Scénario lisible : stable (~4,5 °C) -> porte ouverte (montée) -> incident -> retour."""
    temps, t = [], 4.5
    for _ in range(10):                                   # stable, petites variations
        t += random.uniform(-0.15, 0.15)
        temps.append(round(min(5.2, max(3.9, t)), 1))
    for _ in range(9):                                    # dérive progressive vers 8 °C
        t += random.uniform(0.3, 0.45)
        temps.append(round(t, 1))
    for _ in range(9):                                    # incident : au-dessus de 8 °C
        t = max(8.3, t + random.uniform(-0.1, 0.3))
        temps.append(round(t, 1))
    while t > 4.8:                                        # retour progressif dans la plage
        t -= random.uniform(0.6, 0.9)
        temps.append(round(max(t, 4.6), 1))
    for _ in range(4):
        temps.append(round(4.6 + random.uniform(-0.1, 0.1), 1))
    return temps


def post(url, payload, key):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["X-API-KEY"] = key
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers,
                                 method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("base_url", help="ex. http://127.0.0.1:8000")
    p.add_argument("--key", default="", help="clé API (si API_KEY est définie)")
    p.add_argument("--interval", type=float, default=3.0)
    args = p.parse_args()
    url = args.base_url.rstrip("/") + "/api/post"
    for temp in scenario():
        payload = {"temp": temp, "hum": round(random.uniform(45, 65), 1)}
        code, body = post(url, payload, args.key)
        print(f"JSON envoyé : {json.dumps(payload)}  ->  Code HTTP : {code}")
        if code != 201:
            print("   Réponse :", body[:200])
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
