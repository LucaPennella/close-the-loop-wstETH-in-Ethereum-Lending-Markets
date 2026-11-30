-- Supply/Withdraw (reserve = wstETH) and Borrow/Repay (reserve = WETH) on Aave V3 Core, Aave V3 Lido and Spark.
-- Mirrors analysis/01_collect_lending_events.py (queries SW and BR).
WITH pools(pool, name) AS (
    VALUES (0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2, 'aave_core'),
           (0x4e033931ad43597d96D6bcc25c280717730B58B1, 'aave_lido'),
           (0xC13e21B648A5Ee794902342038FF3aDAB66BE987, 'spark')
)
SELECT p.name AS pool, l.block_number, l.block_time, l.tx_hash, l.index AS log_index,
       CASE l.topic0
         WHEN 0x2b627736bca15cd5381dcf80b0bf11fd197d01a037c52b927a881a10fb73ba61 THEN 'Supply'
         WHEN 0x3115d1449a7b732c986cba18244e897a450f61e1bb8d589cd2e69e6c8924f9f7 THEN 'Withdraw'
         WHEN 0xb3d084820fb1a9decffb176436bd02558d15fac9b0ddfed8c465bc7359d7dce0 THEN 'Borrow'
         WHEN 0xa534c8dbe71f871f9f3530e97a74601fea17b426cae02e1c5aee42c96c784051 THEN 'Repay'
       END AS event,
       bytearray_ltrim(l.topic1) AS reserve,
       bytearray_ltrim(l.topic2) AS on_behalf_of,          -- Withdraw/Repay: the position owner
       l.data
FROM ethereum.logs l JOIN pools p ON l.contract_address = p.pool
WHERE (l.topic0 IN (0x2b627736bca15cd5381dcf80b0bf11fd197d01a037c52b927a881a10fb73ba61,
                    0x3115d1449a7b732c986cba18244e897a450f61e1bb8d589cd2e69e6c8924f9f7)
       AND l.topic1 = 0x0000000000000000000000007f39c581f595b53c5cb19bd0b3f8da6c935e2ca0)
   OR (l.topic0 IN (0xb3d084820fb1a9decffb176436bd02558d15fac9b0ddfed8c465bc7359d7dce0,
                    0xa534c8dbe71f871f9f3530e97a74601fea17b426cae02e1c5aee42c96c784051)
       AND l.topic1 = 0x000000000000000000000000c02aaa39b223fe8d0a0e5c4f27ead9083c756cc2)
