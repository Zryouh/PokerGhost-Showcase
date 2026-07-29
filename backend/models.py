from sqlalchemy import Column, Integer, String, Float, DateTime, Date, ForeignKey, Text, Boolean, Enum, Index, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship
from database import Base
import datetime
import enum
import uuid

# --- ENUMS POUR LA CLARTÉ ---
class Position(str, enum.Enum):
    BTN = "BTN"
    SB = "SB"
    BB = "BB"
    UNKNOWN = "UNKNOWN"

class Street(str, enum.Enum):
    PREFLOP = "PREFLOP"
    FLOP = "FLOP"
    TURN = "TURN"
    RIVER = "RIVER"

class UserStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    EXPIRED = "EXPIRED"

# --- TABLE UTILISATEURS (SaaS) ---
class User(Base):
    __tablename__ = "users"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email = Column(String, unique=True, nullable=False, index=True)
    player_id = Column(String, nullable=True)  # Rempli après interception getHands
    license_key = Column(String(36), unique=True, nullable=False, index=True)
    fingerprint = Column(String, nullable=True)  # Anti-partage (1 poste à la fois)
    status = Column(String, default=UserStatus.ACTIVE.value)
    expiration_date = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    last_seen = Column(DateTime, default=datetime.datetime.utcnow)
    is_admin = Column(Boolean, default=False)
    total_hands_count = Column(Integer, default=0)  # Counter-cache pour éviter COUNT(*)

    aliases = relationship("UserAlias", back_populates="user", cascade="all, delete-orphan")
    hands = relationship("Hand", back_populates="owner")

class UserAlias(Base):
    __tablename__ = "user_aliases"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    pseudo = Column(String, nullable=False, index=True)  # Nom affiché sur Unibet
    platform = Column(String, default="unibet")
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    user = relationship("User", back_populates="aliases")

# --- TABLES D'HISTORIQUE (RAW DATA) ---
class Hand(Base):
    __tablename__ = "hands"
    id = Column(String, primary_key=True, index=True)
    date_played = Column(DateTime)
    game_type = Column(String) # "HEXAPRO", "CASH", etc.
    buy_in = Column(Float, default=0.0)
    profit = Column(Float, default=0.0)
    raw_history = Column(Text) # Le JSON complet pour le replay

    # Contexte de la main
    is_heads_up = Column(Boolean, default=False)
    button_seat = Column(Integer, default=1)

    # Multi-user : propriétaire de la main
    owner_id = Column(String(36), ForeignKey("users.id"), nullable=True)

    # 🔥 SAUVETAGE SUPABASE : Flag de santé pour éviter les JOINs coûteux (600k+ lignes)
    # TRUE = Main vide (0 joueurs/actions) | FALSE = Main complète
    is_empty = Column(Boolean, default=False, nullable=False, index=True)

    # Stack Buckets : Valeur de la BB en jetons (ex: 60.0 pour des blindes 30/60)
    # Extrait du header de la main à l'import. Nécessaire pour le calcul des buckets.
    bb_value = Column(Float, nullable=True)

    # Phase 3: Mains révélées au showdown — {PlayerName: "AhKs"}
    showdown_hands = Column(JSONB, nullable=True)

    # SD/NSD : TRUE si la main est allée jusqu'au showdown (section *** Showdown ***)
    went_to_showdown = Column(Boolean, nullable=True)

    # Index composite pour les requêtes filtrées par owner + triées par date
    __table_args__ = (
        Index('idx_hands_owner_date', 'owner_id', 'date_played'),
        Index('idx_hands_owner_date_empty', 'owner_id', 'date_played', 'is_empty'),
        Index('idx_hands_owner_date_sd', 'owner_id', 'date_played', 'went_to_showdown'),
    )

    owner = relationship("User", back_populates="hands")
    players = relationship("Player", back_populates="hand", cascade="all, delete-orphan")
    actions = relationship("Action", back_populates="hand", cascade="all, delete-orphan")

class Player(Base):
    __tablename__ = "players"
    id = Column(Integer, primary_key=True, index=True)
    hand_id = Column(String, ForeignKey("hands.id"))
    name = Column(String, index=True)
    seat = Column(Integer)
    stack = Column(Float)
    position = Column(String) # BTN, SB, BB
    
    # Résultats de la main pour ce joueur
    is_hero = Column(Boolean, default=False)
    winnings = Column(Float, default=0.0) 
    
    hand = relationship("Hand", back_populates="players")

class Action(Base):
    __tablename__ = "actions"
    id = Column(Integer, primary_key=True, index=True)
    hand_id = Column(String, ForeignKey("hands.id"))
    player_name = Column(String)
    street = Column(String) # PREFLOP, FLOP...
    move = Column(String) # BET, CHECK, RAISE, FOLD, CALL
    amount = Column(Float, default=0.0)
    
    hand = relationship("Hand", back_populates="actions")

