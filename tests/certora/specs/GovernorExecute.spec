import "../helpers/GovernorTimelockSetup.spec";

/*
 * GovernorBravoDelegate `execute` with the real Timelocks: which proposals it takes, and that it runs once, also when an
 * action calls back. The model of those calls, and the limits, are in GovernorTimelockSetup.spec. What `execute` sends
 * to the Timelocks and what that changes is in GovernorSteps.spec.
 */

methods {
    // Only a call back into the Governor reaches these here. They answer anything and leave the Timelocks as they are:
    // - a call back that queues uses an `eta` of at least the minimum delay from now, and an action that executes has an
    //   `eta` of at most now, so it never queues an action of the proposal under execution;
    // - a call back that cancels can clear a shared action, after which the execution reverts. Without that the
    //   execution goes on, so the rules cover more runs than there are.
    function _.queueTransaction(address, uint256, string, bytes, uint256) external => NONDET;
    function _.cancelTransaction(address, uint256, string, bytes, uint256) external => NONDET;
    function _.queuedTransactions(bytes32) external => NONDET;
}

/// Never written, so any id: whether a Timelock made a call while this proposal was not marked executed
persistent ghost uint256 watchedIdG;
persistent ghost bool sentUnmarkedG;

hook CALL(
    uint g, address target, uint value, uint argsOffset, uint argsLength, uint retOffset, uint retLength
) uint rc {
    if (executingContract == normalTimelock || executingContract == fastTrackTimelock
        || executingContract == criticalTimelock) {
        sentUnmarkedG = sentUnmarkedG || !currentContract.proposals[watchedIdG].executed;
    }
}

/// Only a Queued proposal can be executed, from its `eta` on and before `eta` plus the grace period, and it is marked
/// executed (GovernorBravoDelegate.sol:352, :356; Timelock.sol:188). Also when the action calls back. The same for two
/// actions is in GovernorSteps.spec
rule executeNeedsQueuedInTimeOneAction(env e, uint256 id) {
    require actionCount(id) == 1; // Scope: one action
    assumeDeployed();
    assumeSentProposal(id);
    require e.msg.value == 0; // `execute` is not payable
    uint256 eta = etaOf(id);
    uint8 state0 = stateNumber@withrevert(e, id);
    bool found = !lastReverted;
    execute@withrevert(e, id);
    bool ran = !lastReverted;
    assert ran => found && state0 == QUEUED() && eta != 0;
    assert ran => e.block.timestamp >= eta
        && to_mathint(e.block.timestamp) < eta + normalTimelock.GRACE_PERIOD();
    assert ran => isExecuted(id) && !isCanceled(id);
}

/// In the first possible second
rule executeNeedsQueuedInTimeOneActionSatisfy(env e, uint256 id) {
    assumeDeployed();
    assumeSentProposal(id);
    uint8 state0 = stateNumber(e, id);
    execute(e, id);
    satisfy state0 == QUEUED() && e.block.timestamp == etaOf(id) && stateNumber(e, id) == EXECUTED()
        && actionCount(id) == 1;
}

/// In the last second the Timelocks still accept, `eta` plus the grace period, the Governor already calls the proposal
/// Expired and reverts (GovernorBravoDelegate.sol:449, Timelock.sol:189)
rule executeStopsOneSecondBeforeTimelock(env e, uint256 id) {
    assumeDeployed();
    assumeSentProposal(id);
    // Scenario under test: the last second of the Timelock
    require to_mathint(e.block.timestamp) == etaOf(id) + normalTimelock.GRACE_PERIOD();
    execute@withrevert(e, id);
    assert lastReverted;
}

/// One second earlier it executes
rule executeStopsOneSecondBeforeTimelockSatisfy(env e, uint256 id) {
    assumeDeployed();
    assumeSentProposal(id);
    execute(e, id);
    satisfy e.block.timestamp + 1 == etaOf(id) + normalTimelock.GRACE_PERIOD();
}

/// The proposal is marked executed before the first call, so no call back can execute or cancel it
/// (GovernorBravoDelegate.sol:356)
rule executeMarksBeforeCalls(env e, uint256 id) {
    assumeDeployed();
    assumeSentProposal(id);
    require watchedIdG == id && !sentUnmarkedG; // Watch this proposal from the start
    execute(e, id);
    assert !sentUnmarkedG;
}

/// The action calls the Governor back, which cancels another proposal
rule executeMarksBeforeCallsSatisfy(env e, uint256 id, uint256 other) {
    assumeDeployed();
    assumeSentProposal(id);
    assumeSentProposal(other);
    bool canceled0 = isCanceled(other);
    execute(e, id);
    satisfy isExecuted(id) && other != id && !canceled0 && isCanceled(other);
}

/// An executed proposal cannot be executed again, at any later time (GovernorBravoDelegate.sol:446, :352). An execution
/// sets the flag (`executeNeedsQueuedInTimeOneAction`) and nothing clears it (GovernorProposals.spec, `flagsOnlyTurnTrue`)
rule executeRunsOnce(env e, uint256 id) {
    // Scenario under test: executed before
    require isExecuted(id);
    execute@withrevert(e, id);
    assert lastReverted;
}

/// After one proposal is executed, another one still can be
rule executeRunsOnceSatisfy(env e, uint256 id, uint256 other) {
    assumeDeployed();
    assumeSentProposal(other);
    bool executed0 = isExecuted(id);
    execute(e, other);
    satisfy executed0 && id != other && isExecuted(id) && isExecuted(other);
}
