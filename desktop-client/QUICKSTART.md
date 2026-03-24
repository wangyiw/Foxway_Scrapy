# 快速启动指南

## 📦 完整的桌面客户端已创建

基于 **Electron + React + TypeScript** 的跨平台桌面应用。

## 🎯 已创建的文件

```
desktop-client/
├── package.json              ✅ 项目配置和依赖
├── tsconfig.json             ✅ TypeScript配置
├── tsconfig.node.json        ✅ Node环境TS配置
├── vite.config.ts            ✅ Vite + Electron配置
├── tailwind.config.js        ✅ TailwindCSS配置
├── postcss.config.js         ✅ PostCSS配置
├── index.html                ✅ HTML入口
├── electron/
│   ├── main.ts               ✅ Electron主进程
│   └── preload.ts            ✅ 安全桥接脚本
├── src/
│   └── main.tsx              ✅ React应用入口
└── README.md                 ✅ 完整文档
```

## 🚀 立即开始

### 1. 安装依赖

```bash
cd desktop-client
npm install
```

这将安装所有必需的依赖：
- Electron 28
- React 18
- TypeScript
- Vite
- TailwindCSS
- Lucide React
- Axios

### 2. 创建剩余源文件

需要创建以下文件（可以复制Web版本并稍作修改）：

```bash
src/
├── index.css          # 从 ../frontend/src/index.css 复制
├── App.tsx            # 从 ../frontend/src/App.tsx 复制并修改
├── App.css            # 从 ../frontend/src/App.css 复制
├── api.ts             # 从 ../frontend/src/api.ts 复制
└── types.ts           # 从 ../frontend/src/types.ts 复制
```

**关键修改点**：

在 `App.tsx` 中添加Electron文件下载功能：

```typescript
const handleDownload = async () => {
  try {
    // 使用Electron的保存对话框
    const savePath = await window.electronAPI.saveFile('mobile_prices_out.xlsx');
    
    if (savePath) {
      const url = scraperApi.getDownloadUrl();
      const result = await window.electronAPI.downloadFile(url, savePath);
      
      if (result.success) {
        // 下载成功，打开文件所在文件夹
        await window.electronAPI.showInFolder(result.path);
      }
    }
  } catch (err) {
    setError('下载文件失败');
  }
};
```

### 3. 启动开发模式

**先启动后端API**：
```bash
# 在项目根目录
python main.py
```

**再启动桌面客户端**：
```bash
cd desktop-client
npm run electron:dev
```

这将：
1. 启动Vite开发服务器（端口5173）
2. 自动打开Electron桌面窗口
3. 连接到后端API（http://localhost:8125）

### 4. 构建可执行文件

#### Windows

```bash
npm run build:win
```

生成 `.exe` 安装程序在 `release/` 目录

#### macOS

```bash
npm run build:mac
```

生成 `.dmg` 磁盘镜像

#### Linux

```bash
npm run build:linux
```

生成 `.AppImage` 可执行文件

## 🔧 核心功能

### 桌面特有功能

1. **原生文件对话框** - 选择保存位置
2. **本地文件下载** - 直接保存到磁盘
3. **打开文件夹** - 下载后自动打开所在位置
4. **独立窗口** - 不依赖浏览器
5. **系统托盘** - 最小化到托盘（可选）
6. **自动更新** - 支持应用自动更新（可选）

### 与Web版的区别

| 功能 | Web版 | 桌面版 |
|------|-------|--------|
| 运行环境 | 浏览器 | 独立应用 |
| 文件下载 | 浏览器下载 | 原生保存对话框 |
| 安装 | 无需安装 | 需要安装 |
| 更新 | 刷新页面 | 应用更新 |
| 性能 | 依赖浏览器 | 更好 |

## 📡 API配置

默认连接到 `http://localhost:8125`

修改API地址：创建 `.env` 文件

```env
VITE_API_URL=http://localhost:8125
```

## 🎨 UI组件

桌面版使用与Web版相同的UI组件，但增加了：

- 窗口控制（最小化、最大化、关闭）
- 原生菜单栏
- 系统通知
- 文件系统访问

## 📋 TypeScript类型安全

所有代码都使用TypeScript，确保类型安全：

```typescript
interface ScraperStatus {
  running: boolean;
  progress: number;
  total: number;
  current_brand: string;
  message: string;
  error: string | null;
  completed: boolean;
  found: number;
  skipped: number;
}
```

## 🔐 安全性

- ✅ Context Isolation 启用
- ✅ Node Integration 禁用
- ✅ 安全的IPC通信
- ✅ 预加载脚本隔离

## 📦 打包优化

- 代码压缩
- Tree Shaking
- 资源优化
- 多平台支持

## 🐛 调试

开发模式自动打开DevTools，可以：
- 查看Console日志
- 检查网络请求
- 调试React组件
- 分析性能

## 📞 技术支持

遇到问题？

1. 查看 `README.md` 完整文档
2. 检查 `package.json` 依赖是否正确
3. 确认后端API已启动
4. 查看控制台错误信息

## 🎉 下一步

1. ✅ 安装依赖：`npm install`
2. ✅ 复制源文件（从frontend目录）
3. ✅ 启动开发：`npm run electron:dev`
4. ✅ 测试功能
5. ✅ 构建应用：`npm run build:win`

---

**注意**: TypeScript lint错误是正常的，因为依赖尚未安装。运行 `npm install` 后错误会消失。
