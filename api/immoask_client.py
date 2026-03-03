"""
immoask_client.py — Client API ImmoAsk complet
Gère : Authentification, Publication, Récupération, Doublons, MAJ

Usage :
    python api/immoask_client.py --test          # Tester la connexion
    python api/immoask_client.py --recuperer     # Récupérer annonces ImmoAsk → PostgreSQL
    python api/immoask_client.py --publier        # Publier annonces PostgreSQL → ImmoAsk
    python api/immoask_client.py --dry-run        # Simuler sans envoi réel
    python api/immoask_client.py --limit 20       # Limiter à 20 annonces
"""
import os
import sys
import json
import time
import logging
import requests
from datetime import datetime, timedelta
from typing import Optional, List, Dict

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()

logger = logging.getLogger(__name__)

# ── Configuration ─────────────────────────────────────────────
IMMOASK_BASE    = os.getenv("IMMOASK_API_URL",  "https://www.immoask.com/api/v1")
IMMOASK_EMAIL   = os.getenv("IMMOASK_EMAIL",    "")
IMMOASK_PASSWORD= os.getenv("IMMOASK_PASSWORD", "")
IMMOASK_TOKEN   = os.getenv("IMMOASK_TOKEN",    "")

# Mapping categorie ImmoAsk (IDs du site)
CATEGORIES = {
    ("appartement", "location"):  2,
    ("maison",      "location"):  4,
    ("maison",      "vente"):     3,
    ("appartement", "vente"):     5,
    ("terrain",     "vente"):     6,
    ("terrain",     "location"):  8,
    ("bureau",      "location"):  9,
    ("bureau",      "vente"):     9,
}

VILLES = {
    "Lome": 1, "Kara": 2, "Sokode": 3,
    "Atakpame": 4, "Kpalime": 5, "Dapaong": 6,
    "Tsevie": 7, "Aneho": 8,
}

# Fichier cache token (evite de se reconnecter a chaque fois)
TOKEN_CACHE = ".immoask_token.json"


