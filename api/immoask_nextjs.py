"""
immoask_nextjs.py — Client ImmoAsk via Next.js (sans API REST publique)
ImmoAsk utilise Next.js — les routes API sont du type /api/xxx ou /_next/

Ce script utilise Selenium pour :
1. Se connecter sur le site (vrai navigateur)
2. Recuperer le token de session depuis les cookies/localStorage
3. Utiliser ce token pour les requetes suivantes

Usage :
    python api/immoask_nextjs.py --test
    python api/immoask_nextjs.py --publier --dry-run
    python api/immoask_nextjs.py --publier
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


class ImmoAskNextJS:
    """
    Client ImmoAsk via Selenium.
    Se connecte comme un vrai utilisateur et intercepte le token.
    """

    def __init__(self):
        self.driver  = None
        self.token   = None
        self.cookies = {}
        self.session = requests.Session()
        self.session.headers.update({
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0",
            "Origin": BASE_URL,
            "Referer": f"{BASE_URL}/auth/signin",
        })

    def _init_driver(self):
        from selenium import webdriver
        from selenium.webdriver.chrome.service import Service
        from webdriver_manager.chrome import ChromeDriverManager

        options = webdriver.ChromeOptions()
        # options.add_argument("--headless")  # Desactive pour voir ce qui se passe
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--window-size=1280,800")

        # Intercepter les requetes reseau
        options.set_capability("goog:loggingPrefs", {"performance": "ALL"})

        self.driver = webdriver.Chrome(
            service=Service(ChromeDriverManager().install()),
            options=options
        )

    def connecter(self) -> bool:
        """
        Se connecte sur ImmoAsk et recupere le token de session.
        """
        if not EMAIL or not PASSWORD:
            logger.error("IMMOASK_EMAIL et IMMOASK_PASSWORD manquants dans .env")
            return False

        logger.info(f"Connexion ImmoAsk avec {EMAIL}...")
        self._init_driver()

        try:
            from selenium.webdriver.common.by import By
            from selenium.webdriver.support.ui import WebDriverWait
            from selenium.webdriver.support import expected_conditions as EC

            # 1. Aller sur la page de connexion
            self.driver.get(f"{BASE_URL}/auth/signin")
            time.sleep(3)

            # 2. Remplir le formulaire
            wait = WebDriverWait(self.driver, 15)

            # Champ email
            email_field = wait.until(
                EC.presence_of_element_located((By.CSS_SELECTOR,
                    "input[type='email'], input[name='email'], input[placeholder*='email' i]"
                ))
            )
            email_field.clear()
            email_field.send_keys(EMAIL)
            time.sleep(0.5)

            # Champ mot de passe
            pwd_field = self.driver.find_element(By.CSS_SELECTOR,
                "input[type='password'], input[name='password']"
            )
            pwd_field.clear()
            pwd_field.send_keys(PASSWORD)
            time.sleep(0.5)

            # 3. Intercepter la requete AVANT de cliquer (logs reseau)
            self.driver.execute_cdp_cmd("Network.enable", {})

            # Bouton soumettre
            submit = self.driver.find_element(By.CSS_SELECTOR,
                "button[type='submit'], button:contains('Connexion'), button:contains('Se connecter')"
            )
            submit.click()
            time.sleep(4)

            # 4. Recuperer le token depuis les logs reseau
            token = self._extraire_token_logs()
            if token:
                self.token = token
                self._configurer_session()
                logger.info("Token recupere depuis les logs reseau !")
                return True

            # 5. Fallback : chercher dans localStorage
            token = self._extraire_token_storage()
            if token:
                self.token = token
                self._configurer_session()
                logger.info("Token recupere depuis localStorage !")
                return True

            # 6. Fallback : utiliser les cookies de session
            cookies = self.driver.get_cookies()
            for c in cookies:
                self.session.cookies.set(c["name"], c["value"])
            if cookies:
                logger.info(f"Session via cookies ({len(cookies)} cookies).")
                return True

            logger.error("Impossible de recuperer le token.")
            return False

        except Exception as e:
            logger.error(f"Erreur connexion : {e}")
            return False

    def _extraire_token_logs(self) -> Optional[str]:
        """Extrait le token depuis les logs reseau Chrome."""
        try:
            logs = self.driver.get_log("performance")
            for log in logs:
                msg = json.loads(log["message"])
                method = msg.get("message", {}).get("method", "")
                if method == "Network.responseReceived":
                    url = msg["message"]["params"]["response"]["url"]
                    if any(k in url for k in ["login", "signin", "auth", "token"]):
                        resp_id = msg["message"]["params"]["requestId"]
                        try:
                            body = self.driver.execute_cdp_cmd(
                                "Network.getResponseBody", {"requestId": resp_id}
                            )
                            data = json.loads(body.get("body", "{}"))
                            token = (data.get("token") or data.get("access_token")
                                     or data.get("jwt") or
                                     data.get("data", {}).get("token"))
                            if token:
                                logger.info(f"Token trouve dans reponse de : {url}")
                                return token
                        except Exception:
                            pass
        except Exception as e:
            logger.debug(f"Erreur logs reseau : {e}")
        return None

    def _extraire_token_storage(self) -> Optional[str]:
        """Cherche le token dans localStorage et sessionStorage."""
        try:
            # localStorage
            keys = self.driver.execute_script(
                "return Object.keys(localStorage)"
            )
            for key in keys:
                if any(k in key.lower() for k in ["token", "auth", "jwt", "session"]):
                    val = self.driver.execute_script(f"return localStorage.getItem('{key}')")
                    if val:
                        try:
                            data = json.loads(val)
                            token = (data.get("token") or data.get("access_token")
                                     or data.get("jwt"))
                            if token:
                                return token
                        except Exception:
                            if len(val) > 20 and "." in val:
                                return val  # JWT brut

            # sessionStorage
            keys2 = self.driver.execute_script("return Object.keys(sessionStorage)")
            for key in keys2:
                if any(k in key.lower() for k in ["token", "auth", "jwt"]):
                    val = self.driver.execute_script(f"return sessionStorage.getItem('{key}')")
                    if val and len(val) > 20:
                        return val

        except Exception as e:
            logger.debug(f"Erreur storage : {e}")
        return None

    def _configurer_session(self):
        """Configure la session requests avec le token trouve."""
        if self.token:
            self.session.headers["Authorization"] = f"Bearer {self.token}"
            # Sauvegarder pour reutilisation
            with open(".immoask_token.json", "w") as f:
                from datetime import datetime, timedelta
                json.dump({
                    "token": self.token,
                    "expires_at": (datetime.now() + timedelta(hours=24)).isoformat()
                }, f)
            logger.info("Token sauvegarde dans .immoask_token.json")

        # Transferer les cookies du navigateur
        if self.driver:
            for c in self.driver.get_cookies():
                self.session.cookies.set(c["name"], c["value"])

    def afficher_requetes_api(self):
        """
        Affiche toutes les requetes API faites par le site.
        Utile pour trouver les vrais endpoints.
        """
        print("\nRequetes API interceptees :\n")
        try:
            logs = self.driver.get_log("performance")
            vues = set()
            for log in logs:
                msg = json.loads(log["message"])
                method = msg.get("message", {}).get("method", "")
                if method in ("Network.requestWillBeSent",):
                    req = msg["message"]["params"].get("request", {})
                    url = req.get("url", "")
                    meth = req.get("method", "GET")
                    if "immoask.com" in url and url not in vues:
                        vues.add(url)
                        payload = req.get("postData", "")
                        print(f"  {meth:6} {url}")
                        if payload:
                            print(f"         Payload: {payload[:100]}")
        except Exception as e:
            logger.error(f"Erreur lecture logs : {e}")

    def fermer(self):
        if self.driver:
            try:
                self.driver.quit()
            except Exception:
                pass


def main():
    import argparse
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    parser = argparse.ArgumentParser()
    parser.add_argument("--test",      action="store_true", help="Tester la connexion + voir les endpoints")
    parser.add_argument("--publier",   action="store_true", help="Publier les annonces")
    parser.add_argument("--dry-run",   action="store_true", help="Simuler sans envoi")
    parser.add_argument("--limit",     type=int, default=10)
    args = parser.parse_args()

    print("\n" + "="*58)
    print("  ImmoAsk IA - Etape 4 : Connexion via navigateur")
    print("="*58)

    client = ImmoAskNextJS()

    try:
        ok = client.connecter()

        if args.test:
            print(f"\n  Connexion : {'OK' if ok else 'ECHEC'}")
            if ok and client.token:
                print(f"  Token     : {client.token[:50]}...")
            client.afficher_requetes_api()
            print("\n  Fermeture dans 10 secondes (regarde la fenetre Chrome)...")
            time.sleep(10)
            return

        if not ok:
            print("\n  Connexion echouee.")
            print("  Verifie IMMOASK_EMAIL et IMMOASK_PASSWORD dans .env")
            return

        if args.publier:
            from scrapers.database import Database
            from api.immoask_client import transformer_annonce
            db = Database()
            annonces = db.get_not_synced()
            if args.limit:
                annonces = annonces[:args.limit]

            print(f"\n  {len(annonces)} annonces a publier...")
            publiees = 0
            for a in annonces:
                payload = transformer_annonce(a)
                if args.dry_run:
                    print(f"  SIMULE : {payload.get('titre', '')[:50]}")
                    publiees += 1
                else:
                    resp = client.session.post(
                        f"{BASE_URL}/api/properties",
                        json=payload,
                        timeout=15
                    )
                    if resp.status_code in (200, 201):
                        publiees += 1
                        db.mark_synced(a["id"])
                        print(f"  OK : {payload.get('titre', '')[:50]}")
                    else:
                        print(f"  ERREUR {resp.status_code} : {resp.text[:100]}")

            print(f"\n  Publiees : {publiees}/{len(annonces)}")

    finally:
        client.fermer()


if __name__ == "__main__":
    main()
