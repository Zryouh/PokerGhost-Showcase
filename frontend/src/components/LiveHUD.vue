<script setup>
import { ref, inject, watch, onMounted, onUnmounted } from 'vue'
import api from '../api'
import { RefreshCw, Activity, StickyNote, Clock } from 'lucide-vue-next'
import GhostArc from './GhostArc.vue'

const loading = ref(true)
const liveData = ref(null)

// Tab-aware polling: only poll when HUD tab is active & page is visible
const activeTab = inject('activeTab')
const isPageVisible = ref(!document.hidden)
let timeoutId = null
let isFetching = false

const scheduleNext = () => {
  if (timeoutId) clearTimeout(timeoutId)
  timeoutId = setTimeout(fetchLiveData, 3000)
}

const fetchLiveData = async () => {
  if (isFetching) return
  if (activeTab.value !== 'hud' || !isPageVisible.value) return

  isFetching = true
  try {
    const res = await api.get('/api/v1/live/table')
    liveData.value = res.data.active ? res.data : null
  } catch (e) {
    // Erreur silencieuse
  } finally {
    isFetching = false
    loading.value = false
    if (activeTab.value === 'hud' && isPageVisible.value) {
      scheduleNext()
    }
  }
}

const startPolling = () => { fetchLiveData() }
const stopPolling = () => { if (timeoutId) { clearTimeout(timeoutId); timeoutId = null } }

watch(activeTab, (tab) => tab === 'hud' ? startPolling() : stopPolling())

const onVisibilityChange = () => {
  isPageVisible.value = !document.hidden
  if (!document.hidden && activeTab.value === 'hud') startPolling()
  else stopPolling()
}

onMounted(() => {
  document.addEventListener('visibilitychange', onVisibilityChange)
  if (activeTab.value === 'hud') startPolling()
})

onUnmounted(() => {
  stopPolling()
  document.removeEventListener('visibilitychange', onVisibilityChange)
})

const formatTime = (isoDate) => {
  return new Date(isoDate).toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'})
}
</script>

