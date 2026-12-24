// SPDX-License-Identifier: BSD-3-Clause
pragma solidity 0.8.25;

import { RiskParameterUpdate } from "../../../contracts/RiskSteward/Interfaces/IRiskOracle.sol";

/// @dev A risk steward as RiskStewardReceiver sees it: any answer or a revert from the safety check, and `applyUpdate`
/// reverts or records the call. `checkReverts`, `applyReverts` and `safe` are never written, so the prover picks them.
contract RiskStewardModel {
    bool public checkReverts;
    bool public applyReverts;
    mapping(uint256 => bool) public safe;

    uint256 public applyCount;
    uint256 public appliedId;
    address public appliedCaller;

    function isSafeForDirectExecution(RiskParameterUpdate calldata update) external view returns (bool) {
        require(!checkReverts);
        return safe[update.updateId];
    }

    function applyUpdate(RiskParameterUpdate calldata update) external {
        require(!applyReverts);
        unchecked {
            ++applyCount;
        }
        appliedId = update.updateId;
        appliedCaller = msg.sender;
        _record();
    }

    function _record() internal virtual {}
}

/// @dev Another steward, to show that the one in the config is called and not a different one.
contract RiskStewardSecondModel is RiskStewardModel {

}

/// @dev Also records the hash of the whole update it is given.
contract RiskStewardRecordingModel is RiskStewardModel {
    bytes32 public appliedHash;

    function _record() internal override {
        appliedHash = keccak256(msg.data[4:]);
    }
}
