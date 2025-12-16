import tushare as ts
import pandas as pd
import numpy as np
import datetime
import os
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.chart import BarChart, Reference, LineChart, Series

# 设置Tushare token
ts.set_token('3e24030e82f863fee084269e74b56a67d14a4d79940c79848b8ce09d')
pro = ts.pro_api()

# 从实时日线数据获取腾讯.py中导入函数
try:
    from 实时日线数据获取腾讯 import get_stocks_runtime
except ImportError:
    print("无法导入 get_stocks_runtime 函数，请确保 实时日线数据获取_腾讯.py 文件可用")

def get_last_trade_date():
    """
    获取最近的交易日期
    
    返回:
        str: YYYYMMDD格式的日期字符串
    """
    today = datetime.datetime.now()
    # 获取最近10天的交易日历，确保能覆盖最近的交易日
    start_date = (today - datetime.timedelta(days=10)).strftime('%Y%m%d')
    end_date = today.strftime('%Y%m%d')
    
    try:
        # 获取交易日历
        trade_cal = pro.trade_cal(exchange='', start_date=start_date, end_date=end_date)
        
        # 筛选出交易日
        trade_days = trade_cal[trade_cal['is_open'] == 1]['cal_date'].tolist()
        trade_days.sort(reverse=True)  # 按日期降序排序
        
        if trade_days:
            # 如果今天是交易日但还未收盘，返回上一个交易日
            if today.strftime('%Y%m%d') in trade_days and today.hour < 18:
                if len(trade_days) > 1:
                    return trade_days[1]  # 返回上一个交易日
                else:
                    return trade_days[0]  # 只有一个交易日，返回它
            else:
                return trade_days[0]  # 返回最近的交易日
    except Exception as e:
        print(f"获取交易日历出错: {str(e)}")
        # 如果无法获取交易日历，则简单返回昨天的日期
        return (today - datetime.timedelta(days=1)).strftime('%Y%m%d')

