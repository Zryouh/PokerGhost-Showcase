<script setup>
import { ref, provide, readonly } from 'vue'
import api from '../api.js'
import LiveHUD from './LiveHUD.vue'
import VillainStats from './VillainStats.vue'
import GraphsTab from './GraphsTab.vue'
import SessionsTab from './SessionsTab.vue'
import NotesPanel from './NotesPanel.vue'
import SpectralMatrix from './SpectralMatrix.vue'
import ShowdownExplorer from './ShowdownExplorer.vue'
import RadarTab from './RadarTab.vue'
import NotificationBell from './NotificationBell.vue'
import { TrendingUp, Clock, MonitorPlay, Grid3x3, Radar } from 'lucide-vue-next'

// Props & Emits
const props = defineProps({ user: Object })
const emit = defineEmits(['logout'])

// Tab state (center: graphs, sessions, hud)
const activeTab = ref('graphs')

// Bucket filter state
const selectedBucket = ref(null) // null = Global, '20bb+', '15-20bb', '10-15bb', 'sub10bb'

// Villain state
const selectedVillain = ref(null)
const villainGraph = ref([])
const villainName = ref('')
const isVillainLoading = ref(false)

// Showdown Explorer state
const showdownCombo = ref(null) // { combo, count } or null

// Caches
const villainCache = ref({})  // { 'Name': { 'global': {...}, '20bb+': {...} } }
const graphCache = ref({})    // { 'Name': [dataPoints] }

// Provide to children
provide('activeTab', activeTab)
provide('selectedBucket', selectedBucket)
provide('selectedVillain', readonly(selectedVillain))
provide('villainGraph', readonly(villainGraph))
provide('villainName', villainName)
provide('isVillainLoading', readonly(isVillainLoading))

// Action functions (also provided)
const selectVillain = async (name, bucket = null) => {
  showdownCombo.value = null
  const cacheKey = bucket || 'global'

  if (villainCache.value[name]?.[cacheKey]) {
    selectedVillain.value = villainCache.value[name][cacheKey]
    if (bucket && villainCache.value[name]?.['global']) {
      selectedVillain.value = {
        ...selectedVillain.value,
        tag: villainCache.value[name]['global'].tag,
        color: villainCache.value[name]['global'].color,
      }
    }
    if (graphCache.value[name]) {
      villainGraph.value = [{ name: 'Stack', data: graphCache.value[name] }]
    }
    return
  }

  isVillainLoading.value = true
  try {
    let url = `/api/v1/villains/profile/${encodeURIComponent(name)}`
    if (bucket) url += `?bucket=${encodeURIComponent(bucket)}`

    const resProfile = await api.get(url)
    if (resProfile.data.error) {
      alert("Joueur introuvable.")
      return
    }

    if (!villainCache.value[name]) villainCache.value[name] = {}
    villainCache.value[name][cacheKey] = resProfile.data

    if (bucket && villainCache.value[name]?.['global']) {
      resProfile.data.tag = villainCache.value[name]['global'].tag
      resProfile.data.color = villainCache.value[name]['global'].color
    }

    selectedVillain.value = resProfile.data
    villainName.value = name

    if (!graphCache.value[name]) {
      const resGraph = await api.get(`/api/v1/villains/graph/${encodeURIComponent(name)}`)
      if (resGraph.data.data && resGraph.data.data.length > 0) {
        graphCache.value[name] = resGraph.data.data.slice(-100)
      } else {
        graphCache.value[name] = []
      }
    }
    villainGraph.value = [{ name: 'Stack', data: graphCache.value[name] }]

  } catch (e) {
    // Silent error
  } finally {
    isVillainLoading.value = false
  }
}

const changeBucket = async (bucket) => {
  selectedBucket.value = bucket
  if (villainName.value) {
    await selectVillain(villainName.value, bucket)
  }
}

const clearVillain = () => {
  selectedVillain.value = null
  villainGraph.value = []
  villainName.value = ''
  selectedBucket.value = null
}

provide('selectVillain', selectVillain)
provide('changeBucket', changeBucket)
provide('clearVillain', clearVillain)

const centerTabs = [
  { id: 'graphs',   label: 'GRAPHS',   icon: TrendingUp },
  { id: 'sessions', label: 'SESSIONS', icon: Clock },
  { id: 'hud',      label: 'HUD LIVE', icon: MonitorPlay },
  { id: 'matrix',   label: 'MATRIX',   icon: Grid3x3 },
  { id: 'radar',    label: 'RADAR',    icon: Radar },
]
</script>

