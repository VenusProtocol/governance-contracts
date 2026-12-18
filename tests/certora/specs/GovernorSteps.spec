import "../helpers/GovernorProposalSetup.spec";
import "../helpers/XvsVaultSummary.spec";

/*
 * GovernorBravoDelegate `execute`: what it sends to the Timelocks, and what that does to queued actions.
 *
 * `executeTransaction` runs as a model here, which does exactly what the specs on the real Timelock show. It goes
 * through for a hash that is queued, from `eta` to `eta` plus the grace period, when the outgoing call succeeds. It
 * makes one call, to the given target with the given value, and clears that one hash (TimelockExecute.spec,
 * `executeExactConditions`, `executeCallsGivenTarget`, `executeUnqueuesBeforeCall`, `executeChangesOnlyItsHash`).
 * The sender is the Governor, the admin of each Timelock (see `assumeDeployed` in GovernorTimelockSetup.spec).
 *
 * An outgoing call succeeds or fails, and does not come back in this model. What such a call could do here is one
 * function of the Governor or of a Timelock, and the rules on one step cover each of those. GovernorExecute.spec and
 * GovernorQueueEta.spec run the real Timelocks with calls that do come back.
 *
 * Limits: those of GovernorProposalSetup.spec, which make the encoded action at most 352 bytes, the hash length bound
 * in the confs.
 */

methods {
    function _.executeTransaction(address target, uint256 value, string signature, bytes data, uint256 eta) external
        with (env e) => timelockExecutes(calledContract, e.block.timestamp, target, value, signature, data, eta)
        expect bytes;
    // The constant of every Timelock (Timelock.sol:52, `boundsHaveRepositoryValues` in Timelock.spec)
    function _.GRACE_PERIOD() external => GRACE() expect uint256;

    function hashAction(address, uint256, string, bytes, uint256) external returns (bytes32) envfree;
}

/// 14 days
definition GRACE() returns uint256 = 1209600;

/// Per Timelock: the queued hashes
ghost mapping(address => mapping(bytes32 => bool)) queuedG;

/// The outgoing calls, in order: which Timelock, hash, target, value and whether the call succeeds.
/// Persistent: they are still there when `execute` reverts
persistent ghost mathint sentCountG;
persistent ghost mapping(mathint => address) sentFromG;
persistent ghost mapping(mathint => bytes32) sentHashG;
persistent ghost mapping(mathint => address) sentToG;
persistent ghost mapping(mathint => uint256) sentValueG;
/// Never written, so any answer for each call
persistent ghost mapping(mathint => bool) callSucceedsG;

function timelockExecutes(
    address timelock, uint256 time, address target, uint256 value, string signature, bytes data, uint256 eta
) returns bytes {
    bytes32 hash = hashAction(target, value, signature, data, eta);
    if (!queuedG[timelock][hash] || time < eta || to_mathint(time) > eta + GRACE()) {
        revert();
    }
    queuedG[timelock][hash] = false;
    sentFromG[sentCountG] = timelock;
    sentHashG[sentCountG] = hash;
    sentToG[sentCountG] = target;
    sentValueG[sentCountG] = value;
    sentCountG = sentCountG + 1;
    if (!callSucceedsG[sentCountG - 1]) {
        revert();
    }
    bytes answer;
    // The Governor ignores the answer (GovernorBravoDelegate.sol:358). A short one keeps the decoding small
    require answer.length <= 64;
    return answer;
}

function timelockOf(uint8 proposalType) returns address {
    return currentContract.proposalTimelocks[proposalType];
}

function isQueuedOn(uint8 proposalType, bytes32 hash) returns bool {
    return queuedG[timelockOf(proposalType)][hash];
}

function assumeTimelocks() {
    // As deployed: one Timelock per type. `initialize` sets them, and never again (GovernorBravoDelegate.sol:106, :130)
    require timelockOf(0) != timelockOf(1) && timelockOf(0) != timelockOf(2) && timelockOf(1) != timelockOf(2);
    // They are deployed contracts. Solidity checks for code before each call to them
    require nativeCodesize[timelockOf(0)] != 0 && nativeCodesize[timelockOf(1)] != 0
        && nativeCodesize[timelockOf(2)] != 0;
}

// ---------------------------------------------------------------- execute

/// Only a Queued proposal can be executed, from its `eta` on and before `eta` plus the grace period, and it is marked
/// executed (GovernorBravoDelegate.sol:352, :356; Timelock.sol:188)
rule executeNeedsQueuedInTime(env e, uint256 id) {
    assumeTimelocks();
    assumeSentProposal(id);
    uint256 eta = etaOf(id);
    uint8 state0 = stateNumber@withrevert(e, id);
    bool found = !lastReverted;
    execute@withrevert(e, id);
    bool ran = !lastReverted;
    assert ran => found && state0 == QUEUED() && eta != 0;
    assert ran => e.block.timestamp >= eta && to_mathint(e.block.timestamp) < eta + GRACE();
    assert ran => isExecuted(id) && !isCanceled(id);
}

