import tushare as ts
import pandas as pd
import datetime
import numpy as np
import os
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils.dataframe import dataframe_to_rows
# 显示所有列
pd.set_option('display.max_columns', None)
# 显示所有行
pd.set_option('display.max_rows', None)
#设置显示长度
pd.set_option('display.width', 1200)
def get_current_trade_date():
    """
    确定当前交易日期。规则：
    1. 如果今天是交易日且时间在晚上6点之前，当前交易日=上一个交易日
    2. 如果今天是交易日且时间在晚上6点之后，当前交易日=今天
    3. 如果今天不是交易日，当前交易日=上一个最近的交易日
    
    返回: 交易日期格式为YYYYMMDD
    """
    pro = ts.pro_api()  # 获取tushare的pro接口
    
    # 获取当前日期和时间
    now = datetime.datetime.now()
    today = now.strftime('%Y%m%d')
    current_hour = now.hour
    
    # 获取交易日历数据，查看今天是否为交易日
    start_date = (now - datetime.timedelta(days=10)).strftime('%Y%m%d')  # 获取近10天的日历
    end_date = today
    
    trade_cal = pro.trade_cal(exchange='', start_date=start_date, end_date=end_date)
    
    # 找出最近的交易日
    trade_days = trade_cal[trade_cal['is_open'] == 1]['cal_date'].tolist()
    trade_days.sort()
    
    # 判断今天是否为交易日
    is_today_trade_day = today in trade_days
    
    if is_today_trade_day:
        if current_hour < 18:  # 6点前
            # 找出今天之前的最后一个交易日
            previous_trade_days = [day for day in trade_days if day < today]
            return previous_trade_days[-1] if previous_trade_days else trade_days[0]
        else:  # 6点后
            return today
    else:
        # 今天不是交易日，返回最近的一个交易日
        previous_trade_days = [day for day in trade_days if day < today]
        return previous_trade_days[-1] if previous_trade_days else trade_days[0]

def get_today_limit_up_stocks():
    """
    获取今日涨停股票数据，并添加股票名称信息
    
    返回: 涨停股票的DataFrame，包含名称等基本信息
    """
    # 获取当前交易日
    current_trade_date = get_current_trade_date()
    print(f"当前交易日: {current_trade_date}")
    
    # 调用tushare获取数据
    pro = ts.pro_api()
    df = pro.daily(trade_date=current_trade_date)
    
    if df.empty:
        print("没有获取到交易数据，请检查交易日期和API连接")
        return pd.DataFrame()
    
    # 处理股票代码前缀
    if 'ts_code' in df.columns:
        df['code_class'] = df['ts_code'].apply(lambda x: x.split('.')[0][:3])
    else:
        print("数据中找不到股票代码列，请检查数据结构")
        return pd.DataFrame()
    
    # 计算涨停价
    df['zt_price'] = df['pre_close'] * 1.1  # 默认涨停幅度为10%
    
    # 科创板、创业板和北交所股票涨停幅度为20%
    df.loc[df.code_class == '688', 'zt_price'] = df.loc[df.code_class == '688', 'pre_close'] * 1.2
    df.loc[df.code_class == '300', 'zt_price'] = df.loc[df.code_class == '300', 'pre_close'] * 1.2
    df.loc[df.code_class == '699', 'zt_price'] = df.loc[df.code_class == '699', 'pre_close'] * 1.2
    df.loc[df.code_class == '689', 'zt_price'] = df.loc[df.code_class == '689', 'pre_close'] * 1.2
    
    # 由于涨停价计算可能存在精度问题，设置一个极小的容差值
    tolerance = 0.01
    
    # 添加是否涨停的字段
    df['is_zt'] = (abs(df['close'] - df['zt_price']) < tolerance).apply(lambda x: '涨停' if x else '')
    
    # 筛选涨停的股票
    limit_up_stocks = df[df['is_zt'] == '涨停']
    
    # 如果有涨停股票，则获取股票名称等基本信息
    if not limit_up_stocks.empty and 'ts_code' in limit_up_stocks.columns:
        try:
            # 获取股票基本信息
            stock_list = pro.stock_basic(exchange='', list_status='L', 
                                         fields='ts_code,name,industry,market,list_date')
            
            # 合并涨停股票数据与基本信息
            if not stock_list.empty:
                limit_up_stocks = pd.merge(limit_up_stocks, 
                                           stock_list[['ts_code', 'name', 'industry', 'market']], 
                                           on='ts_code', how='left')
        except Exception as e:
            print(f"获取股票名称时出错: {str(e)}")
            print("继续使用不含名称的数据")
    
    return limit_up_stocks

