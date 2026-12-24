import "../helpers/TimelockCalls.spec";

/*
 * Timelock: the delay bounds, how a transaction is queued and canceled, and who can change each value. The execution of
 * a queued transaction is in TimelockExecute.spec. The model of the call it makes is in TimelockCalls.spec.
 *
 * The rules read the bounds from the contract, so they also fit a Timelock built with another minimum delay. Only
 * `boundsHaveRepositoryValues` pins the numbers.
 */

// ---------------------------------------------------------------- delay bounds

/// The three constants (Timelock.sol:52, :55, :58)
rule boundsHaveRepositoryValues() {
    assert MINIMUM_DELAY() == 60 * 60;
    assert MAXIMUM_DELAY() == 30 * 24 * 60 * 60;
    assert GRACE_PERIOD() == 14 * 24 * 60 * 60;
}

rule boundsHaveRepositoryValuesSatisfy() {
    satisfy delay() == MINIMUM_DELAY() && MINIMUM_DELAY() < GRACE_PERIOD() && GRACE_PERIOD() < MAXIMUM_DELAY();
}

/// The delay stays within its bounds, from the constructor on (Timelock.sol:73, :74, :88, :89)
invariant delayStaysWithinBounds()
    MINIMUM_DELAY() <= delay() && delay() <= MAXIMUM_DELAY();

/// The delay moves from its minimum to its maximum
rule delayStaysWithinBoundsSatisfy(env e, uint256 newDelay) {
    uint256 delay0 = delay();
    setDelay(e, newDelay);
    satisfy delay0 == MINIMUM_DELAY() && delay() == MAXIMUM_DELAY();
}

/// The constructor stores the admin and the delay it is given, and names no pending admin (Timelock.sol:76, :77). The
/// harness compares them in its constructor, so only the constructor step of this invariant has content
invariant constructorStoresGivenValues()
    currentContract.builtAsGiven;

rule constructorStoresGivenValuesSatisfy(env e) {
    requireInvariant constructorStoresGivenValues();
    acceptAdmin(e);
    satisfy currentContract.builtAsGiven && admin() == e.msg.sender;
}

// ---------------------------------------------------------------- settings

/// `setDelay` goes through exactly for a self call with a delay within the bounds, stores it, and changes nothing else
/// (Timelock.sol:87 to :90)
rule setDelayExact(env e, uint256 newDelay, bytes32 hash) {
    uint256 delay0 = delay();
    address admin0 = admin();
    address pending0 = pendingAdmin();
    bool queued0 = queuedTransactions(hash);
    bool allowed = e.msg.sender == currentContract && e.msg.value == 0
        && newDelay >= MINIMUM_DELAY() && newDelay <= MAXIMUM_DELAY();
    setDelay@withrevert(e, newDelay);
    bool ran = !lastReverted;
    assert ran <=> allowed;
    assert delay() == (ran ? newDelay : delay0);
    assert admin() == admin0 && pendingAdmin() == pending0 && queuedTransactions(hash) == queued0;
}

rule setDelayExactSatisfy(env e, uint256 newDelay) {
    uint256 delay0 = delay();
    setDelay(e, newDelay);
    satisfy delay() != delay0 && newDelay == MINIMUM_DELAY();
}

/// `setPendingAdmin` goes through exactly for a self call, stores the address, and changes nothing else
/// (Timelock.sol:111, :112)
rule setPendingAdminExact(env e, address newPending, bytes32 hash) {
    uint256 delay0 = delay();
    address admin0 = admin();
    address pending0 = pendingAdmin();
    bool queued0 = queuedTransactions(hash);
    setPendingAdmin@withrevert(e, newPending);
    bool ran = !lastReverted;
    assert ran <=> e.msg.sender == currentContract && e.msg.value == 0;
    assert pendingAdmin() == (ran ? newPending : pending0);
    assert admin() == admin0 && delay() == delay0 && queuedTransactions(hash) == queued0;
}

