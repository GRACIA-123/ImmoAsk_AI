"""
coinafrique_scraper.py — Scraper COMPLET CoinAfrique Togo - Toutes annonces immobilier
Scrappe toutes les sous-categories immobilieres pour maximiser la couverture.
Lance : python scrapers/coinafrique_scraper.py
"""
import re
import sys
import os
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

BASE_URL = "https://tg.coinafrique.com"

# Toutes les sous-categories immobilieres de CoinAfrique Togo
CATEGORIES = [
    {"url": f"{BASE_URL}/categorie/villas",               "type_bien": "maison",       "label": "Villas"},
    {"url": f"{BASE_URL}/categorie/terrains",             "type_bien": "terrain",      "label": "Terrains"},
    {"url": f"{BASE_URL}/categorie/appartements",         "type_bien": "appartement",  "label": "Appartements"},
    {"url": f"{BASE_URL}/categorie/immeubles",            "type_bien": "maison",       "label": "Immeubles"},
    {"url": f"{BASE_URL}/categorie/bureaux-et-commerces", "type_bien": "bureau",       "label": "Bureaux & Commerces"},
    {"url": f"{BASE_URL}/categorie/chambres",             "type_bien": "appartement",  "label": "Chambres"},
    {"url": f"{BASE_URL}/categorie/appartements-meubles", "type_bien": "appartement",  "label": "Appartements meubles"},
    {"url": f"{BASE_URL}/categorie/terrains-agricoles",   "type_bien": "terrain",      "label": "Terrains agricoles"},
    {"url": f"{BASE_URL}/categorie/maisons-de-vacances",  "type_bien": "maison",       "label": "Maisons de vacances"},
]


class CoinAfriqueScraper(BaseScraper):
    """Scraper complet CoinAfrique Togo - toutes sous-categories immobilier."""

    def __init__(self, max_pages: int = 50, delay: float = 2.0):
        super().__init__(source_name="coinafrique", delay=delay)
        self.max_pages = max_pages  # 50 pages par categorie = ~4200 annonces max

    # ── Collecte URLs d'une categorie ─────────────────────────

    def scraper_categorie(self, cat_url: str, type_bien: str, label: str) -> List[dict]:
        """Collecte toutes les URLs d'une sous-categorie."""
        resultats = []
        for page in range(1, self.max_pages + 1):
            url_page = f"{cat_url}?page={page}"
            logger.info(f"  [{label}] Page {page}...")

            soup = self._get_page(url_page)
            if not soup:
                break

            cartes = soup.select("a.card-image") or soup.select("a[href*='/annonce/']")
            if not cartes:
                logger.info(f"  [{label}] Fin a la page {page} ({len(resultats)} annonces)")
                break

            avant = len(resultats)
            for carte in cartes:
                href = carte.get("href", "")
                if "/annonce/" in href:
                    url_complete = href if href.startswith("http") else BASE_URL + href
                    if url_complete not in [r["url"] for r in resultats]:
                        resultats.append({"url": url_complete, "type_bien": type_bien})

            nouvelles = len(resultats) - avant
            logger.info(f"  [{label}] Page {page} : +{nouvelles} (total: {len(resultats)})")

            # Si moins de 10 annonces sur la page -> derniere page
            if nouvelles < 10:
                break

        return resultats

    def scraper_liste(self) -> List[dict]:
        """Collecte les URLs de TOUTES les sous-categories."""
        tous = []
        urls_vues = set()

        for cat in CATEGORIES:
            logger.info(f"\nCategorie : {cat['label']}")
            items = self.scraper_categorie(cat["url"], cat["type_bien"], cat["label"])

            # Deduplication inter-categories
            avant = len(tous)
            for item in items:
                if item["url"] not in urls_vues:
                    tous.append(item)
                    urls_vues.add(item["url"])

            logger.info(f"  -> {len(tous) - avant} nouvelles / {len(items) - (len(tous) - avant)} doublons inter-categories")

        logger.info(f"\n[CoinAfrique] TOTAL : {len(tous)} URLs uniques collectees")
        return tous

    # ── Scraper le detail d'une annonce ──────────────────────

    def scraper_detail(self, url: str, type_bien_defaut: str = None) -> Optional[Annonce]:
        """Extrait toutes les infos d'une annonce."""
        soup = self._get_page(url)
        if not soup:
            return None

        annonce = Annonce(source="coinafrique", url=url)

        # Type de bien : depuis l'URL (fiable) ou depuis le parametre
        m_cat = re.search(r"/annonce/([^/]+)/", url)
        cat_url = m_cat.group(1) if m_cat else ""
        CAT_MAP = {
            "terrains": "terrain", "terrains-agricoles": "terrain",
            "villas": "maison", "maisons-de-vacances": "maison", "immeubles": "maison",
            "appartements": "appartement", "appartements-meubles": "appartement", "chambres": "appartement",
            "bureaux-et-commerces": "bureau",
        }
        annonce.type_bien = CAT_MAP.get(cat_url) or type_bien_defaut

        # ID externe depuis l'URL
        m_id = re.search(r"-(\d{6,})$", url)
        if m_id:
            annonce.external_id = m_id.group(1)

        # Titre
        for sel in ["h1.title", "h1", ".ad-title"]:
            el = soup.select_one(sel)
            if el:
                annonce.titre = el.get_text(strip=True)
                break

        # Prix
        for sel in [".price", ".ad-price", "[class*='price']"]:
            el = soup.select_one(sel)
            if el:
                annonce.prix = self._parse_prix(el.get_text())
                if annonce.prix:
                    break

        # Localisation
        ville_trouvee = False
        for sel in ["span.ad__location", ".ad-location", "[class*='location'] span"]:
            el = soup.select_one(sel)
            if el:
                loc = el.get_text(strip=True)
                if loc:
                    parties = [p.strip() for p in loc.split(",")]
                    if len(parties) >= 2:
                        annonce.quartier = parties[0]
                        annonce.ville    = parties[1]
                    else:
                        annonce.ville = loc
                    ville_trouvee = True
                    break

        # Fallback ville depuis le titre
        if not ville_trouvee and annonce.titre:
            m_ville = re.search(
                r"\b(?:a|au|de)\s+([A-Za-z\u00C0-\u024F][a-z\u00C0-\u024F]+"
                r"(?:[\s\-][A-Za-z\u00C0-\u024F][a-z\u00C0-\u024F]+)*)",
                annonce.titre, re.IGNORECASE
            )
            if m_ville:
                annonce.ville = m_ville.group(1).strip()

        annonce.pays = "Togo"

        # Description
        for sel in [".ad-description", ".description", "[class*='description']"]:
            el = soup.select_one(sel)
            if el:
                annonce.description = el.get_text(strip=True)
                break

        # Surface, chambres, SDB depuis description + titre
        for source in [annonce.description, annonce.titre]:
            annonce.surface        = annonce.surface        or self._parse_surface(source)
            annonce.nb_chambres    = annonce.nb_chambres    or self._parse_chambres(source)
            annonce.nb_salles_bain = annonce.nb_salles_bain or self._parse_salles_bain(source)

        # Transaction
        annonce.transaction = self._transaction_depuis_texte(annonce.titre, annonce.description)
        if annonce.type_bien == "terrain":
            annonce.transaction = "vente"

        # Type bien fallback
        if not annonce.type_bien:
            annonce.type_bien = self._type_bien_depuis_texte(annonce.titre, annonce.description)

        # Images
        annonce.images = list({
            img.get("src") or img.get("data-src", "")
            for img in soup.select(".ad-images img, .carousel img, [class*='image'] img")
            if img.get("src") or img.get("data-src")
        })

        return annonce

    def collecter(self) -> List[Annonce]:
        """Collecte TOUTES les annonces immobilieres CoinAfrique Togo."""
        logger.info("[CoinAfrique] Demarrage collecte complete...")
        items = self.scraper_liste()

        annonces = []
        for i, item in enumerate(items, 1):
            if i % 50 == 0:
                logger.info(f"  Progression : {i}/{len(items)} ({len(annonces)} collectees)")
            a = self.scraper_detail(item["url"], item.get("type_bien"))
            if a:
                annonces.append(a)

        logger.info(f"[CoinAfrique] Termine : {len(annonces)} annonces collectees.")
        return annonces


