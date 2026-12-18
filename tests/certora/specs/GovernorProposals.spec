import "GovernorBase.spec";

/*
 * Governor: what can happen to a stored proposal over its life. The count rises by one per proposal, what a proposal
 * says and when it is voted on never changes, and its flags only turn true.
 *
 * The Timelocks and calls back into the Governor are described in GovernorBase.spec, the vault in XvsVaultSummary.spec.
 * Limits: proposals of at most `loop_iter` actions, with signatures, calldata and descriptions of at most 64 bytes
 * (`loop_iter` and `hashing_length_bound` in the confs). View functions are filtered out of the rules over every
 * function: they change nothing.
 */

use invariant countStartsAtInitialId;
use invariant onlyProposalsHoldData;
use invariant proposalsAreWellFormed;
use invariant latestIdIsOwnProposal;

definition isPropose(method f) returns bool = f.selector
    == sig:propose(
        address[],uint256[],string[],bytes[],string,GovernorBravoDelegateStorageV2.ProposalType
    ).selector;

// ---------------------------------------------------------------- count

/// The count and the initial id move only so: `propose` adds one, and `_initiate` sets both to the old Governor's count
/// while the initial id is 0 (GovernorBravoDelegate.sol:267, :546 to :548)
rule countRisesByOnePerProposal(env e, method f, calldataarg args) filtered { f -> !f.isView } {
    requireInvariant countStartsAtInitialId();
    // The count rises by one per proposal, so it never gets near its limit
    require proposalCount() < max_uint256;
    uint256 count0 = proposalCount();
    uint256 initial0 = initialProposalId();
    f(e, args);
    uint256 count1 = proposalCount();
    uint256 initial1 = initialProposalId();
    bool initiates = f.selector == sig:_initiate(address).selector;
    assert isPropose(f) => count1 == count0 + 1 && initial1 == initial0;
    assert initiates => initial0 == 0 && count0 == 0 && initial1 == count1;
    assert !isPropose(f) && !initiates => count1 == count0 && initial1 == initial0;
}

/// Reachable: a second proposal after `_initiate` took over a count
rule countRisesByOnePerProposalSatisfy(env e, method f, calldataarg args) filtered { f -> isPropose(f) } {
    uint256 count0 = proposalCount();
    f(e, args);
    satisfy initialProposalId() == 5 && count0 == 6 && proposalCount() == 7;
}

/// Reachable: `_initiate` takes over a nonzero count
rule countStartsAtInitialIdSatisfy(env e, address oldGovernor) {
    requireInvariant countStartsAtInitialId();
    uint256 count0 = proposalCount();
    _initiate(e, oldGovernor);
    satisfy count0 == 0 && proposalCount() == 100 && initialProposalId() == 100;
}

/// Reachable: the first free id has no data, and holds a proposal after `propose`
rule onlyProposalsHoldDataSatisfy(env e, method f, calldataarg args, uint256 id) filtered { f -> isPropose(f) } {
    requireInvariant onlyProposalsHoldData(id);
    bool made0 = isProposal(id);
    address proposer0 = currentContract.proposals[id].proposer;
    f(e, args);
    satisfy !made0 && proposer0 == 0 && isProposal(id) && currentContract.proposals[id].proposer != 0;
}

/// Reachable: a proposal of two actions and the last type
rule proposalsAreWellFormedSatisfy(env e, method f, calldataarg args, uint256 id) filtered { f -> isPropose(f) } {
    bool made0 = isProposal(id);
    f(e, args);
    satisfy !made0 && isProposal(id) && currentContract.proposals[id].targets.length == 2
        && currentContract.proposals[id].proposalType == 2;
}

/// Reachable: an account's latest id moves from one proposal to its next
rule latestIdIsOwnProposalSatisfy(env e, method f, calldataarg args, address proposer) filtered { f -> isPropose(f) } {
    requireInvariant latestIdIsOwnProposal(proposer);
    uint256 latest0 = latestProposalIds(proposer);
    f(e, args);
    satisfy latest0 != 0 && latestProposalIds(proposer) > latest0;
}

/// An account's latest id changes only by its own `propose`, to the new id (GovernorBravoDelegate.sol:287)
rule latestIdChangesOnlyByPropose(env e, method f, calldataarg args, address proposer) filtered { f -> !f.isView } {
    uint256 latest0 = latestProposalIds(proposer);
    f(e, args);
    uint256 latest1 = latestProposalIds(proposer);
    assert latest1 != latest0 => isPropose(f) && proposer == e.msg.sender && latest1 == proposalCount();
    assert isPropose(f) && proposer == e.msg.sender => latest1 == proposalCount();
}