/// Two actions, in the first possible second
rule executeNeedsQueuedInTimeSatisfy(env e, uint256 id) {
    assumeTimelocks();
    assumeSentProposal(id);
    uint8 state0 = stateNumber(e, id);
    execute(e, id);
    satisfy state0 == QUEUED() && e.block.timestamp == etaOf(id) && stateNumber(e, id) == EXECUTED()
        && actionCount(id) == 2;
}

/// The Timelock of the proposal's type gets one call per action, in order: the action's target, value, signature and
/// data at the stored `eta`. The other two Timelocks get none (GovernorBravoDelegate.sol:357 to :364)
rule executeSendsEveryAction(env e, uint256 id, uint256 i) {
    assumeTimelocks();
    assumeSentProposal(id);
    require i < actionCount(id); // Scope: an action of this proposal
    require sentCountG == 0; // Start of the count
    bytes32 hash = sentHash(id, i, etaOf(id));
    execute(e, id);
    assert sentCountG == to_mathint(actionCount(id));
    assert sentHashG[i] == hash;
    assert sentToG[i] == actionTarget(id, i) && sentValueG[i] == actionValue(id, i);
    assert sentFromG[i] == timelockOf(typeOf(id));
}

rule executeSendsEveryActionSatisfy(env e, uint256 id) {
    assumeTimelocks();
    assumeSentProposal(id);
    require sentCountG == 0; // Start of the count
    execute(e, id);
    satisfy sentCountG == 2 && sentFromG[1] == timelockOf(2) && sentToG[0] != sentToG[1] && sentValueG[1] != 0;
}

/// Every action was queued at the stored `eta`, with its own target, value, signature and data, and no longer is
/// (GovernorBravoDelegate.sol:358 to :363)
rule executeUnqueuesEveryAction(env e, uint256 id, uint256 i) {
    assumeTimelocks();
    assumeSentProposal(id);
    require i < actionCount(id); // Scope: an action of this proposal
    bytes32 hash = sentHash(id, i, etaOf(id));
    bool queued0 = isQueuedOn(typeOf(id), hash);
    execute(e, id);
    assert queued0 && !isQueuedOn(typeOf(id), hash);
}

/// The second of two actions
rule executeUnqueuesEveryActionSatisfy(env e, uint256 id) {
    assumeTimelocks();
    assumeSentProposal(id);
    bytes32 hash = sentHash(id, 1, etaOf(id));
    bool queued0 = isQueuedOn(1, hash);
    execute(e, id);
    satisfy queued0 && !isQueuedOn(1, hash) && actionCount(id) == 2;
}

/// Nothing but the proposal's own hashes and its `executed` flag changes: no other hash in any Timelock, no other
/// proposal, no `eta` (GovernorBravoDelegate.sol:356 to :364)
rule executeChangesNothingElse(env e, uint256 id, uint8 timelockType, bytes32 hash, uint256 other) {
    assumeTimelocks();
    assumeSentProposal(id);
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
    assumeTimelocks();
    assumeSentProposal(id);
    execute(e, id);
    satisfy typeOf(id) == 0 && actionCount(id) == 2 && isQueuedOn(0, hash)
        && other != id && isLive(other);
}

/// When one call fails, the whole execution reverts (Timelock.sol:203)
rule executeRevertsWhenCallFails(env e, uint256 id, uint256 i) {
    assumeTimelocks();
    assumeSentProposal(id);
    require sentCountG == 0; // Start of the count
    execute@withrevert(e, id);
    bool ran = !lastReverted;
    assert to_mathint(i) < sentCountG && !callSucceedsG[i] => !ran;
}

/// The first call went through, the second failed
rule executeRevertsWhenCallFailsSatisfy(env e, uint256 id) {
    assumeTimelocks();
    assumeSentProposal(id);
    require sentCountG == 0; // Start of the count
    execute@withrevert(e, id);
    satisfy lastReverted && sentCountG == 2 && callSucceedsG[0] && !callSucceedsG[1];
}

/// Anyone can execute a Queued proposal from its `eta` on, when its actions are still queued and their calls go through
rule executeSucceedsOtherwise(env e, uint256 id) {
    assumeTimelocks();
    assumeSentProposal(id);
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
    assert !ran => !callSucceedsG[sentCountG - 1];
}

rule executeSucceedsOtherwiseSatisfy(env e, uint256 id) {
    assumeTimelocks();
    assumeSentProposal(id);
    execute(e, id);
    satisfy actionCount(id) == 2 && e.msg.sender != currentContract.proposals[id].proposer
        && e.msg.sender != currentContract.admin && e.msg.sender != currentContract.guardian;
}
