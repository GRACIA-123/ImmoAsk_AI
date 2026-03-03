"""
find_api.py — Trouve le vrai endpoint API ImmoAsk avec le token JWT
Le token JWT est obtenu via NextAuth. Il faut maintenant trouver le backend.

Lance : python api/find_api.py
"""
import sys
import os
import requests
import json

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Recuperer le token depuis la session NextAuth
TOKEN = None

# Essayer de lire depuis le cache
try:
    with open(".immoask_token.json") as f:
        data = json.load(f)
        TOKEN = data.get("token")
except Exception:
    pass

# Sinon se reconnecter
if not TOKEN:
    from dotenv import load_dotenv
    load_dotenv()
    from api.immoask_nextauth import ImmoAskNextAuth
    client = ImmoAskNextAuth()
    if client.connecter():
        TOKEN = client.user_data.get("token")

if not TOKEN:
    print("Impossible d'obtenir le token. Lance d'abord : python api/immoask_nextauth.py --test")
    sys.exit(1)

print(f"\nToken JWT obtenu : {TOKEN[:50]}...\n")

# Session avec le token Bearer
session = requests.Session()
session.headers.update({
    "Authorization": f"Bearer {TOKEN}",
    "Accept": "application/json",
    "Content-Type": "application/json",
    "User-Agent": "Mozilla/5.0",
})

# Tous les endpoints possibles a tester
print("Recherche du backend API ImmoAsk...\n")
ENDPOINTS = [
    # Backend Laravel typique
    ("GET",  "https://api.immoask.com/api/properties"),
    ("GET",  "https://api.immoask.com/api/immeubles"),
    ("GET",  "https://api.immoask.com/api/v1/properties"),
    ("GET",  "https://backend.immoask.com/api/properties"),
    ("GET",  "https://backend.immoask.com/api/immeubles"),
    ("GET",  "https://admin.immoask.com/api/properties"),
    # Meme domaine avec prefix different
    ("GET",  "https://www.immoask.com/backend/api/properties"),
    ("GET",  "https://www.immoask.com/backend/api/immeubles"),
    ("GET",  "https://www.immoask.com/laravel/api/properties"),
    # API avec country code
    ("GET",  "https://api.immoask.com/api/tg/properties"),
    ("GET",  "https://api.immoask.com/api/tg/immeubles"),
    # Endpoints observes dans le JS
    ("GET",  "https://www.immoask.com/api/auth/session"),
    ("GET",  "https://www.immoask.com/api/tg/catalog"),
    ("GET",  "https://www.immoask.com/api/tg/properties"),
]

trouves = []
for methode, url in ENDPOINTS:
    try:
        resp = session.request(methode, url, timeout=8)
        status = resp.status_code
        emoji = "OK" if status == 200 else ("  " if status == 404 else "!!")
        print(f"  {emoji} {methode} {url}")
        print(f"       HTTP {status}", end="")

        if status == 200:
            try:
                data = resp.json()
                print(f" | Reponse: {str(data)[:200]}")
                trouves.append((methode, url, data))
            except Exception:
                print(f" | Non-JSON: {resp.text[:100]}")
        elif status not in (404, 405):
            print(f" | {resp.text[:100]}")
        else:
            print()

    except requests.ConnectionError:
        print(f"  -- {url} → domaine inexistant")
    except Exception as e:
        print(f"  !! {url} → {e}")

print("\n" + "="*55)
if trouves:
    print(f"  {len(trouves)} endpoint(s) fonctionnel(s) trouves !")
    for m, u, d in trouves:
        print(f"  {m} {u}")
else:
    print("  Aucun endpoint trouve.")
    print("\n  Le backend ImmoAsk est probablement sur un domaine prive.")
    print("  Solution alternative : utiliser Selenium pour publier via le formulaire web.")
    print("\n  Lance : python api/immoask_selenium_pub.py --dry-run")
print("="*55)
