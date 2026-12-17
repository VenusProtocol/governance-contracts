import "OmnichainProposalSenderSetup.spec";

using LzEndpointV1Model as endpoint;

/*
 * OmnichainProposalSender `retryExecute` and `fallbackWithdraw`: the two ways to settle a message whose send failed.
 *
 * LayerZero is the model in LzEndpointV1Model.sol: a send fails or records one message, and returns the unused fee to
 * the refund address. The refund and the payment of `fallbackWithdraw` may call back in. The rules read the state as if
 * they did not: `stateIsFinalBeforeOutsideCall` in OmnichainProposalSenderExecute.spec shows that nothing is written
 * after such a call, so a call back is one more ordinary call made after this one.
 *
 * Limits: a stored remote path of at most 96 bytes (a real one has 40), and hashed data of at most 1024 bytes.
 * The payload check is replaced as described in OmnichainProposalSenderSetup.spec.
 */

methods {
    function LzEndpointV1Model.rejects() external returns (bool) envfree;
    function LzEndpointV1Model.unused() external returns (uint256) envfree;
    function LzEndpointV1Model.sentCount() external returns (uint256) envfree;
    function LzEndpointV1Model.sentChain() external returns (uint16) envfree;
    function LzEndpointV1Model.sentValue() external returns (uint256) envfree;
    function LzEndpointV1Model.sentDestination() external returns (bytes32) envfree;
    function LzEndpointV1Model.sentPayload() external returns (bytes32) envfree;
    function LzEndpointV1Model.sentParams() external returns (bytes32) envfree;
    function LzEndpointV1Model.sentRefundTo() external returns (address) envfree;
    function LzEndpointV1Model.sentZroPayer() external returns (address) envfree;

    // The refund and the payment of `fallbackWithdraw`, which carry no data. A call back is covered above
    unresolved external in _._ => DISPATCH [] default NONDET;
}

/// Calls the sender made: how many, the last target and value, and whether one failed
persistent ghost mathint callsMadeG;
persistent ghost address callTargetG;
persistent ghost uint256 callValueG;
persistent ghost bool callFailedG;

hook CALL(uint g, address target, uint value, uint argsOffset, uint argsLength, uint retOffset, uint retLength) uint rc {
    if (executingContract == currentContract) {
        callsMadeG = callsMadeG + 1;
        callTargetG = target;
        callValueG = value;
        callFailedG = callFailedG || rc == 0;
    }
}

definition NO_HASH() returns bytes32 = to_bytes32(0);
/// Value of the lock while `retryExecute` or `fallbackWithdraw` runs (ReentrancyGuard.sol, `_ENTERED`)
definition ENTERED() returns uint256 = 2;

// ---------------------------------------------------------------- retry

/// `retryExecute` reverts for a caller the ACM denies, while paused, during another retry or withdrawal, for a chain
/// without a trusted remote, without a stored hash, with an empty message, and when chain, message, parameters or
/// original fee differ from the stored ones. The payload check and the daily limit are in the next rule
/// (OmnichainProposalSender.sol:185 to :198)
rule retryNeedsEveryCondition(
    env e, uint256 id, uint16 chain, bytes message, bytes params, address zroPayer, uint256 originalValue
) {
    bool allowed = aclAllows(e.msg.sender, "retryExecute(uint256,uint16,bytes,bytes,address,uint256)");
    bool paused0 = paused();
    bool entered = currentContract._status == ENTERED();
    bool trusted = remoteLength(chain) != 0;
    bytes32 stored = storedExecutionHashes(id);
    bytes32 given = executionHash(chain, message, params, originalValue);
    retryExecute@withrevert(e, id, chain, message, params, zroPayer, originalValue);
    bool reverted = lastReverted;
    assert !allowed => reverted;
    assert paused0 => reverted;
    assert entered => reverted;
    assert !trusted => reverted;
    assert stored == NO_HASH() => reverted;
    assert message.length == 0 => reverted;
    assert given != stored => reverted;
}

