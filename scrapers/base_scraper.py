"""
base_scraper.py — Classe de base commune à tous les scrapers
Centralise les fonctions HTTP, parsing et utilitaires partagés.
"""
import re
import time
import random
import logging
import requests
from bs4 import BeautifulSoup
from typing import Optional

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


class BaseScraper:
    """Classe de base pour tous les scrapers ImmoAsk IA."""

    def __init__(self, source_name: str, delay: float = 2.0):
        self.source_name = source_name
        self.delay = delay
        self.session = requests.Session()
        self.session.headers.update(HEADERS)

    # ── HTTP ────────────────────────────────────────────────

    def _get_page(self, url: str) -> Optional[BeautifulSoup]:
        """Récupère une page et retourne un objet BeautifulSoup."""
        try:
            time.sleep(self.delay + random.uniform(0.5, 1.5))
            response = self.session.get(url, timeout=15)
            response.raise_for_status()
            return BeautifulSoup(response.text, "html.parser")
        except requests.HTTPError as e:
            logger.error(f"[{self.source_name}] HTTP {e.response.status_code} — {url}")
            return None
        except requests.RequestException as e:
            logger.error(f"[{self.source_name}] Erreur réseau — {url}: {e}")
            return None

    def _texte(self, soup: BeautifulSoup, selector: str) -> Optional[str]:
        """Extrait le texte d'un élément CSS."""
        el = soup.select_one(selector)
        return el.get_text(strip=True) if el else None

    # ── Parsing commun ──────────────────────────────────────

    def _parse_prix(self, texte: Optional[str]) -> Optional[float]:
        """Extrait un nombre depuis un texte de prix (ex: '35 000 000 FCFA' → 35000000.0)."""
        if not texte:
            return None
        # Gérer abréviations k et M
        texte = re.sub(r"(\d+(?:[.,]\d+)?)\s*millions?", lambda m: str(float(m.group(1).replace(",", ".")) * 1_000_000), texte, flags=re.IGNORECASE)
        texte = re.sub(r"(\d+(?:[.,]\d+)?)\s*k\b", lambda m: str(float(m.group(1).replace(",", ".")) * 1_000), texte, flags=re.IGNORECASE)
        # Extraire les chiffres en supprimant séparateurs de milliers
        chiffres = re.sub(r"[\s.](?=\d{3})", "", texte)
        chiffres = re.sub(r"[^\d]", "", chiffres)
        if not chiffres:
            return None
        val = float(chiffres)
        return val if 10_000 <= val <= 10_000_000_000 else None

    def _parse_surface(self, texte: Optional[str]) -> Optional[float]:
        """Extrait une surface en m²."""
        if not texte:
            return None
        match = re.search(r"(\d+(?:[.,]\d+)?)\s*m[²2]?", texte, re.IGNORECASE)
        if match:
            val = float(match.group(1).replace(",", "."))
            return val if 5 <= val <= 100_000 else None
        return None

    def _parse_chambres(self, texte: Optional[str]) -> Optional[int]:
        """Extrait le nombre de chambres."""
        if not texte:
            return None
        # Format F3, F4...
        match = re.search(r"\bf\s*(\d)\b", texte, re.IGNORECASE)
        if match:
            return int(match.group(1))
        # X chambres / pièces / bedrooms
        match = re.search(r"(\d+)\s*(?:chambre|pi[èe]ce|bedroom|room|ch\.?)", texte, re.IGNORECASE)
        if match:
            nb = int(match.group(1))
            return nb if 1 <= nb <= 20 else None
        return None

    def _parse_salles_bain(self, texte: Optional[str]) -> Optional[int]:
        """Extrait le nombre de salles de bain."""
        if not texte:
            return None
        match = re.search(r"(\d+)\s*(?:salle[s]?\s*de\s*bain|sdb|bain|douche)", texte, re.IGNORECASE)
        if match:
            nb = int(match.group(1))
            return nb if 1 <= nb <= 10 else None
        return None

    def _transaction_depuis_texte(self, *sources: str) -> str:
        """Détermine vente/location depuis plusieurs sources texte."""
        texte = " ".join(s for s in sources if s).lower()
        if any(m in texte for m in ["louer", "location", "loue", "à louer", "/mois", "par mois", "mensuel", "locations"]):
            return "location"
        return "vente"

    def _type_bien_depuis_texte(self, *sources: str) -> Optional[str]:
        """Normalise le type de bien depuis plusieurs sources texte."""
        texte = " ".join(s for s in sources if s).lower()
        mapping = [
            (["studio"],                       "appartement"),
            (["appartement", "appart"],        "appartement"),
            (["duplex"],                       "appartement"),
            (["villa", "maison", "bungalow"],  "maison"),
            (["terrain", "parcelle", "lot"],   "terrain"),
            (["bureau", "local", "boutique", "entrepôt", "magasin"], "bureau"),
        ]
        for mots, type_bien in mapping:
            if any(m in texte for m in mots):
                return type_bien
        return None
