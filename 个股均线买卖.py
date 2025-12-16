import tushare as ts
import pandas as pd
import numpy as np
import datetime
import time
import schedule
import os
import json

# 初始化Tushare
pro = ts.pro_api('3e24030e82f863fee084269e74b56a67d14a4d79940c79848b8ce09d')

# 存储历史数据的字典
historical_data = {}

# 数据存储文件
DATA_FILE = "stock_historical_data.json"
TRADE_SIGNAL_FILE = "trade_signals.json"

# 监控的股票列表配置
STOCK_LIST = '300316.SZ,000158.SZ'
STOCK_ARRAY = STOCK_LIST.split(',')

# 每只股票的价格差异百分比阈值（用于初次买卖交易）
PRICE_DIFF_THRESHOLD_LIST = [2.0, 2.0]

# 每只股票的T交易价格差异百分比阈值
T_BACK_PRICE_DIFF_THRESHOLD_LIST =[1.04, 1.0]

# 每只股票的交易数量
TRADE_QUANTITY_LIST = [100, 100, 100, 100, 100, 100, 100]

# 每只股票的交易方向限制
TRADE_DIRECTION_LIMIT_LIST = [2, 2]

# 程序运行间隔时间（秒），默认60秒
RUN_INTERVAL_SECONDS = 30

# 实盘交易开关
ENABLE_TRADING = True

# 交易记录
trade_records = {}

# 尝试导入交易API
try:
    from StockOrderApi import *
    TRADING_API_AVAILABLE = True
    print("交易API导入成功")
except ImportError:
    TRADING_API_AVAILABLE = False
    print("交易API不可用，将只进行信号提示")

def load_historical_data():
    global historical_data
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, 'r', encoding='utf-8') as f:
                historical_data = json.load(f)
            print("历史数据加载成功")
        except Exception as e:
            print(f"加载历史数据出错: {e}")
            historical_data = {}

def save_historical_data():
    try:
        with open(DATA_FILE, 'w', encoding='utf-8') as f:
            json.dump(historical_data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"保存历史数据出错: {e}")

def load_trade_records():
    global trade_records
    if os.path.exists(TRADE_SIGNAL_FILE):
        try:
            with open(TRADE_SIGNAL_FILE, 'r', encoding='utf-8') as f:
                trade_signals = json.load(f)
            for signal in reversed(trade_signals):
                ts_code = signal['ts_code']
                if ts_code not in trade_records:
                    trade_records[ts_code] = {
                        'last_signal_type': signal['signal_type'],
                        'last_signal_price': signal['current_price'],
                        'last_signal_time': signal['timestamp']
                    }
                    if signal['signal_type'] == 'T_SELL_BUYBACK' or signal['signal_type'] == 'T_BUY_SELLBACK':
                        trade_records[ts_code]['last_buyback_price'] = signal['current_price']
        except Exception as e:
            print(f"加载交易记录出错: {e}")

def save_trade_signal(ts_code, signal_type, current_price, ma_price, price_diff_percent):
    try:
        trade_signals = []
        if os.path.exists(TRADE_SIGNAL_FILE):
            with open(TRADE_SIGNAL_FILE, 'r', encoding='utf-8') as f:
                trade_signals = json.load(f)
        signal_record = {
            'timestamp': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'ts_code': ts_code,
            'signal_type': signal_type,
            'current_price': current_price,
            'ma_price': ma_price,
            'price_diff_percent': price_diff_percent
        }
        trade_signals.append(signal_record)
        with open(TRADE_SIGNAL_FILE, 'w', encoding='utf-8') as f:
            json.dump(trade_signals, f, ensure_ascii=False, indent=2)
        print(f"交易信号已保存: {ts_code} {signal_type}")
        trade_records[ts_code] = {
            'last_signal_type': signal_type,
            'last_signal_price': current_price,
            'last_signal_time': signal_record['timestamp']
        }
        if signal_type == 'T_SELL_BUYBACK' or signal_type == 'T_BUY_SELLBACK':
            trade_records[ts_code]['last_buyback_price'] = current_price
    except Exception as e:
        print(f"保存交易信号出错: {e}")

