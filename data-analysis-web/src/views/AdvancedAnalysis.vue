<template>
  <div class="advanced-analysis">
    <div class="toolbar">
      <div class="toolbar-left">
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
          v-model="selectedSites"
          multiple
          collapse-tags
          collapse-tags-tooltip
          placeholder="选择站点"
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
        <el-input-number
          v-model="maWindow"
          :min="3"
          :max="30"
          size="small"
          style="width: 140px"
          controls-position="right"
        />
        <span class="filter-label">日移动平均</span>
        <el-button @click="onFilterChange" :loading="loading" size="small" circle>
          <el-icon><Refresh /></el-icon>
        </el-button>
      </div>
    </div>

    <div class="chart-row">
      <div class="chart-panel">
        <h3 class="panel-title">NG率趋势与异常检测</h3>
        <div ref="trendChartRef" class="chart-box"></div>
      </div>
    </div>

    <div class="chart-row two-col">
      <div class="chart-panel">
        <h3 class="panel-title">环比变化率</h3>
        <div ref="momChartRef" class="chart-box"></div>
      </div>
      <div class="chart-panel">
        <h3 class="panel-title">站点NG率排名</h3>
        <div ref="rankChartRef" class="chart-box"></div>
      </div>
    </div>

    <div class="chart-row">
      <div class="chart-panel">
        <h3 class="panel-title">站点对比分析</h3>
        <div ref="compareChartRef" class="chart-box"></div>
      </div>
    </div>

    <div class="anomaly-section" v-if="anomalies.length > 0">
      <h3 class="panel-title">⚠️ 异常记录（超出2σ控制限）</h3>
      <el-table :data="anomalies" stripe size="small" :max-height="200">
        <el-table-column prop="date" label="日期" width="120" />
        <el-table-column prop="ngRate" label="NG率(%)" width="100">
          <template #default="{ row }">
            <span :class="row.type === 'high' ? 'text-danger' : 'text-safe'">{{ row.ngRate }}%</span>
          </template>
        </el-table-column>
        <el-table-column prop="type" label="类型" width="80">
          <template #default="{ row }">
            <el-tag :type="row.type === 'high' ? 'danger' : 'success'" size="small">
              {{ row.type === 'high' ? '偏高' : '偏低' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="80">
          <template #default="{ row }">
            <el-button type="primary" link size="small" @click="onDrilldown(row.date)">钻取</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <el-dialog v-model="drilldownVisible" :title="`数据钻取 - ${drilldownPeriod}`" width="700px">
      <el-table :data="drilldownRecords" stripe size="small" :max-height="400">
        <el-table-column prop="siteName" label="站点" width="140" />
        <el-table-column prop="date" label="日期" width="110" />
        <el-table-column prop="shift" label="班次" width="80" />
        <el-table-column prop="total" label="作业数" width="80" />
        <el-table-column prop="correct" label="正确数" width="80" />
        <el-table-column prop="error" label="失败数" width="80" />
        <el-table-column prop="ngRate" label="NG率" width="80">
          <template #default="{ row }">
            <span :class="row.ngRate > 5 ? 'text-danger' : 'text-safe'">{{ row.ngRate }}%</span>
          </template>
        </el-table-column>
      </el-table>
      <div class="drilldown-summary" v-if="drilldownSummary">
        <span>合计: 作业{{ drilldownSummary.total }} | 正确{{ drilldownSummary.correct }} | 失败{{ drilldownSummary.error }} | NG率{{ drilldownSummary.ngRate }}%</span>
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, nextTick } from 'vue'
import { useDataStore } from '@/stores/data'
import * as echarts from 'echarts'
import { Refresh } from '@element-plus/icons-vue'
import dayjs from 'dayjs'

const store = useDataStore()

const dateRange = ref([
  dayjs().subtract(30, 'day').format('YYYY-MM-DD'),
  dayjs().format('YYYY-MM-DD')
])
const selectedSites = ref([])
const maWindow = ref(7)
const loading = ref(false)
const drilldownVisible = ref(false)
const drilldownPeriod = ref('')
const drilldownRecords = ref([])
const drilldownSummary = ref(null)

const trendChartRef = ref(null)
const momChartRef = ref(null)
const rankChartRef = ref(null)
const compareChartRef = ref(null)
let trendChart = null, momChart = null, rankChart = null, compareChart = null

const siteGroupsList = computed(() => store.siteGroups.groups || [])
const trendData = computed(() => store.trendAnalysis)
const comparisonData = computed(() => store.siteComparison)
const anomalies = computed(() => store.trendAnalysis.anomalies || [])

async function onFilterChange() {
  loading.value = true
  try {
    const groups = store.siteGroups.groups || []
    const siteIndices = []
    for (const siteType of selectedSites.value) {
      const group = groups.find(g => g.siteType === siteType)
      if (group) {
        for (const sheet of group.sheets) {
          if (sheet.id && !siteIndices.includes(sheet.id)) siteIndices.push(sheet.id)
        }
      }
    }

    await Promise.all([
      store.fetchTrendAnalysis({
        start: dateRange.value?.[0],
        end: dateRange.value?.[1],
        sites: siteIndices.join(',') || undefined,
        window: maWindow.value
      }),
      store.fetchSiteComparison({
        start: dateRange.value?.[0],
        end: dateRange.value?.[1]
      })
    ])
  } finally {
    loading.value = false
  }
  await nextTick()
  renderCharts()
}

function renderCharts() {
  renderTrendChart()
  renderMomChart()
  renderRankChart()
  renderCompareChart()
}

function renderTrendChart() {
  if (!trendChartRef.value) return
  if (!trendChart) trendChart = echarts.init(trendChartRef.value)
  const data = trendData.value
  const markPoints = (data.anomalies || []).map(a => ({
    coord: [a.date, a.ngRate],
    symbol: 'circle',
    symbolSize: 10,
    itemStyle: { color: a.type === 'high' ? '#F56C6C' : '#67C23A' }
  }))

  trendChart.setOption({
    tooltip: { trigger: 'axis' },
    legend: { data: ['NG率', `${data.window}日均线`, '控制上限', '控制下限'], bottom: 0, textStyle: { fontSize: 11 } },
    grid: { left: 55, right: 16, top: 24, bottom: 40 },
    xAxis: { type: 'category', data: data.dates || [], axisLabel: { rotate: 45, fontSize: 10 }, axisTick: { show: false } },
    yAxis: { type: 'value', axisLabel: { formatter: '{value}%', fontSize: 10 }, splitLine: { lineStyle: { type: 'dashed', color: '#eee' } } },
    series: [
      {
        name: 'NG率', type: 'line', data: data.ngRates || [],
        symbol: 'circle', symbolSize: 5,
        lineStyle: { color: '#409EFF', width: 2 },
        itemStyle: { color: '#409EFF' },
        markPoint: { data: markPoints },
        markLine: { silent: true, symbol: 'none', data: [
          { yAxis: data.upperLimit, lineStyle: { color: '#F56C6C', type: 'dashed' }, label: { formatter: 'UCL {c}%', fontSize: 10 } },
          { yAxis: data.lowerLimit, lineStyle: { color: '#67C23A', type: 'dashed' }, label: { formatter: 'LCL {c}%', fontSize: 10 } },
          { yAxis: data.meanNg, lineStyle: { color: '#E6A23C', type: 'dotted' }, label: { formatter: '均值 {c}%', fontSize: 10 } }
        ]}
      },
      {
        name: `${data.window}日均线`, type: 'line', data: data.movingAverage || [],
        smooth: true, symbol: 'none',
        lineStyle: { color: '#E6A23C', width: 2, type: 'dashed' }
      }
    ]
  }, true)
}

function renderMomChart() {
  if (!momChartRef.value) return
  if (!momChart) momChart = echarts.init(momChartRef.value)
  const data = trendData.value
  const momData = data.momChange || []
  momChart.setOption({
    tooltip: { trigger: 'axis', formatter: p => `${p[0].axisValue}<br/>环比变化: <b>${p[0].value > 0 ? '+' : ''}${p[0].value}%</b>` },
    grid: { left: 50, right: 16, top: 16, bottom: 36 },
    xAxis: { type: 'category', data: data.dates || [], axisLabel: { rotate: 45, fontSize: 10 }, axisTick: { show: false } },
    yAxis: { type: 'value', axisLabel: { formatter: '{value}%', fontSize: 10 }, splitLine: { lineStyle: { type: 'dashed', color: '#eee' } } },
    series: [{
      type: 'bar', data: momData.map(v => ({
        value: v,
        itemStyle: { color: v > 0 ? '#F56C6C' : '#67C23A', borderRadius: v > 0 ? [3, 3, 0, 0] : [0, 0, 3, 3] }
      })),
      barMaxWidth: 24,
      markLine: { silent: true, symbol: 'none', data: [{ yAxis: 0 }] }
    }]
  }, true)
}

function renderRankChart() {
  if (!rankChartRef.value) return
  if (!rankChart) rankChart = echarts.init(rankChartRef.value)
  const sites = (comparisonData.value.sites || []).slice()
  sites.sort((a, b) => a.ngRate - b.ngRate)
  rankChart.setOption({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    grid: { left: 120, right: 40, top: 16, bottom: 16 },
    xAxis: { type: 'value', axisLabel: { formatter: '{value}%', fontSize: 10 } },
    yAxis: { type: 'category', data: sites.map(s => s.name), axisLabel: { fontSize: 11 } },
    series: [{
      type: 'bar',
      data: sites.map(s => ({
        value: s.ngRate,
        itemStyle: { color: s.ngRate > 5 ? '#F56C6C' : s.ngRate > 2 ? '#E6A23C' : '#67C23A', borderRadius: [0, 4, 4, 0] }
      })),
      barMaxWidth: 28,
      label: { show: true, position: 'right', formatter: '{c}%', fontSize: 10 }
    }]
  }, true)
}

function renderCompareChart() {
  if (!compareChartRef.value) return
  if (!compareChart) compareChart = echarts.init(compareChartRef.value)
  const sites = comparisonData.value.sites || []
  const allDates = [...new Set(sites.flatMap(s => s.dailyDates || []))].sort()
  const colors = ['#409EFF', '#67C23A', '#E6A23C', '#F56C6C', '#909399']
  compareChart.setOption({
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

async function onDrilldown(period) {
  drilldownPeriod.value = period
  const data = await store.fetchDrilldown({ period })
  if (data) {
    drilldownRecords.value = data.records || []
    drilldownSummary.value = data.summary || null
    drilldownVisible.value = true
  }
}

function handleResize() {
  trendChart?.resize()
  momChart?.resize()
  rankChart?.resize()
  compareChart?.resize()
}

onMounted(async () => {
  await store.fetchSiteGroups()
  const groups = store.siteGroups.groups || []
  if (selectedSites.value.length === 0) {
    selectedSites.value = groups.map(g => g.siteType)
  }
  await onFilterChange()
  window.addEventListener('resize', handleResize)
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  trendChart?.dispose()
  momChart?.dispose()
  rankChart?.dispose()
  compareChart?.dispose()
})
</script>

<style scoped>
.advanced-analysis { max-width: 1360px; margin: 0 auto; }
.toolbar { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; padding: 10px 16px; background: #fff; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.06); }
.toolbar-left { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.filter-label { font-size: 12px; color: #999; }
.chart-row { margin-bottom: 12px; }
.two-col { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.chart-panel { background: #fff; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.06); padding: 12px 16px; }
.panel-title { font-size: 13px; font-weight: 600; color: #333; margin: 0 0 8px 0; }
.chart-box { width: 100%; height: 300px; }
.anomaly-section { background: #fff; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.06); padding: 12px 16px; margin-bottom: 12px; }
.drilldown-summary { margin-top: 12px; padding: 8px 12px; background: #f5f7fa; border-radius: 4px; font-size: 13px; color: #606266; }
.text-safe { color: #67C23A; font-weight: 600; }
.text-danger { color: #F56C6C; font-weight: 600; }
</style>
