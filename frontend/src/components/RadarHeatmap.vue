<script setup>
import { ref, computed } from 'vue'
import { Flame, Loader2 } from 'lucide-vue-next'

const props = defineProps({
  data: { type: Object, default: null },
  loading: { type: Boolean, default: false },
  period: { type: Number, default: 30 },
})

const emit = defineEmits(['update:period'])

const periods = [
  { value: 7, label: '7J' },
  { value: 14, label: '14J' },
  { value: 30, label: '30J' },
  { value: 90, label: '90J' },
]

const DAY_LABELS = ['DIM', 'LUN', 'MAR', 'MER', 'JEU', 'VEN', 'SAM']
const HOUR_LABELS = Array.from({ length: 24 }, (_, i) => i)

// Build 7×24 grid from API data
const grid = computed(() => {
  const g = Array.from({ length: 7 }, () => Array(24).fill(0))
  if (!props.data?.heatmap) return g
  for (const slot of props.data.heatmap) {
    g[slot.dow][slot.hour] = slot.count
  }
  return g
})

const maxCount = computed(() => {
  let max = 1
  for (const row of grid.value) {
    for (const c of row) {
      if (c > max) max = c
    }
  }
  return max
})

const peakSlot = computed(() => props.data?.peak_slot || null)

function isPeak(dow, hour) {
  return peakSlot.value && peakSlot.value.dow === dow && peakSlot.value.hour === hour
}

function cellStyle(count, peak) {
  if (count === 0) {
    return { background: 'rgba(2, 6, 23, 0.7)', borderColor: 'rgba(51, 65, 85, 0.2)' }
  }
  const raw = count / maxCount.value
  const intensity = 0.15 + Math.sqrt(raw) * 0.85

  if (peak) {
    return {
      background: 'rgba(0, 255, 136, 0.85)',
      boxShadow: '0 0 8px rgba(0, 255, 136, 0.5)',
      borderColor: 'rgba(0, 255, 136, 0.4)',
    }
  }

  return {
    background: `rgba(0, 212, 255, ${(intensity * 0.85).toFixed(2)})`,
    borderColor: `rgba(0, 212, 255, ${(intensity * 0.3).toFixed(2)})`,
    boxShadow: intensity > 0.7
      ? `0 0 6px rgba(0, 212, 255, ${(intensity * 0.4).toFixed(2)})`
      : 'none',
  }
}

// ─── Tooltip ───
const hoveredCell = ref(null)

function onEnter(dow, hour) {
  const count = grid.value[dow][hour]
  const dayName = ['Dimanche', 'Lundi', 'Mardi', 'Mercredi', 'Jeudi', 'Vendredi', 'Samedi'][dow]
  const peak = isPeak(dow, hour)
  hoveredCell.value = { dayName, hour, count, peak }
}

function onLeave() {
  hoveredCell.value = null
}
</script>

<template>
  <div class="bg-slate-800/50 border border-slate-700 rounded-xl p-4 shadow-lg backdrop-blur-sm">

    <!-- Header -->
    <div class="flex items-center justify-between mb-3">
      <div class="flex items-center gap-2">
        <Flame :size="15" class="text-neon-cyan" />
        <span class="text-[11px] font-black text-slate-200 uppercase tracking-widest">Heatmap d'activité</span>
        <span v-if="data" class="text-[10px] text-slate-600 font-mono">{{ data.total_observations || 0 }} observations</span>
      </div>
      <div class="flex gap-1">
        <button
          v-for="p in periods"
          :key="p.value"
          @click="emit('update:period', p.value)"
          :class="[
            'px-2.5 py-1 text-[10px] font-bold rounded transition-all',
            period === p.value
              ? 'bg-neon-green text-black'
              : 'bg-slate-700 text-slate-400 hover:bg-slate-600 hover:text-white'
          ]"
        >{{ p.label }}</button>
      </div>
    </div>

    <!-- Loading -->
    <div v-if="loading" class="flex items-center justify-center py-12 text-slate-500">
      <Loader2 :size="24" class="animate-spin mr-2 opacity-60" />
      <span class="text-xs font-mono">Chargement...</span>
    </div>

    <!-- Heatmap grid -->
    <div v-else-if="data" class="flex flex-col gap-2">

      <!-- Tooltip bar -->
      <div class="h-6 flex items-center">
        <transition name="fade">
          <div v-if="hoveredCell"
            class="flex items-center gap-2.5 text-[11px] font-mono bg-slate-800 border border-slate-700 rounded px-2.5 py-1">
            <span class="text-white font-black">{{ hoveredCell.dayName }} {{ hoveredCell.hour }}h</span>
            <span class="text-neon-cyan font-bold">{{ hoveredCell.count }} observations</span>
            <span v-if="hoveredCell.peak" class="text-neon-green font-bold">(pic d'activité)</span>
          </div>
        </transition>
      </div>

      <!-- Grid -->
      <div class="w-full overflow-hidden">
        <div style="display: grid; grid-template-columns: 30px repeat(24, 1fr); gap: 2px;">
          <!-- Header row -->
          <div></div>
          <div
            v-for="h in HOUR_LABELS"
            :key="'h-' + h"
            class="text-center text-[9px] text-slate-600 font-mono pb-0.5"
          >{{ h % 3 === 0 ? h + 'h' : '' }}</div>

          <!-- Data rows -->
          <template v-for="(dayLabel, dow) in DAY_LABELS" :key="'row-' + dow">
            <!-- Day label -->
            <div class="flex items-center justify-end pr-1 text-[9px] text-slate-600 font-black">
              {{ dayLabel }}
            </div>

            <!-- 24 hour cells -->
            <div
              v-for="hour in 24"
              :key="'cell-' + dow + '-' + (hour - 1)"
              :style="cellStyle(grid[dow][hour - 1], isPeak(dow, hour - 1))"
              class="aspect-square rounded-[2px] flex items-center justify-center border border-transparent transition-all duration-75 hover:brightness-125 hover:z-10 hover:scale-105 hover:shadow-lg select-none cursor-default"
              @mouseenter="onEnter(dow, hour - 1)"
              @mouseleave="onLeave"
            >
              <span
                v-if="grid[dow][hour - 1] > 0"
                class="text-[8px] text-white/80 font-mono tabular-nums"
              >{{ grid[dow][hour - 1] }}</span>
            </div>
          </template>
        </div>
      </div>

      <!-- Legend -->
      <div class="flex items-center gap-2 mt-1 border-t border-slate-800 pt-2">
        <span class="text-[10px] text-slate-700 font-mono">aucune activité</span>
        <div class="w-20 h-2 rounded" style="background: linear-gradient(to right, rgba(0,212,255,0.1), rgba(0,212,255,0.85))"></div>
        <span class="text-[10px] text-slate-500 font-mono">forte activité</span>
        <div class="flex items-center gap-1 ml-2">
          <span class="w-2.5 h-2.5 rounded-[2px] inline-block" style="background: rgba(0,255,136,0.85)"></span>
          <span class="text-[10px] text-slate-500 font-mono">= pic</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.fade-enter-active, .fade-leave-active { transition: opacity 0.1s; }
.fade-enter-from, .fade-leave-to { opacity: 0; }
</style>
