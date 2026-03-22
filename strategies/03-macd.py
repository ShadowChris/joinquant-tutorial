#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
MACD策略 - 趋势跟踪策略
============================
策略逻辑：
- 当MACD的DIF线上穿DEA线（金叉）时买入
- 当MACD的DIF线下穿DEA线（死叉）时卖出
- 这是一个经典的技术分析策略

技术指标说明：
- DIF = EMA(12) - EMA(26)，快速线
- DEA = EMA(DIF, 9)，慢速线
- MACD柱 = (DIF - DEA) × 2

回测设置：
- 回测时间：2020-01-01 到 2023-12-31
- 初始资金：100,000元
- 回测频率：日线
- 标的：沪深300ETF（510300.XSHG）
"""

from jqdata import *
import numpy as np

# ============================================
# 初始化函数 - 策略开始时只执行一次
# ============================================
def initialize(context):
    """
    初始化函数，设定要操作的股票、基准等
    """
    # 设置标的：沪深300ETF
    g.security = '510300.XSHG'

    # 设定沪深300作为基准
    set_benchmark('000300.XSHG')

    # 开启动态复权模式
    set_option('use_real_price', True)

    # 设置交易费用（ETF无印花税）
    set_order_cost(OrderCost(
        open_tax=0,
        close_tax=0,
        open_commission=0.0003,
        close_commission=0.0003,
        min_commission=5
    ), type='stock')

    # 每天开盘运行
    run_daily(trade, time='every_bar')

    log.info('===== MACD策略初始化完成 =====')
    log.info('标的：沪深300ETF（%s）' % g.security)
    log.info('策略逻辑：MACD金叉买入，死叉卖出')


# ============================================
# 计算EMA（指数移动平均）
# ============================================
def calc_ema(data, n):
    """
    计算EMA
    data: 价格序列（列表或数组）
    n: 周期
    """
    ema = []
    alpha = 2.0 / (n + 1)

    for i, price in enumerate(data):
        if i == 0:
            ema.append(price)
        else:
            ema.append(alpha * price + (1 - alpha) * ema[-1])

    return ema


# ============================================
# 计算MACD指标
# ============================================
def calc_macd(close_prices):
    """
    计算MACD指标
    返回：DIF, DEA, MACD柱
    """
    # 计算EMA12和EMA26
    ema12 = calc_ema(close_prices, 12)
    ema26 = calc_ema(close_prices, 26)

    # 计算DIF（快线）
    dif = [e12 - e26 for e12, e26 in zip(ema12, ema26)]

    # 计算DEA（慢线，DIF的9日EMA）
    dea = calc_ema(dif, 9)

    # 计算MACD柱
    macd_bar = [(d - e) * 2 for d, e in zip(dif, dea)]

    return dif, dea, macd_bar


# ============================================
# 交易函数 - 每天执行
# ============================================
def trade(context):
    """
    每天执行的交易逻辑
    """
    security = g.security

    # --------------------------------------------------
    # 第一步：获取历史数据
    # --------------------------------------------------
    # 需要至少60天的数据来计算MACD
    close_data = attribute_history(security, 80, '1d', ['close'])

    if len(close_data) < 60:
        return

    close_prices = list(close_data['close'])
    current_price = close_prices[-1]

    # --------------------------------------------------
    # 第二步：计算MACD
    # --------------------------------------------------
    dif, dea, macd_bar = calc_macd(close_prices)

    # 获取当前和前一日的DIF、DEA
    current_dif = dif[-1]
    current_dea = dea[-1]
    prev_dif = dif[-2]
    prev_dea = dea[-2]

    # --------------------------------------------------
    # 第三步：获取账户信息
    # --------------------------------------------------
    cash = context.portfolio.available_cash

    position = context.portfolio.positions.get(security)
    has_position = position is not None and position.closeable_amount > 0
    current_amount = position.closeable_amount if has_position else 0

    # --------------------------------------------------
    # 第四步：生成交易信号
    # --------------------------------------------------

    # 金叉：昨天DIF < DEA，今天DIF > DEA
    golden_cross = (prev_dif < prev_dea) and (current_dif > current_dea)

    # 死叉：昨天DIF > DEA，今天DIF < DEA
    death_cross = (prev_dif > prev_dea) and (current_dif < current_dea)

    # --------------------------------------------------
    # 第五步：执行交易
    # --------------------------------------------------

    # 金叉买入
    if golden_cross and not has_position:
        # 计算买入数量（一手100股，用90%资金）
        buy_amount = int((cash * 0.9) / current_price / 100) * 100

        if buy_amount >= 100:
            order(security, buy_amount)
            log.info('>>> MACD金叉买入 %s' % security)
            log.info('    价格：%.3f，数量：%d，DIF：%.4f，DEA：%.4f' %
                    (current_price, buy_amount, current_dif, current_dea))

    # 死叉卖出
    elif death_cross and has_position:
        order_target(security, 0)
        log.info('>>> MACD死叉卖出 %s' % security)
        log.info('    价格：%.3f，数量：%d，DIF：%.4f，DEA：%.4f' %
                (current_price, current_amount, current_dif, current_dea))

    # --------------------------------------------------
    # 第六步：记录数据
    # --------------------------------------------------
    record(
        price=current_price,
        dif=current_dif,
        dea=current_dea,
        macd=macd_bar[-1]
    )

    # 打印每日状态
    signal = ''
    if golden_cross:
        signal = '【金叉】'
    elif death_cross:
        signal = '【死叉】'

    log.info('%s 价格：%.3f，DIF：%.4f，DEA：%.4f，MACD：%.4f，持仓：%d %s' %
             (context.current_dt.date(), current_price, current_dif, current_dea,
              macd_bar[-1], current_amount, signal))


# ============================================
# 策略说明
# ============================================
"""
【MACD策略核心逻辑】

1. MACD是什么？
   - DIF（快线）：短期趋势与长期趋势的差值
   - DEA（慢线）：DIF的平滑版本
   - MACD柱：DIF与DEA的差值，显示动能

2. 为什么金叉买入？
   - 金叉表示短期趋势开始强于长期趋势
   - 上涨动能增强，可能形成上涨趋势

3. 为什么死叉卖出？
   - 死叉表示短期趋势开始弱于长期趋势
   - 下跌动能增强，可能形成下跌趋势

【如何运行这个策略】

1. 打开聚宽官网：https://www.joinquant.com
2. 进入"策略研究" -> "新建策略" -> "空白策略"
3. 复制上述代码到策略编辑器
4. 设置回测参数：
   - 回测时间：2020-01-01 到 2023-12-31
   - 初始资金：100000
   - 回测频率：日线
5. 点击"运行回测"

【回测结果解读】

- 累计收益率：策略整体的收益情况
- 年化收益率：折算到每年的收益率
- 最大回撤：从高点到低点的最大跌幅（建议<20%）
- 夏普比率：收益风险比（建议>1）
- 胜率：盈利交易次数占比

【策略优缺点】

优点：
- 比均线更平滑，减少假信号
- 能识别背离（价格与MACD走势相反）
- 趋势跟踪效果好

缺点：
- 滞后性较强（入场比双均线更晚）
- 震荡市仍有假信号
- 无法预测价格目标

【改进方向】

1. 加入过滤条件：
   - 只在趋势明确时使用（如价格在MA60上方）
   - 配合成交量确认（放量金叉更可靠）

2. 加入止损：
   - 亏损8%自动止损
   - 跌破MA20止损

3. 多因子结合：
   - MACD金叉 + RSI < 70（避免超买区买入）
"""
