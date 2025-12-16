import requests
import pandas as pd
import warnings

# Suppress warnings
warnings.simplefilter(action='ignore', category=FutureWarning)

def get_kline_data(code, days=10):
    # Handle code prefix for Tencent
    if code.startswith('6'):
        qs_code = 'sh' + code
    elif code.startswith(('0', '3')):
        qs_code = 'sz' + code
    else:
        qs_code = 'sz' + code # Default

    url = f"http://web.ifzq.gtimg.cn/appstock/app/fqkline/get?_var=kline_dayqfq&param={qs_code},day,,,{days},qfq"
    try:
        res = requests.get(url, timeout=2)
        content = res.text
        if 'qfqday' not in content: return None
        json_str = content.split('=', 1)[1]
        data = pd.read_json(json_str)
        qfq = data['data'][qs_code]['qfqday']
        df = pd.DataFrame(qfq, columns=['date', 'open', 'close', 'high', 'low', 'volume'])
        return df
    except:
        return None

def scan_market():
    print("正在扫描全市场涨幅榜...")
    # Eastmoney Main Board Rank
    url = "http://push2.eastmoney.com/api/qt/clist/get"
    params = {
        "pn": 1, "pz": 50, "po": 1, "np": 1, 
        "ut": "bd1d9ddb04089700cf9c27f6f7426281",
        "fltt": 2, "invt": 2, "fid": "f3", "fs": "m:0+t:6,m:0+t:80", 
        "fields": "f12,f14,f3"
    }
    
    try:
        res = requests.get(url, params=params, timeout=5)
        data = res.json()['data']['diff']
    except Exception as e:
        print(f"API Error: {e}")
        return []

    ladder = []
    
    for stock in data:
        change = stock['f3']
        if change == '-': continue
        if float(change) < 9.0: continue # Only check if today is > 9%
        
        code = stock['f12']
        name = stock['f14']
        
        # Check consecutive boards
        df = get_kline_data(code)
        if df is None or len(df) < 2: continue
        
        # Calculate daily pct change
        df[['close', 'open']] = df[['close', 'open']].apply(pd.to_numeric)
        df['prev_close'] = df['close'].shift(1)
        df['pct'] = ((df['close'] - df['prev_close']) / df['prev_close'] * 100).round(2)
        
        # Count boards backwards from today (last row)
        boards = 0
        current_idx = -1
        
        # Check if today is strictly limit up (approx > 9.5 for non-ST, >19.5 for 20cm)
        today_pct = df.iloc[-1]['pct']
        is_20cm = code.startswith(('300', '688'))
        threshold = 19.5 if is_20cm else 9.5
        if 'ST' in name: threshold = 4.8
        
        if today_pct >= threshold:
            boards = 1
            # Check previous days
            for i in range(2, len(df)+1):
                idx = -i
                pct = df.iloc[idx]['pct']
                if pct >= threshold:
                    boards += 1
                else:
                    break
        
        if boards >= 2:
            ladder.append({
                "code": code,
                "name": name,
                "boards": boards,
                "pct": today_pct,
                "price": df.iloc[-1]['close']
            })

    # Sort by boards descending
    ladder.sort(key=lambda x: x['boards'], reverse=True)
    return ladder

if __name__ == "__main__":
    results = scan_market()
    print(f"\nFound {len(results)} stocks with 2+ boards.")
    if results:
        print(f"{'Code':<8} {'Name':<10} {'Boards':<6} {'Price':<8}")
        print("-" * 40)
        for r in results:
            print(f"{r['code']:<8} {r['name']:<10} {r['boards']:<6} {r['price']:<8}")
    else:
        print("Today market sentiment is extremely weak (Ice Point). No continuous limit up stocks found.")
