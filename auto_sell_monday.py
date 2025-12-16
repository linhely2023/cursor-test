# -*- encoding: utf-8 -*-

import datetime
import time
import requests
import sys

# 尝试导入交易接口
try:
    from StockOrderApi import *
except ImportError:
    print("❌ 错误：未找到 StockOrderApi.py 文件，请确保该文件在同一目录下。")

import tushare as ts
import os
import json
from openpyxl import load_workbook

# 设置 Tushare token (请替换为您自己的 token，或者使用您 plot_kline_tencent.py 中的那个)
ts.set_token('3e24030e82f863fee084269e74b56a67d14a4d79940c79848b8ce09d')
pro = ts.pro_api()

def get_next_trade_date(start_date=None):
    """
    获取下一个有效交易日
    """
    if not start_date:
        start_date = datetime.date.today().strftime('%Y%m%d')

    # 获取未来15天的交易日历
    end_date = (datetime.datetime.strptime(start_date, '%Y%m%d') + datetime.timedelta(days=15)).strftime('%Y%m%d')

    try:
        df = pro.trade_cal(exchange='SSE', start_date=start_date, end_date=end_date, is_open='1')
        if not df.empty:
            # 确保按日期升序排序（防止接口返回降序数据）
            df = df.sort_values('cal_date')
            print(f"🔍 查询到交易日历: {df['cal_date'].tolist()}")
            # 返回最近的一个交易日
            return df['cal_date'].iloc[0]
    except Exception as e:
        print(f"⚠️ 获取交易日历失败: {e}，将使用简单日期推算")
        pass

    return None

# ================= 配置区域 =================

# 1. 白名单配置
# [2025-12-16 盘后复盘修正]
# 华菱线缆(001208): 新周期总龙，核心保护。
# 百大集团(600865): 消费避险盾，情绪对冲。
# 通宇通讯(002792): 加速先锋，趋势未坏。
# 老妖股(常山、润和、360): 保持观察。
# 移除：四川九洲(000801)、雪人股份(002639)、中超控股(002471) -> 确认已掉队，不再保护，允许卖出。
KEEP_LIST = ['001208', '600865', '002792', '000158', '300339', '601360', '300265']

# --- [优化] 白名单动态止损机制 ---
# 即使在白名单中，如果跌幅超过此阈值，也将强制止损。
# 针对掉队的“前龙头”（如中超），止损要更严格。
WHITELIST_STOP_LOSS = -5.0

# 2. 卖出配置
# [2025-12-16 情绪冰点防御]
# 恢复分批卖出，但风控更严。
SELL_RATIO = 0.5  # 每次卖出 50%
PRICE_DISCOUNT = 0.995  # 挂单折扣

# [新增] 卖出保护配置
# 开盘后 N 分钟内，除非跌幅超过 M%，否则不卖 (防止早盘剧烈波动洗盘)
PROTECT_MINUTES = 15
PROTECT_DROP_LIMIT = -7.0

# [新增] 趋势保护 (防止卖飞通光线缆这类趋势票)
# 如果 现价 > MA5 (或简单的开盘价保护)，不卖
ENABLE_TREND_PROTECT = True

# --- [新增] 做T/高抛配置 ---
DO_T_THRESHOLD = 6.0  # 涨幅超过 6% 触发高抛
# 新龙头华菱线缆、加速龙通宇、防守盾百大不做T（锁仓）
DO_T_EXCLUDE = ['001208', '002792', '600865']

# 3. 买入目标与比例 (根据策略配置)
# [重要] 恢复买入功能，但买入逻辑将极度严格 (见 start_auto_buy_loop)
REINVEST_RATIO = 0.6
MIN_INVEST_RATIO = 0.2 # 保持0，形势不对一分钱不买

# [新增] 单只股票最大持仓比例 (风控)
MAX_SINGLE_POS_RATIO = 0.45

