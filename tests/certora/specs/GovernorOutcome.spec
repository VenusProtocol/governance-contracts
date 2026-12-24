import "../helpers/GovernorTimelockSetup.spec";

/*
 * GovernorBravoDelegate: the state of a proposal, so also what counts as succeeded. `stateNumber` returns the position
 * in the enum: Pending 0, Active 1, Canceled 2, Defeated 3, Succeeded 4, Queued 5, Expired 6, Executed 7.
 */

methods {
    // The real Timelock code
    function _.queueTransaction(address, uint256, string, bytes, uint256) external => DISPATCHER(true);
    function _.cancelTransaction(address, uint256, string, bytes, uint256) external => DISPATCHER(true);
    function _.queuedTransactions(bytes32) external => DISPATCHER(true);
}

definition forVotesOf(uint256 id) returns uint256 = currentContract.proposals[id].forVotes;
definition againstVotesOf(uint256 id) returns uint256 = currentContract.proposals[id].againstVotes;
definition QUORUM() returns mathint = 1500000 * 10^18;

/// The state written out again, with plain numbers, in the order the contract checks (GovernorBravoDelegate.sol:436
/// to :454)
function expectedState(env e, uint256 id) returns mathint {
    if (isCanceled(id)) {
        return 2;
    }
    if (e.block.number <= currentContract.proposals[id].startBlock) {
        return 0;
    }
    if (e.block.number <= currentContract.proposals[id].endBlock) {
        return 1;
    }
    if (forVotesOf(id) <= againstVotesOf(id) || to_mathint(forVotesOf(id)) < QUORUM()) {
        return 3;
    }
    if (etaOf(id) == 0) {
        return 4;
    }
    if (isExecuted(id)) {
        return 7;
    }
    if (to_mathint(e.block.timestamp) >= etaOf(id) + normalTimelock.GRACE_PERIOD()) {
        return 6;
    }
    return 5;
}

/// Every state, exactly (GovernorBravoDelegate.sol:430)
rule stateExact(env e, uint256 id) {
    assumeDeployed();
    require typeOf(id) <= 2; // `propose` takes the type as an enum of three values (GovernorBravoDelegate.sol:233)
    mathint expected = expectedState(e, id);
    uint8 result = stateNumber(e, id);
    assert to_mathint(result) == expected;
}

/// A queued proposal one second before it expires
rule stateExactSatisfy(env e, uint256 id) {
    assumeDeployed();
    uint8 result = stateNumber(e, id);
    satisfy result == QUEUED() && e.block.timestamp + 1 == etaOf(id) + normalTimelock.GRACE_PERIOD();
}

/// The state can be read exactly for the ids after the initial one, up to the count (GovernorBravoDelegate.sol:431)
rule stateNeedsExistingProposal(env e, uint256 id) {
    assumeDeployed();
    require typeOf(id) <= 2; // `propose` takes the type as an enum of three values (GovernorBravoDelegate.sol:233)
    require e.msg.value == 0; // Scope: a plain read
    // `queue` sets `eta` to the block time plus at most 30 days, far from overflow
    require etaOf(id) + normalTimelock.GRACE_PERIOD() <= max_uint256;
    stateNumber@withrevert(e, id);
    assert !lastReverted <=> id <= currentContract.proposalCount && id > currentContract.initialProposalId;
}

rule stateNeedsExistingProposalSatisfy(env e, uint256 id) {
    assumeDeployed();
    stateNumber@withrevert(e, id);
    satisfy !lastReverted && id == currentContract.proposalCount
        && to_mathint(id) == currentContract.initialProposalId + 1;
}

/// A proposal is Succeeded, Queued, Expired or Executed only after its end block, with more votes for than against and
/// at least 1,500,000 for (GovernorBravoDelegate.sol:440, :442)
rule successNeedsEndMajorityAndQuorum(env e, uint256 id) {
    assumeDeployed();
    uint8 result = stateNumber(e, id);
    assert result >= SUCCEEDED() => !isCanceled(id)
        && e.block.number > currentContract.proposals[id].endBlock
        && forVotesOf(id) > againstVotesOf(id) && to_mathint(forVotesOf(id)) >= QUORUM();
}

/// It succeeds with exactly the quorum, one vote ahead, in the first block after the end
rule successNeedsEndMajorityAndQuorumSatisfy(env e, uint256 id) {
    assumeDeployed();
    uint8 result = stateNumber(e, id);
    satisfy result == SUCCEEDED() && to_mathint(forVotesOf(id)) == QUORUM()
        && forVotesOf(id) == againstVotesOf(id) + 1
        && to_mathint(e.block.number) == currentContract.proposals[id].endBlock + 1;
}

/// A succeeded proposal has no deadline: while nobody acts on it, it stays Succeeded (GovernorBravoDelegate.sol:444)
rule succeededHasNoDeadline(env e1, env e2, uint256 id) {
    assumeDeployed();
    uint8 result1 = stateNumber(e1, id);
    // Scenario under test: later on the same chain
    require e2.block.number >= e1.block.number;
    uint8 result2 = stateNumber(e2, id);
    assert result1 == SUCCEEDED() => result2 == SUCCEEDED();
}

/// Still Succeeded a year later
rule succeededHasNoDeadlineSatisfy(env e1, env e2, uint256 id) {
    assumeDeployed();
    uint8 result1 = stateNumber(e1, id);
    uint8 result2 = stateNumber(e2, id);
    satisfy result1 == SUCCEEDED() && result2 == SUCCEEDED() && e2.block.number > e1.block.number
        && to_mathint(e2.block.timestamp) >= e1.block.timestamp + 365 * 24 * 60 * 60;
}
