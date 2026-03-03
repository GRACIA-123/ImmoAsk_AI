# 🏠 ImmoAsk IA — Étape 1 : Collecte des Annonces

## Structure du projet
```
immoask_ia/
├── scrapers/
│   ├── models.py              # Structure de données (dataclass Annonce)
│   ├── database.py            # Gestion SQLite (save, save_many, get_all)
│   ├── coinafrique_scraper.py # Scraper CoinAfrique Togo
│   └── agence_scraper.py      # Scraper générique agences (configurable)
├── data/
│   ├── immoask.db             # Base SQLite (générée automatiquement)
│   └── scraping.log           # Logs d'exécution
├── main.py                    # Orchestrateur principal
├── requirements.txt
└── README.md
```

## Installation

```bash
# 1. Créer un environnement virtuel
python -m venv venv
source venv/bin/activate      # Linux/Mac
venv\Scripts\activate         # Windows

# 2. Installer les dépendances
pip install -r requirements.txt

# 3. Lancer la collecte
python main.py
```

## Lancer uniquement le scraper CoinAfrique (test rapide)

```python
from scrapers.coinafrique_scraper import CoinAfriqueScraper
from scrapers.database import Database

scraper = CoinAfriqueScraper(max_pages=1)   # 1 page = ~20 annonces
annonces = scraper.collecter()

db = Database()
stats = db.save_many(annonces)
print(stats)  # {'inserted': X, 'duplicates': Y, 'errors': Z}
```

## Ajouter un nouveau site d'agence

Dans `scrapers/agence_scraper.py`, ajoute une entrée dans `SITES_CONFIG` :

```python
"nom_agence": {
    "base_url": "https://www.agence.tg",
    "liste_url": "https://www.agence.tg/annonces",
    "selectors": {
        "liste_liens": "a.annonce-lien",  # Inspecte le HTML avec F12
        "titre": "h1.titre-annonce",
        "prix": "span.prix",
        "description": "div.description",
        "localisation": "span.ville",
        "images": ".galerie img",
    },
    "max_pages": 3,
}
```

## Prochaines étapes

- ✅ **Étape 1** : Collecte des annonces (scraping)
- ⏳ **Étape 2** : Nettoyage & normalisation des données  
- ⏳ **Étape 3** : Vectorisation (embeddings) + base vectorielle
- ⏳ **Étape 4** : Synchronisation API ImmoAsk
- ⏳ **Étape 5** : Interface + requêtes audio

## Conseils

- Respecte toujours un délai entre les requêtes (`delay=2.0` minimum)
- Vérifie les CGU des sites avant de scraper
- Utilise `max_pages=1` pour tester avant de lancer en production
