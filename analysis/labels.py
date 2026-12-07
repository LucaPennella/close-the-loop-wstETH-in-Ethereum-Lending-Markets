"""Labels and categories for the custody universe (analysis/14_holder_universe.py).

Every address selected by the rule (>= 1% of circulating wstETH at any month end since Dec. 2021) has an entry.
Sources: Etherscan public name tags and contract names (checked 1 Dec. 2026), cross-checked with on-chain getters
cached in data/raw/holder_probe.json (bytecode size, name/symbol, UNDERLYING_ASSET_ADDRESS, asset, Safe owners).
"Inferred" means the protocol is inferred from the deployer label or the verified source, not from a name tag.
"""
L_AAVE, L_OTHER, DEX, BRIDGE, VAULT, SAFE, EOA_T, EOA_U = (
    "Lending (Aave/Spark)", "Lending/CDP (other)", "DEX liquidity", "Bridges", "Restaking & yield vaults",
    "Multisig & custody wallets", "EOA (tagged)", "EOA (no public tag)")
CATS = [L_AAVE, L_OTHER, DEX, BRIDGE, VAULT, SAFE, EOA_T, EOA_U]
LABELS = {
    # lending markets studied at position level (aToken = custody contract of the wstETH collateral)
    "0x0b925ed163218f6662a35e0f0371ac234f9e9371": ("Aave V3 Core (aEthwstETH)", L_AAVE),
    "0x12b54025c112aa61face2cdb7118740875a566e9": ("Spark (spwstETH)", L_AAVE),
    "0xc035a7cf15375ce2706766804551791ad035e0c2": ("Aave V3 Lido (aEthLidowstETH)", L_AAVE),
    # other lending, CDP and derivatives protocols (balances only)
    "0x10cd5fbe1b404b7e19ef964b63939907bdaf42e2": ("Sky WSTETH-A join", L_OTHER),
    "0x248ccbf4864221fc0e840f29bb042ad5bfc89b5c": ("Sky WSTETH-B join", L_OTHER),
    "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb": ("Morpho Blue", L_OTHER),
    "0x471686c42792f93528b000bef54bc10e3aa2045f": ("Morpho Midnight", L_OTHER),
    "0x52aa899454998be5b000ad077a46bbe360f4e497": ("Fluid Liquidity", L_OTHER),
    "0xa17581a9e3356d9a858b789d68b4d866e593ae94": ("Compound III cWETHv3", L_OTHER),
    "0xc3d688b66703497daa19211eedff47f25384cdc3": ("Compound III cUSDCv3", L_OTHER),
    "0x3afdc9bca9213a35503b077a6072f3d0d5ab0840": ("Compound III cUSDTv3", L_OTHER),
    "0xcca852bc40e560adc3b1cc58ca5b55638ce826c9": ("Aave Core Hub (v4)", L_OTHER),
    "0x27182842e098f60e3d576794a5bffb0777e025d3": ("Euler v1", L_OTHER),
    "0xbfd291da8a403daaf7e5e9dc1ec0aceacd4848b9": ("dForce iwstETH", L_OTHER),
    "0x37417b2238aa52d0dd2d6252d989e728e8f706e4": ("Curve crvUSD LLAMMA (wstETH)", L_OTHER),
    "0xbf6883a03fd2fcfa1b9fc588ad6193b3c3178f8f": ("Prisma TroveManager (inferred)", L_OTHER),
    "0x5f59b322eb3e16a0c78846195af1f588b77403fc": ("Raft PositionManager (inferred)", L_OTHER),
    "0x5934807cc0654d46755ebd2848840b616256c6ef": ("Opyn Gamma MarginPool", L_OTHER),
    # AMM liquidity
    "0xba12222222228d8ba445958a75a0704d566bf2c8": ("Balancer V2 Vault", DEX),
    "0x447ddd4960d9fdbf6af9a790560d0af76795cb08": ("Curve rETH/wstETH pool", DEX),
    "0xc5578194d457dcce3f272538d1ad52c68d1ce849": ("SushiSwap DAI-wstETH LP", DEX),
    # bridges
    "0x0f25c1dc2a9922304f2eac71dca9b07e310e8e5a": ("Arbitrum wstETH gateway", BRIDGE),
    "0x76943c0d61395d8f2edf9060e1533529cae05de6": ("Optimism wstETH bridge", BRIDGE),
    "0x9de443adc5a411e83f1878ef24c3f52c61571e72": ("Base wstETH bridge", BRIDGE),
    "0xa586a732394a1affcf15b972cd47c936033c9fa7": ("CCIP lock-release pool", BRIDGE),
    "0x3ee18b2214aff97000d974cf647e7c347e8fa585": ("Wormhole Token Bridge", BRIDGE),
    "0x88ad09518695c6c3712ac10a214be5109a655671": ("Gnosis Chain Omnibridge", BRIDGE),
    # restaking and yield vaults
    "0xc329400492c6ff2438472d4651ad17389fcb843a": ("Symbiotic DC_wstETH", VAULT),
    "0x7b276aad6d2ebfd7e270c5a2697ac79182d9550e": ("Symbiotic Vault 40", VAULT),
    "0x450a90fdea8b87a6448ca1c87c88ff65676ac45b": ("Symbiotic Vault 65", VAULT),
    "0x917cee801a67f933f2e6b33fc0cd1ed2d5909d88": ("Super Symbiotic LRT (weETHs)", VAULT),
    "0x7a4effd87c2f3c55ca251080b1343b605f327e3a": ("Mellow rstETH vault", VAULT),
    "0xf047ab4c75cebf0eb9ed34ae2c186f3611aeafa6": ("Zircuit restaking pool", VAULT),
    "0x60d2d94acb969ca54e781007ee89f04c1a2e5943": ("Treehouse tETH strategy", VAULT),
    "0x34dcd573c5de4672c8248cd12a99f875ca112ad8": ("Idle/Pareto stETH tranches", VAULT),
    "0xcbc72d92b2dc8187414f6734718563898740c0bc": ("Pendle SY-stETH", VAULT),
    "0x608e1e01ef072c15e5da7235ce793f4d24eca67b": ("Reserve ETH+ backing manager", VAULT),
    "0xacb7027f271b03b502d65feba617a0d817d62b8e": ("Resolv (inferred)", VAULT),
    # multisigs and custody wallets
    "0xf20b338752976878754518183873602902360704": ("F2Pool Safe", SAFE),
    "0x78605df79524164911c144801f41e9811b7db73d": ("Mantle Treasury L1 (Safe)", SAFE),
    "0x9496369847bcc958b02528450b02689d8245264a": ("WalletSimple multisig", SAFE),
    "0xbed8e6497f9c94acc41daeed22aa38c73ca8f4a9": ("Safe (no public tag)", SAFE),
    "0x2050cc4e48ec7cd8ad94561a3b2df1d187ab9e3d": ("Safe (no public tag)", SAFE),
    "0x4353e2df4e3444e97e20b2bda165bdd9a23913ab": ("Safe (no public tag)", SAFE),
    "0x7c697d6cff279f3f9c2401d0ea2ac7e7ede0e2c3": ("Safe (no public tag)", SAFE),
    "0x7ee29373f075ee1d83b1b93b4fe94ae242df5178": ("Safe (no public tag)", SAFE),
    # EOAs with a public tag
    "0x62e41b1185023bcc14a465d350e1dde341557925": ("stakefish Eth2 Depositor 8", EOA_T),
    "0x176f3dab24a159341c0509bb36b833e7fdd0a132": ("Poloniex 9", EOA_T),
    "0x629e7da20197a5429d30da36e77d06cdf796b71a": ("Wormhole exploiter", EOA_T),
    "0xb99a2c4c1c4f1fc27150681b740396f6ce1cbcf5": ("Abraxas Capital: Heka Funds", EOA_T),
    "0x3991adbdf461d6817734555efdc8ef056fefbf21": ("Beacon depositor", EOA_T),
    "0xe831c8903de820137c13681e78a5780afddf7697": ("Beacon depositor", EOA_T),
    "0x67c89126fb7e793a2fac54e0c4bd8baa53395767": ("Maker vault owner, beacon depositor", EOA_T),
    "0xe637b85b0649e2b4477663e1d219611d1aa3c64c": ("Maker vault owner", EOA_T),
}
for a in ["0x5fec2f34d80ed82370f733043b6a536d7e9d7f8d", "0xdaef20ea4708fcff06204a4fe9ddf41db056ba18", "0x6ce0f913f035ec6195bc3ce885aec4c66e485bc4",
          "0x648332cd9a1b33dd33ed5e79c6cacb86a794808d", "0xcaf180e663bb3a37014fc1b5ee03a117bbb81e58", "0x3c22ec75ea5d745c78fc84762f7f1e6d82a2c5bf",
          "0x5313b39bf226ced2332c81eb97bb28c6fd50d1a3", "0xb6777265a8c20c8185a88d0e3c689fdd624a35d3", "0x43fc188f003e444e9e538189fc675acdfb8f5d12",
          "0x9fcc67d7db763787bb1c7f3bc7f34d3c548c19fe", "0xbcb742aadb031de5de937108799e89a392f07df1", "0xed0c6079229e2d407672a117c22b62064f4a4312",
          "0x466a682931825f320f0327f65ed1607939f57501", "0x0e774bbed46b477538f5b34c8618858d3d86e530", "0xd85351181b3f264ee0fdfa94518464d7c3defada",
          "0x23237b849d0e6f392573ee6ae9e3b1256f058143", "0xa0456eaae985bdb6381bd7baac0796448933f04f", "0x48d62ed012e327faacb9c8d2a56330e215da0575",
          "0x154b54cdb205db5553aaa7c8302ef6fab7f6646b", "0x73d74af472d263af365588e5271036191a27883e", "0x70945a79343edb3a1113ad9fcbc7929ab0a7bbfb",
          "0x90b220a61186d9bad49fe63f76b8df666048f66d", "0x11dd5d87e5bce946b3bad36685901095e063f48e", "0xf6c9831c7841b31841e1ba7d7348aa09222f5424",
          "0x68963dc7c28a36fcacb0b39ac2d807b0329b9c69", "0xf3ae3bbdeb2fb7f9c32fbb1f4fbdaf1150a1c5ce"]:
    LABELS[a] = ("EOA (no public tag)", EOA_U)
