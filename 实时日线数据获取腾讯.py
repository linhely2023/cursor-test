from gevent import monkey
monkey.patch_all()
import grequests
import time as time2
from flask import Flask, render_template, request
import pandas as pd
import numpy as np
import json, time, requests, datetime
import os
import pickle
from pandas import json_normalize
import tushare as ts
# 显示所有列
pd.set_option('display.max_columns', None)
# 显示所有行
pd.set_option('display.max_rows', None)
#设置显示长度
pd.set_option('display.width', 1200)
#sys.setdefaultencoding('utf-8')
ts.set_token('3e24030e82f863fee084269e74b56a67d14a4d79940c79848b8ce09d')
pro = ts.pro_api()

# 创建日线数据主目录和子目录
DATA_DIR = "日线数据"
CACHE_DIR = os.path.join(DATA_DIR, "缓存")
DAILY_DIR = os.path.join(DATA_DIR, "日线")

# 强制设置当前为交易时间的标志（仅用于测试）
FORCE_TRADING_TIME = True

# 确保目录存在
def ensure_dirs_exist():
    """确保所有必要的目录都存在"""
    for dir_path in [DATA_DIR, CACHE_DIR, DAILY_DIR]:
        if not os.path.exists(dir_path):
            os.makedirs(dir_path)
            print(f"已创建目录: {dir_path}")
        else:
            print(f"目录已存在: {dir_path}")

# 在脚本启动时确保目录存在
ensure_dirs_exist()

def is_trading_time():
    """判断当前是否为交易时间段（9:30-11:30或13:00-15:00）"""
    # 删除之前的强制模式检查
    
    now = datetime.datetime.now()
    # 判断是否为工作日
    weekday = now.weekday()
    if weekday >= 5:  # 周六日不交易
        return False
    
    # 判断是否在交易时间段内
    current_time = now.time()
    morning_start = datetime.time(9, 30)
    morning_end = datetime.time(11, 30)
    afternoon_start = datetime.time(13, 0)
    afternoon_end = datetime.time(15, 0)
    
    # 打印时间信息以便调试
    print(f"当前时间: {current_time}")
    print(f"上午交易时段: {morning_start}-{morning_end}")
    print(f"下午交易时段: {afternoon_start}-{afternoon_end}")
    
    is_trading = (morning_start <= current_time <= morning_end) or (afternoon_start <= current_time <= afternoon_end)
    print(f"是否在交易时段: {is_trading}")
    
    return is_trading

def is_after_trading_hours():
    """判断当前是否为交易日收盘后（15:00之后）"""
    # 删除之前的强制模式检查
    
    now = datetime.datetime.now()
    # 判断是否为工作日
    weekday = now.weekday()
    if weekday >= 5:  # 周六日不是交易日
        return False
    
    # 判断是否在收盘后（15:00之后）
    current_time = now.time()
    trading_end = datetime.time(15, 0)
    
    # 打印当前时间信息以便调试
    print(f"当前时间: {current_time}, 收盘时间: {trading_end}")
    print(f"是否收盘后: {current_time > trading_end}")
    
    if current_time > trading_end:
        return True
    return False

def get_cache_path():
    """获取缓存文件路径"""
    today = datetime.date.today().strftime('%Y%m%d')
    path = os.path.join(CACHE_DIR, f"stock_data_cache_{today}.pkl")
    # 打印路径以便检查
    print(f"缓存文件路径: {os.path.abspath(path)}")
    return path

def get_daily_data_path():
    """获取每日收盘数据文件路径"""
    today = datetime.date.today().strftime('%Y%m%d')
    path = os.path.join(DAILY_DIR, f"stock_data_{today}.xlsx")
    # 打印路径以便检查
    print(f"日线数据文件路径: {os.path.abspath(path)}")
    return path

def save_cache(df):
    """保存数据到缓存"""
    try:
        # 确保目录存在
        if not os.path.exists(CACHE_DIR):
            os.makedirs(CACHE_DIR)
            print(f"创建缓存目录: {CACHE_DIR}")
        
        cache_path = get_cache_path()
        cache_data = {
            'timestamp': datetime.datetime.now(),
            'data': df
        }
        with open(cache_path, 'wb') as f:
            pickle.dump(cache_data, f)
        print(f"缓存数据已保存至: {cache_path}")
        
        # 验证文件是否确实被创建
        if os.path.exists(cache_path):
            print(f"确认缓存文件已创建: {cache_path}")
            print(f"文件大小: {os.path.getsize(cache_path)} 字节")
        else:
            print(f"警告: 缓存文件未成功创建: {cache_path}")
    except Exception as e:
        print(f"保存缓存时出错: {str(e)}")
        import traceback
        traceback.print_exc()

