import { useState, useEffect } from 'react';
import { Download, Play, Square, RefreshCw, CheckCircle2, XCircle, Loader2 } from 'lucide-react';
import { scraperApi } from './api';
import type { ScraperStatus } from './types';
import './App.css';

function App() {
  const [brands, setBrands] = useState<string[]>([]);
  const [selectedBrands, setSelectedBrands] = useState<string[]>([]);
  const [scrapeAllSku, setScrapeAllSku] = useState(false);
  const [status, setStatus] = useState<ScraperStatus>({
    running: false,
    progress: 0,
    total: 0,
    current_brand: '',
    message: '未开始',
    error: null,
    completed: false,
    found: 0,
    skipped: 0,
  });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    loadBrands();
  }, []);

  useEffect(() => {
    let interval: NodeJS.Timeout | null = null;
    
    if (status.running) {
      interval = setInterval(async () => {
        try {
          const response = await scraperApi.getStatus();
          setStatus(response.status);
          
          if (!response.status.running && response.status.completed) {
            if (interval) clearInterval(interval);
          }
        } catch (err) {
          console.error('Failed to fetch status:', err);
        }
      }, 1000);
    }

    return () => {
      if (interval) clearInterval(interval);
    };
  }, [status.running]);

  const loadBrands = async () => {
    try {
      setLoading(true);
      const brandList = await scraperApi.getBrands();
      setBrands(brandList);
      setError(null);
    } catch (err) {
      const errorMsg = err instanceof Error ? err.message : String(err);
      setError(`加载品牌列表失败: ${errorMsg}。请确保后端服务已启动 (http://localhost:8125)`);
      console.error('Failed to load brands:', err);
      // 即使失败也设置一个空数组，避免界面崩溃
      setBrands([]);
    } finally {
      setLoading(false);
    }
  };

  const handleBrandToggle = (brand: string) => {
    setSelectedBrands(prev =>
      prev.includes(brand)
        ? prev.filter(b => b !== brand)
        : [...prev, brand]
    );
  };

  const handleSelectAll = () => {
    if (selectedBrands.length === brands.length) {
      setSelectedBrands([]);
    } else {
      setSelectedBrands([...brands]);
    }
  };

  const handleStart = async () => {
    if (!scrapeAllSku && selectedBrands.length === 0) {
      setError('请至少选择一个品牌或启用"抓取全部SKU"');
      return;
    }

    try {
      setLoading(true);
      setError(null);
      const response = await scraperApi.startScraping(selectedBrands, scrapeAllSku);
      
      if (response.success) {
        setStatus(prev => ({ ...prev, running: true, message: '任务已启动' }));
      } else {
        setError(response.message || '启动失败');
      }
    } catch (err) {
      setError('启动抓取任务失败');
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const handleStop = async () => {
    try {
      await scraperApi.stopScraping();
      setStatus(prev => ({ ...prev, running: false, message: '任务已停止' }));
    } catch (err) {
      setError('停止任务失败');
      console.error(err);
    }
  };

  const handleDownload = async () => {
    try {
      // 检查是否在Electron环境中
      if (window.electronAPI) {
        // 使用Electron的保存对话框
        const savePath = await window.electronAPI.saveFile('mobile_prices_out.xlsx');
        
        if (savePath) {
          setLoading(true);
          const url = scraperApi.getDownloadUrl();
          const result = await window.electronAPI.downloadFile(url, savePath);
          
          if (result.success && result.path) {
            // 下载成功，打开文件所在文件夹
            await window.electronAPI.showInFolder(result.path);
            setError(null);
          } else {
            setError(result.error || '下载失败');
          }
          setLoading(false);
        }
      } else {
        // Web环境，使用浏览器下载
        const url = scraperApi.getDownloadUrl();
        window.open(url, '_blank');
      }
    } catch (err) {
      setError('下载文件失败: ' + String(err));
      setLoading(false);
    }
  };

  const progressPercentage = status.total > 0 
    ? Math.round((status.progress / status.total) * 100) 
    : 0;

  return (
    <div className="app-container">
      <div className="max-w-6xl mx-auto px-4 py-8">
        <header className="mb-8">
          <h1 className="text-4xl font-bold text-white mb-2">
            MediaMarkt 手机价格爬虫
          </h1>
          <p className="text-gray-400">
            选择品牌并开始抓取手机价格数据
          </p>
        </header>

        {error && (
          <div className="error-banner">
            <XCircle className="w-5 h-5" />
            <span>{error}</span>
            <button onClick={() => setError(null)} className="ml-auto">
              ✕
            </button>
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2">
            <div className="card">
              <div className="card-header">
                <h2 className="text-xl font-semibold text-white">品牌选择</h2>
                <div className="flex gap-2">
                  <button
                    onClick={handleSelectAll}
                    className="btn-secondary"
                    disabled={loading || status.running}
                  >
                    {selectedBrands.length === brands.length ? '取消全选' : '全选'}
                  </button>
                  <button
                    onClick={loadBrands}
                    className="btn-secondary"
                    disabled={loading || status.running}
                  >
                    <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
                  </button>
                </div>
              </div>

              <div className="brand-grid">
                {brands.map(brand => (
                  <label
                    key={brand}
                    className={`brand-item ${
                      selectedBrands.includes(brand) ? 'brand-item-selected' : ''
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={selectedBrands.includes(brand)}
                      onChange={() => handleBrandToggle(brand)}
                      disabled={loading || status.running || scrapeAllSku}
                      className="checkbox"
                    />
                    <span className="text-sm font-medium">{brand}</span>
                  </label>
                ))}
              </div>

              <div className="mt-4 p-4 bg-gray-800 rounded-lg">
                <label className="flex items-center gap-3 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={scrapeAllSku}
                    onChange={(e) => setScrapeAllSku(e.target.checked)}
                    disabled={loading || status.running}
                    className="checkbox"
                  />
                  <div>
                    <div className="text-white font-medium">抓取全部SKU</div>
                    <div className="text-sm text-gray-400">
                      按照 sku.md 文件中的顺序抓取所有SKU（忽略品牌选择）
                    </div>
                  </div>
                </label>
              </div>
            </div>
          </div>

          <div className="lg:col-span-1">
            <div className="card">
              <div className="card-header">
                <h2 className="text-xl font-semibold text-white">控制面板</h2>
              </div>

              <div className="space-y-4">
                {!status.running ? (
                  <button
                    onClick={handleStart}
                    disabled={loading || (!scrapeAllSku && selectedBrands.length === 0)}
                    className="btn-primary w-full"
                  >
                    <Play className="w-5 h-5" />
                    开始抓取
                  </button>
                ) : (
                  <button
                    onClick={handleStop}
                    className="btn-danger w-full"
                  >
                    <Square className="w-5 h-5" />
                    停止抓取
                  </button>
                )}

                <button
                  onClick={handleDownload}
                  disabled={!status.completed && status.progress === 0}
                  className="btn-success w-full"
                >
                  <Download className="w-5 h-5" />
                  下载 XLSX
                </button>

                <div className="stats-grid">
                  <div className="stat-item">
                    <div className="stat-label">已找到</div>
                    <div className="stat-value text-green-400">{status.found}</div>
                  </div>
                  <div className="stat-item">
                    <div className="stat-label">已跳过</div>
                    <div className="stat-value text-yellow-400">{status.skipped}</div>
                  </div>
                </div>
              </div>
            </div>

            <div className="card mt-6">
              <div className="card-header">
                <h2 className="text-xl font-semibold text-white">进度</h2>
                {status.running && (
                  <Loader2 className="w-5 h-5 text-blue-400 animate-spin" />
                )}
                {status.completed && (
                  <CheckCircle2 className="w-5 h-5 text-green-400" />
                )}
              </div>

              <div className="space-y-4">
                <div>
                  <div className="flex justify-between text-sm mb-2">
                    <span className="text-gray-400">进度</span>
                    <span className="text-white font-medium">
                      {status.progress} / {status.total} ({progressPercentage}%)
                    </span>
                  </div>
                  <div className="progress-bar">
                    <div
                      className="progress-fill"
                      style={{ width: `${progressPercentage}%` }}
                    />
                  </div>
                </div>

                {status.current_brand && (
                  <div>
                    <div className="text-sm text-gray-400 mb-1">当前品牌</div>
                    <div className="text-white font-medium">{status.current_brand}</div>
                  </div>
                )}

                <div>
                  <div className="text-sm text-gray-400 mb-1">状态</div>
                  <div className={`text-sm font-medium ${
                    status.error ? 'text-red-400' : 
                    status.completed ? 'text-green-400' : 
                    status.running ? 'text-blue-400' : 
                    'text-gray-400'
                  }`}>
                    {status.error || status.message}
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export default App;
