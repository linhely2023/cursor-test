
import tushare as ts
import pandas as pd
import datetime

ts.set_token('3e24030e82f863fee084269e74b56a67d14a4d79940c79848b8ce09d')
pro = ts.pro_api()

def get_market_scan(date_str):
    print(f"Analyzing for date: {date_str}")
    
    # 1. Get Daily Data for all stocks to find limit ups
    try:
        df = pro.daily(trade_date=date_str)
    except:
        print("Failed to get daily data via tushare")
        return

    # Filter for limit up (approx > 9%)
    limit_ups = df[df['pct_chg'] > 9.0].copy()
    print(f"Total Limit Ups (approx): {len(limit_ups)}")
    
    # We need to determine consecutive boards. 
    # To do this accurately, we need previous days data.
    # Let's just focus on the specific stocks we see in the screenshot plus known leaders.
    
    target_stocks = [
        '002471.SZ', # Zhongchao
        '002639.SZ', # Snowman
        '002682.SZ', # Longzhou
        '001208.SZ', # Hualing
        '603601.SH', # Zaisheng
        '600865.SH', # Baida
        '600151.SH', # Hangtian Jidian
        '000890.SZ', # Faersheng
        '002300.SZ', # Taiyang
        '601700.SH', # Fengfan
        '002374.SZ', # Zhongrui
        '600192.SH', # Changcheng
        '000158.SZ', # Changshan (Old dragon check)
        '300339.SZ', # Runhe (Old dragon check)
        '601360.SH', # 360 (Old dragon check)
        '300265.SZ', # Tongguang (Previous leader)
        '000801.SZ', # Jiuzhou (Previous leader)
    ]
    
    start_date = (datetime.datetime.strptime(date_str, '%Y%m%d') - datetime.timedelta(days=30)).strftime('%Y%m%d')
    
    results = []
    
    for code in target_stocks:
        # Get daily data
        stock_df = pro.daily(ts_code=code, start_date=start_date, end_date=date_str)
        if stock_df.empty:
            continue
            
        stock_df = stock_df.sort_values('trade_date')
        
        # Calculate RSI
        delta = stock_df['close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=6).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=6).mean()
        rs = gain / loss
        rsi6 = 100 - (100 / (1 + rs))
        stock_df['RSI6'] = rsi6
        
        # Get latest data
        latest = stock_df.iloc[-1]
        prev = stock_df.iloc[-2] if len(stock_df) > 1 else latest
        
        # Calculate Volume Change
        vol_ratio = latest['vol'] / prev['vol'] if prev['vol'] > 0 else 0
        
        # Determine consecutive boards (simple check of pct_chg > 9)
        # Check last 5 days
        consecutive = 0
        for i in range(len(stock_df)-1, -1, -1):
            if stock_df.iloc[i]['pct_chg'] > 9.0:
                consecutive += 1
            else:
                break
                
        # Basic Info
        info = {
            'code': code,
            'price': latest['close'],
            'pct_chg': latest['pct_chg'],
            'vol_ratio': vol_ratio,
            'rsi6': latest['RSI6'],
            'consecutive': consecutive,
            'amount_yi': latest['amount'] / 100000 # in 100M (Yi) ? No, amount is in 1000s usually in tushare daily? 
            # Tushare amount is in 1000s (千元). So amount/10000 = Yi (亿元)
        }
        
        # Name lookup (simple map or skip)
        results.append(info)

    # Sort by consecutive boards desc
    results.sort(key=lambda x: x['consecutive'], reverse=True)
    
    print(f"{'Code':<10} {'Price':<8} {'Chg%':<6} {'Boards':<6} {'VolRatio':<8} {'RSI6':<8} {'Amount(Y)':<8}")
    for r in results:
        print(f"{r['code']:<10} {r['price']:<8} {r['pct_chg']:<6.2f} {r['consecutive']:<6} {r['vol_ratio']:<8.2f} {r['rsi6']:<8.2f} {r['amount_yi']/10000:<8.2f}")

if __name__ == "__main__":
    get_market_scan('20251215')