def analyze_limit_up_continuity(today_df=None, today_zt_codes=None):
    """
    分析涨停股票的连板率
    
    参数:
        today_df: DataFrame, 今日实时股票数据
        today_zt_codes: set, 今日涨停股票代码集合
    
    返回:
        dict: 包含连板率分析结果的字典
    """
    try:
        # 检查是否提供了实时数据
        if today_df is None or today_zt_codes is None:
            print("未提供实时数据，无法分析连板率")
            return None
        
        # 定义局部变量account_percent，专门用于连板率分析的输出展示
        # 这个变量只在函数内部使用，不影响外部的建议持仓计算
        account_percent = 1.0  # 初始为100%
        
        # 获取最近两个交易日的日期
        last_date = get_last_trade_date()
        
        # 获取前10个交易日的日期范围
        cal_start_date = (datetime.datetime.now() - datetime.timedelta(days=20)).strftime('%Y%m%d')
        
        # 获取交易日历
        trade_cal = pro.trade_cal(exchange='', start_date=cal_start_date, end_date=last_date)
        open_days = trade_cal[trade_cal['is_open'] == 1]['cal_date'].tolist()
        open_days.sort()
        
        # 确保有足够的交易日数据
        if len(open_days) < 2:
            print("交易日历数据不足，无法分析连板率")
            return None
        
        # 获取前一个交易日的日期，用于读取Excel文件
        yesterday_date = open_days[-1]  # 最新的交易日
        
        # 构建Excel文件路径
        excel_path = f"涨停分析结果/涨停分析_{yesterday_date}.xlsx"
        
        # 检查Excel文件是否存在
        if not os.path.exists(excel_path):
            print(f"未找到前一交易日({yesterday_date})的涨停分析Excel文件: {excel_path}")
            return None
        
        print(f"读取前一交易日({yesterday_date})的涨停分析Excel文件")
        
        # 从Excel文件中读取"按连板数排序"表格
        try:
            from openpyxl import load_workbook
            
            # 使用pandas读取Excel文件中的"按连板数排序"表
            day_before_data = pd.read_excel(excel_path, sheet_name="按连板数排序")
            
            if day_before_data.empty:
                print("'按连板数排序'表中没有数据")
                return None
                
            print(f"成功读取到{len(day_before_data)}只股票的连板数据")
            
        except Exception as e:
            print(f"读取Excel文件时出错: {str(e)}")
            import traceback
            traceback.print_exc()
            return None
        
        # 从Excel数据中获取不同连板级别的股票
        # 确保数据中有"当前连板数"列（对应Excel中的"当前连板数"列）
        if '当前连板数' in day_before_data.columns:
            current_consecutive_col = '当前连板数'
        elif 'current_consecutive' in day_before_data.columns:
            current_consecutive_col = 'current_consecutive'
        else:
            print("Excel数据中没有找到连板数相关列")
            return None
            
        # 股票代码列
        if '股票代码' in day_before_data.columns:
            ts_code_col = '股票代码'
        elif 'ts_code' in day_before_data.columns:
            ts_code_col = 'ts_code'
        else:
            print("Excel数据中没有找到股票代码列")
            return None
        
        # 按连板数分组股票
        continuity_stocks = {}
        for limit_times, group_data in day_before_data.groupby(current_consecutive_col):
            continuity_stocks[limit_times] = set(group_data[ts_code_col])
        
        # 计算各连板级别今日的连板情况
        continuity_rates = {}
        total_continuity_stocks = 0
        total_continued_stocks = 0
        
        for limit_times, stocks in continuity_stocks.items():
            # 筛选这些股票在今天是否继续涨停
            continued_stocks = stocks.intersection(today_zt_codes)
            
            # 计算连板率
            if len(stocks) > 0:
                rate = len(continued_stocks) / len(stocks)
                continuity_rates[limit_times] = {
                    'stocks_count': len(stocks),
                    'continued_count': len(continued_stocks),
                    'rate': rate,
                    'stock_list': list(stocks),
                    'continued_list': list(continued_stocks)
                }
                
                # 统计二板及以上的连板率 - 修正为limit_times >= 2
                if limit_times >= 2:  # 昨天是二板及以上，今天继续涨停就是三板及以上
                    total_continuity_stocks += len(stocks)
                    total_continued_stocks += len(continued_stocks)
        
        # 计算整体二板及以上连板率
        if total_continuity_stocks > 0:
            overall_continuity_rate = total_continued_stocks / total_continuity_stocks
        else:
            overall_continuity_rate = 0
            
        # 打印结果 - 只输出一次详细的连板率分析
        print("\n====== 连板率分析 ======")
        today_date = datetime.datetime.now().strftime('%Y%m%d')
        print(f"分析日期: {yesterday_date} 到 {today_date}(实时)")
        
        # 初始累计建议持仓比例，仅用于显示
        local_account_percent = 1.0
        cumulative_percent = local_account_percent * 100
        
        # 按连板数从高到低排序显示
        for limit_times, stats in sorted(continuity_rates.items(), reverse=True):
            if stats['rate'] < 0.38:
                adjustment_text = "降低30%仓位"
                cumulative_percent = max(0, cumulative_percent - 30)
            else:
                adjustment_text = "降低0%仓位"
            
            # 显示连板率、仓位调整和当前建议持仓
            print(f"{limit_times}板 -> {limit_times+1}板连板率: {stats['rate']*100:.2f}% ({stats['continued_count']}/{stats['stocks_count']}), {adjustment_text}, 目前建议持仓={cumulative_percent:.0f}%")
            
            if stats['continued_count'] > 0:
                # 使用字符串操作确保股票列表适当换行显示
                stock_list = stats['continued_list']
                if len(stock_list) > 10:
                    # 每行显示10个股票代码
                    stock_rows = []
                    for i in range(0, len(stock_list), 10):
                        stock_rows.append(", ".join(stock_list[i:i+10]))
                    stock_str = ",\n  ".join(stock_rows)
                else:
                    stock_str = ", ".join(stock_list)
                print(f"  继续涨停的股票: {stock_str}")
        
        # 显示整体二板及以上连板率
        print(f"\n二板及以上整体连板率: {overall_continuity_rate*100:.2f}% ({total_continued_stocks}/{total_continuity_stocks})")
        
        # 输出昨日2板及以上股票今日实时情况
        print("\n====== 昨日2板及以上股票今日实时情况 ======")
        
        # 收集所有2板及以上的股票及其连板数
        stocks_2ban_above_info = {}
        for limit_times, stats in continuity_rates.items():
            if limit_times >= 2:  # 2板及以上
                for stock_code in stats['stock_list']:
                    stocks_2ban_above_info[stock_code] = limit_times
        
        # 如果有2板及以上的股票
        if stocks_2ban_above_info:
            # 创建一个存储股票信息的列表
            stock_info_list = []
            
            # 遍历2板及以上的股票，获取涨跌幅信息
            for stock_code, limit_times in stocks_2ban_above_info.items():
                stock_data = today_df[today_df['ts_code'] == stock_code]
                if not stock_data.empty:
                    stock_row = stock_data.iloc[0]
                    # 获取股票名称和涨跌幅
                    stock_name = stock_row.get('name', '')
                    if not stock_name and 'code' in stock_row:
                        stock_name = f"股票{stock_row['code']}"  # 如果没有名称就用代码作为名称
                    
                    pct_change = stock_row['pct_change']
                    is_zt_today = stock_code in today_zt_codes
                    
                    # 添加到信息列表
                    stock_info_list.append({
                        'code': stock_code,
                        'name': stock_name,
                        'limit_times': limit_times,  # 保存昨日连板数
                        'pct_change': pct_change,
                        'is_zt': is_zt_today
                    })
            
            # 首先按昨日连板数从高到低排序，相同连板数的按涨跌幅从高到低排序
            stock_info_list.sort(key=lambda x: (-x['limit_times'], -x['pct_change']))
            
            # 统计涨停、上涨、下跌的数量
            zt_count = sum(1 for info in stock_info_list if info['is_zt'])
            up_count = sum(1 for info in stock_info_list if info['pct_change'] > 0 and not info['is_zt'])
            down_count = sum(1 for info in stock_info_list if info['pct_change'] <= 0)
            
            # 输出统计信息
            total_count = len(stock_info_list)
            print(f"昨日2板及以上共有{total_count}只股票")
            print(f"今日涨停: {zt_count}只, 上涨: {up_count}只, 下跌: {down_count}只")
            print(f"涨停比例: {zt_count/total_count*100:.2f}%")
            print(f"上涨比例: {(zt_count+up_count)/total_count*100:.2f}%")
            
            # 按连板数分组输出详细股票信息
            print("\n昨日2板及以上股票今日实时涨跌情况 (按昨日连板数从高到低排序):")
            current_limit_times = None
            for info in stock_info_list:
                # 如果连板数变了，输出一个分隔标题
                if current_limit_times != info['limit_times']:
                    current_limit_times = info['limit_times']
                    print(f"\n--- 昨日{current_limit_times}板股票 ---")
                
                # 输出股票信息
                zt_mark = "[涨停]" if info['is_zt'] else ""
                print(f"{info['code']} {info['name']}: {info['pct_change']:.2f}% {zt_mark}")
            
            # 根据涨停比例或上涨比例，判断2板及以上股票的整体表现
            if zt_count/total_count > 0.7:
                print("\n昨日2板及以上股票今日表现强势，多数继续涨停")
            elif (zt_count+up_count)/total_count > 0.7:
                print("\n昨日2板及以上股票今日表现较强，多数上涨")
            elif (zt_count+up_count)/total_count < 0.3:
                print("\n昨日2板及以上股票今日表现弱势，多数下跌")
            else:
                print("\n昨日2板及以上股票今日表现一般")
            
            # 分板数统计表现
            print("\n按昨日连板数统计今日表现:")
            board_stats = {}
            for info in stock_info_list:
                limit_times = info['limit_times']
                if limit_times not in board_stats:
                    board_stats[limit_times] = {'total': 0, 'zt': 0, 'up': 0, 'down': 0}
                
                board_stats[limit_times]['total'] += 1
                if info['is_zt']:
                    board_stats[limit_times]['zt'] += 1
                elif info['pct_change'] > 0:
                    board_stats[limit_times]['up'] += 1
                else:
                    board_stats[limit_times]['down'] += 1
            
            # 输出每个板数的统计
            for limit_times, stats in sorted(board_stats.items(), reverse=True):
                zt_rate = stats['zt'] / stats['total'] * 100
                up_rate = (stats['zt'] + stats['up']) / stats['total'] * 100
                print(f"昨日{limit_times}板: 共{stats['total']}只，涨停{stats['zt']}只({zt_rate:.2f}%)，上涨{stats['up']}只，整体上涨比例{up_rate:.2f}%")
        else:
            print("昨日没有2板及以上的股票")
        
        # 返回分析结果
        return {
            'date': yesterday_date,
            'today_date': today_date,
            'continuity_rates': continuity_rates,
            'overall_continuity_rate': overall_continuity_rate,
            'stocks_2ban_above_info': stocks_2ban_above_info,
            'stock_info_list': stock_info_list,
            'zt_count': zt_count,
            'up_count': up_count,
            'down_count': down_count,
            'total_count': total_count,
            'today_data': today_df  # 保存今日实时数据供其他函数使用
        }
        
    except Exception as e:
        print(f"分析连板率时出错: {str(e)}")
        import traceback
        traceback.print_exc()
        return None

