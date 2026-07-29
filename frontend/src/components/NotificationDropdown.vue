<script setup>
import { ref, onMounted, inject } from 'vue'
import { Check, CheckCheck, Radar } from 'lucide-vue-next'
import api from '../api.js'

const emit = defineEmits(['close', 'marked-read'])
const activeTab = inject('activeTab', ref('graphs'))

const notifications = ref([])
const loading = ref(false)

async function fetchNotifications() {
  loading.value = true
  try {
    const res = await api.get('/api/v1/notifications?limit=20')
    notifications.value = res.data
  } catch {
    // silent
  } finally {
    loading.value = false
  }
}

async function markRead(notif) {
  if (notif.read) return
  try {
    await api.post(`/api/v1/notifications/${notif.id}/read`)
    notif.read = true
    emit('marked-read')
  } catch {
    // silent
  }
}

async function markAllRead() {
  try {
    await api.post('/api/v1/notifications/read-all')
    notifications.value.forEach(n => { n.read = true })
    emit('marked-read')
  } catch {
    // silent
  }
}

function navigateToRadar(notif) {
  markRead(notif)
  activeTab.value = 'radar'
  emit('close')
}

function timeAgo(isoDate) {
  if (!isoDate) return ''
  const now = new Date()
  const date = new Date(isoDate)
  const diff = Math.floor((now - date) / 1000)
  if (diff < 60) return 'maintenant'
  if (diff < 3600) return `${Math.floor(diff / 60)}m`
  if (diff < 86400) return `${Math.floor(diff / 3600)}h`
  return `${Math.floor(diff / 86400)}j`
}

function notifIcon(type) {
  if (type === 'radar_online') return '\uD83D\uDEA8'
  if (type === 'radar_offline') return '\uD83D\uDCA4'
  return '\uD83D\uDD14'
}

onMounted(fetchNotifications)
</script>

<template>
  <div
    class="absolute right-0 top-full mt-2 w-[360px] bg-slate-900 border border-slate-700 rounded-xl shadow-2xl z-[250] overflow-hidden"
    @click.stop
  >
    <!-- Header -->
    <div class="flex items-center justify-between px-4 py-3 border-b border-slate-700/50">
      <span class="text-xs font-black uppercase tracking-widest text-neon-cyan">Notifications</span>
      <button
        @click="markAllRead"
        class="flex items-center gap-1 text-[10px] font-bold text-slate-400 hover:text-neon-green transition-colors"
        title="Tout marquer comme lu"
      >
        <CheckCheck :size="12" />
        TOUT LU
      </button>
    </div>

    <!-- List -->
    <div class="max-h-[400px] overflow-y-auto scrollbar-spectral">
      <div v-if="loading" class="py-8 text-center text-xs text-slate-500 font-mono">
        Chargement...
      </div>
      <div v-else-if="notifications.length === 0" class="py-8 text-center text-xs text-slate-500 font-mono">
        Aucune notification
      </div>
      <div
        v-else
        v-for="notif in notifications"
        :key="notif.id"
        @click="notif.type.startsWith('radar_') ? navigateToRadar(notif) : markRead(notif)"
        :class="[
          'flex items-start gap-3 px-4 py-3 cursor-pointer transition-colors border-b border-slate-800/50',
          notif.read ? 'opacity-50 hover:opacity-70' : 'hover:bg-slate-800/50'
        ]"
      >
        <!-- Icon -->
        <span class="text-base mt-0.5 flex-shrink-0">{{ notifIcon(notif.type) }}</span>

        <!-- Content -->
        <div class="flex-1 min-w-0">
          <div class="flex items-center gap-2">
            <span class="text-xs font-bold text-white truncate">{{ notif.title }}</span>
            <span
              v-if="!notif.read"
              class="w-2 h-2 rounded-full bg-neon-cyan flex-shrink-0"
            ></span>
          </div>
          <div class="text-[11px] text-slate-400 mt-0.5 line-clamp-2">{{ notif.body }}</div>
          <div class="text-[10px] text-slate-600 font-mono mt-1">{{ timeAgo(notif.created_at) }}</div>
        </div>

        <!-- Radar nav hint -->
        <Radar
          v-if="notif.type.startsWith('radar_')"
          :size="12"
          class="text-slate-600 mt-1 flex-shrink-0"
        />
      </div>
    </div>
  </div>
</template>
