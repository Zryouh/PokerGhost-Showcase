<script setup>
import { computed } from 'vue'

const props = defineProps({
  actions: { type: Array, default: () => [] }
})

const STREET_ORDER = ['PREFLOP', 'FLOP', 'TURN', 'RIVER']

const streets = computed(() => {
  const map = {}
  for (const action of props.actions) {
    if (!map[action.street]) map[action.street] = []
    map[action.street].push(action)
  }
  return STREET_ORDER.filter(s => map[s]).map(s => ({ street: s, actions: map[s] }))
})

const getLabel = (move) => {
  switch (move?.toUpperCase()) {
    case 'RAISE':  return 'R'
    case 'BET':    return 'B'
    case 'ALL-IN':
    case 'ALLIN':  return 'A'
    case 'CALL':   return 'C'
    case 'CHECK':  return 'X'
    case 'FOLD':   return 'F'
    default:       return '?'
  }
}

const getVariant = (move) => {
  switch (move?.toUpperCase()) {
    case 'RAISE':
    case 'BET':
    case 'ALL-IN':
    case 'ALLIN':  return 'agg'
    case 'CALL':   return 'call'
    case 'CHECK':  return 'check'
    case 'FOLD':   return 'fold'
    default:       return 'check'
  }
}
</script>

<template>
  <div class="timeline">
    <template v-if="!streets.length">
      <span class="empty">—</span>
    </template>
    <template v-else>
      <template v-for="(group, idx) in streets" :key="group.street">
        <span v-if="idx > 0" class="sep">|</span>
        <span
          v-for="(action, aIdx) in group.actions"
          :key="aIdx"
          class="pill"
          :class="getVariant(action.move)"
          :title="`${group.street}: ${action.move}`"
        >{{ getLabel(action.move) }}</span>
      </template>
    </template>
  </div>
</template>

<style scoped>
.timeline {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 2px;
  min-height: 18px;
}

.empty {
  color: #334155;
  font-size: 10px;
}

.sep {
  color: #334155;
  font-size: 9px;
  margin: 0 1px;
  line-height: 1;
}

.pill {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  font-size: 10px;
  font-weight: 900;
  font-family: 'Courier New', monospace;
  cursor: default;
  transition: transform 0.1s;
  flex-shrink: 0;
}

.pill:hover {
  transform: scale(1.3);
}

/* Agressif : Rouge/Orange néon */
.agg {
  background: rgba(239, 68, 68, 0.15);
  color: #f87171;
  border: 1px solid rgba(239, 68, 68, 0.35);
  text-shadow: 0 0 5px rgba(248, 113, 113, 0.9);
  box-shadow: 0 0 4px rgba(239, 68, 68, 0.2);
}

/* Call : Cyan néon */
.call {
  background: rgba(6, 182, 212, 0.15);
  color: #22d3ee;
  border: 1px solid rgba(6, 182, 212, 0.35);
  text-shadow: 0 0 5px rgba(34, 211, 238, 0.9);
  box-shadow: 0 0 4px rgba(6, 182, 212, 0.2);
}

/* Check : Gris ardoise */
.check {
  background: rgba(100, 116, 139, 0.15);
  color: #64748b;
  border: 1px solid rgba(100, 116, 139, 0.3);
}

/* Fold : Gris foncé */
.fold {
  background: rgba(51, 65, 85, 0.2);
  color: #475569;
  border: 1px solid rgba(51, 65, 85, 0.4);
}
</style>
