"""
notification_service.py — Dispatcher central d'alertes + SSE Manager
"""
import asyncio
import json
import logging
import datetime
from sqlalchemy.orm import Session
from sqlalchemy import text

import models

logger = logging.getLogger("poker_ghost")


# =====================================================================
# SSE MANAGER — Connexions temps réel par user_id
# =====================================================================

class SSEManager:
    """Gère les connexions SSE par user_id (multiple tabs supportées)."""

    def __init__(self):
        self._connections: dict[str, list[asyncio.Queue]] = {}

    async def subscribe(self, user_id: str) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue()
        if user_id not in self._connections:
            self._connections[user_id] = []
        self._connections[user_id].append(queue)
        logger.info(f"[SSE] User {user_id} subscribed ({len(self._connections[user_id])} connections)")
        return queue

    def unsubscribe(self, user_id: str, queue: asyncio.Queue):
        if user_id in self._connections:
            try:
                self._connections[user_id].remove(queue)
            except ValueError:
                pass
            if not self._connections[user_id]:
                del self._connections[user_id]
            logger.info(f"[SSE] User {user_id} unsubscribed")

    async def push(self, user_id: str, event: dict):
        """Pousse un event vers toutes les queues du user."""
        if user_id not in self._connections:
            return
        for queue in self._connections[user_id]:
            try:
                await queue.put(event)
            except Exception:
                pass


# Singleton global
sse_manager = SSEManager()


# =====================================================================
# DISPATCHER CENTRAL
# =====================================================================

async def dispatch_alert(
    db: Session,
    user_id: str,
    alert_type: str,
    title: str,
    body: str,
    metadata: dict | None = None,
):
    """
    1. Crée une Notification en DB (in-app)
    2. Push via SSE (temps réel si dashboard ouvert)
    3. Envoie le webhook Discord existant (si configuré) — compatibilité ascendante
    """
    # 1. Créer la notification en DB
    config = db.query(models.RadarConfig).filter_by(user_id=user_id).first()
    notify_in_app = config.notify_in_app if config else True

    notification = None
    if notify_in_app:
        notification = models.Notification(
            user_id=user_id,
            type=alert_type,
            title=title,
            body=body,
            metadata_=metadata,
        )
        db.add(notification)
        db.flush()  # Get the ID without committing

    # 2. Push via SSE
    if notification:
        event = {
            "id": notification.id,
            "type": notification.type,
            "title": notification.title,
            "body": notification.body,
            "metadata": metadata,
            "read": False,
            "created_at": notification.created_at.isoformat() if notification.created_at else datetime.datetime.utcnow().isoformat(),
        }
        await sse_manager.push(user_id, event)

    # 3. Envoyer le webhook Discord (backward compat)
    webhook_url = config.discord_webhook_url if config else None
    if webhook_url:
        from radar_service import send_discord_alert
        try:
            await send_discord_alert(webhook_url, body)
        except Exception as e:
            logger.warning(f"[NOTIFICATION] Discord webhook failed (notification still saved): {e}")

    return notification


# =====================================================================
# PURGE AUTOMATIQUE
# =====================================================================

def purge_old_notifications(db: Session, retention_days: int = 30) -> int:
    """Supprime les notifications de plus de `retention_days` jours."""
    try:
        result = db.execute(text(
            "DELETE FROM notifications WHERE created_at < NOW() - INTERVAL '1 day' * :days"
        ), {"days": retention_days})
        db.commit()
        deleted = result.rowcount
        if deleted > 0:
            logger.info(f"[NOTIFICATION] Purged {deleted} old notifications (retention={retention_days}d)")
        return deleted
    except Exception as e:
        db.rollback()
        logger.error(f"[NOTIFICATION] Purge failed: {e}")
        return 0
