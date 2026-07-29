<script setup>
import { ref, inject, computed } from 'vue'
import { Grid3x3, Info } from 'lucide-vue-next'

const selectedVillain = inject('selectedVillain')

const emit = defineEmits(['cell-click'])

// ─────────────────────────────────────────────────────────────
// Données de la grille
// ─────────────────────────────────────────────────────────────
const RANKS = ['A', 'K', 'Q', 'J', 'T', '9', '8', '7', '6', '5', '4', '3', '2']

const handMatrix = computed(() => selectedVillain.value?.hand_matrix || {})

const totalShowdowns = computed(() =>
  Object.values(handMatrix.value).reduce((s, n) => s + n, 0)
)

const maxCount = computed(() =>
  Math.max(...Object.values(handMatrix.value), 1)
)

// Top 8 mains les plus vues
const topHands = computed(() =>
  Object.entries(handMatrix.value)
    .filter(([, n]) => n > 0)
    .sort(([, a], [, b]) => b - a)
    .slice(0, 8)
)

// ─────────────────────────────────────────────────────────────
// Cellule
// ─────────────────────────────────────────────────────────────
function cellKey(r, c) {
  if (r === c) return RANKS[r] + RANKS[c]         // Paire
  if (r < c)  return RANKS[r] + RANKS[c] + 's'   // Suited  (triangle haut-gauche)
  return             RANKS[c] + RANKS[r] + 'o'   // Offsuit (triangle bas-droit)
}

function cellCount(r, c) {
  return handMatrix.value[cellKey(r, c)] || 0
}

function cellFreq(r, c) {
  const count = cellCount(r, c)
  if (!totalShowdowns.value || count === 0) return 0
  return (count / totalShowdowns.value) * 100
}

// GTO Wizard style: couleur + opacité proportionnelle à la fréquence
function cellStyle(r, c) {
  const count = cellCount(r, c)

  // Base background
  if (count === 0) {
    return {
      background: r === c
        ? 'rgba(15,23,42,0.9)'
        : r < c
          ? 'rgba(2,6,23,0.7)'
          : 'rgba(2,6,23,0.7)',
      borderColor: r === c
        ? 'rgba(71,85,105,0.3)'
        : 'rgba(51,65,85,0.2)',
    }
  }

  // Intensité logarithmique pour mieux différencier les fréquences faibles
  const raw = count / maxCount.value
  const intensity = 0.25 + Math.sqrt(raw) * 0.75

  if (r === c) {
    // Paires → bleu roi (GTO Wizard = bleu)
    return {
      background: `rgba(59,130,246,${(intensity * 0.85).toFixed(2)})`,
      borderColor: `rgba(147,197,253,${(intensity * 0.5).toFixed(2)})`,
      boxShadow: intensity > 0.6 ? `0 0 6px rgba(59,130,246,${(intensity * 0.4).toFixed(2)})` : 'none',
    }
  }
  if (r < c) {
    // Suited → vert (GTO Wizard = vert)
    return {
      background: `rgba(16,185,129,${(intensity * 0.82).toFixed(2)})`,
      borderColor: `rgba(110,231,183,${(intensity * 0.45).toFixed(2)})`,
      boxShadow: intensity > 0.6 ? `0 0 6px rgba(16,185,129,${(intensity * 0.35).toFixed(2)})` : 'none',
    }
  }
  // Offsuit → rouge-brique (GTO Wizard = rouge/orange)
  return {
    background: `rgba(239,68,68,${(intensity * 0.78).toFixed(2)})`,
    borderColor: `rgba(252,165,165,${(intensity * 0.4).toFixed(2)})`,
    boxShadow: intensity > 0.6 ? `0 0 6px rgba(239,68,68,${(intensity * 0.3).toFixed(2)})` : 'none',
  }
}

// ─────────────────────────────────────────────────────────────
// Tooltip hover
// ─────────────────────────────────────────────────────────────
const hoveredCell = ref(null)

