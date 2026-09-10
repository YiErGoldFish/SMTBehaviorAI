<template>
  <div class="reports">
    <div class="toolbar">
      <div class="toolbar-left">
        <el-date-picker v-model="dateRange" type="daterange" range-separator="-" start-placeholder="开始" end-placeholder="结束" value-format="YYYY-MM-DD" @change="onFilterChange" size="small" style="width: 260px" />
        <el-select v-model="selectedSites" multiple collapse-tags collapse-tags-tooltip placeholder="选择站点" @change="onFilterChange" size="small" style="width: 220px">
          <el-option v-for="g in siteGroupsList" :key="g.siteType" :label="g.displayName" :value="g.siteType" />
        </el-select>
        <el-button @click="onFilterChange" :loading="loading" size="small" circle><el-icon><Refresh /></el-icon></el-button>
      </div>
      <div class="toolbar-right">
        <el-button type="success" size="small" @click="exportExcel" :loading="exporting">
          <el-icon><Download /></el-icon> 导出Excel
        </el-button>
        <el-button type="primary" size="small" @click="exportCSV" :loading="exporting">
          <el-icon><Document /></el-icon> 导出CSV
        </el-button>
      </div>
    </div>

    <div class="report-header">
      <h2>BehaviorAI 数据分析报告</h2>
      <p class="report-meta">统计周期: {{ dateRange?.[0] }} 至 {{ dateRange?.[1] }} | 生成时间: {{ new Date().toLocaleString() }}</p>
    </div>

    <div class="kpi-row">
      <div class="kpi-card"><div class="kpi-label">总作业</div><div class="kpi-value">{{ kpiTotal }}</div></div>
      <div class="kpi-card"><div class="kpi-label">正确数</div><div class="kpi-value text-safe">{{ kpiCorrect }}</div></div>
      <div class="kpi-card"><div class="kpi-label">失败数</div><div class="kpi-value text-danger">{{ kpiError }}</div></div>
      <div class="kpi-card"><div class="kpi-label">综合良率</div><div class="kpi-value" :class="kpiYieldClass">{{ kpiYield }}%</div></div>
    </div>

    <div class="chart-row two-col">
      <div class="chart-panel">
        <h3 class="panel-title">趋势分析</h3>
        <div ref="trendChartRef" class="chart-box"></div>
      </div>
      <div class="chart-panel">
        <h3 class="panel-title">站点良率分布</h3>
        <div ref="pieChartRef" class="chart-box"></div>
      </div>
    </div>

    <div class="data-section">
      <h3 class="panel-title">详细数据表</h3>
      <el-table :data="reportData" stripe size="small" :max-height="400" show-summary>
        <el-table-column prop="date" label="日期" width="110" fixed sortable />
        <el-table-column prop="shift" label="班次" width="70" />
        <el-table-column prop="site" label="站点" width="140" />
        <el-table-column prop="total" label="作业数" width="80" />
        <el-table-column prop="correct" label="正确数" width="80" />
        <el-table-column prop="error" label="失败数" width="80" />
        <el-table-column prop="ngRate" label="NG率" width="80">
          <template #default="{ row }">
            <span :class="row.ngRate > 5 ? 'text-danger' : 'text-safe'">{{ row.ngRate }}%</span>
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
import { Refresh, Download, Document } from '@element-plus/icons-vue'
import dayjs from 'dayjs'
import * as XLSX from 'xlsx'

const store = useDataStore()
const dateRange = ref([dayjs().subtract(30, 'day').format('YYYY-MM-DD'), dayjs().format('YYYY-MM-DD')])
const selectedSites = ref([])
const loading = ref(false)
const exporting = ref(false)
const reportData = ref([])

const trendChartRef = ref(null)
const pieChartRef = ref(null)
let trendChart = null, pieChart = null

const siteGroupsList = computed(() => store.siteGroups.groups || [])
const comparisonData = computed(() => store.siteComparison)

const kpiTotal = computed(() => reportData.value.reduce((s, r) => s + r.total, 0))
const kpiCorrect = computed(() => reportData.value.reduce((s, r) => s + r.correct, 0))
const kpiError = computed(() => reportData.value.reduce((s, r) => s + r.error, 0))
const kpiYield = computed(() => kpiTotal.value > 0 ? ((kpiTotal.value - kpiError.value) / kpiTotal.value * 100).toFixed(1) : '0.0')
const kpiYieldClass = computed(() => parseFloat(kpiYield.value) >= 95 ? 'text-safe' : parseFloat(kpiYield.value) >= 90 ? 'text-warn' : 'text-danger')

async function onFilterChange() {
  loading.value = true
  try {
    const [exportData, _] = await Promise.all([
      store.fetchExportData({ type: 'summary', start: dateRange.value?.[0], end: dateRange.value?.[1] }),
      store.fetchSiteComparison({ start: dateRange.value?.[0], end: dateRange.value?.[1] })
    ])
    if (exportData) reportData.value = exportData
  } finally { loading.value = false }
  await nextTick()
  renderCharts()
}

function renderCharts() {
  renderTrendChart()
  renderPieChart()
}

