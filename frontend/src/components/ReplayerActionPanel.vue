<script setup>
import { computed, watch, nextTick, ref } from 'vue'

const props = defineProps({
  states:       { type: Array, required: true },
  currentIndex: { type: Number, required: true }
})

const emit = defineEmits(['goto'])

const scrollContainer = ref(null)

const streetColors = {
  PREFLOP: '#22c55e', FLOP: '#3b82f6', TURN: '#eab308',
  RIVER: '#ef4444', SHOWDOWN: '#a855f7'
}

// Group actions by street
const actionGroups = computed(() => {
  const groups = []
  let currentStreet = null
  let currentGroup = null

  for (let i = 0; i < props.states.length; i++) {
    const st = props.states[i]
    if (st.street !== currentStreet) {
      currentStreet = st.street
      currentGroup = { street: currentStreet, color: streetColors[currentStreet] || '#64748b', actions: [] }
      groups.push(currentGroup)
    }
    if (st.action) {
      currentGroup.actions.push({
        index: i,
        player: st.action.player,
        move: st.action.move,
        amount: st.action.amount
      })
    }
  }
  return groups
})

function moveColor(move) {
  const m = (move || '').toUpperCase()
  if (m === 'FOLD')  return '#ef4444'
  if (m === 'CHECK') return '#475569'
  if (m === 'CALL')  return '#22c55e'
  if (m === 'POST')  return '#6366f1'
  return '#f59e0b'
}

function formatMove(action) {
  const m = (action.move || '').toUpperCase()
  const label = m === 'ALL-IN' ? 'SHOVE' : m
  if (action.amount > 0 && m !== 'FOLD' && m !== 'CHECK') {
    return `${action.player}  ${label} ${action.amount}`
  }
  return `${action.player}  ${label}`
}

// Auto-scroll to current action
watch(() => props.currentIndex, async () => {
  await nextTick()
  const el = scrollContainer.value?.querySelector('[data-active="true"]')
  if (el) el.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
})
</script>

<template>
  <div class="h-full flex flex-col bg-slate-950/80 border-l border-slate-800/60">
    <!-- Header -->
    <div class="px-3 py-2 border-b border-slate-800/60 shrink-0">
      <span class="text-[9px] text-slate-500 font-mono tracking-[2px] font-bold">ACTIONS</span>
    </div>

    <!-- Action list -->
    <div ref="scrollContainer" class="flex-1 overflow-y-auto overflow-x-hidden px-2 py-1.5 space-y-2"
         style="scrollbar-width: thin; scrollbar-color: #1e293b transparent;">
      <div v-for="group in actionGroups" :key="group.street">
        <!-- Street header -->
        <div class="flex items-center gap-1.5 px-1 py-1">
          <div class="w-1.5 h-1.5 rounded-full" :style="{ backgroundColor: group.color }" />
          <span class="text-[8px] font-bold font-mono tracking-wider"
                :style="{ color: group.color }">{{ group.street }}</span>
        </div>

        <!-- Actions -->
        <button v-for="act in group.actions" :key="act.index"
                :data-active="act.index === currentIndex"
                @click="emit('goto', act.index)"
                class="w-full text-left px-2 py-1 rounded text-[9px] font-mono leading-tight transition-all duration-150"
                :class="act.index === currentIndex
                  ? 'bg-slate-800 text-white'
                  : 'text-slate-500 hover:text-slate-300 hover:bg-slate-900/50'">
          <span class="inline-block w-1.5 h-1.5 rounded-full mr-1.5 align-middle"
                :style="{ backgroundColor: moveColor(act.move) }" />
          {{ formatMove(act) }}
        </button>
      </div>
    </div>
  </div>
</template>