def analyze_highest_limit_boards(today_df=None, today_zt_codes=None):
    """
    分析昨日最高板今日是否涨停
    
    参数:
        today_df: DataFrame, 今日实时股票数据
        today_zt_codes: set, 今日涨停股票代码集合
        
    返回:
        dict: 包含昨日最高板及今日涨停情况的分析结果
    """
    try:
        # 检查是否提供了实时数据
        if today_df is None or today_zt_codes is None:
            print("未提供实时数据，无法分析最高板")
            return {
                'highest_board_level': 0,
                'highest_board_stocks': [],
                'continued_stocks': [],
                'continued_rate': 0,
                'all_failed': True,
                'adjustment': 0
            }
        
        # 获取最近两个交易日的日期
        last_date = get_last_trade_date()
        
        # 获取前10个交易日的日期范围
        cal_start_date = (datetime.datetime.now() - datetime.timedelta(days=20)).strftime('%Y%m%d')
        
        # 获取交易日历
        trade_cal = pro.trade_cal(exchange='', start_date=cal_start_date, end_date=last_date)
        open_days = trade_cal[trade_cal['is_open'] == 1]['cal_date'].tolist()
        open_days.sort()
        
        # 确保有足够的交易日数据
        if len(open_days) < 2:
            print("交易日历数据不足，无法分析最高板")
            return None
            
        # 获取最近两个交易日
        yesterday_date = open_days[-1]
        
        # 构建Excel文件路径
        excel_path = f"涨停分析结果/涨停分析_{yesterday_date}.xlsx"
        
        # 检查Excel文件是否存在
        if not os.path.exists(excel_path):
            print(f"未找到前日({yesterday_date})的涨停分析Excel文件: {excel_path}")
            return {
                'highest_board_level': 0,
                'highest_board_stocks': [],
                'continued_stocks': [],
                'continued_rate': 0,
                'all_failed': True,
                'adjustment': 0
            }
        
        print(f"从Excel文件读取前日({yesterday_date})的涨停分析数据")
        
        # 从Excel文件中读取"按连板数排序"表格
        try:
            from openpyxl import load_workbook
            
            # 使用pandas读取Excel文件中的"按连板数排序"表
            day_before_data = pd.read_excel(excel_path, sheet_name="按连板数排序")
            
            if day_before_data.empty:
                print("'按连板数排序'表中没有数据")
                return {
                    'highest_board_level': 0,
                    'highest_board_stocks': [],
                    'continued_stocks': [],
                    'continued_rate': 0,
                    'all_failed': True,
                    'adjustment': 0
                }
                
            print(f"成功读取到{len(day_before_data)}只股票的连板数据")
            
        except Exception as e:
            print(f"读取Excel文件时出错: {str(e)}")
            import traceback
            traceback.print_exc()
            return {
                'highest_board_level': 0,
                'highest_board_stocks': [],
                'continued_stocks': [],
                'continued_rate': 0,
                'all_failed': True,
                'adjustment': 0
            }
        
        # 查找连板数列名
        if '当前连板数' in day_before_data.columns:
            consecutive_col = '当前连板数'
        elif 'current_consecutive' in day_before_data.columns:
            consecutive_col = 'current_consecutive'
        else:
            print("Excel数据中没有找到连板数相关列")
            return {
                'highest_board_level': 0,
                'highest_board_stocks': [],
                'continued_stocks': [],
                'continued_rate': 0,
                'all_failed': True,
                'adjustment': 0
            }
            
        # 查找股票代码列名
        if '股票代码' in day_before_data.columns:
            ts_code_col = '股票代码'
        elif 'ts_code' in day_before_data.columns:
            ts_code_col = 'ts_code'
        else:
            print("Excel数据中没有找到股票代码列")
            return {
                'highest_board_level': 0,
                'highest_board_stocks': [],
                'continued_stocks': [],
                'continued_rate': 0,
                'all_failed': True,
                'adjustment': 0
            }
            
        # 找出前日最高板的板数
        highest_board_level = day_before_data[consecutive_col].max()
            
        # 找出前日处于最高板的股票
        highest_board_stocks = day_before_data[day_before_data[consecutive_col] == highest_board_level][ts_code_col].tolist()
            
        # 查看这些最高板股票今日是否继续涨停
        continued_stocks = [stock for stock in highest_board_stocks if stock in today_zt_codes]
        
        # 计算最高板继续涨停的比例
        if highest_board_stocks:
            continued_rate = len(continued_stocks) / len(highest_board_stocks)
            all_failed = len(continued_stocks) == 0
        else:
            continued_rate = 0
            all_failed = True
                
        print(f"\n昨日最高板分析:")
        print(f"昨日最高板: {highest_board_level}板")
        print(f"最高板股票数量: {len(highest_board_stocks)}")
        print(f"其中今日继续涨停的数量: {len(continued_stocks)}")
        print(f"继续涨停比例: {continued_rate*100:.2f}%")
        print(f"是否全部未涨停: {'是' if all_failed else '否'}")
        
        # 定义最高板影响的仓位调整
        adjustment = 0
        current_holding = 100  # 假设初始持仓100%
        
        if all_failed and highest_board_stocks:
            adjustment = -20
            print(f"昨日所有最高板今日都未涨停，降低20%仓位, 目前建议持仓={current_holding+adjustment}%")
        else:
            # 最高板全部或部分涨停
            print(f"昨日最高板今日{'全部' if continued_rate == 1.0 else '部分'}涨停，降低0%仓位, 目前建议持仓={current_holding}%")
        
        return {
            'highest_board_level': highest_board_level,
            'highest_board_stocks': highest_board_stocks,
            'continued_stocks': continued_stocks,
            'continued_rate': continued_rate,
            'all_failed': all_failed,
            'adjustment': adjustment  # 添加仓位调整值到返回结果
        }
            
    except Exception as e:
        print(f"分析最高板时出错: {str(e)}")
        import traceback
        traceback.print_exc()
        # 返回默认值
        return {
            'highest_board_level': 0,
            'highest_board_stocks': [],
            'continued_stocks': [],
            'continued_rate': 0,
            'all_failed': True,
            'adjustment': 0
        }

