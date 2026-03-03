import os
from dotenv import load_dotenv

load_dotenv()

host = os.getenv("POSTGRES_HOST")
port = os.getenv("POSTGRES_PORT")
db   = os.getenv("POSTGRES_DB")
user = os.getenv("POSTGRES_USER")
pwd  = os.getenv("POSTGRES_PASSWORD")

print(f"HOST     : {host}")
print(f"PORT     : {port}")
print(f"DB       : {db}")
print(f"USER     : {user}")
print(f"PASSWORD : {'OK (defini)' if pwd else 'VIDE - probleme .env !'}")

if not pwd:
    print("\nERREUR : Le mot de passe est vide !")
    print("Verifie que le fichier .env est bien dans ImmoAskIA/")
    print("Et qu'il est sauvegarde comme 'Tous les fichiers' et non .env.txt")
else:
    import psycopg2
    try:
        conn = psycopg2.connect(host=host, port=port, dbname=db, user=user, password=pwd)
        print("\nConnexion PostgreSQL reussie !")
        conn.close()
    except Exception as e:
        print(f"\nErreur connexion : {e}")