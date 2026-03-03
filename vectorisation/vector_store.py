"""
vector_store.py — Stockage et recherche des vecteurs avec ChromaDB
ChromaDB est une base de donnees vectorielle legere et locale.

Installation : pip install chromadb

Fonctionnement :
  1. Chaque annonce est vectorisee et stockee dans ChromaDB
  2. Pour une requete utilisateur : vectoriser -> chercher les plus proches
  3. Retourner les N annonces les plus semantiquement proches
"""
import os
import logging
import numpy as np
from typing import List, Optional

logger = logging.getLogger(__name__)

CHROMA_DIR  = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "chromadb")
COLLECTION  = "annonces_immoask"


class VectorStore:
    """Gestionnaire ChromaDB pour les annonces ImmoAsk IA."""

    def __init__(self, persist_dir: str = CHROMA_DIR):
        self.persist_dir = persist_dir
        os.makedirs(persist_dir, exist_ok=True)
        self._collection = None
        self._client     = None
        self._init()

    def _init(self):
        """Initialise ChromaDB."""
        import chromadb
        self._client = chromadb.PersistentClient(path=self.persist_dir)
        self._collection = self._client.get_or_create_collection(
            name=COLLECTION,
            metadata={"hnsw:space": "cosine"}  # Distance cosinus (mieux pour texte)
        )
        logger.info(f"ChromaDB initialise : {self._collection.count()} vecteurs en cache")

    def ajouter(self, annonce_id: int, vecteur: np.ndarray, metadata: dict) -> bool:
        """Ajoute un vecteur dans ChromaDB."""
        try:
            # ChromaDB attend des listes de float
            embedding = vecteur.tolist() if hasattr(vecteur, "tolist") else list(vecteur)

            # Nettoyer la metadata (ChromaDB n'accepte que str/int/float/bool)
            meta_propre = {}
            for k, v in metadata.items():
                if v is None:
                    meta_propre[k] = ""
                elif isinstance(v, (str, int, float, bool)):
                    meta_propre[k] = v
                else:
                    meta_propre[k] = str(v)

            self._collection.upsert(
                ids        = [str(annonce_id)],
                embeddings = [embedding],
                metadatas  = [meta_propre],
            )
            return True
        except Exception as e:
            logger.error(f"Erreur ajout vecteur {annonce_id}: {e}")
            return False

    def rechercher(
        self,
        vecteur_requete: np.ndarray,
        n_resultats: int = 10,
        filtres: dict = None
    ) -> List[dict]:
        """
        Recherche semantique : retourne les N annonces les plus proches.

        filtres : dict de conditions exactes, ex:
            {"ville": "Lome", "type_bien": "maison"}
        """
        try:
            embedding = vecteur_requete.tolist() if hasattr(vecteur_requete, "tolist") else list(vecteur_requete)

            kwargs = {
                "query_embeddings": [embedding],
                "n_results": min(n_resultats, max(1, self._collection.count())),
                "include": ["metadatas", "distances"],
            }

            # Filtres optionnels
            if filtres:
                where = {}
                for k, v in filtres.items():
                    if v:
                        where[k] = {"$eq": str(v)}
                if where:
                    kwargs["where"] = where if len(where) == 1 else {"$and": [{k: v} for k, v in where.items()]}

            resultats = self._collection.query(**kwargs)

            annonces = []
            if resultats and resultats["metadatas"]:
                for meta, dist in zip(resultats["metadatas"][0], resultats["distances"][0]):
                    score = round(1 - dist, 3)  # Convertir distance -> similarite
                    annonces.append({**meta, "score_similarite": score})

            return annonces

        except Exception as e:
            logger.error(f"Erreur recherche : {e}")
            return []

    def count(self) -> int:
        """Nombre de vecteurs dans la collection."""
        return self._collection.count()

    def ids_existants(self) -> set:
        """Retourne les IDs deja vectorises (pour eviter de revectoriser)."""
        try:
            tous = self._collection.get(include=[])
            return set(tous["ids"])
        except Exception:
            return set()
