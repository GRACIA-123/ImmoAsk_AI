"""
immoask_scraper.py — Scraper ImmoAsk.com Togo
Site Next.js avec chargement JavaScript — utilise Selenium.

URLs sources observees sur le site :
  Locations : /tg/locations-immobilieres/{categorie}
  Ventes    : /tg/ventes-immobilieres/{categorie}
  Baux      : /tg/baux-immobiliers/{categorie}
  Detail    : /tg/locations-immobilieres/{cat}/{ville}/{quartier}/{id}
              /tg/ventes-immobilieres/{cat}/{ville}/{quartier}/{id}

Lance : python scrapers/immoask_scraper.py
"""
import re
import sys
import os
import time
import logging
from typing import List, Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    from scrapers.base_scraper import BaseScraper
    from scrapers.models import Annonce
except ModuleNotFoundError:
    from base_scraper import BaseScraper
    from models import Annonce

logger = logging.getLogger(__name__)

BASE_URL = "https://www.immoask.com"

# Toutes les sections du site avec leur transaction
SECTIONS = [
    # Locations
    {"url": f"{BASE_URL}/tg/locations-immobilieres/appartement",       "transaction": "location", "type_bien": "appartement", "label": "Appartements location"},
    {"url": f"{BASE_URL}/tg/locations-immobilieres/villa",             "transaction": "location", "type_bien": "maison",      "label": "Villas location"},
    {"url": f"{BASE_URL}/tg/locations-immobilieres/maison",            "transaction": "location", "type_bien": "maison",      "label": "Maisons location"},
    {"url": f"{BASE_URL}/tg/locations-immobilieres/appartement-meuble","transaction": "location", "type_bien": "appartement", "label": "Apparts meubles"},
    {"url": f"{BASE_URL}/tg/locations-immobilieres/villa-meublee",     "transaction": "location", "type_bien": "maison",      "label": "Villas meublees"},
    {"url": f"{BASE_URL}/tg/locations-immobilieres/studio",            "transaction": "location", "type_bien": "appartement", "label": "Studios"},
    {"url": f"{BASE_URL}/tg/locations-immobilieres/chambre-salon",     "transaction": "location", "type_bien": "appartement", "label": "Chambres salon"},
    {"url": f"{BASE_URL}/tg/locations-immobilieres/bureau",            "transaction": "location", "type_bien": "bureau",      "label": "Bureaux location"},
    {"url": f"{BASE_URL}/tg/locations-immobilieres/magasin",           "transaction": "location", "type_bien": "bureau",      "label": "Magasins"},
    # Ventes
    {"url": f"{BASE_URL}/tg/ventes-immobilieres/terrain",             "transaction": "vente",    "type_bien": "terrain",     "label": "Terrains vente"},
    {"url": f"{BASE_URL}/tg/ventes-immobilieres/terrain-urbain",      "transaction": "vente",    "type_bien": "terrain",     "label": "Terrains urbains"},
    {"url": f"{BASE_URL}/tg/ventes-immobilieres/villa",               "transaction": "vente",    "type_bien": "maison",      "label": "Villas vente"},
    {"url": f"{BASE_URL}/tg/ventes-immobilieres/maison",              "transaction": "vente",    "type_bien": "maison",      "label": "Maisons vente"},
    {"url": f"{BASE_URL}/tg/ventes-immobilieres/appartement",         "transaction": "vente",    "type_bien": "appartement", "label": "Appartements vente"},
    {"url": f"{BASE_URL}/tg/ventes-immobilieres/immeuble",            "transaction": "vente",    "type_bien": "maison",      "label": "Immeubles vente"},
]


def creer_driver():
    """Cree un driver Chrome headless."""
    from selenium import webdriver
    from selenium.webdriver.chrome.service import Service
    from webdriver_manager.chrome import ChromeDriverManager

    options = webdriver.ChromeOptions()
    options.add_argument("--headless")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--window-size=1920,1080")
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
    options.add_experimental_option("excludeSwitches", ["enable-automation"])

    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=options)
    return driver


