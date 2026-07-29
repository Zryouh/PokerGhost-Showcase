#!/usr/bin/env python3
"""
Script pour recalculer toutes les statistiques des villains
VERSION TURBO : Chargement SQL brut + UPSERT sécurisé
Objectif : < 5 minutes pour 200k+ mains
"""

import sys
import os

# Ajouter le dossier parent au path pour importer les modules
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from database import SessionLocal
from stats_service import analyze_hand_to_dict
import models
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert
import logging
from collections import defaultdict

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

# ========================================
# CLASSES MOCK POUR RECONSTRUCTION MÉMOIRE
# ========================================

class MockPlayer:
    """Objet léger pour remplacer models.Player en mémoire."""
    def __init__(self, name, seat):
        self.name = name
        self.seat = seat

class MockAction:
    """Objet léger pour remplacer models.Action en mémoire."""
    def __init__(self, player_name, street, move, amount=None):
        self.player_name = player_name
        self.street = street
        self.move = move
        self.amount = amount

class MockHand:
    """Objet léger pour remplacer models.Hand en mémoire."""
    def __init__(self, id, date_played, button_seat, players, actions, bb_value=None, showdown_hands=None):
        self.id = id
        self.date_played = date_played
        self.button_seat = button_seat
        self.players = players
        self.actions = actions
        self.bb_value = bb_value
        self.showdown_hands = showdown_hands or {}

