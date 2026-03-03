"""
immoask_publish.py — Publication automatique sur ImmoAsk via Selenium
Se connecte sur le site et remplit le formulaire /tg/add-property automatiquement.

Usage :
    python api/immoask_publish.py --dry-run       # Simuler sans publier
    python api/immoask_publish.py --limit 5       # Publier 5 annonces
    python api/immoask_publish.py                 # Publier toutes les annonces
"""
import os
import sys
import time
import logging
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

# Mapping type_bien → categorie visible sur le formulaire ImmoAsk
TYPE_BIEN_MAP = {
    "appartement": "Appartement",
    "maison":      "Villa",
    "terrain":     "Terrain",
    "bureau":      "Bureau",
}
TRANSACTION_MAP = {
    "location": "Location",
    "vente":    "Vente",
}


class ImmoAskPublisher:
    """Publie des annonces sur ImmoAsk via le formulaire web."""

    def __init__(self, headless: bool = False):
        self.driver  = None
        self.connecte = False
        self.headless = headless

    def _init_driver(self):
        from selenium import webdriver
        from selenium.webdriver.chrome.service import Service
        from webdriver_manager.chrome import ChromeDriverManager

        options = webdriver.ChromeOptions()
        if self.headless:
            options.add_argument("--headless")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--window-size=1280,900")
        options.add_argument(
            "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
        )
        self.driver = webdriver.Chrome(
            service=Service(ChromeDriverManager().install()),
            options=options
        )

    def connecter(self) -> bool:
        """Se connecte sur ImmoAsk via NextAuth credentials."""
        import requests
        from urllib.parse import urlencode

        logger.info(f"Connexion sur ImmoAsk avec {EMAIL}...")

        # Recuperer CSRF
        session = requests.Session()
        session.headers.update({
            "User-Agent": "Mozilla/5.0",
            "Referer": f"{BASE_URL}/auth/signin",
        })
        resp = session.get(f"{BASE_URL}/api/auth/csrf", timeout=10)
        csrf = resp.json().get("csrfToken")
        if not csrf:
            logger.error("CSRF token non obtenu.")
            return False

        # Login
        form = urlencode({
            "csrfToken": csrf, "email": EMAIL,
            "password": PASSWORD, "redirect": "false",
            "callbackUrl": f"{BASE_URL}/tg", "json": "true",
        })
        resp = session.post(
            f"{BASE_URL}/api/auth/callback/credentials",
            data=form,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            allow_redirects=False, timeout=15
        )
        if resp.status_code not in (200, 302):
            logger.error(f"Login echoue HTTP {resp.status_code}")
            return False

        # Recuperer token JWT
        resp2 = session.get(f"{BASE_URL}/api/auth/session", timeout=10)
        user  = resp2.json().get("user", {})
        token = user.get("token")
        if not token:
            logger.error("Token JWT non obtenu.")
            return False

        # Transferer les cookies vers Selenium
        self._init_driver()
        self.driver.get(f"{BASE_URL}/tg")
        time.sleep(2)

        for name, value in session.cookies.items():
            try:
                self.driver.add_cookie({"name": name, "value": value,
                                        "domain": "www.immoask.com"})
            except Exception:
                pass

        self.driver.refresh()
        time.sleep(3)

        # Verifier connexion
        self.driver.get(f"{BASE_URL}/tg/account")
        time.sleep(3)
        if "account" in self.driver.current_url or "signin" not in self.driver.current_url:
            self.connecte = True
            logger.info(f"Connecte : {user.get('name')}")
            return True

        logger.error("Session non etablie sur le navigateur.")
        return False

    def publier_annonce(self, annonce: dict) -> bool:
        """
        Publie une annonce via le formulaire /tg/add-property.
        Retourne True si publiee avec succes.
        """
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import WebDriverWait, Select
        from selenium.webdriver.support import expected_conditions as EC

        try:
            self.driver.get(f"{BASE_URL}/tg/add-property")
            wait = WebDriverWait(self.driver, 15)
            time.sleep(3)

            # Remplir titre
            titre = annonce.get("titre") or "Annonce immobiliere"
            source = (annonce.get("source") or "").upper()
            titre_complet = f"[{source}] {titre}"[:100]

            self._remplir_champ(wait, [
                "input[name='title']", "input[placeholder*='titre' i]",
                "input[placeholder*='title' i]", "#title",
            ], titre_complet)

            # Type de bien
            type_bien = TYPE_BIEN_MAP.get(annonce.get("type_bien", "maison"), "Villa")
            self._selectionner_option(wait, [
                "select[name='category']", "select[name='type']",
                "#category", "#type_bien",
            ], type_bien)

            # Transaction
            transaction = TRANSACTION_MAP.get(
                annonce.get("type_transaction", "vente"), "Vente"
            )
            self._selectionner_option(wait, [
                "select[name='offer_type']", "select[name='transaction']",
                "#offer_type", "#transaction",
            ], transaction)

            # Prix
            if annonce.get("prix"):
                self._remplir_champ(wait, [
                    "input[name='price']", "input[name='prix']",
                    "input[placeholder*='prix' i]", "#price",
                ], str(int(annonce["prix"])))

            # Ville / Quartier
            ville = annonce.get("ville") or "Lome"
            self._remplir_champ(wait, [
                "input[name='city']", "input[name='ville']",
                "input[placeholder*='ville' i]", "#city",
            ], ville)

            quartier = annonce.get("quartier") or ""
            if quartier:
                self._remplir_champ(wait, [
                    "input[name='district']", "input[name='quartier']",
                    "input[placeholder*='quartier' i]", "#district",
                ], quartier)

            # Surface
            if annonce.get("surface"):
                self._remplir_champ(wait, [
                    "input[name='area']", "input[name='surface']",
                    "input[placeholder*='surface' i]", "#area",
                ], str(int(annonce["surface"])))

            # Chambres
            if annonce.get("nb_chambres"):
                self._remplir_champ(wait, [
                    "input[name='bedrooms']", "input[name='chambres']",
                    "input[placeholder*='chambre' i]", "#bedrooms",
                ], str(annonce["nb_chambres"]))

            # Description
            desc = annonce.get("description") or titre
            desc_complete = f"[Source: {source}] {desc}"[:1500]
            self._remplir_champ(wait, [
                "textarea[name='description']", "textarea[name='desc']",
                "#description", "textarea",
            ], desc_complete)

            # Soumettre
            time.sleep(1)
            submit = None
            for sel in [
                "button[type='submit']",
                "input[type='submit']",
                "button:contains('Publier')",
                "button:contains('Soumettre')",
                "button:contains('Enregistrer')",
            ]:
                try:
                    elements = self.driver.find_elements(By.CSS_SELECTOR, sel)
                    for el in elements:
                        if el.is_displayed() and el.is_enabled():
                            submit = el
                            break
                except Exception:
                    pass
                if submit:
                    break

            if submit:
                self.driver.execute_script("arguments[0].click();", submit)
                time.sleep(4)

                # Verifier succes (URL change ou message de confirmation)
                url_apres = self.driver.current_url
                page_text = self.driver.find_element(By.TAG_NAME, "body").text
                succes = (
                    "add-property" not in url_apres or
                    any(k in page_text.lower() for k in
                        ["succes", "publi", "crée", "enregistr", "success"])
                )
                if succes:
                    logger.info(f"  Publiee : {titre[:50]}")
                    return True
                else:
                    logger.warning(f"  Incertain pour : {titre[:50]}")
                    return False
            else:
                logger.error("Bouton de soumission non trouve.")
                return False

        except Exception as e:
            logger.error(f"Erreur publication : {e}")
            return False

    def _remplir_champ(self, wait, selecteurs: list, valeur: str):
        """Trouve et remplit un champ parmi plusieurs selecteurs possibles."""
        from selenium.webdriver.common.by import By
        for sel in selecteurs:
            try:
                el = self.driver.find_element(By.CSS_SELECTOR, sel)
                if el.is_displayed():
                    el.clear()
                    el.send_keys(valeur)
                    return True
            except Exception:
                pass
        return False

    def _selectionner_option(self, wait, selecteurs: list, valeur: str):
        """Selectionne une option dans un <select>."""
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import Select
        for sel in selecteurs:
            try:
                el = self.driver.find_element(By.CSS_SELECTOR, sel)
                if el.is_displayed():
                    s = Select(el)
                    try:
                        s.select_by_visible_text(valeur)
                        return True
                    except Exception:
                        # Chercher option partielle
                        for opt in s.options:
                            if valeur.lower() in opt.text.lower():
                                opt.click()
                                return True
            except Exception:
                pass
        return False

    def fermer(self):
        if self.driver:
            try:
                self.driver.quit()
            except Exception:
                pass