# [核心调整] 买入目标池
# 逻辑：只做 TOP 3，拒绝杂毛。
# 1. 华菱线缆: 新周期总龙 (60%)
# 2. 百大集团: 情绪避险盾 (20%)
# 3. 通宇通讯: 缩量加速龙 (20%)
BUY_TARGETS = [
    {'code': '001208', 'name': '华菱线缆', 'ratio': 0.6}, # 新王，重仓
    {'code': '600865', 'name': '百大集团', 'ratio': 0.2}, # 防守
    {'code': '002792', 'name': '通宇通讯', 'ratio': 0.2}  # 激进
]

# 4. 时间配置
TARGET_HOUR = 9
TARGET_MINUTE = 30
TARGET_SECOND = 5
BUY_CHECK_INTERVAL = 30 # 加快扫描频率
BUY_BATCHES = 3 
BUY_GAP_PERCENT = 0.025

# 5. 账户初始资金
FOUND_LEFT = 12381
ENABLE_SENTIMENT_CONTROL = True

# [新增] 竞价风控阈值
# 只有开盘涨幅(或当前涨幅) > MIN_OPEN_PCT，才允许买入。
# 防止接盘低开弱势股。
MIN_OPEN_PCT = 1.0 # 要求至少红盘1%以上，证明有资金承接

# ===========================================

STATE_FILE = "trade_state.json"

def load_state():
    today_str = datetime.datetime.now().strftime('%Y%m%d')
    default_state = {
        'date': today_str,
        'bought_counts': {},
        'cleared_stocks': [], # 仅用于白名单或已完全清仓的票
        'sell_stage_info': {}, # [新增] 记录分批卖出的状态 {code: {'stage': 0, 'last_time': timestamp}}
        't_sell_records': {}, 
        'last_buy_prices': {},
        'total_spent': 0.0,
        'target_budget': 0.0
    }
    if not os.path.exists(STATE_FILE): return default_state
    try:
        with open(STATE_FILE, 'r') as f:
            state = json.load(f)
            if state.get('date') != today_str:
                return default_state
            # 兼容性处理
            if 'cleared_stocks' not in state: state['cleared_stocks'] = []
            if 't_sell_records' not in state: state['t_sell_records'] = {}
            if 'sell_stage_info' not in state: state['sell_stage_info'] = {}
            return state
    except: return default_state

def save_state(state):
    try:
        with open(STATE_FILE, 'w') as f: json.dump(state, f)
    except: pass

def read_market_analysis_ratio():
    # ... (保持原有逻辑)
    try:
        today_str = datetime.datetime.now().strftime('%Y%m%d')
        file_path = f"市场分析/市场分析_{today_str}.xlsx"
        if not os.path.exists(file_path):
             return REINVEST_RATIO
        wb = load_workbook(file_path)
        ws = wb["市场情绪分析"]
        for row in ws.iter_rows(values_only=True):
            if row[0] == "建议持仓比例":
                ratio_str = str(row[1]).replace('%', '')
                ratio = float(ratio_str) / 100.0
                print(f"📊 读取到今日市场建议仓位: {ratio * 100:.0f}%")
                return ratio
        return REINVEST_RATIO
    except:
        return REINVEST_RATIO

def custom_round(x, decimals=0):
    multiplier = 10 ** decimals
    return int((x * multiplier) + 0.5) / multiplier

def get_stock_realinfo_tengxun_v2(stock):
    if int(stock) >= 500000: code = 'sh' + stock
    else: code = 'sz' + stock
    url = 'http://qt.gtimg.cn/q=' + code
    try:
        res = requests.get(url, timeout=5)
        res.encoding = 'gbk'
        data = res.text.split('~')
        if len(data) < 30: return None
        return {
            'code': stock,
            'name': data[1],
            'price': float(data[3]),
            'pre_close': float(data[4]),
            'open': float(data[5]),
            'low': float(data[34]),
            'high': float(data[33]),
            'buy1': float(data[9]) if data[9] else 0
        }
    except: return None

def sell_fast(stock, price, num):
    print(f"📉 [卖出] {stock} | 数量: {num} | 价格: {price}")
    Sell(stock, int(num), float(price), 1, 0)

