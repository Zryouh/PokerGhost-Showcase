<template>
  <div class="bg-slate-800 p-6 rounded-xl shadow-lg border border-slate-700">
    <div class="flex justify-between items-center mb-4">
      <div class="flex items-center gap-4">
        <div>
          <h2 class="text-white font-bold text-lg flex items-center gap-2">
            💰 CASH FLOW
          </h2>
          <p class="text-slate-400 text-xs">Évolution du profit cumulé (jetons Hexapro)</p>
        </div>
        <!-- Sélecteur de période -->
        <div class="flex gap-1">
          <button
            v-for="p in periods" :key="p.value"
            @click="activePeriod = p.value"
            :class="[
              'px-2.5 py-1 text-[10px] font-bold rounded transition-all',
              activePeriod === p.value
                ? 'bg-neon-green text-black'
                : 'bg-slate-700 text-slate-400 hover:bg-slate-600 hover:text-white'
            ]"
          >{{ p.label }}</button>
        </div>
      </div>

      <div class="flex gap-6 text-right">
        <div>
          <div class="text-xs text-slate-400">TOTAL (30J)</div>
          <div :class="netWon >= 0 ? 'text-emerald-400' : 'text-rose-400'" class="text-xl font-bold font-mono">
            {{ formatTokens(netWon) }}
          </div>
        </div>
        <div v-if="hasSdData">
          <div class="text-xs text-blue-400">SD (30J)</div>
          <div :class="netSd >= 0 ? 'text-blue-300' : 'text-blue-500'" class="text-xl font-bold font-mono">
            {{ formatTokens(netSd) }}
          </div>
        </div>
        <div v-if="hasSdData">
          <div class="text-xs text-rose-400">NSD (30J)</div>
          <div :class="netNsd >= 0 ? 'text-rose-300' : 'text-rose-500'" class="text-xl font-bold font-mono">
            {{ formatTokens(netNsd) }}
          </div>
        </div>
      </div>
    </div>

    <div v-if="loading" class="h-[300px] flex items-center justify-center text-slate-500">
      Chargement du graphique...
    </div>

    <div v-else class="h-[300px]">
      <apexchart
        v-if="series[0].data.length > 0"
        type="area"
        height="100%"
        :options="chartOptions"
        :series="series"
      ></apexchart>
      <div v-else class="h-full flex items-center justify-center text-slate-500 italic">
        Aucune donnée sur cette période
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, watch } from 'vue';
import api from '../api';

const loading = ref(true);
const netWon = ref(0);
const netSd = ref(0);
const netNsd = ref(0);
const hasSdData = ref(false);
const activePeriod = ref('all');
const periods = [
  { value: '30d',  label: '30J' },
  { value: '90d',  label: '90J' },
  { value: 'all',  label: 'Tout' },
];
const series = ref([
  { name: "Total",         data: [] },
  { name: "Showdown (SD)", data: [] },
  { name: "Non-SD (NSD)",  data: [] }
]);

const chartOptions = ref({
  chart: {
    type: 'area',
    toolbar: { show: false },
    animations: { enabled: true, speed: 500 },
    fontFamily: 'ui-monospace, monospace',
    zoom: { enabled: false }
  },
  dataLabels: { enabled: false },
  stroke: { curve: 'smooth', width: [3, 2, 2] },
  xaxis: {
    type: 'datetime',
    tooltip: { enabled: true },
    axisBorder: { show: true, color: '#475569' },
    axisTicks: { show: true, color: '#475569' },
    labels: {
      style: { colors: '#94a3b8', fontSize: '12px', fontWeight: 600 },
      datetimeFormatter: {
        year: 'yyyy',
        month: 'dd MMM',
        day: 'dd MMM',
        hour: 'HH:mm'
      }
    },
    title: {
      text: 'DATE / TEMPS',
      style: { color: '#64748b', fontSize: '11px', fontWeight: 700 }
    }
  },
  yaxis: {
    labels: {
      style: { colors: '#94a3b8', fontSize: '12px', fontWeight: 600 },
      formatter: (val) => val >= 0 ? '+' + val.toFixed(0) : val.toFixed(0)
    },
    title: {
      text: 'PROFIT CUMULÉ (JETONS)',
      style: { color: '#64748b', fontSize: '11px', fontWeight: 700 }
    }
  },
  grid: {
    borderColor: '#334155',
    strokeDashArray: 4,
    xaxis: { lines: { show: true } },
    yaxis: { lines: { show: true } }
  },
  colors: ['#10b981', '#3b82f6', '#ef4444'],
  fill: {
    type: ['gradient', 'solid', 'solid'],
    gradient: {
      shadeIntensity: 1,
      opacityFrom: 0.6,
      opacityTo: 0.1,
      stops: [0, 90, 100]
    },
    opacity: [1, 0, 0]
  },
  theme: { mode: 'dark' },
  tooltip: {
    theme: 'dark',
    x: { format: 'dd MMM yyyy - HH:mm' },
    y: {
      formatter: (val) => {
        const sign = val >= 0 ? '+' : '';
        return sign + val.toFixed(0) + ' jetons';
      }
    }
  },
  legend: {
    show: true,
    position: 'top',
    horizontalAlign: 'left',
    labels: { colors: '#94a3b8' }
  },
  annotations: {
    yaxis: [{
      y: 0,
      borderColor: '#94a3b8',
      borderWidth: 1,
      strokeDashArray: 4,
      label: {
        text: 'BREAK EVEN',
        style: { color: '#fff', background: '#475569', fontSize: '10px', fontWeight: 700 }
      }
    }]
  }
});

const formatTokens = (value) => {
  const sign = value >= 0 ? '+' : '';
  return sign + new Intl.NumberFormat('fr-FR').format(Math.round(value)) + ' 🪙';
};

const fetchGraphData = async () => {
  loading.value = true;
  try {
    const res = await api.get(`/api/v1/stats/graph?period=${activePeriod.value}`);
    const data = res.data;

    netWon.value = data.net_won;
    netSd.value = data.net_sd ?? 0;
    netNsd.value = data.net_nsd ?? 0;

    const sdHasPoints = data.series[1]?.data?.length > 0;
    hasSdData.value = sdHasPoints;

    series.value = data.series ?? [
      { name: "Total",         data: [] },
      { name: "Showdown (SD)", data: [] },
      { name: "Non-SD (NSD)",  data: [] }
    ];

  } catch (e) {
    console.error("Erreur graph:", e);
  } finally {
    loading.value = false;
  }
};

watch(activePeriod, () => fetchGraphData());
onMounted(() => { fetchGraphData(); });
</script>
