pragma solidity ^0.5.16;

import "../../../contracts/Governance/Timelock.sol";

/// @dev The Timelock on its own. The specs with the Governor use GovernorTimelocks.sol.
contract NormalTimelock is Timelock {
    /// @dev Whether the constructor stored what it was given. Written only here
    bool public builtAsGiven;

    constructor(address admin_, uint delay_) public Timelock(admin_, delay_) {
        builtAsGiven = admin == admin_ && delay == delay_ && pendingAdmin == address(0);
    }
}