<template>
  <div class="h-screen overflow-hidden flex flex-col bg-spectral-bg text-white font-sans selection:bg-neon-green selection:text-black">

    <!-- ═══════════════════════════════════════════════════
         HEADER — 60px fixe
    ═══════════════════════════════════════════════════ -->
    <header class="h-[60px] flex-shrink-0 flex items-center justify-between px-6 border-b border-spectral-border bg-spectral-surface/80 backdrop-blur-md z-50">

      <!-- Logo -->
      <div class="flex items-center gap-3">
        <span class="text-3xl leading-none filter drop-shadow-[0_0_14px_rgba(0,255,136,0.55)]">👻</span>
        <div>
          <div class="text-base font-black text-white tracking-tighter leading-none flex items-center gap-2">
            POKER GHOST
            <span class="text-[9px] bg-neon-green text-black px-1.5 py-0.5 rounded font-black tracking-wide">ULTIMATE</span>
          </div>
          <div class="text-[10px] text-slate-500 font-mono mt-0.5 leading-none">Live Tracking &amp; Intelligence</div>
        </div>
      </div>

      <!-- User info + notifications + logout -->
      <div class="flex items-center gap-4">
        <NotificationBell />
        <div class="text-right">
          <div class="flex items-center gap-2 justify-end">
            <span class="text-xs text-slate-400 font-mono">{{ user?.email || 'Utilisateur' }}</span>
            <span v-if="user?.is_admin"
              class="text-[9px] bg-gradient-to-r from-purple-600 to-pink-600 text-white px-2 py-0.5 rounded-full font-black uppercase tracking-wide shadow-lg">
              👑 ADMIN
            </span>
          </div>
          <div class="text-[9px] text-neon-green/40 font-mono mt-0.5">LICENCE ACTIVE</div>
        </div>
        <button
          @click="emit('logout')"
          class="text-xs text-red-400 hover:text-red-300 font-mono border border-red-500/30 hover:border-red-500/70 px-3 py-1.5 rounded transition-all duration-200"
        >
          Déconnexion
        </button>
      </div>

    </header>

    <!-- ═══════════════════════════════════════════════════
         MAIN — CSS Grid 3 colonnes
    ═══════════════════════════════════════════════════ -->
    <div class="flex-1 grid grid-cols-[440px_1fr_320px] overflow-hidden">

      <!-- ─── LEFT SIDEBAR (350px) ─── -->
      <aside class="overflow-y-auto overflow-x-hidden border-r border-spectral-border bg-spectral-surface/30 backdrop-blur-sm scrollbar-spectral">
        <VillainStats />
      </aside>

      <!-- ─── CENTER (flex auto) ─── -->
      <main class="flex flex-col overflow-hidden">

        <!-- Tab bar — center only -->
        <div class="flex-shrink-0 flex items-end gap-0 px-4 pt-3 border-b border-spectral-border bg-spectral-surface/20">
          <button
            v-for="tab in centerTabs"
            :key="tab.id"
            @click="activeTab = tab.id"
            :class="[
              'flex items-center gap-2 px-5 py-2.5 text-xs font-bold uppercase tracking-widest transition-all duration-200 border-b-2 -mb-px',
              activeTab === tab.id
                ? 'text-neon-cyan border-neon-cyan shadow-[0_2px_12px_rgba(0,212,255,0.25)]'
                : 'text-slate-500 border-transparent hover:text-slate-300 hover:border-slate-600'
            ]"
          >
            <component :is="tab.icon" :size="13" />
            {{ tab.label }}
          </button>
        </div>

        <!-- Center content (scrollable) -->
        <div class="flex-1 overflow-y-auto p-4 scrollbar-spectral">
          <div v-show="activeTab === 'graphs'">
            <GraphsTab />
          </div>
          <div v-show="activeTab === 'sessions'">
            <SessionsTab />
          </div>
          <div v-show="activeTab === 'hud'">
            <LiveHUD />
          </div>
          <div v-show="activeTab === 'matrix'">
            <SpectralMatrix @cell-click="showdownCombo = $event" />
          </div>
          <div v-show="activeTab === 'radar'">
            <RadarTab />
          </div>
        </div>

      </main>

      <!-- ─── RIGHT PANEL (300px) ─── -->
      <aside class="overflow-y-auto border-l border-spectral-border bg-spectral-surface/30 backdrop-blur-sm scrollbar-spectral">
        <NotesPanel />
      </aside>

    </div>

    <!-- Showdown Explorer Modal -->
    <ShowdownExplorer
      v-if="showdownCombo"
      :show="!!showdownCombo"
      :villain-name="villainName"
      :combo="showdownCombo?.combo"
      :count="showdownCombo?.count || 0"
      @close="showdownCombo = null"
    />

  </div>
</template>
