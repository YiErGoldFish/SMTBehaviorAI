<template>
  <div class="dashboard">
    <div class="toolbar">
      <div class="toolbar-left">
        <el-radio-group v-model="viewMode" @change="onViewModeChange" size="small">
          <el-radio-button value="merged">合并站点</el-radio-button>
          <el-radio-button value="single">单独站点</el-radio-button>
        </el-radio-group>
        <el-radio-group v-model="timeGroup" @change="onFilterChange" size="small">
          <el-radio-button value="day">按日</el-radio-button>
          <el-radio-button value="week">按周</el-radio-button>
          <el-radio-button value="month">按月</el-radio-button>
        </el-radio-group>
        <el-date-picker
          v-model="dateRange"
          type="daterange"
          range-separator="-"
          start-placeholder="开始"
          end-placeholder="结束"
          value-format="YYYY-MM-DD"
          @change="onFilterChange"
          size="small"
          style="width: 260px"
        />
        <el-select
          v-if="viewMode === 'merged'"
          v-model="selectedSiteTypes"
          multiple
          collapse-tags
          collapse-tags-tooltip
          placeholder="选择站点类型"
          @change="onFilterChange"
          size="small"
          style="width: 220px"
        >
          <el-option
            v-for="g in siteGroupsList"
            :key="g.siteType"
            :label="g.displayName"
            :value="g.siteType"
          />
        </el-select>
        <el-select
          v-if="viewMode === 'single'"
          v-model="selectedSheet"
          placeholder="选择站点"
          @change="onFilterChange"
          size="small"
          style="width: 220px"
        >
          <el-option-group
            v-for="g in siteGroupsList"
            :key="g.siteType"
            :label="g.displayName"
          >
            <el-option
              v-for="s in g.sheets"
              :key="s.sheetName"
              :label="s.displayName"
              :value="s.sheetName"
            />
          </el-option-group>
        </el-select>
      </div>
      <div class="toolbar-right">
        <span v-if="lastUpdate" class="update-time">{{ lastUpdate }}</span>
        <el-button @click="onFilterChange" :loading="chartLoading" size="small" circle>
          <el-icon><Refresh /></el-icon>
        </el-button>
      </div>
    </div>

    <div class="kpi-row">
      <div class="kpi-card kpi-day">
        <div class="kpi-shift-label">白班良率</div>
        <div class="kpi-yield">{{ dayYield }}%</div>
        <div class="kpi-detail">作业 {{ dayTotal }} · 异常 {{ dayError }}</div>
      </div>
      <div class="kpi-card kpi-night">
        <div class="kpi-shift-label">晚班良率</div>
        <div class="kpi-yield">{{ nightYield }}%</div>
        <div class="kpi-detail">作业 {{ nightTotal }} · 异常 {{ nightError }}</div>
      </div>
      <div class="kpi-card kpi-diff">
        <div class="kpi-shift-label">班次差异</div>
        <div class="kpi-yield" :class="diffClass">{{ diffDisplay }}</div>
        <div class="kpi-detail">{{ diffInsight }}</div>
      </div>
      <div class="kpi-card kpi-total">
        <div class="kpi-shift-label">综合良率</div>
        <div class="kpi-yield" :class="totalYieldClass">{{ totalYield }}%</div>
        <div class="kpi-detail">总作业 {{ grandTotal }}</div>
      </div>
    </div>

    <div class="chart-row">
      <div class="chart-panel main-chart">
        <div ref="yieldChartRef" class="chart-box"></div>
      </div>
      <div class="chart-panel side-chart">
        <div ref="siteNgRef" class="chart-box"></div>
      </div>
    </div>

    <div class="data-table">
      <el-table :data="summaryTableData" stripe size="small" :max-height="300">
        <el-table-column prop="period" label="时间" width="110" fixed />
        <el-table-column label="白班" align="center">
          <el-table-column prop="dayTotal" label="作业" width="65" />
          <el-table-column prop="dayError" label="异常" width="65" />
          <el-table-column label="良率" width="80">
            <template #default="{ row }">
              <span :class="yieldClass(row.dayYield)">{{ row.dayYield }}%</span>
            </template>
          </el-table-column>
        </el-table-column>
        <el-table-column label="晚班" align="center">
          <el-table-column prop="nightTotal" label="作业" width="65" />
          <el-table-column prop="nightError" label="异常" width="65" />
          <el-table-column label="良率" width="80">
            <template #default="{ row }">
              <span :class="yieldClass(row.nightYield)">{{ row.nightYield }}%</span>
            </template>
          </el-table-column>
        </el-table-column>
        <el-table-column label="差异" width="70">
          <template #default="{ row }">
            <span :class="row.diff > 0 ? 'text-safe' : row.diff < -0.5 ? 'text-danger' : 'text-normal'">
              {{ row.diff > 0 ? '+' : '' }}{{ row.diff }}%
            </span>
          </template>
        </el-table-column>
      </el-table>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, nextTick } from 'vue'
