import "GovernorBase.spec";

/*
 * Governor `cancel`: who can cancel which proposal, and what changes.
 *
 * Votes are the vault's answer for the block before (XvsVaultSummary.spec), and the threshold is the one in force now,
 * not the one at `propose`. The Timelocks are free answers (GovernorBase.spec). What `cancel` does to the queued
 * actions is checked with the real Timelocks in GovernorQueuedActions.spec.
 * `cancel` rejects only an executed proposal. A canceled, defeated or expired one can be canceled again.
 * Limits: proposals of at most 2 actions, with signatures and calldata of at most 64 bytes.
 */

methods {
    function stateNumber(uint256) external returns (uint8);
}

/// The proposer's votes at the block before are below the threshold now in force for the proposal's type
function proposerFellBelow(env e, uint256 id) returns bool {
    // No transaction runs in block 0
    require e.block.number > 0;
    address proposer = currentContract.proposals[id].proposer;
    uint8 route = currentContract.proposals[id].proposalType;
    mathint votes = priorVotesG[proposer][require_uint256(e.block.number - 1)];
    return votes < to_mathint(currentContract.proposalConfigs[route].proposalThreshold);
}

/// `cancel` goes through exactly when the proposal exists, is not executed, and the caller is the guardian or the
/// proposer, or anybody once the proposer's votes are below the threshold (GovernorBravoDelegate.sol:374 to :383)
rule cancelOnlyByAllowedCallers(env e, uint256 id) {
    requireInvariant proposalsAreWellFormed(id);
    // Holds after every call, see `executedIsNeverCanceled` in GovernorProposals.spec
    require executedIsConsistent(id, e.block.number);
    // Scenario under test: no BNB is sent, and the proposal's Timelock accepts the call. A refusal only adds reverts
    require e.msg.value == 0;
    address timelock = currentContract.proposalTimelocks[currentContract.proposals[id].proposalType];
    // The Timelock accepts the call
    require !timelockRejectsG[timelock];
    // The vault and the Timelock are deployed contracts
    require nativeCodesize[timelock] != 0 && nativeCodesize[currentContract.xvsVault] != 0;
    // An execution time is a block time plus a delay of at most 30 days (Timelock.sol:58), far below 2^64
    require currentContract.proposals[id].eta < 2^64;
    bool open = isProposal(id) && !currentContract.proposals[id].executed;
    bool allowed = e.msg.sender == guardian() || e.msg.sender == currentContract.proposals[id].proposer
        || proposerFellBelow(e, id);
    cancel@withrevert(e, id);
    bool ran = !lastReverted;
    assert ran <=> open && allowed;
}

/// Reachable: a stranger cancels a queued proposal because its proposer's votes fell
rule cancelOnlyByAllowedCallersSatisfy(env e, uint256 id) {
    bool below = proposerFellBelow(e, id);
    uint8 state0 = stateNumber(e, id);
    cancel(e, id);
    satisfy below && e.msg.sender != guardian() && e.msg.sender != currentContract.proposals[id].proposer
        && state0 == 5;
}

/// Reachable: the proposer cancels its own proposal while its votes are above the threshold
rule proposerCancelsOwnProposalSatisfy(env e, uint256 id) {
    bool below = proposerFellBelow(e, id);
    cancel(e, id);
    satisfy !below && e.msg.sender == currentContract.proposals[id].proposer && e.msg.sender != guardian();
}

/// Reachable: a proposal that is already canceled is canceled again
rule canceledCanBeCanceledAgainSatisfy(env e, uint256 id) {
    bool canceled0 = currentContract.proposals[id].canceled;
    cancel(e, id);
    satisfy canceled0 && isProposal(id);
}

/// After `cancel` the proposal is Canceled. Its execution time, executed flag and tallies stay, and so do the flags
/// and the execution time of every other proposal (GovernorBravoDelegate.sol:385, :436)
rule cancelMarksOneProposal(env e, uint256 id, uint256 other) {
    uint256 eta0 = currentContract.proposals[id].eta;
    bool executed0 = currentContract.proposals[id].executed;
    uint256 for0 = currentContract.proposals[id].forVotes;
    uint256 against0 = currentContract.proposals[id].againstVotes;
    uint256 abstain0 = currentContract.proposals[id].abstainVotes;
    bool otherCanceled0 = currentContract.proposals[other].canceled;
    bool otherExecuted0 = currentContract.proposals[other].executed;
    uint256 otherEta0 = currentContract.proposals[other].eta;
    cancel(e, id);
    assert currentContract.proposals[id].canceled;
    assert currentContract.proposals[id].eta == eta0 && currentContract.proposals[id].executed == executed0;
    assert currentContract.proposals[id].forVotes == for0 && currentContract.proposals[id].againstVotes == against0
        && currentContract.proposals[id].abstainVotes == abstain0;
    assert other != id => currentContract.proposals[other].canceled == otherCanceled0
        && currentContract.proposals[other].executed == otherExecuted0
        && currentContract.proposals[other].eta == otherEta0;
    uint8 state1 = stateNumber(e, id);
    assert state1 == 2;
}

/// Reachable: the guardian cancels a pending proposal of two actions
rule cancelMarksOneProposalSatisfy(env e, uint256 id) {
    uint8 state0 = stateNumber(e, id);
    cancel(e, id);
    satisfy state0 == 0 && e.msg.sender == guardian() && currentContract.proposals[id].targets.length == 2;
}
