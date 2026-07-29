<script setup>
import { computed } from 'vue'
import { BarChart3 } from 'lucide-vue-next'

const props = defineProps({
  villain: { type: Object, required: true },
  context: { type: String, default: 'all' },
  bucket:  { type: [String, null], default: null }
})

// ─── HEATMAP ─────────────────────────────────────────────────────────────────
const HEATMAP = {
  vpip:           (v) => v >= 70 ? 'rgba(0,255,136,0.35)' : v >= 50 ? 'rgba(0,255,136,0.20)' : v <= 15 ? 'rgba(255,215,0,0.20)' : null,
  pfr:            (v) => v >= 30 ? 'rgba(255,0,128,0.25)' : v >= 20 ? 'rgba(255,0,128,0.12)' : null,
  three_bet:      (v) => v >= 15 ? 'rgba(255,0,128,0.30)' : v >= 10 ? 'rgba(255,0,128,0.15)' : null,
  af:             (v) => v >= 4.0 ? 'rgba(184,0,255,0.35)' : v >= 3.0 ? 'rgba(184,0,255,0.20)' : v <= 0.5 ? 'rgba(0,212,255,0.15)' : null,
  cbet:           (v) => v >= 80 ? 'rgba(0,212,255,0.25)' : null,
  fold_cb:        (v) => v >= 70 ? 'rgba(0,212,255,0.30)' : v >= 60 ? 'rgba(0,212,255,0.18)' : null,
  fold_to_cbet:   (v) => v >= 70 ? 'rgba(0,212,255,0.30)' : v >= 60 ? 'rgba(0,212,255,0.18)' : null,
  fold_vs_steal:  (v) => v >= 70 ? 'rgba(0,212,255,0.25)' : null,
  open_shove:     (v) => v >= 30 ? 'rgba(255,0,128,0.30)' : v >= 15 ? 'rgba(255,0,128,0.15)' : null,
  iso_shove:      (v) => v >= 30 ? 'rgba(255,0,128,0.25)' : null,
  xr_flop:        (v) => v >= 20 ? 'rgba(184,0,255,0.30)' : v >= 10 ? 'rgba(184,0,255,0.15)' : null,
  xr_turn:        (v) => v >= 20 ? 'rgba(184,0,255,0.30)' : null,
  xr_river:       (v) => v >= 20 ? 'rgba(184,0,255,0.30)' : null,
  fold_vs_xr_flop:(v) => v >= 70 ? 'rgba(0,212,255,0.30)' : null,
  open_raise:     (v) => v >= 30 ? 'rgba(255,0,128,0.25)' : v >= 15 ? 'rgba(255,0,128,0.12)' : null,
  iso_raise:      (v) => v >= 30 ? 'rgba(255,0,128,0.25)' : null,
  limp_fold:      (v) => v >= 70 ? 'rgba(0,212,255,0.30)' : v >= 50 ? 'rgba(0,212,255,0.18)' : null,
  limp_call:      (v) => v >= 50 ? 'rgba(0,255,136,0.25)' : null,
  limp_reraise:   (v) => v >= 15 ? 'rgba(255,0,128,0.25)' : null,
  limp_reshove:   (v) => v >= 15 ? 'rgba(255,0,128,0.30)' : null,
  iso_then_fold_to_3bet: (v) => v >= 70 ? 'rgba(0,212,255,0.30)' : v >= 50 ? 'rgba(0,212,255,0.18)' : null,
  fold_vs_shove_bb_hu: (v) => v >= 70 ? 'rgba(0,212,255,0.30)' : null,
  fold_vs_open_bb_hu:  (v) => v >= 70 ? 'rgba(0,212,255,0.30)' : null,
  fold_vs_shove:  (v) => v >= 70 ? 'rgba(0,212,255,0.30)' : null,
  fold_vs_open:   (v) => v >= 70 ? 'rgba(0,212,255,0.30)' : null,
  xr_flop_limp:   (v) => v >= 20 ? 'rgba(184,0,255,0.30)' : v >= 10 ? 'rgba(184,0,255,0.15)' : null,
  xr_flop_raise:  (v) => v >= 20 ? 'rgba(184,0,255,0.30)' : v >= 10 ? 'rgba(184,0,255,0.15)' : null,
  cbet_raise_flop:(v) => v >= 80 ? 'rgba(0,212,255,0.25)' : null,
  cbet_limp_flop: (v) => v >= 80 ? 'rgba(0,212,255,0.25)' : null,
}

