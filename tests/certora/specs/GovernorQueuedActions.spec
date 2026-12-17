import "../helpers/GovernorTimelockSetup.spec";

/*
 * A queued proposal keeps its actions queued in its Timelock until it is executed or canceled, with one exception.
 *
 * A Timelock keys an action by the hash of target, value, signature, data and `eta`, not by proposal. And `cancel`
 * takes every proposal that is not Executed (GovernorBravoDelegate.sol:374), so also one that is already canceled. The
 * exception, as the code needs it: another proposal of the same type, with an identical action and the same `eta`, was
 * canceled. Canceling it AGAIN clears the hash that now belongs to the live proposal.
 *
 * The property: for every live proposal (`eta` set, not executed, not canceled) and each of its actions, the action is
 * queued, or the Timelock has had that very hash canceled (`canceledHashG`). It is shown step by step:
 * - `queue` puts every action in place (GovernorQueue.spec, `queueQueuesEveryAction`);
 * - no function except `queue`, `cancel` and `execute` touches a Timelock's queue (`otherFunctionsKeepQueues`), and no
 *   caller other than the Governor can (Timelock.spec, `queueChangesOnlyByAdmin`);
 * - `cancel` and `execute` of another proposal keep it (`cancelKeepsOtherQueuedActions`,
 *   `executeKeepsOtherQueuedActions`);
 * - the `execute` step needs one more fact: two live proposals share a hash only after that hash was canceled. Only
 *   `queue` makes a proposal live, and it keeps this (`sharedActionNeedsCancel`).
 * The actions and the type of a proposal never change and a cancel is final (GovernorProposals.spec), and `eta` is
 * set once (GovernorQueueEta.spec, `onlyQueueSetsEta`). The model and the limits are in GovernorTimelockSetup.spec.
 */

methods {
    // The real Timelock code
    function _.queueTransaction(address, uint256, string, bytes, uint256) external => DISPATCHER(true);
    function _.cancelTransaction(address, uint256, string, bytes, uint256) external => DISPATCHER(true);
    function _.queuedTransactions(bytes32) external => DISPATCHER(true);
}

/// Per Timelock and hash: whether `cancelTransaction` ever cleared it. Only the Governor's `cancel` calls that, with
/// the canceled proposal's own actions and `eta` (`cancelUnqueuesItsActions`, `cancelRemovesOnlyItsActions`).
/// Persistent: history is not undone by an unrelated call
persistent ghost mapping(address => mapping(bytes32 => bool)) canceledHashG;

/// The same, but only for the call under check: a rule that reads it starts from false
persistent ghost mapping(address => mapping(bytes32 => bool)) canceledNowG;

/// Event `CancelTransaction(bytes32,address,uint256,string,bytes,uint256)` (Timelock.sol:166)
definition CANCEL_EVENT() returns bytes32 =
    to_bytes32(0x2fffc091a501fd91bfbff27141450d3acb40fb8e6d8382b243ec7a812a3aaf87);

hook LOG3(uint offset, uint length, bytes32 topic, bytes32 hash, bytes32 target) {
    if (topic == CANCEL_EVENT()) {
        canceledHashG[executingContract][hash] = true;
        canceledNowG[executingContract][hash] = true;
    }
}

function wasCanceledOn(uint8 proposalType, bytes32 hash) returns bool {
    return canceledHashG[timelockOf(proposalType)][hash];
}

/// The property for one action hash of a live proposal of this type
function queuedOrCanceled(uint8 proposalType, bytes32 hash) returns bool {
    return isQueuedOn(proposalType, hash) || wasCanceledOn(proposalType, hash);
}

/// `other` has the action with this hash, at its own `eta`, on the same Timelock
function sharesAction(uint256 other, uint8 proposalType, bytes32 hash) returns bool {
    return hasAction(other, etaOf(other), hash) && typeOf(other) == proposalType;
}

