<script setup>
import { ref, computed, inject } from 'vue'
import { TrendingUp } from 'lucide-vue-next'

const selectedVillain = inject('selectedVillain')

const selectedStat = ref('vpip')

// ─── STATS DISPONIBLES ────────────────────────────────────────────────────────
// Uniquement les stats présentes dans pos_btn / pos_sb / pos_bb (clés API réelles)
const STATS = [
  { key: 'vpip',     label: 'VPIP',  suffix: '%', color: '#00ff88' },
  { key: 'pfr',      label: 'PFR',   suffix: '%', color: '#ff0080' },
  { key: 'limp',     label: 'LIMP',  suffix: '%', color: '#34d399' },
  { key: 'af',       label: 'AF',    suffix: '',  color: '#b800ff' },
  { key: 'cbet',     label: 'CB',    suffix: '%', color: '#00d4ff' },
  { key: 'fold_cb',  label: 'F.CB',  suffix: '%', color: '#38bdf8' },
]

const activeStat = computed(() => STATS.find(s => s.key === selectedStat.value) ?? STATS[0])

// ─── DONNÉES ──────────────────────────────────────────────────────────────────
const isVisible = computed(() => !!selectedVillain?.value?.pos_btn)

const series = computed(() => {
  const v = selectedVillain?.value
  if (!v?.pos_btn) return []
  const key = selectedStat.value
  return [{
    name: activeStat.value.label,
    data: [
      v.pos_btn?.[key]?.pct ?? null,
      v.pos_sb?.[key]?.pct  ?? null,
      v.pos_bb?.[key]?.pct  ?? null,
    ],
  }]
})

// ─── OPTIONS ──────────────────────────────────────────────────────────────────
const chartOptions = computed(() => ({
  chart: {
    type: 'line',
    toolbar: { show: false },
    animations: { enabled: true, speed: 350 },
    fontFamily: 'ui-monospace, monospace',
    zoom: { enabled: false },
    background: 'transparent',
    sparkline: { enabled: false },
  },
  stroke: { curve: 'smooth', width: 3 },
  markers: {
    size: 7,
    colors: [activeStat.value.color],
    strokeWidth: 0,
    hover: { size: 9 },
  },
  xaxis: {
    categories: ['BTN', 'SB', 'BB'],
    labels: { style: { colors: '#94a3b8', fontSize: '11px', fontWeight: 700 } },
    axisBorder: { show: false },
    axisTicks: { show: false },
  },
  yaxis: {
    min: 0,
    labels: {
      style: { colors: '#475569', fontSize: '10px' },
      formatter: (v) => v != null ? v + activeStat.value.suffix : '',
    },
  },
  grid: { borderColor: '#1e293b', strokeDashArray: 4 },
  colors: [activeStat.value.color],
  fill: { opacity: 1 },
  theme: { mode: 'dark' },
  dataLabels: {
    enabled: true,
    formatter: (v) => v != null ? v + activeStat.value.suffix : '—',
    style: { fontSize: '11px', fontWeight: 700, colors: ['#fff'] },
    background: { enabled: false },
    offsetY: -8,
  },
  tooltip: {
    theme: 'dark',
    y: { formatter: (v) => v != null ? v + activeStat.value.suffix : 'N/A' },
  },
  legend: { show: false },
}))
</script>

<template>
  <div class="bg-slate-800/50 p-3 rounded-xl border border-slate-700">

    <!-- Header -->
    <div class="flex items-center justify-between mb-3">
      <div class="flex items-center gap-1.5">
        <TrendingUp :size="12" class="text-slate-500 flex-shrink-0" />
        <span class="text-[9px] font-black uppercase tracking-widest text-slate-400">Distribution par Position</span>
      </div>
      <span v-if="selectedVillain" class="text-[9px] font-mono text-slate-600 truncate max-w-[130px]">
        {{ selectedVillain.name }}
      </span>
    </div>

    <!-- Fallback : aucun villain -->
    <div v-if="!selectedVillain" class="h-[170px] flex items-center justify-center text-slate-600 text-xs italic font-mono text-center px-4">
      Sélectionnez un adversaire dans l'onglet STATS
    </div>

    <!-- Fallback : pas de données pos -->
    <div v-else-if="!isVisible" class="h-[170px] flex items-center justify-center text-slate-600 text-xs italic font-mono text-center px-4">
      Données par position non disponibles (sample insuffisant)
    </div>

    <template v-else>

      <!-- Sélecteur de stat (pills) -->
      <div class="flex flex-wrap gap-1 mb-3">
        <button
          v-for="stat in STATS" :key="stat.key"
          @click="selectedStat = stat.key"
          class="px-2 py-0.5 rounded text-[9px] font-black uppercase tracking-wide transition-all border"
          :style="selectedStat === stat.key
            ? { backgroundColor: stat.color + '22', color: stat.color, borderColor: stat.color + '55' }
            : { borderColor: 'transparent' }"
          :class="selectedStat !== stat.key ? 'bg-slate-700 text-slate-400 hover:bg-slate-600' : ''"
        >{{ stat.label }}</button>
      </div>

      <!-- Graphique -->
      <apexchart
        :key="selectedStat"
        type="line"
        height="155"
        :options="chartOptions"
        :series="series"
      />

    </template>
  </div>
</template>