rule setPendingAdminExactSatisfy(env e, address newPending) {
    address pending0 = pendingAdmin();
    setPendingAdmin(e, newPending);
    satisfy pending0 == 0 && newPending != 0 && pendingAdmin() == newPending && admin() != newPending;
}

/// `acceptAdmin` goes through exactly for the pending admin, who becomes admin. The pending admin is cleared and
/// nothing else changes (Timelock.sol:99 to :101)
rule acceptAdminExact(env e, bytes32 hash) {
    uint256 delay0 = delay();
    address admin0 = admin();
    address pending0 = pendingAdmin();
    bool queued0 = queuedTransactions(hash);
    acceptAdmin@withrevert(e);
    bool ran = !lastReverted;
    assert ran <=> e.msg.sender == pending0 && e.msg.value == 0;
    assert admin() == (ran ? pending0 : admin0);
    assert pendingAdmin() == (ran ? 0 : pending0);
    assert delay() == delay0 && queuedTransactions(hash) == queued0;
}

rule acceptAdminExactSatisfy(env e) {
    address admin0 = admin();
    acceptAdmin(e);
    satisfy admin0 != 0 && admin0 != admin() && admin() == e.msg.sender && pendingAdmin() == 0;
}

// ---------------------------------------------------------------- queue and cancel

/// `queueTransaction` goes through exactly for the admin with `eta` at least `delay` ahead. It queues the hash of all
/// five arguments, returns it, and changes nothing else (Timelock.sol:133 to :143)
rule queueExact(
    env e, address target, uint256 value, string signature, bytes data, uint256 eta, bytes32 other
) {
    assumeShortAction(signature, data);
    requireInvariant delayStaysWithinBounds();
    uint256 delay0 = delay();
    address admin0 = admin();
    address pending0 = pendingAdmin();
    bytes32 hash = actionTarget.actionHash(target, value, signature, data, eta);
    bool hash0 = queuedTransactions(hash);
    bool other0 = queuedTransactions(other);
    bool allowed = e.msg.sender == admin0 && e.msg.value == 0
        && to_mathint(eta) >= e.block.timestamp + delay0;
    bytes32 returned = queueTransaction@withrevert(e, target, value, signature, data, eta);
    bool ran = !lastReverted;
    assert ran <=> allowed;
    assert ran => returned == hash;
    assert queuedTransactions(hash) == (ran || hash0);
    assert other != hash => queuedTransactions(other) == other0;
    assert delay() == delay0 && admin() == admin0 && pendingAdmin() == pending0;
}

/// An action with a signature and calldata is queued exactly at the earliest `eta`
rule queueExactSatisfy(env e, address target, uint256 value, string signature, bytes data, uint256 eta) {
    assumeShortAction(signature, data);
    requireInvariant delayStaysWithinBounds();
    bool hash0 = queuedTransactions(actionTarget.actionHash(target, value, signature, data, eta));
    bytes32 returned = queueTransaction(e, target, value, signature, data, eta);
    satisfy !hash0 && queuedTransactions(returned) && to_mathint(eta) == e.block.timestamp + delay()
        && signature.length == 17 && data.length == 32 && value != 0;
}

/// `cancelTransaction` goes through exactly for the admin. It clears the hash of all five arguments and changes
/// nothing else (Timelock.sol:161 to :164)
rule cancelExact(
    env e, address target, uint256 value, string signature, bytes data, uint256 eta, bytes32 other
) {
    assumeShortAction(signature, data);
    uint256 delay0 = delay();
    address admin0 = admin();
    address pending0 = pendingAdmin();
    bytes32 hash = actionTarget.actionHash(target, value, signature, data, eta);
    bool hash0 = queuedTransactions(hash);
    bool other0 = queuedTransactions(other);
    cancelTransaction@withrevert(e, target, value, signature, data, eta);
    bool ran = !lastReverted;
    assert ran <=> e.msg.sender == admin0 && e.msg.value == 0;
    assert queuedTransactions(hash) == (!ran && hash0);
    assert other != hash => queuedTransactions(other) == other0;
    assert delay() == delay0 && admin() == admin0 && pendingAdmin() == pending0;
}

