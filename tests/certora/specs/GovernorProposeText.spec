import "GovernorBase.spec";

using GovernorTextStore as textStore;

/*
 * Governor `propose`: the stored signatures and calldata are the given ones.
 *
 * Each given text is stored once more in GovernorTextStore.sol, and the hashes of the two stored texts are compared.
 * Both are written and read the same way, so the hashes are equal exactly when length and content are. The Prover does
 * not match the hash of a text in storage with the hash of the same text in the call data.
 * Limits: proposals of at most 2 actions, with signatures, calldata and descriptions of at most 64 bytes (`loop_iter`
 * and `hashing_length_bound` in the conf). Longer input is not covered.
 */

methods {
    function GovernorTextStore.signatureHash(string) external returns (bytes32) envfree;
    function GovernorTextStore.calldataHash(bytes) external returns (bytes32) envfree;
}

/// Each stored signature and calldata is the one given, in the same place (GovernorBravoDelegate.sol:274, :275, :286).
/// One action here. Two actions have a rule per kind of text below. `propose` rejects an empty list
/// (GovernorBravoDelegate.sol:248)
function checkProposeStoresText(
    env e, address[] targets, uint256[] values, string[] signatures, bytes[] calldatas, string text,
    GovernorBravoDelegateStorageV2.ProposalType proposalType, uint256 i
) {
    uint256 id = propose(e, targets, values, signatures, calldatas, text, proposalType);
    // Scope: a position of the lists
    require i < targets.length;
    assert actionSignatureHash(id, i) == textStore.signatureHash(signatures[i]);
    assert actionCalldataHash(id, i) == textStore.calldataHash(calldatas[i]);
}

rule proposeStoresTextOneAction(
    env e, address[] targets, uint256[] values, string[] signatures, bytes[] calldatas, string text,
    GovernorBravoDelegateStorageV2.ProposalType proposalType, uint256 i
) {
    require targets.length == 1; // Scope: one action
    checkProposeStoresText(e, targets, values, signatures, calldatas, text, proposalType, i);
}

/// Reachable: the action has a signature and 64 bytes of calldata
rule proposeStoresTextOneActionSatisfy(
    env e, address[] targets, uint256[] values, string[] signatures, bytes[] calldatas, string text,
    GovernorBravoDelegateStorageV2.ProposalType proposalType
) {
    uint256 id = propose(e, targets, values, signatures, calldatas, text, proposalType);
    satisfy targets.length == 1 && signatures[0].length == 20 && calldatas[0].length == 64
        && actionCalldataHash(id, 0) == textStore.calldataHash(calldatas[0]);
}

/// The next id holds no texts yet: no id above the count has data (`onlyProposalsHoldData`)
function assumeNextIdEmpty() {
    // The count rises by one per proposal, so it never gets near its limit
    require proposalCount() < max_uint256;
    uint256 next = assert_uint256(proposalCount() + 1);
    // See above
    require currentContract.proposals[next].signatures.length == 0
        && currentContract.proposals[next].calldatas.length == 0;
}

/// Two actions: each stored signature is the one given, in the same place (GovernorBravoDelegate.sol:274, :286)
rule proposeStoresTwoSignatures(
    env e, address[] targets, uint256[] values, string[] signatures, bytes[] calldatas, string text,
    GovernorBravoDelegateStorageV2.ProposalType proposalType, uint256 i
) {
    // Scope: two actions, and a position of the lists
    require targets.length == 2 && i < 2;
    assumeNextIdEmpty();
    uint256 id = propose(e, targets, values, signatures, calldatas, text, proposalType);
    assert actionSignatureHash(id, i) == textStore.signatureHash(signatures[i]);
}

/// Reachable: the two signatures differ
rule proposeStoresTwoSignaturesSatisfy(
    env e, address[] targets, uint256[] values, string[] signatures, bytes[] calldatas, string text,
    GovernorBravoDelegateStorageV2.ProposalType proposalType
) {
    uint256 id = propose(e, targets, values, signatures, calldatas, text, proposalType);
    satisfy targets.length == 2 && signatures[1].length == 20
        && actionSignatureHash(id, 0) != actionSignatureHash(id, 1);
}

/// Two actions: each stored calldata is the one given, in the same place (GovernorBravoDelegate.sol:275, :286)
rule proposeStoresTwoCalldatas(
    env e, address[] targets, uint256[] values, string[] signatures, bytes[] calldatas, string text,
    GovernorBravoDelegateStorageV2.ProposalType proposalType, uint256 i
) {
    // Scope: two actions, and a position of the lists
    require targets.length == 2 && i < 2;
    assumeNextIdEmpty();
    uint256 id = propose(e, targets, values, signatures, calldatas, text, proposalType);
    assert actionCalldataHash(id, i) == textStore.calldataHash(calldatas[i]);
}

/// Reachable: the two calldatas differ
rule proposeStoresTwoCalldatasSatisfy(
    env e, address[] targets, uint256[] values, string[] signatures, bytes[] calldatas, string text,
    GovernorBravoDelegateStorageV2.ProposalType proposalType
) {
    uint256 id = propose(e, targets, values, signatures, calldatas, text, proposalType);
    satisfy targets.length == 2 && calldatas[1].length == 64
        && actionCalldataHash(id, 0) != actionCalldataHash(id, 1);
}