def main():
    import argparse
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler("logs/publish.log", encoding="utf-8"),
        ]
    )

    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run",  action="store_true", help="Simuler sans publier")
    parser.add_argument("--limit",    type=int, default=None, help="Nombre max d'annonces")
    parser.add_argument("--headless", action="store_true",   help="Chrome invisible")
    args = parser.parse_args()

    print("\n" + "="*58)
    print("  ImmoAsk IA - Publication via formulaire web")
    print("="*58)

    from scrapers.database import Database
    db = Database()
    stats_db = db.stats()
    print(f"\n  Total en base     : {stats_db['total']}")
    print(f"  A synchroniser    : {stats_db['non_synced']}")
    print(f"  Par source        : {stats_db['par_source']}")

    annonces = db.get_not_synced()
    # Exclure les annonces deja de source immoask
    annonces = [a for a in annonces if a.get("source") != "immoask"]
    if args.limit:
        annonces = annonces[:args.limit]

    print(f"\n  {len(annonces)} annonces a publier")

    if args.dry_run:
        print("\n  MODE SIMULATION :\n")
        for i, a in enumerate(annonces, 1):
            prix = a.get('prix') or 0
            print(f"  [{i:3}] {a.get('titre','')[:55]}")
            print(f"        {a.get('type_bien','') or ''} {a.get('type_transaction','') or ''} | "
                  f"{a.get('ville','?') or '?'} | {prix:,.0f} FCFA")
        print(f"\n  {len(annonces)} annonces seraient publiees.")
        return

    # Publication reelle
    publisher = ImmoAskPublisher(headless=args.headless)
    try:
        if not publisher.connecter():
            print("\n  Connexion echouee. Verifie .env")
            return

        stats = {"publiees": 0, "erreurs": 0}
        for i, annonce in enumerate(annonces, 1):
            print(f"\n  [{i}/{len(annonces)}] {annonce.get('titre','')[:50]}")
            ok = publisher.publier_annonce(annonce)
            if ok:
                stats["publiees"] += 1
                db.mark_synced(annonce["id"])
            else:
                stats["erreurs"] += 1
            time.sleep(2)

        print(f"\n  RESULTATS :")
        print(f"    Publiees : {stats['publiees']}")
        print(f"    Erreurs  : {stats['erreurs']}")

    finally:
        publisher.fermer()

    print("\n" + "="*58)


if __name__ == "__main__":
    main()
