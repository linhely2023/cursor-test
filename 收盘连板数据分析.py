import requests
import pandas as pd
import warnings
import time
from 实时日线数据获取腾讯 import get_kline_data

warnings.simplefilter(action='ignore', category=FutureWarning)

def get_top_gainers_eastmoney(limit=50):
    print("Connecting to Eastmoney market center...")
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
        "fields": "f12,f14,f3"
    }
    try:
        res = requests.get(url, params=params, timeout=10)
        res.raise_for_status()
        data = res.json()
        if 'data' in data and 'diff' in data['data']:
            return data['data']['diff']
        else:
            print("Eastmoney returned unexpected format.")
            return []
    except Exception as e:
        print(f"Failed to fetch from Eastmoney: {e}")
        return []

def analyze():
    # 1. Get Candidates
    candidates = get_top_gainers_eastmoney(50)
    if not candidates:
        print("No candidates found or API error. Cannot perform scan.")
        # Fallback to checking specific known hot stocks if scan fails
        candidates = [
            {'f12': '300265', 'f14': '通光线缆', 'f3': 6.45},
            {'f12': '002471', 'f14': '中超控股', 'f3': 5.65},
            {'f12': '002639', 'f14': '雪人股份', 'f3': -4.4},
            {'f12': '000158', 'f14': '常山北明', 'f3': -2.2}
        ]
        print("Using fallback list of core stocks for analysis...")

    results = []
    print(f"Analyzing {len(candidates)} stocks...")

    for stock in candidates:
        code = stock['f12']
        name = stock['f14']
        
        # Skip if price change is invalid
        try:
            pct = float(stock['f3'])
        except:
            continue
            
        # We are looking for strong stocks, so filter by pct > 0 at least, 
        # unless it's in our fallback list where we want to analyze failure too.
        # But for "Limit Up" analysis, we usually care about > 5% or > 9%
        
        # 2. Get History
        df = get_kline_data(code, days=30)
        if df is None or len(df) < 5:
            continue
            
        # Calculate Pct Change correctly from History
        df['prev_close'] = df['close'].shift(1)
        df['pct'] = ((df['close'] - df['prev_close']) / df['prev_close'] * 100).round(2)
        
        # Check Today's (Latest) Status
        today = df.iloc[-1]
        
        # Check Boards (Consecutive Limit Ups)
        # Limit Up Threshold Approximation
        is_20cm = code.startswith(('300', '688'))
        limit_thr = 19.5 if is_20cm else 9.5
        if 'ST' in name: limit_thr = 4.9
        
        boards = 0
        # Check backwards
        # 0 is today, -1 is yesterday? No, iloc[-1] is today.
        
        # If today is limit up
        if today['pct'] >= limit_thr:
            boards = 1
            for i in range(2, 10):
                if len(df) < i: break
                row = df.iloc[-i]
                if row['pct'] >= limit_thr:
                    boards += 1
                else:
                    break
        else:
            # If today is NOT limit up, boards is 0 (broken)
            # But maybe user wants to see "Broken 2-boarders"?
            # Let's count how many boards it HAD before today
            prev_boards = 0
            for i in range(2, 10):
                if len(df) < i: break
                row = df.iloc[-i]
                if row['pct'] >= limit_thr:
                    prev_boards += 1
                else:
                    break
            
            if prev_boards >= 2:
                # It was a high boarder that broke today
                boards = -prev_boards # Mark as negative to indicate broken
        
        # Filter: Only show 2+ boards OR Broken 2+ boards
        if abs(boards) >= 2:
            # RSI
            delta = df['close'].diff()
            gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
            rs = gain / loss
            df['rsi'] = 100 - (100 / (1 + rs))
            rsi = df.iloc[-1]['rsi']
            
            # Vol Ratio
            vol = today['volume']
            prev_vol = df.iloc[-2]['volume']
            vol_ratio = vol / prev_vol if prev_vol > 0 else 0
            
            results.append({
                "code": code,
                "name": name,
                "boards": boards,
                "price": today['close'],
                "pct": today['pct'],
                "rsi": round(rsi, 2) if pd.notnull(rsi) else 0,
                "vol_ratio": round(vol_ratio, 2)
            })

    # Sort: Positive boards desc, then negative boards asc (broken high boards first)
    results.sort(key=lambda x: (x['boards'] > 0, abs(x['boards'])), reverse=True)
    
    print("\n" + "="*90)
    print(f"{'MARKET SCAN: CONSECUTIVE LIMIT UPS & BROKEN BOARDS':^90}")
    print("="*90)
    print(f"{'Code':<8} {'Name':<10} {'Status':<12} {'Price':<8} {'Change%':<8} {'RSI':<6} {'VolRatio':<8} {'Analysis'}")
    print("-" * 90)
    
    if not results:
        print("No stocks with 2+ consecutive limit ups (or broken ones) found in scan.")
    
    for r in results:
        status = f"{r['boards']} Board" if r['boards'] > 0 else f"Broken {abs(r['boards'])}B"
        
        # Simple Analysis String
        if r['boards'] > 0:
            if r['rsi'] > 85 and r['vol_ratio'] < 1.0:
                analysis = "ACCEL (Buy)"
            elif r['vol_ratio'] > 2.0:
                analysis = "High Vol (Risk)"
            else:
                analysis = "Hold"
        else:
            analysis = "Failed/Exit"
            
        print(f"{r['code']:<8} {r['name']:<10} {status:<12} {r['price']:<8} {r['pct']:<8} {r['rsi']:<6} {r['vol_ratio']:<8} {analysis}")

if __name__ == "__main__":
    analyze()
