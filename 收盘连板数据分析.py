import requests
import pandas as pd
import sys
import time
import warnings
from 实时日线数据获取腾讯 import get_kline_data

# Suppress FutureWarnings
warnings.simplefilter(action='ignore', category=FutureWarning)

def get_top_gainers(limit=60):
    """
    Fetch top gainers from Eastmoney to find today's limit up candidates.
    """
    url = "http://push2.eastmoney.com/api/qt/clist/get"
    params = {
        "pn": 1,
        "pz": limit,
        "po": 1,
        "np": 1,
        "ut": "bd1d9ddb04089700cf9c27f6f7426281",
        "fltt": 2,
        "invt": 2,
        "fid": "f3",
        "fs": "m:0+t:6,m:0+t:80",
        "fields": "f12,f14,f3"  # Code, Name, ChangePct
    }
    
    try:
        res = requests.get(url, params=params, timeout=5)
        data = res.json()
        if data['data'] and data['data']['diff']:
            return data['data']['diff']
    except Exception as e:
        print(f"Error fetching rank list: {e}")
    return []

def is_limit_up(change_pct, code, name):
    if 'ST' in name:
        return change_pct >= 4.9
    if code.startswith(('300', '688')):
        return change_pct >= 19.5
    return change_pct >= 9.8

def analyze_consecutive_limit_ups():
    print("Fetching top gainers...")
    candidates = get_top_gainers(60) 
    
    limit_up_stocks = []
    
    print(f"Found {len(candidates)} candidates. Checking for consecutive limit ups...")
    
    # Filter for today's limit ups first
    todays_zt = []
    for stock in candidates:
        change = stock['f3']
        code = stock['f12']
        name = stock['f14']
        
        # Skip if data is invalid
        if change == '-': 
            continue
            
        if is_limit_up(float(change), code, name):
            todays_zt.append(stock)
            
    print(f"Today's Limit Up Count (in top 60): {len(todays_zt)}")
    
    consecutive_zt = []
    
    for i, stock in enumerate(todays_zt):
        code = stock['f12']
        name = stock['f14']
        
        # print(f"Checking {code} {name}...")
        
        # Fetch history
        try:
            df = get_kline_data(code, days=30)
        except Exception:
            continue
            
        if df is None or len(df) < 2:
            continue
            
        # Calculate daily change pct
        df['prev_close'] = df['close'].shift(1)
        df['pct_change'] = ((df['close'] - df['prev_close']) / df['prev_close'] * 100).round(2)
        
        today_data = df.iloc[-1]
        
        # Board Count Calculation
        boards = 1
        # Check backwards from yesterday
        for j in range(2, len(df)):
            idx = -j
            if idx * -1 > len(df): break
            row = df.iloc[idx]
            if is_limit_up(row['pct_change'], code, name):
                boards += 1
            else:
                break
        
        # Only keep if >= 2 boards
        if boards >= 2:
             # Calculate RSI
            delta = df['close'].diff()
            gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
            rs = gain / loss
            df['rsi'] = 100 - (100 / (1 + rs))
            
            rsi_val = df.iloc[-1]['rsi']
            
            # Volume Ratio
            prev_vol = df.iloc[-2]['volume']
            vol_ratio = today_data['volume'] / prev_vol if prev_vol > 0 else 0
            
            stock_info = {
                'code': code,
                'name': name,
                'boards': boards,
                'price': today_data['close'],
                'rsi': round(rsi_val, 2) if pd.notnull(rsi_val) else 0,
                'vol_ratio': round(vol_ratio, 2),
                'change_pct': today_data['pct_change']
            }
            consecutive_zt.append(stock_info)

    # Sort by board count desc
    consecutive_zt.sort(key=lambda x: x['boards'], reverse=True)
    
    return consecutive_zt

if __name__ == "__main__":
    results = analyze_consecutive_limit_ups()
    
    print("\n" + "="*80)
    print(f"{'CONSECUTIVE LIMIT UP ANALYSIS (2+ BOARDS)':^80}")
    print("="*80)
    
    # Headers
    print(f"{'Code':<10} {'Name':<10} {'Boards':<8} {'Price':<8} {'RSI':<8} {'VolRatio':<10} {'Suggestion'}")
    print("-" * 80)
    
    if not results:
        print("No consecutive limit up stocks found in top gainers.")
    
    for s in results:
        suggestion = "Watch"
        if s['rsi'] > 85:
            if s['vol_ratio'] < 0.8:
                suggestion = "Strong Accel"
            elif s['vol_ratio'] < 1.5:
                suggestion = "Hold"
            else:
                suggestion = "High Volatility"
        
        print(f"{s['code']:<10} {s['name']:<10} {s['boards']:<8} {s['price']:<8} {s['rsi']:<8} {s['vol_ratio']:<10} {suggestion}")

    print("\nAnalysis Complete.")