def analyze_limit_up_history(limit_up_stocks, days=15):
    """
    分析最近交易日内股票的涨停板数量和连板情况
    
    参数:
        limit_up_stocks: DataFrame, 当日涨停股票数据
        days: int, 分析的历史交易日数量
    
    返回:
        包含涨停板数量和连板情况统计的DataFrame
    """
    if limit_up_stocks.empty:
        print("没有涨停股票数据")
        return pd.DataFrame()
    
    # 获取tushare接口
    pro = ts.pro_api()
    
    # 获取当前交易日及前N个交易日
    current_date = get_current_trade_date()
    
    # 获取交易日历
    end_date = current_date
    # 获取更长时间范围的交易日历，确保能找到足够的交易日
    cal_start_date = (datetime.datetime.now() - datetime.timedelta(days=60)).strftime('%Y%m%d')
    
    try:
        trade_cal = pro.trade_cal(exchange='', start_date=cal_start_date, end_date=end_date)
        # 找出开市的交易日
        open_days = trade_cal[trade_cal['is_open'] == 1]['cal_date'].tolist()
        open_days.sort()
        
        # 获取当前日期在交易日历中的位置
        if current_date in open_days:
            current_idx = open_days.index(current_date)
        else:
            print(f"当前日期 {current_date} 不在交易日历中")
            return pd.DataFrame()
        
        # 确保有足够的历史交易日
        if current_idx < days - 1:
            print(f"没有足够的历史交易日数据，只有 {current_idx + 1} 天")
            start_idx = 0
        else:
            start_idx = current_idx - (days - 1)
        
        # 获取分析的交易日期范围
        analyze_days = open_days[start_idx:(current_idx + 1)]
        start_date = analyze_days[0]
        
        print(f"分析时间范围: 从 {start_date} 到 {end_date}, 共 {len(analyze_days)} 个交易日")
        
        # 获取涨停股票的代码列表
        ts_codes = ','.join(limit_up_stocks['ts_code'].tolist())
        
        # 如果股票数量太多，可能需要分批获取数据
        if len(ts_codes) > 4000:  # Tushare API可能有字符长度限制
            print("涨停股票数量较多，分批获取历史数据...")
            ts_code_list = limit_up_stocks['ts_code'].tolist()
            batch_size = 50  # 每批处理的股票数量
            
            # 分批处理
            all_history_data = []
            for i in range(0, len(ts_code_list), batch_size):
                batch_codes = ','.join(ts_code_list[i:i+batch_size])
                batch_data = pro.daily(ts_code=batch_codes, start_date=start_date, end_date=end_date)
                all_history_data.append(batch_data)
                print(f"已获取 {i+min(batch_size, len(ts_code_list)-i)}/{len(ts_code_list)} 只股票的历史数据")
            
            # 合并所有批次的数据
            history_data = pd.concat(all_history_data)
        else:
            # 一次性获取所有股票的历史数据
            history_data = pro.daily(ts_code=ts_codes, start_date=start_date, end_date=end_date)
        
        if history_data.empty:
            print("未获取到历史数据")
            return pd.DataFrame()
        
        # 处理股票代码前缀
        history_data['code_class'] = history_data['ts_code'].apply(lambda x: x.split('.')[0][:3])
        
        # 计算涨停价
        history_data['zt_price'] = history_data['pre_close'] * 1.1  # 默认涨停幅度为10%
        
        # 科创板、创业板和北交所股票涨停幅度为20%
        history_data.loc[history_data.code_class == '688', 'zt_price'] = history_data.loc[history_data.code_class == '688', 'pre_close'] * 1.2
        history_data.loc[history_data.code_class == '300', 'zt_price'] = history_data.loc[history_data.code_class == '300', 'pre_close'] * 1.2
        history_data.loc[history_data.code_class == '699', 'zt_price'] = history_data.loc[history_data.code_class == '699', 'pre_close'] * 1.2
        history_data.loc[history_data.code_class == '689', 'zt_price'] = history_data.loc[history_data.code_class == '689', 'pre_close'] * 1.2
        
        # 计算是否涨停
        tolerance = 0.01
        history_data['is_limit_up'] = (abs(history_data['close'] - history_data['zt_price']) < tolerance)
        
        # 统计每只股票在分析期间的涨停次数
        limit_up_count = history_data[history_data['is_limit_up']].groupby('ts_code').size().reset_index(name='limit_up_count')
        
        # 分析连板情况
        # 首先按ts_code和trade_date排序
        history_data = history_data.sort_values(['ts_code', 'trade_date'])
        
        # 为每只股票创建一个连板计数器
        consecutive_data = []
        
        for ts_code in history_data['ts_code'].unique():
            # 获取该股票的所有数据
            stock_data = history_data[history_data['ts_code'] == ts_code].copy()
            
            # 初始化连板计数
            stock_data['consecutive_count'] = 0
            current_consecutive = 0
            
            # 计算连板天数
            for i, row in stock_data.iterrows():
                if row['is_limit_up']:
                    current_consecutive += 1
                else:
                    current_consecutive = 0
                stock_data.at[i, 'consecutive_count'] = current_consecutive
            
            # 获取最后一个交易日的连板天数
            if not stock_data.empty:
                last_day = stock_data.iloc[-1]
                max_consecutive = stock_data['consecutive_count'].max()
                
                consecutive_data.append({
                    'ts_code': ts_code,
                    'current_consecutive': last_day['consecutive_count'],
                    'max_consecutive': max_consecutive
                })
        
        # 创建连板数据DataFrame
        consecutive_df = pd.DataFrame(consecutive_data)
        
        # 合并数据
        result = pd.merge(limit_up_stocks, limit_up_count, on='ts_code', how='left')
        result = pd.merge(result, consecutive_df, on='ts_code', how='left')
        
        # 填充缺失值
        result['limit_up_count'] = result['limit_up_count'].fillna(0).astype(int)
        result['current_consecutive'] = result['current_consecutive'].fillna(0).astype(int)
        result['max_consecutive'] = result['max_consecutive'].fillna(0).astype(int)
        
        return result
        
    except Exception as e:
        print(f"分析涨停历史时出错: {str(e)}")
        import traceback
        traceback.print_exc()
        return pd.DataFrame()

