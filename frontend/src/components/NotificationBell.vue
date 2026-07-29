<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { Bell } from 'lucide-vue-next'
import api from '../api.js'
import NotificationDropdown from './NotificationDropdown.vue'

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'

const unreadCount = ref(0)
const showDropdown = ref(false)
const toast = ref(null)
let toastTimeout = null
let sseAbortController = null

// Fetch unread count
async function fetchUnreadCount() {
  try {
    const res = await api.get('/api/v1/notifications/unread-count')
    unreadCount.value = res.data.count
  } catch {
    // silent
  }
}

// SSE connection via fetch (supports Authorization header)
function connectSSE() {
  const token = localStorage.getItem('poker_ghost_token')
  if (!token) return
  const url = `${API_BASE_URL}/api/v1/notifications/stream`
  startFetchSSE(url, token)
}

async function startFetchSSE(url, token) {
  sseAbortController = new AbortController()
  try {
    const response = await fetch(url, {
      headers: { 'Authorization': `Bearer ${token}` },
      signal: sseAbortController.signal,
    })
    if (!response.ok) return

    const reader = response.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''

    while (true) {
      const { done, value } = await reader.read()
      if (done) break

      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() || ''

      for (const line of lines) {
        if (line.startsWith('data: ')) {
          try {
            const event = JSON.parse(line.slice(6))
            onSSEEvent(event)
          } catch {
            // ignore parse errors
          }
        }
      }
    }
  } catch (e) {
    if (e.name === 'AbortError') return
    // Reconnect after 5s on error
    setTimeout(() => {
      const t = localStorage.getItem('poker_ghost_token')
      if (t) startFetchSSE(url, t)
    }, 5000)
  }
}

function onSSEEvent(event) {
  unreadCount.value++
  toast.value = event
  if (toastTimeout) clearTimeout(toastTimeout)
  toastTimeout = setTimeout(() => { toast.value = null }, 5000)
}

function dismissToast() {
  toast.value = null
  if (toastTimeout) clearTimeout(toastTimeout)
}

function toggleDropdown() {
  showDropdown.value = !showDropdown.value
}

function onDropdownClose() {
  showDropdown.value = false
}

function onMarkedRead() {
  fetchUnreadCount()
}

function onDocClick(e) {
  const el = document.getElementById('notif-bell-wrapper')
  if (el && !el.contains(e.target)) {
    showDropdown.value = false
  }
}

onMounted(() => {
  fetchUnreadCount()
  connectSSE()
  document.addEventListener('click', onDocClick)
})

onUnmounted(() => {
  if (sseAbortController) sseAbortController.abort()
  if (toastTimeout) clearTimeout(toastTimeout)
  document.removeEventListener('click', onDocClick)
})

function toastIcon(type) {
  if (type === 'radar_online') return '\uD83D\uDEA8'
  if (type === 'radar_offline') return '\uD83D\uDCA4'
  return '\uD83D\uDD14'
}
</script>

<template>
  <div id="notif-bell-wrapper" class="relative">
    <!-- Bell icon -->
    <button
      @click.stop="toggleDropdown"
      class="relative p-2 rounded-lg hover:bg-slate-700/50 transition-colors"
      title="Notifications"
    >
      <Bell :size="18" class="text-slate-400 hover:text-white transition-colors" />
      <span
        v-if="unreadCount > 0"
        class="absolute -top-0.5 -right-0.5 min-w-[18px] h-[18px] flex items-center justify-center bg-red-500 text-white text-[10px] font-black rounded-full px-1 shadow-lg"
      >
        {{ unreadCount > 99 ? '99+' : unreadCount }}
      </span>
    </button>

    <!-- Dropdown -->
    <NotificationDropdown
      v-if="showDropdown"
      @close="onDropdownClose"
      @marked-read="onMarkedRead"
    />

    <!-- Toast -->
    <Teleport to="body">
      <Transition name="toast">
        <div
          v-if="toast"
          class="fixed top-4 right-4 z-[300] max-w-sm bg-slate-800 border border-neon-cyan/30 rounded-xl p-4 shadow-2xl cursor-pointer"
          @click="dismissToast"
        >
          <div class="flex items-start gap-3">
            <span class="text-lg mt-0.5">{{ toastIcon(toast.type) }}</span>
            <div class="flex-1 min-w-0">
              <div class="text-xs font-bold text-white truncate">{{ toast.title }}</div>
              <div class="text-[11px] text-slate-400 mt-0.5 line-clamp-2">{{ toast.body }}</div>
            </div>
          </div>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>

<style scoped>
.toast-enter-active { animation: toast-in 0.3s ease-out; }
.toast-leave-active { animation: toast-out 0.2s ease-in; }
@keyframes toast-in { from { opacity: 0; transform: translateX(100px); } to { opacity: 1; transform: translateX(0); } }
@keyframes toast-out { from { opacity: 1; transform: translateX(0); } to { opacity: 0; transform: translateX(100px); } }
</style>
