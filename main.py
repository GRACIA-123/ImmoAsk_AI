"""
main.py — Pipeline ImmoAsk IA avec sauvegarde en temps réel

Usage :
    python main.py
    python main.py coinafrique
    python main.py intendance
    python main.py immoask
    python main.py coinafrique intendance immoask
"""

import sys
import logging

# UTF-8 Windows
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("logs/ImmoAskIA.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger(__name__)


# =========================================================
# PIPELINE TEMPS REEL
# =========================================================

def pipeline_temps_reel(source: str, scraper, db, cleaner, max_pages: int = 3):
    logger.info(f"\nSOURCE : {source.upper()}")

    # 1. Collecte des URLs
    logger.info("  Collecte des URLs...")
    items = scraper.scraper_liste()
    total = len(items)
    logger.info(f"  {total} URLs trouvées")

    inserees = 0
    doublons = 0
    erreurs  = 0

    # 2. Boucle principale
    for i, item in enumerate(items, 1):
        try:
            url = item["url"] if isinstance(item, dict) else item
            type_defaut = item.get("type_bien") if isinstance(item, dict) else None

            # Scraping détail
            if source == "coinafrique":
                annonce = scraper.scraper_detail(url, type_defaut)
            else:
                transaction = item.get("transaction", "vente") if isinstance(item, dict) else "vente"
                annonce = scraper.scraper_detail(url, transaction)

            if not annonce:
                erreurs += 1
                continue

            # Nettoyage
            annonce = cleaner.nettoyer(annonce)
            if not cleaner._est_valide(annonce):
                erreurs += 1
                continue

            # Sauvegarde DB
            sauvegardee = db.save(annonce)

            if sauvegardee:
                inserees += 1
            else:
                doublons += 1

            # Log progression
            if i % 10 == 0 or i == total:
                logger.info(
                    f"  [{i}/{total}] Insérées: {inserees} | "
                    f"Doublons: {doublons} | Erreurs: {erreurs}"
                )

        except KeyboardInterrupt:
            logger.info(f"\nArrêt demandé. {inserees} annonces sauvegardées.")
            break

        except Exception as e:
            erreurs += 1
            logger.error(f"Erreur sur {url}: {e}")

    logger.info(f"\n[{source.upper()}] Terminé : {inserees} insérées / {doublons} doublons / {erreurs} erreurs")
    return inserees


# =========================================================
# MAIN
# =========================================================

def main():
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "sources",
        nargs="*",
        default=["coinafrique", "intendance","immoask"],
        help="Sources : coinafrique, intendance, immoask"
    )
    parser.add_argument("--pages", type=int, default=3)
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--delay", type=float, default=2.0)

    args = parser.parse_args()

    max_pages = 50 if args.full else args.pages

    logger.info("=" * 60)
    logger.info("ImmoAsk IA - Pipeline démarré")
    logger.info(f"Sources : {args.sources} | Pages : {max_pages} | Delay : {args.delay}s")
    logger.info("=" * 60)

    # ==========================
    # INIT DB + CLEANER
    # ==========================
    from scrapers.database import Database
    from scrapers.cleaner import AnnonceCleaner

    db = Database()
    cleaner = AnnonceCleaner()

    total_insere = 0

    # ==========================
    # SCRAPERS DISPONIBLES
    # ==========================
    from scrapers.coinafrique_scraper import CoinAfriqueScraper
    from scrapers.intendance_scraper import IntendanceScraper
    from scrapers.immoask_scraper import ImmoAskScraper

    SCRAPERS = {
        "coinafrique": CoinAfriqueScraper,
        "intendance": IntendanceScraper,
        "immoask": ImmoAskScraper
    }

    # ==========================
    # EXECUTION
    # ==========================
    for source in args.sources:
        try:
            if source not in SCRAPERS:
                logger.warning(f"Source inconnue : {source}")
                continue

            scraper_class = SCRAPERS[source]
            scraper = scraper_class(max_pages=max_pages, delay=args.delay)

            nb = pipeline_temps_reel(source, scraper, db, cleaner, max_pages)
            total_insere += nb

        except KeyboardInterrupt:
            logger.info("Arrêt du pipeline.")
            break

        except Exception as e:
            logger.error(f"Erreur sur la source {source}: {e}")

    # ==========================
    # STATS FINALES
    # ==========================
    try:
        stats = db.stats()

        logger.info("\n" + "=" * 60)
        logger.info("Pipeline terminé !")
        logger.info(f"  Total en base     : {stats['total']}")
        logger.info(f"  Non synchronisées : {stats['non_synced']}")
        logger.info(f"  Par source        : {stats['par_source']}")
        logger.info(f"  Top villes        : {stats['top_villes']}")
        logger.info("=" * 60)

    except Exception:
        logger.info(f"Pipeline terminé. {total_insere} annonces insérées.")


# =========================================================

if __name__ == "__main__":
    main()