def get_price_diff_threshold(ts_code):
    try:
        index = STOCK_ARRAY.index(ts_code)
        return PRICE_DIFF_THRESHOLD_LIST[index]
    except (ValueError, IndexError):
        return 2.0

def get_t_back_price_diff_threshold(ts_code):
    try:
        index = STOCK_ARRAY.index(ts_code)
        return T_BACK_PRICE_DIFF_THRESHOLD_LIST[index]
    except (ValueError, IndexError):
        return 1.5

def get_trade_quantity(ts_code):
    try:
        index = STOCK_ARRAY.index(ts_code)
        return TRADE_QUANTITY_LIST[index]
    except (ValueError, IndexError):
        return 100

def get_trade_direction_limit(ts_code):
    try:
        index = STOCK_ARRAY.index(ts_code)
        return TRADE_DIRECTION_LIMIT_LIST[index]
    except (ValueError, IndexError):
        return 2

def get_daily_trend(ts_code):
    # 简化版趋势判断，不再强制要求多均线排列
    # 只要在MA20之上就算偏多，在MA20之下偏空
    try:
        end_date = datetime.datetime.now().strftime('%Y%m%d')
        start_date = (datetime.datetime.now() - datetime.timedelta(days=60)).strftime('%Y%m%d')
        df = pro.daily(ts_code=ts_code, start_date=start_date, end_date=end_date)
        if df is None or df.empty: return 0
        df = df.sort_values('trade_date').reset_index(drop=True)
        if len(df) < 20: return 0
        
        # 计算MA20
        ma20 = df['close'].rolling(window=20).mean().iloc[-1]
        current_close = df['close'].iloc[-1]
        
        if current_close > ma20:
            return 1 # 趋势向上
        elif current_close < ma20:
            return -1 # 趋势向下
        return 0
    except:
        return 0

def calculate_dynamic_threshold(ts_code, base_threshold=1.5):
    # 限制动态阈值的最大膨胀系数，防止阈值过高
    try:
        if ts_code not in historical_data or len(historical_data[ts_code]) < 15:
            return base_threshold
        prices = [point['price'] for point in historical_data[ts_code]]
        if len(prices) < 15: return base_threshold
        if len(prices) >= 30: prices = prices[-30:]
        returns = np.diff(np.log(prices))
        if len(returns) < 2: return base_threshold
        volatility = np.std(returns)
        
        # [优化] 降低波动率对阈值的影响，最高不超过基础阈值的1.5倍
        adjustment_factor = min(volatility * 50, 0.5) 
        adjusted_threshold = base_threshold * (1 + adjustment_factor)
        
        # [优化] 设定硬性上限 3.5%
        adjusted_threshold = max(min(adjusted_threshold, 3.5), 0.5)
        
        print(f"{ts_code} 动态阈值: {adjusted_threshold:.2f}% (基础: {base_threshold})")
        return adjusted_threshold
    except:
        return base_threshold

def calculate_intraday_ma_with_trend(ts_code, minutes=None):
    try:
        if not update_historical_data(ts_code): return None, None, None, None
        stock_data = historical_data[ts_code]
        if not stock_data: return None, None, None, None
        
        current_price = stock_data[-1]['price']
        prices = [point['price'] for point in stock_data]
        
        if minutes is None:
            ma_price = np.mean(prices)
        else:
            ma_price = np.mean(prices[-min(minutes, len(prices)):])
            
        daily_trend = get_daily_trend(ts_code)
        
        # 简化RSI计算
        rsi = 50 
        if len(prices) >= 15:
            deltas = np.diff(prices)
            gain = deltas.copy()
            loss = deltas.copy()
            gain[gain < 0] = 0
            loss[loss > 0] = 0
            avg_gain = np.mean(gain[-14:])
            avg_loss = abs(np.mean(loss[-14:]))
            if avg_loss == 0: rsi = 100
            else:
                rs = avg_gain / avg_loss
                rsi = 100 - (100 / (1 + rs))
                
        return current_price, ma_price, daily_trend, rsi
    except:
        return None, None, None, None