def monitor_and_sell_high(software_no=0):
    # 1. 监控高抛
    for stock_code in KEEP_LIST:
        if stock_code in DO_T_EXCLUDE: continue
        
        # 如果今天已经做过T卖出了，就不要再卖了，等待接回
        trade_state = load_state()
        if stock_code in trade_state.get('t_sell_records', {}):
            continue

        sellable = GetPosInfo(stock_code, 1, software_no)
        if sellable <= 0: continue
        try:
            info = get_stock_realinfo_tengxun_v2(stock_code)
            if not info: continue
            price = info['price']
            pre_close = info['pre_close']
            name = info['name']
            pct_chg = (price - pre_close) / pre_close * 100
            limit_ratio = 1.2 if stock_code.startswith(('300', '688')) else 1.1
            limit_up = custom_round(pre_close * limit_ratio, 2)
            
            if pct_chg > DO_T_THRESHOLD and price < limit_up:
                print(f"🚀 {name} 急拉 {pct_chg:.2f}%，触发高抛做T！")
                # 做T卖出一般不全卖，卖一半或者固定数量，这里假设卖一半
                t_sell_num = int((sellable / 2) / 100) * 100
                if t_sell_num < 100: t_sell_num = sellable # 少于一手就全卖
                
                sell_price = custom_round(price * 0.995, 2)
                sell_fast(stock_code, str(sell_price), t_sell_num)
                
                # 记录卖出状态
                trade_state = load_state()
                trade_state['t_sell_records'][stock_code] = {
                    'price': price, # 记录触发价格作为基准
                    'num': t_sell_num,
                    'time': datetime.datetime.now().strftime('%H:%M:%S')
                }
                save_state(trade_state)
                print(f"📝 记录做T卖出点: {name} @ {price}, 待回落接回...")
                
        except: pass

    # 2. 监控接回 (Buy Back)
    monitor_and_buy_back()

def monitor_and_buy_back():
    trade_state = load_state()
    t_records = trade_state.get('t_sell_records', {})
    if not t_records: return
    
    # 遍历已卖出的记录
    # 注意：这里需要修改字典，所以用 list(keys)
    for stock_code in list(t_records.keys()):
        record = t_records[stock_code]
        sell_price = record['price']
        sell_num = record['num']
        
        try:
            info = get_stock_realinfo_tengxun_v2(stock_code)
            if not info: continue
            price = info['price']
            name = info['name']
            
            # 接回条件：
            # 1. 现价 <= 卖出价 * 0.97 (有3%以上的差价)
            # 2. 现价 > 跌停价 (防止接到飞刀)
            target_buy_price = sell_price * 0.97
            limit_down = custom_round(info['pre_close'] * 0.9, 2) # 简易跌停计算
            
            if price <= target_buy_price and price > (limit_down + 0.05):
                print(f"🎣 {name} 回落到位 (卖{sell_price} -> 现{price})，差价>3%，执行接回！")
                
                # 检查资金
                current_cash = get_account_cash()
                cost = price * sell_num
                if current_cash >= cost:
                    buy_fast(stock_code, str(price * 1.005), sell_num) # 挂高一点点买
                    
                    # 接回成功后，清除记录，允许再次做T (或者保留记录防止频繁T)
                    # 这里选择清除，意味着今天可以反复做T
                    del trade_state['t_sell_records'][stock_code]
                    save_state(trade_state)
                    print(f"✅ {name} 做T闭环完成！")
                else:
                    print(f"⚠️ 资金不足接回 {name} (需 {cost:.2f}, 余 {current_cash:.2f})")
            else:
                # 打印一下监控状态，不用太频繁
                # print(f"👀 监控接回 {name}: 现价{price} / 目标{target_buy_price:.2f}")
                pass
                
        except Exception as e:
            print(f"接回监控出错 {stock_code}: {e}")

