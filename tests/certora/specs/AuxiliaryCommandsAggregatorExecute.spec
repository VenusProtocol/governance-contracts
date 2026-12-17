import "../helpers/AcmSummary.spec";

using AuxiliaryRecorder as recorder;

/*
 * AuxiliaryCommandsAggregator `executeBatch`: what it needs, which calls it makes, and what a failing call does.
 *
 * Targets: the Prover's call hook gives each call's target, ether and data length, for any target. The data itself is
 * followed for calls to `AuxiliaryRecorder.record(uint256)`, a contract that writes down what it received. Any other
 * target may do anything to other contracts, or fail. Calls back into the aggregator are covered in
 * AuxiliaryCommandsAggregatorCallBack.spec; `flagIsSetBeforeAnyCall` here is the reason they cannot run a batch twice.
 *
 * Limits: batches of at most 2 calls, with signatures and data of at most 64 bytes each.
 */

methods {
    function batchExecuted(uint256) external returns (bool) envfree;
    function getBatchCount() external returns (uint256) envfree;
    function batchLength(uint256) external returns (uint256) envfree;
    function callTarget(uint256, uint256) external returns (address) envfree;
    function calldataLength(uint256, uint256) external returns (uint256) envfree;
    function hasSignature(uint256, uint256) external returns (bool) envfree;
    function selectorOf(uint256, uint256) external returns (uint32) envfree;
    function firstArgumentOf(uint256, uint256) external returns (uint256) envfree;

    function AuxiliaryRecorder.count() external returns (uint256) envfree;
    function AuxiliaryRecorder.argumentAt(uint256) external returns (uint256) envfree;
    function AuxiliaryRecorder.callerAt(uint256) external returns (address) envfree;
    function AuxiliaryRecorder.etherAt(uint256) external returns (uint256) envfree;

    unresolved external in _._ => DISPATCH [AuxiliaryRecorder.record(uint256)] default HAVOC_ECF;
}

/// Calls the aggregator made: how many, each one's target and data length, whether one carried ether or failed
persistent ghost mathint callsMadeG;
persistent ghost mapping(mathint => address) targetAtG;
persistent ghost mapping(mathint => uint256) lengthAtG;
persistent ghost bool sentEtherG;
persistent ghost bool callFailedG;
/// Whether a batch was marked as executed, and whether a call was made before that
persistent ghost bool flagSetG;
persistent ghost bool callBeforeFlagG;

hook CALL(uint g, address target, uint value, uint argsOffset, uint argsLength, uint retOffset, uint retLength) uint rc {
    if (executingContract == currentContract) {
        targetAtG[callsMadeG] = target;
        lengthAtG[callsMadeG] = argsLength;
        callsMadeG = callsMadeG + 1;
        sentEtherG = sentEtherG || value != 0;
        callFailedG = callFailedG || rc == 0;
        callBeforeFlagG = callBeforeFlagG || !flagSetG;
    }
}

hook Sstore batchExecuted[KEY uint256 index] bool value {
    flagSetG = flagSetG || value;
}

hook RETURNDATASIZE uint size {
    // Returned data is paid for with gas, so it is far shorter than 2^32 bytes
    require size < 2^32;
}

function startRecording() {
    // Start of the recording
    require callsMadeG == 0 && !sentEtherG && !callFailedG && !flagSetG && !callBeforeFlagG;
}

definition RECORD() returns uint32 = sig:AuxiliaryRecorder.record(uint256).selector;

// ---------------------------------------------------------------- when it goes through

/// `executeBatch` reverts for a caller the ACM denies, for an index without a batch, and for a batch that was executed
/// before (AuxiliaryCommandsAggregator.sol:237 to :239)
rule executeNeedsEveryCondition(env e, uint256 index) {
    bool allowed = aclAllows(e.msg.sender, "executeBatch(uint256)");
    uint256 count0 = getBatchCount();
    bool executed0 = batchExecuted(index);
    executeBatch@withrevert(e, index);
    bool reverted = lastReverted;
    assert !allowed => reverted;
    assert index >= count0 => reverted;
    assert executed0 => reverted;
}

/// The last batch runs while the one before it was never executed
rule executeNeedsEveryConditionSatisfy(env e, uint256 index, uint256 before) {
    executeBatch@withrevert(e, index);
    satisfy !lastReverted && to_mathint(index) == getBatchCount() - 1 && to_mathint(before) == index - 1
        && !batchExecuted(before);
}

/// With every condition met, `executeBatch` reverts exactly when one of its calls fails. The revert undoes
/// the whole batch, so it can be run again (AuxiliaryCommandsAggregator.sol:253)
rule anyFailedCallRevertsTheBatch(env e, uint256 index) {
    startRecording();
    // The function takes no ether
    require e.msg.value == 0;
    // Scenario under test: every condition `executeBatch` checks is met
    require aclAllows(e.msg.sender, "executeBatch(uint256)");
    require index < getBatchCount() && !batchExecuted(index);
    // Scope: at most 2 calls. Reading each one first leaves out storage that Solidity could not have written
    require batchLength(index) <= 2;
    if (batchLength(index) > 0) {
        uint256 length0 = calldataLength(index, 0);
    }
    if (batchLength(index) > 1) {
        uint256 length1 = calldataLength(index, 1);
    }
    executeBatch@withrevert(e, index);
    bool reverted = lastReverted;
    assert reverted <=> callFailedG;
}