rule latestIdChangesOnlyByProposeSatisfy(env e, method f, calldataarg args, address proposer)
filtered { f -> isPropose(f) } {
    uint256 latest0 = latestProposalIds(proposer);
    f(e, args);
    satisfy proposer != e.msg.sender && latest0 != 0 && latestProposalIds(proposer) == latest0;
}

// ---------------------------------------------------------------- what a proposal says

/// Nothing changes a stored proposal's id, proposer, type, voting blocks, or the number, targets and values of its
/// actions (GovernorBravoDelegate.sol:286 is the only write, for a new id)
rule proposalNeverChanges(env e, method f, calldataarg args, uint256 id, uint256 i) filtered { f -> !f.isView } {
    // Scope: ids with a proposal. The others hold no data, see `onlyProposalsHoldData`
    require isProposal(id);
    // The count rises by one per proposal, so it never gets near its limit
    require proposalCount() < max_uint256;
    uint256 id0 = currentContract.proposals[id].id;
    address proposer0 = currentContract.proposals[id].proposer;
    uint8 type0 = currentContract.proposals[id].proposalType;
    uint256 start0 = currentContract.proposals[id].startBlock;
    uint256 end0 = currentContract.proposals[id].endBlock;
    uint256 targets0 = currentContract.proposals[id].targets.length;
    uint256 values0 = currentContract.proposals[id].values.length;
    uint256 signatures0 = currentContract.proposals[id].signatures.length;
    uint256 calldatas0 = currentContract.proposals[id].calldatas.length;
    // Scope: one position that both lists have
    require i < targets0 && i < values0;
    address target0 = currentContract.proposals[id].targets[i];
    uint256 value0 = currentContract.proposals[id].values[i];
    f(e, args);
    assert currentContract.proposals[id].id == id0;
    assert currentContract.proposals[id].proposer == proposer0;
    assert currentContract.proposals[id].proposalType == type0;
    assert currentContract.proposals[id].startBlock == start0 && currentContract.proposals[id].endBlock == end0;
    assert currentContract.proposals[id].targets.length == targets0;
    assert currentContract.proposals[id].values.length == values0;
    assert currentContract.proposals[id].signatures.length == signatures0;
    assert currentContract.proposals[id].calldatas.length == calldatas0;
    assert currentContract.proposals[id].targets[i] == target0 && currentContract.proposals[id].values[i] == value0;
}

/// Reachable: another proposal is made while this one, with two actions, is stored
rule proposalNeverChangesSatisfy(env e, method f, calldataarg args, uint256 id) filtered { f -> isPropose(f) } {
    requireInvariant proposalsAreWellFormed(id);
    bool made0 = isProposal(id);
    f(e, args);
    satisfy made0 && currentContract.proposals[id].targets.length == 2 && currentContract.proposals[id].targets[1] != 0;
}

/// Nothing changes the signature or the calldata of a stored action. `propose` has its own rule below
rule proposalTextNeverChanges(env e, method f, calldataarg args, uint256 id, uint256 i)
filtered { f -> !f.isView && !isPropose(f) } {
    // Scope: ids with a proposal. The others hold no data, see `onlyProposalsHoldData`
    require isProposal(id);
    // The count rises by one per proposal, so it never gets near its limit
    require proposalCount() < max_uint256;
    // Both reads revert for a position the lists do not have
    bytes32 signature0 = actionSignatureHash(id, i);
    bytes32 calldata0 = actionCalldataHash(id, i);
    f(e, args);
    assert actionSignatureHash(id, i) == signature0;
    assert actionCalldataHash(id, i) == calldata0;
}

/// Reachable: a stored proposal with two different signatures is executed
rule proposalTextNeverChangesSatisfy(env e, uint256 id) {
    bytes32 signature1 = actionSignatureHash(id, 1);
    bool executed0 = currentContract.proposals[id].executed;
    execute(e, id);
    satisfy !executed0 && currentContract.proposals[id].executed && actionSignatureHash(id, 1) == signature1
        && actionSignatureHash(id, 0) != signature1;
}

/// A new proposal leaves the signatures and the calldata of every stored one as they are. Here for a
/// new proposal of one action. `propose` rejects an empty list (GovernorBravoDelegate.sol:248)
function checkProposeKeepsStoredText(
    env e,
    address[] targets,
    uint256[] values,
    string[] signatures,
    bytes[] calldatas,
    string about,
    GovernorBravoDelegateStorageV2.ProposalType proposalType,
    uint256 id,
    uint256 i
) {
    // Scope: ids with a proposal. The others hold no data, see `onlyProposalsHoldData`
    require isProposal(id);
    // The count rises by one per proposal, so it never gets near its limit
    require proposalCount() < max_uint256;
    // Both reads revert for a position the lists do not have
    bytes32 signature0 = actionSignatureHash(id, i);
    bytes32 calldata0 = actionCalldataHash(id, i);
    propose(e, targets, values, signatures, calldatas, about, proposalType);
    assert actionSignatureHash(id, i) == signature0;
    assert actionCalldataHash(id, i) == calldata0;
}

