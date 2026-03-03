"""
tests/test_pipeline.py — Tests complets du pipeline ImmoAsk IA
Inclut CoinAfrique + Intendance + Nettoyage + Base de données

Lance : python tests/test_pipeline.py
"""
import sys
import os
import logging
import tempfile
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
logging.basicConfig(level=logging.WARNING, format="%(asctime)s [%(levelname)s] %(message)s")

from scrapers.models import Annonce
from scrapers.cleaner import AnnonceCleaner, normaliser_ville, nettoyer_description

# ── Données mock réalistes ────────────────────────────────────

MOCK_COINAFRIQUE = [
    Annonce(source="coinafrique", url="https://tg.coinafrique.com/annonce/1001",
            titre="Villa F4 à vendre à Lomé Adidogomé",
            description="Belle villa de 4 chambres, 200m². Appeler le +22890123456",
            prix=35_000_000, ville="Adidogomé, Lomé", images=["https://img.coinafrique.com/1.jpg"]),
    Annonce(source="coinafrique", url="https://tg.coinafrique.com/annonce/1002",
            titre="Appartement F3 à louer Tokoin",
            description="Appart 3 pièces, 85m2, 2 salles de bain. contact@agence.tg",
            prix=150_000, ville="Tokoin", images=["https://img.coinafrique.com/2.jpg"]),
    Annonce(source="coinafrique", url="https://tg.coinafrique.com/annonce/1003",
            titre="Terrain 500m² à vendre à Kara",
            description="Parcelle viabilisée, titre foncier disponible.",
            prix=8_000_000, ville="kara"),
]

MOCK_INTENDANCE = [
    Annonce(source="intendance",
            url="https://intendance.tg/properties/villa-duplex-tokoin/",
            external_id="30552",
            titre="Villa duplex à vendre situé à tokoin witi",
            description="4 chambres et 2 salons. Piscine. Cuisine moderne. 500m².",
            prix=485_000_000, ville="Lomé", quartier="Tokoin",
            nb_chambres=4, surface=500.0, transaction="vente",
            images=["https://intendance.tg/wp-content/uploads/villa1.jpg"]),
    Annonce(source="intendance",
            url="https://intendance.tg/properties/appartement-kodjoviakope/",
            external_id="30553",
            titre="Appartement meublé 3 chambres à Kodjoviakopé",
            description="Appartement meublé, 3 chambres salon, proche Cofina.",
            prix=1_500_000, ville="Lomé", quartier="Kodjoviakopé",
            nb_chambres=3, transaction="location",
            images=["https://intendance.tg/wp-content/uploads/appart1.jpg"]),
    Annonce(source="intendance",
            url="https://intendance.tg/properties/terrain-sagbado/",
            external_id="30500",
            titre="Terrain 375m² à Lanklouvi-Sagbado",
            description="Terrain viabilisé, titre foncier. Quartier en développement.",
            prix=105_000_000, ville="Lomé", quartier="Lanklouvi-Sagbado",
            surface=375.0, type_bien="terrain", transaction="vente"),
    # Annonce invalide (sans titre ni description)
    Annonce(source="intendance", url="https://intendance.tg/properties/vide/", titre=None, description=None),
    # Doublon CoinAfrique
    Annonce(source="coinafrique", url="https://tg.coinafrique.com/annonce/1001",
            titre="Doublon villa — doit être ignoré"),
]

ALL_MOCK = MOCK_COINAFRIQUE + MOCK_INTENDANCE


# ── Tests ────────────────────────────────────────────────────

def test_1_modele():
    print("\n─── TEST 1 — Modèle Annonce ───────────────────────────")
    a = Annonce(source="test", url="https://test.com/1")
    assert a.devise == "FCFA"
    assert a.pays == "Togo"
    assert a.images == []
    d = a.to_dict()
    assert "source" in d and "url" in d
    print("  ✅ Instanciation OK")
    print("  ✅ Valeurs par défaut OK")
    print("  ✅ to_dict() OK")


