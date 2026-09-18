# Portfolio model

The authoritative local ledger records contributions, withdrawals, buys, sells, dividends, fees, tax payments and splits. Unique client references make retries idempotent. Future ledger events, overdrafts, overselling, negative and non-finite amounts are rejected. Monetary arithmetic uses Decimal before serialization.

Purchases create dated lots; sales consume FIFO lots and compute realized P&L. Purchase fees enter basis. Splits multiply quantity and divide basis per share. Unpriced positions leave capital and P&L unavailable rather than assigning zero. Current capital equals cash plus marked holdings; investment P&L subtracts net external contributions.

Groww reconciliation is observational: it compares live holdings and cash against the ledger. It never manufactures contributions, tax-lot dates or income to close a discrepancy. Record missing actual transactions and re-run sync.

TWRR uses a valuation timeline and removes external flows. Exact flow-boundary quotes are required when existing holdings are present; otherwise TWRR/CAGR/drawdown are withheld. XIRR uses dated investor cash flows and terminal capital, with multiple-root detection. Annualized growth requires at least a year. Snapshot prices are only as trustworthy as their source and freshness.
