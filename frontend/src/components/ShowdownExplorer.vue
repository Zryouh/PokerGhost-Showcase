<script setup>
import { ref, watch } from 'vue'
import api from '../api.js'
import HandReplayerModal from './HandReplayerModal.vue'
import { X, Eye, Loader2, AlertTriangle, SearchX } from 'lucide-vue-next'

const props = defineProps({
  show: { type: Boolean, default: false },
  villainName: { type: String, required: true },
  combo: { type: String, required: true },
  count: { type: Number, default: 0 },
})

const emit = defineEmits(['close'])

const loading = ref(false)
const error = ref(null)
const hands = ref([])
const total = ref(0)
const replayHandId = ref(null)

watch(() => props.show, async (val) => {
  if (!val) return
  loading.value = true
  error.value = null
  hands.value = []
  total.value = 0
  try {
    const res = await api.get(`/api/v1/villains/${encodeURIComponent(props.villainName)}/showdowns/${encodeURIComponent(props.combo)}`)
    hands.value = res.data.hands || []
    total.value = res.data.total || 0
  } catch (e) {
    error.value = e.response?.data?.detail || 'Erreur lors du chargement'
  } finally {
    loading.value = false
  }
}, { immediate: true })

function onKeydown(e) {
  if (e.key === 'Escape') {
    if (replayHandId.value) {
      replayHandId.value = null
    } else {
      emit('close')
    }
  }
}

function formatDate(iso) {
  if (!iso) return '—'
  const d = new Date(iso)
  return d.toLocaleDateString('fr-FR', { day: '2-digit', month: '2-digit', year: '2-digit' }) +
    ' ' + d.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })
}

function formatProfit(val) {
  if (val == null) return '—'
  const sign = val >= 0 ? '+' : ''
  return sign + val.toFixed(0)
}

function cardColor(suit) {
  if (suit === 'h' || suit === 'd') return 'text-red-400'
  return 'text-blue-300'
}

function renderCards(raw) {
  if (!raw || raw.length < 4) return raw || '—'
  return [raw.slice(0, 2), raw.slice(2, 4)]
}
</script>

<template>
  <Teleport to="body">
    <!-- Backdrop -->
    <div
      v-if="show"
      class="fixed inset-0 z-40 flex items-center justify-center bg-black/60 backdrop-blur-sm"
      @keydown="onKeydown"
      tabindex="0"
      ref="backdrop"
      @vue:mounted="$refs.backdrop?.focus()"
    >
      <!-- Modal -->
      <div
        class="relative w-full max-w-lg max-h-[70vh] flex flex-col rounded-xl border border-slate-700/60 bg-slate-900/95 backdrop-blur-md shadow-2xl overflow-hidden"
        @click.stop
      >
        <!-- Header -->
        <div class="flex items-center justify-between px-5 py-3.5 border-b border-slate-800 bg-slate-900/80">
          <div class="flex items-center gap-3">
            <span class="text-[10px] font-black text-slate-500 uppercase tracking-widest">Showdown Explorer</span>
            <span
              class="text-sm font-black px-2 py-0.5 rounded"
              :class="
                combo.endsWith('s')
                  ? 'bg-emerald-950/70 text-emerald-400 border border-emerald-800/50'
                  : combo.length === 2
                    ? 'bg-blue-950/70 text-blue-400 border border-blue-800/50'
                    : 'bg-red-950/70 text-red-400 border border-red-900/50'
              "
            >{{ combo }}</span>
            <span class="text-xs text-slate-500 font-mono">{{ villainName }}</span>
          </div>
          <button @click="emit('close')" class="p-1 rounded hover:bg-slate-800 text-slate-500 hover:text-white transition-colors">
            <X :size="16" />
          </button>
        </div>

        <!-- Body -->
        <div class="flex-1 overflow-y-auto px-5 py-3 scrollbar-spectral">

          <!-- Loading -->
          <div v-if="loading" class="flex flex-col items-center justify-center py-12 text-slate-500">
            <Loader2 :size="28" class="animate-spin mb-3 opacity-60" />
            <span class="text-xs font-mono">Chargement des mains...</span>
          </div>

          <!-- Error -->
          <div v-else-if="error" class="flex flex-col items-center justify-center py-12 text-red-400">
            <AlertTriangle :size="28" class="mb-3 opacity-60" />
            <span class="text-xs font-mono">{{ error }}</span>
          </div>

          <!-- Empty -->
          <div v-else-if="hands.length === 0" class="flex flex-col items-center justify-center py-12 text-slate-600">
            <SearchX :size="28" class="mb-3 opacity-40" />
            <span class="text-xs font-mono">Aucune main trouvée pour {{ combo }}</span>
          </div>

          <!-- Hands list -->
          <div v-else class="flex flex-col gap-1.5">
            <div class="text-[10px] text-slate-600 font-mono mb-1">
              {{ total }} main{{ total > 1 ? 's' : '' }} trouvée{{ total > 1 ? 's' : '' }}
            </div>
            <div
              v-for="hand in hands"
              :key="hand.hand_id"
              class="flex items-center gap-3 px-3 py-2 rounded-lg bg-slate-800/50 border border-slate-700/40 hover:border-slate-600/60 transition-all group"
            >
              <!-- Date -->
              <span class="text-[10px] text-slate-500 font-mono w-[100px] flex-shrink-0">{{ formatDate(hand.date) }}</span>

              <!-- Game type -->
              <span class="text-[9px] font-bold text-slate-600 uppercase tracking-wide w-[60px] flex-shrink-0">{{ hand.game_type || '—' }}</span>

              <!-- BB value -->
              <span class="text-[10px] text-slate-500 font-mono w-[40px] flex-shrink-0">{{ hand.bb_value ? hand.bb_value.toFixed(0) + 'bb' : '' }}</span>

              <!-- Cards -->
              <div class="flex items-center gap-0.5 font-mono text-sm font-bold flex-shrink-0">
                <template v-if="renderCards(hand.raw_cards) !== '—'">
                  <span
                    v-for="(card, i) in renderCards(hand.raw_cards)"
                    :key="i"
                    :class="cardColor(card[1])"
                  >{{ card }}</span>
                </template>
                <span v-else class="text-slate-600">—</span>
              </div>

              <!-- Profit -->
              <span
                class="text-xs font-black tabular-nums ml-auto"
                :class="hand.profit >= 0 ? 'text-emerald-400' : 'text-red-400'"
              >{{ formatProfit(hand.profit) }}</span>

              <!-- Replay button -->
              <button
                @click="replayHandId = hand.hand_id"
                class="p-1.5 rounded-md bg-slate-700/50 text-slate-500 hover:text-neon-cyan hover:bg-slate-700 transition-all opacity-60 group-hover:opacity-100"
                title="Replayer cette main"
              >
                <Eye :size="14" />
              </button>
            </div>
          </div>
        </div>
      </div>

      <!-- Replayer (z-50, au-dessus de la modale z-40) -->
      <HandReplayerModal
        v-if="replayHandId"
        :hand-id="replayHandId"
        :show="!!replayHandId"
        @close="replayHandId = null"
      />
    </div>
  </Teleport>
</template>
