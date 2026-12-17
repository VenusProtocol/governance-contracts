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

/// Each stored signature and calldata is the one given, in the same place (GovernorBravoDelegate.sol:274, :275, :286)
rule proposeStoresText(
    env e, address[] targets, uint256[] values, string[] signatures, bytes[] calldatas, string text,
    GovernorBravoDelegateStorageV2.ProposalType proposalType, uint256 i
) {
    uint256 id = propose(e, targets, values, signatures, calldatas, text, proposalType);
    // Scope: a position of the lists
    require i < targets.length;
    assert actionSignatureHash(id, i) == textStore.signatureHash(signatures[i]);
    assert actionCalldataHash(id, i) == textStore.calldataHash(calldatas[i]);
}

/// Reachable: the second action has a signature and 64 bytes of calldata
rule proposeStoresTextSatisfy(
    env e, address[] targets, uint256[] values, string[] signatures, bytes[] calldatas, string text,
    GovernorBravoDelegateStorageV2.ProposalType proposalType
) {
    uint256 id = propose(e, targets, values, signatures, calldatas, text, proposalType);
    satisfy targets.length == 2 && signatures[1].length == 20 && calldatas[1].length == 64
        && actionCalldataHash(id, 1) == textStore.calldataHash(calldatas[1]);
}
