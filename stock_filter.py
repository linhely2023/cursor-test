#周期突破选股
import os
import pandas as pd
import tushare as ts
from datetime import datetime, timedelta
import time
import sys

# 初始化Tushare
pro = ts.pro_api('3e24030e82f863fee084269e74b56a67d14a4d79940c79848b8ce09d')

def get_previous_business_days(date_str, n=200):
    """
    获取指定日期的前n个交易日日期
    """
    target_date = datetime.strptime(date_str, '%Y%m%d')
    start_date = target_date - timedelta(days=1000)
    
    trade_dates = pro.trade_cal(exchange='SSE',
                                start_date=start_date.strftime('%Y%m%d'),
                                end_date=date_str)
    
    business_days = trade_dates[trade_dates['is_open'] == 1]['cal_date'].tolist()
    business_days.sort()
    
    return business_days[-(n + 1):] if len(business_days) >= n + 1 else business_days

def get_stock_names(stock_list):
    """
    获取股票名称
    """
    try:
        stock_names = {}
        batch_size = 500
        for i in range(0, len(stock_list), batch_size):
            batch_stocks = stock_list[i:i + batch_size]
            stock_info = pro.stock_basic(exchange='', list_status='L', fields='ts_code,name')
            stock_info = stock_info[stock_info['ts_code'].isin(batch_stocks)]
            stock_names.update(dict(zip(stock_info['ts_code'], stock_info['name'])))
            time.sleep(0.5)
        return stock_names
    except Exception as e:
        print(f"获取股票名称出错: {e}")
        return {}

def get_all_a_stocks():
    """
    获取所有A股股票代码
    """
    try:
        stock_info = pro.stock_basic(exchange='', list_status='L', fields='ts_code')
        stock_info = stock_info[~stock_info['ts_code'].str.startswith(('ST', '*ST'))]
        return stock_info['ts_code'].tolist()
    except Exception as e:
        print(f"获取A股列表出错: {e}")
        return []

def get_stock_price_data(stock_list, start_date, end_date):
    """
    获取股票价格数据
    """
    print(f"开始获取 {len(stock_list)} 只股票的数据...")
    all_data = []
    batch_size = 60
    
    total_batches = (len(stock_list) + batch_size - 1) // batch_size
    
    for i in range(0, len(stock_list), batch_size):
        current_batch = i // batch_size + 1
        sys.stdout.write(f"\r正在处理第 {current_batch}/{total_batches} 批数据...")
        sys.stdout.flush()
        
        batch_stocks = stock_list[i:i + batch_size]
        stock_codes = ','.join(batch_stocks)
        
        try:
            df = pro.daily(ts_code=stock_codes,
                           start_date=start_date,
                           end_date=end_date)
            if not df.empty:
                all_data.append(df)
            time.sleep(0.3)
        except Exception as e:
            print(f"\n获取股票批次数据出错: {e}")
            time.sleep(2)
            
    print("\n数据获取完成")
    if all_data:
        return pd.concat(all_data, ignore_index=True)
    else:
        return pd.DataFrame()

def find_high_point(stock_data, business_days, option):
    """
    找到相应时间段前的股票高点
    """
    periods = {
        1: (50, 60),
        2: (70, 90),
        3: (90, 120),
        4: (120, 150)
    }
    
    if option not in periods:
        return None, None
        
    start_days, end_days = periods[option]
    
    if len(business_days) <= end_days:
        return None, None
        
    start_index = len(business_days) - end_days - 1
    end_index = len(business_days) - start_days - 1
    
    if start_index < 0: start_index = 0
    if end_index >= len(business_days): end_index = len(business_days) - 1
    
    if start_index >= end_index: return None, None
    
    analysis_days = business_days[start_index:end_index + 1]
    analysis_data = stock_data[stock_data['trade_date'].isin(analysis_days)]
    
    if analysis_data.empty: return None, None
    
    try:
        max_close_idx = analysis_data['close'].idxmax()
        max_close = analysis_data.loc[max_close_idx, 'close']
        max_date = analysis_data.loc[max_close_idx, 'trade_date']
        return max_date, max_close
    except:
        return None, None

def check_condition(stock_data, stock_code, high_date, high_price, business_days):
    """
    检查是否满足条件
    """
    try:
        if high_date not in business_days: return False
        
        high_index = business_days.index(high_date)
        end_index = len(business_days) - 1
        intermediate_days = business_days[high_index + 1:end_index + 1]
        
        if not intermediate_days: return False
        
        # 检查中间日期的价格
        subset = stock_data[(stock_data['ts_code'] == stock_code) & 
                           (stock_data['trade_date'].isin(intermediate_days[:-1]))]
        
        if not subset.empty:
            if (subset['close'] >= high_price).any():
                return False
                
        # 检查最后一天
        last_day = intermediate_days[-1]
        last_day_data = stock_data[(stock_data['ts_code'] == stock_code) &
                                   (stock_data['trade_date'] == last_day)]
                                   
        if not last_day_data.empty:
            last_close = last_day_data.iloc[0]['close']
            if last_close > high_price:
                return True
                
        return False
    except:
        return False

