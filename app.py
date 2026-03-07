import streamlit as st
from ib_async import *
import datetime
import pandas as pd

# --- Page Config ---
st.set_page_config(page_title="IBKR Covered Call Bot", layout="wide")
st.title("🍏 TSLA Covered Call Analyzer")

# --- Sidebar Inputs ---
st.sidebar.header("Trade Settings")
ticker_input = st.sidebar.text_input("Ticker Symbol", value="TSLA")
cost_basis = st.sidebar.number_input("Your Cost Basis ($)", value=350.0)
shares = st.sidebar.number_input("Shares Owned", value=100, step=100)
port_choice = st.sidebar.selectbox("API Port", [7496, 7497], index=0)

# --- Connection Logic ---
def run_analysis():
    ib = IB()
    try:
        ib.connect('127.0.0.1', port_choice, clientId=10)
        
        # 1. Market Data Type
        now = datetime.datetime.now()
        is_open = now.weekday() < 5 and (9, 30) <= (now.hour, now.minute) <= (16, 0)
        ib.reqMarketDataType(1 if is_open else 4)

        # 2. Get Stock Data
        stock = Stock(ticker_input, 'SMART', 'USD')
        ib.qualifyContracts(stock)
        ticker = ib.reqMktData(stock, '', False, False)
        ib.sleep(2)
        
        curr_price = ticker.marketPrice()
        if curr_price == 0 or str(curr_price) == 'nan':
            curr_price = ticker.close if ticker.close > 0 else ticker.last

        # 3. Get Options
        chains = ib.reqSecDefOptParams(stock.symbol, '', stock.secType, stock.conId)
        chain = next(c for c in chains if c.exchange == 'SMART')
        
        # Target closest expiry to 14 days out
        target_expiry = '20260320' 
        target_strike = min([s for s in chain.strikes if s > curr_price], 
                            key=lambda x: abs(x - (curr_price * 1.12)))

        # 4. Get Option Price
        contract = Option(ticker_input, target_expiry, target_strike, 'C', 'SMART')
        ib.qualifyContracts(contract)
        opt_ticker = ib.reqMktData(contract, "101", False, False)
        ib.sleep(3)

        premium = opt_ticker.marketPrice()
        if premium <= 0 or str(premium) == 'nan':
            premium = opt_ticker.close if opt_ticker.close > 0 else 0.0

        return {
            "price": curr_price,
            "strike": target_strike,
            "expiry": target_expiry,
            "premium": premium,
            "is_open": is_open
        }
    finally:
        ib.disconnect()

# --- UI Layout ---
if st.button("🔍 Run Analysis"):
    with st.spinner("Connecting to TWS..."):
        data = run_analysis()
        
        # Top Metrics
        col1, col2, col3 = st.columns(3)
        col1.metric("Current Price", f"${data['price']:.2f}")
        col2.metric("Target Strike", f"${data['strike']}")
        col3.metric("Est. Premium", f"${data['premium']:.2f}")

        # Analysis
        st.divider()
        total_income = data['premium'] * shares
        profit_if_called = ((data['strike'] - cost_basis) * shares) + total_income

        st.subheader("Potential Outcome")
        res_col1, res_col2 = st.columns(2)
        res_col1.write(f"**Total Cash Collected:** ${total_income:,.2f}")
        res_col2.write(f"**Total Profit if Sold at ${data['strike']}:** ${profit_if_called:,.2f}")

        if data['price'] < cost_basis:
            st.error(f"Decision: ❌ WAIT. Price is below your ${cost_basis} cost basis.")
        elif data['premium'] == 0:
            st.warning("Decision: 🌙 Market is closed. No live premium found.")
        else:
            st.success("Decision: ✅ PROCEED. Conditions meet your criteria.")