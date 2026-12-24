pragma solidity ^0.5.16;
pragma experimental ABIEncoderV2;

import "../../../contracts/Governance/Timelock.sol";

/*
 * The Timelock code once per proposal type, for the specs that run the Governor with its Timelocks. The pragma makes
 * the compiler encode with ABIEncoderV2, as in the Governor. Both encoders give the same bytes, but the older one masks
 * the last word of a string, and the prover then takes the hash of the same action for another one.
 */
contract NormalTimelock is Timelock {
    constructor(address admin_, uint delay_) public Timelock(admin_, delay_) {}
}

contract FastTrackTimelock is Timelock {
    constructor(address admin_, uint delay_) public Timelock(admin_, delay_) {}
}

contract CriticalTimelock is Timelock {
    constructor(address admin_, uint delay_) public Timelock(admin_, delay_) {}
}
