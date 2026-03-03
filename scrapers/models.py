"""
models.py — Structure de données pour les annonces immobilières ImmoAsk IA
"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class Annonce:
    """Représente une annonce immobilière collectée depuis n'importe quelle source."""

    # Identification
    source: str                        # 'coinafrique', 'intendance', 'immoask'
    url: str                           # URL originale
    external_id: Optional[str] = None  # ID sur la plateforme source

    # Informations principales
    titre: Optional[str] = None
    type_bien: Optional[str] = None    # 'appartement', 'maison', 'terrain', 'bureau'
    transaction: Optional[str] = None  # 'vente', 'location'

    # Prix
    prix: Optional[float] = None
    devise: str = "FCFA"

    # Caractéristiques
    surface: Optional[float] = None
    nb_chambres: Optional[int] = None
    nb_salles_bain: Optional[int] = None

    # Localisation
    pays: Optional[str] = "Togo"
    ville: Optional[str] = None
    quartier: Optional[str] = None
    adresse: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None

    # Contenu
    description: Optional[str] = None
    images: list = field(default_factory=list)

    # Métadonnées
    date_collecte: datetime = field(default_factory=datetime.now)
    date_publication: Optional[datetime] = None
    est_active: bool = True

    def to_dict(self) -> dict:
        return {
            "source":           self.source,
            "url":              self.url,
            "external_id":      self.external_id,
            "titre":            self.titre,
            "type_bien":        self.type_bien,
            "transaction":      self.transaction,
            "prix":             self.prix,
            "devise":           self.devise,
            "surface":          self.surface,
            "nb_chambres":      self.nb_chambres,
            "nb_salles_bain":   self.nb_salles_bain,
            "pays":             self.pays,
            "ville":            self.ville,
            "quartier":         self.quartier,
            "adresse":          self.adresse,
            "latitude":         self.latitude,
            "longitude":        self.longitude,
            "description":      self.description,
            "images":           ",".join(self.images) if self.images else "",
            "date_collecte":    self.date_collecte.isoformat(),
            "date_publication": self.date_publication.isoformat() if self.date_publication else None,
            "est_active":       self.est_active,
        }

    def __repr__(self):
        return (
            f"Annonce(source={self.source!r}, type={self.type_bien!r}, "
            f"ville={self.ville!r}, prix={self.prix} {self.devise})"
        )
