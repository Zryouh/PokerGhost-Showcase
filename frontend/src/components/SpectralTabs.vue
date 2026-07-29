<script setup>
import { inject } from 'vue'
import { BarChart2, TrendingUp, Clock, MonitorPlay } from 'lucide-vue-next'

const activeTab = inject('activeTab')

const tabs = [
  { id: 'stats', label: 'STATS', icon: BarChart2 },
  { id: 'graphs', label: 'GRAPHS', icon: TrendingUp },
  { id: 'sessions', label: 'SESSIONS', icon: Clock },
  { id: 'hud', label: 'HUD LIVE', icon: MonitorPlay }
]
</script>

<template>
  <div class="flex border-b border-spectral-border mb-6 mt-6">
    <button
      v-for="tab in tabs"
      :key="tab.id"
      @click="activeTab = tab.id"
      :class="[
        'flex items-center gap-2 px-6 py-3 text-sm font-bold uppercase tracking-wider transition-all duration-200 border-b-2 -mb-px',
        activeTab === tab.id
          ? 'text-neon-cyan border-neon-cyan shadow-[0_2px_10px_rgba(0,212,255,0.3)]'
          : 'text-slate-500 border-transparent hover:text-slate-300 hover:border-slate-600'
      ]"
    >
      <component :is="tab.icon" :size="16" />
      {{ tab.label }}
    </button>
  </div>
</template>
