<script setup>
import { ref, onMounted, onUnmounted, watch } from 'vue'
import { X, Loader2 } from 'lucide-vue-next'
import api from '../api'
import { useHandTimeline } from './useHandTimeline'
import ReplayerTable from './ReplayerTable.vue'
import ReplayerControls from './ReplayerControls.vue'
import ReplayerActionPanel from './ReplayerActionPanel.vue'

const props = defineProps({
  handId: { type: String, required: true },
  show: { type: Boolean, default: false }
})

const emit = defineEmits(['close'])

const loading = ref(true)
const error = ref(null)
const handData = ref(null)

// Timeline state (initialized after fetch)
const timeline = ref(null)

async function fetchHand() {
  loading.value = true
  error.value = null
  try {
    const res = await api.get(`/api/v1/history/hand/${props.handId}`)
    handData.value = res.data
    timeline.value = useHandTimeline({
      players: res.data.players,
      actions: res.data.actions,
      board: res.data.board,
      hero_cards: res.data.hero_cards,
      showdown_hands: res.data.showdown_hands,
      bb_value: res.data.bb_value,
      button_seat: res.data.button_seat,
      villain_stats: res.data.villain_stats
    })
  } catch (err) {
    console.error('[Replayer] Fetch error:', err)
    error.value = err.response?.data?.detail || 'Failed to load hand'
  } finally {
    loading.value = false
  }
}

function handleKeydown(e) {
  if (!timeline.value) return
  if (e.key === 'Escape') {
    emit('close')
  } else if (e.key === 'ArrowRight') {
    timeline.value.next()
  } else if (e.key === 'ArrowLeft') {
    timeline.value.prev()
  } else if (e.key === ' ') {
    e.preventDefault()
    timeline.value.isPlaying ? timeline.value.pause() : timeline.value.play()
  } else if (e.key === '1') {
    timeline.value.jumpToStreet('PREFLOP')
  } else if (e.key === '2') {
    timeline.value.jumpToStreet('FLOP')
  } else if (e.key === '3') {
    timeline.value.jumpToStreet('TURN')
  } else if (e.key === '4') {
    timeline.value.jumpToStreet('RIVER')
  } else if (e.key === '5') {
    timeline.value.jumpToStreet('SHOWDOWN')
  }
}

onMounted(() => {
  fetchHand()
  window.addEventListener('keydown', handleKeydown)
})

onUnmounted(() => {
  window.removeEventListener('keydown', handleKeydown)
  if (timeline.value) timeline.value.pause()
})
</script>

<template>
  <Teleport to="body">
    <!-- Dark backdrop -->
    <div v-if="show"
         class="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-sm p-4"
         @click.self="emit('close')">

      <!-- Modal card — wider to accommodate sidebar -->
      <div class="w-full max-w-5xl h-[85vh] flex flex-col rounded-2xl border border-slate-800 bg-slate-950 shadow-2xl overflow-hidden">

        <!-- Header -->
        <div class="flex items-center justify-between px-5 py-2.5 border-b border-slate-800/60 bg-slate-950 shrink-0">
          <div class="flex items-center gap-3">
            <span class="text-[10px] text-cyan-500/80 font-mono tracking-[3px] font-bold">GHOST REPLAYER</span>
            <span v-if="handData" class="text-slate-600 text-[10px] font-mono">
              #{{ handData.id }} &middot; {{ handData.game_type }}
            </span>
          </div>
          <button @click="emit('close')"
                  class="w-7 h-7 flex items-center justify-center rounded-md hover:bg-slate-800 text-slate-500 hover:text-slate-300 transition-colors">
            <X :size="16" />
          </button>
        </div>

        <!-- Content area — flex row: table (75%) + sidebar (25%) -->
        <div class="flex-1 min-h-0 w-full overflow-hidden flex">
          <!-- Main table area -->
          <div class="flex-1 min-w-0 overflow-hidden">
            <!-- Loading -->
            <div v-if="loading" class="h-full flex flex-col items-center justify-center gap-3 text-slate-500">
              <Loader2 class="animate-spin" :size="24" />
              <span class="text-xs font-mono tracking-wide">LOADING HAND...</span>
            </div>

            <!-- Error -->
            <div v-else-if="error" class="h-full flex flex-col items-center justify-center text-center">
              <p class="text-red-400 text-sm font-bold">Error loading hand</p>
              <p class="text-slate-600 mt-1 text-xs">{{ error }}</p>
            </div>

            <!-- Table — render as soon as timeline exists; pass safe fallback state -->
            <ReplayerTable
              v-else-if="timeline"
              :state="timeline.currentState || { players: [], board: [], pot: 0, street: 'PREFLOP', action: null }"
              :button-seat="handData?.button_seat ?? 1"
              :bb-value="handData?.bb_value || 0"
            />
          </div>

          <!-- Action sidebar -->
          <ReplayerActionPanel
            v-if="timeline"
            class="w-56 shrink-0"
            :states="timeline.states"
            :current-index="timeline.currentIndex"
            @goto="timeline.goTo($event)"
          />
        </div>

        <!-- Controls -->
        <ReplayerControls
          v-if="timeline"
          class="shrink-0"
          :total-steps="timeline.totalSteps"
          :current-step="timeline.currentIndex"
          :is-playing="timeline.isPlaying"
          :speed="timeline.speed"
          :current-street="timeline.currentState?.street || 'PREFLOP'"
          :street-start-index="timeline.streetStartMap"
          @prev="timeline.prev()"
          @next="timeline.next()"
          @play="timeline.play()"
          @pause="timeline.pause()"
          @goto="timeline.goTo($event)"
          @speed-change="timeline.setSpeed($event)"
          @jump-to-street="timeline.jumpToStreet($event)"
        />
      </div>
    </div>
  </Teleport>
</template>
