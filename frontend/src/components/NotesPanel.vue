<script setup>
import { ref, watch, inject } from 'vue'
import api from '../api'
import { StickyNote, Save, Check, Ghost } from 'lucide-vue-next'

const selectedVillain = inject('selectedVillain')

const userNote = ref('')
const noteSaving = ref(false)
const noteSaved = ref(false)

// Sync note when villain changes
watch(selectedVillain, (v) => {
  userNote.value = v ? (v.note || '') : ''
})

const saveNote = async () => {
  if (!selectedVillain.value) return
  noteSaving.value = true
  noteSaved.value = false
  try {
    await api.post(`/api/v1/villains/${selectedVillain.value.name}/note`, { note: userNote.value })
    noteSaved.value = true
    setTimeout(() => { noteSaved.value = false }, 2000)
  } catch (e) {
    alert("Erreur lors de la sauvegarde")
  } finally {
    noteSaving.value = false
  }
}

</script>

<template>
  <div class="flex flex-col h-full min-h-[calc(100vh-60px)] p-4">

    <!-- ── Panel Header ── -->
    <div class="flex items-center gap-2 mb-4 pb-3 border-b border-spectral-border flex-shrink-0">
      <StickyNote :size="13" class="text-neon-gold" />
      <span class="text-xs font-black uppercase tracking-widest text-neon-gold">Intelligence</span>
    </div>

    <!-- ── Empty state ── -->
    <div v-if="!selectedVillain" class="flex-1 flex flex-col items-center justify-center text-center gap-4 opacity-25">
      <Ghost :size="40" class="text-slate-500" />
      <p class="text-xs text-slate-500 font-mono leading-relaxed">
        Sélectionnez un joueur<br>pour accéder aux notes.
      </p>
    </div>

    <!-- ── Villain data ── -->
    <div v-else class="flex flex-col gap-4">

      <!-- Identity card -->
      <div class="bg-spectral-surface border border-spectral-border rounded-xl p-3">
        <div class="flex items-center gap-3">
          <div
            class="w-2.5 h-2.5 rounded-full flex-shrink-0 shadow-md"
            :style="{ backgroundColor: selectedVillain.color || '#10b981', boxShadow: `0 0 6px ${selectedVillain.color || '#10b981'}` }"
          ></div>
          <div class="flex-1 min-w-0">
            <div class="text-sm font-black text-white tracking-tight truncate">{{ selectedVillain.name }}</div>
            <div class="text-[10px] text-slate-500 font-mono">{{ selectedVillain.hands || 0 }} mains analysées</div>
          </div>
          <span
            class="text-[9px] px-2 py-0.5 rounded-full border font-bold flex-shrink-0"
            :style="{ borderColor: selectedVillain.color || '#10b981', color: selectedVillain.color || '#10b981' }"
          >
            {{ selectedVillain.tag || '—' }}
          </span>
        </div>
      </div>

      <!-- Notes zone -->
      <div class="flex flex-col bg-yellow-500/5 border border-yellow-500/20 rounded-xl p-3">
        <div class="flex justify-between items-center mb-2">
          <span class="text-[10px] text-yellow-500/70 font-bold uppercase tracking-wider">Notes</span>
          <button
            @click="saveNote"
            :disabled="noteSaving"
            :class="[
              'text-[10px] px-2.5 py-1 rounded transition-all duration-300 flex items-center gap-1 font-bold border',
              noteSaved
                ? 'bg-neon-green/15 text-neon-green border-neon-green/40'
                : 'bg-yellow-600/15 hover:bg-yellow-600/30 text-yellow-500 border-yellow-500/25'
            ]"
          >
            <Check v-if="noteSaved" :size="10" />
            <Save v-else :size="10" />
            {{ noteSaved ? 'SAUVÉ !' : (noteSaving ? '...' : 'SAVE') }}
          </button>
        </div>
        <textarea
          v-model="userNote"
          class="w-full min-h-[180px] bg-transparent text-yellow-100/90 text-xs focus:outline-none resize-none placeholder-yellow-500/20 font-mono leading-relaxed"
          placeholder="Bluff river, Passif preflop, Shove ≤15bb..."
        ></textarea>
      </div>


    </div>
  </div>
</template>