def should_execute_trade(ts_code, signal_type, current_price):
    # ... (保持原有的交易方向和顺序检查逻辑不变)
    trade_direction_limit = get_trade_direction_limit(ts_code)
    
    if trade_direction_limit == 1 and signal_type in ['SELL', 'T_BUY_SELLBACK']: return False
    elif trade_direction_limit == 0 and signal_type in ['BUY', 'T_BUY_SELLBACK']: return False
    
    if ts_code not in trade_records:
        if trade_direction_limit == 1 and signal_type not in ['BUY', 'T_SELL_BUYBACK']: return False
        elif trade_direction_limit == 0 and signal_type not in ['SELL', 'T_BUY_SELLBACK']: return False
        return True
        
    record = trade_records[ts_code]
    last_signal_type = record.get('last_signal_type')
    last_signal_price = record.get('last_signal_price')
    
    # 简单的价差检查，移除复杂的方向限制
    if last_signal_type in ['BUY', 'SELL']:
        price_diff_percent = abs((current_price - last_signal_price) / last_signal_price * 100)
        # 只要价差超过2.5%就允许反向交易
        if (last_signal_type == 'SELL' and signal_type == 'BUY') or \
           (last_signal_type == 'BUY' and signal_type == 'SELL'):
            return price_diff_percent >= 2.5
            
    return False # 其他复杂情况暂不交易，简化逻辑

def should_execute_t_trade(ts_code, t_signal_type, current_price):
    # 简化版做T检查
    if ts_code not in trade_records: return False
    record = trade_records[ts_code]
    last_signal_type = record.get('last_signal_type')
    last_signal_price = record.get('last_signal_price')
    
    price_diff_percent = abs((current_price - last_signal_price) / last_signal_price * 100)
    threshold = get_t_back_price_diff_threshold(ts_code)
    
    if last_signal_type == 'SELL' and t_signal_type == 'T_SELL_BUYBACK':
        # 卖出后，只要跌够了就买回，不看太复杂的趋势
        return price_diff_percent >= threshold and current_price < last_signal_price
        
    elif last_signal_type == 'BUY' and t_signal_type == 'T_BUY_SELLBACK':
        # 买入后，只要涨够了就卖出
        return price_diff_percent >= threshold and current_price > last_signal_price
        
    return False

def place_order(ts_code, order_type, quantity, price=None):
    if not ENABLE_TRADING or not TRADING_API_AVAILABLE:
        print(f"模拟下单: {ts_code} {order_type} {quantity}股")
        return {'status': 'simulated', 'message': '实盘交易未启用'}
    try:
        stock_code = ts_code.split('.')[0]
        if order_type.upper() == 'BUY':
            result = Buy(stock_code, quantity, price if price else 0, 1, 0)
            print(f"买入委托: {stock_code} {quantity}股, 结果: {result}")
            return {'status': 'success', 'result': result}
        elif order_type.upper() == 'SELL':
            result = Sell(stock_code, quantity, price if price else 0, 1, 0)
            print(f"卖出委托: {stock_code} {quantity}股, 结果: {result}")
            return {'status': 'success', 'result': result}
    except Exception as e:
        print(f"下单失败: {e}")
        return {'status': 'error', 'message': str(e)}

def get_stock_realinfo(stock):
    try:
        return ts.realtime_quote(ts_code=stock)
    except: return None

def update_historical_data(ts_code):
    try:
        df = get_stock_realinfo(STOCK_LIST)
        if df is None or df.empty: return False
        
        target_df = df[df['TS_CODE'] == ts_code]
        if target_df.empty: return False
        
        price = float(target_df['PRICE'].iloc[0])
        current_time = target_df['TIME'].iloc[0]
        
        if ts_code not in historical_data: historical_data[ts_code] = []
        
        historical_data[ts_code].append({
            'time': current_time,
            'price': price,
            'timestamp': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        })
        
        # 只保留当天的最近1000个点，防止数据过大
        if len(historical_data[ts_code]) > 1000:
            historical_data[ts_code] = historical_data[ts_code][-1000:]
            
        save_historical_data()
        return True
    except: return False

