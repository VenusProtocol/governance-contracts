/*
 * AuxiliaryCommandsAggregator: `addBatch` goes through for every valid list. What it rejects and what it stores is in
 * AuxiliaryCommandsAggregatorBatches.spec.
 *
 * Limits: batches of at most 2 calls, with signatures and data of at most 64 bytes each.
 */

methods {
    function authorizedBatchers(address) external returns (bool) envfree;
    function getBatchCount() external returns (uint256) envfree;
    function rawBatchLength(uint256) external returns (uint256) envfree;
    function clearNextBatch() external envfree;
}

/// Valid: a signature or at least 4 bytes of data, a target with code, and texts within the limits in the header
definition isValidCall(AuxiliaryCommandsAggregator.Call c) returns bool =
    (c.signature.length != 0 || c.data.length >= 4) && nativeCodesize[c.target] != 0
        && c.signature.length <= 64 && c.data.length <= 64;

/// An authorized batcher can add every list of valid calls, with the right expected index or without one
/// (AuxiliaryCommandsAggregator.sol:287 to :295)
rule addBatchGoesThroughOtherwise(
    env e, AuxiliaryCommandsAggregator.Call[] calls, bool checksIndex, uint256 expectedIndex,
    address target0, address target1
) {
    // Scenario under test: an authorized batcher. The function takes no ether
    require authorizedBatchers(e.msg.sender) && e.msg.value == 0;
    // Scenario under test: 1 or 2 valid calls
    require calls.length == 1 || calls.length == 2;
    require isValidCall(calls[0]) && (calls.length == 2 => isValidCall(calls[1]));
    // Each target is a well formed address. The ABI decoder rejects any other calldata
    require calls[0].target == target0 && (calls.length == 2 => calls[1].target == target1);
    uint256 count0 = getBatchCount();
    // Scope: room for one more batch. Solidity lists end at 2^64 entries
    require count0 < 2^63;
    // Shown in AuxiliaryCommandsAggregatorBatches.spec (`nothingStoredPastTheLastBatch`)
    require rawBatchLength(count0) == 0;
    clearNextBatch();
    if (checksIndex) {
        // Scenario under test: the index of the next batch
        require expectedIndex == count0;
        addBatch@withrevert(e, calls, expectedIndex);
    } else {
        addBatch@withrevert(e, calls);
    }
    assert !lastReverted;
}

rule addBatchGoesThroughOtherwiseSatisfy(
    env e, AuxiliaryCommandsAggregator.Call[] calls, uint256 expectedIndex
) {
    uint256 count0 = getBatchCount();
    clearNextBatch();
    addBatch(e, calls, expectedIndex);
    satisfy count0 != 0 && calls.length == 2 && calls[0].signature.length == 64 && calls[1].data.length == 64
        && to_mathint(getBatchCount()) == count0 + 1;
}
