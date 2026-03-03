"""
search.py — Moteur de recherche semantique ImmoAsk IA
Interface principale pour chercher des annonces en langage naturel.

Exemples de requetes :
  "villa 4 chambres avec piscine a louer a Lome"
  "terrain pas cher a Agoe bord goudron"
  "appartement meuble 2 chambres moins de 200000 FCFA"
  "bureau a louer Lome centre ville"
"""
import logging
from typing import List, Optional

logger = logging.getLogger(__name__)


class RechercheImmoAsk:
    """
    Moteur de recherche semantique pour les annonces immobilieres.
    Combine recherche vectorielle (similarite) + filtres SQL (exact).
    """

    def __init__(self, db=None, vector_store=None):
        self.db = db
        self.vs = vector_store

    @classmethod
    def depuis_config(cls):
        """Cree une instance complete depuis la config par defaut."""
        import sys, os
        sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
        from scrapers.database        import Database
        from vectorisation.vector_store import VectorStore
        return cls(db=Database(), vector_store=VectorStore())

    # ── Indexation ────────────────────────────────────────────

    def indexer_toutes(self, batch_size: int = 50) -> dict:
        """
        Vectorise toutes les annonces non encore indexees.
        A lancer apres chaque collecte de nouvelles annonces.
        """
        from vectorisation.embedder import vectoriser_annonce, construire_texte

        ids_deja = self.vs.ids_existants()
        annonces = self.db.get_all()
        a_indexer = [a for a in annonces if str(a["id"]) not in ids_deja]

        logger.info(f"Indexation : {len(a_indexer)} nouvelles annonces a vectoriser "
                    f"({len(ids_deja)} deja indexees)")

        ok, erreurs = 0, 0
        for i, annonce in enumerate(a_indexer, 1):
            vecteur = vectoriser_annonce(annonce)
            if vecteur is not None:
                meta = {
                    "id":          annonce["id"],
                    "titre":       annonce.get("titre") or "",
                    "prix":        annonce.get("prix") or 0,
                    "ville":       annonce.get("ville") or "",
                    "quartier":    annonce.get("quartier") or "",
                    "type_bien":   annonce.get("type_bien") or "",
                    "transaction": annonce.get("type_transaction") or "",
                    "surface":     annonce.get("surface") or 0,
                    "chambres":    annonce.get("nb_chambres") or 0,
                    "source":      annonce.get("source") or "",
                    "url":         annonce.get("url") or "",
                }
                if self.vs.ajouter(annonce["id"], vecteur, meta):
                    ok += 1
                else:
                    erreurs += 1
            else:
                erreurs += 1

            if i % batch_size == 0:
                logger.info(f"  Progression : {i}/{len(a_indexer)} ({ok} ok)")

        logger.info(f"Indexation terminee : {ok} indexees / {erreurs} erreurs")
        logger.info(f"Total vecteurs en base : {self.vs.count()}")
        return {"indexees": ok, "erreurs": erreurs, "total": self.vs.count()}

    # ── Recherche ─────────────────────────────────────────────

    def rechercher(
        self,
        requete: str,
        n: int = 10,
        ville: str = None,
        type_bien: str = None,
        transaction: str = None,
        prix_max: float = None,
    ) -> List[dict]:
        """
        Recherche semantique principale.

        Args:
            requete    : Texte en langage naturel
            n          : Nombre de resultats
            ville      : Filtrer par ville exacte
            type_bien  : 'maison', 'appartement', 'terrain', 'bureau'
            transaction: 'vente' ou 'location'
            prix_max   : Prix maximum en FCFA

        Returns:
            Liste de dicts avec score_similarite
        """
        from vectorisation.embedder import vectoriser_requete

        logger.info(f"Recherche : '{requete}' | ville={ville} | type={type_bien} | trans={transaction}")

        # Vectoriser la requete
        vecteur = vectoriser_requete(requete)

        # Filtres pour ChromaDB
        filtres = {}
        if ville:
            filtres["ville"] = ville
        if type_bien:
            filtres["type_bien"] = type_bien
        if transaction:
            filtres["transaction"] = transaction

        # Recherche dans ChromaDB (plus large pour post-filtrer)
        resultats = self.vs.rechercher(vecteur, n_resultats=n * 3, filtres=filtres if filtres else None)

        # Post-filtrage prix
        if prix_max:
            resultats = [r for r in resultats if not r.get("prix") or float(r.get("prix", 0)) <= prix_max]

        # Tronquer et enrichir depuis PostgreSQL
        resultats = resultats[:n]
        return self._enrichir(resultats)

    def _enrichir(self, resultats: List[dict]) -> List[dict]:
        """Enrichit les resultats ChromaDB avec les donnees completes de PostgreSQL."""
        if not resultats or not self.db:
            return resultats

        enrichis = []
        for r in resultats:
            try:
                annonce_id = int(r.get("id", 0))
                if annonce_id:
                    annonces_db = self.db.search_by_id(annonce_id)
                    if annonces_db:
                        complet = {**annonces_db, "score_similarite": r.get("score_similarite", 0)}
                        enrichis.append(complet)
                    else:
                        enrichis.append(r)
                else:
                    enrichis.append(r)
            except Exception:
                enrichis.append(r)

        return enrichis

    def afficher_resultats(self, resultats: List[dict]):
        """Affiche les resultats de recherche de facon lisible."""
        if not resultats:
            print("Aucun resultat trouve.")
            return

        print(f"\n{len(resultats)} resultats trouves :\n")
        for i, r in enumerate(resultats, 1):
            score = r.get("score_similarite", 0)
            titre = r.get("titre") or "Sans titre"
            prix  = r.get("prix")
            ville = r.get("ville") or r.get("quartier") or "?"
            type_ = r.get("type_bien") or "?"
            trans = r.get("transaction") or r.get("type_transaction") or "?"
            surf  = r.get("surface")
            ch    = r.get("chambres") or r.get("nb_chambres")
            url   = r.get("url") or ""

            print(f"[{i}] Score: {score:.2f} | {titre}")
            print(f"     Type : {type_} ({trans}) | Ville : {ville}")
            if prix:
                print(f"     Prix : {prix:,.0f} FCFA")
            if surf or ch:
                print(f"     Surface : {surf}m2 | Chambres : {ch}")
            print(f"     URL  : {url[:80]}")
            print()
