import requests
import pandas as pd
import time
import os

# 配置区：您的白名单
KEEP_LIST = ['300316', '000158', '300613', '300339', '000821', '603002', '002115', '601360', '001696', '300266', '002218']

def get_stock_data(code):
    # 自动判断市场前缀
    market = 'sz'
    if code.startswith('6'):
        market = 'sh'
    
    full_code = f"{market}{code}"
    # 使用腾讯接口
    url = f"http://web.ifzq.gtimg.cn/appstock/app/fqkline/get?_var=kline_dayqfq&param={full_code},day,,,320,qfq"
    
    try:
        # 尝试直连，如果失败可能需要代理，这里先尝试直连
        response = requests.get(url, timeout=5)
        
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

        # 转换为 DataFrame
        core_data = [row[:6] for row in kline_data]
        df = pd.DataFrame(core_data, columns=['Date', 'Open', 'Close', 'High', 'Low', 'Volume'])
        df['Date'] = pd.to_datetime(df['Date'])
        df.set_index('Date', inplace=True)
        for col in ['Open', 'Close', 'High', 'Low', 'Volume']:
            df[col] = df[col].astype(float)
        
        return df

    except Exception as e:
        print(f"Error fetching {code}: {e}")
        return None

def analyze_stock(code, df):
    close = df['Close']
    ma5 = close.rolling(window=5).mean().iloc[-1]
    ma20 = close.rolling(window=20).mean().iloc[-1]
    last_price = close.iloc[-1]
    
    # RSI
    delta = close.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
    rs = gain / loss
    rsi = 100 - (100 / (1 + rs)).iloc[-1]
    
    return {
        'code': code,
        'price': last_price,
        'ma5': ma5,
        'ma20': ma20,
        'rsi': rsi,
        'trend': 'Bullish' if last_price > ma20 else 'Bearish',
        'status': 'Oversold' if rsi < 30 else ('Overbought' if rsi > 70 else 'Neutral')
    }

print(f"{'代码':<8} {'现价':<8} {'MA5':<8} {'MA20':<8} {'RSI':<8} {'趋势':<10} {'状态'}")
print("-" * 70)

results = []
for code in KEEP_LIST:
    df = get_stock_data(code)
    if df is not None:
        res = analyze_stock(code, df)
        print(f"{res['code']:<8} {res['price']:<8.2f} {res['ma5']:<8.2f} {res['ma20']:<8.2f} {res['rsi']:<8.2f} {res['trend']:<10} {res['status']}")
        results.append(res)
    else:
        print(f"{code:<8} Data Error")

print("\n--- 杂毛剔除建议 ---")
for res in results:
    # 简单的杂毛判定逻辑：趋势向下 且 RSI 没有超跌 (没有反弹预期) 且 跌破 MA20
    if res['trend'] == 'Bearish' and res['rsi'] > 35 and res['rsi'] < 60:
         print(f"⚠️ {res['code']} 建议剔除：趋势已坏(破MA20)且RSI({res['rsi']:.2f})处于中间尴尬位置，既无强支撑也无超跌反弹动力。")

