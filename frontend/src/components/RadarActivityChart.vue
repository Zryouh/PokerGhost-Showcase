<script setup>
import { computed } from 'vue'
import { TrendingUp, Loader2 } from 'lucide-vue-next'

const props = defineProps({
  data: { type: Object, default: null },
  loading: { type: Boolean, default: false },
  period: { type: Number, default: 24 },
})

const emit = defineEmits(['update:period'])

const periods = [
  { value: 12, label: '12h' },
  { value: 24, label: '24h' },
  { value: 48, label: '48h' },
  { value: 72, label: '72h' },
]

const series = computed(() => {
  if (!props.data?.data?.length) return []
  return [{
    name: 'Points',
    data: props.data.data.map(d => ({ x: new Date(d.time).getTime(), y: d.amount }))
  }]
})

const chartOptions = {
  chart: {
    type: 'area',
    toolbar: { show: false },
    zoom: { enabled: false },
    fontFamily: 'ui-monospace, monospace',
    animations: { enabled: true, speed: 500 },
  },
  dataLabels: { enabled: false },
  colors: ['#00d4ff'],
  stroke: { curve: 'smooth', width: 2 },
  fill: {
    type: 'gradient',
    gradient: { shadeIntensity: 1, opacityFrom: 0.5, opacityTo: 0.05, stops: [0, 100] },
  },
  markers: { size: 0, hover: { size: 5 } },
  xaxis: {
    type: 'datetime',
    labels: {
      style: { colors: '#64748b', fontSize: '11px' },
      datetimeFormatter: { hour: 'HH:mm', day: 'dd MMM', month: 'MMM' },
    },
    axisBorder: { show: true, color: '#475569' },
    axisTicks: { show: false },
  },
  yaxis: {
    labels: {
      style: { colors: '#64748b', fontSize: '11px', fontWeight: 600 },
      formatter: (val) => val >= 1000 ? (val / 1000).toFixed(1) + 'K' : val.toFixed(0),
    },
    title: {
      text: 'POINTS',
      style: { color: '#64748b', fontSize: '10px', fontWeight: 700 },
    },
  },
  grid: {
    borderColor: '#334155',
    strokeDashArray: 3,
    xaxis: { lines: { show: false } },
    yaxis: { lines: { show: true } },
  },
  tooltip: {
    theme: 'dark',
    x: { format: 'dd MMM HH:mm' },
    y: {
      formatter: (val) => val.toLocaleString('fr-FR') + ' pts',
    },
  },
}
</script>

<template>
  <div class="bg-slate-800/50 border border-slate-700 rounded-xl p-4 shadow-lg backdrop-blur-sm">

    <!-- Header -->
    <div class="flex items-center justify-between mb-3">
      <div class="flex items-center gap-2">
        <TrendingUp :size="15" class="text-neon-cyan" />
        <span class="text-[11px] font-black text-slate-200 uppercase tracking-widest">Progression</span>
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

    <!-- Chart -->
    <div v-else class="h-[200px] relative">
      <apexchart
        v-if="series.length > 0 && series[0].data.length > 0"
        width="100%"
        height="100%"
        type="area"
        :options="chartOptions"
        :series="series"
      />
      <div v-else class="absolute inset-0 flex items-center justify-center text-slate-600 text-sm italic font-mono">
        Pas de données sur cette période
      </div>
    </div>
  </div>
</template>
