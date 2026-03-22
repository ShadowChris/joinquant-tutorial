#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
多因子选股策略 - 低估值+高质量
================================
策略逻辑：
- 从全市场选股（排除ST、停牌等）
- 用PE（市盈率）和ROE（净资产收益率）两个因子综合打分
- PE越低越好（估值低）
- ROE越高越好（质量好）
- 每月初调仓，持有得分最高的N只股票

因子说明：
- PE（市盈率）= 股价 / 每股收益，反映估值水平
- ROE（净资产收益率）= 净利润 / 净资产，反映盈利能力
- 选股逻辑：低估值 + 高质量

回测设置：
- 回测时间：2020-01-01 到 2023-12-31
- 初始资金：100,000元
- 回测频率：日线
- 股票数量：持仓10只
- 调仓周期：每月第一个交易日

风险提示：
- 多因子策略依赖基本面数据，注意财报发布时间
- 小市值股票可能存在流动性风险
- 建议设置止损
"""

from jqdata import *
import pandas as pd

# ============================================
# 初始化函数
# ============================================
def initialize(context):
    """
    策略初始化
    """
    # 设定基准
    set_benchmark('000300.XSHG')

    # 开启动态复权
    set_option('use_real_price', True)

    # 设置交易费用
    set_order_cost(OrderCost(
        open_tax=0,
        close_tax=0.001,
        open_commission=0.0003,
        close_commission=0.0003,
        min_commission=5
    ), type='stock')

    # 策略参数
    g.stock_count = 10      # 持仓股票数量
    g.stock_pool = None     # 股票池（沪深300成分股）

    # 每月第一个交易日调仓
    run_monthly(rebalance, monthday=1, time='open')

    log.info('===== 多因子选股策略初始化完成 =====')
    log.info('选股逻辑：低PE + 高ROE')
    log.info('持仓数量：%d只' % g.stock_count)
    log.info('调仓周期：每月第一个交易日')


# ============================================
# 获取股票池
# ============================================
def get_stock_pool(context):
    """
    获取股票池（沪深300成分股）
    """
    # 获取沪深300成分股
    stocks = get_index_stocks('000300.XSHG')

    # 过滤：排除ST、停牌、科创板（688开头）
    filtered_stocks = []
    current_data = get_current_data()

    for stock in stocks:
        # 排除停牌
        if current_data[stock].paused:
            continue
        # 排除ST
        if current_data[stock].is_st:
            continue
        # 排除科创板（688开头）
        if stock.startswith('688'):
            continue
        filtered_stocks.append(stock)

    return filtered_stocks


# ============================================
# 获取因子数据
# ============================================
def get_factor_data(stocks, context):
    """
    获取PE和ROE数据
    返回：DataFrame，包含code, pe, roe
    """
    # 获取PE（市盈率，TTM）
    pe_data = get_valuation(stocks, end_date=context.previous_date, fields=['pe_ratio'])

    # 获取ROE（净资产收益率，TTM）
    # 使用财务数据中的roe
    q = query(
        income.code,
        income.operating_profit,  # 营业利润
        balance.total_owner_equities  # 股东权益
    ).filter(
        income.code.in_(stocks)
    )

    # 获取最新财务数据
    financial_data = get_fundamentals(q, date=context.previous_date)

    # 合并数据
    result = []
    for stock in stocks:
        try:
            # 获取PE
            pe_row = pe_data[pe_data['code'] == stock]
            if len(pe_row) == 0:
                continue
            pe = pe_row['pe_ratio'].values[0]

            # PE为负或为空，排除
            if pd.isna(pe) or pe <= 0:
                continue

            # 获取ROE（简化计算，使用TTM数据）
            roe = 0
            fin_row = financial_data[financial_data['code'] == stock]
            if len(fin_row) > 0:
                profit = fin_row['operating_profit'].values[0]
                equity = fin_row['total_owner_equities'].values[0]
                if equity > 0:
                    roe = profit / equity * 100

            result.append({
                'code': stock,
                'pe': pe,
                'roe': roe
            })
        except:
            continue

    return pd.DataFrame(result)


# ============================================
# 因子打分
# ============================================
def score_stocks(factor_df):
    """
    对股票进行打分
    - PE越低，得分越高
    - ROE越高，得分越高
    """
    if len(factor_df) == 0:
        return []

    # PE得分：PE越小得分越高（取倒数）
    factor_df['pe_score'] = 1 / factor_df['pe']

    # ROE得分：ROE越大得分越高
    factor_df['roe_score'] = factor_df['roe']

    # 标准化（Z-score）
    factor_df['pe_score_norm'] = (factor_df['pe_score'] - factor_df['pe_score'].mean()) / factor_df['pe_score'].std()
    factor_df['roe_score_norm'] = (factor_df['roe_score'] - factor_df['roe_score'].mean()) / factor_df['roe_score'].std()

    # 综合得分（等权重）
    factor_df['total_score'] = factor_df['pe_score_norm'] + factor_df['roe_score_norm']

    # 按得分排序
    factor_df = factor_df.sort_values('total_score', ascending=False)

    return factor_df['code'].tolist()


# ============================================
# 调仓函数
# ============================================
def rebalance(context):
    """
    每月调仓
    """
    log.info('===== %s 开始调仓 =====' % context.current_dt.date())

    # --------------------------------------------------
    # 第一步：获取股票池
    # --------------------------------------------------
    stock_pool = get_stock_pool(context)
    log.info('股票池数量：%d只' % len(stock_pool))

    # --------------------------------------------------
    # 第二步：获取因子数据
    # --------------------------------------------------
    factor_df = get_factor_data(stock_pool, context)

    if len(factor_df) == 0:
        log.info('未获取到有效因子数据，跳过本次调仓')
        return

    log.info('有效股票数量：%d只' % len(factor_df))

    # --------------------------------------------------
    # 第三步：打分选股
    # --------------------------------------------------
    selected_stocks = score_stocks(factor_df)

    # 取前N只
    target_stocks = selected_stocks[:g.stock_count]

    log.info('选中股票：%s' % str(target_stocks))

    # 打印选中股票的因子
    for stock in target_stocks[:5]:  # 只打印前5只
        row = factor_df[factor_df['code'] == stock]
        if len(row) > 0:
            log.info('  %s: PE=%.2f, ROE=%.2f%%' %
                    (stock, row['pe'].values[0], row['roe'].values[0]))

    # --------------------------------------------------
    # 第四步：调仓
    # --------------------------------------------------
    adjust_positions(context, target_stocks)


def adjust_positions(context, target_stocks):
    """
    调整持仓
    """
    # 当前持仓
    current_holdings = list(context.portfolio.positions.keys())

    # 要卖出的股票（不在目标列表中）
    stocks_to_sell = [s for s in current_holdings if s not in target_stocks]

    # 要买入的股票（目标列表中但未持仓）
    stocks_to_buy = [s for s in target_stocks if s not in current_holdings]

    # --------------------------------------------------
    # 卖出
    # --------------------------------------------------
    for stock in stocks_to_sell:
        order_target(stock, 0)
        log.info('>>> 卖出 %s' % stock)

    # --------------------------------------------------
    # 买入
    # --------------------------------------------------
    if len(target_stocks) > 0:
        # 每只股票的仓位（等权重）
        position_per_stock = context.portfolio.total_value / len(target_stocks)

        for stock in target_stocks:
            # 获取当前价格
            current_data = get_current_data()
            if stock not in current_data or current_data[stock].paused:
                continue

            current_price = current_data[stock].day_open

            # 计算买入数量
            buy_amount = int(position_per_stock / current_price / 100) * 100

            if buy_amount >= 100:
                order_target(stock, buy_amount)
                log.info('>>> 买入 %s，价格%.2f，数量%d' %
                        (stock, current_price, buy_amount))


# ============================================
# 每日检查（可选）
# ============================================
def handle_data(context, data):
    """
    每天运行（可用于止损等）
    """
    # 可以在这里加入每日止损逻辑
    pass


# ============================================
# 策略说明
# ============================================
"""
【多因子选股策略核心逻辑】

