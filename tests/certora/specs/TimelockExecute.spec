import "../helpers/TimelockCalls.spec";

/*
 * Timelock: when a queued transaction can be executed, and what call it makes. The model of that call and the size
 * limits are in TimelockCalls.spec. Persistent ghosts keep what the call looked like, also when the execution reverts.
 */

/// The calls the Timelock itself makes, and the last one's target, value, calldata length and result (0 is a failure)
persistent ghost mathint callCountG;
persistent ghost address callTargetG;
persistent ghost mathint callValueG;
persistent ghost mathint callLengthG;
persistent ghost mathint callResultG;
/// Never written, so any hash: whether this hash was still queued around the call
persistent ghost bytes32 watchedHashG;
persistent ghost bool queuedAtCallG;

hook CALL(
    uint g, address target, uint value, uint argsOffset, uint argsLength, uint retOffset, uint retLength
) uint rc {
    if (executingContract == currentContract) {
        callCountG = callCountG + 1;
        callTargetG = target;
        callValueG = value;
        callLengthG = argsLength;
        callResultG = rc;
        queuedAtCallG = currentContract.queuedTransactions[watchedHashG];
    }
}

/// Shown for every function in Timelock.spec (`delayStaysWithinBounds`). With it, a call back cannot queue the running
/// transaction again: its `eta` is already reached
function assumeDelayWithinBounds() {
    // See above
    require MINIMUM_DELAY() > 0 && MINIMUM_DELAY() <= delay() && delay() <= MAXIMUM_DELAY();
}

// ---------------------------------------------------------------- when it executes

/// The call is made exactly when the admin asks, the hash of all five arguments is queued, and the time is between
/// `eta` and `eta + GRACE_PERIOD`, both included. The execution goes through exactly when that call succeeds
/// (Timelock.sol:184 to :189, :203)
rule executeExactConditions(env e, address target, uint256 value, string signature, bytes data, uint256 eta) {
    assumeShortAction(signature, data);
    // The sender can pay what it sends
    require nativeBalances[e.msg.sender] >= e.msg.value;
    require callCountG == 0; // Start of the count
    bytes32 hash = actionTarget.actionHash(target, value, signature, data, eta);
    // The last part is the overflow check in `eta.add` (Timelock.sol:189)
    bool allowed = e.msg.sender == admin() && queuedTransactions(hash) && e.block.timestamp >= eta
        && to_mathint(e.block.timestamp) <= eta + GRACE_PERIOD() && eta + GRACE_PERIOD() <= max_uint256;
    executeTransaction@withrevert(e, target, value, signature, data, eta);
    bool ran = !lastReverted;
    assert allowed <=> callCountG == 1;
    assert !allowed <=> callCountG == 0;
    assert ran <=> allowed && callResultG != 0;
}

/// It still executes in the last second, `eta + GRACE_PERIOD`
rule executeExactConditionsSatisfy(
    env e, address target, uint256 value, string signature, bytes data, uint256 eta
) {
    assumeShortAction(signature, data);
    executeTransaction(e, target, value, signature, data, eta);
    satisfy to_mathint(e.block.timestamp) == eta + GRACE_PERIOD() && eta != 0 && signature.length > 0;
}

/// From the moment it is queued, a transaction waits at least the delay of that moment (Timelock.sol:135, :188)
rule executeWaitsForDelay(
    env e1, env e2, address target, uint256 value, string signature, bytes data, uint256 eta
) {
    assumeShortAction(signature, data);
    uint256 delay0 = delay();
    queueTransaction(e1, target, value, signature, data, eta);
    executeTransaction(e2, target, value, signature, data, eta);
    assert e2.block.timestamp >= e1.block.timestamp + delay0;
}

rule executeWaitsForDelaySatisfy(
    env e1, env e2, address target, uint256 value, string signature, bytes data, uint256 eta
) {
    assumeShortAction(signature, data);
    assumeDelayWithinBounds();
    uint256 delay0 = delay();
    queueTransaction(e1, target, value, signature, data, eta);
    executeTransaction(e2, target, value, signature, data, eta);
    satisfy to_mathint(e2.block.timestamp) == e1.block.timestamp + delay0;
}

// ---------------------------------------------------------------- what it changes

/// The hash is cleared before the call is made, and is still clear at the end (Timelock.sol:191)
rule executeUnqueuesBeforeCall(env e, address target, uint256 value, string signature, bytes data, uint256 eta) {
    assumeShortAction(signature, data);
    assumeDelayWithinBounds();
    require callCountG == 0; // Start of the count
    bytes32 hash = actionTarget.actionHash(target, value, signature, data, eta);
    // Watch the hash of this transaction
    require watchedHashG == hash;
    executeTransaction(e, target, value, signature, data, eta);
    assert callCountG == 1 && !queuedAtCallG;
    assert !queuedTransactions(hash);
}

/// The target calls the Timelock back, as admin, and the hash stays clear
rule executeUnqueuesBeforeCallSatisfy(
    env e, address target, uint256 value, string signature, bytes data, uint256 eta, bytes32 other
) {
    assumeShortAction(signature, data);
    assumeDelayWithinBounds();
    bytes32 hash = actionTarget.actionHash(target, value, signature, data, eta);
    bool other0 = queuedTransactions(other);
    executeTransaction(e, target, value, signature, data, eta);
    satisfy target == actionTarget && !queuedTransactions(hash) && !other0 && queuedTransactions(other);
}