def save_to_excel(result_df, current_date):
    """
    将分析结果保存到Excel文件
    
    参数:
        result_df: DataFrame, 包含分析结果的数据框
        current_date: str, 当前交易日期
    
    返回:
        str, 保存的文件路径
    """
    if result_df.empty:
        print("没有数据可保存")
        return None
    
    # 创建保存目录
    save_dir = "涨停分析结果"
    if not os.path.exists(save_dir):
        os.makedirs(save_dir)
    
    # 文件名
    file_name = f"{save_dir}/涨停分析_{current_date}.xlsx"
    
    try:
        # 创建一个Excel工作簿
        wb = Workbook()
        
        # 删除默认的Sheet
        default_sheet = wb.active
        wb.remove(default_sheet)
        
        # 添加按连板数排序的工作表
        ws1 = wb.create_sheet("按连板数排序")
        
        # 按当前连板数排序
        result_df_consecutive = result_df.sort_values(by='current_consecutive', ascending=False)
        
        # 确定要显示的列
        display_columns = ['ts_code', 'name', 'industry', 'close', 'current_consecutive', 
                           'max_consecutive', 'limit_up_count', 'amount', 'pct_chg', 'vol']
        display_columns = [col for col in display_columns if col in result_df_consecutive.columns]
        
        # 创建标题行
        column_names = {
            'ts_code': '股票代码',
            'name': '股票名称',
            'industry': '行业',
            'close': '收盘价',
            'current_consecutive': '当前连板数',
            'max_consecutive': '最大连板数',
            'limit_up_count': '涨停次数',
            'amount': '成交额(元)',
            'pct_chg': '涨跌幅(%)',
            'vol': '成交量(手)'
        }
        
        header_row = [column_names.get(col, col) for col in display_columns]
        ws1.append(header_row)
        
        # 设置表头样式
        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="4F81BD", end_color="4F81BD", fill_type="solid")
        header_alignment = Alignment(horizontal="center", vertical="center")
        
        for cell in ws1[1]:
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
        
        # 添加数据行
        for _, row in result_df_consecutive[display_columns].iterrows():
            data_row = [row[col] for col in display_columns]
            ws1.append(data_row)
        
        # 设置列宽 - 修复方法1：直接设置每列宽度
        for i, col_name in enumerate(display_columns, start=1):
            col_letter = chr(64 + i)  # A, B, C, ...
            ws1.column_dimensions[col_letter].width = 15  # 设置默认宽度
            
            # 针对特定列设置不同宽度
            if col_name == 'ts_code':
                ws1.column_dimensions[col_letter].width = 12
            elif col_name == 'name':
                ws1.column_dimensions[col_letter].width = 12
            elif col_name == 'industry':
                ws1.column_dimensions[col_letter].width = 20
        
        # 添加按涨停次数排序的工作表
        ws2 = wb.create_sheet("按涨停次数排序")
        
        # 按涨停次数排序
        result_df_count = result_df.sort_values(by='limit_up_count', ascending=False)
        
        # 添加标题行
        ws2.append(header_row)
        
        # 设置表头样式
        for cell in ws2[1]:
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
        
        # 添加数据行
        for _, row in result_df_count[display_columns].iterrows():
            data_row = [row[col] for col in display_columns]
            ws2.append(data_row)
        
        # 设置列宽 - 与第一个工作表使用相同的方法
        for i, col_name in enumerate(display_columns, start=1):
            col_letter = chr(64 + i)
            ws2.column_dimensions[col_letter].width = 15
            
            if col_name == 'ts_code':
                ws2.column_dimensions[col_letter].width = 12
            elif col_name == 'name':
                ws2.column_dimensions[col_letter].width = 12
            elif col_name == 'industry':
                ws2.column_dimensions[col_letter].width = 20
        
        # 添加统计信息工作表
        ws3 = wb.create_sheet("统计信息")
        
        # 添加标题 - 修复方法：先添加数据，后合并单元格
        ws3.append(["涨停分析统计信息", "", ""])
        ws3.merge_cells('A1:C1')
        ws3['A1'].font = Font(bold=True, size=14)
        ws3['A1'].alignment = Alignment(horizontal="center")
        
        # 添加基本统计信息
        ws3.append(["分析日期", current_date])
        ws3.append(["涨停股票总数", len(result_df)])
        
        # 连板数量统计
        ws3.append(["", ""])
        ws3.append(["连板数量统计", ""])
        ws3['A5'].font = Font(bold=True)
        
        ws3.append(["连板数", "股票数量", "占比"])
        for cell in ws3[6]:
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
        
        # 计算各连板数量
        consecutive_stats = result_df['current_consecutive'].value_counts().sort_index(ascending=False)
        total_stocks = len(result_df)
        
        for count, num in consecutive_stats.items():
            if count > 0:  # 只显示连板的情况
                percentage = num / total_stocks * 100
                ws3.append([count, num, f"{percentage:.2f}%"])
        
        # 直接设置列宽
        ws3.column_dimensions['A'].width = 15
        ws3.column_dimensions['B'].width = 15
        ws3.column_dimensions['C'].width = 15
            
        # 行业分析工作表
        ws4 = wb.create_sheet("行业分析")
        
        # 添加标题 - 使用同样的修复方法
        ws4.append(["涨停股票行业分布", "", ""])
        ws4.merge_cells('A1:C1')
        ws4['A1'].font = Font(bold=True, size=14)
        ws4['A1'].alignment = Alignment(horizontal="center")
        
        # 添加行业统计
        if 'industry' in result_df.columns:
            industry_stats = result_df['industry'].value_counts()
            
            ws4.append(["行业", "涨停股票数量", "占比"])
            for cell in ws4[2]:
                cell.font = header_font
                cell.fill = header_fill
                cell.alignment = header_alignment
            
            row_idx = 3
            for industry, count in industry_stats.items():
                percentage = count / total_stocks * 100
                # 如果行业为空，则标记为"未知"
                industry_name = industry if pd.notna(industry) and industry != "" else "未知"
                ws4.append([industry_name, count, f"{percentage:.2f}%"])
                row_idx += 1
            
            # 直接设置列宽
            ws4.column_dimensions['A'].width = 25  # 行业名称可能较长
            ws4.column_dimensions['B'].width = 15
            ws4.column_dimensions['C'].width = 15
        
        # 保存Excel文件
        wb.save(file_name)
        print(f"分析结果已保存至: {file_name}")
        return file_name
        
    except Exception as e:
        print(f"保存Excel文件时出错: {str(e)}")
        import traceback
        traceback.print_exc()
        return None
