import "../helpers/AcmSummary.spec";

using AuxiliaryCommandsTextStore as textStore;

/*
 * AuxiliaryCommandsAggregator batches: how they are added, and that a stored batch stays as it is.
 *
 * `executeBatch` calls other contracts, which may call back in. Each such call is itself one of the functions the rules
 * over every function cover, so one step at a time is enough and the outside call leaves this contract's storage here.
 *
 * Limits: batches of at most 2 calls, with signatures and data of at most 64 bytes each. The rules that compare a
 * stored text with the given one are for batches of one call. View functions are filtered out of the rules over every
 * function: they write nothing.
 */

methods {
    function authorizedBatchers(address) external returns (bool) envfree;
    function batchExecuted(uint256) external returns (bool) envfree;
    function getBatchCount() external returns (uint256) envfree;
    function batchLength(uint256) external returns (uint256) envfree;
    function rawBatchLength(uint256) external returns (uint256) envfree;
    function callTarget(uint256, uint256) external returns (address) envfree;
    function callSignatureHash(uint256, uint256) external returns (bytes32) envfree;
    function callDataHash(uint256, uint256) external returns (bytes32) envfree;
    function AuxiliaryCommandsTextStore.signatureHash(string) external returns (bytes32) envfree;
    function AuxiliaryCommandsTextStore.dataHash(bytes) external returns (bytes32) envfree;

    unresolved external in _._ => DISPATCH [] default HAVOC_ECF;
}

definition isAddBatch(method f) returns bool =
    f.selector == sig:addBatch(AuxiliaryCommandsAggregator.Call[]).selector
    || f.selector == sig:addBatch(AuxiliaryCommandsAggregator.Call[],uint256).selector;

/// Adds a batch through one of the two functions. Returns whether it went through, and the index
function add(
    env e, AuxiliaryCommandsAggregator.Call[] calls, bool checksIndex, uint256 expectedIndex
) returns (bool, uint256) {
    uint256 index;
    if (checksIndex) {
        index = addBatch@withrevert(e, calls, expectedIndex);
    } else {
        index = addBatch@withrevert(e, calls);
    }
    bool ran = !lastReverted;
    return (ran, index);
}

/// Storage past the last batch is empty, so a new batch starts with no calls. No function removes a batch. Solidity
/// never lets a list grow past 2^64 entries, and a larger index could wrap around to the slot of another variable
/// (AuxiliaryCommandsAggregator.sol:289)
invariant nothingStoredPastTheLastBatch(uint256 index)
    index >= getBatchCount() && index < 2^64 => rawBatchLength(index) == 0
    filtered { f -> !f.isView }

rule nothingStoredPastTheLastBatchSatisfy(env e, AuxiliaryCommandsAggregator.Call[] calls) {
    uint256 index = addBatch(e, calls);
    satisfy index != 0 && rawBatchLength(index) == 2 && rawBatchLength(getBatchCount()) == 0;
}

// ---------------------------------------------------------------- adding

/// `addBatch` reverts for a caller that is not an authorized batcher, for an empty list, for a call without signature
/// and with less than 4 bytes of data, for a target without code, and for a wrong expected index. This holds at each
/// position of the list (AuxiliaryCommandsAggregator.sol:126, :220, :287, :292, :293)
rule addBatchRejectsBadInput(
    env e, AuxiliaryCommandsAggregator.Call[] calls, bool checksIndex, uint256 expectedIndex, uint256 i
) {
    bool authorized = authorizedBatchers(e.msg.sender);
    uint256 count0 = getBatchCount();
    bool inList = i < calls.length;
    bool noSelector = inList && calls[i].signature.length == 0 && calls[i].data.length < 4;
    bool noCode = inList && nativeCodesize[calls[i].target] == 0;
    bool ran;
    ran, _ = add(e, calls, checksIndex, expectedIndex);
    assert !authorized => !ran;
    assert calls.length == 0 => !ran;
    assert noSelector => !ran;
    assert noCode => !ran;
    assert checksIndex && expectedIndex != count0 => !ran;
}