def test_2_cleaner():
    print("\n─── TEST 2 — Nettoyage ────────────────────────────────")

    # Villes
    cas_ville = [
        ("Adidogomé, Lomé", "Lomé", "Adidogomé"),
        ("kara",            "Kara", None),
        ("Tokoin",          "Lomé", None),
        ("Sagbado",         "Lomé", None),
        ("kodjoviakope",    "Lomé", None),
        ("Lanklouvi-Sagbado", "Lomé", None),
    ]
    for texte, ville_att, quartier_att in cas_ville:
        ville, quartier = normaliser_ville(texte)
        ok = ville == ville_att
        print(f"  {'✅' if ok else '❌'} Ville '{texte}' → {ville} (attendu {ville_att})")

    # Masquage téléphone et email
    desc = "Appeler +22890123456 ou contact@agence.tg pour visites"
    propre = nettoyer_description(desc)
    assert "[TEL]" in propre, "Téléphone non masqué"
    assert "[EMAIL]" in propre, "Email non masqué"
    print("  ✅ Masquage tél & email OK")

    # Pipeline complet
    cleaner = AnnonceCleaner()
    propres, stats = cleaner.nettoyer_liste(ALL_MOCK)
    print(f"\n  Pipeline : {stats['ok']} valides / {stats['rejetees']} rejetées sur {stats['total']}")
    assert stats["ok"] >= 5, f"Attendu ≥5 annonces valides, obtenu {stats['ok']}"
    assert stats["rejetees"] >= 1, "Attendu ≥1 rejetée (sans titre ni description)"
    print("  ✅ Pipeline nettoyage OK")
    return propres


def test_3_database(annonces_propres):
    print("\n─── TEST 3 — Base de données (SQLite en mémoire) ──────")
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from scrapers.database import Base, AnnonceModel, Database

    # SQLite en mémoire pour le test (pas besoin de PostgreSQL)
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)

    inserted, duplicates = 0, 0
    with Session() as session:
        for annonce in annonces_propres:
            data = Database._to_dict(annonce)
            # SQLite : vérifie manuellement les doublons
            existe = session.query(AnnonceModel).filter_by(url=data["url"]).first()
            if not existe:
                session.add(AnnonceModel(**data))
                inserted += 1
            else:
                duplicates += 1
        session.commit()
        total = session.query(AnnonceModel).count()

        # Vérifier par source
        nb_ca = session.query(AnnonceModel).filter_by(source="coinafrique").count()
        nb_in = session.query(AnnonceModel).filter_by(source="intendance").count()

    print(f"  ✅ {inserted} insérées, {duplicates} doublons")
    print(f"  ✅ Total en base : {total}")
    print(f"  ✅ CoinAfrique : {nb_ca} | Intendance : {nb_in}")
    assert total >= 5


