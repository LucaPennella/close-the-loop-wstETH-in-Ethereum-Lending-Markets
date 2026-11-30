-- Share of wstETH supplied in "atomic" loop transactions (same tx contains a WETH borrow for the same account).
-- Uses the Spellbook table aave_ethereum.supply / aave_ethereum.borrow where available (Aave V3 Core); adapt for Spark.
WITH s AS (
  SELECT tx_hash, on_behalf_of, amount, block_time
  FROM aave_ethereum.supply
  WHERE version = '3' AND token_address = 0x7f39C581F595B53c5cb19bD0b3f8dA6c935E2Ca0 AND transaction_type = 'deposit'
), b AS (
  SELECT DISTINCT tx_hash, on_behalf_of
  FROM aave_ethereum.borrow
  WHERE version = '3' AND token_address = 0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2 AND transaction_type = 'borrow'
)
SELECT date_trunc('quarter', s.block_time) AS q,
       SUM(s.amount)                                                AS wst_supplied,
       SUM(CASE WHEN b.tx_hash IS NOT NULL THEN s.amount END)       AS wst_atomic,
       SUM(CASE WHEN b.tx_hash IS NOT NULL THEN s.amount END) / SUM(s.amount) AS atomic_share
FROM s LEFT JOIN b ON s.tx_hash = b.tx_hash AND s.on_behalf_of = b.on_behalf_of
GROUP BY 1 ORDER BY 1
-- NOTE: column names of the Spellbook lending tables change over time; verify against the current schema.
