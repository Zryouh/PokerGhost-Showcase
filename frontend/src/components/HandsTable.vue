<script setup>
import { ref, onMounted, computed } from 'vue'
import api from '../api'
import { Clock, Eye, Trophy, Skull, Minus, ChevronLeft, ChevronRight, Loader2 } from 'lucide-vue-next'
import ActionTimeline from './ActionTimeline.vue'
import HandReplayerModal from './HandReplayerModal.vue'

const hands = ref([])
const totalHands = ref(0)
const loading = ref(true)
const currentPage = ref(1)
const itemsPerPage = 50
const replayHandId = ref(null)

// --- LOGIQUE PAGINATION AVANCÉE (Google Style) ---
const paginationRange = computed(() => {
  const totalPages = Math.ceil(totalHands.value / itemsPerPage)
  const current = currentPage.value
  const delta = 2 // Nombre de pages autour de la courante
  const range = []
  const rangeWithDots = []
  let l

  for (let i = 1; i <= totalPages; i++) {
    if (i == 1 || i == totalPages || (i >= current - delta && i <= current + delta)) {
      range.push(i)
    }
  }

  for (let i of range) {
    if (l) {
      if (i - l === 2) rangeWithDots.push(l + 1)
      else if (i - l !== 1) rangeWithDots.push('...')
    }
    rangeWithDots.push(i)
    l = i
  }
  return rangeWithDots
})

const goToPage = (page) => {
  if (page === '...') return
  currentPage.value = page
  fetchHistory()
}

// --- DATA FETCHING ---
const fetchHistory = async (isBackgroundRefresh = false) => {
  if (!isBackgroundRefresh) loading.value = true
  try {
    const skip = (currentPage.value - 1) * itemsPerPage
    const response = await api.get(`/api/v1/history/hands?skip=${skip}&limit=${itemsPerPage}`)
    hands.value = response.data.hands
    totalHands.value = response.data.total
  } catch (err) {
    console.error(err)
  } finally {
    loading.value = false
  }
}

// Helpers
const formatMoney = (val) => (val ? parseFloat(val).toFixed(2) : '0.00')
const formatDate = (dateStr) => {
  if (!dateStr || dateStr === '0') return 'N/A'
  try { return new Date(dateStr).toLocaleString('fr-FR') } catch { return dateStr }
}

onMounted(() => { fetchHistory() })
</script>

<template>
  <div class="bg-slate-800/50 border border-slate-700 rounded-2xl p-6 shadow-xl backdrop-blur-sm mt-8">
    <div class="flex justify-between items-center mb-6">
      <div class="flex items-center gap-3">
        <h2 class="text-white font-bold text-lg flex items-center gap-2"><Clock class="text-unibet-green" :size="20" /> SESSION FEED</h2>
        <span class="text-xs bg-slate-700 text-slate-300 px-2 py-0.5 rounded-full font-mono">{{ totalHands }} Mains</span>
      </div>
    </div>

    <!-- TABLEAU -->
    <div class="overflow-x-auto min-h-[300px]">
      <div v-if="loading && !hands.length" class="flex justify-center items-center h-40 text-slate-500"><Loader2 class="animate-spin mr-2" /> Chargement...</div>
      
      <table v-else class="w-full text-left border-collapse">
        <thead>
          <tr class="text-[10px] text-slate-500 border-b border-slate-700 uppercase tracking-wider font-bold">
            <th class="py-3 px-2">Date</th>
            <th class="py-3 px-2">Game</th>
            <th class="py-3 px-2">Feed</th>
            <th class="py-3 px-2">Result</th>
            <th class="py-3 px-2 text-right">Net</th>
            <th class="py-3 px-2 text-center">Action</th>
          </tr>
        </thead>
        <tbody class="text-sm">
          <tr v-for="hand in hands" :key="hand.id" class="border-b border-slate-700/30 hover:bg-slate-700/50 transition-colors">
            <td class="py-3 px-2 font-mono text-slate-400 text-xs">{{ formatDate(hand.date) }}</td>
            <td class="py-3 px-2"><span class="px-1.5 py-0.5 rounded text-[10px] font-bold border border-slate-600 bg-slate-800 text-slate-300">{{ formatMoney(hand.buy_in) }}€</span></td>
            <td class="py-3 px-2 max-w-[160px]"><ActionTimeline :actions="hand.actions ?? []" /></td>
            <td class="py-3 px-2">
              <div class="flex items-center gap-1 font-bold text-xs"
                :class="hand.status === 'WIN' ? 'text-green-400' : hand.status === 'NEUTRAL' ? 'text-slate-500' : 'text-red-400'">
                <Trophy v-if="hand.status === 'WIN'" :size="14" />
                <Minus v-else-if="hand.status === 'NEUTRAL'" :size="14" />
                <Skull v-else :size="14" />
                {{ hand.status === 'NEUTRAL' ? 'FOLD' : hand.status }}
              </div>
            </td>
            <td class="py-3 px-2 text-right font-mono font-bold">
              <span :class="hand.profit > 0 ? 'text-green-400' : 'text-red-400'">{{ hand.profit > 0 ? '+' : '' }}{{ formatMoney(hand.profit) }}€</span>
            </td>
            <td class="py-3 px-2 text-center"><button @click="replayHandId = hand.id" class="text-slate-600 hover:text-cyan-400 p-1 hover:bg-slate-700 rounded transition-colors"><Eye :size="16" /></button></td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- LÉGENDE COLONNES -->
    <div class="mt-4 pt-3 border-t border-slate-700/50 flex flex-wrap gap-x-6 gap-y-1 text-[10px] text-slate-500 font-mono">
      <span><span class="text-slate-400 font-bold">GAME</span> — buy-in en €</span>
      <span><span class="text-slate-400 font-bold">FEED</span> — timeline des actions (PRE → FLOP → TURN → RIVER)</span>
      <span><span class="text-slate-400 font-bold">RESULT</span> — WIN / LOSE / FOLD (BTN fold sans mise)</span>
      <span><span class="text-slate-400 font-bold">NET</span> — jetons gagnés/perdus (HEXAPRO) · profit € (Cash)</span>
    </div>

    <!-- PAGINATION GOOGLE STYLE -->
    <div class="flex justify-center items-center mt-6 gap-2">
      <button @click="goToPage(currentPage - 1)" :disabled="currentPage === 1" 
              class="p-2 rounded bg-slate-800 border border-slate-600 text-slate-400 hover:text-white disabled:opacity-30">
        <ChevronLeft :size="16" />
      </button>

      <button v-for="page in paginationRange" :key="page"
              @click="goToPage(page)"
              class="px-3 py-1 rounded text-sm font-bold transition-all"
              :class="page === currentPage 
                ? 'bg-unibet-green text-black shadow-[0_0_10px_rgba(16,185,129,0.4)] scale-110' 
                : (page === '...' ? 'text-slate-600 cursor-default' : 'bg-slate-800 border border-slate-600 text-slate-400 hover:bg-slate-700 hover:text-white')">
        {{ page }}
      </button>

      <button @click="goToPage(currentPage + 1)" :disabled="(currentPage * itemsPerPage) >= totalHands"
              class="p-2 rounded bg-slate-800 border border-slate-600 text-slate-400 hover:text-white disabled:opacity-30">
        <ChevronRight :size="16" />
      </button>
    </div>

    <!-- Ghost Replayer Modal -->
    <HandReplayerModal
      v-if="replayHandId"
      :hand-id="replayHandId"
      :show="!!replayHandId"
      @close="replayHandId = null"
    />
  </div>
</template>