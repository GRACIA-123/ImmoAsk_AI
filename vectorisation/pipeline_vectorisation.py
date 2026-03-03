"""
pipeline_vectorisation.py — Pipeline complet Etape 3
Lance l'indexation + permet de tester la recherche semantique.

Usage :
    python vectorisation/pipeline_vectorisation.py            # Indexer toutes les annonces
    python vectorisation/pipeline_vectorisation.py --test     # Tester la recherche
    python vectorisation/pipeline_vectorisation.py --search "villa 4 chambres lome"
"""
import sys
import os
import logging

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def ajouter_search_by_id(db):
    """Ajoute la methode search_by_id a l'instance Database si elle manque."""
    if not hasattr(db, "search_by_id"):
        from scrapers.database import AnnonceModel
        def search_by_id(annonce_id):
            with db._session() as s:
                row = s.query(AnnonceModel).filter_by(id=annonce_id).first()
                return row.to_dict() if row else None
        db.search_by_id = search_by_id


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--test",   action="store_true", help="Lancer des tests de recherche")
    parser.add_argument("--search", type=str,            help="Requete de recherche a tester")
    parser.add_argument("--n",      type=int, default=5, help="Nombre de resultats (defaut: 5)")
    args = parser.parse_args()

    print("\n" + "="*55)
    print("  ImmoAsk IA - Etape 3 : Vectorisation")
    print("="*55 + "\n")

    # Init
    from scrapers.database          import Database
    from vectorisation.vector_store import VectorStore
    from vectorisation.search       import RechercheImmoAsk

    db = Database()
    vs = VectorStore()
    ajouter_search_by_id(db)
    moteur = RechercheImmoAsk(db=db, vector_store=vs)

    # Compter les annonces en base
    total_db = db.count()
    total_vs = vs.count()
    print(f"  Annonces en PostgreSQL  : {total_db}")
    print(f"  Annonces dans ChromaDB  : {total_vs}")
    print(f"  A indexer               : {total_db - total_vs}")

    if total_db == 0:
        print("\n  ATTENTION : Aucune annonce en base !")
        print("  Lance d'abord : python main.py coinafrique --pages 3")
        return

    # ── Mode recherche directe ────────────────────────────────
    if args.search:
        if total_vs == 0:
            print("\n  Indexation necessaire avant la recherche...")
            moteur.indexer_toutes()
        print(f"\nRecherche : '{args.search}'")
        resultats = moteur.rechercher(args.search, n=args.n)
        moteur.afficher_resultats(resultats)
        return

    # ── Indexation ────────────────────────────────────────────
    if total_db > total_vs:
        print(f"\n  Indexation de {total_db - total_vs} nouvelles annonces...")
        stats = moteur.indexer_toutes()
        print(f"\n  Resultat indexation :")
        print(f"    Indexees  : {stats['indexees']}")
        print(f"    Erreurs   : {stats['erreurs']}")
        print(f"    Total     : {stats['total']} vecteurs")
    else:
        print("\n  Toutes les annonces sont deja indexees.")

    # ── Tests de recherche ────────────────────────────────────
    if args.test or True:  # Toujours tester apres indexation
        print("\n" + "="*55)
        print("  TESTS DE RECHERCHE SEMANTIQUE")
        print("="*55)

        requetes_test = [
            ("villa 4 chambres a louer Lome",             {"transaction": "location"}),
            ("terrain pas cher bord goudron Agoe",        {"type_bien": "terrain"}),
            ("appartement meuble 2 chambres",             {"transaction": "location"}),
            ("bureau commercial centre ville Lome",       {"type_bien": "bureau"}),
            ("maison vente moins de 50 millions FCFA",    {"prix_max": 50_000_000}),
        ]

        for requete, filtres in requetes_test:
            print(f"\n  Requete : '{requete}'")
            print(f"  Filtres : {filtres}")
            print("  " + "-"*45)
            resultats = moteur.rechercher(requete, n=3, **filtres)
            if resultats:
                for j, r in enumerate(resultats, 1):
                    titre = (r.get("titre") or "Sans titre")[:55]
                    prix  = r.get("prix") or r.get("prix")
                    ville = r.get("ville") or "?"
                    score = r.get("score_similarite", 0)
                    print(f"  [{j}] {titre}")
                    print(f"       Ville: {ville} | Prix: {f'{prix:,.0f} FCFA' if prix else 'N/A'} | Score: {score:.2f}")
            else:
                print("  Aucun resultat.")

    print("\n" + "="*55)
    print("  Etape 3 terminee !")
    print("  Commande de recherche :")
    print("  python vectorisation/pipeline_vectorisation.py --search 'votre requete'")
    print("="*55 + "\n")


if __name__ == "__main__":
    main()
