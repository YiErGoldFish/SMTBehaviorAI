<template>
  <div class="statistics">
    <div class="toolbar">
      <div class="toolbar-left">
        <el-date-picker v-model="dateRange" type="daterange" range-separator="-" start-placeholder="开始" end-placeholder="结束" value-format="YYYY-MM-DD" @change="onFilterChange" size="small" style="width: 260px" />
        <el-select v-model="selectedSites" multiple collapse-tags collapse-tags-tooltip placeholder="选择站点" @change="onFilterChange" size="small" style="width: 220px">
          <el-option v-for="g in siteGroupsList" :key="g.siteType" :label="g.displayName" :value="g.siteType" />
        </el-select>
        <el-radio-group v-model="timeGroup" @change="onFilterChange" size="small">
          <el-radio-button value="day">按日</el-radio-button>
          <el-radio-button value="week">按周</el-radio-button>
          <el-radio-button value="month">按月</el-radio-button>
        </el-radio-group>
        <el-button @click="onFilterChange" :loading="loading" size="small" circle><el-icon><Refresh /></el-icon></el-button>
      </div>
    </div>

    <div class="kpi-row">
      <div class="kpi-card"><div class="kpi-label">总作业</div><div class="kpi-value">{{ kpiTotal }}</div></div>
      <div class="kpi-card"><div class="kpi-label">总异常</div><div class="kpi-value text-danger">{{ kpiError }}</div></div>
      <div class="kpi-card"><div class="kpi-label">平均NG率</div><div class="kpi-value" :class="kpiNgClass">{{ kpiNgRate }}%</div></div>
      <div class="kpi-card"><div class="kpi-label">异常天数</div><div class="kpi-value">{{ anomalyDays }}</div></div>
    </div>

    <div class="chart-row">
      <div class="chart-panel">
        <h3 class="panel-title">各站点NG率趋势对比</h3>
        <div ref="ngTrendRef" class="chart-box"></div>
      </div>
    </div>

    <div class="chart-row two-col">
      <div class="chart-panel">
        <h3 class="panel-title">白晚班NG率对比</h3>
        <div ref="shiftCompareRef" class="chart-box"></div>
      </div>
      <div class="chart-panel">
        <h3 class="panel-title">作业量分布</h3>
        <div ref="volumeRef" class="chart-box"></div>
      </div>
    </div>

    <div class="data-section">
      <h3 class="panel-title">详细数据</h3>
      <el-table :data="summaryTableData" stripe size="small" :max-height="320">
        <el-table-column prop="period" label="时间" width="120" fixed />
        <el-table-column label="白班" align="center">
          <el-table-column prop="dayTotal" label="作业" width="70" />
          <el-table-column prop="dayError" label="异常" width="70" />
          <el-table-column label="NG率" width="80">
            <template #default="{ row }"><span :class="ngClass(row.dayNg)">{{ row.dayNg }}%</span></template>
          </el-table-column>
        </el-table-column>
        <el-table-column label="晚班" align="center">
          <el-table-column prop="nightTotal" label="作业" width="70" />
          <el-table-column prop="nightError" label="异常" width="70" />
          <el-table-column label="NG率" width="80">
            <template #default="{ row }"><span :class="ngClass(row.nightNg)">{{ row.nightNg }}%</span></template>
          </el-table-column>
        </el-table-column>
        <el-table-column label="合计" align="center">
          <el-table-column prop="sumTotal" label="作业" width="70" />
          <el-table-column prop="sumError" label="异常" width="70" />
          <el-table-column label="NG率" width="80">
            <template #default="{ row }"><span :class="ngClass(row.sumNg)">{{ row.sumNg }}%</span></template>
          </el-table-column>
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
const dateRange = ref([dayjs().subtract(30, 'day').format('YYYY-MM-DD'), dayjs().format('YYYY-MM-DD')])
const selectedSites = ref([])
const timeGroup = ref('day')
const loading = ref(false)

const ngTrendRef = ref(null)
const shiftCompareRef = ref(null)
const volumeRef = ref(null)
let ngTrendChart = null, shiftCompareChart = null, volumeChart = null

const siteGroupsList = computed(() => store.siteGroups.groups || [])
const shiftStats = computed(() => store.shiftStats)
const comparisonData = computed(() => store.siteComparison)

