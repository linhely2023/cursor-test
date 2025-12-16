from 实时日线数据获取腾讯 import get_stock_realinfo_tengxun_v55
import pandas as pd

stocks = ['000801', '300265', '002639', '001208', '600865', '002792', '600879', '002471', '002300', '002697', '600271']
print(f"{'Code':<8} {'Name':<8} {'Price':<8} {'PctChg':<8} {'OpenPct':<8}")
print("-" * 50)

try:
    df = get_stock_realinfo_tengxun_v55(stocks)
    if df is not None and not df.empty:
        for index, row in df.iterrows():
            code = row['code']
            name = row['name']
            price = float(row['price'])
            pre_close = float(row['pre_close'])
            open_price = float(row['open'])
            
            pct_chg = (price - pre_close) / pre_close * 100
            open_pct = (open_price - pre_close) / pre_close * 100
            
            print(f"{code:<8} {name:<8} {price:<8.2f} {pct_chg:<8.2f} {open_pct:<8.2f}")
    else:
        print("No data returned")
except Exception as e:
    print(f"Error: {e}")