<template>
  <div class="mb-8 animate-fade-in">
    
    <!-- EN-TÊTE DU HUD -->
    <div class="flex justify-between items-center mb-4">
      <h2 class="text-white font-bold text-lg flex items-center gap-2">
        <Activity class="text-red-500 animate-pulse" :size="20" /> 
        LIVE COCKPIT
        <span v-if="liveData && liveData.count > 0" class="text-xs bg-red-900/50 text-red-400 px-2 py-0.5 rounded-full border border-red-900">
          {{ liveData.count }} Table(s)
        </span>
      </h2>
      
      <div class="text-xs text-slate-500 flex items-center gap-1">
        <span class="w-2 h-2 rounded-full" :class="liveData ? 'bg-green-500' : 'bg-slate-600'"></span>
        {{ liveData ? 'Monitoring' : 'En attente...' }}
      </div>
    </div>

    <!-- ÉTAT 1 : CHARGEMENT / PAS DE TABLE -->
    <div v-if="loading || !liveData || liveData.count === 0" 
         class="bg-slate-800/30 border border-slate-700 border-dashed rounded-xl p-8 text-center text-slate-500">
        <RefreshCw class="animate-spin mx-auto mb-2 opacity-50" :size="24"/>
        <p>En attente de données...</p>
        <p class="text-xs opacity-50 mt-1">Ouvrez une table et jouez une main pour activer.</p>
    </div>

    <!-- ÉTAT 2 : GRILLE MULTITABLE -->
    <div v-else class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
      
      <!-- CARTE TABLE -->
      <div v-for="table in liveData.tables" :key="table.hand_id" 
           class="bg-slate-800 border border-slate-600 rounded-lg p-3 shadow-lg hover:border-unibet-green transition-all duration-300">
        
        <!-- Header Table -->
        <div class="flex justify-between items-center text-[10px] text-slate-400 mb-3 border-b border-slate-700 pb-2">
            <span class="font-bold text-slate-300">{{ table.game }}</span>
            <span class="flex items-center gap-1 bg-slate-900 px-1.5 py-0.5 rounded">
                <Clock :size="10"/> {{ formatTime(table.time) }}
            </span>
        </div>

        <!-- LISTE DES JOUEURS -->
        <div class="flex flex-col gap-4">
            <div v-for="p in table.players" :key="p.name"
                 class="relative flex flex-col bg-slate-900/80 p-5 rounded-lg border border-slate-700/50">

                <!-- LIGNE 1 : IDENTITÉ -->
                <div class="flex items-center justify-between mb-3">
                    <div class="flex items-center gap-3 overflow-hidden">
                        <div class="w-8 h-8 rounded-lg bg-slate-700 flex items-center justify-center text-sm font-bold text-slate-300 shrink-0">
                            {{ p.seat }}
                        </div>
                        <div class="flex flex-col overflow-hidden">
                            <div class="flex items-center gap-2">
                                <div class="text-base font-bold text-white truncate max-w-[120px]" :title="p.name">
                                    {{ p.name }}
                                </div>
                                <span class="text-xs px-2 py-0.5 rounded font-bold uppercase text-black shrink-0"
                                      :style="{background: p.color}">
                                    {{ p.tag }}
                                </span>
                            </div>
                            <!-- 🔥 COMPTEUR DE MAINS (fiabilité des stats) -->
                            <div class="text-[10px] text-slate-400 mt-0.5">
                                <span v-if="p.hands > 0" class="bg-slate-800 px-1.5 py-0.5 rounded border border-slate-700">
                                    {{ p.hands > 999 ? (p.hands / 1000).toFixed(1) + 'k' : p.hands }} mains
                                </span>
                                <span v-else class="text-slate-500 italic">Nouveau joueur</span>
                            </div>
                        </div>
                    </div>

                    <!-- NOTE (Si existe) -->
                    <div v-if="p.note" class="flex items-center gap-1 text-xs text-yellow-500 max-w-[120px]">
                        <StickyNote :size="12"/>
                        <span class="italic truncate">{{ p.note }}</span>
                    </div>
                </div>

                <!-- LIGNE 2 : GHOST ARCS - V3 Spectral -->
                <div class="flex justify-around items-center bg-spectral-surface/50 p-6 rounded-lg border border-spectral-border">
                    <GhostArc
                        v-if="p.hands > 0"
                        :value="p.vpip?.pct || p.vpip || 0"
                        :max="100"
                        label="VPIP"
                        :color="(p.vpip?.pct || p.vpip || 0) > 40 ? '#00ff88' : '#00d4ff'"
                        :size="90"
                    />
                    <div v-else class="w-[90px] h-[90px] flex items-center justify-center text-slate-600 text-xs">-</div>

                    <GhostArc
                        v-if="p.hands > 0"
                        :value="p.pfr?.pct || p.pfr || 0"
                        :max="100"
                        label="PFR"
                        color="#00d4ff"
                        :size="90"
                    />
                    <div v-else class="w-[90px] h-[90px] flex items-center justify-center text-slate-600 text-xs">-</div>

                    <GhostArc
                        v-if="p.hands > 0"
                        :value="Math.min((p.af?.pct || p.af || 0) * 20, 100)"
                        :max="100"
                        label="AF"
                        color="#b800ff"
                        :size="90"
                    />
                    <div v-else class="w-[90px] h-[90px] flex items-center justify-center text-slate-600 text-xs">-</div>

                    <GhostArc
                        v-if="p.hands > 0"
                        :value="p.cbet?.pct || p.cbet || 0"
                        :max="100"
                        label="C-BET"
                        color="#00ff88"
                        :size="90"
                    />
                    <div v-else class="w-[90px] h-[90px] flex items-center justify-center text-slate-600 text-xs">-</div>

                    <GhostArc
                        v-if="p.hands > 0"
                        :value="p.fold_cb?.pct || p.fold_cb || 0"
                        :max="100"
                        label="FOLD-CB"
                        color="#ff0080"
                        :size="90"
                    />
                    <div v-else class="w-[90px] h-[90px] flex items-center justify-center text-slate-600 text-xs">-</div>
                </div>

            </div>
        </div>

      </div>

    </div>
  </div>
</template>