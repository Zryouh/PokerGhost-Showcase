"""
radar_service.py — Ghost Radar : Machine d'état ONLINE/OFFLINE + Alertes Discord + Heatmap
"""
import logging
import datetime
import re
import httpx
from sqlalchemy.orm import Session
from sqlalchemy import text

import models

logger = logging.getLogger("poker_ghost")

# =====================================================================
# DISCORD ALERT
# =====================================================================

async def send_discord_alert(webhook_url: str, message: str) -> bool:
    """Envoie un message vers un salon Discord via webhook. Retourne True si succès."""
    payload = {"content": message, "username": "Poker Ghost Radar"}
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(webhook_url, json=payload, timeout=5.0)
            response.raise_for_status()
            return True
    except Exception as e:
        logger.warning(f"[RADAR] Discord webhook failed: {e}")
        return False


def send_discord_alert_sync(webhook_url: str, message: str) -> bool:
    """Version synchrone pour les endpoints FastAPI non-async."""
    payload = {"content": message, "username": "Poker Ghost Radar"}
    try:
        import requests as req_lib
        response = req_lib.post(webhook_url, json=payload, timeout=5)
        response.raise_for_status()
        return True
    except Exception as e:
        logger.warning(f"[RADAR] Discord webhook failed: {e}")
        return False


# =====================================================================
# MACHINE D'ÉTAT ONLINE/OFFLINE
# =====================================================================

async def process_snapshot_for_targets(
    db: Session,
    user_id: str,
    captured_at: datetime.datetime,
    players: list[dict],
) -> int:
    """
    Pour chaque joueur cible du user, compare le snapshot courant
    avec l'état connu et envoie une alerte via le dispatcher central.

    Retourne le nombre d'alertes envoyées.
    """
    from notification_service import dispatch_alert

    # Charger la watchlist du user
    targets = db.query(models.RadarTargetPlayer).filter_by(user_id=user_id).all()
    if not targets:
        logger.info(f"[RADAR] Aucune cible dans la watchlist pour user={user_id} → skip")
        return 0

    logger.info(f"[RADAR] {len(targets)} cible(s) dans la watchlist pour user={user_id}")

    # Charger la config du user
    config = db.query(models.RadarConfig).filter_by(user_id=user_id).first()
    threshold_minutes = config.offline_threshold_minutes if config else 15

    # Index du snapshot par initiales pour lookup O(1)
    # ✅ FIX: accepter "amount" (envoyé par l'extension) ET "points" (ancien nom)
    # ✅ FIX: normaliser les initiales (strip + upper) pour matching souple
    snapshot_index = {
        p["initials"].strip().upper(): p.get("amount", p.get("points", 0))
        for p in players
        if p.get("initials")
    }

    logger.info(f"[RADAR] Snapshot index (normalisé) : {list(snapshot_index.keys())}")
    logger.info(f"[RADAR] Cibles watchlist (normalisées) : {[t.initials.strip().upper() for t in targets]}")

    alerts_sent = 0

    for target in targets:
        # Normaliser les initiales de la cible pour matching souple
        target_key = target.initials.strip().upper()

        # Le joueur n'est pas dans le top 20 → skip (pas de données, ne pas marquer OFFLINE)
        if target_key not in snapshot_index:
            logger.info(f"[RADAR] Cible '{target.initials}' (normalisé: '{target_key}') NON trouvée dans le snapshot → skip")
            continue

        current_amount = snapshot_index[target_key]
        logger.info(f"[RADAR] ✅ Cible '{target.initials}' (normalisé: '{target_key}') TROUVÉE. Points: {current_amount}")

        # Charger ou créer l'état courant pour ce joueur
        state = db.query(models.RadarPlayerState).filter_by(
            user_id=user_id, initials=target.initials
        ).first()

        new_status = None

        if state is None:
            # Premier snapshot pour ce joueur → créer l'état
            logger.info(f"[RADAR] Cible '{target.initials}' : PREMIER snapshot → création état ONLINE (points={current_amount})")
            state = models.RadarPlayerState(
                user_id=user_id,
                initials=target.initials,
                last_known_amount=current_amount,
                last_activity_at=captured_at,
                current_status="ONLINE",
                last_alert_status=None,
                updated_at=captured_at,
            )
            db.add(state)
            new_status = "ONLINE"

        elif current_amount > state.last_known_amount:
            # Points augmentent → joueur actif
            logger.info(f"[RADAR] Cible '{target.initials}' : points augmentent ({state.last_known_amount} → {current_amount}), status={state.current_status}")
            state.last_known_amount = current_amount
            state.last_activity_at = captured_at
            if state.current_status != "ONLINE":
                state.current_status = "ONLINE"
                new_status = "ONLINE"

        elif current_amount == state.last_known_amount:
            # Points stagnants → vérifier seuil d'inactivité
            if state.current_status == "ONLINE" and state.last_activity_at:
                minutes_stagnant = (captured_at - state.last_activity_at).total_seconds() / 60
                if minutes_stagnant >= threshold_minutes:
                    state.current_status = "OFFLINE"
                    new_status = "OFFLINE"

        else:
            # current_amount < last_known_amount → reset journalier du leaderboard
            state.last_known_amount = current_amount
            state.last_activity_at = captured_at
            state.current_status = "ONLINE"
            new_status = "ONLINE"

        state.updated_at = captured_at

        # Dispatcher central : notification in-app + SSE + webhook Discord
        logger.info(f"[RADAR] Cible '{target.initials}' : new_status={new_status}, last_alert_status={state.last_alert_status}")
        if new_status and new_status != state.last_alert_status:
            label = target.label or target.initials
            initials = target.initials
            if new_status == "ONLINE":
                msg = f"\U0001f6a8 Le joueur {initials} ({label}) est connecté ! (points: {current_amount})"
            else:
                msg = (
                    f"\U0001f4a4 Le joueur {initials} ({label}) est inactif depuis {threshold_minutes} min. "
                    f"(derniers points: {current_amount})"
                )

            await dispatch_alert(
                db, user_id, f"radar_{new_status.lower()}", label, msg,
                metadata={"initials": target.initials, "amount": current_amount}
            )
            state.last_alert_status = new_status
            state.last_alert_at = captured_at
            alerts_sent += 1
            logger.info(f"[RADAR] Alert dispatched for {target.initials}: {new_status}")

    db.commit()
    return alerts_sent