import { useDataStore } from '@/stores/data'
import * as echarts from 'echarts'
import { Refresh } from '@element-plus/icons-vue'
import dayjs from 'dayjs'

const store = useDataStore()

const viewMode = ref('merged')
const timeGroup = ref('day')
const dateRange = ref([dayjs().subtract(30, 'day').format('YYYY-MM-DD'), dayjs().format('YYYY-MM-DD')])
const selectedSiteTypes = ref([])
const selectedSheet = ref('')
const chartLoading = ref(false)

const yieldChartRef = ref(null)
const siteNgRef = ref(null)
let yieldChart = null, siteNgChart = null

const lastUpdate = computed(() => store.lastUpdate)
const siteGroupsList = computed(() => store.siteGroups.groups || [])

const activeData = computed(() => {
  if (viewMode.value === 'single' && store.siteDetail.periods.length > 0) return store.siteDetail
  return store.shiftStats
})

const dayTotal = computed(() => (activeData.value.dayShift?.total || []).reduce((s, v) => s + v, 0))
const dayError = computed(() => (activeData.value.dayShift?.error || []).reduce((s, v) => s + v, 0))
const dayYield = computed(() => dayTotal.value > 0 ? (100 - dayError.value / dayTotal.value * 100).toFixed(1) : '--')
const nightTotal = computed(() => (activeData.value.nightShift?.total || []).reduce((s, v) => s + v, 0))
const nightError = computed(() => (activeData.value.nightShift?.error || []).reduce((s, v) => s + v, 0))
const nightYield = computed(() => nightTotal.value > 0 ? (100 - nightError.value / nightTotal.value * 100).toFixed(1) : '--')
const grandTotal = computed(() => dayTotal.value + nightTotal.value)
const totalYield = computed(() => grandTotal.value > 0 ? (100 - (dayError.value + nightError.value) / grandTotal.value * 100).toFixed(1) : '--')
const totalYieldClass = computed(() => {
  const v = parseFloat(totalYield.value)
  if (isNaN(v)) return ''
  if (v >= 98) return 'text-safe'
  if (v >= 95) return 'text-warn'
  return 'text-danger'
})

const diffValue = computed(() => {
  if (dayYield.value === '--' || nightYield.value === '--') return 0
  return (parseFloat(nightYield.value) - parseFloat(dayYield.value)).toFixed(1)
})
const diffDisplay = computed(() => {
  const v = parseFloat(diffValue.value)
  if (v === 0) return '0%'
  return (v > 0 ? '+' : '') + diffValue.value + '%'
})
const diffClass = computed(() => {
  const v = parseFloat(diffValue.value)
  if (v > 0.5) return 'text-safe'
  if (v < -0.5) return 'text-danger'
  return 'text-normal'
})
const diffInsight = computed(() => {
  const v = parseFloat(diffValue.value)
  if (dayYield.value === '--') return '暂无数据'
  if (Math.abs(v) < 0.5) return '白晚班表现一致'
  if (v > 0) return '晚班良率更高'
  return '晚班良率偏低'
})