# ── TEST DIRECT ───────────────────────────────────────────────
if __name__ == "__main__":
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s"
    )

    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--pages",  type=int, default=2,    help="Nb pages par categorie (defaut: 2)")
    parser.add_argument("--detail", type=int, default=3,    help="Nb annonces a afficher en detail (defaut: 3)")
    parser.add_argument("--delay",  type=float, default=2.0, help="Delai entre requetes (defaut: 2.0s)")
    parser.add_argument("--full",   action="store_true",    help="Collecte complete (toutes les pages)")
    args = parser.parse_args()

    max_pages = 50 if args.full else args.pages

    print(f"\n{'='*55}")
    print(f"  CoinAfrique Scraper - {len(CATEGORIES)} categories")
    print(f"  Max pages : {max_pages} | Delai : {args.delay}s")
    print(f"{'='*55}\n")

    scraper = CoinAfriqueScraper(max_pages=max_pages, delay=args.delay)

    # Collecte des URLs
    print("ETAPE 1 : Collecte des URLs...")
    items = scraper.scraper_liste()

    print(f"\n{'─'*55}")
    print(f"  TOTAL URLs collectees : {len(items)}")
    print(f"{'─'*55}")

    # Repartition par type
    from collections import Counter
    repartition = Counter(i["type_bien"] for i in items)
    for type_bien, nb in sorted(repartition.items()):
        print(f"  {type_bien:<15} : {nb} annonces")

    # Detail des premieres annonces
    print(f"\nETAPE 2 : Detail des {args.detail} premieres annonces...")
    for i, item in enumerate(items[:args.detail], 1):
        a = scraper.scraper_detail(item["url"], item["type_bien"])
        if a:
            print(f"\n  [{i}/{args.detail}] {'─'*40}")
            print(f"  Titre       : {a.titre}")
            print(f"  Prix        : {a.prix} {a.devise}")
            print(f"  Type        : {a.type_bien} ({a.transaction})")
            print(f"  Ville       : {a.ville} / {a.quartier}")
            print(f"  Surface     : {a.surface} m2")
            print(f"  Chambres    : {a.nb_chambres}")
            print(f"  Images      : {len(a.images)}")

    print(f"\n{'='*55}")
    print(f"  Scraper operationnel !")
    print(f"  Pour collecte complete : python scrapers/coinafrique_scraper.py --full")
    print(f"{'='*55}\n")