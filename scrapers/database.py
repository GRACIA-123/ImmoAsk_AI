"""
database.py — Gestion PostgreSQL avec SQLAlchemy pour ImmoAsk IA
"""
import os
import logging
from typing import List, Optional
from datetime import datetime

from sqlalchemy import create_engine, Column, Integer, String, Float, Boolean, DateTime, Text, Index, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.dialects.postgresql import insert as pg_insert
from dotenv import load_dotenv

try:
    from scrapers.models import Annonce
except ModuleNotFoundError:
    from models import Annonce

load_dotenv()
logger = logging.getLogger(__name__)


def get_database_url() -> str:
    url = os.getenv("DATABASE_URL")
    if url:
        return url
    host = os.getenv("POSTGRES_HOST", "localhost")
    port = os.getenv("POSTGRES_PORT", "5432")
    db   = os.getenv("POSTGRES_DB",   "immoask_db")
    user = os.getenv("POSTGRES_USER", "immoask_user")
    pwd  = os.getenv("POSTGRES_PASSWORD", "")
    return f"postgresql://{user}:{pwd}@{host}:{port}/{db}"


class Base(DeclarativeBase):
    pass


class AnnonceModel(Base):
    __tablename__ = "annonces"

    id               = Column(Integer, primary_key=True, autoincrement=True)
    source           = Column(String(50),   nullable=False)
    url              = Column(String(2048), unique=True, nullable=False)
    external_id      = Column(String(200),  nullable=True)
    titre            = Column(String(500),  nullable=True)
    type_bien        = Column(String(50),   nullable=True)
    type_transaction = Column(String(20),   nullable=True)
    prix             = Column(Float,        nullable=True)
    devise           = Column(String(10),   default="FCFA")
    surface          = Column(Float,        nullable=True)
    nb_chambres      = Column(Integer,      nullable=True)
    nb_salles_bain   = Column(Integer,      nullable=True)
    pays             = Column(String(100),  nullable=True)
    ville            = Column(String(200),  nullable=True)
    quartier         = Column(String(200),  nullable=True)
    adresse          = Column(String(500),  nullable=True)
    latitude         = Column(Float,        nullable=True)
    longitude        = Column(Float,        nullable=True)
    description      = Column(Text,         nullable=True)
    images           = Column(Text,         nullable=True)
    date_collecte    = Column(DateTime,     default=datetime.now)
    date_publication = Column(DateTime,     nullable=True)
    est_active       = Column(Boolean,      default=True)
    synced_immoask   = Column(Boolean,      default=False)

    __table_args__ = (
        Index("idx_source",      "source"),
        Index("idx_ville",       "ville"),
        Index("idx_type_bien",   "type_bien"),
        Index("idx_prix",        "prix"),
        Index("idx_synced",      "synced_immoask"),
    )

    def to_dict(self):
        return {c.name: getattr(self, c.name) for c in self.__table__.columns}

    def __repr__(self):
        return f"<Annonce [{self.source}] {self.titre!r} — {self.ville} — {self.prix} FCFA>"


