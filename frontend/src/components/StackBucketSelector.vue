<template>
  <div class="bg-spectral-surface/50 rounded-xl border border-spectral-border p-2.5">
    <div class="text-[10px] text-slate-500 font-bold uppercase tracking-wider mb-2 px-0.5">Stack Depth</div>
    <div class="flex flex-wrap gap-1.5">
      <button
        v-for="bucket in buckets"
        :key="bucket.label"
        @click="changeBucket(bucket.value)"
        :class="[
          'px-3 py-1.5 rounded-full text-[10px] font-bold uppercase tracking-wide transition-all duration-200 border whitespace-nowrap',
          selectedBucket === bucket.value
            ? 'bg-neon-cyan/20 text-neon-cyan border-neon-cyan shadow-[0_0_10px_rgba(0,212,255,0.3)]'
            : 'bg-spectral-surface text-slate-400 border-spectral-border hover:border-neon-cyan/50 hover:text-slate-200'
        ]"
      >
        {{ bucket.label }}
      </button>
    </div>
  </div>
</template>

<script setup>
import { inject } from 'vue'

const selectedBucket = inject('selectedBucket')
const changeBucket = inject('changeBucket')

const buckets = [
  { label: 'Global',   value: null },
  { label: '20bb+',   value: '20bb+' },
  { label: '16-20bb', value: '16-20bb' },
  { label: '13-16bb', value: '13-16bb' },
  { label: '10-13bb', value: '10-13bb' },
  { label: '8-10bb',  value: '8-10bb' },
  { label: '3-8bb',   value: '3-8bb' }
]
</script>