def execute_trading_strategy(ts_code, stock_name=""):
    try:
        current_price, ma_price, daily_trend, rsi = calculate_intraday_ma_with_trend(ts_code, None)
        if not current_price: return
        
        base_threshold = get_price_diff_threshold(ts_code)
        dynamic_threshold = calculate_dynamic_threshold(ts_code, base_threshold)
        price_diff_percent = (current_price - ma_price) / ma_price * 100
        
        print(f"\n{ts_code} 策略监控:")
        print(f"  现价: {current_price:.2f} | 均价: {ma_price:.2f} | 偏离: {price_diff_percent:.2f}%")
        print(f"  阈值: {dynamic_threshold:.2f}% | RSI: {rsi:.2f}")

        # [优化] 核心交易逻辑松绑
        
        # 卖出逻辑：
        # 1. 偏离度 > 阈值
        # 2. 或者 RSI > 75 (严重超买)
        # 3. 移除 daily_trend <= 0 的限制，允许上升趋势中做T
        if price_diff_percent > dynamic_threshold or rsi > 75:
            print(f"  -> 满足卖出条件")
            trade_quantity = get_trade_quantity(ts_code)
            
            # 优先检查T卖出 (Buy -> Sell)
            if should_execute_t_trade(ts_code, 'T_BUY_SELLBACK', current_price):
                 print("  -> 执行 T_BUY_SELLBACK")
                 place_order(ts_code, 'SELL', trade_quantity, current_price)
                 save_trade_signal(ts_code, 'T_BUY_SELLBACK', current_price, ma_price, price_diff_percent)
                 
            # 其次检查普通卖出
            elif should_execute_trade(ts_code, 'SELL', current_price):
                 print("  -> 执行 SELL")
                 place_order(ts_code, 'SELL', trade_quantity, current_price)
                 save_trade_signal(ts_code, 'SELL', current_price, ma_price, price_diff_percent)

        # 买入逻辑：
        # 1. 偏离度 < -阈值
        # 2. 或者 RSI < 25 (严重超卖)
        # 3. 移除 daily_trend >= 0 的限制，允许下跌趋势中做反弹
        elif price_diff_percent < -dynamic_threshold or rsi < 25:
            print(f"  -> 满足买入条件")
            trade_quantity = get_trade_quantity(ts_code)
            
            # 优先检查T买入 (Sell -> Buy)
            if should_execute_t_trade(ts_code, 'T_SELL_BUYBACK', current_price):
                 print("  -> 执行 T_SELL_BUYBACK")
                 place_order(ts_code, 'BUY', trade_quantity, current_price)
                 save_trade_signal(ts_code, 'T_SELL_BUYBACK', current_price, ma_price, price_diff_percent)
                 
            # 其次检查普通买入
            elif should_execute_trade(ts_code, 'BUY', current_price):
                 print("  -> 执行 BUY")
                 place_order(ts_code, 'BUY', trade_quantity, current_price)
                 save_trade_signal(ts_code, 'BUY', current_price, ma_price, price_diff_percent)
                 
    except Exception as e:
        print(f"执行出错: {e}")

def is_trading_time():
    now = datetime.datetime.now()
    if now.weekday() >= 5: return False
    current_time = now.time()
    return (datetime.time(9, 30) <= current_time <= datetime.time(11, 30)) or \
           (datetime.time(13, 0) <= current_time <= datetime.time(15, 0))

def run_trading_strategy():
    if not is_trading_time():
        print(f"非交易时间...")
        return
    for stock in STOCK_ARRAY:
        execute_trading_strategy(stock)

def main():
    load_historical_data()
    load_trade_records()
    print("均线策略已启动 (优化版)...")
    schedule.every(RUN_INTERVAL_SECONDS).seconds.do(run_trading_strategy)
    while True:
        schedule.run_pending()
        time.sleep(1)

if __name__ == "__main__":
    main()