const summaryTableData = computed(() => {
  const data = activeData.value
  if (!data.periods || data.periods.length === 0) return []
  return data.periods.map((p, i) => {
    const dT = data.dayShift.total[i] || 0
    const dE = data.dayShift.error[i] || 0
    const nT = data.nightShift.total[i] || 0
    const nE = data.nightShift.error[i] || 0
    const dY = dT > 0 ? (100 - dE / dT * 100).toFixed(1) : '--'
    const nY = nT > 0 ? (100 - nE / nT * 100).toFixed(1) : '--'
    return {
      period: p,
      dayTotal: dT, dayError: dE, dayYield: dY,
      nightTotal: nT, nightError: nE, nightYield: nY,
      diff: dY !== '--' && nY !== '--' ? (parseFloat(nY) - parseFloat(dY)).toFixed(1) : '--'
    }
  })
})

function yieldClass(val) {
  if (val === '--') return 'text-muted'
  const v = parseFloat(val)
  if (v >= 98) return 'text-safe'
  if (v >= 95) return 'text-warn'
  return 'text-danger'
}

async function loadSiteGroups() {
  await store.fetchSiteGroups()
  const groups = store.siteGroups.groups || []
  if (groups.length > 0) {
    if (selectedSiteTypes.value.length === 0) selectedSiteTypes.value = groups.map(g => g.siteType)
    const allSheets = groups.flatMap(g => g.sheets)
    if (!selectedSheet.value && allSheets.length > 0) selectedSheet.value = allSheets[0].sheetName
  }
}

async function onViewModeChange() { await onFilterChange() }

async function onFilterChange() {
  chartLoading.value = true
  try {
    if (viewMode.value === 'merged') {
      const groups = store.siteGroups.groups || []
      const siteIndices = []
      for (const siteType of selectedSiteTypes.value) {
        const group = groups.find(g => g.siteType === siteType)
        if (group) for (const sheet of group.sheets) { if (sheet.id && !siteIndices.includes(sheet.id)) siteIndices.push(sheet.id) }
      }
      await Promise.all([
        store.fetchShiftStats({ start: dateRange.value?.[0], end: dateRange.value?.[1], sites: siteIndices.join(','), group: timeGroup.value }),
        store.fetchSiteComparison({ start: dateRange.value?.[0], end: dateRange.value?.[1] })
      ])
    } else {
      if (selectedSheet.value) {
        await store.fetchSiteDetail({ sheet: selectedSheet.value, start: dateRange.value?.[0], end: dateRange.value?.[1], group: timeGroup.value })
      }
    }
  } finally { chartLoading.value = false }
  await nextTick()
  renderCharts()
}

function renderCharts() {
  renderYieldChart()
  renderSiteNgChart()
}

function renderYieldChart() {
  if (!yieldChartRef.value) return
  if (!yieldChart) yieldChart = echarts.init(yieldChartRef.value)
  const data = activeData.value
  const dayY = (data.dayShift?.ngRate || []).map(v => v != null ? +(100 - v).toFixed(1) : null)
  const nightY = (data.nightShift?.ngRate || []).map(v => v != null ? +(100 - v).toFixed(1) : null)
  const dayT = data.dayShift?.total || []
  const nightT = data.nightShift?.total || []
  yieldChart.setOption({
    tooltip: { trigger: 'axis' },
    legend: { data: ['白班良率', '晚班良率', '白班作业', '晚班作业'], bottom: 0, textStyle: { fontSize: 11 } },
    grid: { left: 55, right: 55, top: 20, bottom: 40 },
    xAxis: {
      type: 'category', data: data.periods || [],
      axisLabel: { rotate: data.group === 'day' ? 45 : 0, fontSize: 10 },
      axisTick: { show: false }, axisLine: { lineStyle: { color: '#ddd' } }
    },
    yAxis: [
      {
        type: 'value', min: v => Math.max(Math.floor(v.min - 2), 0),
        axisLabel: { formatter: '{value}%', fontSize: 10 },
        splitLine: { lineStyle: { type: 'dashed', color: '#eee' } }
      },
      {
        type: 'value',
        axisLabel: { fontSize: 10 },
        splitLine: { show: false }
      }
    ],
    series: [
      {
        name: '白班良率', type: 'line', data: dayY, smooth: true, symbol: 'circle', symbolSize: 5,
        lineStyle: { color: '#F5A623', width: 2.5 },
        itemStyle: { color: '#F5A623', borderColor: '#fff', borderWidth: 1.5 },
        areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: 'rgba(245,166,35,0.18)' }, { offset: 1, color: 'rgba(245,166,35,0.01)' }]) }
      },
      {
        name: '晚班良率', type: 'line', data: nightY, smooth: true, symbol: 'circle', symbolSize: 5,
        lineStyle: { color: '#7B68EE', width: 2.5 },
        itemStyle: { color: '#7B68EE', borderColor: '#fff', borderWidth: 1.5 },
        areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: 'rgba(123,104,238,0.18)' }, { offset: 1, color: 'rgba(123,104,238,0.01)' }]) }
      },
      {
        name: '白班作业', type: 'bar', yAxisIndex: 1, data: dayT,
        itemStyle: { color: 'rgba(245,166,35,0.25)', borderRadius: [2, 2, 0, 0] },
        barMaxWidth: 20, z: -1
      },
      {
        name: '晚班作业', type: 'bar', yAxisIndex: 1, data: nightT,
        itemStyle: { color: 'rgba(123,104,238,0.25)', borderRadius: [2, 2, 0, 0] },
        barMaxWidth: 20, z: -1
      }
    ]
  }, true)
}

