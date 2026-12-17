import "../helpers/GovernorTimelockSetup.spec";

/*
 * GovernorBravoDelegate `execute`: which proposals it takes, that it runs once, and the calls the Timelocks make for
 * it. The model of the Timelocks and of those calls, and the limits, are in GovernorTimelockSetup.spec. That a Timelock
 * sends the signature and data it is given is in TimelockExecute.spec.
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

/// The calls made by the three Timelocks, in order: which Timelock, target, value and result (0 is a failure).
/// Persistent: they are still there when `execute` reverts
persistent ghost mathint sentCountG;
persistent ghost mapping(mathint => address) sentFromG;
persistent ghost mapping(mathint => address) sentToG;
persistent ghost mapping(mathint => mathint) sentValueG;
persistent ghost mapping(mathint => mathint) sentResultG;
/// Never written, so any id: whether a call was made while this proposal was not marked executed
persistent ghost uint256 watchedIdG;
persistent ghost bool sentUnmarkedG;

hook CALL(
    uint g, address target, uint value, uint argsOffset, uint argsLength, uint retOffset, uint retLength
) uint rc {
    if (executingContract == normalTimelock || executingContract == fastTrackTimelock
        || executingContract == criticalTimelock) {
        sentFromG[sentCountG] = executingContract;
        sentToG[sentCountG] = target;
        sentValueG[sentCountG] = value;
        sentResultG[sentCountG] = rc;
        sentCountG = sentCountG + 1;
        sentUnmarkedG = sentUnmarkedG || !currentContract.proposals[watchedIdG].executed;
    }
}

/// Whether this address can come back to the Governor or change a Timelock in the model
definition comesBack(address target) returns bool = target == callBackTarget || target == normalTimelock
    || target == fastTrackTimelock || target == criticalTimelock || target == currentContract;

/// Scenario under test: no action comes back to the Governor or the Timelocks
function assumePlainTargets(uint256 id) {
    // First action
    require !comesBack(actionTarget(id, 0));
    if (actionCount(id) == 2) {
        // Second action
        require !comesBack(actionTarget(id, 1));
    }
}

/// Only a Queued proposal can be executed, from its `eta` on and before `eta` plus the grace period, and it is marked
/// executed (GovernorBravoDelegate.sol:352, :356; Timelock.sol:188)
rule executeNeedsQueuedInTime(env e, uint256 id) {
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
rule executeNeedsQueuedInTimeSatisfy(env e, uint256 id) {
    assumeDeployed();
    assumeSentProposal(id);
    uint8 state0 = stateNumber(e, id);
    execute(e, id);
    satisfy state0 == QUEUED() && e.block.timestamp == etaOf(id) && stateNumber(e, id) == EXECUTED();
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
/// sets the flag (`executeNeedsQueuedInTime`) and nothing clears it (GovernorProposals.spec, `flagsOnlyTurnTrue`)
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

/// The Timelock of the proposal's type makes one call per action, in order, to the action's target with its value. The
/// other two Timelocks call nothing (GovernorBravoDelegate.sol:357 to :364)
rule executeSendsEveryAction(env e, uint256 id, uint256 i) {
    assumeDeployed();
    assumeSentProposal(id);
    require i < actionCount(id); // Scope: an action of this proposal
    require sentCountG == 0; // Start of the count
    execute(e, id);
    assert sentCountG == to_mathint(actionCount(id));
    assert sentToG[i] == actionTarget(id, i) && sentValueG[i] == to_mathint(actionValue(id, i));
    assert sentFromG[i] == timelockOf(typeOf(id));
}

rule executeSendsEveryActionSatisfy(env e, uint256 id) {
    assumeDeployed();
    assumeSentProposal(id);
    require sentCountG == 0; // Start of the count
    execute(e, id);
    satisfy sentCountG == 2 && sentFromG[1] == criticalTimelock && sentToG[0] != sentToG[1] && sentValueG[1] != 0;
}

/// Every action was queued at the stored `eta`, with its own target, value, signature and data, and no longer is
/// (GovernorBravoDelegate.sol:358 to :363)
rule executeUnqueuesEveryAction(env e, uint256 id, uint256 i) {
    assumeDeployed();
    assumeSentProposal(id);
    require i < actionCount(id); // Scope: an action of this proposal
    bytes32 hash = sentHash(id, i, etaOf(id));
    bool queued0 = isQueuedOn(typeOf(id), hash);
    execute(e, id);
    assert queued0 && !isQueuedOn(typeOf(id), hash);
}

/// The second of two actions
rule executeUnqueuesEveryActionSatisfy(env e, uint256 id) {
    assumeDeployed();
    assumeSentProposal(id);
    bytes32 hash = sentHash(id, 1, etaOf(id));
    bool queued0 = fastTrackTimelock.queuedTransactions[hash];
    execute(e, id);
    satisfy queued0 && !fastTrackTimelock.queuedTransactions[hash] && actionCount(id) == 2;
}

/// When no action comes back to the Governor or a Timelock, nothing but the proposal's own hashes and its `executed`
/// flag changes: no other hash in any Timelock, no other proposal, no `eta`
rule executeChangesNothingElse(env e, uint256 id, uint8 timelockType, bytes32 hash, uint256 other) {
    assumeDeployed();
    assumeSentProposal(id);
    assumePlainTargets(id);
    require timelockType <= 2; // Scope: the three Timelocks
    bool own = hasSentAction(id, etaOf(id), hash);
    bool queued0 = isQueuedOn(timelockType, hash);
    uint256 eta0 = etaOf(other);
    bool canceled0 = isCanceled(other);
    bool executed0 = isExecuted(other);
    execute(e, id);
    assert !(own && timelockType == typeOf(id)) => isQueuedOn(timelockType, hash) == queued0;
    assert etaOf(other) == eta0 && isCanceled(other) == canceled0;
    assert other != id => isExecuted(other) == executed0;
}

rule executeChangesNothingElseSatisfy(env e, uint256 id, uint256 other, bytes32 hash) {
    assumeDeployed();
    assumeSentProposal(id);
    assumePlainTargets(id);
    execute(e, id);
    satisfy typeOf(id) == 0 && actionCount(id) == 2 && normalTimelock.queuedTransactions[hash]
        && other != id && isLive(other);
}

/// When one call fails, the whole execution reverts (Timelock.sol:203)
rule executeRevertsWhenCallFails(env e, uint256 id, uint256 i) {
    assumeDeployed();
    assumeSentProposal(id);
    require sentCountG == 0; // Start of the count
    execute@withrevert(e, id);
    bool ran = !lastReverted;
    assert to_mathint(i) < sentCountG && sentResultG[i] == 0 => !ran;
}

/// The first call went through, the second failed
rule executeRevertsWhenCallFailsSatisfy(env e, uint256 id) {
    assumeDeployed();
    assumeSentProposal(id);
    require sentCountG == 0; // Start of the count
    execute@withrevert(e, id);
    satisfy lastReverted && sentCountG == 2 && sentResultG[0] != 0 && sentResultG[1] == 0;
}

/// Anyone can execute a Queued proposal from its `eta` on, when its actions are still queued and their calls go through
rule executeSucceedsOtherwise(env e, uint256 id) {
    assumeDeployed();
    assumeSentProposal(id);
    assumePlainTargets(id);
    require e.msg.value == 0; // `execute` is not payable
    // Scenario under test: Queued, `eta` reached, and every action still queued, as `queue` left them
    uint256 eta = etaOf(id);
    require stateNumber(e, id) == QUEUED() && e.block.timestamp >= eta;
    bytes32 hash0 = sentHash(id, 0, eta);
    // The first action is still queued
    require isQueuedOn(typeOf(id), hash0);
    if (actionCount(id) == 2) {
        bytes32 hash1 = sentHash(id, 1, eta);
        // The second action is another one, also still queued
        require hash1 != hash0 && isQueuedOn(typeOf(id), hash1);
    }
    require sentCountG == 0; // Start of the count
    execute@withrevert(e, id);
    bool ran = !lastReverted;
    assert sentCountG >= 1;
    assert !ran => sentResultG[sentCountG - 1] == 0;
}

rule executeSucceedsOtherwiseSatisfy(env e, uint256 id) {
    assumeDeployed();
    assumeSentProposal(id);
    assumePlainTargets(id);
    execute(e, id);
    satisfy actionCount(id) == 2 && e.msg.sender != currentContract.proposals[id].proposer
        && e.msg.sender != currentContract.admin && e.msg.sender != currentContract.guardian;
}