def filter_stocks_by_condition(stock_data, business_days, option):
    """
    筛选股票
    """
    result_stocks = []
    high_points = {}
    
    all_stocks = stock_data['ts_code'].unique()
    print(f"开始筛选 {len(all_stocks)} 只股票...")
    
    for i, stock in enumerate(all_stocks):
        if i % 100 == 0:
            sys.stdout.write(f"\r正在筛选: {i}/{len(all_stocks)}")
            sys.stdout.flush()
            
        stock_specific_data = stock_data[stock_data['ts_code'] == stock]
        high_date, high_price = find_high_point(stock_specific_data, business_days, option)
        
        if high_date is None: continue
        
        if check_condition(stock_data, stock, high_date, high_price, business_days):
            result_stocks.append(stock)
            high_points[stock] = (high_date, high_price)
            
    print(f"\n筛选完成")
    return result_stocks, high_points

def get_stock_realinfo(stock):
    """
    获取股票实时行情
    """
    try:
        df = ts.realtime_quote(ts_code=stock)
        return df
    except:
        return None

def display_detailed_info(final_stocks, high_points, stock_data, business_days, option):
    """
    显示详细信息 (已修正涨幅计算逻辑)
    """
    if not final_stocks:
        print("没有找到符合条件的股票")
        return

    stock_names = get_stock_names(final_stocks)
    current_day = business_days[-1]
    
    option_desc = {
        1: "50-60个交易日前",
        2: "70-90个交易日前",
        3: "90-120个交易日前",
        4: "120-150个交易日前"
    }.get(option, "未知")

    stock_info_list = []
    print(f"\n正在获取 {len(final_stocks)} 只股票的实时行情...")

    for stock in final_stocks:
        stock_name = stock_names.get(stock, "未知")
        high_date, high_price = high_points.get(stock, ("未知", 0))
        
        current_close = 0
        pre_close = 0
        
        # 优先使用实时数据
        realtime_data = get_stock_realinfo(stock)
        
        if realtime_data is not None and not realtime_data.empty:
            current_close = pd.to_numeric(realtime_data['PRICE'].iloc[0], errors='coerce')
            pre_close = pd.to_numeric(realtime_data['PRE_CLOSE'].iloc[0], errors='coerce')
        
        # 实时获取失败则回退历史数据
        if current_close == 0 or pd.isna(current_close):
            current_data = stock_data[(stock_data['ts_code'] == stock) & 
                                    (stock_data['trade_date'] == current_day)]
            if not current_data.empty:
                current_close = current_data.iloc[0]['close']
                # 尝试获取昨收 (历史数据可能需要计算)
                # 这里简单处理：如果拿不到pre_close，就无法计算实时涨幅
                pre_close = current_data.iloc[0]['pre_close'] if 'pre_close' in current_data.columns else 0

        # 1. 计算当日实时涨幅 (Real-time Change)
        if pre_close > 0:
            daily_pct_change = ((current_close - pre_close) / pre_close) * 100
        else:
            daily_pct_change = 0
            
        # 2. 计算突破历史高点的幅度 (Breakthrough Ratio)
        if high_price > 0:
            breakthrough_pct = ((current_close - high_price) / high_price) * 100
        else:
            breakthrough_pct = 0

        stock_info_list.append({
            'stock': stock,
            'name': stock_name,
            'high_date': high_date,
            'high_price': high_price,
            'current_close': current_close,
            'daily_pct_change': daily_pct_change,       # 当日涨幅
            'breakthrough_pct': breakthrough_pct        # 突破幅度
        })
        time.sleep(0.05) # 稍微限流

    # 🔥 按【当日涨幅】从高到低排序
    stock_info_list.sort(key=lambda x: x['daily_pct_change'], reverse=True)

    print(f"\n✅ 筛选结果 (高点来自{option_desc}) - 按今日涨幅排序:")
    print("代码\t名称\t\t高点日期\t高点价\t现价\t今日涨幅\t突破幅度")
    print("-" * 90)
    for info in stock_info_list:
        name_display = info['name'][:8]
        # 格式化输出 (名称左对齐，数字右对齐)
        print(f"{info['stock']}\t{name_display:<8}\t{info['high_date']}\t{info['high_price']:.2f}\t{info['current_close']:.2f}\t{info['daily_pct_change']:>.2f}%\t\t{info['breakthrough_pct']:>.2f}%")

def main():
    target_date = datetime.now().strftime('%Y%m%d')
    print(f"今日日期: {target_date}")
    
    print("\n请选择要分析的时间段：")
    print("1. 50-60个交易日前的高点")
    print("2. 70-90个交易日前的高点")
    print("3. 90-120个交易日前的高点")
    print("4. 120-150个交易日前的高点")
    
    try:
        choice = int(input("请输入选项 (1-4): "))
        if not 1 <= choice <= 4: raise ValueError
    except:
        print("输入无效，默认选择 1")
        choice = 1

    required_days = {1: 70, 2: 100, 3: 130, 4: 160}.get(choice, 70)
    business_days = get_previous_business_days(target_date, required_days)
    
    if len(business_days) < required_days - 5:
        print("交易日数据不足，退出")
        return

    print(f"分析区间: {business_days[0]} 到 {business_days[-1]}")
    
    all_stocks = get_all_a_stocks()
    # sample_stocks = all_stocks[:500] # 调试用前500只
    sample_stocks = all_stocks # 全量跑
    
    stock_data = get_stock_price_data(sample_stocks, business_days[0], business_days[-1])
    
    if stock_data.empty: return
    
    result_stocks, high_points = filter_stocks_by_condition(stock_data, business_days, choice)
    
    display_detailed_info(result_stocks, high_points, stock_data, business_days, choice)

if __name__ == "__main__":
    main()