class ImmoAskScraper:
    """Scraper pour immoask.com Togo — site Next.js avec Selenium."""

    def __init__(self, max_pages: int = 5, delay: float = 3.0):
        self.max_pages = max_pages
        self.delay     = delay
        self.driver    = creer_driver()
        self.source    = "immoask"

    def _attendre_chargement(self, secondes: float = 4.0):
        """Attend que le JS charge les annonces."""
        time.sleep(secondes)

    def _extraire_urls_page(self) -> List[str]:
        """
        Extrait les URLs d'annonces depuis la page courante.
        ImmoAsk utilise des liens de type :
          /tg/locations-immobilieres/villa/lome/agoe/1234
          /tg/ventes-immobilieres/terrain/lome/baguida/5678
        """
        from selenium.webdriver.common.by import By
        urls = []
        try:
            liens = self.driver.find_elements(By.TAG_NAME, "a")
            for lien in liens:
                href = lien.get_attribute("href") or ""
                # URL de detail : contient /tg/ + categorie + /ville/ + id numerique
                if re.search(
                    r"/tg/(?:locations-immobilieres|ventes-immobilieres|baux-immobiliers)/[^/]+/[^/]+/[^/]+/\d+",
                    href
                ):
                    if href not in urls:
                        urls.append(href)
        except Exception as e:
            logger.error(f"Erreur extraction URLs : {e}")
        return urls

    def _aller_page_suivante(self) -> bool:
        """
        Clique sur le bouton 'page suivante' si disponible.
        Retourne True si on a pu avancer, False sinon.
        """
        from selenium.webdriver.common.by import By
        try:
            # ImmoAsk utilise des boutons de pagination avec aria-label ou texte
            selecteurs = [
                "//button[contains(@aria-label,'suivant') or contains(@aria-label,'next')]",
                "//a[contains(@aria-label,'suivant') or contains(@aria-label,'next')]",
                "//button[contains(text(),'Suivant') or contains(text(),'Next') or contains(text(),'>')]",
                "//*[contains(@class,'pagination')]//a[last()]",
                "//*[contains(@class,'next')]",
            ]
            for sel in selecteurs:
                elements = self.driver.find_elements(By.XPATH, sel)
                for el in elements:
                    if el.is_displayed() and el.is_enabled():
                        self.driver.execute_script("arguments[0].click();", el)
                        self._attendre_chargement(3)
                        return True
        except Exception as e:
            logger.debug(f"Pagination : {e}")
        return False

    def scraper_section(self, section: dict) -> List[dict]:
        """Collecte les URLs d'une section."""
        resultats = []
        urls_vues = set()
        url_section = section["url"]

        logger.info(f"  [{section['label']}] -> {url_section}")

        try:
            self.driver.get(url_section)
            self._attendre_chargement(5)  # Attendre le JS

            for page in range(1, self.max_pages + 1):
                urls_page = self._extraire_urls_page()
                nouvelles = 0
                for url in urls_page:
                    if url not in urls_vues:
                        resultats.append({
                            "url":         url,
                            "transaction": section["transaction"],
                            "type_bien":   section["type_bien"],
                        })
                        urls_vues.add(url)
                        nouvelles += 1

                logger.info(f"    Page {page} : +{nouvelles} URLs (total section: {len(resultats)})")

                if nouvelles == 0:
                    break
                if page < self.max_pages:
                    if not self._aller_page_suivante():
                        break

        except Exception as e:
            logger.error(f"  Erreur section {section['label']} : {e}")

        return resultats

    def scraper_liste(self) -> List[dict]:
        """Collecte les URLs de toutes les sections."""
        tous = []
        urls_vues = set()

        for section in SECTIONS:
            items = self.scraper_section(section)
            avant = len(tous)
            for item in items:
                if item["url"] not in urls_vues:
                    tous.append(item)
                    urls_vues.add(item["url"])
            logger.info(f"  [{section['label']}] : {len(tous) - avant} nouvelles URLs")

        logger.info(f"[ImmoAsk] TOTAL : {len(tous)} URLs collectees")
        return tous

    def scraper_detail(self, url: str, transaction: str = "vente") -> Optional[Annonce]:
        """
        Extrait le detail d'une annonce ImmoAsk.
        Structure observee sur le site :
          - Titre    : h1 ou .property-title
          - Prix     : element avec FCFA
          - Ville    : breadcrumb ou meta
          - Quartier : dans l'URL ou breadcrumb
          - Surface  : element avec m2
          - Chambres : element avec icone chambre
          - Description : div description
        """
        from selenium.webdriver.common.by import By

        try:
            self.driver.get(url)
            self._attendre_chargement(4)
        except Exception as e:
            logger.error(f"Erreur chargement {url} : {e}")
            return None

        annonce = Annonce(source="immoask", url=url)

        # ID et info depuis l'URL
        # Ex: /tg/locations-immobilieres/villa/lome/agoe/1234
        m = re.search(r"/(\d+)/?$", url)
        if m:
            annonce.external_id = m.group(1)

        m_loc = re.search(
            r"/(?:locations-immobilieres|ventes-immobilieres|baux-immobiliers)"
            r"/([^/]+)/([^/]+)/([^/]+)/\d+",
            url
        )
        if m_loc:
            annonce.ville    = m_loc.group(2).replace("-", " ").title()
            annonce.quartier = m_loc.group(3).replace("-", " ").title()

        annonce.pays        = "Togo"
        annonce.transaction = transaction

        # Titre — chercher h1 en priorite
        try:
            for sel in ["h1", "[class*='title']", "[class*='heading']"]:
                els = self.driver.find_elements(By.CSS_SELECTOR, sel)
                for el in els:
                    texte = el.text.strip()
                    if texte and len(texte) > 5:
                        annonce.titre = texte
                        break
                if annonce.titre:
                    break
        except Exception:
            pass

        # Fallback titre depuis le titre de la page
        if not annonce.titre:
            annonce.titre = self.driver.title.split("|")[0].strip()

        # Prix — chercher FCFA dans la page
        try:
            page_text = self.driver.find_element(By.TAG_NAME, "body").text
            # Pattern prix : "150 000 FCFA" ou "1 500 000 FCFA/mois"
            m_prix = re.search(r"([\d\s]{3,})\s*FCFA", page_text)
            if m_prix:
                prix_str = re.sub(r"\s", "", m_prix.group(1))
                val = float(prix_str)
                if 10_000 <= val <= 10_000_000_000:
                    annonce.prix = val
        except Exception:
            pass

        # Description
        try:
            for sel in [
                "[class*='description']",
                "[class*='detail']",
                "article",
                "main p",
            ]:
                els = self.driver.find_elements(By.CSS_SELECTOR, sel)
                for el in els:
                    texte = el.text.strip()
                    if texte and len(texte) > 30:
                        annonce.description = texte[:2000]
                        break
                if annonce.description:
                    break
        except Exception:
            pass

        # Surface et chambres depuis tout le texte de la page
        try:
            texte_page = self.driver.find_element(By.TAG_NAME, "body").text
            # Surface
            m_surf = re.search(r"(\d+(?:[.,]\d+)?)\s*m[²2]", texte_page)
            if m_surf:
                val = float(m_surf.group(1).replace(",", "."))
                if 5 <= val <= 100_000:
                    annonce.surface = val
            # Chambres
            m_ch = re.search(r"(\d+)\s*(?:chambre|bedroom|piece|pi[eè]ce)", texte_page, re.IGNORECASE)
            if m_ch:
                nb = int(m_ch.group(1))
                if 1 <= nb <= 20:
                    annonce.nb_chambres = nb
        except Exception:
            pass

        # Images
        try:
            imgs = self.driver.find_elements(By.CSS_SELECTOR, "img[src*='immoask'], img[src*='upload'], img[class*='property']")
            annonce.images = [img.get_attribute("src") for img in imgs if img.get_attribute("src")]
        except Exception:
            pass

        logger.debug(f"  Scraped: {annonce.titre} | {annonce.prix} FCFA | {annonce.ville}")
        return annonce

    def collecter(self) -> List[Annonce]:
        """Collecte toutes les annonces ImmoAsk."""
        logger.info("[ImmoAsk] Demarrage collecte...")
        try:
            items = self.scraper_liste()
            annonces = []
            for i, item in enumerate(items, 1):
                if i % 20 == 0:
                    logger.info(f"  Progression : {i}/{len(items)}")
                a = self.scraper_detail(item["url"], item.get("transaction", "vente"))
                if a:
                    annonces.append(a)
            logger.info(f"[ImmoAsk] Termine : {len(annonces)} annonces.")
            return annonces
        finally:
            self.driver.quit()


# ── TEST DIRECT ───────────────────────────────────────────────
if __name__ == "__main__":
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    print("\nTest ImmoAsk Scraper - 2 pages, detail des 3 premieres\n")
    scraper = ImmoAskScraper(max_pages=2, delay=3.0)

    try:
        items = scraper.scraper_liste()
        print(f"\n{len(items)} URLs trouvees :")
        for item in items[:5]:
            print(f"  {item['url']}")

        print(f"\nDetail des 3 premieres :")
        for i, item in enumerate(items[:3], 1):
            a = scraper.scraper_detail(item["url"], item["transaction"])
            if a:
                print(f"\n  [{i}] {'─'*40}")
                print(f"  Titre    : {a.titre}")
                print(f"  Prix     : {a.prix} FCFA")
                print(f"  Type     : {a.type_bien} ({a.transaction})")
                print(f"  Ville    : {a.ville} / {a.quartier}")
                print(f"  Surface  : {a.surface} m2")
                print(f"  Chambres : {a.nb_chambres}")
    finally:
        scraper.driver.quit()