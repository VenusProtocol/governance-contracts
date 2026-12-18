import "GovernorBase.spec";

/*
 * Governor `propose`: when it goes through, what it stores, and that an account has at most one proposal in Pending or
 * Active at a time.
 *
 * Votes are the vault's answer for the block before (XvsVaultSummary.spec). `propose` looks only at the caller's latest
 * proposal; `onlyLatestProposalCanBeLive` shows that this is enough.
 * Limits: proposals of at most `loop_iter` actions, with signatures, calldata and descriptions of at most 64 bytes
 * (`loop_iter` and `hashing_length_bound` in the confs). Longer input is not covered.
 */

/// The number under which the limits and the Timelock of a proposal type are kept
definition routeOf(GovernorBravoDelegateStorageV2.ProposalType proposalType) returns uint256 =
    proposalType == GovernorBravoDelegateStorageV2.ProposalType.NORMAL ? 0
        : (proposalType == GovernorBravoDelegateStorageV2.ProposalType.FASTTRACK ? 1 : 2);

/// The caller's votes at the block before reach the threshold of this type
function hasVotes(env e, uint256 route) returns bool {
    // No transaction runs in block 0
    require e.block.number > 0;
    mathint votes = priorVotesG[e.msg.sender][require_uint256(e.block.number - 1)];
    return votes >= to_mathint(currentContract.proposalConfigs[route].proposalThreshold);
}

/// The caller has no proposal, or its latest one is neither Pending nor Active
function latestIsFinished(env e) returns bool {
    uint256 latest = latestProposalIds(e.msg.sender);
    return latest == 0 || isFinished(latest, e.block.number);
}

/// `propose` reverts unless `_initiate` is done, the caller has the votes, the four lists have one length from 1 to
/// `proposalMaxOperations`, and the caller's latest proposal is finished (GovernorBravoDelegate.sol:236 to :262)
rule proposeNeedsAllConditions(
    env e, address[] targets, uint256[] values, string[] signatures, bytes[] calldatas, string text,
    GovernorBravoDelegateStorageV2.ProposalType proposalType
) {
    bool initiated = initialProposalId() != 0;
    bool votesReach = hasVotes(e, routeOf(proposalType));
    bool finished = latestIsFinished(e);
    uint256 maxActions = proposalMaxOperations();
    propose(e, targets, values, signatures, calldatas, text, proposalType);
    assert initiated;
    assert votesReach;
    assert finished;
    assert values.length == targets.length && signatures.length == targets.length && calldatas.length == targets.length;
    assert targets.length != 0 && targets.length <= maxActions;
}

/// Reachable: two actions, the exact threshold of the last type, and an older proposal that is finished
rule proposeNeedsAllConditionsSatisfy(
    env e, address[] targets, uint256[] values, string[] signatures, bytes[] calldatas, string text,
    GovernorBravoDelegateStorageV2.ProposalType proposalType
) {
    uint256 latest = latestProposalIds(e.msg.sender);
    propose(e, targets, values, signatures, calldatas, text, proposalType);
    satisfy targets.length == 2 && routeOf(proposalType) == 2 && latest != 0 && e.block.number > 0
        && to_mathint(priorVotesG[e.msg.sender][require_uint256(e.block.number - 1)])
            == to_mathint(currentContract.proposalConfigs[2].proposalThreshold);
}

/// With all of these in place `propose` goes through
rule proposeRunsWhenAllowed(
    env e, address[] targets, uint256[] values, string[] signatures, bytes[] calldatas, string text,
    GovernorBravoDelegateStorageV2.ProposalType proposalType, address target0, address target1
) {
    uint256 route = routeOf(proposalType);
    uint256 latest = latestProposalIds(e.msg.sender);
    requireInvariant latestIdIsOwnProposal(e.msg.sender);
    requireInvariant proposalsAreWellFormed(latest);
    // The vault and the Timelocks are deployed contracts
    require nativeCodesize[currentContract.xvsVault] != 0;
    require nativeCodesize[currentContract.proposalTimelocks[currentContract.proposals[latest].proposalType]] != 0;
    // Scenario under test: every condition of `propose` holds, and no BNB is sent
    require e.msg.value == 0 && initialProposalId() != 0 && hasVotes(e, route) && latestIsFinished(e);
    require targets.length != 0 && targets.length <= proposalMaxOperations();
    require values.length == targets.length && signatures.length == targets.length
        && calldatas.length == targets.length;
    // Every target is a valid address. Inside a list the Prover could also pick a longer value, which no caller can send
    require targets[0] == target0 && (targets.length == 2 => targets[1] == target1);
    // Scope: the sizes this spec covers
    require targets.length <= 2 && text.length <= 64;
    require signatures[0].length <= 64 && calldatas[0].length <= 64;
    require targets.length == 2 => signatures[1].length <= 64 && calldatas[1].length <= 64;
    // Scope: the voting blocks do not pass 2^256. The delay and the period lie within the admin's limits
    require e.block.number + currentContract.proposalConfigs[route].votingDelay
        + currentContract.proposalConfigs[route].votingPeriod <= max_uint256;
    // An execution time is a block time plus a delay of at most 30 days (Timelock.sol:58), far below 2^64
    require currentContract.proposals[latest].eta < 2^64;
    propose@withrevert(e, targets, values, signatures, calldatas, text, proposalType);
    assert !lastReverted;
}

