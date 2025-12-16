import requests
import json

def get_zt_pool():
    # Eastmoney Limit Up Pool API
    url = "http://push2ex.eastmoney.com/getTopicZTPool"
    params = {
        "ut": "7eea3edcaed734bea9cbfc24409ed989",
        "dpt": "wz.ztzt"
    }
    try:
        res = requests.get(url, params=params, timeout=5)
        if res.status_code == 200:
            data = res.json()
            if 'data' in data and 'pool' in data['data']:
                return data['data']['pool']
    except Exception as e:
        print(f"Error: {e}")
    return []

pool = get_zt_pool()
print(f"Total in pool: {len(pool)}")
if len(pool) > 0:
    print(pool[0])
