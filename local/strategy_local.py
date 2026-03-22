#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
本地版本量化策略 - 使用 yfinance 替代 jqdata
=============================================
无需聚宽平台，可在本地直接运行

安装依赖:
    pip install yfinance pandas numpy

运行方式:
    python strategy_local.py
"""

import yfinance as yf
import pandas as pd
from datetime import datetime

class LocalBacktest:
    """本地回测框架"""

    def __init__(self, initial_cash=100000):
        self.initial_cash = initial_cash
        self.cash = initial_cash
        self.position = 0  # 持仓股数
        self.trades = []

    def run_backtest(self, symbol, start_date, end_date):
        """运行回测"""
        print(f"正在下载 {symbol} 数据...")
        stock = yf.Ticker(symbol)
        df = stock.history(start=start_date, end=end_date)

        if df.empty:
            print("未获取到数据，请检查股票代码")
            return

        print(f"获取到 {len(df)} 条数据\n")

        # 计算5日均线
        df['MA5'] = df['Close'].rolling(window=5).mean()

        # 遍历每个交易日
        for i in range(5, len(df)):
            date = df.index[i]
            current_price = df['Close'].iloc[i]
            ma5 = df['MA5'].iloc[i]

            # 跳过NaN值
            if pd.isna(ma5):
                continue

            # 交易逻辑: 价格 > MA5 买入, 价格 < MA5 卖出
            if current_price > ma5:
                # 买入信号
                if self.position == 0:
                    amount = int(self.cash / current_price / 100) * 100
                    if amount >= 100:
                        cost = amount * current_price * 1.0003
                        if cost <= self.cash:
                            self.position = amount
                            self.cash -= cost
                            self.trades.append({
                                'date': date,
                                'action': '买入',
                                'price': current_price,
                                'amount': amount
                            })
                            print(f"[{date.strftime('%Y-%m-%d')}] 买入 {amount}股 @ ¥{current_price:.2f}")

            elif current_price < ma5:
                # 卖出信号
                if self.position > 0:
                    revenue = self.position * current_price * 0.9997
                    self.cash += revenue
                    self.trades.append({
                        'date': date,
                        'action': '卖出',
                        'price': current_price,
                        'amount': self.position
                    })
                    print(f"[{date.strftime('%Y-%m-%d')}] 卖出 {self.position}股 @ ¥{current_price:.2f}")
                    self.position = 0

        # 计算最终收益
        final_value = self.cash + self.position * df['Close'].iloc[-1]
        profit = final_value - self.initial_cash
        profit_pct = (profit / self.initial_cash) * 100

        print(f"\n========== 回测结果 ==========")
        print(f"初始资金: ¥{self.initial_cash:,.2f}")
        print(f"最终资金: ¥{final_value:,.2f}")
        print(f"总收益: ¥{profit:,.2f} ({profit_pct:+.2f}%)")
        print(f"交易次数: {len(self.trades)}")

        return df


if __name__ == '__main__':
    # 创建回测实例
    bt = LocalBacktest(initial_cash=100000)

    # 运行回测 (510300.SS = 沪深300ETF)
    bt.run_backtest(
        symbol='510300.SS',
        start_date='2022-01-01',
        end_date='2023-12-31'
    )