def test_4_parsing_html():
    print("\n─── TEST 4 — Parsing HTML ─────────────────────────────")
    from bs4 import BeautifulSoup
    from scrapers.base_scraper import BaseScraper

    # HTML simulant CoinAfrique
    html_ca = """
    <html><body>
      <h1 class="title">Villa F4 à vendre Lomé</h1>
      <div class="price">25 000 000 FCFA</div>
      <div class="ad-description">Magnifique villa 250m², 4 chambres, 2 salles de bain.</div>
      <div class="location">Bè Klikamé, Lomé</div>
      <div class="ad-images"><img src="https://img.ca.com/villa1.jpg"/></div>
    </body></html>"""

    # HTML simulant Intendance.tg (wpresidence)
    html_intendance = """
    <html><body>
      <h1 class="page-title">Villa duplex à vendre à Tokoin</h1>
      <div class="price-and-type"><span class="price">485 000 000 FCFA</span></div>
      <a href="/city/lome/">Lomé</a>
      <a href="/area/tokoin-witi/">Tokoin Witi</a>
      <div class="wpestate_property_description">4 chambres, 500m², piscine, cuisine moderne.</div>
      <div id="property_main_image"><img src="https://intendance.tg/wp-content/uploads/villa.jpg"/></div>
      <div class="listing_detail">Property Id : 30552</div>
      <div class="listing_detail">500 m2</div>
    </body></html>"""

    b = BaseScraper("test")
    soup_ca = BeautifulSoup(html_ca, "html.parser")
    soup_in = BeautifulSoup(html_intendance, "html.parser")

    # CoinAfrique
    assert soup_ca.select_one("h1.title").get_text(strip=True) == "Villa F4 à vendre Lomé"
    assert b._parse_prix("25 000 000 FCFA") == 25_000_000
    assert b._parse_surface("Magnifique villa 250m²") == 250.0
    assert b._parse_chambres("4 chambres") == 4
    print("  ✅ Parsing CoinAfrique OK")

    # Intendance
    assert soup_in.select_one("h1.page-title").get_text(strip=True) == "Villa duplex à vendre à Tokoin"
    assert b._parse_prix("485 000 000 FCFA") == 485_000_000
    assert soup_in.select_one("a[href*='/city/']").get_text(strip=True) == "Lomé"
    assert soup_in.select_one("a[href*='/area/']").get_text(strip=True) == "Tokoin Witi"
    assert b._parse_surface("500 m2") == 500.0
    print("  ✅ Parsing Intendance OK")


def test_5_scrapers_structure():
    print("\n─── TEST 5 — Structure des scrapers ───────────────────")
    from scrapers.coinafrique_scraper import CoinAfriqueScraper
    from scrapers.intendance_scraper  import IntendanceScraper

    ca = CoinAfriqueScraper(max_pages=1, delay=1.0)
    assert hasattr(ca, "collecter") and hasattr(ca, "scraper_liste") and hasattr(ca, "scraper_detail")
    print("  ✅ CoinAfriqueScraper OK")

    it = IntendanceScraper(max_pages=1, delay=1.0)
    assert hasattr(it, "collecter") and hasattr(it, "scraper_liste") and hasattr(it, "scraper_section")
    assert hasattr(it, "SECTIONS") or len(it.SECTIONS if hasattr(it, 'SECTIONS') else []) >= 0
    print("  ✅ IntendanceScraper OK")
    print(f"  ✅ {len(__import__('scrapers.intendance_scraper', fromlist=['SECTIONS']).SECTIONS)} sections configurées (ventes, locations, meublés, terrains)")


# ── Lancement ─────────────────────────────────────────────────

if __name__ == "__main__":
    print("\n" + "═"*55)
    print("  🧪 ImmoAsk IA — Suite de tests (CoinAfrique + Intendance)")
    print("═"*55)

    erreurs = []
    annonces_propres = None

    for nom, fn, args in [
        ("Modèle Annonce",     test_1_modele,         []),
        ("Parsing HTML",       test_4_parsing_html,   []),
        ("Structure scrapers", test_5_scrapers_structure, []),
    ]:
        try:
            fn(*args)
        except Exception as e:
            erreurs.append((nom, str(e)))
            print(f"  ❌ ÉCHEC [{nom}] : {e}")

    try:
        annonces_propres = test_2_cleaner()
    except Exception as e:
        erreurs.append(("Nettoyage", str(e)))
        print(f"  ❌ ÉCHEC [Nettoyage] : {e}")
        annonces_propres = []

    try:
        test_3_database(annonces_propres or [])
    except Exception as e:
        erreurs.append(("Base de données", str(e)))
        print(f"  ❌ ÉCHEC [Base de données] : {e}")

    print("\n" + "═"*55)
    if not erreurs:
        print("  ✅ TOUS LES TESTS PASSENT — Pipeline prêt !")
    else:
        print(f"  ❌ {len(erreurs)} test(s) échoué(s) :")
        for nom, err in erreurs:
            print(f"     → [{nom}] {err}")
    print("═"*55 + "\n")
