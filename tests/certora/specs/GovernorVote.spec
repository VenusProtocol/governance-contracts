import "GovernorBase.spec";

/*
 * Governor votes: when a vote counts, what it writes, and that nothing but a vote moves a tally or a receipt. The rules
 * run over the three ways to vote: `castVote`, `castVoteWithReason` and `castVoteBySig`.
 *
 * Votes are the vault's answer for the start block (XvsVaultSummary.spec). For a signed vote the voter is the signer of
 * this proposal id and support for this Governor and chain, read through GovernorVoteHarness.sol, which builds the
 * message on its own. The Prover takes signature recovery as a fixed unknown function, so the rules show who the vote
 * is counted for, not that a signature cannot be forged. A signed ballot has no deadline and no nonce: it can be
 * handed in by anybody while the vote is open, and counts once because an account votes once.
 * Limits: in the rules over every function, proposals of at most 3 actions, with texts of at most 64 bytes.
 */

methods {
    function ballotSigner(uint256, uint8, uint8, bytes32, bytes32) external returns (address);
}

/// A receipt without a vote is empty (GovernorBravoDelegate.sol:519 to :521)
invariant voterWithoutVoteHasEmptyReceipt(uint256 id, address voter)
    !currentContract.proposals[id].receipts[voter].hasVoted =>
        currentContract.proposals[id].receipts[voter].votes == 0
        && currentContract.proposals[id].receipts[voter].support == 0;

/// Nobody has voted on an id without a proposal, so a new proposal starts with no voter
/// (GovernorBravoDelegate.sol:431, :504)
invariant votesNeedProposal(uint256 id, address voter)
    !isProposal(id) => !currentContract.proposals[id].receipts[voter].hasVoted
    {
        preserved {
            requireInvariant countStartsAtInitialId();
            // The count rises by one per proposal, so it never gets near its limit
            require currentContract.proposalCount < max_uint256;
        }
    }

/// Votes in one of three ways: 0 plain, 1 with a reason, 2 by signature. Returns whether the vote went through
function votes(
    env e, mathint way, uint256 id, uint8 support, string reason, uint8 v, bytes32 r, bytes32 s
) returns bool {
    if (way == 0) {
        castVote@withrevert(e, id, support);
        return !lastReverted;
    }
    if (way == 1) {
        castVoteWithReason@withrevert(e, id, support, reason);
        return !lastReverted;
    }
    castVoteBySig@withrevert(e, id, support, v, r, s);
    return !lastReverted;
}

/// Whose vote it is: the signer of this ballot, or the caller
function voterOf(env e, mathint way, uint256 id, uint8 support, uint8 v, bytes32 r, bytes32 s) returns address {
    // Scope: the three ways above
    require way >= 0 && way <= 2;
    if (way == 2) {
        return ballotSigner(e, id, support, v, r, s);
    }
    return e.msg.sender;
}

/// A vote goes through exactly when the proposal exists, is not canceled, the block is after the start block and not
/// after the end block, the support is 0, 1 or 2, and the voter has not voted on it. A signed vote also needs a signer
/// that is not the zero address (GovernorBravoDelegate.sol:431 to :441, :492, :504, :505, :508)
rule voteCountsOnlyWhileActiveAndOnce(
    env e, mathint way, uint256 id, uint8 support, string reason, uint8 v, bytes32 r, bytes32 s
) {
    // Scenario under test: no BNB is sent, as no vote function takes any
    require e.msg.value == 0;
    // A tally adds up past votes of type uint96, all backed by one XVS supply, so it stays far below 2^128
    require currentContract.proposals[id].forVotes < 2^128 && currentContract.proposals[id].againstVotes < 2^128
        && currentContract.proposals[id].abstainVotes < 2^128;
    // The vault is a deployed contract
    require nativeCodesize[currentContract.xvsVault] != 0;
    // Scope: a reason of at most 64 bytes
    require reason.length <= 64;
    address voter = voterOf(e, way, id, support, v, r, s);
    bool active = isProposal(id) && !currentContract.proposals[id].canceled
        && e.block.number > currentContract.proposals[id].startBlock
        && e.block.number <= currentContract.proposals[id].endBlock;
    bool votedBefore = currentContract.proposals[id].receipts[voter].hasVoted;
    bool ran = votes(e, way, id, support, reason, v, r, s);
    assert ran <=> active && support <= 2 && !votedBefore && (way == 2 => voter != 0);
}

