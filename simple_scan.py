import requests
import pandas as pd
import warnings
from 实时日线数据获取腾讯 import get_kline_data

warnings.simplefilter(action='ignore', category=FutureWarning)

def run():
    print("Fetching top 20 gainers...")
    url = "http://push2.eastmoney.com/api/qt/clist/get"
    params = {
        "pn": 1, "pz": 20, "po": 1, "np": 1, "ut": "bd1d9ddb04089700cf9c27f6f7426281",
        "fltt": 2, "invt": 2, "fid": "f3", "fs": "m:0+t:6,m:0+t:80", "fields": "f12,f14,f3"
    }
    try:
        res = requests.get(url, params=params, timeout=5)
        candidates = res.json()['data']['diff']
    except:
        candidates = []

    print(f"Candidates: {len(candidates)}")
    results = []
    
    for stock in candidates:
        code = stock['f12']
        # Check history
        df = get_kline_data(code, days=5) # Reduced days
        if df is None or len(df) < 2: continue
        
        # Check for 2 limit ups logic (Simplified)
        change_today = stock['f3']
        if change_today == '-': continue
        
        # Rough check for >9% today and yesterday
        try:
            today_pct = float(change_today)
            prev_close = df.iloc[-2]['close']
            prev_prev_close = df.iloc[-3]['close']
            prev_pct = (prev_close - prev_prev_close)/prev_prev_close * 100
            
            if today_pct > 9.0 and prev_pct > 9.0:
                results.append({
                    "code": code,
                    "name": stock['f14'],
                    "today_pct": today_pct,
                    "prev_pct": round(prev_pct, 2)
                })
        except:
            continue
            
    print("2+ Boards:")
    for r in results:
        print(r)

if __name__ == "__main__":
    run()
