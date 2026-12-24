import "OmnichainProposalSenderSetup.spec";

using LzEndpointV1Model as endpoint;

/*
 * OmnichainProposalSender over time: the proposal count and the hashes of failed sends, for every function.
 *
 * LayerZero is the model in LzEndpointV1Model.sol. Its refund and the payment of `fallbackWithdraw` may call back in.
 * Each such call is itself one of the functions these rules cover, and nothing is written after it
 * (`stateIsFinalBeforeOutsideCall` in OmnichainProposalSenderExecute.spec), so one step at a time is enough.
 *
 * Limits: a stored remote path of at most 96 bytes (a real one has 40), and hashed data of at most 1024 bytes.
 * The payload check is replaced as described in OmnichainProposalSenderSetup.spec. View functions and the functions
 * only the harness has are filtered out of the rules: the first write nothing, the second are not in the contract.
 */

methods {
    function LzEndpointV1Model.sentCount() external returns (uint256) envfree;

    // The refund and the payment of `fallbackWithdraw`, which carry no data. A call back is covered above
    unresolved external in _._ => DISPATCH [] default NONDET;
}

definition NO_HASH() returns bytes32 = to_bytes32(0);

/// A stored hash belongs to a proposal that was counted: ids start at 1 and end at the count
/// (OmnichainProposalSender.sol:145, :160)
invariant hashesBelongToCountedProposals(uint256 id)
    storedExecutionHashes(id) != NO_HASH() => id != 0 && id <= proposalCount()
    filtered { f -> !f.isView && !isHarnessOnly(f) }

rule hashesBelongToCountedProposalsSatisfy(env e, uint16 chain, bytes payload, bytes params, address zroPayer) {
    uint256 count0 = proposalCount();
    execute(e, chain, payload, params, zroPayer);
    satisfy count0 == 0 && storedExecutionHashes(1) != NO_HASH();
}

/// Only `execute` changes the proposal count, and only by one (OmnichainProposalSender.sol:145)
rule countRisesOnlyByExecute(env e, method f, calldataarg args) filtered { f -> !f.isView && !isHarnessOnly(f) } {
    mathint count0 = proposalCount();
    f(e, args);
    assert to_mathint(proposalCount()) == (isExecute(f) ? count0 + 1 : count0);
}

rule countRisesOnlyByExecuteSatisfy(env e, uint16 chain, bytes payload, bytes params, address zroPayer) {
    uint256 count0 = proposalCount();
    execute(e, chain, payload, params, zroPayer);
    satisfy proposalCount() > count0;
}

/// A hash appears only when `execute` fails to send, for the new proposal. It never changes, and only a retry or a
/// withdrawal deletes it (OmnichainProposalSender.sol:160, :200, :245)
rule hashLivesFromFailedSendToSettlement(env e, method f, calldataarg args, uint256 id) filtered {
    f -> !f.isView && !isHarnessOnly(f)
} {
    requireInvariant hashesBelongToCountedProposals(id);
    bytes32 hash0 = storedExecutionHashes(id);
    mathint count0 = proposalCount();
    uint256 sends0 = endpoint.sentCount();
    f(e, args);
    bytes32 hash1 = storedExecutionHashes(id);
    assert hash0 == NO_HASH() && hash1 != NO_HASH()
        => isExecute(f) && to_mathint(id) == count0 + 1 && endpoint.sentCount() == sends0;
    assert hash0 != NO_HASH() && hash1 != hash0 => hash1 == NO_HASH() && (isRetry(f) || isWithdraw(f));
}

rule hashLivesFromFailedSendToSettlementSatisfy(env e, method f, calldataarg args, uint256 id) filtered {
    f -> isExecute(f) || isRetry(f) || isWithdraw(f)
} {
    bytes32 hash0 = storedExecutionHashes(id);
    f(e, args);
    satisfy storedExecutionHashes(id) != hash0;
}

/// A proposal that was sent, retried or refunded never gets a hash again, so it cannot be retried or refunded once more
/// (OmnichainProposalSender.sol:145, :190, :240)
rule settledProposalStaysSettled(env e, method f, calldataarg args, uint256 id) filtered {
    f -> !f.isView && !isHarnessOnly(f)
} {
    // Scenario under test: a counted proposal without a stored hash
    require id <= proposalCount() && storedExecutionHashes(id) == NO_HASH();
    f(e, args);
    assert id <= proposalCount() && storedExecutionHashes(id) == NO_HASH();
}

rule settledProposalStaysSettledSatisfy(env e, uint16 chain, bytes payload, bytes params, address zroPayer, uint256 id) {
    bool settled = id != 0 && id <= proposalCount() && storedExecutionHashes(id) == NO_HASH();
    execute(e, chain, payload, params, zroPayer);
    satisfy settled && storedExecutionHashes(proposalCount()) != NO_HASH();
}
