<script setup>
import { ref, watch, onMounted } from 'vue'
import api from '../api.js'
import RadarWatchlist from './RadarWatchlist.vue'
import RadarHeatmap from './RadarHeatmap.vue'
import RadarActivityChart from './RadarActivityChart.vue'
import RadarConfigModal from './RadarConfigModal.vue'
import { Loader2 } from 'lucide-vue-next'

// ─── State ───
const targets = ref([])
const selectedTarget = ref(null)
const heatmapData = ref(null)
const activityData = ref(null)
const config = ref({ discord_webhook_url: null, offline_threshold_minutes: 15, polling_enabled: true })

const loadingTargets = ref(true)
const loadingHeatmap = ref(false)
const loadingActivity = ref(false)
const showConfig = ref(false)

const heatmapPeriod = ref(30)
const activityPeriod = ref(24)

// ─── API calls ───
async function fetchTargets() {
  loadingTargets.value = true
  try {
    const res = await api.get('/api/v1/radar/targets')
    targets.value = res.data
  } catch (e) {
    // silent
  } finally {
    loadingTargets.value = false
  }
}

async function fetchConfig() {
  try {
    const res = await api.get('/api/v1/radar/config')
    config.value = res.data
  } catch (e) {
    // silent
  }
}

async function fetchHeatmap(initials, days) {
  loadingHeatmap.value = true
  heatmapData.value = null
  try {
    const res = await api.get(`/api/v1/radar/heatmap?initials=${encodeURIComponent(initials)}&days=${days}`)
    heatmapData.value = res.data
  } catch (e) {
    // silent
  } finally {
    loadingHeatmap.value = false
  }
}

async function fetchActivity(initials, hours) {
  loadingActivity.value = true
  activityData.value = null
  try {
    const res = await api.get(`/api/v1/radar/activity?initials=${encodeURIComponent(initials)}&hours=${hours}`)
    activityData.value = res.data
  } catch (e) {
    // silent
  } finally {
    loadingActivity.value = false
  }
}

// ─── Actions ───
function selectTarget(target) {
  selectedTarget.value = target
  fetchHeatmap(target.initials, heatmapPeriod.value)
  fetchActivity(target.initials, activityPeriod.value)
}

async function addTarget(initials, label) {
  const optimistic = { id: Date.now(), initials, label, status: 'UNKNOWN', last_known_amount: null, last_activity_at: null }
  targets.value.push(optimistic)
  try {
    const res = await api.post('/api/v1/radar/targets', { initials, label: label || null })
    const idx = targets.value.findIndex(t => t.id === optimistic.id)
    if (idx !== -1) targets.value[idx] = { ...res.data, status: 'UNKNOWN', last_known_amount: null, last_activity_at: null }
  } catch (e) {
    targets.value = targets.value.filter(t => t.id !== optimistic.id)
    throw e
  }
}

async function removeTarget(target) {
  const backup = [...targets.value]
  targets.value = targets.value.filter(t => t.id !== target.id)
  if (selectedTarget.value?.id === target.id) {
    selectedTarget.value = null
    heatmapData.value = null
    activityData.value = null
  }
  try {
    await api.delete(`/api/v1/radar/targets/${encodeURIComponent(target.initials)}`)
  } catch (e) {
    targets.value = backup
  }
}

async function saveConfig(newConfig) {
  const res = await api.put('/api/v1/radar/config', newConfig)
  config.value = res.data
}

// ─── Watchers ───
watch(heatmapPeriod, (days) => {
  if (selectedTarget.value) fetchHeatmap(selectedTarget.value.initials, days)
})

watch(activityPeriod, (hours) => {
  if (selectedTarget.value) fetchActivity(selectedTarget.value.initials, hours)
})

// ─── Init ───
onMounted(() => {
  fetchTargets()
  fetchConfig()
})
</script>

<template>
  <div class="flex flex-col space-y-4 animate-fade-in-up">

    <!-- Loading state -->
    <div v-if="loadingTargets" class="flex flex-col items-center justify-center py-20 text-slate-500">
      <Loader2 :size="28" class="animate-spin mb-3 opacity-60" />
      <span class="text-xs font-mono">Chargement du radar...</span>
    </div>

    <template v-else>
      <!-- Section 1: Watchlist -->
      <RadarWatchlist
        :targets="targets"
        :selected-target="selectedTarget"
        @select="selectTarget"
        @add="addTarget"
        @remove="removeTarget"
        @open-config="showConfig = true"
      />

      <!-- Section 2: Heatmap -->
      <RadarHeatmap
        v-if="selectedTarget"
        :data="heatmapData"
        :loading="loadingHeatmap"
        :period="heatmapPeriod"
        @update:period="heatmapPeriod = $event"
      />

      <!-- Section 3: Activity Chart -->
      <RadarActivityChart
        v-if="selectedTarget"
        :data="activityData"
        :loading="loadingActivity"
        :period="activityPeriod"
        @update:period="activityPeriod = $event"
      />
    </template>

    <!-- Config Modal -->
    <RadarConfigModal
      v-if="showConfig"
      :config="config"
      @save="saveConfig"
      @close="showConfig = false"
    />
  </div>
</template>
