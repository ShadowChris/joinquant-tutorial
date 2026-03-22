#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
布林带均值回归策略
============================
策略逻辑：
- 当价格触及布林带下轨时买入（超卖，预计回归中轨）
- 当价格触及布林带上轨时卖出（超买，预计回归中轨）
- 当价格回归中轨附近时平仓

布林带说明：
- 中轨 = N日移动平均线（通常20日）
- 上轨 = 中轨 + 2倍标准差
- 下轨 = 中轨 - 2倍标准差
- 价格通常在上下轨之间波动

回测设置：
- 回测时间：2020-01-01 到 2023-12-31
- 初始资金：100,000元
- 回测频率：日线
- 标的：沪深300ETF（510300.XSHG）

风险提示：
- 均值回归策略在趋势市会逆势操作，亏损风险大
- 建议配合趋势过滤使用（如只在MA60上方运行）
- 严格设置止损
"""

from jqdata import *
import numpy as np

# ============================================
# 初始化函数
# ============================================
def initialize(context):
    """
    策略初始化
    """
    # 设置标的：沪深300ETF
    g.security = '510300.XSHG'

    # 设定基准
    set_benchmark('000300.XSHG')

    # 开启动态复权
    set_option('use_real_price', True)

    # 设置交易费用
    set_order_cost(OrderCost(
        open_tax=0,
        close_tax=0,
        open_commission=0.0003,
        close_commission=0.0003,
        min_commission=5
    ), type='stock')

    # 每天运行
    run_daily(trade, time='every_bar')

    # 策略参数
    g.boll_period = 20      # 布林带周期
    g.boll_std = 2          # 标准差倍数
    g.stop_loss_pct = 0.08  # 止损比例8%

    log.info('===== 布林带均值回归策略初始化完成 =====')
    log.info('标的：沪深300ETF（%s）' % g.security)
    log.info('策略逻辑：触及下轨买入，触及上轨卖出')
    log.info('布林带周期：%d日，标准差倍数：%d' % (g.boll_period, g.boll_std))


# ============================================
# 计算布林带
# ============================================
def calc_bollinger(close_prices, period=20, std_multiplier=2):
    """
    计算布林带
    返回：中轨、上轨、下轨
    """
    if len(close_prices) < period:
        return None, None, None

    # 取最近period天的收盘价
    recent_prices = close_prices[-period:]

    # 中轨 = 移动平均线
    middle = np.mean(recent_prices)

    # 标准差
    std = np.std(recent_prices)

    # 上轨和下轨
    upper = middle + std_multiplier * std
    lower = middle - std_multiplier * std

    return middle, upper, lower


# ============================================
# 交易函数
# ============================================
def trade(context):
    """
    每天执行的交易逻辑
    """
    security = g.security

    # --------------------------------------------------
    # 第一步：获取历史数据
    # --------------------------------------------------
    close_data = attribute_history(security, 40, '1d', ['close'])

    if len(close_data) < g.boll_period:
        return

    close_prices = list(close_data['close'])
    current_price = close_prices[-1]

    # --------------------------------------------------
    # 第二步：计算布林带
    # --------------------------------------------------
    middle, upper, lower = calc_bollinger(
        close_prices, g.boll_period, g.boll_std
    )

    if middle is None:
        return

    # 计算带宽（波动率）
    bandwidth = (upper - lower) / middle * 100

    # --------------------------------------------------
    # 第三步：获取账户信息
    # --------------------------------------------------
    cash = context.portfolio.available_cash

    position = context.portfolio.positions.get(security)
    has_position = position is not None and position.closeable_amount > 0
    current_amount = position.closeable_amount if has_position else 0

    # 获取持仓成本（用于止损）
    avg_cost = position.avg_cost if has_position else 0

    # --------------------------------------------------
    # 第四步：止损检查
    # --------------------------------------------------
    if has_position:
        loss_pct = (avg_cost - current_price) / avg_cost
        if loss_pct > g.stop_loss_pct:
            order_target(security, 0)
            log.info('>>> 触发止损，卖出 %s' % security)
            log.info('    成本：%.3f，现价：%.3f，亏损：%.2f%%' %
                    (avg_cost, current_price, loss_pct * 100))
            return

    # --------------------------------------------------
    # 第五步：生成交易信号
    # --------------------------------------------------

    # 信号判断
    touch_lower = current_price <= lower      # 触及下轨
    touch_upper = current_price >= upper      # 触及上轨
    near_middle = abs(current_price - middle) / middle < 0.01  # 接近中轨

    # --------------------------------------------------
    # 第六步：执行交易
    # --------------------------------------------------

    # 触及下轨 + 无持仓 → 买入（均值回归）
    if touch_lower and not has_position:
        # 计算买入数量
        buy_amount = int((cash * 0.9) / current_price / 100) * 100

        if buy_amount >= 100:
            order(security, buy_amount)
            log.info('>>> 触及下轨买入 %s' % security)
            log.info('    价格：%.3f，下轨：%.3f，中轨：%.3f，数量：%d' %
                    (current_price, lower, middle, buy_amount))

    # 触及上轨 + 有持仓 → 卖出（获利了结）
    elif touch_upper and has_position:
        order_target(security, 0)
        log.info('>>> 触及上轨卖出 %s' % security)
        log.info('    价格：%.3f，上轨：%.3f，中轨：%.3f，数量：%d' %
                (current_price, upper, middle, current_amount))

    # --------------------------------------------------
    # 第七步：记录数据
    # --------------------------------------------------
    record(
        price=current_price,
        middle=middle,
        upper=upper,
        lower=lower,
        bandwidth=bandwidth
    )

    # 打印每日状态
    signal = ''
    if touch_lower:
        signal = '【触及下轨】'
    elif touch_upper:
        signal = '【触及上轨】'
    elif near_middle:
        signal = '【回归中轨】'

    log.info('%s 价格：%.3f，中轨：%.3f，上轨：%.3f，下轨：%.3f，带宽：%.2f%%，持仓：%d %s' %
             (context.current_dt.date(), current_price, middle, upper, lower,
              bandwidth, current_amount, signal))


# ============================================
# 策略说明
# ============================================
"""
【布林带均值回归策略核心逻辑】

