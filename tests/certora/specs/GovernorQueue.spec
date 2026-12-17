import "../helpers/GovernorTimelockSetup.spec";

/*
 * GovernorBravoDelegate `queue`: which proposals it takes, the `eta` it sets, and what it puts in the Timelocks. The
 * model of the Timelocks and the limits are in GovernorTimelockSetup.spec.
 */

methods {
    // The real Timelock code
    function _.queueTransaction(address, uint256, string, bytes, uint256) external => DISPATCHER(true);
    function _.cancelTransaction(address, uint256, string, bytes, uint256) external => DISPATCHER(true);
    function _.queuedTransactions(bytes32) external => DISPATCHER(true);
}

/// The `eta` that `queue` would give this proposal now
definition nextEta(env e, uint256 id) returns mathint = e.block.timestamp + delayOf(typeOf(id));

/// Only an existing, Succeeded proposal can be queued, so never twice (GovernorBravoDelegate.sol:310)
rule queueNeedsSucceeded(env e, uint256 id) {
    assumeDeployed();
    assumeProposal(id);
    require e.msg.value == 0; // `queue` is not payable
    uint8 state0 = stateNumber@withrevert(e, id);
    bool found = !lastReverted;
    queue@withrevert(e, id);
    assert !lastReverted => found && state0 == SUCCEEDED();
}

rule queueNeedsSucceededSatisfy(env e, uint256 id) {
    assumeDeployed();
    assumeProposal(id);
    uint8 state0 = stateNumber(e, id);
    queue(e, id);
    satisfy state0 == SUCCEEDED() && stateNumber(e, id) == QUEUED() && typeOf(id) == 2;
}

/// `queue` sets `eta` to now plus the delay of the proposal's own Timelock. Its flags and every other proposal's `eta`
/// and flags stay (GovernorBravoDelegate.sol:314, :325)
rule queueSetsEta(env e, uint256 id, uint256 other) {
    assumeDeployed();
    assumeProposal(id);
    mathint eta = nextEta(e, id);
    uint256 otherEta0 = etaOf(other);
    bool canceled0 = isCanceled(other);
    bool executed0 = isExecuted(other);
    queue(e, id);
    assert to_mathint(etaOf(id)) == eta && etaOf(id) != 0;
    assert other != id => etaOf(other) == otherEta0;
    assert isCanceled(other) == canceled0 && isExecuted(other) == executed0;
}

/// The three delays differ, and the proposal gets that of its type
rule queueSetsEtaSatisfy(env e, uint256 id, uint256 other) {
    assumeDeployed();
    assumeProposal(id);
    queue(e, id);
    satisfy typeOf(id) == 1 && to_mathint(etaOf(id)) == e.block.timestamp + fastTrackTimelock.delay
        && fastTrackTimelock.delay != normalTimelock.delay && fastTrackTimelock.delay != criticalTimelock.delay
        && other != id && etaOf(other) != 0;
}

/// Afterwards every action, with its own target, value, signature and data, is queued in the Timelock of the proposal's
/// type at the stored `eta` (GovernorBravoDelegate.sol:316 to :322, :343)
rule queueQueuesEveryAction(env e, uint256 id) {
    assumeDeployed();
    assumeProposal(id);
    queue(e, id);
    bool first = isQueuedOn(typeOf(id), timelockHash(id, 0, etaOf(id)));
    bool second = true;
    if (actionCount(id) == 2) {
        second = isQueuedOn(typeOf(id), timelockHash(id, 1, etaOf(id)));
    }
    assert first;
    assert second;
}

/// The second of two actions
rule queueQueuesEveryActionSatisfy(env e, uint256 id) {
    assumeDeployed();
    assumeProposal(id);
    queue(e, id);
    bytes32 hash = timelockHash(id, 1, etaOf(id));
    satisfy actionCount(id) == 2 && typeOf(id) == 2 && criticalTimelock.queuedTransactions[hash]
        && !normalTimelock.queuedTransactions[hash];
}