/// A retry adds ether to the original fee
rule retryNeedsEveryConditionSatisfy(
    env e, uint256 id, uint16 chain, bytes message, bytes params, address zroPayer, uint256 originalValue
) {
    bytes32 stored = storedExecutionHashes(id);
    retryExecute@withrevert(e, id, chain, message, params, zroPayer, originalValue);
    satisfy !lastReverted && stored != NO_HASH() && e.msg.value != 0 && originalValue != 0;
}

/// A retry runs the payload check and the daily limit again, on the proposal inside the message, so it can be rejected
/// and it counts a second time (OmnichainProposalSender.sol:192, :193)
rule retryCountsTowardDailyLimitAgain(
    env e, uint256 id, uint16 chain, bytes message, bytes params, address zroPayer, uint256 originalValue
) {
    bytes32 key = proposalHash(message);
    bool fits = fitsDailyLimit(e, chain, commandCountG[key]);
    mathint expected = countAfter(e, chain, commandCountG[key]);
    retryExecute@withrevert(e, id, chain, message, params, zroPayer, originalValue);
    bool reverted = lastReverted;
    assert malformedG[key] || !fits => reverted;
    assert !reverted => to_mathint(chainIdToLast24HourCommandsSent(chain)) == expected
        && chainIdToLastProposalSentTimestamp(chain) == e.block.timestamp;
}

rule retryCountsTowardDailyLimitAgainSatisfy(
    env e, uint256 id, uint16 chain, bytes message, bytes params, address zroPayer, uint256 originalValue
) {
    uint256 sent0 = chainIdToLast24HourCommandsSent(chain);
    retryExecute(e, id, chain, message, params, zroPayer, originalValue);
    satisfy sent0 != 0 && chainIdToLast24HourCommandsSent(chain) > sent0;
}

/// With every condition met, a retry goes through if LayerZero takes the message
/// (OmnichainProposalSender.sol:185 to :211)
rule retryGoesThroughOtherwise(
    env e, uint256 id, uint16 chain, bytes message, bytes params, address zroPayer, uint256 originalValue
) {
    // Scenario under test: every condition `retryExecute` checks is met
    require aclAllows(e.msg.sender, "retryExecute(uint256,uint16,bytes,bytes,address,uint256)");
    require !paused() && currentContract._status != ENTERED() && remoteLength(chain) != 0 && message.length != 0;
    bytes32 stored = storedExecutionHashes(id);
    // The stored hash is the one of the given message
    require stored != NO_HASH() && stored == executionHash(chain, message, params, originalValue);
    bytes32 key = proposalHash(message);
    // The payload check accepts the proposal
    require !malformedG[key] && fitsDailyLimit(e, chain, commandCountG[key]);
    // Scenario under test: LayerZero takes the message and uses the whole fee, so no refund can fail
    require !endpoint.rejects() && endpoint.unused() == 0 && endpoint.sentCount() < max_uint256;
    // The endpoint is a deployed contract
    require nativeCodesize[endpoint] != 0;
    // The sender never calls itself (it calls only the endpoint, and receivers without data)
    require e.msg.sender != currentContract;
    // The caller can pay, the sender still holds the original fee (`failedSendStoresHash` in the execute spec), and
    // all the ether there is stays far below 2^256
    require nativeBalances[e.msg.sender] >= e.msg.value && nativeBalances[currentContract] >= originalValue;
    require originalValue + e.msg.value <= max_uint128 && nativeBalances[endpoint] <= max_uint128;
    // Scope: lengths within the hash limit of the conf. A length near 2^64 reverts in the ABI encoder
    require message.length <= 512 && params.length <= 128;
    retryExecute@withrevert(e, id, chain, message, params, zroPayer, originalValue);
    assert !lastReverted;
}

rule retryGoesThroughOtherwiseSatisfy(
    env e, uint256 id, uint16 chain, bytes message, bytes params, address zroPayer, uint256 originalValue
) {
    retryExecute@withrevert(e, id, chain, message, params, zroPayer, originalValue);
    satisfy !lastReverted && endpoint.unused() == 0 && e.msg.value == 0 && params.length == 34;
}