/// Reachable: a first proposal with the highest number of actions allowed
rule proposeRunsWhenAllowedSatisfy(
    env e, address[] targets, uint256[] values, string[] signatures, bytes[] calldatas, string text,
    GovernorBravoDelegateStorageV2.ProposalType proposalType
) {
    uint256 latest = latestProposalIds(e.msg.sender);
    propose@withrevert(e, targets, values, signatures, calldatas, text, proposalType);
    satisfy !lastReverted && latest == 0 && targets.length == 2 && proposalMaxOperations() == 2;
}

/// The new proposal: next id, caller as proposer, no execution time, no votes, no flags, its type, and the voting
/// blocks from the limits of its type (GovernorBravoDelegate.sol:264 to :302)
rule proposeStoresProposal(
    env e, address[] targets, uint256[] values, string[] signatures, bytes[] calldatas, string text,
    GovernorBravoDelegateStorageV2.ProposalType proposalType
) {
    // The count rises by one per proposal, so it never gets near its limit
    require proposalCount() < max_uint256;
    uint256 route = routeOf(proposalType);
    mathint delay = currentContract.proposalConfigs[route].votingDelay;
    mathint period = currentContract.proposalConfigs[route].votingPeriod;
    mathint count0 = proposalCount();
    uint256 id = propose(e, targets, values, signatures, calldatas, text, proposalType);
    assert id == count0 + 1 && proposalCount() == id;
    assert latestProposalIds(e.msg.sender) == id;
    assert currentContract.proposals[id].id == id;
    assert currentContract.proposals[id].proposer == e.msg.sender;
    assert currentContract.proposals[id].proposalType == route;
    assert currentContract.proposals[id].startBlock == e.block.number + delay;
    assert currentContract.proposals[id].endBlock == e.block.number + delay + period;
    assert currentContract.proposals[id].eta == 0;
    assert currentContract.proposals[id].forVotes == 0 && currentContract.proposals[id].againstVotes == 0
        && currentContract.proposals[id].abstainVotes == 0;
    assert !currentContract.proposals[id].canceled && !currentContract.proposals[id].executed;
}

rule proposeStoresProposalSatisfy(
    env e, address[] targets, uint256[] values, string[] signatures, bytes[] calldatas, string text,
    GovernorBravoDelegateStorageV2.ProposalType proposalType
) {
    uint256 id = propose(e, targets, values, signatures, calldatas, text, proposalType);
    satisfy currentContract.proposals[id].proposalType == 1
        && currentContract.proposals[id].startBlock == e.block.number + 1
        && currentContract.proposals[id].endBlock == e.block.number + 11;
}

/// The stored lists have the given length, and each target and value is the one given, in the same place
/// (GovernorBravoDelegate.sol:272, :273, :286)
rule proposeStoresTargetsAndValues(
    env e, address[] targets, uint256[] values, string[] signatures, bytes[] calldatas, string text,
    GovernorBravoDelegateStorageV2.ProposalType proposalType, uint256 i
) {
    uint256 id = propose(e, targets, values, signatures, calldatas, text, proposalType);
    assert currentContract.proposals[id].targets.length == targets.length;
    assert currentContract.proposals[id].values.length == values.length;
    assert currentContract.proposals[id].signatures.length == signatures.length;
    assert currentContract.proposals[id].calldatas.length == calldatas.length;
    // Scope: a position of the lists
    require i < targets.length;
    assert currentContract.proposals[id].targets[i] == targets[i];
    assert currentContract.proposals[id].values[i] == values[i];
}

rule proposeStoresTargetsAndValuesSatisfy(
    env e, address[] targets, uint256[] values, string[] signatures, bytes[] calldatas, string text,
    GovernorBravoDelegateStorageV2.ProposalType proposalType
) {
    uint256 id = propose(e, targets, values, signatures, calldatas, text, proposalType);
    satisfy targets.length == 2 && currentContract.proposals[id].targets[1] != currentContract.proposals[id].targets[0]
        && currentContract.proposals[id].values[1] == 7;
}

/// A proposal that is not its proposer's latest one is canceled or past its end block, after a call of any function.
/// So an account never has two proposals in Pending or Active (GovernorBravoDelegate.sol:251 to :262)
rule onlyLatestProposalCanBeLive(env e, method f, calldataarg args, uint256 id) filtered { f -> !f.isView } {
    // The state before the call: what this rule asserts after each earlier call. It stays true in later blocks, as
    // block numbers only rise. A new contract has no proposal
    require isProposal(id) && latestProposalIds(currentContract.proposals[id].proposer) != id
        => isFinished(id, e.block.number);
    f(e, args);
    assert isProposal(id) && latestProposalIds(currentContract.proposals[id].proposer) != id
        => isFinished(id, e.block.number);
}

/// Reachable: the caller's finished proposal stops being its latest one
rule onlyLatestProposalCanBeLiveSatisfy(
    env e, address[] targets, uint256[] values, string[] signatures, bytes[] calldatas, string text,
    GovernorBravoDelegateStorageV2.ProposalType proposalType, uint256 id
) {
    bool wasLatest = isProposal(id) && currentContract.proposals[id].proposer == e.msg.sender
        && latestProposalIds(e.msg.sender) == id;
    propose(e, targets, values, signatures, calldatas, text, proposalType);
    satisfy wasLatest && latestProposalIds(e.msg.sender) != id && !currentContract.proposals[id].canceled;
}
