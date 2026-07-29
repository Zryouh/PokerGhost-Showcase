import models
from sqlalchemy import inspect
from database import engine

def check_structure():
    print("--- INSPECTION PYTHON (MODELS.PY) ---")
    # Liste tous les attributs de la classe Villain
    attrs = [key for key in models.Villain.__dict__.keys() if not key.startswith('_')]
    print(f"Attributs trouvés : {attrs}")

    print("\n--- INSPECTION BASE DE DONNÉES (SQLITE) ---")
    inspector = inspect(engine)
    columns = inspector.get_columns('villains')
    for c in columns:
        print(f"Colonne : {c['name']} ({c['type']})")

if __name__ == "__main__":
    check_structure()