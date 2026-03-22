#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
聚宽量化策略 - 最简单的双均线策略案例
======================================
策略逻辑：
- 当短期均线（MA5）上穿长期均线（MA20）时买入
- 当短期均线（MA5）下穿长期均线（MA20）时卖出
- 这是一个经典的趋势跟踪策略

回测设置：
- 回测时间：2020-01-01 到 2023-12-31
- 初始资金：100,000元
- 回测频率：日线
- 标的：平安银行（000001.XSHE）
"""

# 导入聚宽函数库
from jqdata import *

# ============================================
# 初始化函数 - 策略开始时只执行一次
# ============================================
def initialize(context):
    """
    初始化函数，设定要操作的股票、基准等
    context: 策略上下文对象，包含账户信息、时间等
    """
    # 设置要操作的股票：平安银行（聚宽代码格式：股票代码.交易所后缀）
    # XSHE = 深交所，XSHG = 上交所
    g.security = '000001.XSHE'
    
    # 设定沪深300作为基准，用于对比策略表现
    set_benchmark('000300.XSHG')
    
    # 开启动态复权模式（真实价格模式）
    # 开启后，分红送股等会自动处理，保证价格连续性
    set_option('use_real_price', True)
    
    # 设置交易费用
    # 买入佣金：万分之三，卖出佣金：万分之三，印花税：千分之一（卖出时）
    # 最低佣金：5元
    set_order_cost(OrderCost(
        open_tax=0,           # 买入印花税（股票买入不收印花税）
        close_tax=0.001,      # 卖出印花税（千分之一）
        open_commission=0.0003,  # 买入佣金（万分之三）
        close_commission=0.0003, # 卖出佣金（万分之三）
        close_today_commission=0, # 平今佣金（T+1市场不适用）
        min_commission=5      # 最低佣金
    ), type='stock')
    
    # 设置运行频率：每天开盘时运行
    # time='every_bar' 表示每个bar运行一次（日线回测就是每天运行）
    run_daily(market_open, time='every_bar')
    
    log.info('策略初始化完成，标的：%s' % g.security)


# ============================================
# 交易逻辑函数 - 每天开盘时执行
# ============================================
def market_open(context):
    """
    每天开盘时运行的交易逻辑
    """
    security = g.security
    
    # --------------------------------------------------
    # 第一步：获取历史数据计算均线
    # --------------------------------------------------
    # attribute_history: 获取单个标的的历史数据
    # 参数：security（标的代码）、count（获取多少根K线）、unit（时间周期）、fields（字段列表）
    # 返回：DataFrame，包含 open, high, low, close, volume 等字段
    close_data = attribute_history(security, 25, '1d', ['close'])
    
    # 计算5日均线（MA5）和20日均线（MA20）
    # 取最近5天和20天的收盘价平均值
    MA5 = close_data['close'][-5:].mean()   # 最近5天收盘价的平均值
    MA20 = close_data['close'][-20:].mean() # 最近20天收盘价的平均值
    
    # 获取当前价格（上一交易日的收盘价）
    current_price = close_data['close'][-1]
    
    # 获取前一天的均线值（用于判断金叉/死叉）
    if len(close_data) >= 21:
        MA5_prev = close_data['close'][-6:-1].mean()
        MA20_prev = close_data['close'][-21:-1].mean()
    else:
        # 数据不足，不进行交易
        return
    
    # --------------------------------------------------
    # 第二步：获取账户信息
    # --------------------------------------------------
    # context.portfolio: 账户总览
    # - available_cash: 可用现金
    # - total_value: 总资产
    # - positions: 持仓字典
    cash = context.portfolio.available_cash
    
    # 检查当前是否持有该股票
    if security in context.portfolio.positions:
        position = context.portfolio.positions[security]
        current_amount = position.closeable_amount  # 可卖出的股数（T+1）
    else:
        current_amount = 0
    
    # --------------------------------------------------
    # 第三步：交易逻辑判断
    # --------------------------------------------------
    
    # 金叉判断：MA5上穿MA20（昨天MA5<MA20，今天MA5>MA20）
    golden_cross = (MA5_prev < MA20_prev) and (MA5 > MA20)
    
    # 死叉判断：MA5下穿MA20（昨天MA5>MA20，今天MA5<MA20）
    death_cross = (MA5_prev > MA20_prev) and (MA5 < MA20)
    
    # --------------------------------------------------
    # 第四步：执行交易
    # --------------------------------------------------
    
    # 金叉买入信号：没有持仓时买入
    if golden_cross and current_amount == 0:
        # 计算可以买入的股数（一手=100股，必须整数）
        # 用90%的现金买入，留一些余地
        buy_amount = int((cash * 0.9) / current_price / 100) * 100
        
        if buy_amount >= 100:  # 至少买一手
            # order(标的, 股数)：正数买入，负数卖出
            order(security, buy_amount)
            log.info('>>> 金叉买入 %s，价格：%.2f，数量：%d' % (security, current_price, buy_amount))
    
    # 死叉卖出信号：有持仓时卖出
    elif death_cross and current_amount > 0:
        # order_target(标的, 目标股数)：调整到目标持仓数量
        # 设为0表示清仓
        order_target(security, 0)
        log.info('>>> 死叉卖出 %s，价格：%.2f，数量：%d' % (security, current_price, current_amount))
    
    # --------------------------------------------------
    # 第五步：记录数据（用于画图）
    # --------------------------------------------------
    # record函数可以在回测结果中画出指标曲线
    record(
        price=current_price,    # 记录价格
        MA5=MA5,                # 记录MA5
        MA20=MA20               # 记录MA20
    )
    
    # 打印每日状态
    log.info('日期：%s，价格：%.2f，MA5：%.2f，MA20：%.2f，持仓：%d' % 
             (context.current_dt.date(), current_price, MA5, MA20, current_amount))


# ============================================
# 策略说明
# ============================================
"""
【如何运行这个策略】

1. 打开聚宽官网：https://www.joinquant.com
2. 登录后进入"量化研究平台" -> "策略研究"
3. 点击"新建策略"，选择"空白策略"
4. 将上面的代码复制到策略编辑器中
5. 在右侧设置回测参数：
   - 回测时间：2020-01-01 到 2023-12-31
   - 初始资金：100000
   - 回测频率：日线
6. 点击"运行回测"按钮

【策略核心概念解释】

1. 金叉（Golden Cross）：短期均线上穿长期均线，视为买入信号
2. 死叉（Death Cross）：短期均线下穿长期均线，视为卖出信号
3. 动态复权：开启后系统会自动处理分红送股，保证价格连续性
4. T+1：A股实行T+1交易制度，当天买入的股票第二天才能卖出

【关键API说明】

- initialize(context): 策略初始化，只执行一次
- run_daily(func, time): 设置定时运行
- attribute_history(): 获取历史行情数据
- order(security, amount): 按股数下单
- order_target(security, amount): 目标持仓下单
- record(): 记录数据用于画图
- log.info(): 打印日志

【回测结果解读】

回测完成后，系统会展示：
- 累计收益率：策略整体的收益情况
- 年化收益率：折算到每年的收益率
- 最大回撤：策略从高点到低点的最大跌幅
- 夏普比率：收益与风险的比值
- Beta/Alpha：相对于基准的风险和超额收益
- 收益曲线图：策略净值与基准的对比
"""