/// A retry sends the given message once, unchanged: to this chain and its trusted remote of now, with the given
/// parameters and ZRO payer, the original fee plus the ether added, and the caller as refund address
/// (OmnichainProposalSender.sol:204 to :211)
rule retriedMessageIsExact(
    env e, uint256 id, uint16 chain, bytes message, bytes params, address zroPayer, uint256 originalValue
) {
    mathint sends0 = endpoint.sentCount();
    bytes32 remote = remoteHash(chain);
    retryExecute(e, id, chain, message, params, zroPayer, originalValue);
    assert to_mathint(endpoint.sentCount()) == sends0 + 1;
    assert endpoint.sentChain() == chain;
    assert endpoint.sentDestination() == remote;
    assert endpoint.sentPayload() == keccak256(message);
    assert endpoint.sentParams() == keccak256(params);
    assert to_mathint(endpoint.sentValue()) == originalValue + e.msg.value;
    assert endpoint.sentRefundTo() == e.msg.sender;
    assert endpoint.sentZroPayer() == zroPayer;
}

rule retriedMessageIsExactSatisfy(
    env e, uint256 id, uint16 chain, bytes message, bytes params, address zroPayer, uint256 originalValue
) {
    retryExecute(e, id, chain, message, params, zroPayer, originalValue);
    satisfy remoteLength(chain) == 40 && e.msg.value != 0 && originalValue != 0 && endpoint.unused() != 0;
}

/// A retry that goes through deletes the stored hash of its proposal and no other, pays the original fee out of the
/// sender and leaves the proposal count (OmnichainProposalSender.sol:200, :204)
rule retryClearsOnlyItsHash(
    env e, uint256 id, uint16 chain, bytes message, bytes params, address zroPayer, uint256 originalValue,
    uint256 other
) {
    // The sender never calls itself (it calls only the endpoint, and receivers without data)
    require e.msg.sender != currentContract;
    bytes32 other0 = storedExecutionHashes(other);
    uint256 count0 = proposalCount();
    mathint held0 = nativeBalances[currentContract];
    retryExecute(e, id, chain, message, params, zroPayer, originalValue);
    assert storedExecutionHashes(id) == NO_HASH();
    assert other != id => storedExecutionHashes(other) == other0;
    assert proposalCount() == count0;
    assert to_mathint(nativeBalances[currentContract]) == held0 - originalValue;
}

rule retryClearsOnlyItsHashSatisfy(
    env e, uint256 id, uint16 chain, bytes message, bytes params, address zroPayer, uint256 originalValue,
    uint256 other
) {
    retryExecute(e, id, chain, message, params, zroPayer, originalValue);
    satisfy other != id && storedExecutionHashes(other) != NO_HASH() && originalValue != 0;
}

/// When LayerZero rejects the message again the retry reverts. The revert undoes every change, so the message can be
/// retried or refunded later (OmnichainProposalSender.sol:204)
rule rejectedRetryReverts(
    env e, uint256 id, uint16 chain, bytes message, bytes params, address zroPayer, uint256 originalValue
) {
    // Scenario under test: LayerZero rejects the message
    require endpoint.rejects();
    retryExecute@withrevert(e, id, chain, message, params, zroPayer, originalValue);
    assert lastReverted;
}

/// The retry gets as far as the send, and the send fails
rule rejectedRetryRevertsSatisfy(
    env e, uint256 id, uint16 chain, bytes message, bytes params, address zroPayer, uint256 originalValue
) {
    // Start of the count
    require callsMadeG == 0 && !callFailedG;
    retryExecute@withrevert(e, id, chain, message, params, zroPayer, originalValue);
    satisfy lastReverted && endpoint.rejects() && callsMadeG == 1 && callFailedG && callTargetG == endpoint
        && storedExecutionHashes(id) != NO_HASH();
}

// ---------------------------------------------------------------- withdraw

/// `fallbackWithdraw` reverts for everyone but the owner, during another retry or withdrawal, for the zero receiver, a
/// zero amount or an empty message, without a stored hash, and when chain, message, parameters or original fee differ
/// from the stored ones (OmnichainProposalSender.sol:234 to :243). It takes no ether
rule withdrawNeedsEveryCondition(
    env e, address receiver, uint256 id, uint16 chain, bytes message, bytes params, uint256 originalValue
) {
    bool isOwner = e.msg.sender == owner();
    bool entered = currentContract._status == ENTERED();
    bytes32 stored = storedExecutionHashes(id);
    bytes32 given = executionHash(chain, message, params, originalValue);
    fallbackWithdraw@withrevert(e, receiver, id, chain, message, params, originalValue);
    bool reverted = lastReverted;
    assert !isOwner => reverted;
    assert entered => reverted;
    assert receiver == 0 => reverted;
    assert originalValue == 0 => reverted;
    assert message.length == 0 => reverted;
    assert stored == NO_HASH() => reverted;
    assert given != stored => reverted;
    assert e.msg.value != 0 => reverted;
}