/// Reachable: a signed vote in the last voting block, handed in by somebody else
rule voteCountsOnlyWhileActiveAndOnceSatisfy(
    env e, mathint way, uint256 id, uint8 support, string reason, uint8 v, bytes32 r, bytes32 s
) {
    address voter = voterOf(e, way, id, support, v, r, s);
    bool ran = votes(e, way, id, support, reason, v, r, s);
    satisfy ran && way == 2 && voter != e.msg.sender && e.block.number == currentContract.proposals[id].endBlock;
}

/// A vote adds the voter's votes at the start block to the one tally it names (0 against, 1 for, 2 abstain), and
/// writes the voter's receipt with the same support and votes (GovernorBravoDelegate.sol:509 to :521)
rule voteAddsStartBlockVotes(
    env e, mathint way, uint256 id, uint8 support, string reason, uint8 v, bytes32 r, bytes32 s
) {
    address voter = voterOf(e, way, id, support, v, r, s);
    uint96 weight = priorVotesG[voter][currentContract.proposals[id].startBlock];
    mathint for0 = currentContract.proposals[id].forVotes;
    mathint against0 = currentContract.proposals[id].againstVotes;
    mathint abstain0 = currentContract.proposals[id].abstainVotes;
    bool ran = votes(e, way, id, support, reason, v, r, s);
    assert ran => currentContract.proposals[id].againstVotes == against0 + (support == 0 ? weight : 0);
    assert ran => currentContract.proposals[id].forVotes == for0 + (support == 1 ? weight : 0);
    assert ran => currentContract.proposals[id].abstainVotes == abstain0 + (support == 2 ? weight : 0);
    assert ran => currentContract.proposals[id].receipts[voter].hasVoted;
    assert ran => currentContract.proposals[id].receipts[voter].support == support;
    assert ran => currentContract.proposals[id].receipts[voter].votes == weight;
}

/// Reachable: an abstain vote with a reason and nonzero votes
rule voteAddsStartBlockVotesSatisfy(
    env e, mathint way, uint256 id, uint8 support, string reason, uint8 v, bytes32 r, bytes32 s
) {
    mathint abstain0 = currentContract.proposals[id].abstainVotes;
    bool ran = votes(e, way, id, support, reason, v, r, s);
    satisfy ran && way == 1 && support == 2 && abstain0 != 0
        && currentContract.proposals[id].abstainVotes > abstain0;
}

/// A vote leaves every other receipt alone, on this and on other proposals, and the tallies of other proposals
rule voteTouchesNothingElse(
    env e, mathint way, uint256 id, uint8 support, string reason, uint8 v, bytes32 r, bytes32 s,
    uint256 otherId, address otherVoter
) {
    address voter = voterOf(e, way, id, support, v, r, s);
    bool voted0 = currentContract.proposals[otherId].receipts[otherVoter].hasVoted;
    uint8 support0 = currentContract.proposals[otherId].receipts[otherVoter].support;
    uint96 votes0 = currentContract.proposals[otherId].receipts[otherVoter].votes;
    uint256 for0 = currentContract.proposals[otherId].forVotes;
    uint256 against0 = currentContract.proposals[otherId].againstVotes;
    uint256 abstain0 = currentContract.proposals[otherId].abstainVotes;
    votes(e, way, id, support, reason, v, r, s);
    bool sameReceipt = currentContract.proposals[otherId].receipts[otherVoter].hasVoted == voted0
        && currentContract.proposals[otherId].receipts[otherVoter].support == support0
        && currentContract.proposals[otherId].receipts[otherVoter].votes == votes0;
    assert otherId != id || otherVoter != voter => sameReceipt;
    assert otherId != id => currentContract.proposals[otherId].forVotes == for0
        && currentContract.proposals[otherId].againstVotes == against0
        && currentContract.proposals[otherId].abstainVotes == abstain0;
}