class ImmoAskClient:
    """
    Client API ImmoAsk complet.
    - Authentification avec refresh automatique du token
    - Publication d'annonces
    - Recuperation d'annonces
    - Detection et gestion des doublons
    """

    def __init__(self):
        self.base    = IMMOASK_BASE.rstrip("/")
        self.session = requests.Session()
        self.session.headers.update({
            "Content-Type": "application/json",
            "Accept":       "application/json",
            "User-Agent":   "ImmoAskIA/1.0",
        })
        self.token      = None
        self.token_exp  = None
        self.connecte   = False

    
    # AUTHENTIFICATION
   

    def _charger_token_cache(self) -> bool:
        """Charge le token depuis le cache fichier si encore valide."""
        try:
            if not os.path.exists(TOKEN_CACHE):
                return False
            with open(TOKEN_CACHE) as f:
                data = json.load(f)
            exp = datetime.fromisoformat(data.get("expires_at", "2000-01-01"))
            if datetime.now() < exp - timedelta(minutes=5):
                self.token     = data["token"]
                self.token_exp = exp
                self.session.headers["Authorization"] = f"Bearer {self.token}"
                logger.info("Token charge depuis le cache.")
                return True
        except Exception:
            pass
        return False

    def _sauvegarder_token_cache(self, token: str, expires_in: int = 3600):
        """Sauvegarde le token dans un fichier cache."""
        try:
            exp = datetime.now() + timedelta(seconds=expires_in)
            with open(TOKEN_CACHE, "w") as f:
                json.dump({"token": token, "expires_at": exp.isoformat()}, f)
        except Exception:
            pass

    def authentifier(self) -> bool:
        """
        Authentification sur ImmoAsk.
        Priorité : TOKEN env → cache fichier → login email/password
        """
        # 1. Token direct depuis .env
        if IMMOASK_TOKEN:
            self.token = IMMOASK_TOKEN
            self.session.headers["Authorization"] = f"Bearer {self.token}"
            self.connecte = True
            logger.info("Token JWT charge depuis .env (IMMOASK_TOKEN).")
            return True

        # 2. Cache fichier
        if self._charger_token_cache():
            self.connecte = True
            return True

        # 3. Login email + mot de passe
        if not IMMOASK_EMAIL or not IMMOASK_PASSWORD:
            logger.error(
                "\nIdentifiants manquants ! Ajoute dans ton .env :\n"
                "  IMMOASK_EMAIL=ton@email.com\n"
                "  IMMOASK_PASSWORD=tonmotdepasse\n"
                "  # OU directement le token JWT :\n"
                "  IMMOASK_TOKEN=eyJhbGci..."
            )
            return False

        logger.info(f"Connexion a ImmoAsk avec {IMMOASK_EMAIL}...")
        try:
            # Essayer plusieurs endpoints possibles
            endpoints = [
                f"{self.base}/auth/login",
                f"{self.base}/auth/signin",
                f"{self.base}/users/login",
                "https://www.immoask.com/auth/login",
            ]
            for endpoint in endpoints:
                try:
                    resp = self.session.post(
                        endpoint,
                        json={"email": IMMOASK_EMAIL, "password": IMMOASK_PASSWORD},
                        timeout=15
                    )
                    if resp.status_code in (200, 201):
                        data = resp.json()
                        token = (data.get("token") or data.get("access_token")
                                 or data.get("jwt") or data.get("data", {}).get("token"))
                        if token:
                            self.token = token
                            self.session.headers["Authorization"] = f"Bearer {token}"
                            expires_in = data.get("expires_in", 3600)
                            self._sauvegarder_token_cache(token, expires_in)
                            self.connecte = True
                            logger.info("Connexion ImmoAsk reussie !")
                            return True
                except Exception:
                    continue

            logger.error("Connexion echouee — verifier email/mot de passe dans .env")
            return False

        except Exception as e:
            logger.error(f"Erreur authentification : {e}")
            return False

    def _requete(self, methode: str, endpoint: str, **kwargs) -> Optional[dict]:
        """Effectue une requete API avec gestion d'erreurs et retry."""
        url = f"{self.base}/{endpoint.lstrip('/')}"
        try:
            resp = self.session.request(methode, url, timeout=20, **kwargs)
            if resp.status_code == 401:
                logger.warning("Token expire — tentative de reconnexion...")
                if os.path.exists(TOKEN_CACHE):
                    os.remove(TOKEN_CACHE)
                if self.authentifier():
                    resp = self.session.request(methode, url, timeout=20, **kwargs)
            resp.raise_for_status()
            return resp.json() if resp.text else {}
        except requests.HTTPError as e:
            logger.error(f"HTTP {e.response.status_code} {methode} {url}: {e.response.text[:200]}")
            return None
        except Exception as e:
            logger.error(f"Erreur {methode} {url}: {e}")
            return None

    
    # RECUPERATION ANNONCES IMMOASK → POSTGRESQL
    

    def recuperer_annonces(self, page: int = 1, limit: int = 50) -> List[dict]:
        """Recupere les annonces depuis l'API ImmoAsk."""
        data = self._requete("GET", "/properties", params={
            "page": page, "limit": limit, "country": "tg"
        })
        if not data:
            return []
        return data.get("data") or data.get("results") or data.get("properties") or []

    def recuperer_toutes(self, max_pages: int = 10) -> List[dict]:
        """Recupere toutes les annonces ImmoAsk page par page."""
        toutes = []
        for page in range(1, max_pages + 1):
            annonces = self.recuperer_annonces(page=page, limit=50)
            if not annonces:
                logger.info(f"Fin a la page {page} ({len(toutes)} annonces recuperees)")
                break
            toutes.extend(annonces)
            logger.info(f"Page {page} : +{len(annonces)} (total: {len(toutes)})")
            time.sleep(1.0)
        return toutes

    def convertir_vers_local(self, annonce_api: dict) -> dict:
        """Convertit une annonce ImmoAsk vers notre format PostgreSQL."""
        return {
            "source":           "immoask",
            "url":              f"https://www.immoask.com/tg/immeubles/{annonce_api.get('id')}",
            "external_id":      str(annonce_api.get("id", "")),
            "titre":            annonce_api.get("titre") or annonce_api.get("title"),
            "type_bien":        annonce_api.get("type_bien") or annonce_api.get("property_type"),
            "type_transaction": annonce_api.get("type_offre") or annonce_api.get("offer_type"),
            "prix":             annonce_api.get("prix") or annonce_api.get("price"),
            "devise":           "FCFA",
            "surface":          annonce_api.get("surface") or annonce_api.get("area"),
            "nb_chambres":      annonce_api.get("nb_chambres") or annonce_api.get("bedrooms"),
            "nb_salles_bain":   annonce_api.get("nb_salles_bain") or annonce_api.get("bathrooms"),
            "ville":            annonce_api.get("ville") or annonce_api.get("city"),
            "quartier":         annonce_api.get("quartier") or annonce_api.get("district"),
            "pays":             "Togo",
            "description":      annonce_api.get("description"),
            "images":           ",".join(annonce_api.get("images") or []),
            "est_active":       annonce_api.get("actif", True),
            "synced_immoask":   True,
        }


    # PUBLICATION ANNONCES POSTGRESQL → IMMOASK
    

    def _trouver_doublon(self, url_source: str, external_id: str = None) -> Optional[str]:
        """
        Cherche si l'annonce existe deja sur ImmoAsk.
        Retourne l'ID ImmoAsk si trouve, None sinon.
        """
        # Chercher par URL source
        if url_source:
            data = self._requete("GET", "/properties", params={"source_url": url_source})
            if data:
                items = data.get("data") or data.get("results") or []
                if items:
                    return str(items[0].get("id"))

        # Chercher par ID externe
        if external_id:
            data = self._requete("GET", "/properties", params={"external_id": external_id})
            if data:
                items = data.get("data") or data.get("results") or []
                if items:
                    return str(items[0].get("id"))
        return None

    def _transformer(self, annonce: dict) -> dict:
        """Transforme une annonce PostgreSQL vers le format API ImmoAsk."""
        type_bien   = annonce.get("type_bien") or "maison"
        transaction = annonce.get("type_transaction") or "vente"
        ville       = annonce.get("ville") or "Lome"

        cat_id   = CATEGORIES.get((type_bien, transaction), 3)
        ville_id = VILLES.get(ville, 1)

        images_raw = annonce.get("images") or ""
        images = [i.strip() for i in images_raw.split(",") if i.strip()][:5]

        description = annonce.get("description") or annonce.get("titre") or ""
        source = (annonce.get("source") or "").upper()

        return {
            "titre":          annonce.get("titre") or "Annonce immobiliere",
            "description":    f"[Source: {source}] {description}"[:2000],
            "prix":           annonce.get("prix"),
            "devise":         "FCFA",
            "categorie_id":   cat_id,
            "type_offre":     transaction,
            "type_bien":      type_bien,
            "ville_id":       ville_id,
            "ville":          ville,
            "quartier":       annonce.get("quartier") or "",
            "pays":           "TG",
            "surface":        annonce.get("surface"),
            "nb_chambres":    annonce.get("nb_chambres"),
            "nb_salles_bain": annonce.get("nb_salles_bain"),
            "latitude":       annonce.get("latitude"),
            "longitude":      annonce.get("longitude"),
            "images":         images,
            "source_externe": annonce.get("source"),
            "url_source":     annonce.get("url"),
            "id_externe":     annonce.get("external_id"),
        }

    def publier(self, annonce: dict, dry_run: bool = False) -> dict:
        """
        Publie ou met a jour une annonce sur ImmoAsk.
        Retourne {"status": "publie"|"maj"|"doublon"|"erreur", "id": ...}
        """
        payload = self._transformer(annonce)
        url_src  = annonce.get("url", "")
        ext_id   = annonce.get("external_id", "")

        if dry_run:
            return {
                "status": "simule",
                "titre":  payload["titre"][:60],
                "ville":  payload["ville"],
                "prix":   payload.get("prix"),
            }

        # Verifier doublon
        immoask_id = self._trouver_doublon(url_src, ext_id)

        if immoask_id:
            # Mettre a jour
            resp = self._requete("PUT", f"/properties/{immoask_id}", json=payload)
            if resp:
                return {"status": "maj", "id": immoask_id}
            return {"status": "erreur"}
        else:
            # Creer nouvelle annonce
            resp = self._requete("POST", "/properties", json=payload)
            if resp:
                new_id = resp.get("id") or resp.get("data", {}).get("id")
                return {"status": "publie", "id": new_id}
            return {"status": "erreur"}



