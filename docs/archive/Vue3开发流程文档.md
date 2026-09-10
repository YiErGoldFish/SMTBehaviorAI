# Vue3 数据分析项目完整开发流程

## 目录

1. [环境搭建](#1-环境搭建)
2. [项目初始化](#2-项目初始化)
3. [目录结构设计](#3-目录结构设计)
4. [核心功能实现](#4-核心功能实现)
5. [数据可视化组件集成](#5-数据可视化组件集成)
6. [本地运行与调试](#6-本地运行与调试)
7. [常见问题解决方案](#7-常见问题解决方案)

---

## 1. 环境搭建

### 1.1 安装 Node.js

**Windows系统**:
1. 访问 https://nodejs.org/
2. 下载 LTS 版本（推荐 18.x 或更高）
3. 运行安装程序，按提示完成安装
4. 验证安装：
```bash
node -v    # 应显示 v18.x.x 或更高
npm -v     # 应显示 9.x.x 或更高
```

**配置 npm 镜像**（可选，加速下载）:
```bash
npm config set registry https://registry.npmmirror.com
```

### 1.2 安装开发工具

**推荐 IDE**:
- **VS Code** (免费，推荐)
  - 安装插件：
    - Volar (Vue Language Features)
    - TypeScript Vue Plugin (Volar)
    - ESLint
    - Prettier

**可选工具**:
- WebStorm (付费)
- Sublime Text

### 1.3 验证环境

创建测试项目验证环境：
```bash
npm create vite@latest test-project -- --template vue
cd test-project
npm install
npm run dev
```

访问 http://localhost:5173，看到 Vue 欢迎页面即环境配置成功。

---

## 2. 项目初始化

### 2.1 创建项目

**方式一：使用 Vite 脚手架**（推荐）
```bash
npm create vite@latest data-analysis-web -- --template vue
cd data-analysis-web
```

**方式二：手动创建**
```bash
mkdir data-analysis-web
cd data-analysis-web
npm init -y
```

### 2.2 安装核心依赖

```bash
# Vue3 核心
npm install vue@latest vue-router@latest pinia@latest

# UI组件库
npm install element-plus @element-plus/icons-vue

# 图表库
npm install echarts vue-echarts

# 工具库
npm install axios dayjs xlsx

# 开发依赖
npm install -D @vitejs/plugin-vue vite sass
```

### 2.3 配置项目

**创建 `vite.config.js`**:
```javascript
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import path from 'path'

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, 'src')
    }
  },
  server: {
    port: 3000,
    open: true,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true
      }
    }
  }
})
```

**创建 `index.html`**:
```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>数据分析系统</title>
</head>
<body>
  <div id="app"></div>
  <script type="module" src="/src/main.js"></script>
</body>
</html>
```

**创建 `src/main.js`**:
```javascript
import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'

import App from './App.vue'
import router from './router'

const app = createApp(App)

app.use(createPinia())
app.use(router)
app.use(ElementPlus)

app.mount('#app')
```

---

## 3. 目录结构设计

### 3.1 推荐目录结构

```
data-analysis-web/
├── public/                     # 静态资源（不经过构建）
│   └── favicon.ico
├── src/
│   ├── assets/                # 资源文件（经过构建）
│   │   ├── images/           # 图片
│   │   └── styles/           # 全局样式
│   │       └── main.scss
│   ├── components/            # 公共组件
│   │   ├── charts/           # 图表组件
│   │   │   ├── LineChart.vue
│   │   │   └── PieChart.vue
│   │   └── common/           # 通用组件
│   │       └── DataTable.vue
│   ├── composables/           # 组合式函数
│   │   ├── useChart.js       # 图表逻辑
│   │   └── useApi.js         # API逻辑
│   ├── router/                # 路由配置
│   │   └── index.js
│   ├── stores/                # Pinia状态管理
│   │   ├── index.js
│   │   ├── data.js           # 数据状态
│   │   └── user.js           # 用户状态
│   ├── utils/                 # 工具函数
│   │   ├── request.js        # HTTP请求封装
│   │   └── format.js         # 格式化工具
│   ├── views/                 # 页面组件
│   │   ├── Dashboard.vue
│   │   ├── Statistics.vue
│   │   └── Settings.vue
│   ├── App.vue                # 根组件
│   └── main.js                # 入口文件
├── .env                       # 环境变量
├── .env.development           # 开发环境变量
├── .env.production            # 生产环境变量
├── .gitignore
├── index.html                 # HTML模板
├── package.json
├── vite.config.js             # Vite配置
└── README.md
```

### 3.2 目录职责说明

| 目录 | 职责 | 示例 |
|-----|------|------|
| `public/` | 静态资源，不经过构建处理 | favicon.ico, robots.txt |
| `src/assets/` | 需要构建处理的资源 | 图片、字体、样式 |
| `src/components/` | 可复用的Vue组件 | 图表组件、表格组件 |
| `src/composables/` | 组合式函数（Hooks） | 数据请求、图表逻辑 |
| `src/router/` | 路由配置 | 页面路由定义 |
| `src/stores/` | Pinia状态管理 | 全局状态 |
| `src/utils/` | 工具函数 | HTTP封装、格式化 |
| `src/views/` | 页面级组件 | 各功能页面 |

---

## 4. 核心功能实现

### 4.1 路由配置

**创建 `src/router/index.js`**:
```javascript
import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  {
    path: '/',
    name: 'Dashboard',
    component: () => import('@/views/Dashboard.vue'),
    meta: { title: '数据概览' }
  },
  {
    path: '/statistics',
    name: 'Statistics',
    component: () => import('@/views/Statistics.vue'),
    meta: { title: '统计分析' }
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

// 路由守卫
router.beforeEach((to, from, next) => {
  document.title = `${to.meta.title} - 数据分析系统`
  next()
})

export default router
```

### 4.2 状态管理

**创建 `src/stores/data.js`**:
```javascript
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'

export const useDataStore = defineStore('data', () => {
  // 状态
  const siteData = ref([])
  const loading = ref(false)
  
  // 计算属性
  const totalStats = computed(() => {
    return siteData.value.reduce((sum, site) => ({
      total: sum.total + site.total,
      correct: sum.correct + site.correct,
      error: sum.error + site.error
    }), { total: 0, correct: 0, error: 0 })
  })
  
  // 方法
  async function fetchSiteData() {
    loading.value = true
    try {
      // const response = await api.getSites()
      // siteData.value = response.data
    } finally {
      loading.value = false
    }
  }
  
  return {
    siteData,
    loading,
    totalStats,
    fetchSiteData
  }
})
```

### 4.3 HTTP请求封装

**创建 `src/utils/request.js`**:
```javascript
import axios from 'axios'
import { ElMessage } from 'element-plus'

const request = axios.create({
  baseURL: '/api',
  timeout: 10000
})

// 请求拦截器
request.interceptors.request.use(
  config => {
    // 添加token等
    return config
  },
  error => {
    return Promise.reject(error)
  }
)

// 响应拦截器
request.interceptors.response.use(
  response => {
    return response.data
  },
  error => {
    ElMessage.error(error.message || '请求失败')
    return Promise.reject(error)
  }
)

export default request
```

### 4.4 页面组件开发

**示例：`src/views/Dashboard.vue`**:
```vue
<template>
  <div class="dashboard">
    <el-row :gutter="20">
      <el-col :span="6" v-for="stat in stats" :key="stat.label">
        <el-card>
          <div class="stat-card">
            <div class="stat-value">{{ stat.value }}</div>
            <div class="stat-label">{{ stat.label }}</div>
          </div>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useDataStore } from '@/stores/data'

const dataStore = useDataStore()

const stats = computed(() => [
  { label: '总数', value: dataStore.totalStats.total },
  { label: '正确数', value: dataStore.totalStats.correct },
  { label: '错误数', value: dataStore.totalStats.error },
  { label: 'NG率', value: '3.5%' }
])
</script>

<style scoped>
.stat-card {
  text-align: center;
  padding: 20px;
}

.stat-value {
  font-size: 28px;
  font-weight: 600;
  color: #303133;
}

.stat-label {
  margin-top: 10px;
  color: #909399;
}
</style>
```

---

## 5. 数据可视化组件集成

### 5.1 安装和配置 ECharts

**安装依赖**:
```bash
npm install echarts vue-echarts
```

**注册组件**:
```javascript
// main.js
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { LineChart, PieChart, BarChart } from 'echarts/charts'
import {
  TitleComponent,
  TooltipComponent,
  LegendComponent,
  GridComponent
} from 'echarts/components'

use([
  CanvasRenderer,
  LineChart,
  PieChart,
  BarChart,
  TitleComponent,
  TooltipComponent,
  LegendComponent,
  GridComponent
])
```

### 5.2 创建图表组件

**示例：折线图组件**:
```vue
<template>
  <v-chart :option="chartOption" autoresize style="height: 400px" />
</template>

<script setup>
import { computed } from 'vue'
import VChart from 'vue-echarts'

const props = defineProps({
  data: {
    type: Object,
    required: true
  }
})

const chartOption = computed(() => ({
  tooltip: {
    trigger: 'axis'
  },
  legend: {
    data: ['总数', '正确数', '错误数']
  },
  xAxis: {
    type: 'category',
    data: props.data.dates
  },
  yAxis: {
    type: 'value'
  },
  series: [
    {
      name: '总数',
      type: 'line',
      smooth: true,
      data: props.data.totalData
    },
    {
      name: '正确数',
      type: 'line',
      smooth: true,
      data: props.data.correctData
    },
    {
      name: '错误数',
      type: 'line',
      smooth: true,
      data: props.data.errorData
    }
  ]
}))
</script>
```

### 5.3 图表最佳实践

**响应式图表**:
```vue
<v-chart :option="chartOption" autoresize />
```

**按需引入图表类型**:
```javascript
// 只引入需要的图表类型，减小打包体积
import { LineChart, PieChart } from 'echarts/charts'
```

**图表主题配置**:
```javascript
const chartOption = {
  color: ['#409EFF', '#67C23A', '#E6A23C', '#F56C6C'],
  backgroundColor: 'transparent',
  textStyle: {
    color: '#303133'
  }
}
```

---

## 6. 本地运行与调试

### 6.1 启动开发服务器

```bash
npm run dev
```

访问 http://localhost:3000

### 6.2 开发调试技巧

**Vue DevTools**:
1. 安装 Chrome 扩展：Vue.js devtools
2. 在开发者工具中查看组件树、状态、事件

**控制台调试**:
```javascript
// 在组件中
console.log('当前状态:', dataStore.siteData)

// 使用 debugger
debugger
```

**网络请求调试**:
- Chrome DevTools -> Network 标签
- 查看请求/响应详情

### 6.3 热更新

Vite 支持模块热更新（HMR），修改代码后自动刷新。

**手动刷新**:
- 按 `r` 键重新加载页面
- 按 `u` 键显示服务器 URL

### 6.4 构建生产版本

```bash
npm run build
```

构建输出到 `dist/` 目录。

**预览生产版本**:
```bash
npm run preview
```

---

## 7. 常见问题解决方案

### 7.1 依赖安装问题

**问题**: `npm install` 失败

**解决方案**:
```bash
# 方案1: 清除缓存
npm cache clean --force

# 方案2: 删除 node_modules 重新安装
rm -rf node_modules package-lock.json
npm install

# 方案3: 使用 yarn
npm install -g yarn
yarn install
```

### 7.2 端口占用

**问题**: 端口 3000 已被占用

**解决方案**:
```javascript
// vite.config.js
server: {
  port: 3001, // 修改端口
  strictPort: false // 自动尝试下一个可用端口
}
```

### 7.3 跨域问题

**问题**: API 请求跨域

**解决方案**:
```javascript
// vite.config.js
server: {
  proxy: {
    '/api': {
      target: 'http://your-api-server.com',
      changeOrigin: true,
      rewrite: (path) => path.replace(/^\/api/, '')
    }
  }
}
```

### 7.4 样式不生效

**问题**: 修改的样式没有生效

**解决方案**:
```vue
<style scoped>
/* 使用深度选择器 */
:deep(.el-card__body) {
  padding: 20px;
}
</style>
```

### 7.5 图表不显示

**问题**: ECharts 图表不显示

**解决方案**:
1. 检查容器高度：
```vue
<v-chart style="height: 400px" />
```

2. 检查数据格式：
```javascript
console.log('图表数据:', chartOption.value)
```

3. 确保注册了图表类型：
```javascript
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { LineChart } from 'echarts/charts'

use([CanvasRenderer, LineChart])
```

### 7.6 内存泄漏

**问题**: 页面切换后内存不释放

**解决方案**:
```vue
<script setup>
import { onUnmounted } from 'vue'

// 清理定时器
const timer = setInterval(() => {}, 1000)

onUnmounted(() => {
  clearInterval(timer)
})
</script>
```

---

## 总结

本开发流程涵盖了 Vue3 数据分析项目从环境搭建到本地运行调试的完整过程。关键要点：

1. **环境搭建**: 安装 Node.js 和配置开发工具
2. **项目初始化**: 使用 Vite 创建项目，安装核心依赖
3. **目录结构**: 合理规划项目结构，便于维护
4. **核心功能**: 实现路由、状态管理、HTTP请求
5. **数据可视化**: 集成 ECharts，按需引入图表类型
6. **本地调试**: 使用开发服务器和调试工具

遵循此流程，可以快速搭建一个功能完善的 Vue3 数据分析系统。
