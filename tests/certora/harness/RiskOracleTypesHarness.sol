// SPDX-License-Identifier: MIT
pragma solidity 0.8.25;

import { RiskOracleHarness } from "./RiskOracleHarness.sol";

/// @dev Only for the rule on when `addUpdateType` succeeds.
contract RiskOracleTypesHarness is RiskOracleHarness {
    /// @dev Empties the unused storage slot right after the last listed type. On chain it is always empty, since
    /// the list only grows. The Prover starts from any storage, where that slot can hold a broken string
    function clearNextTypeSlot() external {
        allUpdateTypes.push();
        allUpdateTypes.pop();
    }
}