const kpiTotal = computed(() => {
  const d = shiftStats.value
  return [...(d.dayShift?.total || []), ...(d.nightShift?.total || [])].reduce((s, v) => s + v, 0)
})
const kpiError = computed(() => {
  const d = shiftStats.value
  return [...(d.dayShift?.error || []), ...(d.nightShift?.error || [])].reduce((s, v) => s + v, 0)
})
const kpiNgRate = computed(() => kpiTotal.value > 0 ? (kpiError.value / kpiTotal.value * 100).toFixed(2) : '0.00')
const kpiNgClass = computed(() => {
  const v = parseFloat(kpiNgRate.value)
  return v > 5 ? 'text-danger' : v > 2 ? 'text-warn' : 'text-safe'
})
const anomalyDays = computed(() => (store.trendAnalysis.anomalies || []).length)

const summaryTableData = computed(() => {
  const data = shiftStats.value
  if (!data.periods || data.periods.length === 0) return []
  return data.periods.map((p, i) => {
    const dT = data.dayShift.total[i] || 0
    const dE = data.dayShift.error[i] || 0
    const nT = data.nightShift.total[i] || 0
    const nE = data.nightShift.error[i] || 0
    return {
      period: p,
      dayTotal: dT, dayError: dE, dayNg: dT > 0 ? (dE / dT * 100).toFixed(1) : '0.0',
      nightTotal: nT, nightError: nE, nightNg: nT > 0 ? (nE / nT * 100).toFixed(1) : '0.0',
      sumTotal: dT + nT, sumError: dE + nE,
      sumNg: (dT + nT) > 0 ? ((dE + nE) / (dT + nT) * 100).toFixed(1) : '0.0'
    }
  })
})

function ngClass(val) {
  const v = parseFloat(val)
  if (v >= 5) return 'text-danger'
  if (v >= 2) return 'text-warn'
  return 'text-safe'
}

async function onFilterChange() {
  loading.value = true
  try {
    const groups = store.siteGroups.groups || []
    const siteIndices = []
    for (const siteType of selectedSites.value) {
      const group = groups.find(g => g.siteType === siteType)
      if (group) for (const sheet of group.sheets) { if (sheet.id && !siteIndices.includes(sheet.id)) siteIndices.push(sheet.id) }
    }
    await Promise.all([
      store.fetchShiftStats({ start: dateRange.value?.[0], end: dateRange.value?.[1], sites: siteIndices.join(','), group: timeGroup.value }),
      store.fetchSiteComparison({ start: dateRange.value?.[0], end: dateRange.value?.[1] }),
      store.fetchTrendAnalysis({ start: dateRange.value?.[0], end: dateRange.value?.[1], sites: siteIndices.join(',') })
    ])
  } finally { loading.value = false }
  await nextTick()
  renderCharts()
}

function renderCharts() {
  renderNgTrendChart()
  renderShiftCompareChart()
  renderVolumeChart()
}

function renderNgTrendChart() {
  if (!ngTrendRef.value) return
  if (!ngTrendChart) ngTrendChart = echarts.init(ngTrendRef.value)
  const sites = comparisonData.value.sites || []
  const allDates = [...new Set(sites.flatMap(s => s.dailyDates || []))].sort()
  const colors = ['#409EFF', '#67C23A', '#E6A23C', '#F56C6C', '#909399']
  ngTrendChart.setOption({
    tooltip: { trigger: 'axis' },
    legend: { data: sites.map(s => s.name), bottom: 0, textStyle: { fontSize: 10 } },
    grid: { left: 50, right: 16, top: 16, bottom: 36 },
    xAxis: { type: 'category', data: allDates.map(d => d.slice(5)), axisLabel: { rotate: 45, fontSize: 10 }, axisTick: { show: false } },
    yAxis: { type: 'value', axisLabel: { formatter: '{value}%', fontSize: 10 }, splitLine: { lineStyle: { type: 'dashed', color: '#eee' } } },
    series: sites.map((s, i) => {
      const dateMap = {}
      ;(s.dailyDates || []).forEach((d, j) => { dateMap[d] = (s.dailyNgRates || [])[j] })
      return {
        name: s.name, type: 'line', smooth: true, symbol: 'circle', symbolSize: 4,
        data: allDates.map(d => dateMap[d] ?? null),
        lineStyle: { color: colors[i % colors.length], width: 2 },
        itemStyle: { color: colors[i % colors.length] }
      }
    })
  }, true)
}