def recalculate_all_stats():
    """Recalcule toutes les stats des villains depuis zéro (MODE TURBO)."""
    db = SessionLocal()

    try:
        # ========================================
        # PHASE 1 : CHARGEMENT TURBO (SQL BRUT)
        # ========================================
        logger.info("📥 Chargement des données en mode TURBO (3 requêtes SQL brutes)...")

        # Requête 1 : Toutes les mains (colonnes minimales + bb_value + showdown_hands)
        logger.info("   → Chargement des mains...")
        hands_query = text("SELECT id, date_played, button_seat, bb_value, showdown_hands FROM hands")
        hands_raw = db.execute(hands_query).fetchall()
        logger.info(f"   ✅ {len(hands_raw)} mains chargées")

        # Requête 2 : Tous les players (colonnes minimales)
        logger.info("   → Chargement des players...")
        players_query = text("SELECT hand_id, name, seat FROM players")
        players_raw = db.execute(players_query).fetchall()
        logger.info(f"   ✅ {len(players_raw)} players chargés")

        # Requête 3 : Toutes les actions (colonnes minimales)
        logger.info("   → Chargement des actions...")
        actions_query = text("SELECT hand_id, player_name, street, move, amount FROM actions")
        actions_raw = db.execute(actions_query).fetchall()
        logger.info(f"   ✅ {len(actions_raw)} actions chargées")

        # ========================================
        # PHASE 2 : RECONSTRUCTION EN MÉMOIRE
        # ========================================
        logger.info("⚙️  Reconstruction des structures en mémoire...")

        # Grouper players et actions par hand_id
        players_by_hand = defaultdict(list)
        actions_by_hand = defaultdict(list)

        for row in players_raw:
            players_by_hand[row.hand_id].append({'name': row.name, 'seat': row.seat})

        for row in actions_raw:
            actions_by_hand[row.hand_id].append({
                'player_name': row.player_name,
                'street': row.street,
                'move': row.move,
                'amount': row.amount
            })

        # Créer des objets mock pour chaque main
        hands = []
        for row in hands_raw:
            hand_id = row.id
            players = [MockPlayer(p['name'], p['seat']) for p in players_by_hand[hand_id]]
            actions = [MockAction(a['player_name'], a['street'], a['move'], a['amount']) for a in actions_by_hand[hand_id]]
            hands.append(MockHand(
                hand_id, row.date_played, row.button_seat, players, actions,
                bb_value=row.bb_value,
                showdown_hands=row.showdown_hands or {}
            ))

        logger.info(f"✅ {len(hands)} mains reconstituées (avec {len(players_raw)} joueurs et {len(actions_raw)} actions)")

        # ========================================
        # PHASE 3 : ANALYSE EN BATCH (RAM PURE)
        # ========================================
        logger.info("⚙️  Analyse des mains en cours (0 requête DB)...")
        results = {}

        for i, hand in enumerate(hands):
            analyze_hand_to_dict(hand, results)

            # Progress bar
            if (i + 1) % 10000 == 0:
                logger.info(f"   {i + 1}/{len(hands)} mains analysées ({(i+1)/len(hands)*100:.1f}%)")

        logger.info(f"✅ Analyse terminée : {len(results)} villains trouvés")

        # ========================================
        # PHASE 4 : UPSERT EN BATCH (SÉCURISÉ)
        # ========================================
        logger.info("💾 Écriture des villains en base (UPSERT avec ON CONFLICT)...")

        # Convertir les résultats en liste de dictionnaires
        # Renommer les clés bucket pour correspondre aux colonnes DB
        villain_data = []
        for villain_name, stats in results.items():
            data = {"name": villain_name}
            data.update(stats)
            # stats_hu_buckets → stats_hu | stats_3m_buckets → stats_3max (noms colonnes DB)
            if "stats_hu_buckets" in data:
                data["stats_hu"] = data.pop("stats_hu_buckets")
            if "stats_3m_buckets" in data:
                data["stats_3max"] = data.pop("stats_3m_buckets")
            villain_data.append(data)

        # UPSERT par batch de 1000 pour optimiser les performances
        batch_size = 1000
        total_villains = len(villain_data)

        for i in range(0, total_villains, batch_size):
            batch = villain_data[i:i + batch_size]

            # INSERT ... ON CONFLICT DO UPDATE SET ...
            stmt = insert(models.Villain).values(batch)

            # Sur conflit de clé primaire (name), mettre à jour TOUTES les colonnes
            # SAUF hand_matrix : gérée séparément pour ne jamais écraser avec {}
            update_dict = {c.name: c for c in stmt.excluded if c.name not in ("name", "hand_matrix")}

            stmt = stmt.on_conflict_do_update(
                index_elements=["name"],
                set_=update_dict
            )

            db.execute(stmt)

            # Progress bar
            processed = min(i + batch_size, total_villains)
            if processed % 5000 == 0 or processed == total_villains:
                logger.info(f"   {processed}/{total_villains} villains traités ({processed/total_villains*100:.1f}%)")

        db.commit()
        logger.info(f"✅ {total_villains} villains insérés/mis à jour avec succès")

        # Mise à jour séparée de hand_matrix : seulement si non vide (protège les données existantes)
        import json as _json
        logger.info("💾 Mise à jour de hand_matrix...")
        matrix_updates = 0
        for vd in villain_data:
            hm = vd.get("hand_matrix") or {}
            if hm:
                db.execute(
                    text("UPDATE villains SET hand_matrix = :hm::jsonb WHERE name = :name"),
                    {"hm": _json.dumps(hm), "name": vd["name"]}
                )
                matrix_updates += 1
        db.commit()
        logger.info(f"✅ hand_matrix mis à jour pour {matrix_updates} villains")

        logger.info("🎉 RECALCUL TERMINÉ AVEC SUCCÈS !")

    except Exception as e:
        logger.error(f"❌ Erreur lors du recalcul : {e}")
        import traceback
        logger.error(traceback.format_exc())
        db.rollback()
        raise
    finally:
        db.close()

if __name__ == "__main__":
    logger.info("=" * 80)
    logger.info("🚀 DÉMARRAGE DU RECALCUL DES STATISTIQUES (VERSION TURBO)")
    logger.info("   Chargement SQL brut + UPSERT sécurisé | Objectif : < 5 min pour 200k+ mains")
    logger.info("=" * 80)

    import time
    start_time = time.time()

    recalculate_all_stats()

    elapsed = time.time() - start_time
    logger.info("=" * 80)
    logger.info(f"⏱️  TEMPS TOTAL : {elapsed:.1f} secondes ({elapsed/60:.1f} minutes)")
    logger.info("=" * 80)
