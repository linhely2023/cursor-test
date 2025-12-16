
import tushare as ts
import pandas as pd
import datetime

# 设置token (using the one from auto_sell_monday.py)
ts.set_token('3e24030e82f863fee084269e74b56a67d14a4d79940c79848b8ce09d')
pro = ts.pro_api()

def get_stock_analysis(code):
    today = datetime.datetime.now().strftime('%Y%m%d')
    start_date = (datetime.datetime.now() - datetime.timedelta(days=60)).strftime('%Y%m%d')
    
    # 获取日线行情
    df = pro.daily(ts_code=code, start_date=start_date, end_date=today)
    df = df.sort_values('trade_date')
    
    # 计算MA和RSI
    df['MA5'] = df['close'].rolling(window=5).mean()
    df['MA10'] = df['close'].rolling(window=10).mean()
    
    # RSI计算
    delta = df['close'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=6).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=6).mean()
    rs = gain / loss
    df['RSI6'] = 100 - (100 / (1 + rs))
    
    # 获取最近5天数据
    print(df.tail(10))
    
    # 尝试获取个股资金流向 (如果有权限)
    try:
        money_flow = pro.moneyflow(ts_code=code, start_date=start_date, end_date=today)
        print("\n资金流向 (最近5天):")
        print(money_flow.head(5))
    except:
        print("无资金流向权限")

if __name__ == "__main__":
    get_stock_analysis('002471.SZ')

