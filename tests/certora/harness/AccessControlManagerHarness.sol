// SPDX-License-Identifier: BSD-3-Clause
pragma solidity 0.8.25;

import "../../../contracts/Governance/AccessControlManager.sol";

/// @dev AccessControlManager with the role id of a call permission made readable.
contract AccessControlManagerHarness is AccessControlManager {
    /// @dev The documented role id: hash of the contract address followed by the function signature
    function roleFor(address contractAddress, string calldata functionSig) external pure returns (bytes32) {
        return keccak256(abi.encodePacked(contractAddress, functionSig));
    }
}
