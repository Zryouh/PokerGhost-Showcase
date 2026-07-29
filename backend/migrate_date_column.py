"""
Migration: date_played String -> TIMESTAMP
Convertit la colonne dans PostgreSQL et verifie le resultat.
"""
from database import engine
from sqlalchemy import text

def run():
    with engine.connect() as conn:
        # 1. Verifier le type actuel
        r = conn.execute(text(
            "SELECT data_type FROM information_schema.columns "
            "WHERE table_name='hands' AND column_name='date_played'"
        ))
        current_type = r.fetchone()[0]
        print(f"Type actuel: {current_type}")

        if current_type == "timestamp without time zone":
            print("Deja en TIMESTAMP. Rien a faire.")
            return

        # 2. Convertir la colonne
        print("Conversion VARCHAR -> TIMESTAMP...")
        conn.execute(text(
            "ALTER TABLE hands "
            "ALTER COLUMN date_played TYPE TIMESTAMP "
            "USING date_played::timestamp"
        ))
        conn.commit()

        # 3. Verifier
        r = conn.execute(text(
            "SELECT data_type FROM information_schema.columns "
            "WHERE table_name='hands' AND column_name='date_played'"
        ))
        new_type = r.fetchone()[0]
        print(f"Nouveau type: {new_type}")

        # 4. Verifier quelques valeurs
        r = conn.execute(text("SELECT date_played FROM hands LIMIT 3"))
        for row in r:
            print(f"  Exemple: {row[0]} (type={type(row[0]).__name__})")

        print("Migration terminee.")

if __name__ == "__main__":
    run()