# --- TABLE INTELLIGENCE (PROFILING) ---
class Villain(Base):
    __tablename__ = "villains"
    name = Column(String, primary_key=True, index=True)
    last_seen = Column(DateTime, default=datetime.datetime.utcnow)
    
    # --- STATS GLOBALES ---
    total_hands = Column(Integer, default=0)
    agg_factor = Column(Float, default=0.0) # AF Global
    note = Column(String, nullable=True)    # Note utilisateur
    
    # --- CONTEXTE 3-MAX ---
    hands_3m = Column(Integer, default=0)
    vpip_3m = Column(Float, default=0.0) # Changé en Float pour précision
    pfr_3m = Column(Float, default=0.0)
    three_bet_3m = Column(Float, default=0.0)
    three_bet_opp_3m = Column(Integer, default=0)
    
    # --- CONTEXTE HEADS-UP ---
    hands_hu = Column(Integer, default=0)
    vpip_hu = Column(Float, default=0.0)
    pfr_hu = Column(Float, default=0.0)
    three_bet_hu = Column(Float, default=0.0)
    three_bet_opp_hu = Column(Integer, default=0)

    # =========================================================
    # --- NOUVEAUTÉ V12 : STATS POST-FLOP PAR CONTEXTE ---
    # =========================================================

    # --- C-BET FLOP PAR CONTEXTE ---
    cbet_flop_made_hu = Column(Integer, default=0)
    cbet_flop_opp_hu = Column(Integer, default=0)
    cbet_flop_made_3m = Column(Integer, default=0)
    cbet_flop_opp_3m = Column(Integer, default=0)

    # --- FOLD TO C-BET PAR CONTEXTE ---
    fold_to_cbet_flop_hu = Column(Integer, default=0)
    fold_to_cbet_flop_opp_hu = Column(Integer, default=0)
    fold_to_cbet_flop_3m = Column(Integer, default=0)
    fold_to_cbet_flop_opp_3m = Column(Integer, default=0)

    # --- AGGRESSION FACTOR PAR CONTEXTE ---
    postflop_agg_hu = Column(Integer, default=0)  # Actions agressives HU
    postflop_opp_hu = Column(Integer, default=0)  # Opportunités HU
    postflop_agg_3m = Column(Integer, default=0)  # Actions agressives 3-Max
    postflop_opp_3m = Column(Integer, default=0)  # Opportunités 3-Max

    # --- POST-FLOP GÉNÉRAL ---
    cbet_flop_made = Column(Integer, default=0)
    cbet_flop_opp = Column(Integer, default=0) 
    cbet_turn_made = Column(Integer, default=0)
    cbet_turn_opp = Column(Integer, default=0)

    fold_to_cbet_flop = Column(Integer, default=0)
    fold_to_cbet_flop_opp = Column(Integer, default=0)

    # --- AGGRESSION FACTOR (AF) ---
    postflop_agg = Column(Integer, default=0)  # Actions agressives post-flop (BET, RAISE, ALL-IN)
    postflop_opp = Column(Integer, default=0)  # Opportunités d'action post-flop (toutes actions)

    # --- SCÉNARIOS SPÉCIFIQUES ---
    cbet_raise_flop_made = Column(Integer, default=0)
    cbet_raise_flop_opp = Column(Integer, default=0)
    cbet_raise_turn_made = Column(Integer, default=0)
    cbet_raise_turn_opp = Column(Integer, default=0)
    
    cbet_limp_flop_made = Column(Integer, default=0)
    cbet_limp_flop_opp = Column(Integer, default=0)
    cbet_limp_turn_made = Column(Integer, default=0)
    cbet_limp_turn_opp = Column(Integer, default=0)
    
    # =========================================================
    # --- NOUVEAUTÉ V11 : STATS AVANCÉES PAR POSITION ---
    # =========================================================

    # --- BOUTON (BTN) ---
    hands_btn = Column(Integer, default=0)
    vpip_btn = Column(Float, default=0.0)
    pfr_btn = Column(Float, default=0.0)
    af_btn = Column(Float, default=0.0) # Agression %
    postflop_agg_btn = Column(Integer, default=0)  # Actions agressives BTN post-flop
    postflop_opp_btn = Column(Integer, default=0)  # Opportunités BTN post-flop

    cbet_btn_made = Column(Integer, default=0)
    cbet_btn_opp = Column(Integer, default=0)
    fold_cb_btn_made = Column(Integer, default=0)
    fold_cb_btn_opp = Column(Integer, default=0)

    # --- SMALL BLIND (SB) ---
    hands_sb = Column(Integer, default=0)
    vpip_sb = Column(Float, default=0.0)
    pfr_sb = Column(Float, default=0.0)
    af_sb = Column(Float, default=0.0)
    postflop_agg_sb = Column(Integer, default=0)  # Actions agressives SB post-flop
    postflop_opp_sb = Column(Integer, default=0)  # Opportunités SB post-flop

    cbet_sb_made = Column(Integer, default=0)
    cbet_sb_opp = Column(Integer, default=0)
    fold_cb_sb_made = Column(Integer, default=0)
    fold_cb_sb_opp = Column(Integer, default=0)

    # --- BIG BLIND (BB) ---
    hands_bb = Column(Integer, default=0)
    vpip_bb = Column(Float, default=0.0)
    pfr_bb = Column(Float, default=0.0)
    af_bb = Column(Float, default=0.0)
    postflop_agg_bb = Column(Integer, default=0)  # Actions agressives BB post-flop
    postflop_opp_bb = Column(Integer, default=0)  # Opportunités BB post-flop

    cbet_bb_made = Column(Integer, default=0)
    cbet_bb_opp = Column(Integer, default=0)
    fold_cb_bb_made = Column(Integer, default=0)
    fold_cb_bb_opp = Column(Integer, default=0)

    # =========================================================
    # --- NOUVEAUTÉ V13 : STATS HU PAR POSITION + LIMP ---
    # =========================================================

    # --- STATS BTN EN HU ---
    hands_btn_hu = Column(Integer, default=0)
    vpip_btn_hu = Column(Float, default=0.0)
    pfr_btn_hu = Column(Float, default=0.0)
    limp_btn_hu = Column(Integer, default=0)  # Tracking des limps BTN HU
    af_btn_hu = Column(Float, default=0.0)
    postflop_agg_btn_hu = Column(Integer, default=0)
    postflop_opp_btn_hu = Column(Integer, default=0)
    cbet_btn_hu_made = Column(Integer, default=0)
    cbet_btn_hu_opp = Column(Integer, default=0)
    fold_cb_btn_hu_made = Column(Integer, default=0)
    fold_cb_btn_hu_opp = Column(Integer, default=0)

    # --- STATS BB EN HU ---
    hands_bb_hu = Column(Integer, default=0)
    vpip_bb_hu = Column(Float, default=0.0)
    pfr_bb_hu = Column(Float, default=0.0)
    three_bet_bb_hu = Column(Integer, default=0)
    three_bet_opp_bb_hu = Column(Integer, default=0)
    af_bb_hu = Column(Float, default=0.0)
    postflop_agg_bb_hu = Column(Integer, default=0)
    postflop_opp_bb_hu = Column(Integer, default=0)
    cbet_bb_hu_made = Column(Integer, default=0)
    cbet_bb_hu_opp = Column(Integer, default=0)
    fold_cb_bb_hu_made = Column(Integer, default=0)
    fold_cb_bb_hu_opp = Column(Integer, default=0)
    fold_vs_steal_bb_hu = Column(Integer, default=0)     # Fold vs Steal BB HU
    fold_vs_shove_bb_hu = Column(Integer, default=0)     # Fold vs Shove BB HU
    fold_vs_open_bb_hu = Column(Integer, default=0)      # Fold vs Open Raise BB HU
    faced_shove_bb_hu = Column(Integer, default=0)       # Times BB faced a shove from BTN in HU
    faced_open_raise_bb_hu = Column(Integer, default=0)  # Times BB faced an open raise from BTN in HU

    # --- PHASE 6 : LIMP FOLLOW-UP ---
    limp_facing_raise_opp = Column(Integer, default=0)
    limp_fold = Column(Integer, default=0)
    limp_call = Column(Integer, default=0)
    limp_reraise = Column(Integer, default=0)
    limp_reshove = Column(Integer, default=0)

    # --- PHASE 6 : ISO THEN FOLD TO 3-BET ---
    iso_then_fold_to_3bet = Column(Integer, default=0)
    iso_then_fold_to_3bet_opp = Column(Integer, default=0)

    # --- STATS LIMP PAR POSITION (TOUS CONTEXTES) ---
    limp_btn = Column(Integer, default=0)
    limp_sb = Column(Integer, default=0)
    limp_bb = Column(Integer, default=0)

    # =========================================================
    # --- PHASE 2 : STACK BUCKETS (JSONB) ---
    # =========================================================
    # Structure : {"20bb+": {"hands": N, "vpip": N, "pfr": N, ...}, "16-20bb": {...}, ...}
    # Buckets : "20bb+" | "16-20bb" | "13-16bb" | "10-13bb" | "8-10bb" | "3-8bb"
    # Peuplés uniquement par run_stats_calculation (régénération complète).
    stats_hu   = Column(JSONB, nullable=True)   # Stats HU segmentées par profondeur de tapis
    stats_3max = Column(JSONB, nullable=True)   # Stats 3-Max segmentées par profondeur de tapis

    # --- PHASE 3 : SPECTRAL MATRIX ---
    # Compteur global des mains vues au showdown : {"AA": 5, "AKs": 12, "72o": 1, ...}
    hand_matrix = Column(JSONB, nullable=True)

