
import tushare as ts
import pandas as pd
import datetime

# Setup
ts.set_token('3e24030e82f863fee084269e74b56a67d14a4d79940c79848b8ce09d')
pro = ts.pro_api()

new_candidates = [
    ('002697.SZ', '红旗连锁'),
    ('600399.SH', '抚顺特钢'),
    ('600271.SH', '航天信息')
]

# Existing TOP stocks for comparison
existing_top = [
    ('002471.SZ', '中超控股'),
    ('002639.SZ', '雪人股份')
]

def analyze_new_candidates():
    today = '20251215'
    start_date = (datetime.datetime.now() - datetime.timedelta(days=60)).strftime('%Y%m%d')
    
    print(f"{'Code':<10} {'Name':<8} {'Price':<8} {'Chg%':<6} {'VolRatio':<8} {'RSI6':<8} {'Market Value':<10} {'Industry'}")
    print("-" * 100)
    
    all_stocks = new_candidates + existing_top
    
    for code, name in all_stocks:
        try:
            # 1. Basic Info for Industry/Market Value
            basic = pro.stock_basic(ts_code=code, fields='ts_code,name,industry,market,total_mv')
            industry = basic.iloc[0]['industry'] if not basic.empty else "Unknown"
            mv = basic.iloc[0]['total_mv'] / 10000 if not basic.empty else 0 # In Yi (100M)
            
            # 2. Daily Data
            df = pro.daily(ts_code=code, start_date=start_date, end_date=today)
            if df.empty: continue
            df = df.sort_values('trade_date')
            
            latest = df.iloc[-1]
            prev = df.iloc[-2] if len(df) > 1 else latest
            
            price = latest['close']
            pct_chg = latest['pct_chg']
            vol_ratio = latest['vol'] / prev['vol'] if prev['vol'] > 0 else 0
            
            # RSI
            delta = df['close'].diff()
            gain = (delta.where(delta > 0, 0)).rolling(window=6).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(window=6).mean()
            rs = gain / loss
            rsi = 100 - (100 / (1 + rs))
            rsi_val = rsi.iloc[-1]
            
            # 3. Check Pre-High Date (Manual check logic based on user input, here we just show current status)
            # User said: 
            # 002697 broke 20250801 (4.5 months ago)
            # 600399 broke 20250811 (4 months ago)
            # 600271 broke 20250826 (3.5 months ago)
            
            print(f"{code:<10} {name:<8} {price:<8.2f} {pct_chg:<6.2f} {vol_ratio:<8.2f} {rsi_val:<8.2f} {mv:<10.2f} {industry}")
            
        except Exception as e:
            print(f"Error {code}: {e}")

if __name__ == "__main__":
    analyze_new_candidates()

