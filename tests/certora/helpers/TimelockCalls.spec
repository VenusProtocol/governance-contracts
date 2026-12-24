/*
 * The arbitrary call in `executeTransaction`, for the specs that check one Timelock on its own.
 *
 * `target.call` (Timelock.sol:202) can run any code. The model lets the call:
 * - hit the Timelock itself: `setDelay`, `setPendingAdmin` and `acceptAdmin`, with any arguments;
 * - hit TimelockTarget, which records the call, or calls the Timelock back as its pending admin or admin;
 * - do anything else: fail, or change every other contract in any way. A contract that is none of the above can change
 *   the Timelock only by calling one of its functions, so here the Timelock's own storage stays.
 * One call back per executed action is run. A longer chain is a sequence of calls to the Timelock's functions, each of
 * which the rules over every function cover on its own, for any caller, the Timelock itself included. A call back that
 * executes another queued transaction makes its own call, on top of the one the rules count.
 *
 * Limits: a signature of at most 64 bytes and calldata of at most 64 bytes (two arguments), which makes the encoded
 * action at most 352 bytes, the hash length bound in the conf.
 */

using TimelockTarget as actionTarget;

methods {
    function delay() external returns (uint256) envfree;
    function admin() external returns (address) envfree;
    function pendingAdmin() external returns (address) envfree;
    function queuedTransactions(bytes32) external returns (bool) envfree;
    function GRACE_PERIOD() external returns (uint256) envfree;
    function MINIMUM_DELAY() external returns (uint256) envfree;
    function MAXIMUM_DELAY() external returns (uint256) envfree;

    function TimelockTarget.actionHash(address, uint256, string, bytes, uint256) external returns (bytes32) envfree;
    function TimelockTarget.selectorOf(string) external returns (bytes4) envfree;
    function TimelockTarget.recordArguments(uint256, uint256) external returns (bytes) envfree;
    function TimelockTarget.recordCall(uint256, uint256) external returns (bytes) envfree;
    function TimelockTarget.setDelayCall(uint256) external returns (bytes) envfree;
    function TimelockTarget.recordCount() external returns (uint256) envfree;
    function TimelockTarget.first() external returns (uint256) envfree;
    function TimelockTarget.second() external returns (uint256) envfree;
    function TimelockTarget.paid() external returns (uint256) envfree;
    function TimelockTarget.caller() external returns (address) envfree;

    unresolved external in _.executeTransaction(address, uint256, string, bytes, uint256) => DISPATCH [
        NormalTimelock.setDelay(uint256),
        NormalTimelock.setPendingAdmin(address),
        NormalTimelock.acceptAdmin(),
        TimelockTarget.record(uint256, uint256),
        TimelockTarget.callBack(uint256, uint256)
    ] default HAVOC_ECF;
}

/// Scope: signature and calldata of at most 64 bytes each
function assumeShortAction(string signature, bytes data) {
    // Keeps the encoded action within the hash length bound of the conf
    require signature.length <= 64 && data.length <= 64;
}
