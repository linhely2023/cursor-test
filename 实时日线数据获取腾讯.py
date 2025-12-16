import requests
import pandas as pd

def get_kline_data(stock_code, days=100):
    """
    Fetch Kline data from Tencent Finance (gtimg).
    Stock code format: sh600000 or sz000001
    Input stock_code can be 6 digits (will auto-detect) or with prefix.
    """
    # Normalize code
    code = str(stock_code)
    if len(code) == 6:
        if code.startswith(('6', '9')):
            code = 'sh' + code
        else:
            code = 'sz' + code
    
    url = f"http://web.ifzq.gtimg.cn/appstock/app/fqkline/get?_var=kline_dayqfq&param={code},day,,,{days},qfq"
    
    try:
        response = requests.get(url, timeout=3)
        content = response.text
        if 'qfqday' not in content:
            return None
            
        json_str = content.split('=', 1)[1]
        data = pd.read_json(json_str)
        
        # Check if data exists for the code
        if code not in data['data']:
            return None
            
        qfq_data = data['data'][code].get('qfqday')
        if not qfq_data:
            return None
            
        df = pd.DataFrame(qfq_data, columns=['date', 'open', 'close', 'high', 'low', 'volume'])
        
        # Convert columns to numeric
        cols = ['open', 'close', 'high', 'low', 'volume']
        df[cols] = df[cols].apply(pd.to_numeric)
        
        return df
    except Exception as e:
        # print(f"Error fetching {stock_code}: {e}")
        return None

if __name__ == "__main__":
    # Test
    df = get_kline_data('sz002471')
    if df is not None:
        print(df.tail())