def buy_fast(stock, price, num):
    print(f"📈 [买入] {stock} | 数量: {num} | 价格: {price}")
    Buy(stock, int(num), float(price), 0, 0)
    print("⏳ 指令发送完毕，等待 5 秒...")
    time.sleep(5)

def get_account_cash():
    try:
        cash = GetAccountInfo('', 1, 0)
        if cash <= 0.0001:
            cash_alt = GetAccountInfo('', 2, 0)
            if cash_alt > 0: cash = cash_alt
        if cash is not None and cash >= 0: return float(cash)
    except: pass
    return FOUND_LEFT

# [新增] 分批卖出时间间隔 (分钟)
SELL_STAGE_GAP = 15

def main_auto_clear():
    # ... (保持清仓逻辑大体不变，但增强趋势保护)
    print("\n⚡⚡⚡ [阶段一] 执行清仓程序 ⚡⚡⚡")
    if SELL_RATIO <= 0: return 0.0
    
    # [新增] 读取状态，防止重启后重复卖出
    trade_state = load_state()
    cleared_list = trade_state.get('cleared_stocks', [])
    sell_stage_info = trade_state.get('sell_stage_info', {})

    software_no = 0
    total_recovered = 0.0
    all_codes_str = GetAllPositionCode(software_no)
    if not all_codes_str: return 0.0
    
    now_dt = datetime.datetime.now()
    now_ts = now_dt.timestamp()

    for stock_code in all_codes_str.split(','):
        # 如果已在完全清仓列表中，跳过
        if stock_code in cleared_list:
            continue

        is_keep = (stock_code in KEEP_LIST)
        
        # 获取实时数据
        try:
            real_data = get_stock_realinfo_tengxun_v2(stock_code)
        except: 
            time.sleep(1)
            real_data = get_stock_realinfo_tengxun_v2(stock_code)
        if not real_data: continue
        
        price = real_data['price']
        pre_close = real_data['pre_close']
        open_price = real_data['open']
        name = real_data['name']
        pct_chg = (price - pre_close) / pre_close * 100
        limit_ratio = 1.2 if stock_code.startswith(('300', '688')) else 1.1
        limit_up = custom_round(pre_close * limit_ratio, 2)
        
        sellable = GetPosInfo(stock_code, 1, software_no)
        if sellable <= 0: continue
        limit_down = custom_round(pre_close * 0.9, 2)
        if price <= limit_down + 0.01: continue # 跌停卖不出去

        # ==========================================
        # 策略 A: 白名单股 (KEEP_LIST)
        # 维持原有逻辑：趋势保护、止损保护、绝对保护
        # ==========================================
        if is_keep:
            # 1. 绝对保护
            if stock_code in ['001208', '600865', '002792']:
                print(f"🔒 {name} 为核心保护品种，不卖。")
                continue
                
            # 2. 趋势保护
            trend_ok = (price >= open_price) or (pct_chg > -2.0)
            if ENABLE_TREND_PROTECT and trend_ok:
                print(f"🛡️ {name} (白名单) 趋势尚可 ({pct_chg:.2f}%)，暂缓卖出。")
                continue
            
            # 3. 止损逻辑
            if pct_chg < WHITELIST_STOP_LOSS:
                print(f"📉 {name} 触发白名单止损 ({pct_chg:.2f}%)")
                # 执行标准卖出
                trade_num = int(sellable * SELL_RATIO / 100) * 100
                if trade_num < 100: trade_num = sellable
                sell_price = custom_round(price * PRICE_DISCOUNT, 2)
                if sell_price < limit_down: sell_price = limit_down
                sell_fast(stock_code, str(sell_price), trade_num)
                total_recovered += trade_num * sell_price
                
                # 白名单卖出一次就算“今日处理过”，或者是分批？
                # 这里维持原逻辑，加入 cleared_list 防止反复卖
                if stock_code not in cleared_list:
                    cleared_list.append(stock_code)
                    trade_state['cleared_stocks'] = cleared_list
                    save_state(trade_state)
            else:
                continue # 白名单且未触发止损，持有

        # ==========================================
        # 策略 B: 非白名单股 (弃子：中超/雪人等)
        # 执行 动态分批清仓策略 (操盘手版)
        # ==========================================
        else:
            # 初始化该股的阶段信息
            if stock_code not in sell_stage_info:
                sell_stage_info[stock_code] = {'stage': 0, 'last_time': 0}
            
            info = sell_stage_info[stock_code]
            stage = info['stage']
            last_time = info['last_time']
            
            # [操盘手逻辑 1] 涨停保护
            if price >= limit_up:
                print(f"🔒 {name} (弃子) 居然涨停了，暂停卖出！")
                continue

            # [操盘手逻辑 2] 恶劣开盘/走势熔断 -> 一键清仓
            # 如果当前跌幅超过 2%，说明资金出逃，不要分批了，直接跑
            if pct_chg < -2.0:
                print(f"🚨 {name} 走势恶劣 ({pct_chg:.2f}%)，触发止损熔断，放弃分批，直接清仓！")
                trade_num = sellable
                current_stage_name = "止损熔断(100%)"
                next_stage = 3 # 直接跳到结束
            
            # [操盘手逻辑 3] 强势暂缓 / 趋势保护 (新增)
            # 原逻辑：涨幅 > 2% 才暂缓
            # 新逻辑：只要趋势还行 (跌幅 < 2% 且 现价>开盘价)，或者 只要是红盘，就暂缓第一刀
            # 这能避免卖飞像 "通光线缆" 这种开盘微跌后迅速拉起的票
            trend_ok = (price >= open_price) or (pct_chg > -1.5) # 稍微严格一点，-1.5%以内算正常波动
            
            if stage == 0:
                if pct_chg > 2.0:
                     print(f"👀 {name} 开盘强势 ({pct_chg:.2f}%)，暂缓第一刀，观察是否冲板。")
                     continue
                elif ENABLE_TREND_PROTECT and trend_ok:
                     print(f"🛡️ {name} (弃子) 虽弱但未破位 ({pct_chg:.2f}%)，触发趋势保护，暂缓第一刀。")
                     continue

            # [操盘手逻辑 4] 正常震荡 -> 三阶梯卖出
            else:
                # 检查时间间隔 (除了第一阶段)
                time_gap = (now_ts - last_time) / 60 # 分钟
                if stage > 0 and time_gap < SELL_STAGE_GAP:
                    print(f"⏳ {name} 处于分批卖出间隔期 (已过 {time_gap:.1f}分 / 需 {SELL_STAGE_GAP}分)，暂缓。")
                    continue

                if stage == 0:
                    current_stage_name = "第一刀(1/3)"
                    trade_num = int(sellable * 0.34 / 100) * 100
                    next_stage = 1
                elif stage == 1:
                    current_stage_name = "第二刀(1/2余仓)"
                    trade_num = int(sellable * 0.5 / 100) * 100
                    next_stage = 2
                elif stage == 2:
                    current_stage_name = "第三刀(清仓)"
                    trade_num = sellable
                    next_stage = 3
                else:
                    if stock_code not in cleared_list:
                        cleared_list.append(stock_code)
                        trade_state['cleared_stocks'] = cleared_list
                        save_state(trade_state)
                    continue

            # 执行卖出
            if trade_num < 100: trade_num = sellable # 零头全卖
            if trade_num <= 0: continue

            print(f"✂️ {name} 执行弃子清仓策略 [{current_stage_name}]")
            sell_price = custom_round(price * PRICE_DISCOUNT, 2)
            if sell_price < limit_down: sell_price = limit_down
            
            sell_fast(stock_code, str(sell_price), trade_num)
            total_recovered += trade_num * sell_price
            
            # 更新状态
            sell_stage_info[stock_code] = {
                'stage': next_stage,
                'last_time': now_ts
            }
            trade_state['sell_stage_info'] = sell_stage_info
            
            # 如果是清仓操作，加入 cleared_list
            if next_stage == 3:
                cleared_list.append(stock_code)
                trade_state['cleared_stocks'] = cleared_list
            
            save_state(trade_state)
            time.sleep(1)

    return total_recovered

