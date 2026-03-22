#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
聚宽量化策略 - 最简单的入门策略（单均线策略）
=============================================
这是最简单的量化策略，适合初学者理解量化交易的基本流程

策略逻辑：
- 如果当前价格高于5日均线，买入
- 如果当前价格低于5日均线，卖出

回测设置：
- 回测时间：2022-01-01 到 2023-12-31
- 初始资金：100,000元
- 回测频率：日线
- 标的：沪深300ETF（510300.XSHG）- ETF没有印花税，适合入门
"""

from jqdata import *

# 初始化函数
def initialize(context):
    """
    策略初始化 - 只执行一次
    """
    # 设置标的：沪深300ETF（指数基金，跟踪沪深300指数）
    g.security = '510300.XSHG'
    
    # 设置基准为沪深300指数
    set_benchmark('000300.XSHG')
    
    # 开启动态复权（真实价格）
    set_option('use_real_price', True)
    
    # 设置交易费用（ETF没有印花税，只有佣金）
    set_order_cost(OrderCost(
        open_tax=0,
        close_tax=0,          # ETF卖出不收印花税
        open_commission=0.0003,
        close_commission=0.0003,
        min_commission=5
    ), type='stock')
    
    # 每天开盘运行
    run_daily(trade, time='every_bar')
    
    log.info('===== 策略初始化完成 =====')
    log.info('标的：沪深300ETF（%s）' % g.security)
    log.info('策略逻辑：价格>MA5买入，价格<MA5卖出')


# 交易函数
def trade(context):
    """
    每天执行的交易逻辑
    """
    security = g.security
    
    # 获取最近5天的收盘价
    # attribute_history(标的, 天数, 周期, 字段)
    close_data = attribute_history(security, 5, '1d', ['close'])
    
    # 计算5日均线
    ma5 = close_data['close'].mean()
    
    # 当前价格
    current_price = close_data['close'][-1]
    
    # 获取当前持仓
    position = context.portfolio.positions.get(security)
    has_position = position is not None and position.closeable_amount > 0
    
    # 获取可用现金
    cash = context.portfolio.available_cash
    
    # 交易逻辑
    if current_price > ma5:
        # 价格高于均线，买入信号
        if not has_position:
            # 全仓买入（计算能买多少股，必须是100的整数倍）
            amount = int(cash / current_price / 100) * 100
            if amount >= 100:
                order(security, amount)
                log.info('【买入】价格%.2f > MA5(%.2f)，买入%d股' % (current_price, ma5, amount))
    
    elif current_price < ma5:
        # 价格低于均线，卖出信号
        if has_position:
            # 清仓卖出
            order_target(security, 0)
            log.info('【卖出】价格%.2f < MA5(%.2f)，清仓卖出' % (current_price, ma5))
    
    # 记录数据用于画图
    record(
        price=current_price,
        ma5=ma5
    )


"""
【这个策略为什么简单？】

1. 只用一个标的（ETF），不用选股
2. 只用一个指标（5日均线），不用复杂计算
3. ETF交易成本低（无印花税）
4. 逻辑清晰：高于均线就买，低于均线就卖

【运行步骤】

1. 登录聚宽官网
2. 进入"策略研究" -> "新建策略"
3. 复制代码到编辑器
4. 设置回测参数：
   - 开始日期：2022-01-01
   - 结束日期：2023-12-31
   - 初始资金：100000
   - 频率：每天
5. 点击"运行回测"

【量化交易闭环流程】

1. 初始化（initialize）
   ↓
2. 获取数据（attribute_history）
   ↓
3. 计算指标（mean）
   ↓
4. 生成信号（if判断）
   ↓
5. 执行交易（order/order_target）
   ↓
6. 回到第2步（循环执行）

【注意事项】

- 这个策略是教学用的，实际使用可能会频繁交易
- 真实策略需要加入更多过滤条件（如趋势判断、止损等）
- 回测结果不代表未来收益
"""
