<script setup>
import { computed } from 'vue'

const props = defineProps({
  card: { type: String, default: '' },
  faceDown: { type: Boolean, default: false },
  mini: { type: Boolean, default: false }
})

const w = computed(() => props.mini ? 26 : 38)
const h = computed(() => props.mini ? 36 : 52)

const rank = computed(() => props.card?.[0] || '')
const suit = computed(() => props.card?.[1] || '')

const suitSymbol = computed(() => {
  const map = { h: '\u2665', d: '\u2666', c: '\u2663', s: '\u2660' }
  return map[suit.value] || ''
})

const isRed = computed(() => suit.value === 'h' || suit.value === 'd')

// Unique gradient ID per instance to avoid SVG id collision
const gradId = computed(() => `gb-${Math.random().toString(36).slice(2, 8)}`)
</script>

<template>
  <!-- Face up -->
  <g v-if="!faceDown && card">
    <rect x="0" y="0" :width="w" :height="h" rx="3" ry="3"
          fill="#111827" stroke="#374151" stroke-width="0.8" />
    <!-- White inner area -->
    <rect x="1.5" y="1.5" :width="w - 3" :height="h - 3" rx="2" ry="2"
          fill="#f8fafc" />
    <!-- Rank top-left -->
    <text :x="mini ? 3 : 4" :y="mini ? 11 : 14"
          :fill="isRed ? '#dc2626' : '#111827'"
          :font-size="mini ? 9 : 12" font-weight="800" font-family="'Segoe UI', system-ui, sans-serif">
      {{ rank }}
    </text>
    <!-- Suit top-left small -->
    <text :x="mini ? 3 : 4" :y="mini ? 19 : 23"
          :fill="isRed ? '#dc2626' : '#111827'"
          :font-size="mini ? 7 : 9" font-family="serif">
      {{ suitSymbol }}
    </text>
    <!-- Big suit center -->
    <text :x="w / 2" :y="mini ? 28 : 40"
          :fill="isRed ? '#ef4444' : '#1f2937'"
          :font-size="mini ? 14 : 20" text-anchor="middle" font-family="serif">
      {{ suitSymbol }}
    </text>
  </g>

  <!-- Face down -->
  <g v-else-if="faceDown">
    <defs>
      <linearGradient :id="gradId" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stop-color="#1e293b" />
        <stop offset="50%" stop-color="#0f172a" />
        <stop offset="100%" stop-color="#1e293b" />
      </linearGradient>
    </defs>
    <rect x="0" y="0" :width="w" :height="h" rx="3" ry="3"
          :fill="`url(#${gradId})`" stroke="#475569" stroke-width="0.8" />
    <!-- Diamond pattern -->
    <rect x="2.5" y="2.5" :width="w - 5" :height="h - 5" rx="1.5" ry="1.5"
          fill="none" stroke="#22d3ee" stroke-width="0.4" opacity="0.3" />
    <!-- Ghost icon -->
    <text :x="w / 2" :y="h / 2 + (mini ? 3 : 4)"
          fill="rgba(34,211,238,0.25)" :font-size="mini ? 12 : 16" text-anchor="middle">
      👻
    </text>
  </g>
</template>
