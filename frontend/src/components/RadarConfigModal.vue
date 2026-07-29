<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { X, Loader2 } from 'lucide-vue-next'

const props = defineProps({
  config: { type: Object, required: true },
})

const emit = defineEmits(['save', 'close'])

// Local form state
const webhook = ref(props.config.discord_webhook_url || '')
const threshold = ref(props.config.offline_threshold_minutes || 15)
const polling = ref(props.config.polling_enabled ?? true)
const notifyInApp = ref(props.config.notify_in_app ?? true)

const saving = ref(false)
const saved = ref(false)
const error = ref('')

async function onSave() {
  error.value = ''
  saving.value = true
  try {
    await emit('save', {
      discord_webhook_url: webhook.value || null,
      offline_threshold_minutes: threshold.value,
      polling_enabled: polling.value,
      notify_in_app: notifyInApp.value,
    })
    saved.value = true
    setTimeout(() => { saved.value = false }, 2000)
  } catch (e) {
    error.value = e.response?.data?.detail || 'Erreur lors de la sauvegarde'
  } finally {
    saving.value = false
  }
}

function onKeydown(e) {
  if (e.key === 'Escape') emit('close')
}

onMounted(() => document.addEventListener('keydown', onKeydown))
onUnmounted(() => document.removeEventListener('keydown', onKeydown))
</script>

<template>
  <Teleport to="body">
    <div
      class="fixed inset-0 z-[200] flex items-center justify-center bg-black/60 backdrop-blur-sm"
      @click.self="emit('close')"
    >
      <div
        class="bg-slate-900 border border-slate-700 rounded-2xl p-6 w-[420px] shadow-2xl"
        @click.stop
      >
        <!-- Header -->
        <div class="flex items-center justify-between mb-5">
          <span class="text-sm font-black uppercase tracking-widest text-neon-cyan">Configuration Radar</span>
          <button @click="emit('close')" class="p-1 rounded hover:bg-slate-800 text-slate-500 hover:text-white transition-colors">
            <X :size="16" />
          </button>
        </div>

        <!-- Webhook -->
        <div class="mb-4">
          <label class="block text-[10px] font-bold text-slate-400 uppercase tracking-wider mb-1.5">Webhook Discord</label>
          <input
            v-model="webhook"
            placeholder="https://discord.com/api/webhooks/..."
            class="w-full bg-slate-800 border border-slate-600 rounded-lg py-2 px-3 font-mono text-xs text-white placeholder-slate-600 focus:outline-none focus:border-neon-cyan/50 transition-colors"
          />
          <p v-if="error" class="text-red-400 text-[10px] font-mono mt-1">{{ error }}</p>
        </div>

        <!-- Threshold -->
        <div class="mb-4">
          <label class="block text-[10px] font-bold text-slate-400 uppercase tracking-wider mb-1.5">Seuil d'inactivité</label>
          <div class="flex items-center gap-2">
            <input
              v-model.number="threshold"
              type="number"
              min="5"
              max="60"
              class="w-20 bg-slate-800 border border-slate-600 rounded-lg py-2 px-3 font-mono text-xs text-white text-center focus:outline-none focus:border-neon-cyan/50 transition-colors"
            />
            <span class="text-xs text-slate-500 font-mono">minutes</span>
          </div>
        </div>

        <!-- Polling toggle -->
        <div class="mb-4">
          <label class="block text-[10px] font-bold text-slate-400 uppercase tracking-wider mb-1.5">Polling</label>
          <div class="flex gap-2">
            <button
              @click="polling = true"
              :class="[
                'px-4 py-1.5 text-xs font-bold rounded-lg transition-all',
                polling ? 'bg-neon-green text-black' : 'bg-slate-700 text-slate-400 hover:bg-slate-600'
              ]"
            >ON</button>
            <button
              @click="polling = false"
              :class="[
                'px-4 py-1.5 text-xs font-bold rounded-lg transition-all',
                !polling ? 'bg-red-500 text-white' : 'bg-slate-700 text-slate-400 hover:bg-slate-600'
              ]"
            >OFF</button>
          </div>
        </div>

        <!-- Notifications in-app toggle -->
        <div class="mb-6">
          <label class="block text-[10px] font-bold text-slate-400 uppercase tracking-wider mb-1.5">Notifications in-app</label>
          <div class="flex gap-2">
            <button
              @click="notifyInApp = true"
              :class="[
                'px-4 py-1.5 text-xs font-bold rounded-lg transition-all',
                notifyInApp ? 'bg-neon-green text-black' : 'bg-slate-700 text-slate-400 hover:bg-slate-600'
              ]"
            >ON</button>
            <button
              @click="notifyInApp = false"
              :class="[
                'px-4 py-1.5 text-xs font-bold rounded-lg transition-all',
                !notifyInApp ? 'bg-red-500 text-white' : 'bg-slate-700 text-slate-400 hover:bg-slate-600'
              ]"
            >OFF</button>
          </div>
        </div>

        <!-- Actions -->
        <div class="flex items-center justify-end gap-2">
          <button
            @click="emit('close')"
            class="px-4 py-2 text-xs font-bold rounded-lg bg-slate-700 text-slate-300 hover:bg-slate-600 transition-all"
          >ANNULER</button>
          <button
            @click="onSave"
            :disabled="saving"
            class="px-4 py-2 text-xs font-bold rounded-lg bg-neon-green text-black hover:brightness-110 transition-all flex items-center gap-1.5 disabled:opacity-50"
          >
            <Loader2 v-if="saving" :size="12" class="animate-spin" />
            {{ saved ? 'SAUVÉ !' : 'SAUVEGARDER' }}
          </button>
        </div>
      </div>
    </div>
  </Teleport>
</template>
