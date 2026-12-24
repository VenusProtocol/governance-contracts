// SPDX-License-Identifier: BSD-3-Clause
pragma solidity 0.8.25;

import { MarketCapsRiskSteward } from "../../../contracts/RiskSteward/MarketCapsRiskSteward.sol";

/// @dev Exposes the safe delta check of BaseRiskSteward.sol, which every steward inherits unchanged.
contract RiskStewardMathHarness is MarketCapsRiskSteward {
    constructor(address receiver) MarketCapsRiskSteward(receiver) {}

    function isWithinSafeDelta(uint256 newValue, uint256 currentValue) external view returns (bool) {
        return _isWithinSafeDelta(newValue, currentValue);
    }
}
