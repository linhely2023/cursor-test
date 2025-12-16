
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

existing_top = [
    ('002471.SZ', '中超控股'),
    ('002639.SZ', '雪人股份')
]

def analyze_new_candidates():
    today = '20251215'
    start_date = (datetime.datetime.now() - datetime.timedelta(days=60)).strftime('%Y%m%d')
    
    print(f"{'Code':<10} {'Name':<8} {'Price':<8} {'Chg%':<6} {'VolRatio':<8} {'RSI6':<8} {'Industry'}")
    print("-" * 80)
    
    all_stocks = new_candidates + existing_top
    
    for code, name in all_stocks:
        try:
            # Basic Info - remove total_mv as it might need specific permissions or fields
            basic = pro.stock_basic(ts_code=code, fields='ts_code,name,industry,market')
            industry = basic.iloc[0]['industry'] if not basic.empty else "Unknown"
            
            # Daily Data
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
            
            print(f"{code:<10} {name:<8} {price:<8.2f} {pct_chg:<6.2f} {vol_ratio:<8.2f} {rsi_val:<8.2f} {industry}")
            
        except Exception as e:
            print(f"Error {code}: {e}")

if __name__ == "__main__":
    analyze_new_candidates()