def load_cache(max_age_seconds=90):
    """
    加载缓存数据，如果缓存存在且未过期
    
    参数:
        max_age_seconds: 缓存最大有效期（秒），None表示无限期有效
    """
    try:
        cache_path = get_cache_path()
        if os.path.exists(cache_path):
            print(f"缓存文件存在: {cache_path}")
            print(f"文件大小: {os.path.getsize(cache_path)} 字节")
            
            with open(cache_path, 'rb') as f:
                cache_data = pickle.load(f)
            
            # 检查缓存是否过期
            cache_time = cache_data['timestamp']
            now = datetime.datetime.now()
            cache_age_seconds = (now - cache_time).total_seconds()
            print(f"缓存年龄: {cache_age_seconds:.1f}秒")
            
            # 判断缓存是否有效
            if max_age_seconds is None:
                print("缓存没有时间限制，始终有效")
                cache_valid = True
            else:
                cache_valid = cache_age_seconds <= max_age_seconds
                print(f"缓存有效期限制: {max_age_seconds}秒")
            
            if cache_valid:
                print(f"使用缓存数据，缓存时间: {cache_time.strftime('%H:%M:%S')}, 数据条数: {len(cache_data['data'])}")
                return cache_data['data']
            else:
                print(f"缓存已过期，上次更新时间: {cache_time.strftime('%H:%M:%S')}, 已过期: {cache_age_seconds/60:.1f}分钟")
        else:
            print(f"缓存文件不存在: {cache_path}")
    except Exception as e:
        print(f"加载缓存时出错: {str(e)}")
        import traceback
        traceback.print_exc()
    
    return None

def save_daily_data(df):
    """保存收盘后的每日数据"""
    try:
        # 确保目录存在
        if not os.path.exists(DAILY_DIR):
            os.makedirs(DAILY_DIR)
            print(f"创建日线数据目录: {DAILY_DIR}")
        
        daily_path = get_daily_data_path()
        df.to_excel(daily_path, index=False)
        print(f"每日收盘数据已保存至: {daily_path}")
        
        # 验证文件是否确实被创建
        if os.path.exists(daily_path):
            print(f"确认日线数据文件已创建: {daily_path}")
            print(f"文件大小: {os.path.getsize(daily_path)} 字节")
        else:
            print(f"警告: 日线数据文件未成功创建: {daily_path}")
    except Exception as e:
        print(f"保存每日数据时出错: {str(e)}")
        import traceback
        traceback.print_exc()

def load_daily_data():
    """加载当日收盘数据，如果存在"""
    try:
        daily_path = get_daily_data_path()
        if os.path.exists(daily_path):
            print(f"日线数据文件存在: {daily_path}")
            print(f"文件大小: {os.path.getsize(daily_path)} 字节")
            
            df = pd.read_excel(daily_path, dtype={'code': str})
            print(f"已加载每日收盘数据，数据条数: {len(df)}")
            return df
        else:
            print(f"日线数据文件不存在: {daily_path}")
    except Exception as e:
        print(f"加载每日数据时出错: {str(e)}")
        import traceback
        traceback.print_exc()
    
    return None