/// A call without signature and with exactly 4 bytes of data is accepted, next to one with a signature and no data
rule addBatchRejectsBadInputSatisfy(
    env e, AuxiliaryCommandsAggregator.Call[] calls, bool checksIndex, uint256 expectedIndex
) {
    bool ran;
    ran, _ = add(e, calls, checksIndex, expectedIndex);
    satisfy ran && checksIndex && calls.length == 2
        && calls[0].signature.length == 0 && calls[0].data.length == 4
        && calls[1].signature.length != 0 && calls[1].data.length == 0;
}

/// A new batch takes the next index, which is returned, and holds as many calls as given, in order, each with the given
/// target. It starts as not executed (AuxiliaryCommandsAggregator.sol:288 to :295). Its texts are in the rules below
rule addBatchStoresCalls(
    env e, AuxiliaryCommandsAggregator.Call[] calls, bool checksIndex, uint256 expectedIndex, uint256 i
) {
    uint256 count0 = getBatchCount();
    // Scope: room for one more batch. Solidity lists end at 2^64 entries
    require count0 < 2^63;
    requireInvariant executedBatchesExist(count0);
    requireInvariant nothingStoredPastTheLastBatch(count0);
    bool ran;
    uint256 index;
    ran, index = add(e, calls, checksIndex, expectedIndex);
    // Scenario under test: the batch was added
    require ran;
    assert index == count0 && to_mathint(getBatchCount()) == count0 + 1;
    assert batchLength(index) == calls.length;
    assert !batchExecuted(index);
    // Scenario under test: one position of the list
    require i < calls.length;
    assert callTarget(index, i) == calls[i].target;
}

rule addBatchStoresCallsSatisfy(
    env e, AuxiliaryCommandsAggregator.Call[] calls, bool checksIndex, uint256 expectedIndex
) {
    uint256 count0 = getBatchCount();
    bool ran;
    uint256 index;
    ran, index = add(e, calls, checksIndex, expectedIndex);
    satisfy ran && count0 != 0 && calls.length == 2 && calls[0].target != calls[1].target
        && calls[1].signature.length > 31 && calls[1].data.length == 64
        && callTarget(index, 1) == calls[1].target;
}

/// The given texts are stored once more and the hashes of the two stored texts are compared. The Prover does not match
/// the hash of a text in storage with the hash of the same text in the call data. Both `addBatch` functions store
/// through the same code (AuxiliaryCommandsAggregator.sol:286), so these rules use the one without an index
function addForTexts(env e, AuxiliaryCommandsAggregator.Call[] calls) returns uint256 {
    uint256 count0 = getBatchCount();
    // Scope: room for one more batch. Solidity lists end at 2^64 entries
    require count0 < 2^63;
    requireInvariant nothingStoredPastTheLastBatch(count0);
    return addBatch(e, calls);
}

/// A batch of one call: each stored signature is the one given (AuxiliaryCommandsAggregator.sol:294)
rule addBatchStoresSignatureOfOne(env e, AuxiliaryCommandsAggregator.Call[] calls, uint256 i) {
    require calls.length == 1 && i < 1; // Scope: one call, and a position of the list
    uint256 index = addForTexts(e, calls);
    assert callSignatureHash(index, i) == textStore.signatureHash(calls[i].signature);
}

rule addBatchStoresSignatureOfOneSatisfy(env e, AuxiliaryCommandsAggregator.Call[] calls) {
    uint256 index = addForTexts(e, calls);
    satisfy index != 0 && calls.length == 1 && calls[0].signature.length == 64;
}

