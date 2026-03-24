# Foxway 手机价格爬虫 - 桌面客户端

基于 Electron + React + TypeScript 的跨平台桌面应用程序。

## 🎯 技术栈

- **Electron 28** - 跨平台桌面应用框架
- **React 18** - UI框架
- **TypeScript** - 类型安全
- **Vite** - 构建工具
- **TailwindCSS** - 样式框架
- **Lucide React** - 图标库
- **Axios** - HTTP客户端
- **Electron Builder** - 应用打包工具

## 📁 项目结构

```
desktop-client/
├── electron/
│   ├── main.ts           # Electron主进程
│   └── preload.ts        # 预加载脚本（安全桥接）
├── src/
│   ├── components/       # React组件
│   ├── api/             # API调用
│   ├── types/           # TypeScript类型
│   ├── App.tsx          # 主应用组件
│   ├── App.css          # 应用样式
│   ├── main.tsx         # 应用入口
│   └── index.css        # 全局样式
├── package.json         # 项目配置
├── tsconfig.json        # TypeScript配置
├── vite.config.ts       # Vite配置
└── tailwind.config.js   # TailwindCSS配置
```

## 🚀 快速开始

### 1. 安装依赖

```bash
cd desktop-client
npm install
```

### 2. 开发模式

启动开发服务器（需要后端API运行在 http://localhost:8125）：

```bash
npm run electron:dev
```

这将同时启动：
- Vite开发服务器（端口5173）
- Electron应用窗口

### 3. 构建应用

#### 构建所有平台

```bash
npm run build
```

#### 构建特定平台

```bash
# Windows
npm run build:win

# macOS
npm run build:mac

# Linux
npm run build:linux
```

构建产物位于 `release/` 目录。

## 🔧 核心功能

### 1. 品牌选择
- 多选品牌
- 全选/取消全选
- 实时显示已选品牌数量

### 2. 抓取模式
- **按品牌抓取**: 选择特定品牌进行抓取
- **按SKU列表抓取**: 按照sku.md文件顺序抓取所有SKU

### 3. 实时进度
- 进度条显示
- 当前品牌显示
- 已找到/已跳过统计
- 状态消息实时更新

### 4. 文件下载
- 一键下载XLSX文件
- 保存到本地指定位置
- 下载完成后打开文件所在文件夹

### 5. 桌面特性
- 原生窗口控制
- 系统托盘支持
- 文件系统访问
- 跨平台兼容

## 📡 API集成

桌面客户端通过HTTP调用后端API接口：

```typescript
// API基础URL配置
const API_BASE_URL = 'http://localhost:8125';

// 可用接口
- GET  /api/scraper/brands          // 获取品牌列表
- POST /api/scraper/start           // 启动抓取
- GET  /api/scraper/status          // 查询状态
- POST /api/scraper/stop            // 停止任务
- GET  /api/scraper/download/xlsx   // 下载文件
```

### 配置API地址

编辑 `src/api/config.ts`:

```typescript
export const API_BASE_URL = process.env.VITE_API_URL || 'http://localhost:8125';
```

或创建 `.env` 文件：

```
VITE_API_URL=http://localhost:8125
```

## 🔐 安全特性

### Context Isolation

使用 `contextBridge` 安全地暴露API给渲染进程：

```typescript
// electron/preload.ts
contextBridge.exposeInMainWorld('electronAPI', {
  saveFile: (defaultPath: string) => ipcRenderer.invoke('dialog:saveFile', defaultPath),
  downloadFile: (url: string, savePath: string) => ipcRenderer.invoke('download:file', url, savePath),
  showInFolder: (filePath: string) => ipcRenderer.invoke('file:showInFolder', filePath),
});
```

### 禁用Node集成

```typescript
webPreferences: {
  nodeIntegration: false,
  contextIsolation: true,
}
```

## 📦 打包配置

### Windows

生成 `.exe` 安装程序（NSIS）：

```json
"win": {
  "target": ["nsis"],
  "icon": "build/icon.ico"
}
```

### macOS

生成 `.dmg` 磁盘镜像：

```json
"mac": {
  "target": ["dmg"],
  "icon": "build/icon.icns"
}
```

### Linux

生成 `.AppImage` 可执行文件：

```json
"linux": {
  "target": ["AppImage"],
  "icon": "build/icon.png"
}
```

## 🎨 UI组件

### 主要组件

- **BrandSelector** - 品牌选择器
- **ControlPanel** - 控制面板
- **ProgressMonitor** - 进度监控
- **StatusBar** - 状态栏
- **DownloadButton** - 下载按钮

### 样式规范

使用TailwindCSS的 `@apply` 指令：

```css
.brand-item {
  @apply flex items-center gap-2 p-3 rounded-lg border border-gray-700 bg-gray-800 cursor-pointer transition-all hover:border-blue-500 hover:bg-gray-700;
}
```

## 🐛 调试

### 开发者工具

开发模式下自动打开DevTools：

```typescript
if (process.env.VITE_DEV_SERVER_URL) {
  mainWindow.webContents.openDevTools();
}
```

### 日志

主进程日志：
```typescript
console.log('Main process log');
```

渲染进程日志：
```typescript
console.log('Renderer process log');
```

## 📝 开发指南

### 添加新功能

1. 在 `src/components/` 创建新组件
2. 在 `src/api/` 添加API调用
3. 在 `electron/main.ts` 添加IPC处理（如需要）
4. 更新 `src/types/` 的TypeScript类型

### IPC通信

**主进程 → 渲染进程**:
```typescript
// main.ts
mainWindow.webContents.send('channel-name', data);
```

**渲染进程 → 主进程**:
```typescript
// preload.ts
ipcRenderer.invoke('channel-name', data);
```

## 🔄 更新策略

使用 `electron-updater` 实现自动更新：

```bash
npm install electron-updater
```

配置自动更新：
```typescript
import { autoUpdater } from 'electron-updater';

autoUpdater.checkForUpdatesAndNotify();
```

## 📋 系统要求

### 开发环境
- Node.js >= 18.0.0
- npm >= 9.0.0

### 运行环境
- Windows 10/11
- macOS 10.13+
- Ubuntu 18.04+

## 🚨 常见问题

### 1. Electron无法启动

检查端口是否被占用：
```bash
netstat -ano | findstr :5173
```

### 2. 构建失败

清除缓存重新安装：
```bash
rm -rf node_modules package-lock.json
npm install
```

### 3. API连接失败

确认后端服务已启动：
```bash
# 在项目根目录
python main.py
```

### 4. 打包后无法运行

检查 `package.json` 中的 `main` 字段：
```json
"main": "dist-electron/main.js"
```

## 📄 许可证

MIT License

## 🤝 贡献

欢迎提交Issue和Pull Request！

## 📞 支持

如有问题，请联系开发团队。
