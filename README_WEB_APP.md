# MediaMarkt 手机价格爬虫 - Web应用

一个现代化的Web应用，用于可视化配置和控制MediaMarkt手机价格数据抓取。

## 技术栈

### 后端
- **FastAPI** - 现代高性能Python Web框架
- **Uvicorn** - ASGI服务器
- **Pydantic** - 数据验证
- **MobileSearch** - 核心爬虫类

### 前端
- **React 18** - UI框架
- **TypeScript** - 类型安全
- **Vite** - 构建工具
- **TailwindCSS** - 样式框架
- **Lucide React** - 图标库
- **Axios** - HTTP客户端

## 项目结构

```
DangHuanV1/
├── app/
│   ├── api.py              # Flask API服务
│   ├── requirements.txt    # Python依赖
│   └── __init__.py
├── frontend/
│   ├── src/
│   │   ├── App.tsx         # 主应用组件
│   │   ├── App.css         # 应用样式
│   │   ├── api.ts          # API客户端
│   │   ├── types.ts        # TypeScript类型定义
│   │   ├── main.tsx        # 应用入口
│   │   └── index.css       # 全局样式
│   ├── package.json        # 前端依赖
│   ├── tsconfig.json       # TypeScript配置
│   ├── vite.config.ts      # Vite配置
│   ├── tailwind.config.js  # TailwindCSS配置
│   └── postcss.config.js   # PostCSS配置
└── service/
    └── mobileSeaarch_v2.py # 爬虫核心类
```

## 快速开始

### 1. 安装后端依赖

```bash
cd app
pip install -r requirements.txt
```

### 2. 安装前端依赖

```bash
cd frontend
npm install
```

### 3. 启动后端服务

```bash
# 方式1: 直接运行
python app/api.py

# 方式2: 使用uvicorn命令
uvicorn app.api:app --reload --host 0.0.0.0 --port 5000
```

后端服务将在 `http://localhost:5000` 启动

访问 `http://localhost:5000/docs` 查看自动生成的API文档（Swagger UI）

### 4. 启动前端开发服务器

```bash
cd frontend
npm run dev
```

前端应用将在 `http://localhost:3000` 启动

## API接口文档

**FastAPI自动文档**: 访问 `http://localhost:5000/docs` 查看完整的交互式API文档

### 获取品牌列表
```http
GET /api/brands
Response: { "success": true, "brands": ["Apple", "Samsung", ...] }
```

### 启动抓取任务
```http
POST /api/scrape/start
Content-Type: application/json

Body: {
  "brands": ["Apple", "Samsung"],
  "scrapeAllSku": false,
  "skuFile": "md/sku.md"
}

Response: { "success": true, "message": "任务已启动" }
```

### 获取任务状态
```http
GET /api/scrape/status

Response: {
  "success": true,
  "status": {
    "running": true,
    "progress": 10,
    "total": 100,
    "current_brand": "Apple",
    "message": "正在抓取...",
    "found": 50,
    "skipped": 5
  }
}
```

### 停止抓取任务
```http
POST /api/scrape/stop

Response: { "success": true, "message": "任务已停止" }
```

### 下载XLSX文件
```http
GET /api/download/xlsx

Response: 文件下载流
```

## 功能特性

### ✅ 品牌选择
- 支持多选品牌
- 全选/取消全选
- 实时显示已选品牌数量

### ✅ 抓取模式
- **按品牌抓取**: 选择特定品牌进行抓取
- **按SKU列表抓取**: 按照sku.md文件顺序抓取所有SKU

### ✅ 实时进度
- 进度条显示
- 当前品牌显示
- 已找到/已跳过统计
- 状态消息实时更新

### ✅ 文件下载
- 一键下载XLSX文件
- 支持断点续传

### ✅ 响应式设计
- 桌面端优化布局
- 移动端适配（375px - 420px）
- 平板设备支持

### ✅ 用户体验
- 加载状态提示
- 错误信息展示
- 操作确认反馈
- 无白屏/崩溃保障

## 使用说明

### 1. 选择品牌

在左侧面板中勾选要抓取的品牌，或点击"全选"按钮选择所有品牌。

### 2. 配置抓取模式

**选项1: 按品牌抓取**
- 选择一个或多个品牌
- 点击"开始抓取"按钮

**选项2: 抓取全部SKU**
- 勾选"抓取全部SKU"选项
- 系统将按照`md/sku.md`文件中的顺序抓取所有SKU
- 此模式下品牌选择将被忽略

### 3. 监控进度

右侧控制面板实时显示：
- 当前进度（百分比和数量）
- 正在抓取的品牌
- 已找到的SKU数量
- 已跳过的SKU数量
- 任务状态消息

### 4. 下载结果

抓取完成后，点击"下载XLSX"按钮下载结果文件。

## 开发规范

### TypeScript
- 严格模式启用
- 禁止使用`any`类型
- 所有组件和函数都有明确的类型定义

### CSS作用域化
- 使用TailwindCSS的`@apply`指令
- 组件样式在`App.css`中定义
- 避免全局CSS污染

### 代码质量
- ESLint配置严格检查
- 未使用的变量/参数检查
- Switch语句完整性检查

## 故障排除

### 后端无法启动
```bash
# 检查Python版本（需要3.8+）
python --version

# 重新安装依赖
pip install -r app/requirements.txt
```

### 前端无法启动
```bash
# 清除node_modules并重新安装
cd frontend
rm -rf node_modules package-lock.json
npm install
```

### CORS错误
确保后端API已启用CORS中间件，检查`app/api.py`中的`CORSMiddleware`配置。

### 抓取任务失败
1. 检查网络连接
2. 查看后端日志
3. 确认代理配置（如需要）

## 生产部署

### 后端部署
```bash
# 使用Uvicorn
uvicorn app.api:app --host 0.0.0.0 --port 5000 --workers 4
```

### 前端部署
```bash
cd frontend
npm run build
# 将dist目录部署到静态服务器
```

## 许可证

MIT License
