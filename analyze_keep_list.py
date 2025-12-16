
import tushare as ts
import pandas as pd
import datetime

# Setup
ts.set_token('3e24030e82f863fee084269e74b56a67d14a4d79940c79848b8ce09d')
pro = ts.pro_api()

# Current KEEP_LIST from auto_sell_monday.py
keep_list = ['000158.SZ', '300613.SZ', '300339.SZ', '002115.SZ', '601360.SH', '300266.SZ', '002218.SZ', '002639.SZ', '000801.SZ']
# Note: auto_sell_monday.py uses codes without suffix for logic, but tushare needs suffix. 
# 000158 -> 000158.SZ, 601360 -> 601360.SH

def analyze_whitelist():
    today = datetime.datetime.now().strftime('%Y%m%d')
    start_date = (datetime.datetime.now() - datetime.timedelta(days=30)).strftime('%Y%m%d')
    
    print(f"{'Code':<10} {'Name':<8} {'Price':<8} {'Chg%':<6} {'MA5':<8} {'MA20':<8} {'RSI6':<8} {'Status'}")
    print("-" * 80)
    
    for ts_code in keep_list:
        try:
            # Get Daily Data
            df = pro.daily(ts_code=ts_code, start_date=start_date, end_date=today)
            if df.empty:
                print(f"{ts_code:<10} No Data")
                continue
            
            df = df.sort_values('trade_date')
            
            # Get Basic Info
            info = pro.stock_basic(ts_code=ts_code)
            name = info['name'].values[0] if not info.empty else ts_code
            
            # MA Calculation
            df['MA5'] = df['close'].rolling(window=5).mean()
            df['MA20'] = df['close'].rolling(window=20).mean()
            
            # RSI Calculation
            delta = df['close'].diff()
            gain = (delta.where(delta > 0, 0)).rolling(window=6).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(window=6).mean()
            rs = gain / loss
            df['RSI6'] = 100 - (100 / (1 + rs))
            
            latest = df.iloc[-1]
            price = latest['close']
            ma5 = latest['MA5']
            ma20 = latest['MA20']
            rsi = latest['RSI6']
            pct_chg = latest['pct_chg']
            
            # Status Logic
            status = "Hold"
            if price < ma20:
                status = "SELL (Broken Trend)"
            elif price < ma5 and pct_chg < -3:
                status = "Warning (Weak)"
            elif rsi > 85 and pct_chg < 9.5: # High RSI but not limit up
                status = "Risk (Overbought)"
            elif pct_chg > 9.0:
                status = "STRONG"
                
            print(f"{ts_code:<10} {name:<8} {price:<8.2f} {pct_chg:<6.2f} {ma5:<8.2f} {ma20:<8.2f} {rsi:<8.2f} {status}")
            
        except Exception as e:
            print(f"{ts_code:<10} Error: {e}")

if __name__ == "__main__":
    analyze_whitelist()

