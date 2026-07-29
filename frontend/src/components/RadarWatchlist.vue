<script setup>
import { ref, computed } from 'vue'
import { Radar, Settings, Plus, X } from 'lucide-vue-next'

const props = defineProps({
  targets: { type: Array, default: () => [] },
  selectedTarget: { type: Object, default: null },
})

const emit = defineEmits(['select', 'add', 'remove', 'open-config'])

// ─── Form state ───
const initials = ref('')
const label = ref('')
const addError = ref('')
const initialsValid = computed(() => /^[A-Z]\.[A-Z]\.$/.test(initials.value))
const showInvalid = ref(false)

async function onAdd() {
  showInvalid.value = true
  if (!initialsValid.value) return
  addError.value = ''
  try {
    await emit('add', initials.value, label.value)
    initials.value = ''
    label.value = ''
    showInvalid.value = false
  } catch (e) {
    addError.value = e.response?.status === 409
      ? 'Cible déjà dans la liste'
      : e.response?.data?.detail || 'Erreur lors de l\'ajout'
  }
}

function formatRelativeTime(isoDate) {
  if (!isoDate) return ''
  const diff = Date.now() - new Date(isoDate).getTime()
  const mins = Math.floor(diff / 60000)
  if (mins < 1) return 'à l\'instant'
  if (mins < 60) return `il y a ${mins}min`
  const hours = Math.floor(mins / 60)
  if (hours < 24) return `il y a ${hours}h`
  const days = Math.floor(hours / 24)
  return `il y a ${days}j`
}
</script>

<template>
  <div class="bg-slate-800/50 border border-slate-700 rounded-xl p-4 shadow-lg backdrop-blur-sm">

    <!-- Header -->
    <div class="flex items-center justify-between mb-3">
      <div class="flex items-center gap-2">
        <Radar :size="15" class="text-neon-cyan" />
        <span class="text-[11px] font-black text-slate-200 uppercase tracking-widest">Ghost Radar</span>
        <span class="text-[10px] text-slate-600 font-mono">Watchlist</span>
        <span v-if="targets.length > 0" class="text-[9px] text-slate-600 font-mono">({{ targets.length }}/20 cibles)</span>
      </div>
      <button
        @click="emit('open-config')"
        class="p-1.5 rounded-lg hover:bg-slate-700 text-slate-500 hover:text-slate-300 transition-colors"
        title="Configuration"
      >
        <Settings :size="14" />
      </button>
    </div>

    <!-- Empty state -->
    <div v-if="targets.length === 0 && !addError"
      class="flex flex-col items-center justify-center py-8 text-slate-600">
      <Radar :size="36" class="mb-3 opacity-20" />
      <p class="text-xs font-mono">Ajoutez un joueur pour activer le radar</p>
      <p class="text-[10px] text-slate-700 font-mono mt-1">Format: A.B. (initiales du leaderboard)</p>
    </div>

    <!-- Target chips -->
    <div v-if="targets.length > 0" class="flex flex-wrap gap-2 mb-3">
      <div
        v-for="target in targets"
        :key="target.id"
        @click="emit('select', target)"
        class="group flex items-center gap-2 px-3 py-1.5 rounded-lg border cursor-pointer transition-all duration-150 select-none"
        :class="selectedTarget?.id === target.id
          ? 'bg-neon-cyan/10 border-neon-cyan/40'
          : 'bg-slate-800 border-slate-700 hover:border-slate-500'"
      >
        <!-- Status dot -->
        <span class="relative flex h-2 w-2">
          <span
            v-if="target.status === 'ONLINE'"
            class="animate-ping absolute inline-flex h-full w-full rounded-full bg-neon-green opacity-75"
          ></span>
          <span
            class="relative inline-flex rounded-full h-2 w-2"
            :class="{
              'bg-neon-green': target.status === 'ONLINE',
              'bg-slate-600': target.status === 'OFFLINE',
              'bg-yellow-500 opacity-50': target.status === 'UNKNOWN',
            }"
          ></span>
        </span>

        <!-- Initials + label -->
        <span class="text-[11px] font-bold text-slate-200">{{ target.initials }}</span>
        <span v-if="target.label" class="text-[10px] text-slate-500 font-mono">{{ target.label }}</span>

        <!-- Points -->
        <span v-if="target.last_known_amount != null" class="text-neon-gold font-mono text-[10px]">
          {{ target.last_known_amount.toLocaleString('fr-FR') }} pts
        </span>

        <!-- Relative time -->
        <span v-if="target.last_activity_at" class="text-[9px] text-slate-600 font-mono">
          {{ formatRelativeTime(target.last_activity_at) }}
        </span>

        <!-- Remove button -->
        <button
          @click.stop="emit('remove', target)"
          class="opacity-0 group-hover:opacity-100 p-0.5 rounded hover:bg-red-500/20 text-slate-600 hover:text-red-400 transition-all"
        >
          <X :size="12" />
        </button>
      </div>
    </div>

    <!-- Add form -->
    <div class="flex items-center gap-2">
      <input
        v-model="initials"
        @input="initials = initials.toUpperCase(); showInvalid = false; addError = ''"
        placeholder="A.B."
        maxlength="4"
        class="w-20 bg-slate-900 border rounded-lg py-2 px-2 font-mono uppercase text-center text-xs text-white placeholder-slate-600 focus:outline-none focus:border-neon-cyan/50 transition-colors"
        :class="showInvalid && !initialsValid ? 'border-red-500' : 'border-slate-600'"
      />
      <input
        v-model="label"
        @keydown.enter="onAdd"
        placeholder="Nom (optionnel)"
        class="flex-1 bg-slate-900 border border-slate-600 rounded-lg py-2 px-3 text-xs text-white placeholder-slate-600 focus:outline-none focus:border-neon-cyan/50 transition-colors"
      />
      <button
        @click="onAdd"
        class="bg-neon-green text-black font-bold px-3 py-2 rounded-lg text-xs hover:brightness-110 transition-all flex items-center gap-1 flex-shrink-0"
      >
        <Plus :size="12" />
        AJOUTER
      </button>
    </div>

    <!-- Error message -->
    <p v-if="addError" class="text-red-400 text-[10px] font-mono mt-1.5">{{ addError }}</p>
    <p v-if="showInvalid && !initialsValid && initials.length > 0" class="text-red-400 text-[10px] font-mono mt-1.5">
      Format requis: A.B. (ex: P.V.)
    </p>
  </div>
</template>
