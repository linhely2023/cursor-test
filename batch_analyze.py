import requests
import pandas as pd
import time
import os

# Clear proxy environment variables to avoid connection issues
os.environ.pop("HTTP_PROXY", None)
os.environ.pop("HTTPS_PROXY", None)
os.environ.pop("http_proxy", None)
os.environ.pop("https_proxy", None)

stocks = [
    ("300316", "晶盛机电", "sz")
]

def get_stock_data(code, market):
    full_code = f"{market}{code}"
    url = f"http://web.ifzq.gtimg.cn/appstock/app/fqkline/get?_var=kline_dayqfq&param={full_code},day,,,320,qfq"
    
    try:
        # Use the working proxy from plot_kline_tencent.py
        proxies = {"http": "http://localhost:7897", "https": "http://localhost:7897"}
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
            "Referer": "http://gu.qq.com/"
        }
        response = requests.get(url, timeout=10, proxies=proxies, headers=headers)
        
        if response.status_code != 200:
            return None

        content = response.text
        if not content or '=' not in content:
            return None

        json_str = content.split('=', 1)[1]
        data = pd.read_json(json_str)
        
        kline_data = []
        if full_code in data['data']:
            stock_data = data['data'][full_code]
            if 'qfqday' in stock_data:
                kline_data = stock_data['qfqday']
            elif 'day' in stock_data:
                kline_data = stock_data['day']
        
        if not kline_data:
            return None

        # Convert to DataFrame
        core_data = [row[:6] for row in kline_data]
        df = pd.DataFrame(core_data, columns=['Date', 'Open', 'Close', 'High', 'Low', 'Volume'])
        df['Date'] = pd.to_datetime(df['Date'])
        df.set_index('Date', inplace=True)
        for col in ['Open', 'Close', 'High', 'Low', 'Volume']:
            df[col] = df[col].astype(float)
        
        # Calculate Technical Indicators (RSI and MA20 Bias)
        df['MA20'] = df['Close'].rolling(20).mean()
        df['Bias_MA20'] = (df['Close'] - df['MA20']) / df['MA20'] * 100
        
        # RSI(14)
        delta = df['Close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        df['RSI'] = 100 - (100 / (1 + rs))

        return df

    except Exception as e:
        print(f"Error fetching {full_code}: {e}")
        return None

print(f"{'Code':<8} {'Name':<10} {'Date':<12} {'Close':<8} {'Change%':<8} {'MA5':<8} {'RSI(14)':<8} {'Bias20%':<8} {'Trend'}")
print("-" * 100)

for code, name, market in stocks:
    df = get_stock_data(code, market)
    if df is not None and not df.empty:
        # Get last 5 days to focus on recent trend
        last_n = df.tail(5)
        for index, row in last_n.iterrows():
            date_str = index.strftime('%Y-%m-%d')
            close = row['Close']
            # Calculate change from previous close
            try:
                prev_idx = df.index.get_loc(index) - 1
                if prev_idx >= 0:
                    prev_close = df.iloc[prev_idx]['Close']
                    change_pct = (close - prev_close) / prev_close * 100
                else:
                    change_pct = 0.0
            except:
                change_pct = 0.0
            
            vol = row['Volume']
            
            # Recalculate MA5 including the current day for the current row context
            ma5 = df['Close'].rolling(5).mean().loc[index]
            rsi = row['RSI']
            bias = row['Bias_MA20']
            
            trend = "Above MA5" if close > ma5 else "Below MA5"
            
            print(f"{code:<8} {name:<10} {date_str:<12} {close:<8.2f} {change_pct:<8.2f} {ma5:<8.2f} {rsi:<8.2f} {bias:<8.2f} {trend}")
        print("-" * 100)
    else:
        print(f"{code:<8} {name:<10} Fetch Failed")
    time.sleep(0.5)