/// A batch of one call: each stored data is the one given (AuxiliaryCommandsAggregator.sol:294)
rule addBatchStoresDataOfOne(env e, AuxiliaryCommandsAggregator.Call[] calls, uint256 i) {
    require calls.length == 1 && i < 1; // Scope: one call, and a position of the list
    uint256 index = addForTexts(e, calls);
    assert callDataHash(index, i) == textStore.dataHash(calls[i].data);
}

rule addBatchStoresDataOfOneSatisfy(env e, AuxiliaryCommandsAggregator.Call[] calls) {
    uint256 index = addForTexts(e, calls);
    satisfy index != 0 && calls.length == 1 && calls[0].data.length == 64;
}

// ---------------------------------------------------------------- stored batches

/// The batch count never falls. It rises only through `addBatch` from an authorized batcher, by one
/// (AuxiliaryCommandsAggregator.sol:197, :216, :289)
rule batchesAreOnlyAppended(env e, method f, calldataarg args) filtered { f -> !f.isView } {
    mathint count0 = getBatchCount();
    bool authorized = authorizedBatchers(e.msg.sender);
    f(e, args);
    assert to_mathint(getBatchCount()) == (isAddBatch(f) ? count0 + 1 : count0);
    assert isAddBatch(f) => authorized;
}

rule batchesAreOnlyAppendedSatisfy(env e, method f, calldataarg args) filtered { f -> isAddBatch(f) } {
    uint256 count0 = getBatchCount();
    f(e, args);
    satisfy count0 != 0 && getBatchCount() > count0;
}

/// No function changes a stored batch: its length, and each call's target, signature and data, stay
/// (AuxiliaryCommandsAggregator.sol:289, :294)
rule storedBatchNeverChanges(env e, method f, calldataarg args, uint256 index, uint256 i) filtered { f -> !f.isView } {
    // Scenario under test: one stored call
    require index < getBatchCount() && i < batchLength(index);
    uint256 length0 = batchLength(index);
    address target0 = callTarget(index, i);
    bytes32 signature0 = callSignatureHash(index, i);
    bytes32 data0 = callDataHash(index, i);
    f(e, args);
    assert batchLength(index) == length0;
    assert callTarget(index, i) == target0;
    assert callSignatureHash(index, i) == signature0;
    assert callDataHash(index, i) == data0;
}

/// Another batch is added next to a stored one
rule storedBatchNeverChangesSatisfy(env e, AuxiliaryCommandsAggregator.Call[] calls, uint256 index) {
    // Scenario under test: a stored batch of 2 calls
    require index < getBatchCount() && batchLength(index) == 2;
    uint256 added = addBatch(e, calls);
    satisfy added > index && batchLength(added) == 1 && batchLength(index) == 2
        && callTarget(added, 0) != callTarget(index, 0);
}

// ---------------------------------------------------------------- executed flag

/// Only a stored batch can be marked as executed, so a new batch always starts unmarked
/// (AuxiliaryCommandsAggregator.sol:238, :240)
invariant executedBatchesExist(uint256 index)
    batchExecuted(index) => index < getBatchCount()
    filtered { f -> !f.isView }

rule executedBatchesExistSatisfy(env e, uint256 index) {
    executeBatch(e, index);
    satisfy batchExecuted(index) && to_mathint(index) == getBatchCount() - 1;
}

/// The executed flag only turns true, and only through `executeBatch` (AuxiliaryCommandsAggregator.sol:240)
rule executedFlagOnlyTurnsTrue(env e, method f, calldataarg args, uint256 index) filtered { f -> !f.isView } {
    bool executed0 = batchExecuted(index);
    f(e, args);
    assert executed0 => batchExecuted(index);
    assert !executed0 && batchExecuted(index) => f.selector == sig:executeBatch(uint256).selector;
}

rule executedFlagOnlyTurnsTrueSatisfy(env e, uint256 index, uint256 other) {
    bool executed0 = batchExecuted(index);
    executeBatch(e, index);
    satisfy !executed0 && batchExecuted(index) && other != index && batchExecuted(other);
}