class Database:
    """Gestionnaire PostgreSQL pour les annonces ImmoAsk IA."""

    def __init__(self, database_url: Optional[str] = None):
        self.url = database_url or get_database_url()
        self.engine = create_engine(self.url, pool_size=5, max_overflow=10, pool_pre_ping=True, echo=False)
        self.SessionLocal = sessionmaker(bind=self.engine)
        self._init_db()

    def _init_db(self):
        Base.metadata.create_all(self.engine)
        logger.info("PostgreSQL connecté — tables prêtes.")

    def _session(self) -> Session:
        return self.SessionLocal()

    def save(self, annonce: Annonce) -> bool:
        """Insère une annonce. Ignore les doublons (ON CONFLICT DO NOTHING sur url)."""
        data = self._to_dict(annonce)
        stmt = pg_insert(AnnonceModel).values(**data).on_conflict_do_nothing(index_elements=["url"])
        with self._session() as s:
            try:
                result = s.execute(stmt)
                s.commit()
                return result.rowcount > 0
            except Exception as e:
                s.rollback()
                logger.error(f"Erreur save {annonce.url}: {e}")
                return False

    def save_many(self, annonces: List[Annonce]) -> dict:
        inserted, duplicates, errors = 0, 0, 0
        with self._session() as s:
            try:
                for data in [self._to_dict(a) for a in annonces]:
                    stmt = pg_insert(AnnonceModel).values(**data).on_conflict_do_nothing(index_elements=["url"])
                    result = s.execute(stmt)
                    if result.rowcount > 0:
                        inserted += 1
                    else:
                        duplicates += 1
                s.commit()
            except Exception as e:
                s.rollback()
                logger.error(f"Erreur save_many: {e}")
                errors += 1
        logger.info(f" {inserted} insérées | {duplicates} doublons | {errors} erreurs")
        return {"inserted": inserted, "duplicates": duplicates, "errors": errors}

    def mark_synced(self, annonce_id: int):
        with self._session() as s:
            s.query(AnnonceModel).filter_by(id=annonce_id).update({"synced_immoask": True})
            s.commit()

    def get_all(self, source: Optional[str] = None) -> List[dict]:
        with self._session() as s:
            q = s.query(AnnonceModel)
            if source:
                q = q.filter(AnnonceModel.source == source)
            return [r.to_dict() for r in q.all()]

    def get_not_synced(self) -> List[dict]:
        with self._session() as s:
            rows = s.query(AnnonceModel).filter(
                AnnonceModel.source != "immoask",
                AnnonceModel.synced_immoask == False
            ).all()
            return [r.to_dict() for r in rows]

    def search(self, ville=None, type_bien=None, prix_min=None, prix_max=None,
               transaction=None, limit=50) -> List[dict]:
        with self._session() as s:
            q = s.query(AnnonceModel).filter(AnnonceModel.est_active == True)
            if ville:
                q = q.filter(AnnonceModel.ville.ilike(f"%{ville}%"))
            if type_bien:
                q = q.filter(AnnonceModel.type_bien == type_bien)
            if transaction:
                q = q.filter(AnnonceModel.type_transaction == transaction)
            if prix_min is not None:
                q = q.filter(AnnonceModel.prix >= prix_min)
            if prix_max is not None:
                q = q.filter(AnnonceModel.prix <= prix_max)
            return [r.to_dict() for r in q.order_by(AnnonceModel.date_collecte.desc()).limit(limit).all()]

    def count(self, source: Optional[str] = None) -> int:
        with self._session() as s:
            q = s.query(AnnonceModel)
            if source:
                q = q.filter(AnnonceModel.source == source)
            return q.count()

    def stats(self) -> dict:
        with self._session() as s:
            total = s.query(AnnonceModel).count()
            par_source = s.execute(text("SELECT source, COUNT(*) FROM annonces GROUP BY source")).fetchall()
            top_villes = s.execute(text("SELECT ville, COUNT(*) FROM annonces GROUP BY ville ORDER BY COUNT(*) DESC LIMIT 10")).fetchall()
            non_synced = s.query(AnnonceModel).filter(AnnonceModel.synced_immoask == False, AnnonceModel.source != "immoask").count()
        return {
            "total":      total,
            "non_synced": non_synced,
            "par_source": {r[0]: r[1] for r in par_source},
            "top_villes": {r[0]: r[1] for r in top_villes},
        }

    @staticmethod
    def _to_dict(a: Annonce) -> dict:
        return {
            "source":           a.source,
            "url":              a.url,
            "external_id":      a.external_id,
            "titre":            a.titre,
            "type_bien":        a.type_bien,
            "type_transaction": a.transaction,
            "prix":             a.prix,
            "devise":           a.devise,
            "surface":          a.surface,
            "nb_chambres":      a.nb_chambres,
            "nb_salles_bain":   a.nb_salles_bain,
            "pays":             a.pays,
            "ville":            a.ville,
            "quartier":         a.quartier,
            "adresse":          a.adresse,
            "latitude":         a.latitude,
            "longitude":        a.longitude,
            "description":      a.description,
            "images":           ",".join(a.images) if a.images else "",
            "date_collecte":    a.date_collecte,
            "date_publication": a.date_publication,
            "est_active":       a.est_active,
            "synced_immoask":   False,
        }