/// The second call fails after the first went through
rule anyFailedCallRevertsTheBatchSatisfy(env e, uint256 index) {
    startRecording();
    // Scenario under test: an allowed caller runs a stored batch of 2 calls for the first time
    require aclAllows(e.msg.sender, "executeBatch(uint256)") && e.msg.value == 0;
    require index < getBatchCount() && !batchExecuted(index) && batchLength(index) == 2;
    executeBatch@withrevert(e, index);
    satisfy lastReverted && callsMadeG == 2 && callFailedG;
}

/// A batch that ran is marked as executed, and no other batch is (AuxiliaryCommandsAggregator.sol:240)
rule executeMarksOnlyItsBatch(env e, uint256 index, uint256 other) {
    bool other0 = batchExecuted(other);
    executeBatch(e, index);
    assert batchExecuted(index);
    assert other != index => batchExecuted(other) == other0;
}

rule executeMarksOnlyItsBatchSatisfy(env e, uint256 index, uint256 other) {
    bool executed0 = batchExecuted(index);
    executeBatch(e, index);
    satisfy !executed0 && batchExecuted(index) && other < getBatchCount() && !batchExecuted(other);
}

/// The batch is marked as executed before its first call, so during any call, however deep, `executeBatch` for the same
/// index reverts (AuxiliaryCommandsAggregator.sol:239, :240)
rule flagIsSetBeforeAnyCall(env e, uint256 index) {
    startRecording();
    executeBatch(e, index);
    assert !callBeforeFlagG;
}

rule flagIsSetBeforeAnyCallSatisfy(env e, uint256 index) {
    startRecording();
    executeBatch(e, index);
    satisfy callsMadeG == 2 && flagSetG;
}

// ---------------------------------------------------------------- what it calls

/// A batch that ran made one call per entry, in order: each to its stored target, with data of the stored length (4
/// bytes more when the selector comes from a signature) and without ether
/// (AuxiliaryCommandsAggregator.sol:244 to :252)
rule everyCallIsMadeInOrder(env e, uint256 index, uint256 i) {
    startRecording();
    // Scenario under test: one position of the batch
    require i < batchLength(index);
    address target = callTarget(index, i);
    uint256 length = calldataLength(index, i);
    executeBatch(e, index);
    assert callsMadeG == to_mathint(batchLength(index));
    assert targetAtG[i] == target;
    assert lengthAtG[i] == length;
    assert !sentEtherG && !callFailedG;
}

rule everyCallIsMadeInOrderSatisfy(env e, uint256 index) {
    startRecording();
    executeBatch(e, index);
    satisfy callsMadeG == 2 && targetAtG[0] != targetAtG[1] && lengthAtG[0] != lengthAtG[1];
}

/// Each target receives the selector of its entry's signature followed by the data, or the data as it is when the
/// signature is empty. With a signature this checks the selector and the first argument, without one the selector
/// only: the Prover cannot follow an argument that starts in the middle of a stored word. `everyCallIsMadeInOrder`
/// checks the length. The target sees the aggregator as the caller, so the aggregator's permissions apply
/// (AuxiliaryCommandsAggregator.sol:248 to :252)
rule targetsReceiveStoredCalls(env e, uint256 index) {
    // Scenario under test: two entries, both a call of `record(uint256)` on the recorder
    require index < getBatchCount() && batchLength(index) == 2;
    require callTarget(index, 0) == recorder && callTarget(index, 1) == recorder;
    require selectorOf(index, 0) == RECORD() && selectorOf(index, 1) == RECORD();
    bool signed0 = hasSignature(index, 0);
    bool signed1 = hasSignature(index, 1);
    uint256 argument0 = firstArgumentOf(index, 0);
    uint256 argument1 = firstArgumentOf(index, 1);
    uint256 count0 = recorder.count();
    executeBatch(e, index);
    uint256 count2 = recorder.count();
    assert to_mathint(count2) == count0 + 2;
    uint256 second = require_uint256(count0 + 1);
    assert signed0 => recorder.argumentAt(count0) == argument0;
    assert signed1 => recorder.argumentAt(second) == argument1;
    assert recorder.callerAt(count0) == currentContract && recorder.callerAt(second) == currentContract;
    assert recorder.etherAt(count0) == 0 && recorder.etherAt(second) == 0;
}

/// One entry with a signature and one without, with different arguments
rule targetsReceiveStoredCallsSatisfy(env e, uint256 index) {
    // Scenario under test: two entries, both a call of `record(uint256)` on the recorder
    require index < getBatchCount() && batchLength(index) == 2;
    require callTarget(index, 0) == recorder && callTarget(index, 1) == recorder;
    require selectorOf(index, 0) == RECORD() && selectorOf(index, 1) == RECORD();
    uint256 count0 = recorder.count();
    executeBatch(e, index);
    uint256 second = require_uint256(count0 + 1);
    satisfy hasSignature(index, 0) && !hasSignature(index, 1) && recorder.count() > second
        && recorder.argumentAt(count0) != recorder.argumentAt(second);
}
