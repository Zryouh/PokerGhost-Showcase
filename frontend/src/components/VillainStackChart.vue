<template>
  <div class="bg-slate-800/30 rounded-xl p-5 border border-slate-700 relative">
    <div class="flex justify-between items-center mb-3">
      <div class="text-sm text-slate-300 font-bold flex items-center gap-2">
        <BarChart2 :size="18" class="text-unibet-green"/> EVOLUTION DU STACK
      </div>
      <div class="text-xs text-slate-500 bg-slate-800 px-2 py-1 rounded">
        {{ villainGraph.length && villainGraph[0].data ? villainGraph[0].data.length : 0 }} mains
      </div>
    </div>
    <p class="text-[10px] text-slate-500 mb-2 -mt-1">Stack du villain au cours des confrontations contre vous</p>
    <div class="h-[250px] relative">
      <apexchart v-if="villainGraph.length && villainGraph[0].data.length > 0" width="100%" height="100%" type="area" :options="chartOptions" :series="villainGraph" />
      <div v-else class="absolute inset-0 flex items-center justify-center text-slate-600 text-sm italic">
        Pas assez de donnees (min. 2 mains)
      </div>
    </div>
  </div>
</template>

<script setup>
import { inject } from 'vue'
import { BarChart2 } from 'lucide-vue-next'
import VueApexCharts from 'vue3-apexcharts'

const villainGraph = inject('villainGraph')

const chartOptions = {
  chart: {
    type: 'area',
    toolbar: { show: false },
    sparkline: { enabled: false },
    zoom: { enabled: false },
    fontFamily: 'ui-monospace, monospace'
  },
  dataLabels: { enabled: false },
  stroke: { curve: 'smooth', width: 2 },
  colors: ['#3b82f6'],
  fill: {
    type: 'gradient',
    gradient: { shadeIntensity: 1, opacityFrom: 0.5, opacityTo: 0.05, stops: [0, 100] }
  },
  markers: { size: 0, hover: { size: 6 } },
  xaxis: {
    labels: {
      show: true,
      style: { colors: '#64748b', fontSize: '11px', fontWeight: 600 },
      formatter: (val, index) => index % 20 === 0 ? '#' + (index + 1) : ''
    },
    axisBorder: { show: true, color: '#475569' },
    axisTicks: { show: false },
    title: {
      text: '100 DERNIERES MAINS',
      style: { color: '#94a3b8', fontSize: '11px', fontWeight: 700 }
    }
  },
  yaxis: {
    labels: {
      style: { colors: '#64748b', fontSize: '11px', fontWeight: 600 },
      formatter: (val) => val >= 1000 ? (val / 1000).toFixed(1) + 'K' : val.toFixed(0)
    },
    title: {
      text: 'STACK (CHIPS)',
      style: { color: '#64748b', fontSize: '10px', fontWeight: 700 }
    }
  },
  grid: {
    borderColor: '#334155',
    strokeDashArray: 3,
    xaxis: { lines: { show: false } },
    yaxis: { lines: { show: true } }
  },
  tooltip: {
    theme: 'dark',
    x: {
      formatter: (val, { dataPointIndex }) => 'Main #' + (dataPointIndex + 1)
    },
    y: {
      formatter: (val) => val.toLocaleString('fr-FR') + ' chips',
      title: { formatter: () => 'Stack :' }
    }
  }
}
</script>
