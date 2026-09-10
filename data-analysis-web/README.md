# BehaviorAI 数据分析可视化系统

基于 Vue3 + Vite + Element Plus + ECharts 构建的数据分析可视化系统

## 项目概述

本项目是 BehaviorAI 行为识别系统的数据分析前端，提供实时数据监控、统计分析、报表生成等功能。

### 技术栈

- **框架**: Vue 3.4+ (Composition API)
- **构建工具**: Vite 5.0+
- **UI组件库**: Element Plus 2.4+
- **图表库**: ECharts 5.4+ / vue-echarts
- **状态管理**: Pinia 2.1+
- **路由**: Vue Router 4.2+
- **HTTP客户端**: Axios
- **样式**: Sass

## 快速开始

### 环境要求

- Node.js >= 16.0.0
- npm >= 8.0.0 或 yarn >= 1.22.0

### 安装依赖

```bash
cd data-analysis-web
npm install
# 或
yarn install
```

### 启动开发服务器

```bash
npm run dev
# 或
yarn dev
```

访问 http://localhost:3000 查看应用

### 构建生产版本

```bash
npm run build
# 或
yarn build
```

### 预览生产版本

```bash
npm run preview
# 或
yarn preview
```

## 项目结构

```
data-analysis-web/
├── public/                 # 静态资源
├── src/
│   ├── assets/            # 资源文件
│   ├── components/        # 公共组件
│   ├── router/            # 路由配置
│   │   └── index.js
│   ├── stores/            # Pinia状态管理
│   │   └── data.js
│   ├── views/             # 页面组件
│   │   ├── Dashboard.vue  # 数据概览
│   │   ├── Statistics.vue # 统计分析
│   │   ├── Sites.vue      # 站点监控
│   │   ├── Reports.vue    # 报表中心
│   │   └── Settings.vue   # 系统设置
│   ├── App.vue            # 根组件
│   └── main.js            # 入口文件
├── index.html             # HTML模板
├── vite.config.js         # Vite配置
├── package.json           # 项目配置
└── README.md              # 项目文档
```

## 功能模块

### 1. 数据概览 (Dashboard)

- 实时统计数据展示（总数、正确数、错误数、NG率）
- 趋势分析图表（支持7天/15天/30天切换）
- 站点分布饼图
- 站点实时数据表格

### 2. 统计分析 (Statistics)

- 多维度数据筛选（时间范围、站点）
- NG率趋势分析
- 错误类型分布统计
- 详细数据表格（支持分页）

### 3. 站点监控 (Sites)

- 站点卡片式展示
- 实时状态监控
- NG率进度条
- 报警历史时间线
- 站点详情查看

### 4. 报表中心 (Reports)

- 多种报表类型（日报/周报/月报/自定义）
- 自定义报表内容
- 数据可视化预览
- PDF/Excel导出（开发中）

### 5. 系统设置 (Settings)

- 基本设置（系统名称、刷新间隔等）
- Modbus配置（IP、端口、通道配置）
- 报警设置（阈值、通知方式）
- 数据管理（导入/导出/清空）

## 开发指南

### 创建新页面

1. 在 `src/views/` 创建新的 `.vue` 文件
2. 在 `src/router/index.js` 添加路由配置
3. 在 `src/App.vue` 添加菜单项

示例：

```javascript
// router/index.js
{
  path: '/new-page',
  name: 'NewPage',
  component: () => import('@/views/NewPage.vue'),
  meta: { title: '新页面' }
}
```

### 使用状态管理

```javascript
import { useDataStore } from '@/stores/data'

const dataStore = useDataStore()

// 访问状态
console.log(dataStore.siteData)

// 调用方法
dataStore.updateSiteData(1, { total: 100 })
```

### 使用图表组件

```vue
<template>
  <v-chart :option="chartOption" autoresize style="height: 400px" />
</template>

<script setup>
import { computed } from 'vue'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { LineChart } from 'echarts/charts'
import VChart from 'vue-echarts'

use([CanvasRenderer, LineChart])

const chartOption = computed(() => ({
  xAxis: { type: 'category', data: ['Mon', 'Tue', 'Wed'] },
  yAxis: { type: 'value' },
  series: [{ type: 'line', data: [120, 200, 150] }]
}))
</script>
```

### API请求

```javascript
import axios from 'axios'

// 配置baseURL
axios.defaults.baseURL = '/api'

// GET请求
const response = await axios.get('/sites')

// POST请求
const response = await axios.post('/data', { siteId: 1 })
```

## 常见问题

### 1. 依赖安装失败

**问题**: npm install 报错

**解决方案**:
```bash
# 清除缓存
npm cache clean --force

# 使用国内镜像
npm config set registry https://registry.npmmirror.com

# 重新安装
npm install
```

### 2. 端口被占用

**问题**: 3000端口已被占用

**解决方案**:
修改 `vite.config.js`:
```javascript
server: {
  port: 3001, // 修改为其他端口
  open: true
}
```

### 3. 图表不显示

**问题**: ECharts图表不显示

**解决方案**:
1. 确保已注册图表组件：
```javascript
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { LineChart } from 'echarts/charts'

use([CanvasRenderer, LineChart])
```

2. 确保设置了容器高度：
```vue
<v-chart style="height: 400px" />
```

### 4. 样式不生效

**问题**: 修改的样式没有生效

**解决方案**:
- 使用 `scoped` 属性：`<style scoped>`
- 使用深度选择器：`:deep(.class-name)`
- 检查CSS优先级

## 性能优化

### 1. 路由懒加载

```javascript
component: () => import('@/views/Dashboard.vue')
```

### 2. 图表按需引入

只引入需要的图表类型和组件：
```javascript
import { LineChart, PieChart } from 'echarts/charts'
```

### 3. 组件懒加载

```vue
<script setup>
const HeavyComponent = defineAsyncComponent(() => 
  import('./HeavyComponent.vue')
)
</script>
```

### 4. 虚拟滚动

对于大数据量列表，使用虚拟滚动：
```vue
<el-table-v2 :data="largeData" :height="400" />
```

## 部署指南

### 1. 构建优化

修改 `vite.config.js`:
```javascript
build: {
  outDir: 'dist',
  assetsDir: 'assets',
  sourcemap: false, // 生产环境关闭sourcemap
  minify: 'terser',
  terserOptions: {
    compress: {
      drop_console: true, // 移除console
      drop_debugger: true // 移除debugger
    }
  }
}
```

### 2. Nginx配置

```nginx
server {
  listen 80;
  server_name your-domain.com;
  
  location / {
    root /usr/share/nginx/html;
    try_files $uri $uri/ /index.html;
  }
  
  location /api {
    proxy_pass http://localhost:8000;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
  }
}
```

### 3. Docker部署

创建 `Dockerfile`:
```dockerfile
FROM node:16-alpine as builder
WORKDIR /app
COPY package*.json ./
RUN npm install
COPY . .
RUN npm run build

FROM nginx:alpine
COPY --from=builder /app/dist /usr/share/nginx/html
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
```

构建和运行：
```bash
docker build -t behavior-ai-web .
docker run -d -p 80:80 behavior-ai-web
```

## 后续开发计划

- [ ] 实现PDF/Excel导出功能
- [ ] 添加用户权限管理
- [ ] 集成实时WebSocket数据推送
- [ ] 添加数据对比分析功能
- [ ] 优化移动端适配
- [ ] 添加国际化支持

## 技术支持

如有问题，请联系开发团队或提交Issue。

## 许可证

MIT License
