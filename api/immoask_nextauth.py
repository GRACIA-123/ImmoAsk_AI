"""
immoask_nextauth.py — Client ImmoAsk via NextAuth.js
ImmoAsk utilise NextAuth.js. Le vrai flow de connexion est :

  1. GET  /api/auth/csrf          → recuperer le token CSRF
  2. POST /api/auth/callback/credentials → se connecter avec email + password + csrf
  3. GET  /api/auth/session       → recuperer les infos de session (token JWT)

Usage :
    python api/immoask_nextauth.py --test
    python api/immoask_nextauth.py --publier --dry-run
    python api/immoask_nextauth.py --publier --limit 20
"""
import os
import sys
import json
import time
import logging
import requests
from typing import Optional

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()

logger = logging.getLogger(__name__)

EMAIL    = os.getenv("IMMOASK_EMAIL", "")
PASSWORD = os.getenv("IMMOASK_PASSWORD", "")
BASE_URL = "https://www.immoask.com"

# Mapping type_bien + transaction → categorie ImmoAsk
CATEGORIES = {
    ("appartement", "location"):  2,
    ("maison",      "location"):  4,
    ("maison",      "vente"):     3,
    ("appartement", "vente"):     5,
    ("terrain",     "vente"):     6,
    ("terrain",     "location"):  8,
    ("bureau",      "location"):  9,
    ("bureau",      "vente"):     9,
}

VILLES = {
    "Lome": 1, "Kara": 2, "Sokode": 3,
    "Atakpame": 4, "Kpalime": 5, "Dapaong": 6,
    "Tsevie": 7, "Aneho": 8,
}


