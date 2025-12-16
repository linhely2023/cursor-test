import requests
import pandas as pd
import sys
import argparse

def get_kline_data(stock_code, days=100):
    """
    Fetch Kline data from Tencent Finance (gtimg).
    Stock code format: sh600000 or sz000001
    """
    # Auto-detect prefix if missing
    if not stock_code.startswith(('sh', 'sz')):
        if stock_code.startswith('6'):
            stock_code = 'sh' + stock_code
        else:
            stock_code = 'sz' + stock_code

    url = f"http://web.ifzq.gtimg.cn/appstock/app/fqkline/get?_var=kline_dayqfq&param={stock_code},day,,,{days},qfq"
    
    try:
        response = requests.get(url)
        content = response.text
        # Parse the weird json/variable format from gtimg
        json_str = content.split('=', 1)[1]
        data = pd.read_json(json_str)
        
        # Extract the actual kline data
        qfq_data = data['data'][stock_code]['qfqday']
        
        df = pd.DataFrame(qfq_data, columns=['date', 'open', 'close', 'high', 'low', 'volume'])
        df['open'] = pd.to_numeric(df['open'])
        df['close'] = pd.to_numeric(df['close'])
        df['high'] = pd.to_numeric(df['high'])
        df['low'] = pd.to_numeric(df['low'])
        df['volume'] = pd.to_numeric(df['volume'])
        
        return df
    except Exception as e:
        print(f"Error fetching data for {stock_code}: {e}")
        return None

def calculate_rsi(df, periods=14):
    delta = df['close'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=periods).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=periods).mean()
    
    rs = gain / loss
    df['rsi'] = 100 - (100 / (1 + rs))
    return df

def analyze_stock(code, name="Unknown"):
    df = get_kline_data(code)
    if df is None or df.empty:
        return None

    df = calculate_rsi(df)
    latest = df.iloc[-1]
    prev = df.iloc[-2]
    
    # Basic calculations for the specific rules provided
    is_red_close = latest['close'] > latest['open']
    pct_change = (latest['close'] - prev['close']) / prev['close'] * 100
    
    # Volume comparison (proxy for turnover continuity if we had capital data, 
    # but here we use relative volume)
    vol_ratio = latest['volume'] / prev['volume']
    
    return {
        "code": code,
        "date": latest['date'],
        "close": latest['close'],
        "pct_change": round(pct_change, 2),
        "rsi": round(latest['rsi'], 2),
        "vol_ratio": round(vol_ratio, 2),
        "last_vol": latest['volume'],
        "prev_vol": prev['volume']
    }

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python plot_kline_tencent.py <stock_code1> <stock_code2> ...")
        sys.exit(1)

    codes = sys.argv[1:]
    results = []
    
    print(f"Fetching data for: {codes}")
    for code in codes:
        res = analyze_stock(code)
        if res:
            results.append(res)
    
    if results:
        df_res = pd.DataFrame(results)
        print("\nDATA_TABLE_START")
        print(df_res.to_markdown(index=False))
        print("DATA_TABLE_END")