# PIPELINE PRINCIPAL

class EtapeQuatre:
    """Pipeline Etape 4 : Sync bidirectionnelle PostgreSQL ↔ ImmoAsk API."""

    def __init__(self, dry_run: bool = False):
        self.dry_run = dry_run
        self.client  = ImmoAskClient()
        from scrapers.database import Database
        from scrapers.cleaner  import AnnonceCleaner
        self.db      = Database()
        self.cleaner = AnnonceCleaner()

    def connecter(self) -> bool:
        ok = self.client.authentifier()
        if not ok and not self.dry_run:
            print("\nECHEC connexion ImmoAsk.")
            print("Configure dans .env :")
            print("  IMMOASK_EMAIL=graciamingane@gmail.com")
            print("  IMMOASK_PASSWORD=GRM/gracia")
            print("  # OU:")
            print("  IMMOASK_TOKEN=eyJhbGci...")
            print("\nTu peux tester sans connexion avec --dry-run\n")
        return ok or self.dry_run

    def recuperer_immoask(self, max_pages: int = 5) -> dict:
        """Recupere les annonces ImmoAsk et les stocke dans PostgreSQL."""
        print(f"\n[1/2] RECUPERATION ImmoAsk → PostgreSQL")
        print(f"      Max {max_pages} pages...")

        if self.dry_run:
            print("      (Mode simulation)")
            return {"recuperees": 0, "inserees": 0}

        annonces_api = self.client.recuperer_toutes(max_pages=max_pages)
        print(f"      {len(annonces_api)} annonces trouvees sur ImmoAsk")

        inserees = 0
        for a in annonces_api:
            local = self.client.convertir_vers_local(a)
            from scrapers.models import Annonce
            from datetime import datetime
            obj = Annonce(
                source="immoask",
                url=local["url"],
                external_id=local.get("external_id"),
                titre=local.get("titre"),
                type_bien=local.get("type_bien"),
                transaction=local.get("type_transaction"),
                prix=local.get("prix"),
                surface=local.get("surface"),
                nb_chambres=local.get("nb_chambres"),
                ville=local.get("ville"),
                quartier=local.get("quartier"),
                description=local.get("description"),
                synced_immoask=True,
            )
            obj = self.cleaner.nettoyer(obj)
            if self.cleaner._est_valide(obj) and self.db.save(obj):
                inserees += 1

        print(f"      {inserees} nouvelles inserees en PostgreSQL")
        return {"recuperees": len(annonces_api), "inserees": inserees}

    def publier_vers_immoask(self, limit: int = None) -> dict:
        """Publie les annonces non synced vers ImmoAsk."""
        print(f"\n[2/2] PUBLICATION PostgreSQL → ImmoAsk")

        annonces = self.db.get_not_synced()
        if limit:
            annonces = annonces[:limit]

        total = len(annonces)
        print(f"      {total} annonces a publier")
        if self.dry_run:
            print("      (Mode simulation — aucun envoi reel)\n")

        stats = {"publiees": 0, "maj": 0, "erreurs": 0, "simule": 0}

        for i, annonce in enumerate(annonces, 1):
            try:
                res = self.client.publier(annonce, dry_run=self.dry_run)
                statut = res.get("status")

                if statut == "publie":
                    stats["publiees"] += 1
                    self.db.mark_synced(annonce["id"])
                    if i <= 5:
                        print(f"      [{i}] Publie : {annonce.get('titre', '')[:50]}")
                elif statut == "maj":
                    stats["maj"] += 1
                    self.db.mark_synced(annonce["id"])
                    if i <= 5:
                        print(f"      [{i}] MAJ    : {annonce.get('titre', '')[:50]}")
                elif statut == "simule":
                    stats["simule"] += 1
                    if i <= 10:
                        print(f"      [{i}] SIMULE : {res.get('titre')} | {res.get('ville')} | {res.get('prix')} FCFA")
                else:
                    stats["erreurs"] += 1

                if i % 20 == 0:
                    print(f"      Progression : {i}/{total}")

                if not self.dry_run:
                    time.sleep(0.5)

            except KeyboardInterrupt:
                print(f"\n      Arret. {stats['publiees']} publiees.")
                break
            except Exception as e:
                stats["erreurs"] += 1
                logger.error(f"Erreur annonce {annonce.get('id')}: {e}")

        return stats

    def executer(self, recuperer: bool = True, publier: bool = True,
                 max_pages: int = 5, limit: int = None) -> dict:
        """Execute le pipeline complet Etape 4."""
        if not self.connecter():
            return {}

        resultats = {}
        if recuperer:
            resultats["recuperation"] = self.recuperer_immoask(max_pages=max_pages)
        if publier:
            resultats["publication"] = self.publier_vers_immoask(limit=limit)

        return resultats