/// The same for the rules on `cancel` and `execute`, see `sentHash` in GovernorTimelockHarness.sol
function sharesSentAction(uint256 other, uint8 proposalType, bytes32 hash) returns bool {
    return hasSentAction(other, etaOf(other), hash) && typeOf(other) == proposalType;
}

// ---------------------------------------------------------------- functions that keep every queue

/// Every function except `queue`, `cancel` and `execute` leaves the queue of every Timelock as it is. View functions
/// are filtered: they change nothing. `initialize` is filtered: it reverts once the Timelocks are set
/// (GovernorBravoDelegate.sol:106)
rule otherFunctionsKeepQueues(env e, method f, calldataarg args, uint8 timelockType, bytes32 hash) filtered {
    f -> !f.isView && f.selector != sig:queue(uint256).selector && f.selector != sig:cancel(uint256).selector
        && f.selector != sig:execute(uint256).selector
        && f.selector != sig:initialize(address, GovernorBravoDelegateStorageV3.ValidationParams,
            GovernorBravoDelegateStorageV2.ProposalConfig[], address[], address).selector
} {
    assumeDeployed();
    require timelockType <= 2; // Scope: the three Timelocks
    bool queued0 = isQueuedOn(timelockType, hash);
    f(e, args);
    assert isQueuedOn(timelockType, hash) == queued0;
}

/// A vote goes through while a transaction is queued
rule otherFunctionsKeepQueuesSatisfy(env e, uint256 id, bytes32 hash) {
    assumeDeployed();
    mathint votes0 = currentContract.proposals[id].forVotes;
    castVote(e, id, 1);
    satisfy normalTimelock.queuedTransactions[hash] && currentContract.proposals[id].forVotes > votes0;
}

// ---------------------------------------------------------------- cancel

/// `cancel` clears every action of the proposal, at its `eta`, in the Timelock of its type
/// (GovernorBravoDelegate.sol:386 to :393)
rule cancelUnqueuesItsActions(env e, uint256 id, uint256 i) {
    assumeDeployed();
    assumeSentProposal(id);
    require i < actionCount(id); // Scope: an action of this proposal
    bytes32 hash = sentHash(id, i, etaOf(id));
    cancel(e, id);
    assert isCanceled(id);
    assert !isQueuedOn(typeOf(id), hash);
    assert wasCanceledOn(typeOf(id), hash);
}

/// The second of two actions of a Queued proposal
rule cancelUnqueuesItsActionsSatisfy(env e, uint256 id) {
    assumeDeployed();
    assumeSentProposal(id);
    bytes32 hash = sentHash(id, 1, etaOf(id));
    bool ready = isLive(id) && fastTrackTimelock.queuedTransactions[hash];
    cancel(e, id);
    satisfy ready && !fastTrackTimelock.queuedTransactions[hash] && typeOf(id) == 1 && actionCount(id) == 2;
}

/// `cancel` changes nothing else in any Timelock: only hashes of this proposal's actions at its `eta` leave, only from
/// the Timelock of its type, and nothing enters
rule cancelRemovesOnlyItsActions(env e, uint256 id, uint8 timelockType, bytes32 hash) {
    assumeDeployed();
    assumeSentProposal(id);
    require timelockType <= 2; // Scope: the three Timelocks
    bool queued0 = isQueuedOn(timelockType, hash);
    bool canceled0 = wasCanceledOn(timelockType, hash);
    bool own = sharesSentAction(id, timelockType, hash);
    cancel(e, id);
    assert !own => isQueuedOn(timelockType, hash) == queued0;
    assert !own => wasCanceledOn(timelockType, hash) == canceled0;
    assert own => !isQueuedOn(timelockType, hash);
}

rule cancelRemovesOnlyItsActionsSatisfy(env e, uint256 id, bytes32 hash) {
    assumeDeployed();
    assumeSentProposal(id);
    cancel(e, id);
    satisfy normalTimelock.queuedTransactions[hash] && typeOf(id) == 0 && etaOf(id) != 0;
}

