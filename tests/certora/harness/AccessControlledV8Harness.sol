// SPDX-License-Identifier: BSD-3-Clause
pragma solidity 0.8.25;

import "../../../contracts/Governance/AccessControlledV8.sol";

/// @dev Smallest contract that uses AccessControlledV8: the usual `initialize` and one gated setter.
contract AccessControlledV8Harness is AccessControlledV8 {
    uint256 public value;

    function initialize(address accessControlManager_) external initializer {
        __AccessControlled_init(accessControlManager_);
    }

    function setValue(uint256 newValue) external {
        _checkAccessAllowed("setValue(uint256)");
        value = newValue;
    }

    /// @dev The same check with any permission string
    function checkAccess(string calldata functionSig) external view {
        _checkAccessAllowed(functionSig);
    }
}