# --- TABLE JOURS VIDES VÉRIFIÉS ---
class VerifiedEmptyDay(Base):
    __tablename__ = "verified_empty_days"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    day = Column(DateTime, nullable=False)  # Date du jour (YYYY-MM-DD)
    verified_at = Column(DateTime, default=datetime.datetime.utcnow)

    # Index composite pour éviter les doublons et accélérer les requêtes
    __table_args__ = (
        Index('idx_verified_empty_days_user_day', 'user_id', 'day', unique=True),
    )

# --- TABLE CACHE JOURS IMPORTÉS ---
class ImportedDay(Base):
    __tablename__ = "imported_days"
    id = Column(Integer, primary_key=True, autoincrement=True)
    owner_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    day = Column(Date, nullable=False)

    __table_args__ = (
        UniqueConstraint('owner_id', 'day', name='uq_imported_days_owner_day'),
        Index('idx_imported_days_owner_day', 'owner_id', 'day'),
    )


# --- PHASE 2: STATS PROCESSING QUEUE ---
# 🔥 Queue persistante pour calcul stats asynchrone (BackgroundTasks survival)
class StatsProcessingQueue(Base):
    __tablename__ = "stats_processing_queue"
    id = Column(Integer, primary_key=True, index=True)
    hand_id = Column(String(255), ForeignKey("hands.id"), unique=True, nullable=False)
    status = Column(String(20), default="pending", nullable=False, index=True)  # pending, processing, completed, failed
    priority = Column(Integer, default=0)  # Higher = process first
    retry_count = Column(Integer, default=0)
    last_error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, index=True)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)

    # Index composite pour queries efficaces
    __table_args__ = (
        Index('idx_stats_queue_status_priority', 'status', 'priority', 'created_at'),
    )


