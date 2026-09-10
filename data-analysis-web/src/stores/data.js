import { defineStore } from 'pinia'
import { ref, computed } from 'vue'

const API_BASE = ''

async function fetchAPI(endpoint) {
  try {
    const response = await fetch(`${API_BASE}${endpoint}`)
    if (!response.ok) throw new Error(`HTTP ${response.status}`)
    const data = await response.json()
    return data.success ? data.data : null
  } catch (error) {
    console.error(`API请求失败: ${endpoint}`, error)
    return null
  }
}

export const useDataStore = defineStore('data', () => {
  const siteData = ref([])
  const shiftStats = ref({
    periods: [],
    dayShift: { total: [], correct: [], error: [], ngRate: [] },
    nightShift: { total: [], correct: [], error: [], ngRate: [] },
    sites: [],
    group: 'day'
  })
  const isLoading = ref(false)
  const lastUpdate = ref(null)
  const apiConnected = ref(false)
  const siteGroups = ref({ groups: [] })
  const siteDetail = ref({
    sheetName: '',
    displayName: '',
    periods: [],
    dayShift: { total: [], correct: [], error: [], ngRate: [] },
    nightShift: { total: [], correct: [], error: [], ngRate: [] },
    group: 'day'
  })
  const trendAnalysis = ref({
    dates: [],
    ngRates: [],
    movingAverage: [],
    momChange: [],
    upperLimit: 0,
    lowerLimit: 0,
    meanNg: 0,
    anomalies: [],
    window: 7
  })
  const siteComparison = ref({ sites: [], startDate: '', endDate: '' })
  const drilldownData = ref({
    records: [],
    summary: { total: 0, correct: 0, error: 0, ngRate: 0, recordCount: 0 }
  })

  const totalStats = computed(() => {
    const total = siteData.value.reduce((sum, s) => sum + s.total, 0)
    const error = siteData.value.reduce((sum, s) => sum + s.error, 0)
    return { total, error, ngRate: total > 0 ? ((error / total) * 100).toFixed(2) : 0 }
  })

  async function fetchAllData() {
    isLoading.value = true
    try {
      const sites = await fetchAPI('/api/sites')
      if (sites) { siteData.value = sites; apiConnected.value = true }
      lastUpdate.value = new Date().toLocaleString()
    } catch { apiConnected.value = false }
    finally { isLoading.value = false }
  }

  async function fetchShiftStats({ start, end, sites, group = 'day' } = {}) {
    const params = new URLSearchParams()
    if (start) params.set('start', start)
    if (end) params.set('end', end)
    if (sites) params.set('sites', sites)
    params.set('group', group)
    const data = await fetchAPI(`/api/shift-stats?${params.toString()}`)
    if (data) shiftStats.value = data
    return data
  }

  async function fetchSiteGroups() {
    const data = await fetchAPI('/api/site-groups')
    if (data) siteGroups.value = data
    return data
  }

  async function fetchSiteDetail({ sheet, start, end, group = 'day' } = {}) {
    const params = new URLSearchParams()
    if (sheet) params.set('sheet', sheet)
    if (start) params.set('start', start)
    if (end) params.set('end', end)
    params.set('group', group)
    const data = await fetchAPI(`/api/site-detail?${params.toString()}`)
    if (data) siteDetail.value = data
    return data
  }

  async function fetchTrendAnalysis({ start, end, sites, window = 7 } = {}) {
    const params = new URLSearchParams()
    if (start) params.set('start', start)
    if (end) params.set('end', end)
    if (sites) params.set('sites', sites)
    params.set('window', String(window))
    const data = await fetchAPI(`/api/trend-analysis?${params.toString()}`)
    if (data) trendAnalysis.value = data
    return data
  }

  async function fetchSiteComparison({ start, end } = {}) {
    const params = new URLSearchParams()
    if (start) params.set('start', start)
    if (end) params.set('end', end)
    const data = await fetchAPI(`/api/site-comparison?${params.toString()}`)
    if (data) siteComparison.value = data
    return data
  }

  async function fetchDrilldown({ period, shift, site }) {
    const params = new URLSearchParams()
    if (period) params.set('period', period)
    if (shift) params.set('shift', shift)
    if (site !== undefined && site !== null) params.set('site', String(site))
    const data = await fetchAPI(`/api/drilldown?${params.toString()}`)
    if (data) drilldownData.value = data
    return data
  }

  async function fetchExportData({ type = 'summary', start, end } = {}) {
    const params = new URLSearchParams()
    params.set('type', type)
    if (start) params.set('start', start)
    if (end) params.set('end', end)
    return await fetchAPI(`/api/export?${params.toString()}`)
  }

  async function checkAPIHealth() {
    try {
      const r = await fetch(`${API_BASE}/api/health`)
      const d = await r.json()
      apiConnected.value = d.status === 'ok'
      return apiConnected.value
    } catch { apiConnected.value = false; return false }
  }

  return {
    siteData, shiftStats, totalStats, isLoading, lastUpdate, apiConnected,
    siteGroups, siteDetail, trendAnalysis, siteComparison, drilldownData,
    fetchAllData, fetchShiftStats, fetchSiteGroups, fetchSiteDetail,
    fetchTrendAnalysis, fetchSiteComparison, fetchDrilldown, fetchExportData,
    checkAPIHealth
  }
})