/// Reachable: a second voter on the same proposal keeps the receipt of the first
rule voteTouchesNothingElseSatisfy(
    env e, mathint way, uint256 id, uint8 support, string reason, uint8 v, bytes32 r, bytes32 s, address otherVoter
) {
    address voter = voterOf(e, way, id, support, v, r, s);
    bool voted0 = currentContract.proposals[id].receipts[otherVoter].hasVoted;
    bool ran = votes(e, way, id, support, reason, v, r, s);
    satisfy ran && way == 0 && voted0 && otherVoter != voter
        && currentContract.proposals[id].receipts[voter].hasVoted;
}

definition isVote(method f) returns bool =
    f.selector == sig:castVote(uint256,uint8).selector
    || f.selector == sig:castVoteWithReason(uint256,uint8,string).selector
    || f.selector == sig:castVoteBySig(uint256,uint8,uint8,bytes32,bytes32).selector;

/// The tallies of a proposal change only by a vote, and never go down. View functions are filtered: they change nothing
rule talliesChangeOnlyByVoting(env e, method f, calldataarg args, uint256 id) filtered { f -> !f.isView } {
    // Scope: ids with a proposal. A new proposal starts at 0, see `proposeStoresProposal` in GovernorPropose.spec
    require isProposal(id);
    // The count rises by one per proposal, so it never gets near its limit
    require proposalCount() < max_uint256;
    uint256 for0 = currentContract.proposals[id].forVotes;
    uint256 against0 = currentContract.proposals[id].againstVotes;
    uint256 abstain0 = currentContract.proposals[id].abstainVotes;
    f(e, args);
    uint256 for1 = currentContract.proposals[id].forVotes;
    uint256 against1 = currentContract.proposals[id].againstVotes;
    uint256 abstain1 = currentContract.proposals[id].abstainVotes;
    assert for1 != for0 || against1 != against0 || abstain1 != abstain0 => isVote(f);
    assert for1 >= for0 && against1 >= against0 && abstain1 >= abstain0;
}

rule talliesChangeOnlyByVotingSatisfy(env e, method f, calldataarg args, uint256 id) filtered { f -> isVote(f) } {
    uint256 against0 = currentContract.proposals[id].againstVotes;
    f(e, args);
    satisfy isProposal(id) && currentContract.proposals[id].againstVotes > against0;
}

/// A receipt is written only by a vote, and once written it never changes again, whatever function is called
rule receiptIsFinal(env e, method f, calldataarg args, uint256 id, address voter) filtered { f -> !f.isView } {
    bool voted0 = currentContract.proposals[id].receipts[voter].hasVoted;
    uint8 support0 = currentContract.proposals[id].receipts[voter].support;
    uint96 votes0 = currentContract.proposals[id].receipts[voter].votes;
    f(e, args);
    bool same = currentContract.proposals[id].receipts[voter].hasVoted == voted0
        && currentContract.proposals[id].receipts[voter].support == support0
        && currentContract.proposals[id].receipts[voter].votes == votes0;
    assert voted0 => same;
    assert !same => isVote(f);
}

rule receiptIsFinalSatisfy(env e, method f, calldataarg args, uint256 id, address voter) filtered { f -> isVote(f) } {
    bool voted0 = currentContract.proposals[id].receipts[voter].hasVoted;
    f(e, args);
    satisfy !voted0 && currentContract.proposals[id].receipts[voter].hasVoted;
}

/// Reachable: a first vote fills an empty receipt
rule voterWithoutVoteHasEmptyReceiptSatisfy(env e, uint256 id, uint8 support) {
    requireInvariant voterWithoutVoteHasEmptyReceipt(id, e.msg.sender);
    bool voted0 = currentContract.proposals[id].receipts[e.msg.sender].hasVoted;
    castVote(e, id, support);
    satisfy !voted0 && currentContract.proposals[id].receipts[e.msg.sender].votes != 0;
}

/// Reachable: an account votes on an existing proposal and has no vote on the next id
rule votesNeedProposalSatisfy(env e, uint256 id, uint256 nextId, uint8 support) {
    requireInvariant votesNeedProposal(nextId, e.msg.sender);
    castVote(e, id, support);
    satisfy id == proposalCount() && nextId == id + 1
        && !currentContract.proposals[nextId].receipts[e.msg.sender].hasVoted;
}