# =========================================================
# --- GHOST RADAR : TRACKING & ALERTES DISCORD ---
# =========================================================

class LeaderboardSnapshot(Base):
    """Snapshot brut du leaderboard Unibet (top 20 joueurs, capturé toutes les 60s)."""
    __tablename__ = "leaderboard_snapshots"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    captured_at = Column(DateTime, nullable=False)
    players = Column(JSONB, nullable=False)  # [{"initials": "P.V.", "amount": 814}, ...]

    __table_args__ = (
        Index('idx_lb_snapshots_user_captured', 'user_id', 'captured_at'),
    )


class RadarPlayerState(Base):
    """Machine d'état ONLINE/OFFLINE par joueur cible par utilisateur."""
    __tablename__ = "radar_player_states"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    initials = Column(String(10), nullable=False)
    last_known_amount = Column(Integer, nullable=True)
    last_activity_at = Column(DateTime, nullable=True)     # Dernière fois que les points ont augmenté
    current_status = Column(String(10), default="UNKNOWN") # ONLINE | OFFLINE | UNKNOWN
    last_alert_status = Column(String(10), nullable=True)  # Dernier statut alerté (anti-doublon)
    last_alert_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow)

    __table_args__ = (
        UniqueConstraint('user_id', 'initials', name='uq_radar_state_user_initials'),
        Index('idx_radar_state_user', 'user_id'),
    )


class RadarTargetPlayer(Base):
    """Watchlist des joueurs à surveiller par utilisateur."""
    __tablename__ = "radar_target_players"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    initials = Column(String(10), nullable=False)
    label = Column(String(100), nullable=True)  # Nom optionnel (ex: "Pierre V.")
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    __table_args__ = (
        UniqueConstraint('user_id', 'initials', name='uq_radar_target_user_initials'),
        Index('idx_radar_target_user', 'user_id'),
    )


class RadarConfig(Base):
    """Configuration du radar par utilisateur (webhook Discord, seuils)."""
    __tablename__ = "radar_configs"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, unique=True)
    discord_webhook_url = Column(String(500), nullable=True)
    offline_threshold_minutes = Column(Integer, default=15)
    polling_enabled = Column(Boolean, default=True)
    notify_in_app = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow)


class Notification(Base):
    """Notification in-app pour alertes radar et système."""
    __tablename__ = "notifications"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    type = Column(String(50), nullable=False)       # 'radar_online', 'radar_offline', 'system'
    title = Column(String(200), nullable=False)
    body = Column(Text, nullable=False)
    metadata_ = Column("metadata", JSONB, nullable=True)  # {initials, amount, label}
    read = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    __table_args__ = (
        Index('idx_notif_user_created', 'user_id', 'created_at'),
    )