function cellBg(key, pct) {
  const fn = HEATMAP[key]
  return fn ? fn(pct) : null
}

// ─── COLUMN DEFINITIONS ───────────────────────────────────────────────────────
const GLOBAL_COLS = [
  { key: 'vpip',    label: 'VPIP',  suffix: '%', hdr: 'text-green-400' },
  { key: 'pfr',     label: 'PFR',   suffix: '%', hdr: 'text-red-400' },
  { key: 'limp',    label: 'LIMP',  suffix: '%', hdr: 'text-green-400',   onlyFor: ['BTN','SB'] },
  { key: 'af',      label: 'AF',    suffix: '',  hdr: 'text-red-400' },
  { key: 'cbet',    label: 'CB',    suffix: '%', hdr: 'text-blue-400' },
  { key: 'fold_cb', label: 'F.CB',  suffix: '%', hdr: 'text-blue-400' },
]

// ─── HU TILE GROUPS ──────────────────────────────────────────────────────────
const HU_GROUPS = [
  {
    title: 'Core',
    color: 'text-slate-400',
    positions: ['BTN', 'BB'],
    cols: [
      { key: 'vpip', label: 'VPIP', suffix: '%', hdr: 'text-green-400' },
      { key: 'pfr',  label: 'PFR',  suffix: '%', hdr: 'text-red-400' },
      { key: 'af',   label: 'AF',   suffix: '',  hdr: 'text-red-400' },
    ]
  },
  {
    title: 'SB Action',
    color: 'text-green-400',
    positions: ['BTN'],
    cols: [
      { key: 'limp',        label: 'LIMP', suffix: '%', hdr: 'text-green-400' },
      { key: 'cbet',        label: 'CB',   suffix: '%', hdr: 'text-blue-400' },
      { key: 'fold_to_cbet',label: 'F.CB', suffix: '%', hdr: 'text-blue-400' },
    ]
  },
  {
    title: 'BB Defense',
    color: 'text-orange-400',
    positions: ['BB'],
    cols: [
      { key: 'three_bet',     label: '3-BET', suffix: '%', hdr: 'text-neon-pink' },
      { key: 'fold_vs_steal', label: 'F.STL', suffix: '%', hdr: 'text-neon-cyan' },
      { key: 'fold_vs_shove', label: 'F/S',   suffix: '%', hdr: 'text-neon-cyan' },
      { key: 'fold_vs_open',  label: 'F/O',   suffix: '%', hdr: 'text-neon-cyan' },
    ]
  },
  {
    title: 'C-Bet',
    color: 'text-blue-400',
    positions: ['BTN', 'BB'],
    cols: [
      { key: 'cbet',        label: 'CB',   suffix: '%', hdr: 'text-blue-400' },
      { key: 'fold_to_cbet',label: 'F.CB', suffix: '%', hdr: 'text-blue-400' },
    ]
  },
]