rule proposeOneActionKeepsStoredText(
    env e,
    address[] targets,
    uint256[] values,
    string[] signatures,
    bytes[] calldatas,
    string about,
    GovernorBravoDelegateStorageV2.ProposalType proposalType,
    uint256 id,
    uint256 i
) {
    require targets.length == 1; // Scope: a new proposal of one action
    checkProposeKeepsStoredText(e, targets, values, signatures, calldatas, about, proposalType, id, i);
}

/// The same for a new proposal of two actions and the stored signature
rule proposeTwoActionsKeepsStoredSignature(
    env e,
    address[] targets,
    uint256[] values,
    string[] signatures,
    bytes[] calldatas,
    string about,
    GovernorBravoDelegateStorageV2.ProposalType proposalType,
    uint256 id,
    uint256 i
) {
    require targets.length == 2; // Scope: a new proposal of two actions
    // Scope: ids with a proposal. The others hold no data, see `onlyProposalsHoldData`
    require isProposal(id);
    // The count rises by one per proposal, so it never gets near its limit
    require proposalCount() < max_uint256;
    requireInvariant onlyProposalsHoldData(assert_uint256(proposalCount() + 1));
    // This read reverts for a position the list does not have
    bytes32 text0 = actionSignatureHash(id, i);
    propose(e, targets, values, signatures, calldatas, about, proposalType);
    assert actionSignatureHash(id, i) == text0;
}

/// The same for a new proposal of two actions and the stored calldata
rule proposeTwoActionsKeepsStoredCalldata(
    env e,
    address[] targets,
    uint256[] values,
    string[] signatures,
    bytes[] calldatas,
    string about,
    GovernorBravoDelegateStorageV2.ProposalType proposalType,
    uint256 id,
    uint256 i
) {
    require targets.length == 2; // Scope: a new proposal of two actions
    // Scope: ids with a proposal. The others hold no data, see `onlyProposalsHoldData`
    require isProposal(id);
    // The count rises by one per proposal, so it never gets near its limit
    require proposalCount() < max_uint256;
    requireInvariant onlyProposalsHoldData(assert_uint256(proposalCount() + 1));
    // This read reverts for a position the list does not have
    bytes32 text0 = actionCalldataHash(id, i);
    propose(e, targets, values, signatures, calldatas, about, proposalType);
    assert actionCalldataHash(id, i) == text0;
}

/// Reachable: another proposal is made while this one, with two different signatures, is stored
rule proposeOneActionKeepsStoredTextSatisfy(
    env e,
    address[] targets,
    uint256[] values,
    string[] signatures,
    bytes[] calldatas,
    string about,
    GovernorBravoDelegateStorageV2.ProposalType proposalType,
    uint256 id,
    uint256 i
) {
    bool made0 = isProposal(id);
    bytes32 signature0 = actionSignatureHash(id, i);
    propose(e, targets, values, signatures, calldatas, about, proposalType);
    satisfy made0 && i == 1 && actionSignatureHash(id, i) == signature0
        && actionSignatureHash(id, 0) != signature0 && targets.length == 1;
}

rule proposeTwoActionsKeepsStoredSignatureSatisfy(
    env e,
    address[] targets,
    uint256[] values,
    string[] signatures,
    bytes[] calldatas,
    string about,
    GovernorBravoDelegateStorageV2.ProposalType proposalType,
    uint256 id,
    uint256 i
) {
    bool made0 = isProposal(id);
    bytes32 signature0 = actionSignatureHash(id, i);
    propose(e, targets, values, signatures, calldatas, about, proposalType);
    satisfy made0 && i == 1 && actionSignatureHash(id, i) == signature0
        && actionSignatureHash(id, 0) != signature0 && targets.length == 2;
}

rule proposeTwoActionsKeepsStoredCalldataSatisfy(
    env e,
    address[] targets,
    uint256[] values,
    string[] signatures,
    bytes[] calldatas,
    string about,
    GovernorBravoDelegateStorageV2.ProposalType proposalType,
    uint256 id,
    uint256 i
) {
    bool made0 = isProposal(id);
    bytes32 calldata0 = actionCalldataHash(id, i);
    propose(e, targets, values, signatures, calldatas, about, proposalType);
    satisfy made0 && i == 1 && actionCalldataHash(id, i) == calldata0
        && actionCalldataHash(id, 0) != calldata0 && targets.length == 2;
}

