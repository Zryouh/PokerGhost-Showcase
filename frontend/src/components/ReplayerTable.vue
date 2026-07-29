<script setup>
import { computed, watch } from 'vue'
import PlayingCard from './PlayingCard.vue'

const props = defineProps({
  state:      { type: Object, required: true },
  buttonSeat: { type: Number, default: 1 },
  bbValue:    { type: Number, default: 0 }
})

// ── Debug ─────────────────────────────────────────────────────────────────────
watch(
  () => props.state?.players,
  (players) => {
    console.log('[ReplayerTable] players:', players?.length, players?.map(p => p.name))
  },
  { immediate: true }
)

// ── Constants ─────────────────────────────────────────────────────────────────
const TABLE_CX = 400
const TABLE_CY = 245
const CARD_DX1 = -28   // left edge of card-1 relative to pod centre
const CARD_DX2 =   1   // left edge of card-2 (26 px wide + 3 px gap)

// ── Seat positions (800×500 viewBox) ─────────────────────────────────────────
// Index 0 = hero (always bottom-centre)
const seatPositions = computed(() => {
  const n = (props.state?.players || []).length
  if (n === 0) return []
  if (n <= 2) return [
    { x: 400, y: 420 },
    { x: 400, y:  72 }
  ]
  if (n === 3) return [
    { x: 400, y: 420 },
    { x: 120, y: 152 },
    { x: 680, y: 152 }
  ]
  if (n === 4) return [
    { x: 400, y: 420 },
    { x: 105, y: 245 },
    { x: 400, y:  72 },
    { x: 695, y: 245 }
  ]
  if (n === 5) return [
    { x: 400, y: 420 },
    { x: 105, y: 318 },
    { x: 185, y:  92 },
    { x: 615, y:  92 },
    { x: 695, y: 318 }
  ]
  // 6-max default (also covers 7+)
  return [
    { x: 400, y: 420 },
    { x: 110, y: 320 },
    { x: 110, y: 128 },
    { x: 400, y:  64 },
    { x: 690, y: 128 },
    { x: 690, y: 320 }
  ]
})

// ── Players: hero first (index 0), then by seat number ───────────────────────
const orderedPlayers = computed(() => {
  const ps = [...(props.state?.players || [])]
  ps.sort((a, b) => {
    if (a.isHero && !b.isHero) return -1
    if (!a.isHero && b.isHero) return  1
    return (a.seat || 0) - (b.seat || 0)
  })
  return ps
})

// ── Card vertical offset relative to pod centre ───────────────────────────────
// Pod rect: y = -38 (top) to y = +12 (bottom, height 50)
// Cards above pod (bottom-half players): card bottom = pod top - 3px gap → dy = -38 - 3 - 36 = -77
// Cards below pod (top-half players):    card top   = pod bottom + 3px gap → dy = 12 + 3 = 15
function cardOffsetY(posY) {
  return posY > TABLE_CY ? -77 : 15
}

// ── Chip position: 55% of way from player toward table centre ─────────────────
function chipPos(pos) {
  const t = 0.55
  return {
    x: Math.round(pos.x + t * (TABLE_CX - pos.x)),
    y: Math.round(pos.y + t * (TABLE_CY - pos.y))
  }
}

// ── Formatters ────────────────────────────────────────────────────────────────
function formatAmount(amount) {
  if (amount == null || amount === 0) return '0'
  if (props.bbValue > 0) {
    const bb = amount / props.bbValue
    return (Number.isInteger(bb) ? bb : parseFloat(bb.toFixed(1))) + 'bb'
  }
  return amount % 1 === 0 ? String(amount) : amount.toFixed(2)
}

function truncName(name) {
  if (!name) return '???'
  return name.length > 10 ? name.slice(0, 9) + '..' : name
}

// ── Action badge ──────────────────────────────────────────────────────────────
function actionColor(move) {
  const m = (move || '').toUpperCase()
  if (m === 'FOLD')  return '#ef4444'
  if (m === 'CHECK') return '#475569'
  if (m === 'CALL')  return '#22c55e'
  if (m === 'POST')  return '#6366f1'
  return '#f59e0b'  // BET / RAISE / ALL-IN
}

