<script setup>
import { computed } from 'vue'
import VueApexCharts from 'vue3-apexcharts'

const props = defineProps({
  value: {
    type: Number,
    required: true,
    default: 0
  },
  max: {
    type: Number,
    default: 100
  },
  label: {
    type: String,
    required: true
  },
  color: {
    type: String,
    default: '#00ff88' // neon-green
  },
  size: {
    type: Number,
    default: 120
  }
})

// Compute percentage
const percentage = computed(() => {
  return Math.min(Math.round((props.value / props.max) * 100), 100)
})

// ApexCharts configuration for radial gauge
const chartOptions = computed(() => ({
  chart: {
    type: 'radialBar',
    sparkline: { enabled: true }
  },
  plotOptions: {
    radialBar: {
      hollow: {
        size: '65%',
        background: 'rgba(10, 14, 26, 0.8)'
      },
      track: {
        background: 'rgba(30, 36, 53, 0.5)',
        strokeWidth: '100%'
      },
      dataLabels: {
        show: true,
        name: {
          show: false
        },
        value: {
          show: true,
          fontSize: '18px',
          fontWeight: 'bold',
          color: props.color,
          offsetY: 6,
          formatter: function(val) {
            return props.value + (props.max === 100 ? '%' : '')
          }
        }
      }
    }
  },
  fill: {
    type: 'gradient',
    gradient: {
      shade: 'dark',
      type: 'horizontal',
      shadeIntensity: 0.5,
      gradientToColors: [props.color],
      inverseColors: false,
      opacityFrom: 1,
      opacityTo: 0.8,
      stops: [0, 100]
    }
  },
  stroke: {
    lineCap: 'round'
  },
  colors: [props.color]
}))

const series = computed(() => [percentage.value])

// Dynamic glow based on value
const glowIntensity = computed(() => {
  return `0 0 ${Math.max(10, percentage.value / 5)}px ${props.color}`
})
</script>

<template>
  <div class="ghost-arc-container" :style="{ width: size + 'px' }">
    <div class="arc-wrapper" :style="{ boxShadow: glowIntensity }">
      <VueApexCharts
        type="radialBar"
        :options="chartOptions"
        :series="series"
        :height="size"
      />
    </div>
    <div class="arc-label">
      <span class="label-text">{{ label }}</span>
    </div>
  </div>
</template>

<style scoped>
.ghost-arc-container {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
}

.arc-wrapper {
  border-radius: 50%;
  transition: box-shadow 0.3s ease;
}

.arc-wrapper:hover {
  transform: scale(1.05);
  transition: transform 0.2s ease;
}

.arc-label {
  text-align: center;
}

.label-text {
  font-size: 11px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  color: rgba(255, 255, 255, 0.7);
}
</style>