def get_stocks_runtime():
    """获取实时股票数据，使用缓存和收盘数据优化"""
    print("\n" + "="*50)
    print("开始获取股票数据...")
    print(f"当前时间: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    # 检查目录结构
    ensure_dirs_exist()
    
    # 判断当前时间状态
    is_after_hours = is_after_trading_hours()
    is_trading = is_trading_time()
    
    print(f"交易时间检测结果:")
    print(f"- 是否收盘后: {is_after_hours}")
    print(f"- 是否交易时段: {is_trading}")
    
    # 1. 如果是收盘后，优先查找日线数据，不查找缓存
    if is_after_hours:
        print("当前为交易日收盘后时段，直接查找日线数据")
        daily_data = load_daily_data()
        if daily_data is not None:
            return daily_data
        print("未找到收盘数据，将获取并保存到日线目录")
    
    # 2. 如果是交易时间，查找缓存（3分钟内有效）
    elif is_trading:
        print("当前为交易时间段，查找3分钟内有效的缓存")
        cache_data = load_cache(max_age_seconds=90)  # 3分钟缓存
        if cache_data is not None:
            return cache_data
        print("缓存不存在或已过期，将获取新数据")
    
    # 3. 非交易时间（午休、盘前或周末），缓存长期有效
    else:
        print("当前为非交易时间段（盘前、午休或周末），查找缓存")
        cache_data = load_cache(max_age_seconds=None)  # 无过期时间限制
        if cache_data is not None:
            return cache_data
        print("缓存不存在，将获取新数据")
    
    # 获取新数据
    print("开始获取最新数据...")
    stockdf = pro.stock_basic(exchange='', list_status='L', 
                             fields='ts_code,name,industry,market,list_date')
    print(f'股票总数：{stockdf.shape[0]}')
    stocklist = list(stockdf['ts_code'].apply(lambda x: x.split('.')[0]))
    
    # 获取实时数据
    df = get_stock_realinfo_tengxun_v55(stocklist)
    
    # 保存数据
    if df is not None and not df.empty:
        print(f"获取到数据条数: {len(df)}")
        
        # 如果是收盘后，保存到日线目录
        if is_after_hours:
            save_daily_data(df)
            print("数据已保存到日线目录")
        # 其他情况保存到缓存
        else:
            save_cache(df)
            print("数据已保存到缓存目录")
    else:
        print("警告: 未获取到任何数据")
    
    return df

def get_stock_realinfo_tengxun_v55(stocklist):
    """从腾讯获取实时股票数据"""
    header = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/70.0.3538.102',
        'host': 'hq.sinajs.cn',
        'Referer': 'https://finance.sina.com.cn/'}

    today = datetime.date.today()
    time1 = datetime.datetime.today().strftime('%H:%M')
    urls = list()
    for stock in stocklist:
        if stock.startswith('6') or stock.startswith('5'):
            code = 'sh' + stock
        else:
            code = 'sz' + stock
        urls.append(code)
    f = lambda a: list(map(lambda b: a[b:b + 500], range(0, len(a), 500)))  # 修复map转换为list
    urlslist1 = f(urls)  # 将列表按照500个为一组进行分组变成二元组[[]]
    urlslist = list()

    for urlsindex1, url_stocklist in enumerate(urlslist1):  # url_stocklist是二元组中的一元组[]
        codes = str()
        for urlsindex2, url_stocklist2 in enumerate(url_stocklist):
            if urlsindex2 == 0:
                codes = str(codes) + str(url_stocklist2)
            else:
                codes = str(codes) + ',' + str(url_stocklist2)
        url = 'http://qt.gtimg.cn/' + 'q=' + codes
        urlslist.append(url)
    
    requests.adapters.DEFAULT_RETRIES = 5

    s = requests.session()
    s.keep_alive = False
    df = pd.DataFrame(columns=['date', 'time', 'code', 'name', 'price', 'pre_close', 'high', 'low',
                               'volume', 'open', 'vol_buy1', 'buy1', 'vol_sell1', 'sell1',
                               'price_zt', 'vol_out', 'vol_in'])
    
    stockindex = 0
    starttime = datetime.datetime.now()
    print(f"开始时间是: {starttime}")
    
    for urlsindex, url in enumerate(urlslist):
        try:
            res = requests.get(url)
            res.encoding = 'gbk'
        except:
            print('res = requests.get(url) 第一次失败后的except')
            time.sleep(10)
            try:
                res = requests.get(url, headers=header, timeout=30)
                res.encoding = 'gbk'
            except:
                print('res = requests.get(url, headers=header, timeout=30) 第二次失败后的except')
                time.sleep(60)
                res = requests.get(url, headers=header, timeout=60)
                res.encoding = 'gbk'
        
        stocks = res.text.split(';\n')
        for res in stocks:
            if res == '':
                continue
            try:
                parts = res.split('~')
                if len(parts) < 35:  # 确保有足够的数据
                    continue
                    
                stock = parts[2]
                stock_name = parts[1]
                stock_price_now = parts[3]
                stock_pre_close = parts[4]
                stock_open = parts[5]
                stock_vol_out = parts[7]
                stock_vol_in = parts[8]
                stock_high = parts[33]
                stock_low = parts[34]
                stock_volume = parts[6]
                b1_v = parts[10]
                buy1 = parts[9]
                a1_v = parts[20]
                sell1 = parts[19]
                stock_date = today
                stock_time = time1
                
                if stock[:3] == '688' or stock[:3] == '300' or stock[:3] == '699' or stock[:3] == '689':
                    price_zt = round(float(stock_pre_close) * 1.2, 2)
                else:
                    price_zt = round(float(stock_pre_close) * 1.1, 2)
                
                stock = np.array([[stock_date, stock_time, stock, stock_name, stock_price_now, stock_pre_close,
                                   stock_high, stock_low, stock_volume, stock_open, b1_v, buy1,
                                   a1_v, sell1, price_zt, stock_vol_out, stock_vol_in]])

                stock = pd.DataFrame(stock,
                                     columns=['date', 'time', 'code', 'name', 'price', 'pre_close', 'high', 'low',
                                              'volume', 'open', 'vol_buy1', 'buy1', 'vol_sell1', 'sell1',
                                              'price_zt', 'vol_out', 'vol_in'])
                
                stock.loc[:, ('open', 'price', 'high', 'low', 'volume', 'pre_close', 'vol_buy1', 'buy1', 'vol_sell1',
                             'sell1', 'price_zt', 'vol_out', 'vol_in')] = stock[
                    ['open', 'price', 'high', 'low', 'volume', 'pre_close', 'vol_buy1', 'buy1',
                     'vol_sell1', 'sell1', 'price_zt', 'vol_out', 'vol_in']].apply(pd.to_numeric)

            except Exception as e:
                print(f"处理股票数据时出错: {str(e)}")
                continue

            if stock['price_zt'].iloc[0] != 0:
                df = pd.concat([df, stock])
        
        stockindex += 1

    endtime = datetime.datetime.now()
    print(f"\n结束时间是: {endtime}")
    print(f"用时: {endtime - starttime}")
    print(f"获取股票数: {df.shape[0]}")
    
    return df

