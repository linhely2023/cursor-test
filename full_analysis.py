import requests
import pandas as pd
import json
import warnings
import time

warnings.simplefilter(action='ignore', category=FutureWarning)

def get_realtime_kline(code, days=30):
    # Standardize code
    if code.startswith('6'):
        api_code = 'sh' + code
    elif code.startswith(('0', '3')):
        api_code = 'sz' + code
    else:
        api_code = 'sz' + code
        
    url = f"http://web.ifzq.gtimg.cn/appstock/app/fqkline/get?_var=kline_dayqfq&param={api_code},day,,,{days},qfq"
    
    try:
        res = requests.get(url, timeout=3)
        content = res.text
        if 'qfqday' not in content:
            return None
        
        json_str = content.split('=', 1)[1]
        data = pd.read_json(json_str)
        
        qfq_data = data['data'][api_code].get('qfqday')
        if not qfq_data:
            return None
            
        df = pd.DataFrame(qfq_data, columns=['date', 'open', 'close', 'high', 'low', 'volume'])
        cols = ['open', 'close', 'high', 'low', 'volume']
        df[cols] = df[cols].apply(pd.to_numeric)
        
        return df
    except Exception:
        return None

def analyze_consecutive_boards():
    # 1. Get Top Gainers Pool (Potential Limit Ups)
    print("Step 1: Fetching Market Top Gainers...")
    url = "http://push2.eastmoney.com/api/qt/clist/get"
    params = {
        "pn": 1, "pz": 60, "po": 1, "np": 1, 
        "ut": "bd1d9ddb04089700cf9c27f6f7426281",
        "fltt": 2, "invt": 2, "fid": "f3", "fs": "m:0+t:6,m:0+t:80", 
        "fields": "f12,f14,f3"
    }
    
    try:
        res = requests.get(url, params=params, timeout=5)
        candidates = res.json()['data']['diff']
    except:
        print("Error fetching gainers.")
        return

    print(f"Scanning {len(candidates)} top gainers for consecutive limit ups...")
    
    results = []
    
    for stock in candidates:
        code = stock['f12']
        name = stock['f14']
        pct = stock['f3']
        
        if pct == '-': continue
        
        # Check if today is Limit Up (approx)
        is_st = 'ST' in name
        is_20cm = code.startswith(('300', '688'))
        limit_threshold = 19.5 if is_20cm else (4.9 if is_st else 9.5)
        
        if float(pct) < limit_threshold:
            continue
            
        # 2. Fetch History for consecutive check
        df = get_realtime_kline(code)
        if df is None or len(df) < 3: continue
        
        # Calculate daily pct change from history
        df['prev_close'] = df['close'].shift(1)
        df['pct'] = ((df['close'] - df['prev_close']) / df['prev_close'] * 100).round(2)
        
        # Check boards count
        boards = 1
        # Check yesterday (index -2)
        idx = -2
        while abs(idx) <= len(df):
            row = df.iloc[idx]
            # Dynamic threshold check for history not perfect but good approximation
            hist_threshold = 19.5 if is_20cm else (4.9 if is_st else 9.5)
            
            if row['pct'] >= hist_threshold:
                boards += 1
                idx -= 1
            else:
                break
        
        if boards >= 2:
            # Calculate Indicators
            # RSI
            delta = df['close'].diff()
            gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
            rs = gain / loss
            df['rsi'] = 100 - (100 / (1 + rs))
            rsi = df.iloc[-1]['rsi']
            
            # Vol Ratio
            curr_vol = df.iloc[-1]['volume']
            prev_vol = df.iloc[-2]['volume']
            vol_ratio = curr_vol / prev_vol if prev_vol > 0 else 0
            
            results.append({
                "code": code,
                "name": name,
                "boards": boards,
                "price": df.iloc[-1]['close'],
                "rsi": round(rsi, 2) if pd.notnull(rsi) else 0,
                "vol_ratio": round(vol_ratio, 2)
            })

    # Sort
    results.sort(key=lambda x: x['boards'], reverse=True)
    
    print("\n" + "="*80)
    print(f"{'CONSECUTIVE LIMIT UP ANALYSIS (2+ BOARDS)':^80}")
    print("="*80)
    print(f"{'Code':<10} {'Name':<10} {'Boards':<8} {'Price':<8} {'RSI':<8} {'VolRatio':<10} {'Strategy'}")
    print("-" * 80)
    
    if not results:
        print("No consecutive limit up stocks found (Market Ice Point).")
    
    for r in results:
        # Strategy Logic
        strategy = "Watch"
        if r['rsi'] > 85:
            if r['vol_ratio'] < 0.8:
                strategy = "ACCEL (Hold)"
            elif r['vol_ratio'] > 2.0:
                strategy = "EXPLOSION (Risk)"
            else:
                strategy = "STRONG (Hold)"
        elif r['rsi'] < 50:
             strategy = "WEAK (Avoid)"
             
        print(f"{r['code']:<10} {r['name']:<10} {r['boards']:<8} {r['price']:<8} {r['rsi']:<8} {r['vol_ratio']:<10} {strategy}")

if __name__ == "__main__":
    analyze_consecutive_boards()
