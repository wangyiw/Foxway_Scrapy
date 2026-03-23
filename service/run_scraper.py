"""
MediaMarkt 手机价格爬虫 - 运行示例

使用方法：
1. 抓取所有品牌：python run_scraper.py --brands all
2. 抓取指定品牌：python run_scraper.py --brands Samsung Apple
3. 抓取单个品牌：python run_scraper.py --brands Samsung
"""

import argparse
from mobileSeaarch_v2 import MobileSearch


def main():
    parser = argparse.ArgumentParser(description='MediaMarkt 手机价格爬虫')
    parser.add_argument(
        '--brands',
        nargs='+',
        default=['all'],
        help='要抓取的品牌列表，使用 "all" 抓取所有品牌，或指定品牌名如: Samsung Apple'
    )
    parser.add_argument(
        '--output-dir',
        type=str,
        default=None,
        help='输出目录路径（可选）'
    )
    parser.add_argument(
        '--proxy-http',
        type=str,
        default=None,
        help='HTTP代理地址，如: http://127.0.0.1:7890'
    )
    parser.add_argument(
        '--proxy-https',
        type=str,
        default=None,
        help='HTTPS代理地址，如: http://127.0.0.1:7890'
    )
    parser.add_argument(
        '--sku-file',
        type=str,
        default=None,
        help='SKU列表文件路径，指定后将按文件中的顺序抓取数据'
    )
    
    args = parser.parse_args()
    
    # 创建爬虫实例
    scraper = MobileSearch(
        output_dir=args.output_dir,
        proxy_http=args.proxy_http,
        proxy_https=args.proxy_https,
        sku_file=args.sku_file
    )
    
    # 如果指定了SKU文件，按SKU列表顺序抓取
    if args.sku_file:
        scraper.run_by_sku_list(args.sku_file)
    else:
        # 处理品牌参数
        if len(args.brands) == 1 and args.brands[0].lower() == 'all':
            target_brands = 'all'
        else:
            target_brands = args.brands
        
        # 运行爬虫
        scraper.run(target_brands)


if __name__ == "__main__":
    main()