function renderSiteNgChart() {
  if (!siteNgRef.value) return
  if (!siteNgChart) siteNgChart = echarts.init(siteNgRef.value)
  const sites = (store.siteComparison.sites || []).slice().sort((a, b) => a.ngRate - b.ngRate)
  siteNgChart.setOption({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, formatter: p => `${p[0].name}<br/>NG率: <b>${p[0].value}%</b>` },
    grid: { left: 110, right: 36, top: 16, bottom: 16 },
    xAxis: { type: 'value', axisLabel: { formatter: '{value}%', fontSize: 10 }, splitLine: { lineStyle: { type: 'dashed', color: '#eee' } } },
    yAxis: { type: 'category', data: sites.map(s => s.name), axisLabel: { fontSize: 11 } },
    series: [{
      type: 'bar',
      data: sites.map(s => ({
        value: s.ngRate,
        itemStyle: { color: s.ngRate > 5 ? '#F56C6C' : s.ngRate > 2 ? '#E6A23C' : '#67C23A', borderRadius: [0, 4, 4, 0] }
      })),
      barMaxWidth: 24,
      label: { show: true, position: 'right', formatter: '{c}%', fontSize: 10, color: '#666' }
    }]
  }, true)
}

function handleResize() { yieldChart?.resize(); siteNgChart?.resize() }

onMounted(async () => {
  await store.fetchAllData()
  await loadSiteGroups()
  await onFilterChange()
  window.addEventListener('resize', handleResize)
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  yieldChart?.dispose()
  siteNgChart?.dispose()
})
</script>

<style scoped>
.dashboard { max-width: 1360px; margin: 0 auto; }
.toolbar { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; padding: 10px 16px; background: #fff; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.06); }
.toolbar-left { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.toolbar-right { display: flex; align-items: center; gap: 8px; }
.update-time { font-size: 11px; color: #999; }
.kpi-row { display: grid; grid-template-columns: 1fr 1fr 1fr 1fr; gap: 12px; margin-bottom: 12px; }
.kpi-card { padding: 14px 18px; border-radius: 8px; background: #fff; box-shadow: 0 1px 3px rgba(0,0,0,0.06); }
.kpi-shift-label { font-size: 12px; color: #999; margin-bottom: 4px; }
.kpi-yield { font-size: 28px; font-weight: 700; line-height: 1.2; }
.kpi-day .kpi-yield { color: #F5A623; }
.kpi-night .kpi-yield { color: #7B68EE; }
.kpi-detail { font-size: 12px; color: #bbb; margin-top: 4px; }
.chart-row { display: grid; grid-template-columns: 3fr 2fr; gap: 12px; margin-bottom: 12px; }
.chart-panel { background: #fff; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.06); padding: 12px 16px; }
.chart-box { width: 100%; height: 320px; }
.data-table { background: #fff; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.06); padding: 12px 16px; }
.text-safe { color: #52C41A; font-weight: 600; }
.text-warn { color: #FAAD14; font-weight: 600; }
.text-danger { color: #F5222D; font-weight: 600; }
.text-normal { color: #666; font-weight: 600; }
.text-muted { color: #ccc; }
</style>
