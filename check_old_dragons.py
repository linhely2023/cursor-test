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
    ("000158", "常山北明", "sz"),
    ("300339", "润和软件", "sz"),
    ("601360", "三六零", "sh"),
    ("300613", "富瀚微", "sz")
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
        df['MA60'] = df['Close'].rolling(60).mean()
        df['Bias_MA20'] = (df['Close'] - df['MA20']) / df['MA20'] * 100
        
        # RSI(6) - Using 6 for short term sensitivity
        delta = df['Close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=6).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=6).mean()
        rs = gain / loss
        df['RSI6'] = 100 - (100 / (1 + rs))

        return df

    except Exception as e:
        print(f"Error fetching {full_code}: {e}")
        return None

print(f"{'Code':<8} {'Name':<10} {'Date':<12} {'Close':<8} {'Change%':<8} {'MA20':<8} {'MA60':<8} {'RSI(6)':<8} {'Status'}")
print("-" * 110)

for code, name, market in stocks:
    df = get_stock_data(code, market)
    if df is not None and not df.empty:
        # Get last 3 days
        last_n = df.tail(3)
        for index, row in last_n.iterrows():
            date_str = index.strftime('%Y-%m-%d')
            close = row['Close']
            ma20 = row['MA20']
            ma60 = row['MA60']
            rsi = row['RSI6']
            
            try:
                prev_idx = df.index.get_loc(index) - 1
                if prev_idx >= 0:
                    prev_close = df.iloc[prev_idx]['Close']
                    change_pct = (close - prev_close) / prev_close * 100
                else:
                    change_pct = 0.0
            except:
                change_pct = 0.0
            
            # Status Check
            status = "OK"
            if close < ma20:
                status = "BROKEN (MA20)"
                if close < ma60:
                    status = "DANGER (MA60)"
            elif rsi < 30:
                status = "Oversold"
            
            print(f"{code:<8} {name:<10} {date_str:<12} {close:<8.2f} {change_pct:<8.2f} {ma20:<8.2f} {ma60:<8.2f} {rsi:<8.2f} {status}")
        print("-" * 110)
    else:
        print(f"{code:<8} {name:<10} Fetch Failed")
    time.sleep(0.5)