function renderTrendChart() {
  if (!trendChartRef.value) return
  if (!trendChart) trendChart = echarts.init(trendChartRef.value)
  const dateMap = {}
  reportData.value.forEach(r => {
    if (!dateMap[r.date]) dateMap[r.date] = { total: 0, error: 0 }
    dateMap[r.date].total += r.total
    dateMap[r.date].error += r.error
  })
  const dates = Object.keys(dateMap).sort()
  const yields = dates.map(d => { const s = dateMap[d]; return s.total > 0 ? +((s.total - s.error) / s.total * 100).toFixed(1) : 0 })
  const errors = dates.map(d => dateMap[d].error)
  trendChart.setOption({
    tooltip: { trigger: 'axis' },
    legend: { data: ['良率', '异常数'], bottom: 0 },
    grid: { left: 55, right: 55, top: 16, bottom: 36 },
    xAxis: { type: 'category', data: dates.map(d => d.slice(5)), axisLabel: { rotate: 45, fontSize: 10 }, axisTick: { show: false } },
    yAxis: [
      { type: 'value', min: 80, axisLabel: { formatter: '{value}%', fontSize: 10 }, splitLine: { lineStyle: { type: 'dashed', color: '#eee' } } },
      { type: 'value', axisLabel: { fontSize: 10 }, splitLine: { show: false } }
    ],
    series: [
      { name: '良率', type: 'line', data: yields, smooth: true, lineStyle: { color: '#67C23A', width: 2 }, itemStyle: { color: '#67C23A' },
        areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: 'rgba(103,194,58,0.2)' }, { offset: 1, color: 'rgba(103,194,58,0.02)' }]) } },
      { name: '异常数', type: 'bar', yAxisIndex: 1, data: errors, itemStyle: { color: '#F56C6C', borderRadius: [3, 3, 0, 0] }, barMaxWidth: 24 }
    ]
  }, true)
}

function renderPieChart() {
  if (!pieChartRef.value) return
  if (!pieChart) pieChart = echarts.init(pieChartRef.value)
  const sites = (comparisonData.value.sites || []).map(s => ({
    name: s.name,
    value: s.total,
    ngRate: s.ngRate
  }))
  pieChart.setOption({
    tooltip: { formatter: '{b}: {c} ({d}%)' },
    legend: { bottom: 0, textStyle: { fontSize: 11 } },
    series: [{
      type: 'pie', radius: ['35%', '65%'], center: ['50%', '45%'],
      label: { formatter: '{b}\n{d}%', fontSize: 11 },
      data: sites.map(s => ({
        name: s.name, value: s.value,
        itemStyle: { color: s.ngRate > 5 ? '#F56C6C' : s.ngRate > 2 ? '#E6A23C' : '#67C23A' }
      }))
    }]
  }, true)
}

async function exportExcel() {
  exporting.value = true
  try {
    const data = reportData.value
    if (!data.length) { return }
    const ws = XLSX.utils.json_to_sheet(data.map(r => ({
      '日期': r.date, '班次': r.shift, '站点': r.site,
      '作业数': r.total, '正确数': r.correct, '失败数': r.error, 'NG率(%)': r.ngRate
    })))
    const wb = XLSX.utils.book_new()
    XLSX.utils.book_append_sheet(wb, ws, '数据报告')
    XLSX.writeFile(wb, `BehaviorAI_数据报告_${dateRange.value?.[0]}_${dateRange.value?.[1]}.xlsx`)
  } finally { exporting.value = false }
}

function exportCSV() {
  exporting.value = true
  try {
    const data = reportData.value
    if (!data.length) { return }
    const headers = ['日期', '班次', '站点', '作业数', '正确数', '失败数', 'NG率(%)']
    const rows = [headers.join(','), ...data.map(r => [r.date, r.shift, r.site, r.total, r.correct, r.error, r.ngRate].join(','))]
    const blob = new Blob(['\uFEFF' + rows.join('\n')], { type: 'text/csv;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `BehaviorAI_数据报告_${dateRange.value?.[0]}_${dateRange.value?.[1]}.csv`
    a.click()
    URL.revokeObjectURL(url)
  } finally { exporting.value = false }
}

function handleResize() { trendChart?.resize(); pieChart?.resize() }

onMounted(async () => {
  await store.fetchSiteGroups()
  const groups = store.siteGroups.groups || []
  if (selectedSites.value.length === 0) selectedSites.value = groups.map(g => g.siteType)
  await onFilterChange()
  window.addEventListener('resize', handleResize)
})
onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  trendChart?.dispose(); pieChart?.dispose()
})
</script>

<style scoped>
.reports { max-width: 1360px; margin: 0 auto; }
.toolbar { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; padding: 10px 16px; background: #fff; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.06); }
.toolbar-left { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.toolbar-right { display: flex; gap: 8px; }
.report-header { text-align: center; margin-bottom: 16px; }
.report-header h2 { font-size: 20px; color: #333; margin: 0 0 4px; }
.report-meta { font-size: 12px; color: #999; margin: 0; }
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