/// Canceling another proposal takes an action from a live one only when that other proposal has the identical action at
/// the same `eta` on the same Timelock, and that hash was canceled there before
rule cancelKeepsOtherQueuedActions(env e, uint256 live, uint256 i, uint256 other) {
    assumeDeployed();
    assumeSentProposal(live);
    assumeSentProposal(other);
    // Scenario under test: a live proposal, one of its actions, and the cancel of another proposal
    require isLive(live) && i < actionCount(live) && other != live;
    uint8 liveType = typeOf(live);
    bytes32 hash = sentHash(live, i, etaOf(live));
    bool queued0 = isQueuedOn(liveType, hash);
    bool canceled0 = wasCanceledOn(liveType, hash);
    bool shared = sharesSentAction(other, liveType, hash);
    // The step before: the property holds for the live proposal
    require queued0 || canceled0;
    // Two live proposals share a hash only after it was canceled (`sharedActionNeedsCancel`)
    require shared && isLive(other) => canceled0;
    // A canceled proposal's actions were canceled at its `eta` (`cancelUnqueuesItsActions`): an `eta` is set only while
    // the proposal is not canceled, so before the cancel
    require shared && isCanceled(other) => canceled0;
    // An executed proposal that is not canceled was Queued when executed. Votes are closed and blocks only grow, so it
    // reads as Executed (GovernorBravoDelegate.sol:446)
    require isExecuted(other) && !isCanceled(other) => stateNumber(e, other) == EXECUTED();
    cancel(e, other);
    bool queued1 = isQueuedOn(liveType, hash);
    assert isLive(live);
    assert queued1 || wasCanceledOn(liveType, hash);
    assert queued0 && !queued1 => shared && canceled0;
}

/// The exception: an already canceled proposal is canceled again and takes the action of a live one with it
rule cancelKeepsOtherQueuedActionsSatisfy(env e, uint256 live, uint256 other) {
    assumeDeployed();
    assumeSentProposal(live);
    assumeSentProposal(other);
    bytes32 hash = sentHash(live, 0, etaOf(live));
    bool before = isLive(live) && isCanceled(other) && normalTimelock.queuedTransactions[hash];
    cancel(e, other);
    satisfy before && typeOf(live) == 0 && other != live && isLive(live) && !normalTimelock.queuedTransactions[hash];
}

/// Without an identical action in the other proposal, its cancel never takes an action from a live one
rule cancelWithoutSharedActionKeepsQueue(env e, uint256 live, uint256 i, uint256 other) {
    assumeDeployed();
    assumeSentProposal(live);
    assumeSentProposal(other);
    require isLive(live) && i < actionCount(live) && other != live; // Scenario under test, as above
    uint8 liveType = typeOf(live);
    bytes32 hash = sentHash(live, i, etaOf(live));
    require isQueuedOn(liveType, hash); // Scenario under test: the action is queued
    // Scenario under test: no action of the other proposal has the same target, value, signature and data
    bytes32 plain = sentHash(live, i, 0);
    // Compared at one same `eta`, 0, so only the action itself counts
    require !hasSentAction(other, 0, plain);
    cancel(e, other);
    assert isQueuedOn(liveType, hash);
}

/// Even when both have the same `eta` and the same Timelock
rule cancelWithoutSharedActionKeepsQueueSatisfy(env e, uint256 live, uint256 other) {
    assumeDeployed();
    assumeSentProposal(live);
    assumeSentProposal(other);
    bytes32 hash = sentHash(live, 0, etaOf(live));
    cancel(e, other);
    satisfy isLive(live) && other != live && isQueuedOn(typeOf(live), hash) && etaOf(live) == etaOf(other)
        && typeOf(live) == typeOf(other);
}

// ---------------------------------------------------------------- execute

