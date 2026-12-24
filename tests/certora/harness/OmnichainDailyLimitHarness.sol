// SPDX-License-Identifier: BSD-3-Clause
pragma solidity 0.8.25;

import { BaseOmnichainControllerSrc } from "../../../contracts/Cross-chain/BaseOmnichainControllerSrc.sol";

/// @dev BaseOmnichainControllerSrc with its internal daily limit check callable.
contract OmnichainDailyLimitHarness is BaseOmnichainControllerSrc {
    constructor(address manager) BaseOmnichainControllerSrc(manager) {}

    function isEligibleToSend(uint16 chainId, uint256 count) external {
        _isEligibleToSend(chainId, count);
    }
}