// ─── BUCKET TILE GROUPS ──────────────────────────────────────────────────────
const BUCKET_GROUPS = [
  {
    title: 'Core',
    color: 'text-slate-400',
    cols: [
      { key: 'vpip',         label: 'VPIP',  suffix: '%', hdr: 'text-green-400' },
      { key: 'pfr',          label: 'PFR',   suffix: '%', hdr: 'text-red-400' },
      { key: 'three_bet',    label: '3-BET', suffix: '%', hdr: 'text-neon-pink' },
      { key: 'af',           label: 'AF',    suffix: '',  hdr: 'text-red-400' },
    ]
  },
  {
    title: 'Open / Iso',
    color: 'text-neon-pink',
    cols: [
      { key: 'open_raise',   label: 'O.R',   suffix: '%', hdr: 'text-neon-pink' },
      { key: 'open_shove',   label: 'O.SH',  suffix: '%', hdr: 'text-neon-pink' },
      { key: 'iso_raise',    label: 'I.R',    suffix: '%', hdr: 'text-neon-pink' },
      { key: 'iso_shove',    label: 'I.SH',   suffix: '%', hdr: 'text-neon-pink' },
    ]
  },
  {
    title: 'Limp',
    color: 'text-green-400',
    cols: [
      { key: 'limp_fold',    label: 'LF',    suffix: '%', hdr: 'text-green-400' },
      { key: 'limp_call',    label: 'LC',    suffix: '%', hdr: 'text-green-400' },
      { key: 'limp_reraise', label: 'LR',    suffix: '%', hdr: 'text-green-400' },
      { key: 'limp_reshove', label: 'L.SH',  suffix: '%', hdr: 'text-green-400' },
    ]
  },
  {
    title: 'C-Bet',
    color: 'text-blue-400',
    cols: [
      { key: 'cbet',            label: 'CB',   suffix: '%', hdr: 'text-blue-400' },
      { key: 'fold_to_cbet',    label: 'F.CB', suffix: '%', hdr: 'text-blue-400' },
      { key: 'cbet_raise_flop', label: 'CB.R', suffix: '%', hdr: 'text-blue-400' },
      { key: 'cbet_limp_flop',  label: 'CB.L', suffix: '%', hdr: 'text-blue-400' },
    ]
  },
  {
    title: 'Check-Raise',
    color: 'text-neon-purple',
    cols: [
      { key: 'xr_flop',       label: 'XR.F',  suffix: '%', hdr: 'text-neon-purple' },
      { key: 'xr_turn',       label: 'XR.T',  suffix: '%', hdr: 'text-neon-purple' },
      { key: 'xr_river',      label: 'XR.R',  suffix: '%', hdr: 'text-neon-purple' },
      { key: 'xr_flop_limp',  label: 'XR.FL', suffix: '%', hdr: 'text-neon-purple' },
      { key: 'xr_flop_raise', label: 'XR.FR', suffix: '%', hdr: 'text-neon-purple' },
    ]
  },
  {
    title: 'Fold vs',
    color: 'text-neon-cyan',
    cols: [
      { key: 'iso_then_fold_to_3bet', label: 'I&F',    suffix: '%', hdr: 'text-neon-cyan' },
      { key: 'fold_vs_shove_bb_hu',   label: 'F/S',    suffix: '%', hdr: 'text-neon-cyan' },
      { key: 'fold_vs_open_bb_hu',    label: 'F/O',    suffix: '%', hdr: 'text-neon-cyan' },
      { key: 'fold_vs_xr_flop',      label: 'F.XR.F', suffix: '%', hdr: 'text-neon-cyan' },
      { key: 'fold_vs_xr_turn',      label: 'F.XR.T', suffix: '%', hdr: 'text-neon-cyan' },
      { key: 'fold_vs_xr_river',     label: 'F.XR.R', suffix: '%', hdr: 'text-neon-cyan' },
    ]
  },
]

// ─── MODE ─────────────────────────────────────────────────────────────────────
const mode = computed(() => {
  if (props.bucket !== null) return 'bucket'
  if (props.context === 'hu')  return 'hu'
  return 'global'
})

const columns = computed(() => GLOBAL_COLS)

// ─── ROWS BUILDER ─────────────────────────────────────────────────────────────
const rows = computed(() => {
  const v = props.villain

  if (mode.value === 'global') {
    if (!v?.pos_btn) return []
    const total = {
      vpip:     v.vpip,
      pfr:      v.pfr,
      limp:     null,
      af:       v.af,
      cbet:     v.cbet,
      fold_cb:  v.fold_to_cbet,
    }
    return [
      { label: 'BTN', color: 'text-green-400',  bg: 'bg-green-500/10',  data: v.pos_btn },
      { label: 'SB',  color: 'text-purple-400', bg: 'bg-purple-500/10', data: v.pos_sb  },
      { label: 'BB',  color: 'text-orange-400', bg: 'bg-orange-500/10', data: v.pos_bb  },
      { label: 'TOT', color: 'text-neon-cyan',  bg: 'bg-cyan-500/10',   data: total     },
    ]
  }

  if (mode.value === 'hu') {
    const hu = v?.stats_hu
    if (!hu?.btn) return []
    return [{ label: 'HU', data: { btn: hu.btn, bb: hu.bb } }]
  }

  // Bucket mode — single aggregated row
  let data = {}
  if (props.context === 'hu') {
    data = v?.stats_hu || {}
  } else if (props.context === '3m') {
    data = v?.stats_3m || {}
  } else {
    data = v || {}
  }
  return [{ label: '', data }]
})

