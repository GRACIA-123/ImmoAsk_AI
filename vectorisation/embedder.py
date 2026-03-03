"""
embedder.py — Etape 3 : Vectorisation des annonces immobilieres
Transforme chaque annonce en vecteur numerique pour la recherche semantique.

Modele utilise : paraphrase-multilingual-MiniLM-L12-v2
  - Supporte le francais nativement
  - Leger (420MB) et rapide
  - Produit des vecteurs de 384 dimensions

Installation : pip install sentence-transformers
"""
import re
import logging
from typing import Optional
import numpy as np

logger = logging.getLogger(__name__)

MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"
_model = None  # Singleton — charge une seule fois


def get_model():
    """Charge le modele une seule fois (lazy loading)."""
    global _model
    if _model is None:
        logger.info(f"Chargement du modele '{MODEL_NAME}'...")
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer(MODEL_NAME)
        logger.info("Modele pret.")
    return _model


def construire_texte(annonce: dict) -> str:
    """
    Construit le texte a vectoriser depuis les champs d'une annonce.
    Combine les champs les plus importants avec des poids implicites
    en repetant les infos cles.
    """
    parties = []

    # Titre (poids fort — repete 2 fois)
    if annonce.get("titre"):
        parties.append(annonce["titre"])
        parties.append(annonce["titre"])

    # Type de bien + transaction
    type_bien   = annonce.get("type_bien") or ""
    transaction = annonce.get("type_transaction") or annonce.get("transaction") or ""
    if type_bien or transaction:
        parties.append(f"{type_bien} {transaction}".strip())

    # Localisation
    ville    = annonce.get("ville") or ""
    quartier = annonce.get("quartier") or ""
    if ville or quartier:
        parties.append(f"{quartier} {ville} Togo".strip())

    # Caracteristiques
    prix = annonce.get("prix")
    if prix:
        if prix >= 1_000_000:
            parties.append(f"prix {prix/1_000_000:.1f} millions FCFA")
        else:
            parties.append(f"prix {int(prix):,} FCFA")

    surface = annonce.get("surface")
    if surface:
        parties.append(f"{int(surface)} m2")

    chambres = annonce.get("nb_chambres")
    if chambres:
        parties.append(f"{chambres} chambres")

    # Description (tronquee a 300 chars)
    desc = annonce.get("description") or ""
    if desc:
        desc_propre = re.sub(r"\s+", " ", desc).strip()
        parties.append(desc_propre[:300])

    texte = " | ".join(p for p in parties if p)
    return texte or "annonce immobiliere togo"


def vectoriser(texte: str) -> np.ndarray:
    """Transforme un texte en vecteur numpy."""
    model = get_model()
    vecteur = model.encode(texte, normalize_embeddings=True)
    return vecteur


def vectoriser_annonce(annonce: dict) -> Optional[np.ndarray]:
    """Vectorise une annonce complete depuis un dict."""
    try:
        texte = construire_texte(annonce)
        return vectoriser(texte)
    except Exception as e:
        logger.error(f"Erreur vectorisation annonce {annonce.get('id')}: {e}")
        return None


def vectoriser_requete(requete: str) -> np.ndarray:
    """
    Vectorise une requete utilisateur en langage naturel.
    Ex: "villa 4 chambres a louer a Lome pas cher"
    """
    return vectoriser(requete)