rule cancelExactSatisfy(
    env e, address target, uint256 value, string signature, bytes data, uint256 eta, bytes32 other
) {
    assumeShortAction(signature, data);
    bytes32 hash = actionTarget.actionHash(target, value, signature, data, eta);
    bool hash0 = queuedTransactions(hash);
    cancelTransaction(e, target, value, signature, data, eta);
    satisfy hash0 && !queuedTransactions(hash) && other != hash && queuedTransactions(other);
}

// ---------------------------------------------------------------- who can change each value

definition isExecute(method f) returns bool =
    f.selector == sig:executeTransaction(address, uint256, string, bytes, uint256).selector;

/// The delay and the pending admin change only by a call the Timelock makes to itself, which needs the admin to execute
/// a transaction, or, for the pending admin, when it accepts (Timelock.sol:87, :99, :111)
rule settingsChangeOnlyBySelfCall(env e, method f, calldataarg args) {
    uint256 delay0 = delay();
    address admin0 = admin();
    address pending0 = pendingAdmin();
    f(e, args);
    bool executed = isExecute(f) && e.msg.sender == admin0;
    assert delay() != delay0 => executed
        || (f.selector == sig:setDelay(uint256).selector && e.msg.sender == currentContract);
    assert pendingAdmin() != pending0 => executed
        || (f.selector == sig:setPendingAdmin(address).selector && e.msg.sender == currentContract)
        || (f.selector == sig:acceptAdmin().selector && e.msg.sender == pending0 && pendingAdmin() == 0);
}

/// An executed transaction changes the delay, so the model of the call allows real self calls
rule settingsChangeOnlyBySelfCallSatisfy(env e, calldataarg args) {
    uint256 delay0 = delay();
    executeTransaction(e, args);
    satisfy delay() != delay0 && e.msg.sender != currentContract;
}

/// The admin changes only when the pending admin accepts, directly or inside a transaction the admin executes
/// (Timelock.sol:99, :100)
rule adminChangesOnlyByPendingAdmin(env e, method f, calldataarg args) {
    address admin0 = admin();
    address pending0 = pendingAdmin();
    f(e, args);
    assert admin() != admin0 => (isExecute(f) && e.msg.sender == admin0)
        || (f.selector == sig:acceptAdmin().selector && e.msg.sender == pending0 && admin() == pending0);
}

/// The pending admin accepts while the admin's transaction calls it
rule adminChangesOnlyByPendingAdminSatisfy(env e, calldataarg args) {
    address admin0 = admin();
    address pending0 = pendingAdmin();
    executeTransaction(e, args);
    satisfy admin0 == e.msg.sender && admin() != admin0 && admin() == pending0 && admin() == actionTarget;
}

/// Only the admin changes what is queued: it enters through `queueTransaction` and leaves through `cancelTransaction`
/// or `executeTransaction`. A target can do the same only as the admin, while the admin's transaction runs
/// (Timelock.sol:133, :161, :184)
rule queueChangesOnlyByAdmin(env e, method f, calldataarg args, bytes32 hash) {
    address admin0 = admin();
    bool queued0 = queuedTransactions(hash);
    f(e, args);
    bool queued1 = queuedTransactions(hash);
    assert queued0 != queued1 => e.msg.sender == admin0;
    assert !queued0 && queued1 => isExecute(f)
        || f.selector == sig:queueTransaction(address, uint256, string, bytes, uint256).selector;
    assert queued0 && !queued1 => isExecute(f)
        || f.selector == sig:cancelTransaction(address, uint256, string, bytes, uint256).selector;
}

/// A target that is also the admin queues a new transaction while one is executed
rule queueChangesOnlyByAdminSatisfy(env e, calldataarg args, bytes32 hash) {
    bool queued0 = queuedTransactions(hash);
    executeTransaction(e, args);
    satisfy !queued0 && queuedTransactions(hash) && e.msg.sender == actionTarget;
}