def start_auto_buy_loop(budget):
    trade_state = load_state()
    if trade_state['target_budget'] > 0: total_budget = trade_state['target_budget']
    else: 
        total_budget = budget
        trade_state['target_budget'] = total_budget
        save_state(trade_state)
        
    print(f"\n⚡⚡⚡ [阶段二] 自动买入策略 (预算: {total_budget:.2f}) ⚡⚡⚡")
    
    # [核心提升] 动态博弈 - 开盘后根据实时强弱重排优先级
    # 既然市场选择了最强的，我们就把钱给最强的
    # 1. 获取所有目标的实时数据
    print("⚖️ 正在进行盘中强弱PK排序...")
    scored_targets = []
    for t in BUY_TARGETS:
        info = get_stock_realinfo_tengxun_v2(t['code'])
        if info:
            pct_chg = (info['price'] - info['pre_close']) / info['pre_close'] * 100
            # 评分标准：涨幅越高分越高，封板最高分
            score = pct_chg
            limit_up = custom_round(info['pre_close'] * (1.2 if t['code'].startswith('300') else 1.1), 2)
            if info['price'] >= limit_up: score += 100 # 涨停给予极大权重
            
            scored_targets.append({
                'target': t,
                'pct_chg': pct_chg,
                'score': score,
                'price': info['price']
            })
    
    # 2. 按分数降序排列 (强的排前面)
    scored_targets.sort(key=lambda x: x['score'], reverse=True)
    
    # 3. 打印PK结果并调整策略
    # 如果第一名比第二名强太多(比如第一名涨停，第二名绿盘)，则资金向第一名倾斜
    print("\n🏆 实时强弱排名:")
    new_buy_targets = []
    
    if not scored_targets:
        print("⚠️ 无法获取行情，维持原计划。")
        current_targets = BUY_TARGETS
    else:
        top_1 = scored_targets[0]
        print(f"🥇 No.1 {top_1['target']['name']}: 涨幅 {top_1['pct_chg']:.2f}%")
        
        # 极端情况：如果只有一只票是红盘，其他都绿盘，那就只买这一只
        valid_targets = [x for x in scored_targets if x['pct_chg'] > 0] # 只看红盘的
        
        if len(valid_targets) == 0:
            print("🥶 全员绿盘/弱势，策略转为：暂时观望，不轻易下手。")
            current_targets = [] # 空列表，不买
        elif len(valid_targets) == 1:
            winner = valid_targets[0]['target']
            print(f"👉 市场唯一活口 {winner['name']}，资金将 100% 集中于此！")
            winner['ratio'] = 1.0 # 独占预算
            current_targets = [winner]
        else:
            # 正常情况：按原比例，但顺序已优化
            print("👉 按强弱顺序执行买入检查...")
            current_targets = [x['target'] for x in scored_targets]

    bought_counts = trade_state['bought_counts']
    for t in current_targets:
        if t['code'] not in bought_counts: bought_counts[t['code']] = 0
        
    while True:
        all_completed = True
        print(f"\n[{datetime.datetime.now().strftime('%H:%M:%S')}] 扫描买入机会...")
        
        # 使用经过PK排序后的 current_targets
        for target in current_targets:
            code = target['code']
            name = target['name']
            ratio = target['ratio']
            
            if bought_counts[code] >= BUY_BATCHES: continue
            all_completed = False
            
            info = get_stock_realinfo_tengxun_v2(code)
            if not info: continue
            
            price = info['price']
            pre_close = info['pre_close']
            pct_chg = (price - pre_close) / pre_close * 100
            limit_up = custom_round(pre_close * 1.1, 2)
            if code.startswith(('300', '688')): limit_up = custom_round(pre_close * 1.2, 2)
            
            # --- [核心优化] 竞价/开盘 强弱风控 ---
            # 如果是新龙头(001208)，必须强势；如果是跟风(雪人/中超)，必须弱转强
            
            # 1. 绿盘熔断：任何目标，如果是绿盘，绝对不买 (防止接盘中超)
            if pct_chg < 0:
                print(f"🛑 {name} 当前绿盘 ({pct_chg:.2f}%)，走势弱势，触发熔断不买！")
                continue
                
            # 2. 涨幅门槛：要求至少有 1% 的溢价，证明有主力点火
            if pct_chg < MIN_OPEN_PCT:
                print(f"⏳ {name} 涨幅过小 ({pct_chg:.2f}%)，等待主力点火 (需 > {MIN_OPEN_PCT}%)...")
                continue
                
            # 3. 华菱线缆(001208) 特权
            if code == '001208':
                if price >= limit_up:
                    print(f"🔒 {name} 强势封板，真龙确认，排队打板！")
                    # 放行买入
                else:
                    print(f"👍 {name} 龙头换手 ({pct_chg:.2f}%)，积极关注！")
            
            # 4. 百大(600865) / 通宇(002792) 限制
            if code in ['600865', '002792']:
                if price >= limit_up:
                    print(f"🔒 {name} 强势封板，跟随排板！")
                elif pct_chg > 2.0:
                     print(f"👌 {name} 走势健康 ({pct_chg:.2f}%)，尝试跟进。")
                else:
                    print(f"👀 {name} 涨幅不足 ({pct_chg:.2f}%)，暂时观望。")
                    continue
            
            # ... (后续资金/持仓检查逻辑保持不变)
            
            # 执行买入流程
            should_buy = True
            
            # 价格梯度检查
            last_price = trade_state['last_buy_prices'].get(code, 0.0)
            if last_price > 0:
                if abs((price - last_price)/last_price) < BUY_GAP_PERCENT:
                    should_buy = False
            
            # 单只持仓风控
            current_pos = GetPosInfo(code, 1, 0)
            if (current_pos * price) > (trade_state.get('target_budget', 60000) * MAX_SINGLE_POS_RATIO):
                 print(f"🛑 {name} 持仓已满，停止买入。")
                 bought_counts[code] = BUY_BATCHES
                 trade_state['bought_counts'][code] = BUY_BATCHES
                 save_state(trade_state)
                 should_buy = False
                 
            if should_buy:
                target_per_batch = (total_budget * ratio) / BUY_BATCHES
                estimated_cost = target_per_batch
                
                # 总预算风控
                if trade_state.get('total_spent', 0) + estimated_cost > total_budget * 1.05:
                    print("🛑 总预算耗尽，停止买入。")
                    bought_counts[code] = BUY_BATCHES
                    save_state(trade_state)
                    continue
                    
                current_cash = get_account_cash()
                buy_money = min(current_cash, target_per_batch)
                buy_num = int(buy_money / price / 100) * 100
                
                if buy_num >= 100:
                    buy_price = custom_round(price * 1.005, 2)
                    if buy_price > limit_up: buy_price = limit_up
                    buy_fast(code, str(buy_price), buy_num)
                    
                    trade_state['total_spent'] = trade_state.get('total_spent', 0) + (buy_num * buy_price)
                    bought_counts[code] += 1
                    trade_state['bought_counts'][code] = bought_counts[code]
                    trade_state['last_buy_prices'][code] = price
                    save_state(trade_state)
                    print(f"🚀 买入指令已发: {name} {buy_num}股")
                else:
                    print(f"⚠️ 资金不足买入一手 {name}")
                    
        if all_completed:
            print("🎉 所有任务完成。")
            break
            
        time.sleep(3)
        # 间歇期做T
        for _ in range(int(BUY_CHECK_INTERVAL/10)):
            monitor_and_sell_high(0)
            time.sleep(10)