def analyze_market_sentiment():
    """
    分析市场情绪并计算建议持仓比例
    
    返回:
        dict: 包含市场情绪分析和建议持仓比例
    """
    try:
        # 先获取实时股票数据，只获取一次
        print("\n正在获取实时股票数据...")
        today_df = get_stocks_runtime()
        
        if today_df is None or today_df.empty:
            print("未获取到股票数据")
            return None
            
        print(f"获取到 {len(today_df)} 只股票的实时数据")
        
        # 确保数据类型正确
        today_df['price'] = pd.to_numeric(today_df['price'], errors='coerce')
        today_df['price_zt'] = pd.to_numeric(today_df['price_zt'], errors='coerce')
        today_df['pre_close'] = pd.to_numeric(today_df['pre_close'], errors='coerce')
        
        # 处理实时数据，添加涨停标记和转换股票代码
        # 更高效的方式设置涨停标记
        today_df['is_zt'] = (abs(today_df['price'] - today_df['price_zt']) < 0.01)
        
        # 将腾讯数据中的股票代码转换为tushare格式
        def convert_code_to_tushare(code):
            if code.startswith('6'):
                return code + '.SH'
            else:
                return code + '.SZ'
        
        today_df['ts_code'] = today_df['code'].apply(convert_code_to_tushare)
        
        # 获取今日涨停的股票代码集合
        today_zt_codes = set(today_df[today_df['is_zt'] == True]['ts_code'])
        
        # 确保涨跌幅列为数值型
        today_df['pct_change'] = (today_df['price'] / today_df['pre_close'] - 1) * 100
        
        # 分析连板率
        print("\n正在分析连板率...")
        continuity_data = analyze_limit_up_continuity(today_df, today_zt_codes)
        
        if continuity_data:
            zt_contine_2ban = continuity_data['overall_continuity_rate']  # 二板及以上连板率
            print(f"二板及以上连板率: {zt_contine_2ban*100:.2f}%")
        else:
            print("未能获取连板率数据，使用默认值0.4")
            zt_contine_2ban = 0.4  # 使用默认值，避免程序出错
        
        # 分析昨日最高板今日是否涨停
        print("\n正在分析昨日最高板...")
        highest_board_data = analyze_highest_limit_boards(today_df, today_zt_codes)
        
        # 初始化持仓比例为100%和标记
        account_percent = 1.0
        result_txt = ""
        sc_tag = -1  # 市场情绪标记，默认-1
        tj_tag = -1  # 投机情绪标记，默认-1
        zb_tag = -1  # 连板情况标记，默认-1
        
        # 计算市场涨跌比
        all_num = len(today_df)
        up_num = len(today_df[today_df['pct_change'] > 0])
        down_num = len(today_df[today_df['pct_change'] < 0])
        flat_num = all_num - up_num - down_num
        
        # 统计涨停跌停比例 - 确保正确计算涨停数量
        up_10_num = len(today_df[today_df['is_zt'] == True])
        print(f"涨停个数: {up_10_num}")  # 添加调试输出，验证涨停数量
        
        down_10_num = len(today_df[today_df['pct_change'] <= -9.9])  # 近似跌停
        print(f"跌停个数: {down_10_num}")  # 添加调试输出
        
        if down_10_num == 0:  # 避免除以零
            down_10_num = 1
            
        # 计算涨跌比
        涨跌比 = float(up_num / all_num)
        
        print("\n====== 市场情绪分析 ======")
        
        # 分析市场情绪
        if 涨跌比 < 0.3:
            account_percent = account_percent - 0.3
            print(f'涨跌比={涨跌比:.2f}')
            print('(up_num / all_num) < 0.3 市场情绪看空！！！降低30%仓位')
            result_txt = result_txt + '(up_num / all_num) < 0.3 市场情绪看空！！！降低30%仓位\n'
            sc_tag = -1
        elif 涨跌比 < 0.6:
            account_percent = account_percent - 0.2
            print(f'涨跌比={涨跌比:.2f}')
            print('up_num / all_num < 0.6 市场情绪一般！！！降低20%仓位')
            sc_tag = 0
            result_txt = result_txt + '(up_num / all_num) < 0.6 市场情绪一般！！！降低20%仓位\n'
        else:
            print(f'涨跌比={涨跌比:.2f}')
            print('市场情绪看多！！！')
            result_txt = result_txt + '市场情绪看多！！！\n'
            sc_tag = 1
        
        # 分析投机情绪
        print("\n投机情绪分析:")
        zt_dt_ratio = up_10_num / down_10_num
        print(f"涨停/跌停 = {up_10_num}/{down_10_num} = {zt_dt_ratio:.2f}")
        
        if zt_dt_ratio < 5:
            account_percent = account_percent - 0.5
            print('up_10_num / down_10_num < 5 投机情绪看空,降低50%仓位')
            result_txt = result_txt + 'up_10_num / down_10_num < 5 投机情绪看空,降低50%仓位\n'
            tj_tag = 0
        elif zt_dt_ratio < 7:
            account_percent = account_percent - 0.2
            print('up_10_num / down_10_num < 7 投机情绪一般！！！降低20%仓位')
            result_txt = result_txt + 'up_10_num / down_10_num < 7 投机情绪一般！！！降低20%仓位\n'
            tj_tag = 0
        else:
            account_percent = account_percent
            print('投机情绪看多,zt_num/dt_num>7')
            result_txt = result_txt + '投机情绪看多,zt_num/dt_num>7\n'
            tj_tag = 1
        
        # 投机情绪和市场情绪组合分析
        print("\n====== 投机和市场情绪组合分析 ======")
        
        if tj_tag == 1 and sc_tag == 0:
            print('投机情绪强，市场一般')
            print('  整体板块情绪不强，资金轮动，主动进攻点给仓位：指数不好的时候强势股或板块，哪个板块先起来介入那个,主动进攻应该小于2板')
            qx_des2 = ('投机情绪强，市场一般，整体板块情绪不强，资金轮动，主动进攻点给仓位：指数不好的时候强势股或板块，哪个板块先起来介入那个,主动进攻应该小于2板')
            result_txt = result_txt + qx_des2 + '\n'
            
        if tj_tag == 1 and sc_tag == 1:
            print('如果昨天板块强势今天板块依然强势，那么：')
            print('1、低位超强前排；')
            print('2、高板块情绪点')
            print('3、换手核心板块效应：预判成分多点，走强就上；')
            print('4、如果强势股分歧厉害，有风险，那么低风险走强点就上仓位；')
            result_txt = result_txt + '如果昨天板块强势今天板块依然强势，那么低位超强前排，高板块情绪点，换手核心板块效应\n'
            
        if tj_tag == 0 and sc_tag == 1:
            print('如果强势板块龙头股分歧厉害，有风险，那么低风险走强点就上仓位')
            result_txt = result_txt + '如果强势板块龙头股分歧厉害，有风险，那么低风险走强点就上仓位\n'
        
        # 最高板分析
        print("\n====== 最高板分析 ======")
        
        if highest_board_data and highest_board_data['all_failed'] and highest_board_data['highest_board_stocks']:
            print("昨日所有最高板今日都未涨停，降低20%仓位")
            account_percent = account_percent - 0.2
            result_txt += "昨日所有最高板今日都未涨停，降低20%仓位\n"
        else:
            # 最高板全部或部分涨停
            continued_rate = highest_board_data.get('continued_rate', 0) if highest_board_data else 0
            if continued_rate == 1.0:
                print("昨日最高板今日全部涨停，降低0%仓位")
                result_txt += "昨日最高板今日全部涨停，降低0%仓位\n"
            else:
                print(f"昨日最高板今日部分涨停，降低0%仓位")
                result_txt += f"昨日最高板今日部分涨停，降低0%仓位\n"
        
        # 连板率分析总结
        print("\n====== 连板率分析总结 ======")
        
        if zt_contine_2ban < 0.38:
            print(f"二板及以上整体连板率 {zt_contine_2ban*100:.2f}% < 38%，连板率低，降低30%仓位")
            account_percent = account_percent - 0.3
            zb_tag = 1
            result_txt += f"二板及以上整体连板率 {zt_contine_2ban*100:.2f}% < 38%，连板率低，降低30%仓位\n"
        else:
            print(f"二板及以上整体连板率 {zt_contine_2ban*100:.2f}% >= 38%，连板率高，降低0%仓位")
            zb_tag = 0
            result_txt += f"二板及以上整体连板率 {zt_contine_2ban*100:.2f}% >= 38%，连板率高，降低0%仓位\n"
        
        # 确保持仓比例在合理范围内
        account_percent = max(0, min(account_percent, 1))
        
        # 保留这个重要的输出部分 - 确保它不会被删除
        print("\n====== 建议持仓比例 ======")
        print(f"建议持仓比例: {account_percent*100:.0f}%")
        print("原因:")
        
        # 添加市场情绪分析结果
        if sc_tag == 1:
            print(f"市场情绪看多！！！")
        elif sc_tag == 0:
            print(f"市场情绪一般！！！降低20%仓位")
        else:
            print(f"市场情绪看空！！！降低30%仓位")
        
        # 添加投机情绪分析结果
        if zt_dt_ratio < 5:
            print(f"up_10_num / down_10_num < 5 投机情绪看空,降低50%仓位")
        elif zt_dt_ratio < 7:
            print(f"up_10_num / down_10_num < 7 投机情绪一般！！！降低20%仓位")
        else:
            print(f"投机情绪看多,zt_num/dt_num>7")
        
        # 添加情绪组合分析结果
        if tj_tag == 1 and sc_tag == 0:
            print(f"投机情绪强，市场一般，整体板块情绪不强，资金轮动")
        elif tj_tag == 1 and sc_tag == 1:
            print(f"如果昨天板块强势今天板块依然强势，那么低位超强前排，高板块情绪点，换手核心板块效应")
        elif tj_tag == 0 and sc_tag == 1:
            print(f"如果强势板块龙头股分歧厉害，有风险，那么低风险走强点就上仓位")
        
        # 添加最高板分析结果
        if highest_board_data:
            if highest_board_data['all_failed'] and highest_board_data['highest_board_stocks']:
                print(f"昨日所有最高板今日都未涨停，降低20%仓位")
            else:
                continued_rate = highest_board_data.get('continued_rate', 0)
                if continued_rate == 1.0:
                    print(f"昨日最高板今日全部涨停，降低0%仓位")
                else:
                    print(f"昨日最高板今日部分涨停，降低0%仓位")
        
        # 添加整体连板率分析结果
        if zt_contine_2ban < 0.38:
            print(f"二板及以上整体连板率 {zt_contine_2ban*100:.2f}% < 38%，连板率低，降低30%仓位")
        else:
            print(f"二板及以上整体连板率 {zt_contine_2ban*100:.2f}% >= 38%，连板率高，降低0%仓位")
        
        # 添加各连板级别的分析结果
        if continuity_data and 'continuity_rates' in continuity_data:
            for limit_times, stats in sorted(continuity_data['continuity_rates'].items(), reverse=True):
                if stats['rate'] < 0.38:
                    print(f"{limit_times}板 -> {limit_times+1}板连板率: {stats['rate']*100:.2f}% < 38%，连板率低，如单独考虑将降低30%仓位")
                else:
                    print(f"{limit_times}板 -> {limit_times+1}板连板率: {stats['rate']*100:.2f}% >= 38%，连板率高，如单独考虑将降低0%仓位")
        
        print("\n✅ 市场情绪分析已完成")
        
        # 返回分析结果
        return {
            'continuity_data': continuity_data,
            'highest_board_data': highest_board_data,
            'up_count': up_num,
            'down_count': down_num,
            'flat_count': flat_num,
            'up_ratio': 涨跌比,
            'up_down_ratio': up_num / max(down_num, 1),
            'up_10_num': up_10_num,
            'down_10_num': down_10_num,
            'sc_tag': sc_tag,
            'tj_tag': tj_tag,
            'zb_tag': zb_tag,
            'account_percent': account_percent,
            'result_txt': result_txt,
            'today_data': today_df
        }
            
    except Exception as e:
        print(f"分析市场情绪时出错: {str(e)}")
        import traceback
        traceback.print_exc()
        return None