function actionLabel(move, amount) {
  const m = (move || '').toUpperCase()
  const label = m === 'ALL-IN' ? 'SHOVE' : m
  if (amount > 0 && m !== 'FOLD' && m !== 'CHECK') {
    return `${label} ${formatAmount(amount)}`
  }
  return label
}

function isActingPlayer(player) {
  return !!(props.state?.action?.player === player.name)
}

// ── Board cards ───────────────────────────────────────────────────────────────
const boardCards = computed(() => {
  const cards = props.state?.board || []
  if (!cards.length) return []
  const W = 38, GAP = 5
  const totalW = cards.length * W + (cards.length - 1) * GAP
  const startX = TABLE_CX - totalW / 2
  return cards.map((card, i) => ({
    card,
    x: Math.round(startX + i * (W + GAP)),
    y: 197
  }))
})

// ── Pot text ──────────────────────────────────────────────────────────────────
const potText = computed(() => {
  const p = props.state?.pot
  return p > 0 ? `POT  ${formatAmount(p)}` : ''
})
</script>

<template>
  <div style="position: relative; width: 100%; height: 100%;">
    <svg
      viewBox="0 0 800 500"
      preserveAspectRatio="xMidYMid meet"
      style="position: absolute; inset: 0; width: 100%; height: 100%; display: block;"
    >
      <!-- ═══ SVG Filters & Gradients ═══ -->
      <defs>
        <filter id="grayscale">
          <feColorMatrix type="saturate" values="0" />
        </filter>
        <!-- Chip gradient -->
        <radialGradient id="chipGrad" cx="40%" cy="35%" r="60%">
          <stop offset="0%"   stop-color="#1e4976" />
          <stop offset="100%" stop-color="#0a2540" />
        </radialGradient>
        <!-- Chip shadow -->
        <filter id="chipShadow" x="-20%" y="-20%" width="140%" height="140%">
          <feDropShadow dx="0" dy="1.5" stdDeviation="1.5" flood-color="#000" flood-opacity="0.35" />
        </filter>
        <!-- Table rail gradient -->
        <linearGradient id="railGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%"   stop-color="#3d1f0e" />
          <stop offset="45%"  stop-color="#6b3a1f" />
          <stop offset="100%" stop-color="#3d1f0e" />
        </linearGradient>
        <!-- Felt gradient -->
        <radialGradient id="feltGrad" cx="50%" cy="48%" r="55%">
          <stop offset="0%"   stop-color="#1a6b42" />
          <stop offset="100%" stop-color="#064e2b" />
        </radialGradient>
        <!-- Felt inner shadow -->
        <filter id="feltShadow" x="-5%" y="-5%" width="110%" height="110%">
          <feGaussianBlur in="SourceAlpha" stdDeviation="8" result="blur" />
          <feComposite in="blur" in2="SourceGraphic" operator="in" result="shadow" />
          <feFlood flood-color="#000" flood-opacity="0.25" result="color" />
          <feComposite in="color" in2="shadow" operator="in" result="darkShadow" />
          <feMerge>
            <feMergeNode in="darkShadow" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>

      <!-- ═══ Background ═══ -->
      <rect x="0" y="0" width="800" height="500" fill="#080e1a" />

      <!-- ═══ Wood Rail ═══ -->
      <ellipse cx="400" cy="245" rx="330" ry="190"
               fill="url(#railGrad)" stroke="#2a1508" stroke-width="2" />

      <!-- ═══ Felt ═══ -->
      <ellipse cx="400" cy="245" rx="310" ry="175"
               fill="url(#feltGrad)" filter="url(#feltShadow)"
               stroke="rgba(255,255,255,0.06)" stroke-width="1" />
      <!-- Inner line -->
      <ellipse cx="400" cy="245" rx="293" ry="160"
               fill="none" stroke="rgba(255,255,255,0.06)" stroke-width="0.5" />

      <!-- Watermark -->
      <text x="400" y="280" text-anchor="middle"
            fill="rgba(34,211,238,0.05)" font-size="42" font-weight="700"
            font-family="'Segoe UI', system-ui, sans-serif" letter-spacing="6">
        POKER GHOST
      </text>

      <!-- ═══ Board cards ═══ -->
      <g v-for="bc in boardCards" :key="bc.card + bc.x">
        <g :transform="`translate(${bc.x}, ${bc.y})`">
          <PlayingCard :card="bc.card" :face-down="false" :mini="false" />
        </g>
      </g>

      <!-- Street label (above board) -->
      <text
        v-if="state.street && state.street !== 'PREFLOP' && boardCards.length"
        x="400" y="192" text-anchor="middle"
        fill="rgba(34,211,238,0.5)" font-size="9" font-weight="600"
        font-family="'Segoe UI', system-ui, sans-serif" letter-spacing="2"
      >{{ state.street }}</text>

      <!-- ═══ Pot ═══ -->
      <g v-if="potText">
        <rect x="342" y="256" width="116" height="22" rx="5"
              fill="#0a1628" fill-opacity="0.8"
              stroke="#22d3ee" stroke-width="0.8" />
        <text x="400" y="272" text-anchor="middle"
              fill="#e2e8f0" font-size="11" font-weight="700"
              font-family="'Segoe UI Mono', 'Courier New', monospace">
          {{ potText }}
        </text>
      </g>
      <text v-if="state.potOdds != null"
            x="400" y="289" text-anchor="middle"
            fill="#94a3b8" font-size="9" font-weight="600"
            font-family="'Segoe UI Mono', monospace">
        POT ODDS {{ state.potOdds }}%
      </text>

      <!-- ═══ Players ═══ -->
      <g v-for="(player, idx) in orderedPlayers" :key="player.name || idx">

        <!-- Bet chip — casino style -->
        <g v-if="player.currentBet > 0 && seatPositions[idx]"
           filter="url(#chipShadow)">
          <!-- Outer rim -->
          <circle
            :cx="chipPos(seatPositions[idx]).x"
            :cy="chipPos(seatPositions[idx]).y"
            r="16" fill="url(#chipGrad)" stroke="#38bdf8" stroke-width="1.4"
          />
          <!-- 8 edge notches -->
          <rect v-for="n in 8" :key="'notch-'+player.name+n"
                :x="chipPos(seatPositions[idx]).x - 1.5"
                :y="chipPos(seatPositions[idx]).y - 16"
                width="3" height="5" rx="0.8"
                fill="#7dd3fc" opacity="0.7"
                :transform="`rotate(${(n-1)*45}, ${chipPos(seatPositions[idx]).x}, ${chipPos(seatPositions[idx]).y})`"
          />
          <!-- Inner circle -->
          <circle
            :cx="chipPos(seatPositions[idx]).x"
            :cy="chipPos(seatPositions[idx]).y"
            r="10.5" fill="none" stroke="#38bdf8" stroke-width="0.6" opacity="0.5"
          />
          <!-- Amount text -->
          <text
            :x="chipPos(seatPositions[idx]).x"
            :y="chipPos(seatPositions[idx]).y + 3.5"
            text-anchor="middle" fill="#e0f2fe"
            font-size="8" font-weight="700"
            font-family="'Segoe UI Mono', monospace"
          >{{ formatAmount(player.currentBet) }}</text>
        </g>

        <!-- Player group -->
        <g
          v-if="seatPositions[idx]"
          :transform="`translate(${seatPositions[idx].x}, ${seatPositions[idx].y})`"
        >
          <!-- Active player glow -->
          <ellipse
            v-if="isActingPlayer(player)"
            cx="0" cy="-14" rx="60" ry="36"
            fill="rgba(251,191,36,0.07)"
            stroke="#fbbf24" stroke-width="1.4"
          />
          <!-- Hero subtle glow (when not acting) -->
          <ellipse
            v-else-if="player.isHero"
            cx="0" cy="-14" rx="60" ry="36"
            fill="none" stroke="#22d3ee" stroke-width="0.8" opacity="0.35"
          />

          <!-- ── Hole cards (grayscale + dimmed when folded) ── -->
          <g :opacity="player.isFolded ? 0.5 : 1"
             :filter="player.isFolded ? 'url(#grayscale)' : 'none'">
            <!-- Card 1 -->
            <g :transform="`translate(${CARD_DX1}, ${cardOffsetY(seatPositions[idx].y)})`">
              <PlayingCard
                v-if="player.cards && player.cards[0]"
                :card="player.cards[0]" :face-down="false" :mini="true"
              />
              <PlayingCard
                v-else-if="!player.isFolded"
                card="" :face-down="true" :mini="true"
              />
            </g>

            <!-- Card 2 -->
            <g :transform="`translate(${CARD_DX2}, ${cardOffsetY(seatPositions[idx].y)})`">
              <PlayingCard
                v-if="player.cards && player.cards[1]"
                :card="player.cards[1]" :face-down="false" :mini="true"
              />
              <PlayingCard
                v-else-if="!player.isFolded"
                card="" :face-down="true" :mini="true"
              />
            </g>
          </g>

          <!-- ── Pod (dimmed when folded) ── -->
          <g :opacity="player.isFolded ? 0.4 : 1">
            <rect
              x="-52" y="-38" width="104" height="50" rx="8"
              fill="#0f172a" fill-opacity="0.92"
              :stroke="player.isHero ? '#22d3ee' : (player.isAllIn ? '#f59e0b' : '#334155')"
              :stroke-width="player.isHero ? 1.2 : 0.8"
            />

            <!-- Stack -->
            <text x="0" y="-21" text-anchor="middle"
                  fill="#fbbf24" font-size="10" font-weight="700"
                  font-family="'Segoe UI Mono', 'Courier New', monospace">
              {{ player.stack != null ? formatAmount(player.stack) : '?' }}
            </text>

            <!-- Name -->
            <text x="0" y="-7" text-anchor="middle"
                  fill="#e2e8f0" font-size="10" font-weight="700"
                  font-family="'Segoe UI', system-ui, sans-serif">
              {{ truncName(player.name) }}
            </text>

            <!-- Position -->
            <text
              v-if="player.position"
              x="0" y="6" text-anchor="middle"
              fill="#475569" font-size="8" font-weight="600"
              font-family="'Segoe UI', system-ui, sans-serif"
            >{{ player.position }}</text>

            <!-- Villain HUD mini-stats -->
            <g v-if="player.vilStats">
              <circle cx="-38" cy="6" r="3.5" :fill="player.vilStats.color" />
              <text x="-30" y="8.5" text-anchor="start"
                    fill="#94a3b8" font-size="7" font-weight="600"
                    font-family="'Segoe UI Mono', monospace">
                V:{{ player.vilStats.vpip }} P:{{ player.vilStats.pfr }}
              </text>
            </g>
          </g>

          <!-- All-in banner (overwrites pod top edge) -->
          <g v-if="player.isAllIn">
            <rect x="-24" y="-38" width="48" height="12" rx="3"
                  fill="#b45309" />
            <text x="0" y="-28" text-anchor="middle"
                  fill="#fef3c7" font-size="7" font-weight="800"
                  font-family="sans-serif">ALL-IN</text>
          </g>

          <!-- Dealer button -->
          <g v-if="player.seat === buttonSeat">
            <circle cx="52" cy="-34" r="9"
                    fill="#fefce8" stroke="#a16207" stroke-width="1.2" />
            <text x="52" y="-30" text-anchor="middle"
                  fill="#78350f" font-size="8" font-weight="800"
                  font-family="sans-serif">D</text>
          </g>

          <!-- Action badge (floats above pod — current actor) -->
          <g v-if="isActingPlayer(player) && state.action">
            <rect x="-52" y="-57" width="104" height="18" rx="4"
                  :fill="actionColor(state.action.move)" />
            <text x="0" y="-44" text-anchor="middle"
                  fill="white" font-size="9" font-weight="800"
                  font-family="'Segoe UI', system-ui, sans-serif">
              {{ actionLabel(state.action.move, state.action.amount) }}
            </text>
          </g>

          <!-- Last action badge (below pod — all other players) -->
          <g v-if="!isActingPlayer(player) && player.lastAction">
            <rect x="-36" y="16" width="72" height="15" rx="3"
                  :fill="actionColor(player.lastAction.move)" fill-opacity="0.85" />
            <text x="0" y="27" text-anchor="middle"
                  fill="white" font-size="8" font-weight="700"
                  font-family="'Segoe UI', system-ui, sans-serif">
              {{ actionLabel(player.lastAction.move, player.lastAction.amount) }}
            </text>
          </g>

        </g>
      </g>

    </svg>
  </div>
</template>
