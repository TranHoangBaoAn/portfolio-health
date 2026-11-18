from portfolio_health import universe


def test_parse_universe_filters_boards_and_symbols_and_keeps_latest():
    rows = [
        {"board": "HOSE", "symbol": "FPT", "tradingDate": "2026/11/10", "refPrice": "100", "ceiling": "107", "floor": "93"},
        {"board": "HOSE", "symbol": "FPT", "tradingDate": "2026/11/12", "refPrice": "110", "ceiling": "117", "floor": "103"},
        {"board": "HNX", "symbol": "SHS", "tradingDate": "2026/11/12", "refPrice": "15", "ceiling": "16", "floor": "14"},
        {"board": "UPCOM", "symbol": "BSR", "tradingDate": "2026/11/12", "refPrice": "20", "ceiling": "23", "floor": "17"},
        {"board": "HOSE", "symbol": "E1VFVN30", "tradingDate": "2026/11/12", "refPrice": "1", "ceiling": "1", "floor": "1"},
        {"board": "DERIVATIVES", "symbol": "VN30F", "tradingDate": "2026/11/12", "refPrice": "1", "ceiling": "1", "floor": "1"},
    ]
    df = universe.parse_universe(rows)
    assert set(df["symbol"]) == {"FPT", "SHS", "BSR"}
    assert df.loc[df["symbol"] == "FPT", "ref_price"].iloc[0] == 110