def save_analysis_to_excel(continuity_data, market_data, output_file=None):
    """
    将分析结果保存到Excel文件
    
    参数:
        continuity_data: dict, 连板率分析结果
        market_data: dict, 市场情绪分析结果
        output_file: str, 输出文件路径，默认为None时自动生成
        
    返回:
        str: 保存的文件路径
    """
    try:
        # 如果没有指定输出文件路径，则自动生成
        if output_file is None:
            # 获取当前日期
            date_str = datetime.datetime.now().strftime('%Y%m%d')
            
            # 创建市场分析子目录
            save_dir = "市场分析"
            if not os.path.exists(save_dir):
                os.makedirs(save_dir)
                
            # 设置输出文件路径
            output_file = f"{save_dir}/市场分析_{date_str}.xlsx"
        
        # 创建一个Excel工作簿
        wb = Workbook()
        
        # 删除默认的Sheet
        default_sheet = wb.active
        wb.remove(default_sheet)
        
        # 添加市场情绪工作表
        ws1 = wb.create_sheet("市场情绪分析")
        
        # 添加标题
        ws1.append(["市场情绪分析", "", ""])
        ws1.merge_cells('A1:C1')
        ws1['A1'].font = Font(bold=True, size=14)
        ws1['A1'].alignment = Alignment(horizontal="center")
        
        # 添加分析日期
        today_date = datetime.datetime.now().strftime('%Y-%m-%d')
        ws1.append(["分析日期", today_date])
        
        # 添加建议持仓比例
        account_percent = market_data.get('account_percent', 1.0)
        ws1.append(["建议持仓比例", f"{account_percent*100:.0f}%"])
        
        # 添加原因详细说明
        ws1.append([""])
        ws1.append(["持仓比例原因说明:"])
        
        result_txt = market_data.get('result_txt', '')
        for line in result_txt.split('\n'):
            if line.strip():
                ws1.append([line])
        
        # 添加市场统计数据
        ws1.append([""])
        ws1.append(["市场统计数据:"])
        
        ws1.append(["上涨家数", market_data.get('up_count', 0)])
        ws1.append(["下跌家数", market_data.get('down_count', 0)])
        ws1.append(["平盘家数", market_data.get('flat_count', 0)])
        ws1.append(["涨停家数", market_data.get('up_10_num', 0)])
        ws1.append(["跌停家数", market_data.get('down_10_num', 0)])
        ws1.append(["涨跌比", f"{market_data.get('up_down_ratio', 0):.2f}"])
        
        # 设置列宽
        ws1.column_dimensions['A'].width = 20
        ws1.column_dimensions['B'].width = 40
        
        # 添加连板率分析工作表
        if continuity_data:
            ws2 = wb.create_sheet("连板率分析")
            
            # 添加标题
            ws2.append(["连板率分析", "", "", ""])
            ws2.merge_cells('A1:D1')
            ws2['A1'].font = Font(bold=True, size=14)
            ws2['A1'].alignment = Alignment(horizontal="center")
            
            # 添加分析日期
            ws2.append(["分析日期", continuity_data.get('date', '')])
            
            # 添加整体连板率
            overall_rate = continuity_data.get('overall_continuity_rate', 0)
            ws2.append(["二板及以上整体连板率", f"{overall_rate*100:.2f}%"])
            
            # 添加各连板级别详情
            ws2.append([""])
            ws2.append(["连板级别", "连板率", "涨停股票数", "总股票数"])
            
            continuity_rates = continuity_data.get('continuity_rates', {})
            for limit_times, stats in sorted(continuity_rates.items(), reverse=True):
                rate = stats.get('rate', 0)
                continued_count = stats.get('continued_count', 0)
                stocks_count = stats.get('stocks_count', 0)
                
                ws2.append([f"{limit_times}板 -> {limit_times+1}板", 
                            f"{rate*100:.2f}%", 
                            continued_count, 
                            stocks_count])
            
            # 设置列宽
            ws2.column_dimensions['A'].width = 20
            ws2.column_dimensions['B'].width = 15
            ws2.column_dimensions['C'].width = 15
            ws2.column_dimensions['D'].width = 15
            
            # 添加2板及以上股票信息
            continuity_rates = continuity_data.get('continuity_rates', {})
            
            # 收集所有2板及以上的股票信息
            stocks_2ban_above = []
            
            for limit_times, stats in continuity_rates.items():
                if limit_times >= 2 and 'stock_list' in stats:
                    for stock_code in stats['stock_list']:
                        # 查找该股票在today_data中的数据
                        if 'today_data' in continuity_data:
                            today_data = continuity_data['today_data']
                            stock_row = today_data[today_data['ts_code'] == stock_code]
                            
                            if not stock_row.empty:
                                row = stock_row.iloc[0]
                                name = row.get('name', '')
                                pct_change = row.get('pct_change', 0)
                                is_zt = stock_code in stats.get('continued_list', [])
                                
                                stocks_2ban_above.append({
                                    'code': stock_code,
                                    'name': name,
                                    'limit_times': limit_times,
                                    'pct_change': pct_change,
                                    'is_zt': is_zt
                                })
                            else:
                                # 如果在today_data中找不到，只添加基本信息
                                stocks_2ban_above.append({
                                    'code': stock_code,
                                    'name': '',
                                    'limit_times': limit_times,
                                    'pct_change': 0,
                                    'is_zt': stock_code in stats.get('continued_list', [])
                                })
            
            # 添加昨日2板及以上股票今日表现工作表
            if stocks_2ban_above:
                ws3 = wb.create_sheet("2板及以上股票表现")
                
                # 添加标题
                ws3.append(["昨日2板及以上股票今日表现", "", "", "", ""])
                ws3.merge_cells('A1:E1')
                ws3['A1'].font = Font(bold=True, size=14)
                ws3['A1'].alignment = Alignment(horizontal="center")
                
                # 添加表头
                ws3.append(["股票代码", "股票名称", "昨日连板数", "今日涨跌幅(%)", "是否涨停"])
                
                # 设置表头样式
                header_font = Font(bold=True, color="FFFFFF")
                header_fill = PatternFill(start_color="4F81BD", end_color="4F81BD", fill_type="solid")
                
                for cell in ws3[2]:
                    cell.font = header_font
                    cell.fill = header_fill
                    cell.alignment = Alignment(horizontal="center")
                
                # 按昨日连板数从高到低排序
                stocks_2ban_above.sort(key=lambda x: (-x['limit_times'], x['code']))
                
                # 添加股票数据
                for stock in stocks_2ban_above:
                    ws3.append([
                        stock['code'],
                        stock['name'],
                        stock['limit_times'],
                        f"{stock['pct_change']:.2f}" if isinstance(stock['pct_change'], (int, float)) else "0.00",
                        "是" if stock['is_zt'] else "否"
                    ])
                
                # 设置列宽
                ws3.column_dimensions['A'].width = 15
                ws3.column_dimensions['B'].width = 15
                ws3.column_dimensions['C'].width = 15
                ws3.column_dimensions['D'].width = 15
                ws3.column_dimensions['E'].width = 10
        
        # 保存Excel文件
        wb.save(output_file)
        print(f"分析结果已保存至: {output_file}")
        return output_file
        
    except Exception as e:
        print(f"保存Excel文件时出错: {str(e)}")
        import traceback
        traceback.print_exc()
        return None