def simulate_trading_time(is_trading=True, is_after_trading=False):
    """设置是否模拟交易时间，用于测试"""
    global FORCE_TRADING_TIME
    FORCE_TRADING_TIME = is_trading
    print(f"已设置强制交易时间模式为: {is_trading}")

def convert_code_to_tushare(code):
    """
    将普通股票代码转换为tushare格式
    例如: 600001 -> 600001.SH
    """
    # 确保code是字符串类型
    code = str(code)
    if code.startswith('6'):
        return code + '.SH'
    else:
        return code + '.SZ'

if __name__ == "__main__":
    # 显示当前工作目录
    print(f"当前工作目录: {os.path.abspath(os.curdir)}")
    
    # 检查并创建目录结构
    ensure_dirs_exist()
    df1 = get_stocks_runtime()
    print (df1.head(3))
    '''
    # 设置为模拟交易时间模式（用于测试缓存）
    simulate_trading_time(is_trading=True)
    
    print("\n模拟首次获取数据并缓存...")
    df1 = get_stocks_runtime()
    if df1 is not None:
        print(f"首次获取数据条数: {len(df1)}")
    
    print("\n模拟3分钟内再次运行，应该使用缓存...")
    df2 = get_stocks_runtime()
    if df2 is not None:
        print(f"第二次获取数据条数: {len(df2)}")
    
    # 验证两次获取的数据是否相同
    if df1 is not None and df2 is not None:
        is_identical = df1.equals(df2)
        print(f"两次获取的数据是否相同: {is_identical}")
    
    # 模拟非交易时间获取数据
    simulate_trading_time(is_trading=False)
    print("\n模拟非交易时间获取数据...")
    df3 = get_stocks_runtime()
    if df3 is not None:
        print(f"非交易时间获取数据条数: {len(df3)}")
    
    print("\n程序执行完毕!")
    print(f"目录结构检查:")
    for dir_path in [DATA_DIR, CACHE_DIR, DAILY_DIR]:
        if os.path.exists(dir_path):
            print(f"目录 {dir_path} 存在")
            files = os.listdir(dir_path)
            if files:
                print(f"  包含文件: {', '.join(files)}")
            else:
                print(f"  目录为空")
        else:
            print(f"目录 {dir_path} 不存在")
    '''


 