// ---------------------------------------------------------------- flags and eta

/// `canceled` and `executed` only turn true, the first by `cancel` and the second by `execute`. The execution time is
/// set once, by `queue` (GovernorBravoDelegate.sol:325, :356, :385)
rule flagsOnlyTurnTrue(env e, method f, calldataarg args, uint256 id) filtered { f -> !f.isView } {
    // Scope: ids with a proposal. The others hold no data, see `onlyProposalsHoldData`
    require isProposal(id);
    // The count rises by one per proposal, so it never gets near its limit
    require proposalCount() < max_uint256;
    bool canceled0 = currentContract.proposals[id].canceled;
    bool executed0 = currentContract.proposals[id].executed;
    uint256 eta0 = currentContract.proposals[id].eta;
    f(e, args);
    assert currentContract.proposals[id].canceled != canceled0 =>
        !canceled0 && f.selector == sig:cancel(uint256).selector;
    assert currentContract.proposals[id].executed != executed0 =>
        !executed0 && f.selector == sig:execute(uint256).selector;
    assert currentContract.proposals[id].eta != eta0 => eta0 == 0 && f.selector == sig:queue(uint256).selector;
}

rule flagsOnlyTurnTrueSatisfy(env e, uint256 id) {
    bool executed0 = currentContract.proposals[id].executed;
    execute(e, id);
    satisfy !executed0 && currentContract.proposals[id].executed && currentContract.proposals[id].targets.length == 2;
}

/// `queue`, `execute` and `cancel` leave the flags and the execution time of every other proposal alone. Calls back in
/// are left out: an executed action can itself call `queue`, `execute` or `cancel` for another proposal
rule onlyTheNamedProposalMoves(env e, mathint which, uint256 id, uint256 other) {
    // Scenario under test: another proposal than the one named in the call
    require other != id;
    bool canceled0 = currentContract.proposals[other].canceled;
    bool executed0 = currentContract.proposals[other].executed;
    uint256 eta0 = currentContract.proposals[other].eta;
    if (which == 0) {
        queue(e, id);
    } else if (which == 1) {
        execute(e, id);
    } else {
        cancel(e, id);
    }
    assert currentContract.proposals[other].canceled == canceled0;
    assert currentContract.proposals[other].executed == executed0;
    assert currentContract.proposals[other].eta == eta0;
}

rule onlyTheNamedProposalMovesSatisfy(env e, uint256 id, uint256 other) {
    uint256 eta0 = currentContract.proposals[id].eta;
    queue(e, id);
    satisfy other != id && isProposal(other) && eta0 == 0 && currentContract.proposals[id].eta != 0
        && currentContract.proposals[other].eta == 0;
}

/// An executed proposal is never canceled, and never leaves the Executed state: it keeps its execution time and a won
/// vote, and its voting stays over. One call of any function keeps this. Later blocks keep it too, as block numbers
/// only rise (GovernorBravoDelegate.sol:352, :374, :504)
rule executedIsNeverCanceled(env e, method f, calldataarg args, uint256 id) filtered { f -> !f.isView } {
    // The state before the call: what this rule asserts after each earlier call. A new contract has nothing executed
    require executedIsConsistent(id, e.block.number);
    f(e, args);
    assert executedIsConsistent(id, e.block.number);
}

/// Reachable: a proposal gets executed
rule executedIsNeverCanceledSatisfy(env e, uint256 id) {
    bool executed0 = currentContract.proposals[id].executed;
    execute(e, id);
    satisfy !executed0 && currentContract.proposals[id].executed && executedIsConsistent(id, e.block.number);
}

/// `execute` marks the proposal before it asks a Timelock for anything, so a call back finds it executed
/// (GovernorBravoDelegate.sol:356 before :358)
rule executeMarksBeforeCalling(env e, uint256 id) {
    // The proposal the Timelock summary watches, and no call made yet
    require watchedProposalG == id && !calledBeforeMarkedG;
    execute(e, id);
    assert !calledBeforeMarkedG;
    assert currentContract.proposals[id].executed;
}

rule executeMarksBeforeCallingSatisfy(env e, uint256 id) {
    // Start of the recording, as above
    require watchedProposalG == id && !calledBeforeMarkedG && executeCallsG == 0;
    execute(e, id);
    satisfy executeCallsG == 2 && !calledBeforeMarkedG;
}
