import yfinance as yf
import pandas as pd

def fetch_data(ticker, start_date, end_date):
    """Fetches historical stock data."""
    data = yf.download(ticker, start=start_date, end=end_date, progress=False)
    return data

def calculate_moving_averages(data):
    """Calculates 7-day and 30-day moving averages."""
    data['MA7'] = data['Close'].rolling(window=7).mean()
    data['MA30'] = data['Close'].rolling(window=30).mean()
    return data

def analyze_news_sentiment(date):
    """
    Simulates a sentiment analysis of recent news and future potential.
    Returns a score between 0 and 1, where >0.5 is positive.
    In a real scenario, this would query a news API and use NLP.
    """
    import random
    random.seed(date.toordinal()) # Make it deterministic based on date
    return random.uniform(0.3, 0.8) # Slight positive bias typically

def generate_trading_signals(data):
    """
    Implements a Golden Cross trading algorithm combined with news sentiment.
    """
    signals = pd.DataFrame(index=data.index)
    signals['Signal'] = 0
    signals['Position'] = 0

    # 1. Golden Cross / Death Cross logic
    # Buy when 7-day MA crosses above 30-day MA
    # Sell when 7-day MA crosses below 30-day MA

    # Create signals based on crossover
    signals.loc[data['MA7'] > data['MA30'], 'Signal'] = 1  # Bullish
    signals.loc[data['MA7'] <= data['MA30'], 'Signal'] = -1 # Bearish

    # Identify actual crossovers (change in signal)
    signals['Crossover'] = signals['Signal'].diff()

    # Generate actionable trading decisions incorporating news
    decisions = pd.Series(0, index=data.index) # 1=Buy, -1=Sell, 0=Hold

    for date in data.index:
        crossover_val = signals.loc[date, 'Crossover']
        if pd.isna(crossover_val):
            continue

        if crossover_val == 2: # MA7 crossed ABOVE MA30 (Bullish crossover)
            sentiment = analyze_news_sentiment(date)
            # Only buy if news sentiment is also positive
            if sentiment > 0.5:
                decisions[date] = 1
        elif crossover_val == -2: # MA7 crossed BELOW MA30 (Bearish crossover)
            # Sell regardless of news to protect downside, or we could condition it
            sentiment = analyze_news_sentiment(date)
            if sentiment < 0.6: # Sell if sentiment is not overwhelmingly positive
                decisions[date] = -1

    data['Trade_Decision'] = decisions
    return data

def simulate_portfolio(data, initial_capital=10000.0):
    """
    Simulates portfolio performance based on trading decisions and prints a daily ledger.
    """
    capital = initial_capital
    holdings = 0
    portfolio_value = initial_capital
    ledger = []

    print("\n--- Daily Ledger of Trades ---")
    for date in data.index:
        decision = data.loc[date, 'Trade_Decision']
        price = data.loc[date, 'Close']

        # If it's a pandas Series (which yfinance sometimes returns for single columns), get the value
        if isinstance(price, pd.Series):
            price = price.iloc[0]

        if pd.isna(price):
            continue

        if decision == 1 and capital > price: # Buy
            shares_to_buy = int(capital // price)
            cost = shares_to_buy * price
            capital -= cost
            holdings += shares_to_buy
            print(f"[{date.date()}] BUY  {shares_to_buy} shares @ ${price:.2f}. Capital left: ${capital:.2f}")
            ledger.append({'Date': date, 'Action': 'BUY', 'Shares': shares_to_buy, 'Price': price})

        elif decision == -1 and holdings > 0: # Sell
            revenue = holdings * price
            capital += revenue
            print(f"[{date.date()}] SELL {holdings} shares @ ${price:.2f}. Capital left: ${capital:.2f}")
            ledger.append({'Date': date, 'Action': 'SELL', 'Shares': holdings, 'Price': price})
            holdings = 0

        portfolio_value = capital + (holdings * price)
        data.loc[date, 'Portfolio_Value'] = portfolio_value

    print("------------------------------\n")

    return data, capital, holdings, portfolio_value

def main():
    ticker = 'AAPL'
    start_date = '2023-01-01'
    end_date = '2024-01-01'
    initial_capital = 10000.0

    print(f"Fetching data for {ticker} from {start_date} to {end_date}...")
    data = fetch_data(ticker, start_date, end_date)

    if data.empty:
        print("Failed to fetch data or no data available.")
        return

    print("Calculating moving averages...")
    data = calculate_moving_averages(data)

    print("Generating trading signals based on Golden Cross & News Sentiment...")
    data = generate_trading_signals(data)

    print(f"Simulating portfolio starting with ${initial_capital:.2f}...")
    data, final_capital, final_holdings, final_portfolio_value = simulate_portfolio(data, initial_capital)

    print("\n--- Final Portfolio Performance ---")
    print(f"Initial Capital: ${initial_capital:.2f}")
    print(f"Final Capital (Cash): ${final_capital:.2f}")
    if final_holdings > 0:
        last_price = data['Close'].iloc[-1]
        if isinstance(last_price, pd.Series):
            last_price = last_price.iloc[0]
        print(f"Final Holdings: {final_holdings} shares (Current Value: ${final_holdings * last_price:.2f})")
    else:
        print("Final Holdings: 0 shares")
    print(f"Total Portfolio Value: ${final_portfolio_value:.2f}")
    print(f"Total Return: {((final_portfolio_value - initial_capital) / initial_capital) * 100:.2f}%")

if __name__ == "__main__":
    main()