// ─── CELL VALUE ───────────────────────────────────────────────────────────────
function cellVal(row, col) {
  if (col.onlyFor && !col.onlyFor.includes(row.label)) return null
  const v = row.data?.[col.key]
  if (v === null || v === undefined) return null
  if (typeof v === 'object' && 'pct' in v) return v
  return null
}

function tileVal(data, key) {
  const v = data?.[key]
  if (v === null || v === undefined) return null
  if (typeof v === 'object' && 'pct' in v) return v
  return null
}

const isVisible = computed(() => rows.value.length > 0)

// ─── GRID TEMPLATE (for table modes only) ────────────────────────────────────
const gridTemplate = computed(() => {
  const n = columns.value.length
  return `48px repeat(${n}, minmax(0, 1fr))`
})

// ─── SUBTITLE ────────────────────────────────────────────────────────────────
const subtitle = computed(() => {
  if (mode.value === 'hu')     return 'HU · SB vs BB'
  if (mode.value === 'bucket') return `${props.bucket} · ${props.context.toUpperCase()}`
  return 'BTN / SB / BB / TOT'
})

// ─── TILE DATA (flat for tile access) ────────────────────────────────────────
const bucketData = computed(() => {
  if (mode.value !== 'bucket' || rows.value.length === 0) return {}
  return rows.value[0].data
})

const huData = computed(() => {
  if (mode.value !== 'hu' || rows.value.length === 0) return { btn: {}, bb: {} }
  return rows.value[0].data
})

const HU_POS_META = {
  BTN: { color: 'text-green-400',  bg: 'bg-green-500/10',  label: 'SB' },
  BB:  { color: 'text-orange-400', bg: 'bg-orange-500/10', label: 'BB' },
}
</script>