/// Nothing else changes in any Timelock: only hashes of this proposal's actions enter, only in the Timelock of its
/// type, and nothing leaves (GovernorBravoDelegate.sol:322, :343)
rule queueAddsOnlyItsActions(env e, uint256 id, uint8 timelockType, bytes32 hash) {
    assumeDeployed();
    assumeProposal(id);
    require timelockType <= 2; // Scope: the three Timelocks
    bool queued0 = isQueuedOn(timelockType, hash);
    queue(e, id);
    bool queued1 = isQueuedOn(timelockType, hash);
    bool own = hasAction(id, etaOf(id), hash);
    assert queued0 => queued1;
    assert !queued0 && queued1 => timelockType == typeOf(id) && own;
}

rule queueAddsOnlyItsActionsSatisfy(env e, uint256 id, bytes32 hash) {
    assumeDeployed();
    assumeProposal(id);
    bool queued0 = isQueuedOn(0, hash);
    queue(e, id);
    satisfy !queued0 && isQueuedOn(0, hash) && typeOf(id) == 0 && actionCount(id) == 2;
}

/// `queue` reverts when one of the actions is already queued in that Timelock at the same `eta`, by this or any other
/// proposal (GovernorBravoDelegate.sol:338)
rule queueRejectsQueuedAction(env e, uint256 id, uint256 i, uint256 eta) {
    assumeDeployed();
    assumeProposal(id);
    require i < actionCount(id); // Scope: an action of this proposal
    require to_mathint(eta) == nextEta(e, id); // The `eta` it would get
    bool queued0 = isQueuedOn(typeOf(id), timelockHash(id, i, eta));
    queue@withrevert(e, id);
    assert queued0 => lastReverted;
}

/// The same action queued at another `eta` does not stop it
rule queueRejectsQueuedActionSatisfy(env e, uint256 id, uint256 eta) {
    assumeDeployed();
    assumeProposal(id);
    bool queued0 = isQueuedOn(typeOf(id), timelockHash(id, 0, eta));
    queue(e, id);
    satisfy queued0 && etaOf(id) != eta && eta != 0;
}

/// `queue` reverts for a proposal with the same action twice (GovernorBravoDelegate.sol:338)
rule queueRejectsRepeatedAction(env e, uint256 id) {
    assumeDeployed();
    assumeProposal(id);
    require actionCount(id) == 2; // Scenario under test: two actions
    bool same = timelockHash(id, 0, 1) == timelockHash(id, 1, 1);
    queue@withrevert(e, id);
    assert same => lastReverted;
}

/// Two actions with the same target, signature length and value, which differ in their calldata only
rule queueRejectsRepeatedActionSatisfy(env e, uint256 id) {
    assumeDeployed();
    assumeProposal(id);
    queue(e, id);
    satisfy actionCount(id) == 2 && actionTarget(id, 0) == actionTarget(id, 1)
        && actionValue(id, 0) == actionValue(id, 1) && signatureLength(id, 0) == signatureLength(id, 1);
}

/// Anyone can queue a Succeeded proposal whose actions are new to the Timelock
rule queueSucceedsOtherwise(env e, uint256 id, uint256 eta) {
    assumeDeployed();
    assumeProposal(id);
    require e.msg.value == 0; // `queue` is not payable
    require to_mathint(eta) == nextEta(e, id); // The `eta` it would get
    // Scenario under test: Succeeded, and no action is queued yet or given twice
    require stateNumber(e, id) == SUCCEEDED();
    bytes32 hash0 = timelockHash(id, 0, eta);
    // The first action is not queued yet
    require !isQueuedOn(typeOf(id), hash0);
    if (actionCount(id) == 2) {
        bytes32 hash1 = timelockHash(id, 1, eta);
        // The second action is another one, also not queued yet
        require hash1 != hash0 && !isQueuedOn(typeOf(id), hash1);
    }
    queue@withrevert(e, id);
    assert !lastReverted;
}

rule queueSucceedsOtherwiseSatisfy(env e, uint256 id) {
    assumeDeployed();
    assumeProposal(id);
    queue(e, id);
    satisfy actionCount(id) == 2 && e.msg.sender != currentContract.proposals[id].proposer
        && e.msg.sender != currentContract.admin && e.msg.sender != currentContract.guardian;
}