# =====================================================================
# HEATMAP (7×24 grille d'activité)
# =====================================================================

def get_heatmap(db: Session, user_id: str, initials: str, days: int = 30) -> dict:
    """
    Calcule la heatmap d'activité d'un joueur sur les `days` derniers jours.
    Retourne un tableau {dow: 0-6, hour: 0-23, count: N}.

    dow: 0=Sunday … 6=Saturday (convention PostgreSQL EXTRACT DOW)
    """
    sql = text("""
        WITH activity AS (
            SELECT
                captured_at,
                EXTRACT(DOW FROM captured_at)::int  AS dow,
                EXTRACT(HOUR FROM captured_at)::int AS hour,
                (players_entry->>'amount')::int      AS amount
            FROM leaderboard_snapshots,
                 jsonb_array_elements(players) AS players_entry
            WHERE user_id = :uid
              AND UPPER(TRIM(players_entry->>'initials')) = UPPER(TRIM(:initials))
              AND captured_at >= NOW() - INTERVAL '1 day' * :days
            ORDER BY captured_at
        ),
        changes AS (
            SELECT *,
                   LAG(amount) OVER (ORDER BY captured_at) AS prev_amount
            FROM activity
        )
        SELECT
            dow,
            hour,
            COUNT(*) FILTER (WHERE amount > prev_amount) AS active_count
        FROM changes
        GROUP BY dow, hour
        ORDER BY dow, hour
    """)

    rows = db.execute(sql, {"uid": user_id, "initials": initials, "days": days}).fetchall()

    heatmap = [{"dow": int(r.dow), "hour": int(r.hour), "count": int(r.active_count)} for r in rows]
    total = sum(h["count"] for h in heatmap)
    peak = max(heatmap, key=lambda x: x["count"]) if heatmap else None

    return {
        "initials": initials,
        "period_days": days,
        "heatmap": heatmap,
        "total_observations": total,
        "peak_slot": peak,
    }


def get_activity_series(db: Session, user_id: str, initials: str, hours: int = 24) -> dict:
    """
    Retourne la progression des points d'un joueur sur les `hours` dernières heures.
    Utile pour un line chart.
    """
    sql = text("""
        SELECT
            captured_at,
            (players_entry->>'amount')::int AS amount
        FROM leaderboard_snapshots,
             jsonb_array_elements(players) AS players_entry
        WHERE user_id = :uid
          AND UPPER(TRIM(players_entry->>'initials')) = UPPER(TRIM(:initials))
          AND captured_at >= NOW() - INTERVAL '1 hour' * :hours
        ORDER BY captured_at
    """)

    rows = db.execute(sql, {"uid": user_id, "initials": initials, "hours": hours}).fetchall()

    return {
        "initials": initials,
        "data": [
            {"time": r.captured_at.isoformat(), "amount": r.amount}
            for r in rows
        ],
    }


# =====================================================================
# PURGE AUTOMATIQUE (rétention 90 jours)
# =====================================================================

def purge_old_snapshots(db: Session, retention_days: int = 90) -> int:
    """Supprime les snapshots de plus de `retention_days` jours. Retourne le nb de lignes supprimées."""
    try:
        result = db.execute(text(
            "DELETE FROM leaderboard_snapshots WHERE captured_at < NOW() - INTERVAL '1 day' * :days"
        ), {"days": retention_days})
        db.commit()
        deleted = result.rowcount
        if deleted > 0:
            logger.info(f"[RADAR] Purged {deleted} old snapshots (retention={retention_days}d)")
        return deleted
    except Exception as e:
        db.rollback()
        logger.error(f"[RADAR] Purge failed: {e}")
        return 0


# =====================================================================
# VALIDATION WEBHOOK DISCORD
# =====================================================================

DISCORD_WEBHOOK_PATTERN = re.compile(
    r"^https://discord\.com/api/webhooks/\d+/[A-Za-z0-9_\-]+$"
)

def validate_discord_webhook_url(url: str) -> bool:
    return bool(DISCORD_WEBHOOK_PATTERN.match(url))