# POINT D'ENTREE

def main():
    import argparse
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run",   action="store_true", help="Simuler sans envoi reel")
    parser.add_argument("--test",      action="store_true", help="Tester la connexion API")
    parser.add_argument("--recuperer", action="store_true", help="Recuperer ImmoAsk → PostgreSQL seulement")
    parser.add_argument("--publier",   action="store_true", help="Publier PostgreSQL → ImmoAsk seulement")
    parser.add_argument("--limit",     type=int, default=None, help="Limiter le nombre d'annonces")
    parser.add_argument("--pages",     type=int, default=5,    help="Pages ImmoAsk a recuperer")
    args = parser.parse_args()

    print("\n" + "="*58)
    print("  ImmoAsk IA - Etape 4 : Synchronisation API")
    print("="*58)

    # Statut base
    from scrapers.database import Database
    db = Database()
    stats = db.stats()
    print(f"\n  PostgreSQL :")
    print(f"    Total annonces   : {stats['total']}")
    print(f"    A synchroniser   : {stats['non_synced']}")
    print(f"    Par source       : {stats['par_source']}")

    # Test connexion seul
    if args.test:
        client = ImmoAskClient()
        ok = client.authentifier()
        print(f"\n  Connexion API ImmoAsk : {'OK' if ok else 'ECHEC'}")
        if ok:
            annonces = client.recuperer_annonces(page=1, limit=3)
            print(f"  Test recuperation : {len(annonces)} annonces")
            for a in annonces:
                print(f"    - {a.get('titre', 'N/A')[:50]}")
        return

    # Determiner les actions
    recuperer = args.recuperer or (not args.recuperer and not args.publier)
    publier   = args.publier   or (not args.recuperer and not args.publier)

    if args.dry_run:
        print("\n  MODE SIMULATION (--dry-run) — aucun envoi reel\n")

    pipeline = EtapeQuatre(dry_run=args.dry_run)
    resultats = pipeline.executer(
        recuperer  = recuperer,
        publier    = publier,
        max_pages  = args.pages,
        limit      = args.limit,
    )

    # Resume
    print("\n" + "="*58)
    print("  RESULTATS ETAPE 4 :")
    if "recuperation" in resultats:
        r = resultats["recuperation"]
        print(f"    Recuperees ImmoAsk  : {r.get('recuperees', 0)}")
        print(f"    Inserees PostgreSQL : {r.get('inserees', 0)}")
    if "publication" in resultats:
        p = resultats["publication"]
        print(f"    Publiees ImmoAsk    : {p.get('publiees', 0)}")
        print(f"    Mises a jour        : {p.get('maj', 0)}")
        print(f"    Simulations         : {p.get('simule', 0)}")
        print(f"    Erreurs             : {p.get('erreurs', 0)}")

    stats2 = db.stats()
    print(f"\n  Total en base apres sync : {stats2['total']}")
    print("="*58 + "\n")


if __name__ == "__main__":
    main()