def putzxg(l):
    s=''
    for i in range(len(l)):
        l2,l3=l[i]
        s=s+chr(10)+str(l2)+l3
    return s
def putzxgfile(l,file):
    f = open(file,'w')
    s=putzxg(l)
    f.write(s)
    f.close()
    return s
# 主程序
if __name__ == "__main__":
    # 获取当前交易日
    current_date = get_current_trade_date()
    
    # 获取今日涨停股票数据
    limit_up_df = get_today_limit_up_stocks()
    
    if not limit_up_df.empty:
        print(f"\n今日共有 {len(limit_up_df)} 只涨停股票")
        
        # 分析最近15个交易日的涨停情况
        result_df = analyze_limit_up_history(limit_up_df, days=15)
        
        if not result_df.empty:
            # 确定要显示的列
            display_columns = ['ts_code', 'name', 'industry', 'close', 'current_consecutive', 'max_consecutive', 'limit_up_count', 'amount']
            display_columns = [col for col in display_columns if col in result_df.columns]
            
            # 按当前连板数排序
            result_df_consecutive = result_df.sort_values(by='current_consecutive', ascending=False)
            
            # 统计2连板及以上的股票数量
            two_board_above_count = len(result_df_consecutive[result_df_consecutive['current_consecutive'] >= 2])
            df_2ban=result_df_consecutive[result_df_consecutive['current_consecutive'] >= 2]
            df_2ban['code'] = df_2ban['ts_code'].apply(lambda x: x[0:6])
            stock_good1 = []
            for code in df_2ban['code']:  # 1，使用tushare ma数据使用for code in stock_good21;# 2,采用本地ma数据使用  for code in df4.code:
                if int(code) > 500000:
                    stock_good1.append((1, code))
                else:
                    stock_good1.append((0, code))
            putzxgfile(stock_good1, str('c:/tdx/T0002/blocknew/gaoweiban.blk'))
            putzxgfile(stock_good1, str('c:/new-tdx/T0002/blocknew/gaoweiban.blk'))
            
            print(f"其中2连板及以上共{two_board_above_count}只")
            
            print("\n按照当前连板数排序:")
            print(result_df_consecutive[display_columns])
            
            # 按总涨停次数排序
            result_df_count = result_df.sort_values(by='limit_up_count', ascending=False)
            
            print("\n按照15个交易日内总涨停次数排序:")
            print(result_df_count[['ts_code', 'name', 'industry', 'limit_up_count', 'current_consecutive']])
            
            # 输出一些统计信息
            if 'current_consecutive' in result_df.columns:
                max_consecutive = result_df['current_consecutive'].max()
                print(f"\n当前最大连板数: {max_consecutive}")
                
                # 统计各连板数量的股票数
                consecutive_stats = result_df['current_consecutive'].value_counts().sort_index(ascending=False)
                print("\n当前各连板数量统计:")
                for count, num in consecutive_stats.items():
                    if count > 0:  # 只显示连板的情况
                        print(f"{count}连板: {num}只")
            
            # 保存结果到Excel
            excel_file = save_to_excel(result_df, current_date)
            if excel_file:
                print(f"分析结果已保存至Excel文件: {excel_file}")
        else:
            print("分析历史涨停数据失败")
    else:
        print("今日没有涨停股票")