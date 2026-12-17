/*
 * Governor `_initiate` with the three real Timelocks: it takes them over, and cannot run a second time, also when the
 * old Governor's count is 0 and the Governor's own check lets it through (GovernorBravoDelegate.sol:546).
 *
 * The old Governor's count is any value. The three Timelocks are separate contracts, as deployed.
 */

using NormalTimelock as normalTimelock;
using FastTrackTimelock as fastTrackTimelock;
using CriticalTimelock as criticalTimelock;

methods {
    function _.acceptAdmin() external => DISPATCHER(true);
    function _.proposalCount() external => NONDET;
    function initialProposalId() external returns (uint256) envfree;
    function NormalTimelock.admin() external returns (address) envfree;
    function NormalTimelock.pendingAdmin() external returns (address) envfree;
    function FastTrackTimelock.admin() external returns (address) envfree;
    function FastTrackTimelock.pendingAdmin() external returns (address) envfree;
    function CriticalTimelock.admin() external returns (address) envfree;
    function CriticalTimelock.pendingAdmin() external returns (address) envfree;
}

function assumeDeployedTimelocks() {
    // `initialize` stores one Timelock per proposal type, in this order (GovernorBravoDelegate.sol:130)
    require currentContract.proposalTimelocks[0] == normalTimelock
        && currentContract.proposalTimelocks[1] == fastTrackTimelock
        && currentContract.proposalTimelocks[2] == criticalTimelock;
}

/// `_initiate` makes the Governor the admin of all three Timelocks, and goes through only if each one had the Governor
/// as its pending admin (GovernorBravoDelegate.sol:550, Timelock.sol:99)
rule initiateTakesOverTimelocks(env e, address oldGovernor) {
    assumeDeployedTimelocks();
    bool offered = normalTimelock.pendingAdmin() == currentContract
        && fastTrackTimelock.pendingAdmin() == currentContract && criticalTimelock.pendingAdmin() == currentContract;
    _initiate(e, oldGovernor);
    assert offered;
    assert normalTimelock.admin() == currentContract && normalTimelock.pendingAdmin() == 0;
    assert fastTrackTimelock.admin() == currentContract && fastTrackTimelock.pendingAdmin() == 0;
    assert criticalTimelock.admin() == currentContract && criticalTimelock.pendingAdmin() == 0;
}

rule initiateTakesOverTimelocksSatisfy(env e, address oldGovernor) {
    assumeDeployedTimelocks();
    address admin0 = criticalTimelock.admin();
    _initiate(e, oldGovernor);
    satisfy admin0 != currentContract && criticalTimelock.admin() == currentContract && initialProposalId() == 42;
}

/// A second `_initiate` reverts for everybody, whatever count the first one took over
rule initiateRunsOnce(env e1, env e2, address oldGovernor1, address oldGovernor2) {
    assumeDeployedTimelocks();
    _initiate(e1, oldGovernor1);
    _initiate@withrevert(e2, oldGovernor2);
    assert lastReverted;
}

/// Reachable: the first one takes over a count of 0, the case the Governor's own check does not stop
rule initiateRunsOnceSatisfy(env e, address oldGovernor) {
    assumeDeployedTimelocks();
    _initiate(e, oldGovernor);
    satisfy initialProposalId() == 0;
}