/// When the target does not come back to the Timelock, nothing but the executed hash changes
rule executeChangesOnlyItsHash(
    env e, address target, uint256 value, string signature, bytes data, uint256 eta, bytes32 other
) {
    assumeShortAction(signature, data);
    // Scenario under test: the target is neither the Timelock nor the contract that calls it back
    require target != currentContract && target != actionTarget;
    uint256 delay0 = delay();
    address admin0 = admin();
    address pending0 = pendingAdmin();
    bytes32 hash = actionTarget.actionHash(target, value, signature, data, eta);
    bool other0 = queuedTransactions(other);
    executeTransaction(e, target, value, signature, data, eta);
    assert other != hash => queuedTransactions(other) == other0;
    assert delay() == delay0 && admin() == admin0 && pendingAdmin() == pending0;
}

rule executeChangesOnlyItsHashSatisfy(
    env e, address target, uint256 value, string signature, bytes data, uint256 eta, bytes32 other
) {
    assumeShortAction(signature, data);
    bytes32 hash = actionTarget.actionHash(target, value, signature, data, eta);
    executeTransaction(e, target, value, signature, data, eta);
    satisfy target != currentContract && target != actionTarget && other != hash && queuedTransactions(other)
        && !queuedTransactions(hash);
}

// ---------------------------------------------------------------- the call it makes

/// One call, to the given target, with the given value. Its calldata is the data alone when the signature is empty,
/// otherwise four bytes longer (Timelock.sol:195 to :202)
rule executeCallsGivenTarget(env e, address target, uint256 value, string signature, bytes data, uint256 eta) {
    assumeShortAction(signature, data);
    require callCountG == 0; // Start of the count
    executeTransaction(e, target, value, signature, data, eta);
    assert callCountG == 1 && callTargetG == target && callValueG == to_mathint(value);
    assert callLengthG == (signature.length == 0 ? to_mathint(data.length) : data.length + 4);
}

rule executeCallsGivenTargetSatisfy(env e, address target, uint256 value, string signature, bytes data, uint256 eta) {
    assumeShortAction(signature, data);
    require callCountG == 0; // Start of the count
    executeTransaction(e, target, value, signature, data, eta);
    satisfy callTargetG == target && callValueG != 0 && callLengthG == 36 && signature.length != 0;
}

/// What `record` on the target must have seen after the execution
function recordedExactly(uint256 count0, uint256 first, uint256 second, uint256 value) returns bool {
    return actionTarget.recordCount() == count0 + 1 && actionTarget.first() == first
        && actionTarget.second() == second && actionTarget.paid() == value && actionTarget.caller() == currentContract;
}

/// With an empty signature the target receives the data as given: function, both arguments and value (Timelock.sol:196)
rule executeSendsDataAsGiven(env e, uint256 value, string signature, uint256 first, uint256 second, uint256 eta) {
    // Scenario under test: no signature, the data is a full call to `record`
    require signature.length == 0;
    uint256 count0 = actionTarget.recordCount();
    require count0 < max_uint256; // The counter of the model does not wrap
    bytes data = actionTarget.recordCall(first, second);
    executeTransaction(e, actionTarget, value, signature, data, eta);
    assert recordedExactly(count0, first, second, value);
}

rule executeSendsDataAsGivenSatisfy(
    env e, uint256 value, string signature, uint256 first, uint256 second, uint256 eta
) {
    require signature.length == 0; // Scenario under test: no signature
    bytes data = actionTarget.recordCall(first, second);
    executeTransaction(e, actionTarget, value, signature, data, eta);
    satisfy actionTarget.first() == first && first != second && actionTarget.paid() == value && value != 0;
}

/// With a signature the target receives its selector followed by the data (Timelock.sol:198)
rule executeSendsSelectorAndData(env e, uint256 value, string signature, uint256 first, uint256 second, uint256 eta) {
    // Scenario under test: the signature names `record`
    require signature.length == 23 && actionTarget.selectorOf(signature)
        == to_bytes4(sig:TimelockTarget.record(uint256, uint256).selector);
    uint256 count0 = actionTarget.recordCount();
    require count0 < max_uint256; // The counter of the model does not wrap
    bytes data = actionTarget.recordArguments(first, second);
    executeTransaction(e, actionTarget, value, signature, data, eta);
    assert recordedExactly(count0, first, second, value);
}

rule executeSendsSelectorAndDataSatisfy(
    env e, uint256 value, string signature, uint256 first, uint256 second, uint256 eta
) {
    // Scenario under test: the signature names `record`
    require signature.length == 23 && actionTarget.selectorOf(signature)
        == to_bytes4(sig:TimelockTarget.record(uint256, uint256).selector);
    bytes data = actionTarget.recordArguments(first, second);
    executeTransaction(e, actionTarget, value, signature, data, eta);
    satisfy actionTarget.first() == first && first != second && actionTarget.paid() == value && value != 0;
}

/// A queued `setDelay` on the Timelock itself sets the given delay and leaves both admins (Timelock.sol:87, :202)
rule executeSelfCallSetsDelay(env e, uint256 value, string signature, uint256 newDelay, uint256 eta) {
    // Scenario under test: no signature, the data is a full call to `setDelay`
    require signature.length == 0;
    address admin0 = admin();
    address pending0 = pendingAdmin();
    bytes data = actionTarget.setDelayCall(newDelay);
    executeTransaction(e, currentContract, value, signature, data, eta);
    assert delay() == newDelay && newDelay >= MINIMUM_DELAY() && newDelay <= MAXIMUM_DELAY();
    assert admin() == admin0 && pendingAdmin() == pending0;
}

rule executeSelfCallSetsDelaySatisfy(env e, uint256 value, string signature, uint256 newDelay, uint256 eta) {
    require signature.length == 0; // Scenario under test: no signature
    uint256 delay0 = delay();
    bytes data = actionTarget.setDelayCall(newDelay);
    executeTransaction(e, currentContract, value, signature, data, eta);
    satisfy delay0 != newDelay && delay() == newDelay;
}