1. 什么是多因子选股？
   - 用多个指标综合评估股票
   - 避免单一指标的局限性
   - 寻找"又好又便宜"的股票

2. 本策略的两个因子：

   PE（市盈率）：
   - PE = 股价 / 每股收益
   - PE越低，表示估值越低
   - 低PE意味着"便宜"

   ROE（净资产收益率）：
   - ROE = 净利润 / 净资产
   - ROE越高，表示盈利能力越强
   - 高ROE意味着"质量好"

   选股逻辑：低PE + 高ROE = "又好又便宜"

3. 因子打分方法：
   - PE取倒数（越小越好→越大越好）
   - ROE直接使用（越大越好）
   - 标准化处理（消除量纲差异）
   - 等权重求和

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
- 分散持仓，降低个股风险
- 定期调仓，保持组合质量
- 基本面支撑，逻辑清晰
- 适合长期持有

缺点：
- 依赖财报数据，有延迟
- 调仓频率低，可能错过短期机会
- 小市值股票流动性风险
- 需要较多资金才能分散

【关键问题】

1. 未来函数风险：
   - 财报数据有发布时间延迟
   - 聚宽会自动处理，但要注意

2. 调仓成本：
   - 每月换仓，交易费用累计
   - 持仓数量多，管理复杂

3. 市场风格切换：
   - 价值因子在某些时期可能失效
   - 成长风格盛行时跑输大盘

【改进方向】

1. 增加因子：
   - PB（市净率）：低PB因子
   - 动量因子：过去1个月涨幅
   - 波动因子：低波动股票

2. 行业中性：
   - 每个行业限制最多2只
   - 避免行业集中风险

3. 市值筛选：
   - 排除太小市值的股票
   - 提高流动性

4. 加入止损：
   - 单只股票亏损10%止损
   - 保护本金

5. 动态权重：
   - 根据因子有效性调整权重
   - 如PE因子失效时降低其权重

【注意事项】

1. 本策略需要基本面数据，回测较慢
2. 建议先在小范围测试（如沪深300成分股）
3. 实际运行要关注财报发布时间和延迟
4. 建议先用模拟盘运行1-2个月
5. 回测结果不代表未来收益

【多因子策略的学习路径】

初级阶段（本策略）：
- 2-3个简单因子
- 等权重打分
- 沪深300成分股

中级阶段：
- 5-10个因子
- 动态权重
- 全市场选股
- 行业中性

高级阶段：
- 因子正交化（消除相关性）
- 机器学习选股
- 多策略组合
- 动态调仓频率
"""
