-- wstETH Transfer events after the last block of our dataset (for incremental updates).
-- Dune: ethereum.logs (raw) to keep logIndex; replace {{from_block}} with the next block to fetch.
SELECT
    block_number,
    tx_hash,
    index                                                    AS log_index,
    bytearray_ltrim(topic1)                                  AS "from",
    bytearray_ltrim(topic2)                                  AS "to",
    bytearray_to_uint256(data) / 1e18                        AS amount
FROM ethereum.logs
WHERE contract_address = 0x7f39C581F595B53c5cb19bD0b3f8dA6c935E2Ca0
  AND topic0 = 0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef
  AND block_number >= {{from_block}}
ORDER BY block_number, index
