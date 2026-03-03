"""
cleaner.py — Nettoyage et normalisation des annonces immobilières
Étape 2 : Données brutes → données propres et exploitables en base
"""
import re
import logging
from typing import Optional
try:
    from scrapers.models import Annonce
except ModuleNotFoundError:
    from models import Annonce

logger = logging.getLogger(__name__)

# ── Tables de référence ──────────────────────────────────────

VILLES_NORMALISEES = {
    # Lomé et ses quartiers
    "lome": "Lomé", "lomé": "Lomé", "lome togo": "Lomé",
    "adidogome": "Lomé", "adidogomé": "Lomé",
    "agoe": "Lomé", "agoè": "Lomé", "agoe assiyeye": "Lomé",
    "be": "Lomé", "bè": "Lomé",
    "tokoin": "Lomé", "tokoin witi": "Lomé",
    "kegue": "Lomé", "kégué": "Lomé",
    "nyekonakpoe": "Lomé", "nyékonakpoè": "Lomé",
    "cacaveli": "Lomé", "cacavéli": "Lomé",
    "djidjoie": "Lomé", "djidjolé": "Lomé",
    "sagbado": "Lomé", "lanklouvi": "Lomé", "lanklouvi-sagbado": "Lomé",
    "kodjoviakope": "Lomé", "kodjoviakopé": "Lomé",
    "zanguera": "Lomé", "zanguéra": "Lomé",
    "agbalepedo": "Lomé", "agbalépédo": "Lomé",
    "forever": "Lomé",
    # Autres villes
    "kara": "Kara",
    "sokode": "Sokodé", "sokodé": "Sokodé",
    "atakpame": "Atakpamé", "atakpamé": "Atakpamé",
    "kpalime": "Kpalimé", "kpalimé": "Kpalimé",
    "dapaong": "Dapaong",
    "tsevie": "Tsévié", "tsévié": "Tsévié",
    "aneho": "Aného", "aného": "Aného",
    "notsé": "Notsé", "notse": "Notsé",
    "vogan": "Vogan",
}

MOTS_LOCATION = ["louer", "location", "loue", "à louer", "a louer",
                 "/mois", "par mois", "mensuel", "bail", "locations"]
MOTS_VENTE = ["vente", "vendre", "à vendre", "a vendre", "cession"]


# ── Fonctions atomiques ──────────────────────────────────────

def nettoyer_texte(texte: Optional[str]) -> Optional[str]:
    if not texte:
        return None
    texte = re.sub(r"[\r\n\t]+", " ", texte)
    texte = re.sub(r" {2,}", " ", texte)
    texte = re.sub(r"[^\x20-\x7E\u00C0-\u024F]", "", texte)
    return texte.strip() or None


def nettoyer_description(texte: Optional[str]) -> Optional[str]:
    if not texte:
        return None
    texte = re.sub(r"<[^>]+>", " ", texte)           # Supprimer HTML
    texte = nettoyer_texte(texte)
    if not texte:
        return None
    texte = re.sub(r"\+?\d[\d\s\-\(\)]{7,}\d", "[TEL]", texte)  # Masquer tél
    texte = re.sub(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+", "[EMAIL]", texte)
    texte = re.sub(r"([!?.]){2,}", r"\1", texte)
    return texte.strip() or None


def normaliser_ville(texte: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    """Retourne (ville_normalisée, quartier)."""
    if not texte:
        return None, None
    parties = [p.strip() for p in re.split(r"[,\-–|/]", texte) if p.strip()]
    ville, quartier = None, None
    for partie in parties:
        cle = partie.lower().strip()
        if cle in VILLES_NORMALISEES:
            ville = VILLES_NORMALISEES[cle]
        else:
            quartier = partie
    if not ville:
        cle = texte.lower().strip()
        if cle in VILLES_NORMALISEES:
            ville = VILLES_NORMALISEES[cle]
            quartier = None
        elif parties:
            ville = parties[-1].title()
    return ville, quartier


def normaliser_transaction(titre: Optional[str] = None, description: Optional[str] = None,
                           transaction_scraper: Optional[str] = None) -> str:
    """Combine les sources pour déterminer vente/location."""
    if transaction_scraper:
        return transaction_scraper  # Le scraper sait déjà (ex: intendance sections)
    texte = " ".join(s for s in [titre, description] if s).lower()
    for mot in MOTS_LOCATION:
        if mot in texte:
            return "location"
    return "vente"


def valider_coordonnees(lat, lon):
    """Valide les coordonnées GPS pour le Togo (lat 6–11.2, lon -0.2–1.9)."""
    if lat is None or lon is None:
        return None, None
    if not (6.0 <= lat <= 11.2 and -0.2 <= lon <= 1.9):
        return None, None
    return round(lat, 6), round(lon, 6)


# ── Pipeline principal ───────────────────────────────────────

class AnnonceCleaner:
    """Nettoie et normalise une Annonce brute."""

    def nettoyer(self, annonce: Annonce) -> Annonce:
        # 1. Textes
        annonce.titre       = nettoyer_texte(annonce.titre)
        annonce.description = nettoyer_description(annonce.description)
        annonce.adresse     = nettoyer_texte(annonce.adresse)

        # 2. Prix — sanity check
        if annonce.prix is not None:
            if not (10_000 <= annonce.prix <= 10_000_000_000):
                annonce.prix = None
            else:
                annonce.prix = round(annonce.prix, 2)

        # 3. Surface — sanity check
        if annonce.surface is not None and not (5 <= annonce.surface <= 100_000):
            annonce.surface = None

        # 4. Chambres — sanity check
        if annonce.nb_chambres is not None and not (1 <= annonce.nb_chambres <= 20):
            annonce.nb_chambres = None

        # 5. Localisation
        ville_norm, quartier_norm = normaliser_ville(annonce.ville)
        annonce.ville = ville_norm
        if not annonce.quartier and quartier_norm:
            annonce.quartier = quartier_norm
        # Si ville toujours vide, essayer depuis le quartier
        if not annonce.ville and annonce.quartier:
            ville_norm2, _ = normaliser_ville(annonce.quartier)
            annonce.ville = ville_norm2
        annonce.pays = "Togo"

        # 6. Transaction
        annonce.transaction = normaliser_transaction(
            annonce.titre, annonce.description, annonce.transaction
        )

        # 7. GPS
        annonce.latitude, annonce.longitude = valider_coordonnees(
            annonce.latitude, annonce.longitude
        )

        # 8. Images — URLs valides uniquement
        annonce.images = [
            img for img in annonce.images
            if img and img.startswith("http") and "dummy" not in img
        ]

        return annonce

    def nettoyer_liste(self, annonces: list[Annonce]) -> tuple[list[Annonce], dict]:
        propres, stats = [], {"total": len(annonces), "ok": 0, "rejetees": 0}
        for a in annonces:
            try:
                propre = self.nettoyer(a)
                if self._est_valide(propre):
                    propres.append(propre)
                    stats["ok"] += 1
                else:
                    stats["rejetees"] += 1
                    logger.warning(f"Rejetée (données insuffisantes) : {a.url}")
            except Exception as e:
                stats["rejetees"] += 1
                logger.error(f"Erreur nettoyage {a.url}: {e}")

        logger.info(f"🧹 Nettoyage : {stats['ok']}/{stats['total']} valides, {stats['rejetees']} rejetées.")
        return propres, stats

    @staticmethod
    def _est_valide(a: Annonce) -> bool:
        """Minimum requis : url + source + (titre ou description)."""
        return bool(a.url and a.source and (a.titre or a.description))