function onEnter(r, c) {
  const count = cellCount(r, c)
  const key = cellKey(r, c)
  const type = r === c ? 'Paire' : r < c ? 'Suited' : 'Offsuit'
  const pct = totalShowdowns.value > 0
    ? ((count / totalShowdowns.value) * 100).toFixed(1)
    : '0.0'
  hoveredCell.value = { key, count, type, pct }
}

function onLeave() {
  hoveredCell.value = null
}

function onCellClick(r, c) {
  const count = cellCount(r, c)
  if (count > 0) {
    emit('cell-click', { combo: cellKey(r, c), count })
  }
}
</script>

<template>
  <div class="flex flex-col gap-4 animate-fade-in-up">

    <!-- ── En-tête ── -->
    <div class="flex items-center justify-between">
      <div class="flex items-center gap-2">
        <Grid3x3 :size="15" class="text-blue-400" />
        <span class="text-[11px] font-black text-slate-200 uppercase tracking-widest">Spectral Matrix</span>
        <span class="text-[10px] text-slate-600 font-mono">Showdown Range Explorer</span>
      </div>
      <div v-if="selectedVillain && totalShowdowns > 0" class="flex items-center gap-3">
        <div class="text-right">
          <div class="text-[9px] text-slate-600 uppercase tracking-wide font-bold">Showdowns</div>
          <div class="text-lg font-black text-blue-400 leading-none tabular-nums">{{ totalShowdowns }}</div>
        </div>
      </div>
    </div>

    <!-- ── État vide : pas de villain ── -->
    <div v-if="!selectedVillain"
      class="flex flex-col items-center justify-center py-16 text-slate-600">
      <Grid3x3 :size="36" class="mb-3 opacity-20" />
      <p class="text-xs font-mono">Sélectionnez un joueur pour explorer sa range</p>
    </div>

    <!-- ── État vide : pas de showdown ── -->
    <div v-else-if="totalShowdowns === 0"
      class="flex flex-col items-center justify-center py-16 text-slate-600">
      <Info :size="32" class="mb-3 opacity-20" />
      <p class="text-xs font-mono">Aucun showdown enregistré pour ce joueur</p>
      <p class="text-[10px] text-slate-700 font-mono mt-1">Les mains révélées au showdown apparaîtront ici</p>
    </div>

    <!-- ── Matrice GTO-style ── -->
    <div v-else class="flex flex-col gap-3">

      <!-- Légende compacte -->
      <div class="flex items-center gap-4 border-b border-slate-800 pb-2.5">
        <div class="flex items-center gap-1.5">
          <span class="w-2.5 h-2.5 rounded-[2px] inline-block" style="background:rgba(59,130,246,0.75)"></span>
          <span class="text-[10px] text-slate-500 font-mono">Paires</span>
        </div>
        <div class="flex items-center gap-1.5">
          <span class="w-2.5 h-2.5 rounded-[2px] inline-block" style="background:rgba(16,185,129,0.75)"></span>
          <span class="text-[10px] text-slate-500 font-mono">Suited</span>
        </div>
        <div class="flex items-center gap-1.5">
          <span class="w-2.5 h-2.5 rounded-[2px] inline-block" style="background:rgba(239,68,68,0.7)"></span>
          <span class="text-[10px] text-slate-500 font-mono">Offsuit</span>
        </div>
        <!-- Barre de gradient fréquence -->
        <div class="flex items-center gap-2 ml-auto">
          <span class="text-[10px] text-slate-700 font-mono">rare</span>
          <div class="w-16 h-2 rounded" style="background: linear-gradient(to right, rgba(59,130,246,0.15), rgba(59,130,246,0.95))"></div>
          <span class="text-[10px] text-slate-500 font-mono">fréquent</span>
        </div>
      </div>

      <!-- Info hover -->
      <div class="h-6 flex items-center">
        <transition name="fade">
          <div v-if="hoveredCell"
            class="flex items-center gap-2.5 text-[11px] font-mono bg-slate-800 border border-slate-700 rounded px-2.5 py-1">
            <span class="text-white font-black">{{ hoveredCell.key }}</span>
            <span class="text-slate-500">{{ hoveredCell.type }}</span>
            <span class="text-blue-400 font-bold">{{ hoveredCell.count }}×</span>
            <span class="text-slate-600">{{ hoveredCell.pct }}%</span>
          </div>
        </transition>
      </div>

      <!-- Grille 13×13 dense (GTO Wizard style) -->
      <div class="w-full overflow-hidden">
        <div
          style="display: grid; grid-template-columns: 18px repeat(13, 1fr); gap: 2px;"
        >
          <!-- Ligne d'en-tête (colonnes) -->
          <div></div>
          <div
            v-for="rank in RANKS"
            :key="'h-' + rank"
            class="text-center text-[10px] text-slate-600 font-black pb-0.5"
          >{{ rank }}</div>

          <!-- Lignes de données -->
          <template v-for="(_, ri) in RANKS" :key="'row-' + ri">

            <!-- Label de ligne -->
            <div class="flex items-center justify-center text-[10px] text-slate-600 font-black">
              {{ RANKS[ri] }}
            </div>

            <!-- 13 cellules -->
            <div
              v-for="(_, ci) in RANKS"
              :key="'cell-' + ri + '-' + ci"
              :style="cellStyle(ri, ci)"
              class="relative aspect-square rounded-[2px] flex flex-col items-center justify-center border border-transparent transition-all duration-75 hover:brightness-125 hover:z-10 hover:scale-105 hover:shadow-lg select-none"
              :class="cellCount(ri, ci) > 0 ? 'cursor-pointer' : 'cursor-default'"
              @mouseenter="onEnter(ri, ci)"
              @mouseleave="onLeave"
              @click="onCellClick(ri, ci)"
            >
              <!-- Nom de la main -->
              <span
                class="leading-none font-bold text-white select-none"
                :class="cellCount(ri, ci) > 0 ? 'opacity-95' : 'opacity-20'"
                style="font-size: clamp(7px, 1.1vw, 11px)"
              >{{ cellKey(ri, ci) }}</span>

              <!-- Fréquence (visible si > 0) -->
              <span
                v-if="cellFreq(ri, ci) >= 1"
                class="leading-none text-white/70 tabular-nums mt-[1px]"
                style="font-size: clamp(6px, 0.9vw, 9px)"
              >{{ cellFreq(ri, ci).toFixed(0) }}%</span>
            </div>

          </template>
        </div>
      </div>

      <!-- Top mains (bandeau compact) -->
      <div class="border-t border-slate-800 pt-3 flex flex-col gap-2">
        <div class="text-[9px] text-slate-600 uppercase tracking-widest font-bold">Top mains révélées</div>
        <div class="flex flex-wrap gap-1">
          <div
            v-for="([hand, count], idx) in topHands"
            :key="hand"
            class="flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] border cursor-pointer hover:brightness-125 transition-all"
            @click="emit('cell-click', { combo: hand, count })"
            :class="
              hand.endsWith('s')
                ? 'bg-emerald-950/60 border-emerald-800/40'
                : hand.length === 2
                  ? 'bg-blue-950/60 border-blue-800/40'
                  : 'bg-red-950/60 border-red-900/40'
            "
          >
            <span
              class="font-black tabular-nums"
              :class="hand.endsWith('s') ? 'text-emerald-400' : hand.length === 2 ? 'text-blue-400' : 'text-red-400'"
            >{{ hand }}</span>
            <span class="text-slate-500 font-mono">×{{ count }}</span>
            <span class="text-slate-700 font-mono">{{ ((count / totalShowdowns) * 100).toFixed(0) }}%</span>
          </div>
        </div>
      </div>

    </div>
  </div>
</template>

<style scoped>
.fade-enter-active, .fade-leave-active { transition: opacity 0.1s; }
.fade-enter-from, .fade-leave-to { opacity: 0; }
</style>
