<template>
  <div id="app">
    <el-container class="layout-container">
      <el-header class="top-header">
        <div class="header-brand">
          <h2>BehaviorAI</h2>
        </div>
        <el-menu
          :default-active="activeMenu"
          mode="horizontal"
          class="top-menu"
          router
          :ellipsis="false"
        >
          <el-menu-item index="/">
            <el-icon><DataAnalysis /></el-icon>
            <span>数据看板</span>
          </el-menu-item>
          <el-menu-item index="/analysis">
            <el-icon><TrendCharts /></el-icon>
            <span>高级分析</span>
          </el-menu-item>
          <el-menu-item index="/statistics">
            <el-icon><Histogram /></el-icon>
            <span>统计数据</span>
          </el-menu-item>
          <el-menu-item index="/reports">
            <el-icon><Document /></el-icon>
            <span>分析报告</span>
          </el-menu-item>
        </el-menu>
      </el-header>
      <el-main class="main-content">
        <router-view />
      </el-main>
    </el-container>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { DataAnalysis, Document, TrendCharts, Histogram } from '@element-plus/icons-vue'

const route = useRoute()
const activeMenu = computed(() => route.path)
</script>

<style scoped>
.layout-container {
  height: 100vh;
  display: flex;
  flex-direction: column;
}

.top-header {
  background: linear-gradient(135deg, #1e3c72 0%, #2a5298 100%);
  display: flex;
  align-items: center;
  padding: 0 24px;
  height: 48px;
  flex-shrink: 0;
}

.header-brand {
  margin-right: 28px;
  flex-shrink: 0;
}

.header-brand h2 {
  margin: 0;
  font-size: 18px;
  color: #fff;
  font-weight: 700;
  letter-spacing: 0.5px;
}

.top-menu {
  flex: 1;
  border: none !important;
  background: transparent !important;
  height: 48px;
}

.top-menu :deep(.el-menu-item) {
  color: rgba(255, 255, 255, 0.8) !important;
  border-bottom-color: transparent !important;
  font-size: 13px;
  height: 48px;
  line-height: 48px;
}

.top-menu :deep(.el-menu-item:hover) {
  color: #fff !important;
  background: rgba(255, 255, 255, 0.08) !important;
}

.top-menu :deep(.el-menu-item.is-active) {
  color: #fff !important;
  border-bottom: 2px solid #fff !important;
  background: transparent !important;
}

.main-content {
  background: #f5f6f8;
  padding: 16px 20px;
  flex: 1;
  overflow-y: auto;
}
</style>