1. 什么是布林带？
   - 中轨：N日移动平均线
   - 上轨：中轨 + 2倍标准差（价格压力线）
   - 下轨：中轨 - 2倍标准差（价格支撑线）
   - 带宽：反映市场波动性

2. 为什么触及下轨买入？
   - 价格低于正常波动范围，被"低估"
   - 预计价格会回归中轨
   - 统计学原理：95%的价格在±2倍标准差内

3. 为什么触及上轨卖出？
   - 价格高于正常波动范围，被"高估"
   - 预计价格会回归中轨
   - 获利了结，等待下次机会

【如何运行这个策略】

1. 打开聚宽官网：https://www.joinquant.com
2. 新建策略，复制上述代码
3. 设置回测参数：
   - 回测时间：2020-01-01 到 2023-12-31
   - 初始资金：100000
   - 回测频率：日线
4. 点击"运行回测"

【策略优缺点】

优点：
- 震荡市表现好，胜率高
- 有明确的买卖区间
- 统计学原理支撑

缺点：
- 趋势市会逆势操作，亏损严重
- 需要严格止损
- 假突破会触发止损

【关键风险】

均值回归策略的最大风险是"接飞刀"：
- 在下跌趋势中，价格持续触及下轨
- 每次买入都被套
- 如果不止损，亏损会不断扩大

这就是为什么必须设置止损！

【改进方向】

1. 加入趋势过滤：
   - 只在价格在MA60上方时做多
   - 避免在熊市中逆势买入

2. 轨道收窄过滤：
   - 带宽收窄表示波动降低
   - 此时突破可靠性更高

3. 多周期确认：
   - 日线触及下轨 + 周线趋势向上

4. 分批建仓：
   - 触及下轨买入1/3
   - 继续下跌再买入1/3
   - 避免一次性满仓被套

【注意事项】

1. 本策略适合震荡市，不适合单边市
2. 务必设置止损，防止大幅亏损
3. 建议先用模拟盘测试1-2个月
4. 回测结果不代表未来收益
"""
