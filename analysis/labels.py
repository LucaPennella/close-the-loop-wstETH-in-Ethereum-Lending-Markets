"""Address labels (verified via on-chain getters and Etherscan public name tags, Nov 2026)."""
LABELS = {
    "0x0b925ed163218f6662a35e0f0371ac234f9e9371": ("Aave V3 Core", "Lending (Aave/Spark)"),
    "0xc035a7cf15375ce2706766804551791ad035e0c2": ("Aave V3 Lido", "Lending (Aave/Spark)"),
    "0x12b54025c112aa61face2cdb7118740875a566e9": ("Spark", "Lending (Aave/Spark)"),
    "0x10cd5fbe1b404b7e19ef964b63939907bdaf42e2": ("Sky WSTETH-A", "Lending (other)"),
    "0x248ccbf4864221fc0e840f29bb042ad5bfc89b5c": ("Sky WSTETH-B", "Lending (other)"),
    "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb": ("Morpho Blue", "Lending (other)"),
    "0x471686c42792f93528b000bef54bc10e3aa2045f": ("Morpho Midnight", "Lending (other)"),
    "0x52aa899454998be5b000ad077a46bbe360f4e497": ("Fluid Liquidity", "Lending (other)"),
    "0xa17581a9e3356d9a858b789d68b4d866e593ae94": ("Compound III cWETHv3", "Lending (other)"),
    "0xc3d688b66703497daa19211eedff47f25384cdc3": ("Compound III cUSDCv3", "Lending (other)"),
    "0xcca852bc40e560adc3b1cc58ca5b55638ce826c9": ("Aave Core Hub (v4)", "Lending (other)"),
    "0xba12222222228d8ba445958a75a0704d566bf2c8": ("Balancer V2 Vault", "DEX liquidity"),
    "0x0f25c1dc2a9922304f2eac71dca9b07e310e8e5a": ("Arbitrum wstETH gateway", "L2 bridges"),
    "0x76943c0d61395d8f2edf9060e1533529cae05de6": ("Optimism wstETH bridge", "L2 bridges"),
    "0x9de443adc5a411e83f1878ef24c3f52c61571e72": ("Base wstETH bridge", "L2 bridges"),
    "0xa586a732394a1affcf15b972cd47c936033c9fa7": ("CCIP lock-release pool", "L2 bridges"),
    "0xc329400492c6ff2438472d4651ad17389fcb843a": ("Symbiotic DC_wstETH", "Restaking"),
    "0x60d2d94acb969ca54e781007ee89f04c1a2e5943": ("Treehouse tETH strategy", "Other"),
}
CATS = ["Lending (Aave/Spark)", "Lending (other)", "DEX liquidity", "L2 bridges", "Restaking", "Other"]