<template>
  <div v-if="isVisible" class="bg-slate-800/50 p-3 rounded-xl border border-slate-700 animate-fade-in-up">

    <!-- Header -->
    <div class="flex items-center justify-between mb-2">
      <div class="flex items-center gap-1.5">
        <BarChart3 :size="12" class="text-slate-500 flex-shrink-0" />
        <span class="text-[9px] font-black uppercase tracking-widest text-slate-400">Reports</span>
      </div>
      <span class="text-[9px] font-mono text-slate-600">{{ subtitle }}</span>
    </div>

    <!-- ═══ TABLE MODE (global) ═══ -->
    <div v-if="mode === 'global'">
      <div
        class="grid gap-[2px]"
        :style="{ gridTemplateColumns: gridTemplate }"
      >

        <!-- Header row -->
        <div></div>
        <div
          v-for="col in columns" :key="'h-' + col.key"
          class="text-center pb-1"
        >
          <span :class="['text-[9px] font-black uppercase tracking-wide leading-none', col.hdr]">
            {{ col.label }}
          </span>
        </div>

        <!-- Data rows -->
        <template v-for="row in rows" :key="row.label">

          <!-- Position label -->
          <div
            class="flex items-center justify-center rounded-md py-2"
            :class="row.bg"
          >
            <span :class="['text-[10px] font-black uppercase', row.color]">{{ row.label }}</span>
          </div>

          <!-- Stat cells -->
          <template v-for="col in columns" :key="row.label + '-' + col.key">
            <div
              v-if="cellVal(row, col)"
              class="rounded-md py-2 text-center cursor-default"
              :style="{ background: cellBg(col.key, cellVal(row, col).pct) || 'rgba(15,23,42,0.6)' }"
              :title="cellVal(row, col).raw"
            >
              <span class="text-base font-black text-white leading-none">{{ cellVal(row, col).pct }}</span><span class="text-[10px] font-bold text-white/70">{{ col.suffix }}</span>
            </div>
            <div
              v-else
              class="rounded-md py-2 text-center"
              style="background: rgba(15,23,42,0.3)"
            >
              <span class="text-base font-black text-slate-700 leading-none">—</span>
            </div>
          </template>
        </template>

      </div>
    </div>

    <!-- ═══ TILE MODE (hu) ═══ -->
    <div v-else-if="mode === 'hu'" class="space-y-2">

      <template v-for="group in HU_GROUPS" :key="group.title">
        <!-- Group title -->
        <div class="flex items-center gap-1.5 mt-1 first:mt-0">
          <span :class="['text-[8px] font-black uppercase tracking-widest', group.color]">{{ group.title }}</span>
          <div class="flex-1 border-t border-slate-700/50"></div>
        </div>

        <!-- Position rows within group -->
        <template v-for="pos in group.positions" :key="group.title + '-' + pos">
          <div class="flex items-start gap-1">
            <!-- Position badge -->
            <div
              class="flex items-center justify-center rounded-md px-1.5 py-3 shrink-0"
              :class="HU_POS_META[pos].bg"
            >
              <span :class="['text-[9px] font-black uppercase', HU_POS_META[pos].color]">{{ HU_POS_META[pos].label }}</span>
            </div>

            <!-- Tiles -->
            <div class="grid gap-1 flex-1" :style="{ gridTemplateColumns: `repeat(${group.cols.length}, minmax(0, 1fr))` }">
              <template v-for="col in group.cols" :key="col.key">
                <div
                  v-if="tileVal(huData[pos.toLowerCase()], col.key)"
                  class="rounded-lg px-1 py-1.5 text-center cursor-default"
                  :style="{ background: cellBg(col.key, tileVal(huData[pos.toLowerCase()], col.key).pct) || 'rgba(15,23,42,0.6)' }"
                  :title="tileVal(huData[pos.toLowerCase()], col.key).raw"
                >
                  <div :class="['text-[8px] font-bold uppercase tracking-wide leading-none mb-0.5', col.hdr]">{{ col.label }}</div>
                  <div class="text-sm font-black text-white leading-none">
                    {{ tileVal(huData[pos.toLowerCase()], col.key).pct }}<span class="text-[9px] font-bold text-white/60">{{ col.suffix }}</span>
                  </div>
                </div>
                <div
                  v-else
                  class="rounded-lg px-1 py-1.5 text-center"
                  style="background: rgba(15,23,42,0.3)"
                >
                  <div :class="['text-[8px] font-bold uppercase tracking-wide leading-none mb-0.5', col.hdr]">{{ col.label }}</div>
                  <div class="text-sm font-black text-slate-700 leading-none">—</div>
                </div>
              </template>
            </div>
          </div>
        </template>
      </template>

    </div>

    <!-- ═══ TILE MODE (bucket) ═══ -->
    <div v-else-if="mode === 'bucket'" class="space-y-2">

      <template v-for="group in BUCKET_GROUPS" :key="group.title">
        <!-- Group title -->
        <div class="flex items-center gap-1.5 mt-1 first:mt-0">
          <span :class="['text-[8px] font-black uppercase tracking-widest', group.color]">{{ group.title }}</span>
          <div class="flex-1 border-t border-slate-700/50"></div>
        </div>

        <!-- Tiles grid -->
        <div class="grid grid-cols-4 gap-1">
          <template v-for="col in group.cols" :key="col.key">
            <div
              v-if="tileVal(bucketData, col.key)"
              class="rounded-lg px-1 py-1.5 text-center cursor-default"
              :style="{ background: cellBg(col.key, tileVal(bucketData, col.key).pct) || 'rgba(15,23,42,0.6)' }"
              :title="tileVal(bucketData, col.key).raw"
            >
              <div :class="['text-[8px] font-bold uppercase tracking-wide leading-none mb-0.5', col.hdr]">{{ col.label }}</div>
              <div class="text-sm font-black text-white leading-none">
                {{ tileVal(bucketData, col.key).pct }}<span class="text-[9px] font-bold text-white/60">{{ col.suffix }}</span>
              </div>
            </div>
            <div
              v-else
              class="rounded-lg px-1 py-1.5 text-center"
              style="background: rgba(15,23,42,0.3)"
            >
              <div :class="['text-[8px] font-bold uppercase tracking-wide leading-none mb-0.5', col.hdr]">{{ col.label }}</div>
              <div class="text-sm font-black text-slate-700 leading-none">—</div>
            </div>
          </template>
        </div>
      </template>

    </div>

  </div>
</template>