function renderShiftCompareChart() {
  if (!shiftCompareRef.value) return
  if (!shiftCompareChart) shiftCompareChart = echarts.init(shiftCompareRef.value)
  const data = shiftStats.value
  shiftCompareChart.setOption({
    tooltip: { trigger: 'axis' },
    legend: { data: ['白班NG率', '晚班NG率'], bottom: 0, textStyle: { fontSize: 11 } },
    grid: { left: 50, right: 16, top: 16, bottom: 36 },
    xAxis: { type: 'category', data: data.periods || [], axisLabel: { rotate: 45, fontSize: 10 }, axisTick: { show: false } },
    yAxis: { type: 'value', axisLabel: { formatter: '{value}%', fontSize: 10 }, splitLine: { lineStyle: { type: 'dashed', color: '#eee' } } },
    series: [
      { name: '白班NG率', type: 'bar', data: data.dayShift?.ngRate || [], itemStyle: { color: '#F5A623', borderRadius: [3, 3, 0, 0] }, barMaxWidth: 28 },
      { name: '晚班NG率', type: 'bar', data: data.nightShift?.ngRate || [], itemStyle: { color: '#7B68EE', borderRadius: [3, 3, 0, 0] }, barMaxWidth: 28 }
    ]
  }, true)
}

function renderVolumeChart() {
  if (!volumeRef.value) return
  if (!volumeChart) volumeChart = echarts.init(volumeRef.value)
  const data = shiftStats.value
  volumeChart.setOption({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    legend: { data: ['白班作业', '白班异常', '晚班作业', '晚班异常'], bottom: 0, textStyle: { fontSize: 10 } },
    grid: { left: 50, right: 16, top: 16, bottom: 36 },
    xAxis: { type: 'category', data: data.periods || [], axisLabel: { rotate: 45, fontSize: 10 }, axisTick: { show: false } },
    yAxis: { type: 'value', axisLabel: { fontSize: 10 }, splitLine: { lineStyle: { type: 'dashed', color: '#eee' } } },
    series: [
      { name: '白班作业', type: 'bar', stack: 'day', data: data.dayShift?.total || [], itemStyle: { color: '#F5A623' }, barMaxWidth: 32 },
      { name: '白班异常', type: 'bar', stack: 'day', data: data.dayShift?.error || [], itemStyle: { color: '#E8544E' }, barMaxWidth: 32 },
      { name: '晚班作业', type: 'bar', stack: 'night', data: data.nightShift?.total || [], itemStyle: { color: '#7B68EE' }, barMaxWidth: 32 },
      { name: '晚班异常', type: 'bar', stack: 'night', data: data.nightShift?.error || [], itemStyle: { color: '#C0A0FF' }, barMaxWidth: 32 }
    ]
  }, true)
}

function handleResize() { ngTrendChart?.resize(); shiftCompareChart?.resize(); volumeChart?.resize() }

onMounted(async () => {
  await store.fetchSiteGroups()
  const groups = store.siteGroups.groups || []
  if (selectedSites.value.length === 0) selectedSites.value = groups.map(g => g.siteType)
  await onFilterChange()
  window.addEventListener('resize', handleResize)
})
onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  ngTrendChart?.dispose(); shiftCompareChart?.dispose(); volumeChart?.dispose()
})
</script>

<style scoped>
.statistics { max-width: 1360px; margin: 0 auto; }
.toolbar { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; padding: 10px 16px; background: #fff; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.06); }
.toolbar-left { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.kpi-row { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 12px; }
.kpi-card { padding: 14px 18px; border-radius: 8px; background: #fff; box-shadow: 0 1px 3px rgba(0,0,0,0.06); text-align: center; }
.kpi-label { font-size: 12px; color: #999; margin-bottom: 4px; }
.kpi-value { font-size: 28px; font-weight: 700; color: #333; }
.chart-row { margin-bottom: 12px; }
.two-col { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.chart-panel { background: #fff; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.06); padding: 12px 16px; }
.panel-title { font-size: 13px; font-weight: 600; color: #333; margin: 0 0 8px 0; }
.chart-box { width: 100%; height: 300px; }
.data-section { background: #fff; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.06); padding: 12px 16px; }
.text-safe { color: #67C23A; font-weight: 600; }
.text-warn { color: #E6A23C; font-weight: 600; }
.text-danger { color: #F56C6C; font-weight: 600; }
</style>
