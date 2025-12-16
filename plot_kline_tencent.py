import requests
import pandas as pd
import sys
import os

# 禁止弹窗画图，只做数据分析 (避免无头环境报错)
import matplotlib
matplotlib.use('Agg') 
import mplfinance as mpf

def analyze_stock(stock_code):
    # 腾讯财经接口
    # 注意：A股代码在腾讯接口可能需要特殊处理
    # sz300316 -> sz300316 (深市)
    # sh600519 -> sh600519 (沪市)
    url = f"http://web.ifzq.gtimg.cn/appstock/app/fqkline/get?_var=kline_dayqfq&param={stock_code},day,,,320,qfq"
    
    # 尝试备用接口 (有些股票可能在不同的接口路径下)
    # 如果是港股(hk开头)，用 hkfqkline；如果是A股，用 fqkline
    if stock_code.startswith('hk'):
        url = f"http://web.ifzq.gtimg.cn/appstock/app/hkfqkline/get?_var=kline_dayqfq&param={stock_code},day,,,320,qfq"
    else:
        url = f"http://web.ifzq.gtimg.cn/appstock/app/fqkline/get?_var=kline_dayqfq&param={stock_code},day,,,320,qfq"

    print(f"Getting data for {stock_code} ...")

    try:
        # 1. 请求数据
        proxies = {"http": "http://localhost:7897", "https": "http://localhost:7897"}
        response = requests.get(url, timeout=10, proxies=proxies)
        
        if response.status_code != 200:
            print(f"ERROR: HTTP {response.status_code}")
            return

        content = response.text
        if not content or '=' not in content:
            print("ERROR: Invalid response format")
            return

        json_str = content.split('=', 1)[1]
        data = pd.read_json(json_str)
        
        # 2. 解析数据
        # 腾讯接口返回的数据结构可能嵌套在 'qfqday' 或 'day' 中
        kline_data = []
        if stock_code in data['data']:
            stock_data = data['data'][stock_code]
            if 'qfqday' in stock_data:
                kline_data = stock_data['qfqday']
            elif 'day' in stock_data:
                kline_data = stock_data['day']
        
        if not kline_data:
            print(f"ERROR: Data not found for {stock_code}")
            # 打印一下keys方便调试
            # print(f"Available keys: {data['data'].keys() if 'data' in data else 'None'}")
            return

        # 3. 转换为 DataFrame
        core_data = [row[:6] for row in kline_data]
        df = pd.DataFrame(core_data, columns=['Date', 'Open', 'Close', 'High', 'Low', 'Volume'])
        
        # 4. 数据清洗
        df['Date'] = pd.to_datetime(df['Date'])
        df.set_index('Date', inplace=True)
        
        for col in ['Open', 'Close', 'High', 'Low', 'Volume']:
            df[col] = df[col].astype(float)

        # --- 技术指标分析 ---
        close = df['Close']
        # 移动平均线
        ma5 = close.rolling(window=5).mean().iloc[-1]
        ma10 = close.rolling(window=10).mean().iloc[-1]
        ma20 = close.rolling(window=20).mean().iloc[-1]
        ma60 = close.rolling(window=60).mean().iloc[-1]
        
        last_price = close.iloc[-1]
        prev_price = close.iloc[-2]
        change_amt = last_price - prev_price
        change_pct = (change_amt / prev_price) * 100
        
        # RSI (相对强弱指标)
        delta = close.diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs)).iloc[-1]

        print("-" * 30)
        print(f"REPORT: {stock_code}")
        print("-" * 30)
        print(f"Date: {df.index[-1].date()}")
        print(f"Price: {last_price:.3f}")
        print(f"Change: {change_amt:+.3f} ({change_pct:+.2f}%)")
        print(f"MA Info: MA5={ma5:.2f}, MA10={ma10:.2f}, MA20={ma20:.2f}, MA60={ma60:.2f}")
        print(f"RSI(14): {rsi:.2f}")
        
        print("\n[SIGNAL ANALYSIS]")
        
        # 趋势判断
        if last_price > ma20:
            print("Trend: BULLISH (Above MA20)")
        else:
            print("Trend: BEARISH (Below MA20)")
            
        # 短线信号
        if last_price > ma5 and ma5 > ma10:
            print("Short-term: STRONG (Above MA5, MA5>MA10)")
        elif last_price < ma5:
            print("Short-term: WEAK (Below MA5)")
            
        # RSI 信号
        if rsi > 70:
            print("RSI Status: OVERBOUGHT (>70) -> Risk of pullback")
        elif rsi < 30:
            print("RSI Status: OVERSOLD (<30) -> Potential bounce")
        else:
            print("RSI Status: NEUTRAL")

        print("-" * 30)

    except Exception as e:
        print(f"EXCEPTION: {e}")

if __name__ == "__main__":
    code = "hk01877"
    if len(sys.argv) > 1:
        code = sys.argv[1]
    analyze_stock(code)
