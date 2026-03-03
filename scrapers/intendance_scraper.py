"""
intendance_scraper.py — Scraper Intendance Immobilier (intendance.tg)
URLs sources :
  - Ventes    : https://intendance.tg/en-vente/
  - Locations : https://intendance.tg/locations/
  - Meublés   : https://intendance.tg/villasmeubles/
  - Terrains  : https://intendance.tg/terrains/

Structure HTML observée (WordPress + wpresidence theme) :
  - Liste     : article.property-item  →  h2.item-title > a
  - Prix      : .item-price-bottom
  - Ville     : .property-item-location
  - Détail    : h1.page-title
                .price-and-type .price
                .property-meta-box (surface, chambres)
                .wpestate_property_description
                .property_main_image_wrapper img

Lance directement : python scrapers/intendance_scraper.py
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

BASE_URL = "https://intendance.tg"

# Toutes les sections à scraper avec leur type de transaction associé
SECTIONS = [
    {"url": f"{BASE_URL}/en-vente/",      "transaction": "vente",    "label": "Ventes"},
    {"url": f"{BASE_URL}/locations/",     "transaction": "location", "label": "Locations"},
    {"url": f"{BASE_URL}/villasmeubles/", "transaction": "location", "label": "Meublés"},
    {"url": f"{BASE_URL}/terrains/",      "transaction": "vente",    "label": "Terrains"},
]


class IntendanceScraper(BaseScraper):
    """
    Scraper pour intendance.tg — agence immobilière au Togo.
    Site WordPress avec thème wpresidence.
    """

    def __init__(self, max_pages: int = 5, delay: float = 2.5):
        super().__init__(source_name="intendance", delay=delay)
        self.max_pages = max_pages

    # ── Étape 1 : Collecter les URLs ─────────────────────────

    def scraper_section(self, section_url: str, transaction: str) -> List[dict]:
        """
        Collecte les URLs d'annonces depuis une section du site.
        Retourne une liste de dicts {url, transaction}.
        """
        resultats = []

        for page in range(1, self.max_pages + 1):
            # Pagination WordPress : /page/2/, /page/3/...
            url_page = section_url if page == 1 else f"{section_url}page/{page}/"
            logger.info(f"[Intendance] Page {page} → {url_page}")

            soup = self._get_page(url_page)
            if not soup:
                break

            # Sélecteur principal : articles de propriétés wpresidence
            # Chaque annonce est dans un <article class="property-item ...">
            articles = soup.select("article.property-item")

            if not articles:
                # Sélecteurs alternatifs wpresidence
                articles = soup.select(".property_listing, [class*='property-item']")

            if not articles:
                logger.info(f"  Fin des résultats à la page {page}.")
                break

            avant = len(resultats)
            for article in articles:
                # Le lien vers le détail est dans le titre ou l'image
                lien = article.select_one("h2.item-title a, h3.item-title a, .property-title a, a.property_listing")
                if not lien:
                    lien = article.select_one("a[href*='/properties/']")
                if lien:
                    href = lien.get("href", "")
                    if href and href not in [r["url"] for r in resultats]:
                        resultats.append({"url": href, "transaction": transaction})

            logger.info(f"  → {len(resultats) - avant} nouvelles URLs (total: {len(resultats)})")

            # Si on a trouvé moins d'annonces que prévu → dernière page
            if len(articles) < 6:
                break

        return resultats

    def scraper_liste(self) -> List[dict]:
        """Collecte toutes les URLs depuis toutes les sections."""
        tous = []
        for section in SECTIONS:
            logger.info(f"\n Section : {section['label']}")
            resultats = self.scraper_section(section["url"], section["transaction"])
            tous.extend(resultats)
            logger.info(f"   {len(resultats)} URLs dans '{section['label']}'")
        logger.info(f"\n[Intendance] Total : {len(tous)} URLs collectées.")
        return tous

    # ── Étape 2 : Scraper le détail de chaque annonce ────────

    def scraper_detail(self, url: str, transaction_defaut: str = "vente") -> Optional[Annonce]:
        """
        Extrait toutes les informations d'une page de bien intendance.tg.

        Champs extraits depuis la structure wpresidence observée :
        - h1.page-title                → titre
        - .price-and-type .price       → prix
        - .property_categs a           → catégorie / type
        - .property-city a             → ville
        - .property-region a           → quartier
        - .wpestate_property_description → description
        - .property-meta (beds/baths/sqft) → chambres, sdb, surface
        - #property_main_image img     → image principale
        - .property_listing_gallery img → galerie
        - .overview-element (Property Id) → ID externe
        """
        soup = self._get_page(url)
        if not soup:
            return None

        annonce = Annonce(source="intendance", url=url)

        # ── Titre ────────────────────────────────────────────
        for sel in ["h1.page-title", "h1.entry-title", "h1"]:
            el = soup.select_one(sel)
            if el:
                annonce.titre = el.get_text(strip=True)
                break

        # ── Prix ─────────────────────────────────────────────
        # wpresidence affiche le prix dans .price-and-type ou .listing_detail_price
        for sel in [
            ".price-and-type .price",
            ".listing_detail_price",
            ".item-price-bottom",
            "[class*='price']",
        ]:
            el = soup.select_one(sel)
            if el:
                annonce.prix = self._parse_prix(el.get_text())
                if annonce.prix:
                    break

        # ── Localisation ──────────────────────────────────────
        # La ville est dans un lien de type /city/lome/
        ville_el = soup.select_one("a[href*='/city/']")
        if ville_el:
            annonce.ville = ville_el.get_text(strip=True)

        # Le quartier est dans un lien de type /area/...
        quartier_el = soup.select_one("a[href*='/area/']")
        if quartier_el:
            annonce.quartier = quartier_el.get_text(strip=True)

        annonce.pays = "Togo"

        # ── Surface, Chambres, SDB ────────────────────────────
        # wpresidence stocke ces infos dans des spans avec des icônes
        # Structure typique : <li><span class="infosize">500 m2</span></li>

        # Surface : chercher "m2" ou "m²" dans la page
        for el in soup.select("[class*='sqft'], [class*='area'], [class*='size'], [class*='surface']"):
            surface = self._parse_surface(el.get_text())
            if surface:
                annonce.surface = surface
                break

        # Chercher dans les détails structurés (table de caractéristiques)
        for row in soup.select(".listing_detail, .overview-element, .property_detail_summary_info_holder"):
            texte = row.get_text(strip=True).lower()
            if "m2" in texte or "m²" in texte:
                s = self._parse_surface(row.get_text())
                if s:
                    annonce.surface = annonce.surface or s
            if "chambre" in texte or "bedroom" in texte:
                nb = self._parse_chambres(row.get_text())
                if nb:
                    annonce.nb_chambres = annonce.nb_chambres or nb
            if "bain" in texte or "douche" in texte or "wc" in texte:
                nb = self._parse_salles_bain(row.get_text())
                if nb:
                    annonce.nb_salles_bain = annonce.nb_salles_bain or nb

        # Fallback : extraire depuis "4 Bedrooms", "500 m2" dans les metas
        metas = soup.select(".property-meta span, .property-meta div, [class*='bed'], [class*='bath']")
        for meta in metas:
            t = meta.get_text(strip=True)
            annonce.surface     = annonce.surface     or self._parse_surface(t)
            annonce.nb_chambres = annonce.nb_chambres or self._parse_chambres(t)
            annonce.nb_salles_bain = annonce.nb_salles_bain or self._parse_salles_bain(t)

        # ── Description ───────────────────────────────────────
        for sel in [
            ".wpestate_property_description",
            ".property_description_holder",
            "#description",
            ".description",
        ]:
            el = soup.select_one(sel)
            if el:
                annonce.description = el.get_text(strip=True)
                break

        # Fallback surface/chambres depuis description
        if annonce.description:
            annonce.surface        = annonce.surface        or self._parse_surface(annonce.description)
            annonce.nb_chambres    = annonce.nb_chambres    or self._parse_chambres(annonce.description)
            annonce.nb_salles_bain = annonce.nb_salles_bain or self._parse_salles_bain(annonce.description)

        # ── Type de bien & transaction ────────────────────────
        # La catégorie est dans les breadcrumbs ou les labels
        categorie_el = soup.select_one(".property_categs a, [class*='action'] a, .listing-label")
        categorie = categorie_el.get_text(strip=True) if categorie_el else ""

        annonce.type_bien   = self._type_bien_depuis_texte(annonce.titre, categorie, annonce.description)
        annonce.transaction = self._transaction_depuis_texte(annonce.titre, categorie, transaction_defaut)

        # Terrain = toujours vente
        if annonce.type_bien == "terrain":
            annonce.transaction = "vente"

        # ── ID externe ────────────────────────────────────────
        # wpresidence expose "Property Id" dans les détails
        for el in soup.select(".listing_detail, .overview-element"):
            if "property id" in el.get_text(strip=True).lower():
                match = re.search(r"\d+", el.get_text())
                if match:
                    annonce.external_id = match.group()
                    break

        # Fallback : ID depuis l'URL
        if not annonce.external_id:
            m = re.search(r"/properties/([^/]+)/?$", url)
            if m:
                annonce.external_id = m.group(1)

        # ── Images ───────────────────────────────────────────
        images = set()
        for sel in [
            "#property_main_image img",
            ".property_listing_gallery img",
            ".carousel-inner img",
            ".wpestate_listing_gallery img",
            "img[class*='attachment-']",
        ]:
            for img in soup.select(sel):
                src = img.get("src") or img.get("data-src") or img.get("data-lazy-src", "")
                if src and src.startswith("http") and "dummy" not in src:
                    images.add(src)
        annonce.images = list(images)

        logger.debug(f"  Parsé : {annonce.titre[:50] if annonce.titre else 'sans titre'}")
        return annonce

    # ── Point d'entrée ────────────────────────────────────────

    def collecter(self) -> List[Annonce]:
        """Collecte toutes les annonces de toutes les sections."""
        logger.info("[Intendance] Démarrage de la collecte...")
        items = self.scraper_liste()

        annonces = []
        for i, item in enumerate(items, 1):
            logger.info(f"  [{i}/{len(items)}] {item['url']}")
            a = self.scraper_detail(item["url"], item["transaction"])
            if a:
                annonces.append(a)

        logger.info(f" [Intendance] {len(annonces)} annonces collectées.")
        return annonces


# TEST DIRECT : python scrapers/intendance_scraper.py

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    print("\n Test Intendance.tg — section 'Ventes', 1 page\n")
    scraper = IntendanceScraper(max_pages=1, delay=2.5)

    # Tester une seule section pour aller vite
    items = scraper.scraper_section(f"{BASE_URL}/en-vente/", "vente")
    print(f"\n {len(items)} URLs trouvées :")
    for item in items[:5]:
        print(f"   {item['url']}")

    print(f"\n Détail des 3 premières annonces :")
    for i, item in enumerate(items[:3], 1):
        a = scraper.scraper_detail(item["url"], item["transaction"])
        if a:
            print(f"\n  [{i}] {'─'*45}")
            print(f"  Titre       : {a.titre}")
            print(f"  Prix        : {a.prix} {a.devise}")
            print(f"  Type        : {a.type_bien} ({a.transaction})")
            print(f"  Ville       : {a.ville} / {a.quartier}")
            print(f"  Surface     : {a.surface} m²")
            print(f"  Chambres    : {a.nb_chambres}")
            print(f"  SDB         : {a.nb_salles_bain}")
            print(f"  ID externe  : {a.external_id}")
            print(f"  Images      : {len(a.images)}")
            print(f"  Description : {(a.description or '')[:120]}...")
