<script setup>
import { computed } from 'vue'

const props = defineProps({
  totalSteps: { type: Number, required: true },
  currentStep: { type: Number, required: true },
  isPlaying: { type: Boolean, default: false },
  speed: { type: Number, default: 1 },
  currentStreet: { type: String, default: 'PREFLOP' },
  streetStartIndex: { type: Object, default: () => ({}) }
})

const emit = defineEmits(['prev', 'next', 'play', 'pause', 'goto', 'speed-change', 'jump-to-street'])

const streets = ['PREFLOP', 'FLOP', 'TURN', 'RIVER', 'SHOWDOWN']
const streetLabels = { PREFLOP: 'PRE', FLOP: 'FLOP', TURN: 'TURN', RIVER: 'RVR', SHOWDOWN: 'SD' }
const streetColors = { PREFLOP: '#22c55e', FLOP: '#3b82f6', TURN: '#eab308', RIVER: '#ef4444', SHOWDOWN: '#a855f7' }

const sliderMax = computed(() => Math.max(0, props.totalSteps - 1))
const progress = computed(() => sliderMax.value > 0 ? (props.currentStep / sliderMax.value) * 100 : 0)

// Segmented timeline: one segment per street, width proportional to action count
const segments = computed(() => {
  const total = props.totalSteps
  if (total <= 1) return [{ street: 'PREFLOP', start: 0, count: 1, color: streetColors.PREFLOP }]
  const ssi = props.streetStartIndex
  const activeStreets = streets.filter(s => ssi[s] != null)
  if (!activeStreets.length) return [{ street: 'PREFLOP', start: 0, count: total, color: streetColors.PREFLOP }]
  return activeStreets.map((st, i) => {
    const start = ssi[st]
    const end = i < activeStreets.length - 1 ? ssi[activeStreets[i + 1]] : total
    return { street: st, start, count: end - start, color: streetColors[st] }
  })
})
</script>

<template>
  <div class="px-6 py-3 bg-slate-950/90 border-t border-slate-800/60 backdrop-blur-sm">
    <!-- Segmented timeline -->
    <div class="flex items-center gap-3 mb-3">
      <div class="flex-1 relative h-5 flex items-center">
        <!-- Segment track -->
        <div class="absolute inset-x-0 h-[8px] flex gap-[2px] top-1/2 -translate-y-1/2">
          <div v-for="seg in segments" :key="seg.street"
               :style="{ flex: seg.count, backgroundColor: seg.color }"
               @click="emit('jump-to-street', seg.street)"
               class="rounded-sm cursor-pointer transition-all duration-200"
               :class="[
                 seg.street === currentStreet
                   ? 'opacity-100'
                   : streets.indexOf(currentStreet) > streets.indexOf(seg.street)
                     ? 'opacity-50'
                     : 'opacity-25'
               ]" />
        </div>
        <!-- Hidden range for scrubbing -->
        <input type="range" min="0" :max="sliderMax" :value="currentStep"
               @input="emit('goto', Number($event.target.value))"
               class="absolute inset-0 w-full opacity-0 cursor-pointer z-10" />
        <!-- Thumb -->
        <div class="absolute top-1/2 -translate-y-1/2 w-3 h-3 bg-white rounded-full shadow-[0_0_8px_rgba(255,255,255,0.5)] transition-all duration-150 pointer-events-none z-20"
             :style="{ left: `calc(${progress}% - 6px)` }" />
      </div>
      <span class="text-[10px] text-slate-500 font-mono whitespace-nowrap min-w-[40px] text-right">
        {{ currentStep + 1 }}/{{ totalSteps }}
      </span>
    </div>

    <!-- Controls row -->
    <div class="flex items-center justify-between">
      <!-- Transport -->
      <div class="flex items-center gap-1.5">
        <!-- Prev -->
        <button @click="emit('prev')" :disabled="currentStep <= 0"
                class="w-7 h-7 flex items-center justify-center rounded-md bg-slate-800/60 border border-slate-700/50
                       text-slate-400 hover:text-white hover:border-slate-500 disabled:opacity-20 transition-all">
          <svg width="12" height="12" viewBox="0 0 12 12" fill="currentColor">
            <rect x="1" y="2" width="1.5" height="8" rx="0.5" />
            <path d="M10 2L4.5 6L10 10V2Z" />
          </svg>
        </button>

        <!-- Play / Pause -->
        <button @click="isPlaying ? emit('pause') : emit('play')"
                class="w-9 h-9 flex items-center justify-center rounded-full border transition-all"
                :class="isPlaying
                  ? 'bg-cyan-500/15 border-cyan-500/50 text-cyan-400 hover:bg-cyan-500/25 shadow-[0_0_12px_rgba(34,211,238,0.2)]'
                  : 'bg-slate-800/60 border-slate-600/50 text-slate-300 hover:text-white hover:border-slate-400'">
          <!-- Pause icon -->
          <svg v-if="isPlaying" width="12" height="14" viewBox="0 0 12 14" fill="currentColor">
            <rect x="1" y="1" width="3.5" height="12" rx="1" />
            <rect x="7.5" y="1" width="3.5" height="12" rx="1" />
          </svg>
          <!-- Play icon -->
          <svg v-else width="12" height="14" viewBox="0 0 12 14" fill="currentColor">
            <path d="M1 1.5L11 7L1 12.5V1.5Z" />
          </svg>
        </button>

        <!-- Next -->
        <button @click="emit('next')" :disabled="currentStep >= totalSteps - 1"
                class="w-7 h-7 flex items-center justify-center rounded-md bg-slate-800/60 border border-slate-700/50
                       text-slate-400 hover:text-white hover:border-slate-500 disabled:opacity-20 transition-all">
          <svg width="12" height="12" viewBox="0 0 12 12" fill="currentColor">
            <path d="M2 2L7.5 6L2 10V2Z" />
            <rect x="9.5" y="2" width="1.5" height="8" rx="0.5" />
          </svg>
        </button>
      </div>

      <!-- Street indicators (color-matched to segments) -->
      <div class="flex items-center gap-1">
        <button v-for="(st, si) in streets" :key="st"
                :disabled="streetStartIndex[st] == null"
                @click="streetStartIndex[st] != null && emit('jump-to-street', st)"
                class="px-2 py-0.5 rounded-md text-[9px] font-bold font-mono tracking-wide border transition-all duration-200"
                :class="[
                  st === currentStreet
                    ? ''
                    : streets.indexOf(currentStreet) > si
                      ? 'text-slate-500 hover:text-slate-300 cursor-pointer border-transparent'
                      : 'text-slate-700 border-transparent',
                  streetStartIndex[st] == null ? 'opacity-30 cursor-default' : ''
                ]"
                :style="st === currentStreet ? {
                  backgroundColor: streetColors[st] + '20',
                  color: streetColors[st],
                  borderColor: streetColors[st] + '50',
                  boxShadow: '0 0 6px ' + streetColors[st] + '25'
                } : {}">
          {{ streetLabels[st] }}
        </button>
      </div>

      <!-- Speed pills -->
      <div class="flex items-center gap-0.5">
        <button v-for="s in [1, 2, 3]" :key="s"
                @click="emit('speed-change', s)"
                class="px-1.5 py-0.5 rounded text-[10px] font-bold font-mono transition-all"
                :class="speed === s
                  ? 'bg-cyan-500/15 text-cyan-400 border border-cyan-500/30'
                  : 'text-slate-600 hover:text-slate-400 border border-transparent'">
          {{ s }}x
        </button>
      </div>
    </div>
  </div>
</template>