def check_and_run_limit_up_analysis():
    """
    检查涨停分析结果文件是否存在，如果不存在则先调用收盘连板数据分析.py
    
    返回:
        bool: 是否成功检查并确保分析文件存在
    """
    try:
        # 获取最近交易日期
        last_date = get_last_trade_date()
        
        # 构建涨停分析结果文件路径
        excel_path = f"涨停分析结果/涨停分析_{last_date}.xlsx"
        
        # 检查文件是否存在
        if not os.path.exists(excel_path):
            print(f"未找到涨停分析文件: {excel_path}")
            print("正在调用收盘连板数据分析.py生成涨停分析结果...")
            
            # 执行收盘连板数据分析.py
            try:
                import subprocess
                import sys
                
                # 获取当前Python解释器路径
                python_executable = sys.executable
                
                # 使用subprocess调用外部脚本
                result = subprocess.run([python_executable, "收盘连板数据分析.py"], 
                                        capture_output=True, 
                                        text=True)
                
                # 检查执行结果
                if result.returncode == 0:
                    print("收盘连板数据分析.py执行成功")
                    print(result.stdout)
                    
                    # 再次检查文件是否已生成
                    if os.path.exists(excel_path):
                        print(f"成功生成涨停分析文件: {excel_path}")
                        return True
                    else:
                        print(f"文件未生成，可能是日期不匹配或其他原因")
                        return False
                else:
                    print(f"收盘连板数据分析.py执行失败: {result.stderr}")
                    return False
            except Exception as e:
                print(f"调用收盘连板数据分析.py时出错: {str(e)}")
                return False
        else:
            print(f"找到涨停分析文件: {excel_path}")
            return True
    except Exception as e:
        print(f"检查涨停分析文件时出错: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    try:
        print("==== 开始短线情绪分析 ====")
        
        # 0. 检查涨停分析结果文件是否存在
        if not check_and_run_limit_up_analysis():
            print("未能找到或生成涨停分析文件，无法进行连板率分析")
            print("将继续分析市场情绪，但连板率分析可能不准确")
        
        # 1. 获取实时市场情绪分析
        print("\n执行市场情绪分析...")
        market_data = analyze_market_sentiment()
        
        if market_data:
            # 再次确保显示建议持仓比例
            print("\n====== 最终建议持仓比例 ======")
            print(f"建议持仓比例: {market_data['account_percent']*100:.0f}%")
            print(f"原因: {market_data['result_txt']}")
            
            # 3. 保存分析结果到Excel
            excel_path = save_analysis_to_excel(market_data['continuity_data'], market_data)
            print(f"\n分析结果已保存至Excel文件: {excel_path}")
        else:
            print("未能获取市场情绪分析数据")
            
    except Exception as e:
        print(f"执行短线情绪分析时出错: {str(e)}")
        import traceback
        traceback.print_exc()