/// Executing another proposal takes an action from a live one only when that other proposal was live with the identical
/// action, which again needs a canceled one before, or when an executed action cancels such a proposal
rule executeKeepsOtherQueuedActions(env e, uint256 live, uint256 i, uint256 other) {
    assumeDeployed();
    assumeSentProposal(live);
    assumeSentProposal(other);
    // Scenario under test: a live proposal, one of its actions, and the execution of another proposal
    require isLive(live) && i < actionCount(live) && other != live;
    uint8 liveType = typeOf(live);
    bytes32 hash = sentHash(live, i, etaOf(live));
    bool queued0 = isQueuedOn(liveType, hash);
    bool canceled0 = wasCanceledOn(liveType, hash);
    bool shared = sharesSentAction(other, liveType, hash);
    // The step before: the property holds for the live proposal
    require queued0 || canceled0;
    // Two live proposals share a hash only after it was canceled (`sharedActionNeedsCancel`)
    require shared && isLive(other) => canceled0;
    address timelock = timelockOf(liveType);
    require !canceledNowG[timelock][hash]; // Start of the record
    execute(e, other);
    bool queued1 = isQueuedOn(liveType, hash);
    assert queued1 || wasCanceledOn(liveType, hash);
    assert queued0 && !queued1 => shared || canceledNowG[timelock][hash];
}

/// Two live proposals share an action (`sharedActionNeedsCancelSatisfy`): executing one takes it from the
/// other, which can then not be executed
rule executeKeepsOtherQueuedActionsSatisfy(env e, uint256 live, uint256 other) {
    assumeDeployed();
    assumeSentProposal(live);
    assumeSentProposal(other);
    bytes32 hash = sentHash(live, 0, etaOf(live));
    bool before = isLive(live) && normalTimelock.queuedTransactions[hash];
    execute(e, other);
    satisfy before && typeOf(live) == 0 && other != live && isLive(live) && !normalTimelock.queuedTransactions[hash];
}

// ---------------------------------------------------------------- queue

/// When `queue` makes a proposal live that shares an action hash with another live proposal, that hash was canceled
/// before: `queue` rejects a hash that is still queued (GovernorBravoDelegate.sol:338)
rule sharedActionNeedsCancel(env e, uint256 id, uint256 live, uint256 i) {
    assumeDeployed();
    assumeProposal(id);
    assumeProposal(live);
    require isLive(live) && i < actionCount(live) && id != live; // Scenario under test: another live proposal
    uint8 liveType = typeOf(live);
    bytes32 hash = timelockHash(live, i, etaOf(live));
    // The step before: the property holds for the live proposal
    require queuedOrCanceled(liveType, hash);
    queue(e, id);
    bool shared = sharesAction(id, liveType, hash);
    assert shared => wasCanceledOn(liveType, hash);
    assert queuedOrCanceled(liveType, hash);
}

/// Two live proposals with one hash can exist
rule sharedActionNeedsCancelSatisfy(env e, uint256 id, uint256 live) {
    assumeDeployed();
    assumeProposal(id);
    assumeProposal(live);
    bytes32 hash = timelockHash(live, 0, etaOf(live));
    // The action of the live proposal was lost to a cancel
    require wasCanceledOn(typeOf(live), hash);
    queue(e, id);
    satisfy id != live && isLive(id) && isLive(live) && typeOf(id) == typeOf(live)
        && timelockHash(id, 0, etaOf(id)) == hash;
}

// ---------------------------------------------------------------- the exception from the start

/// From two Succeeded proposals with one identical action each, in one block: queue the first, cancel it, queue the
/// second, cancel the first again. The second is still live and its action is gone
rule secondCancelTakesSharedActionSatisfy(env e, env eCancel, uint256 first, uint256 second) {
    assumeDeployed();
    assumeProposal(first);
    assumeProposal(second);
    require actionCount(first) == 1 && actionCount(second) == 1; // Scope: one action each, to keep the rule small
    // One block
    require eCancel.block.timestamp == e.block.timestamp && eCancel.block.number == e.block.number;
    queue(e, first);
    cancel(eCancel, first);
    queue(e, second);
    bytes32 hash = timelockHash(second, 0, etaOf(second));
    bool queued = normalTimelock.queuedTransactions[hash];
    cancel(eCancel, first);
    satisfy queued && typeOf(second) == 0 && isLive(second) && !normalTimelock.queuedTransactions[hash];
}