/// The owner withdraws while the sender is paused
rule withdrawNeedsEveryConditionSatisfy(
    env e, address receiver, uint256 id, uint16 chain, bytes message, bytes params, uint256 originalValue
) {
    fallbackWithdraw@withrevert(e, receiver, id, chain, message, params, originalValue);
    satisfy !lastReverted && paused() && receiver != e.msg.sender;
}

/// With every condition met, a withdrawal reverts only when the payment fails, and then it always does
/// (OmnichainProposalSender.sol:251, :252)
rule withdrawRevertsOtherwiseOnlyWhenPaymentFails(
    env e, address receiver, uint256 id, uint16 chain, bytes message, bytes params, uint256 originalValue
) {
    // Start of the recording
    require callsMadeG == 0 && !callFailedG;
    // Scenario under test: every condition `fallbackWithdraw` checks is met
    require e.msg.sender == owner() && e.msg.value == 0 && currentContract._status != ENTERED();
    require receiver != 0 && originalValue != 0 && message.length != 0;
    bytes32 stored = storedExecutionHashes(id);
    // The stored hash is the one of the given message
    require stored != NO_HASH() && stored == executionHash(chain, message, params, originalValue);
    // Scope: lengths within the hash limit of the conf. A length near 2^64 reverts in the ABI encoder
    require message.length <= 512 && params.length <= 128;
    // The sender still holds the original fee (`failedSendStoresHash` in the execute spec)
    require nativeBalances[currentContract] >= originalValue;
    fallbackWithdraw@withrevert(e, receiver, id, chain, message, params, originalValue);
    assert lastReverted <=> callFailedG;
}

rule withdrawRevertsOtherwiseOnlyWhenPaymentFailsSatisfy(
    env e, address receiver, uint256 id, uint16 chain, bytes message, bytes params, uint256 originalValue
) {
    // Start of the recording
    require callsMadeG == 0 && !callFailedG;
    fallbackWithdraw@withrevert(e, receiver, id, chain, message, params, originalValue);
    satisfy !lastReverted && !callFailedG && callsMadeG == 1;
}

/// A withdrawal makes one payment, of the original fee to the given receiver. It deletes the stored hash of its
/// proposal and no other, sends no message and leaves the proposal count and the daily count
/// (OmnichainProposalSender.sol:245, :251)
rule withdrawPaysReceiverAndClearsItsHash(
    env e, address receiver, uint256 id, uint16 chain, bytes message, bytes params, uint256 originalValue,
    uint256 other
) {
    // Start of the count
    require callsMadeG == 0;
    bytes32 other0 = storedExecutionHashes(other);
    uint256 count0 = proposalCount();
    uint256 sends0 = endpoint.sentCount();
    uint256 sent0 = chainIdToLast24HourCommandsSent(chain);
    fallbackWithdraw(e, receiver, id, chain, message, params, originalValue);
    assert callsMadeG == 1 && callTargetG == receiver && callValueG == originalValue;
    assert storedExecutionHashes(id) == NO_HASH();
    assert other != id => storedExecutionHashes(other) == other0;
    assert proposalCount() == count0 && endpoint.sentCount() == sends0;
    assert chainIdToLast24HourCommandsSent(chain) == sent0;
}

rule withdrawPaysReceiverAndClearsItsHashSatisfy(
    env e, address receiver, uint256 id, uint16 chain, bytes message, bytes params, uint256 originalValue,
    uint256 other
) {
    // Start of the count
    require callsMadeG == 0;
    fallbackWithdraw(e, receiver, id, chain, message, params, originalValue);
    satisfy callsMadeG == 1 && callValueG != 0 && other != id && storedExecutionHashes(other) != NO_HASH();
}