def wait_until_target_time():
    print("⏳ 程序已启动，正在计算下一个交易日...")
    
    # [修复] 逻辑修正：如果当前已经过了下午3点(15:00)，说明今日休市，应该从明天开始找
    now = datetime.datetime.now()
    if now.hour >= 15:
        search_start_date = (now + datetime.timedelta(days=1)).strftime('%Y%m%d')
        print(f"🌙 当前已过收盘时间，开始查找 {search_start_date} 及之后的交易日...")
    else:
        search_start_date = now.strftime('%Y%m%d')

    # 1. 获取下一个交易日
    next_trade_date_str = get_next_trade_date(search_start_date)
    if not next_trade_date_str:
        print("⚠️ 无法获取交易日历，默认使用明天")
        next_trade_date_str = (datetime.date.today() + datetime.timedelta(days=1)).strftime('%Y%m%d')

    next_trade_date = datetime.datetime.strptime(next_trade_date_str, '%Y%m%d')
    target_time = next_trade_date.replace(hour=TARGET_HOUR, minute=TARGET_MINUTE, second=TARGET_SECOND)
    
    # 如果目标时间已经过了（比如现在是9:40，目标是9:30），且今天就是交易日
    # 注意：这里的 now 必须重新获取，或者沿用上面的 now（误差几毫秒没关系）
    if now > target_time and now.date() == next_trade_date.date():
        # 双重检查：只有在 15:00 之前才允许“立即执行”
        # 虽然上面 search_start_date 已经过滤了，但为了稳妥再加一层
        if now.hour < 15:
            print("⚠️ 当前时间已过今天的开盘时间，但仍在交易时段内，立即执行策略！")
        else:
            # 这种情况理论上不应该发生，除非 get_next_trade_date 返回了今天（逻辑错误）
            # 或者是 15:00 之后的瞬间。
            # 重新计算为明天
            print("⚠️ 异常：检测到收盘后仍锁定今日，强制修正为下一日...")
            wait_until_target_time() # 递归调用一次重新找
            return
    else:
        # 如果今天不是交易日，或者还没到时间，就等待
        print(f"📅 下一个交易时间: {target_time}")
        while True:
            now = datetime.datetime.now()
            remaining = (target_time - now).total_seconds()
            
            if remaining <= 0:
                break
                
            hours = int(remaining // 3600)
            minutes = int((remaining % 3600) // 60)
            seconds = int(remaining % 60)
            sys.stdout.write(f"\r⏳ 倒计时: {hours}小时 {minutes}分 {seconds}秒")
            sys.stdout.flush()
            time.sleep(1)

    print("\n\n⏰ 时间到！开始行动！")
    
    # 1. 先清仓
    recovered_from_sell = main_auto_clear()
    
    # 2. 计算可用资金
    cash_before_sell = get_account_cash()
    total_cash = cash_before_sell + recovered_from_sell
    print(f"💰 资金结算: 卖出前剩余 {cash_before_sell:.2f} + 卖出回款 {recovered_from_sell:.2f} = 总可用 {total_cash:.2f}")
    
    # 3. 如果有资金，进入自动买入循环
    if total_cash > 0:
        # --- [新增] 动态获取今日建议仓位 ---
        if ENABLE_SENTIMENT_CONTROL:
            market_ratio = read_market_analysis_ratio()
            # 应用保底仓位逻辑
            if market_ratio < MIN_INVEST_RATIO:
                print(f"⚠️ 市场建议仓位 ({market_ratio*100:.0f}%) 低于保底值，启用保底仓位: {MIN_INVEST_RATIO*100:.0f}% (博弈新周期)")
                final_ratio = MIN_INVEST_RATIO
            else:
                final_ratio = market_ratio
            
            # 计算实际用于复投的预算
            invest_budget = total_cash * final_ratio
            print(f"⚖️ 启用仓位控制: 总资金 {total_cash:.2f} x 仓位 {final_ratio*100:.0f}% = 预算 {invest_budget:.2f}")
        else:
            # 全仓复投
            invest_budget = total_cash
            print(f"🔥 全仓复投模式: 预算 {invest_budget:.2f} (100%)")
            
        start_auto_buy_loop(invest_budget)
    else:
        print("⚠️ 未回收任何资金且无剩余资金，无法执行买入。")


if __name__ == '__main__':
    wait_until_target_time()