class ImmoAskNextAuth:
    """
    Client API ImmoAsk utilisant le protocole NextAuth.js.
    Reproduit exactement ce que fait le navigateur.
    """

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                          "AppleWebKit/537.36 (KHTML, like Gecko) "
                          "Chrome/120.0.0.0 Safari/537.36",
            "Accept": "application/json",
            "Referer": f"{BASE_URL}/auth/signin",
            "Origin":  BASE_URL,
        })
        self.csrf_token  = None
        self.session_token = None
        self.user_data   = {}
        self.connecte    = False
    # AUTHENTIFICATION NEXTAUTH
  

    def _get_csrf(self) -> Optional[str]:
        """Etape 1 : Recupere le token CSRF de NextAuth."""
        try:
            resp = self.session.get(f"{BASE_URL}/api/auth/csrf", timeout=10)
            resp.raise_for_status()
            data = resp.json()
            token = data.get("csrfToken")
            if token:
                logger.info(f"CSRF token obtenu : {token[:20]}...")
            return token
        except Exception as e:
            logger.error(f"Erreur CSRF : {e}")
            return None

    def _login_credentials(self, csrf_token: str) -> bool:
        """Etape 2 : Connexion avec email + password via NextAuth credentials."""
        try:
            # NextAuth credentials utilise un form POST (pas JSON)
            from urllib.parse import urlencode
            form_data = urlencode({
                "csrfToken":   csrf_token,
                "email":       EMAIL,
                "password":    PASSWORD,
                "redirect":    "false",
                "callbackUrl": f"{BASE_URL}/tg",
                "json":        "true",
            })
            resp = self.session.post(
                f"{BASE_URL}/api/auth/callback/credentials",
                data=form_data,
                headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Accept": "*/*",
                },
                allow_redirects=False,
                timeout=15
            )
            logger.info(f"Login response : HTTP {resp.status_code}")

            # NextAuth retourne 302 (redirect) si succes, 200 avec erreur si echec
            if resp.status_code in (200, 302):
                # Verifier les cookies de session
                cookies = dict(self.session.cookies)
                session_cookie = (
                    cookies.get("next-auth.session-token") or
                    cookies.get("__Secure-next-auth.session-token") or
                    cookies.get("next-auth.callback-url")
                )
                if session_cookie:
                    logger.info("Cookie de session NextAuth obtenu !")
                    return True

                # Verifier si la reponse contient une URL de callback (succes)
                location = resp.headers.get("Location", "")
                if location and "error" not in location.lower():
                    logger.info(f"Redirect vers : {location}")
                    return True

                # Verifier le body pour erreur
                try:
                    body = resp.json()
                    if body.get("url") and "error" not in body.get("url", ""):
                        return True
                    elif body.get("error"):
                        logger.error(f"Erreur NextAuth : {body.get('error')}")
                        return False
                except Exception:
                    pass

                return True  # Supposer succes si pas d'erreur explicite

            elif resp.status_code == 401:
                logger.error("Email ou mot de passe incorrect.")
                return False
            else:
                logger.error(f"Erreur login HTTP {resp.status_code}: {resp.text[:200]}")
                return False

        except Exception as e:
            logger.error(f"Erreur login credentials : {e}")
            return False

    def _get_session(self) -> dict:
        """Etape 3 : Recupere les infos de session (user, token)."""
        try:
            resp = self.session.get(f"{BASE_URL}/api/auth/session", timeout=10)
            resp.raise_for_status()
            data = resp.json()
            logger.info(f"Session : {json.dumps(data, indent=2)[:300]}")
            return data
        except Exception as e:
            logger.error(f"Erreur session : {e}")
            return {}

    def connecter(self) -> bool:
        """
        Connexion complete NextAuth en 3 etapes.
        """
        if not EMAIL or not PASSWORD:
            logger.error(
                "\nIdentifiants manquants dans .env :\n"
                "  IMMOASK_EMAIL=graciamingane@gmail.com\n"
                "  IMMOASK_PASSWORD=GRM/gracia\n"
            )
            return False

        logger.info(f"Connexion NextAuth avec {EMAIL}...")

        # Etape 1 : CSRF
        csrf = self._get_csrf()
        if not csrf:
            logger.error("Impossible d'obtenir le token CSRF.")
            return False

        # Etape 2 : Login
        ok = self._login_credentials(csrf)
        if not ok:
            return False

        # Etape 3 : Session
        session_data = self._get_session()
        if session_data.get("user"):
            self.user_data = session_data["user"]
            self.session_token = session_data.get("accessToken") or session_data.get("token")
            if self.session_token:
                self.session.headers["Authorization"] = f"Bearer {self.session_token}"
            self.connecte = True
            nom = self.user_data.get("name") or self.user_data.get("email")
            logger.info(f"Connecte en tant que : {nom}")
            return True
        elif not session_data:
            logger.warning("Session vide — connexion peut-etre echouee.")
            return False
        else:
            # Session presente mais sans user (peut arriver selon config NextAuth)
            self.connecte = True
            logger.info("Session etablie (mode cookie).")
            return True

    # PUBLICATION ANNONCES
   

    def _transformer(self, annonce: dict) -> dict:
        """Transforme une annonce PostgreSQL vers le format ImmoAsk."""
        type_bien   = annonce.get("type_bien") or "maison"
        transaction = annonce.get("type_transaction") or "vente"
        ville       = annonce.get("ville") or "Lome"

        cat_id   = CATEGORIES.get((type_bien, transaction), 3)
        ville_id = VILLES.get(ville, 1)

        images_raw = annonce.get("images") or ""
        images = [i.strip() for i in images_raw.split(",") if i.strip()][:5]

        description = annonce.get("description") or annonce.get("titre") or ""
        source = (annonce.get("source") or "").upper()

        return {
            "titre":          annonce.get("titre") or "Annonce immobiliere",
            "description":    f"[Source: {source}] {description}"[:2000],
            "prix":           annonce.get("prix"),
            "devise":         "FCFA",
            "categorie_id":   cat_id,
            "type_offre":     transaction,
            "type_bien":      type_bien,
            "ville_id":       ville_id,
            "ville":          ville,
            "quartier":       annonce.get("quartier") or "",
            "pays":           "TG",
            "surface":        annonce.get("surface"),
            "nb_chambres":    annonce.get("nb_chambres"),
            "nb_salles_bain": annonce.get("nb_salles_bain"),
            "images":         images,
            "source_externe": annonce.get("source"),
            "url_source":     annonce.get("url"),
        }

    def publier(self, annonce: dict) -> dict:
        """Publie une annonce sur ImmoAsk. Retourne le statut."""
        payload = self._transformer(annonce)
        try:
            # Essayer les endpoints possibles pour la creation d'annonce
            endpoints = [
                f"{BASE_URL}/api/properties",
                f"{BASE_URL}/api/immeubles",
                f"{BASE_URL}/api/listings",
                f"{BASE_URL}/tg/api/properties",
            ]
            for endpoint in endpoints:
                resp = self.session.post(
                    endpoint,
                    json=payload,
                    headers={"Content-Type": "application/json"},
                    timeout=15
                )
                if resp.status_code in (200, 201):
                    data = resp.json()
                    return {"status": "publie", "id": data.get("id"), "endpoint": endpoint}
                elif resp.status_code == 404:
                    continue  # Essayer endpoint suivant
                else:
                    logger.warning(f"  {endpoint} → HTTP {resp.status_code}: {resp.text[:100]}")

            return {"status": "erreur", "detail": "Aucun endpoint valide trouve"}
        except Exception as e:
            return {"status": "erreur", "detail": str(e)}

    def tester_endpoints(self):
        """Teste tous les endpoints API possibles (GET)."""
        print("\nTest des endpoints API ImmoAsk :\n")
        endpoints_test = [
            ("GET",  f"{BASE_URL}/api/auth/session"),
            ("GET",  f"{BASE_URL}/api/properties"),
            ("GET",  f"{BASE_URL}/api/immeubles"),
            ("GET",  f"{BASE_URL}/api/listings"),
            ("GET",  f"{BASE_URL}/api/v1/properties"),
            ("GET",  f"{BASE_URL}/api/user/properties"),
            ("GET",  f"{BASE_URL}/api/account/properties"),
            ("GET",  f"{BASE_URL}/tg/api/properties"),
        ]
        for methode, url in endpoints_test:
            try:
                resp = self.session.request(methode, url, timeout=8)
                emoji = "OK" if resp.status_code == 200 else "  "
                print(f"  {emoji} {methode} {url} → HTTP {resp.status_code}")
                if resp.status_code == 200:
                    try:
                        data = resp.json()
                        print(f"     Reponse : {str(data)[:150]}")
                    except Exception:
                        print(f"     Reponse : {resp.text[:100]}")
            except Exception as e:
                print(f"  !! {url} → {e}")

# PIPELINE PUBLICATION


def publier_annonces(client: ImmoAskNextAuth, limit: int = None, dry_run: bool = False):
    """Publie les annonces non synced vers ImmoAsk."""
    from scrapers.database import Database
    db = Database()

    annonces = db.get_not_synced()
    if limit:
        annonces = annonces[:limit]

    total = len(annonces)
    print(f"\n  {total} annonces a publier")
    if dry_run:
        print("  (Mode simulation)\n")

    stats = {"publiees": 0, "erreurs": 0, "simule": 0}

    for i, annonce in enumerate(annonces, 1):
        try:
            if dry_run:
                t = client._transformer(annonce)
                print(f"  [{i:3}] SIMULE : {t.get('titre','')[:50]} | "
                      f"{t.get('ville','')} | {t.get('prix','')} FCFA")
                stats["simule"] += 1
                continue

            res = client.publier(annonce)
            if res["status"] == "publie":
                stats["publiees"] += 1
                db.mark_synced(annonce["id"])
                print(f"  [{i:3}] OK     : {annonce.get('titre','')[:50]}")
            else:
                stats["erreurs"] += 1
                if i <= 5:
                    print(f"  [{i:3}] ERREUR : {res.get('detail','')}")

            if i % 20 == 0:
                print(f"  Progression : {i}/{total} | "
                      f"Publiees: {stats['publiees']} | Erreurs: {stats['erreurs']}")
            time.sleep(0.5)

        except KeyboardInterrupt:
            print(f"\n  Arret. {stats['publiees']} publiees.")
            break
        except Exception as e:
            stats["erreurs"] += 1
            logger.error(f"Erreur {annonce.get('id')}: {e}")

    return stats


def main():
    import argparse
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    parser = argparse.ArgumentParser()
    parser.add_argument("--test",    action="store_true", help="Tester connexion + endpoints")
    parser.add_argument("--publier", action="store_true", help="Publier les annonces")
    parser.add_argument("--dry-run", action="store_true", help="Simuler sans envoi")
    parser.add_argument("--limit",   type=int, default=None)
    args = parser.parse_args()

    print("\n" + "="*58)
    print("  ImmoAsk IA - Etape 4 : Sync via NextAuth.js")
    print("="*58)

    client = ImmoAskNextAuth()
    ok = client.connecter()

    if args.test:
        print(f"\n  Connexion : {'OK' if ok else 'ECHEC'}")
        if ok:
            print(f"  User      : {client.user_data}")
            client.tester_endpoints()
        return

    if not ok:
        print("\n  Connexion echouee.")
        print("  Verifie IMMOASK_EMAIL et IMMOASK_PASSWORD dans .env")
        return

    if args.publier or not args.test:
        stats = publier_annonces(client, limit=args.limit, dry_run=args.dry_run)
        print(f"\n  RESULTATS :")
        print(f"    Publiees  : {stats.get('publiees', 0)}")
        print(f"    Simule    : {stats.get('simule', 0)}")
        print(f"    Erreurs   : {stats.get('erreurs', 0)}")

    print("\n" + "="*58)


if __name__ == "__main__":
    main()
