import "../helpers/AcmSummary.spec";

/*
 * AuxiliaryCommandsAggregator: a batch that calls `executeBatch` on the aggregator itself cannot run any batch twice.
 *
 * The aggregator may hold the permission for its own `executeBatch`. A batch entry that calls it runs the real code
 * here, one level deep. Deeper levels are left out of these rules; `flagIsSetBeforeAnyCall` in
 * AuxiliaryCommandsAggregatorExecute.spec gives the reason that holds at any depth. Every other call may do anything to
 * other contracts, or fail.
 *
 * Limits: batches of at most 2 calls, with signatures and data of at most 64 bytes each.
 */

methods {
    function batchExecuted(uint256) external returns (bool) envfree;
    function getBatchCount() external returns (uint256) envfree;
    function batchLength(uint256) external returns (uint256) envfree;
    function callTarget(uint256, uint256) external returns (address) envfree;
    function selectorOf(uint256, uint256) external returns (uint32) envfree;
    function firstArgumentOf(uint256, uint256) external returns (uint256) envfree;
    function hasSignature(uint256, uint256) external returns (bool) envfree;

    unresolved external in _._ => DISPATCH [
        AuxiliaryCommandsAggregatorHarness.executeBatch(uint256)
    ] default HAVOC_ECF;
}

/// How often each batch was marked as executed
persistent ghost mapping(uint256 => mathint) timesMarkedG;

hook Sstore batchExecuted[KEY uint256 index] bool value {
    if (value) {
        timesMarkedG[index] = timesMarkedG[index] + 1;
    }
}

/// Whether entry `i` of batch `index` calls `executeBatch` on the aggregator
function callsExecuteBatch(uint256 index, uint256 i) returns bool {
    return callTarget(index, i) == currentContract && selectorOf(index, i) == sig:executeBatch(uint256).selector;
}

/// A batch with an entry that runs the same batch again always reverts (AuxiliaryCommandsAggregator.sol:239, :253). For
/// an entry without a signature the Prover loses the index, which then starts 4 bytes into a stored word:
/// `noBatchRunsTwice` covers both kinds of entry
rule batchCannotRunItself(env e, uint256 index) {
    // Scenario under test: the first entry calls `executeBatch` on the aggregator with the index of its own batch
    require index < getBatchCount() && batchLength(index) != 0;
    require callsExecuteBatch(index, 0) && firstArgumentOf(index, 0) == index;
    // Scope: an entry with a signature
    require hasSignature(index, 0);
    executeBatch@withrevert(e, index);
    assert lastReverted;
}

/// The same entry with the index of another batch goes through and runs that batch
rule batchCannotRunItselfSatisfy(env e, uint256 index, uint256 other) {
    // Scenario under test: the first entry calls `executeBatch` on the aggregator with the index of another batch
    require index < getBatchCount() && batchLength(index) != 0 && other != index && !batchExecuted(other);
    require callsExecuteBatch(index, 0) && firstArgumentOf(index, 0) == other;
    // Scope: an entry with a signature
    require hasSignature(index, 0);
    executeBatch(e, index);
    satisfy batchExecuted(index) && batchExecuted(other);
}

/// In one `executeBatch`, with everything it calls, each batch is marked as executed at most once, and never when it
/// was executed before (AuxiliaryCommandsAggregator.sol:239, :240)
rule noBatchRunsTwice(env e, uint256 index, uint256 any) {
    // Start of the count
    require timesMarkedG[any] == 0;
    bool executed0 = batchExecuted(any);
    executeBatch(e, index);
    assert timesMarkedG[any] <= 1;
    assert executed0 => timesMarkedG[any] == 0;
}

rule noBatchRunsTwiceSatisfy(env e, uint256 index, uint256 other) {
    // Start of the count
    require timesMarkedG[index] == 0 && timesMarkedG[other] == 0;
    executeBatch(e, index);
    satisfy other != index && timesMarkedG[index] == 1 && timesMarkedG[other] == 1;
}
