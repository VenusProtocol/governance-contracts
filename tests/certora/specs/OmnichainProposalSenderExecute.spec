import "OmnichainProposalSenderSetup.spec";

using LzEndpointV1Model as endpoint;

/*
 * OmnichainProposalSender `execute`: what it needs, what it sends, and what it stores when the send fails.
 *
 * LayerZero is the model in LzEndpointV1Model.sol: a send fails or records one message, and returns the unused fee to
 * the refund address. That refund calls the caller of `execute`, which may call back in. The rules read the state as if
 * it did not. They still hold with a call back: `stateIsFinalBeforeOutsideCall` shows that nothing is written after a
 * send that went through, so a call back is one more ordinary call made after this one.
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

    // The refund, and the payment in `fallbackWithdraw`. A plain payment without data; a call back is covered above
    unresolved external in _._ => DISPATCH [] default NONDET;
}

/// Whether an outside call of the sender returned without failing, and whether the sender wrote its records after it
persistent ghost bool outsideCallDoneG;
persistent ghost bool wroteAfterCallG;

hook CALL(uint g, address target, uint value, uint argsOffset, uint argsLength, uint retOffset, uint retLength) uint rc {
    if (executingContract == currentContract && rc != 0) {
        outsideCallDoneG = true;
    }
}

hook Sstore proposalCount uint256 value {
    wroteAfterCallG = wroteAfterCallG || outsideCallDoneG;
}

hook Sstore storedExecutionHashes[KEY uint256 id] bytes32 value {
    wroteAfterCallG = wroteAfterCallG || outsideCallDoneG;
}

hook Sstore chainIdToLast24HourCommandsSent[KEY uint16 chain] uint256 value {
    wroteAfterCallG = wroteAfterCallG || outsideCallDoneG;
}

hook Sstore chainIdToLast24HourWindowStart[KEY uint16 chain] uint256 value {
    wroteAfterCallG = wroteAfterCallG || outsideCallDoneG;
}

hook Sstore chainIdToLastProposalSentTimestamp[KEY uint16 chain] uint256 value {
    wroteAfterCallG = wroteAfterCallG || outsideCallDoneG;
}

function assumeOutsideCaller(env e) {
    // The sender never calls itself: it calls only the endpoint, and the receiver of a withdrawal without data, which
    // the sender itself would reject (it has no receive or fallback function)
    require e.msg.sender != currentContract;
}

// ---------------------------------------------------------------- when it goes through

/// `execute` reverts for a caller the ACM denies, while paused, without a fee, with an empty payload, for a chain
/// without a trusted remote, for a rejected payload, past the daily limit, and for a second send to a chain at one
/// timestamp (OmnichainProposalSender.sol:135, :136, :139, :140, :143, :144)
rule executeNeedsEveryCondition(env e, uint16 chain, bytes payload, bytes params, address zroPayer) {
    bool allowed = aclAllows(e.msg.sender, "execute(uint16,bytes,bytes,address)");
    bool paused0 = paused();
    bool trusted = remoteLength(chain) != 0;
    bytes32 key = keccak256(payload);
    bool fits = fitsDailyLimit(e, chain, commandCountG[key]);
    execute@withrevert(e, chain, payload, params, zroPayer);
    bool reverted = lastReverted;
    assert !allowed => reverted;
    assert paused0 => reverted;
    assert e.msg.value == 0 => reverted;
    assert payload.length == 0 => reverted;
    assert !trusted => reverted;
    assert malformedG[key] => reverted;
    assert !fits => reverted;
}

/// The last command of the day goes through
rule executeNeedsEveryConditionSatisfy(env e, uint16 chain, bytes payload, bytes params, address zroPayer) {
    bytes32 key = keccak256(payload);
    bool fillsWindow = countAfter(e, chain, commandCountG[key]) == to_mathint(chainIdToMaxDailyLimit(chain))
        && !opensWindow(e, chain);
    execute@withrevert(e, chain, payload, params, zroPayer);
    satisfy !lastReverted && fillsWindow && commandCountG[key] != 0 && endpoint.sentCount() != 0;
}

/// With every condition met `execute` goes through, also when LayerZero rejects the message
/// (OmnichainProposalSender.sol:147 to :162)
rule executeGoesThroughOtherwise(env e, uint16 chain, bytes payload, bytes params, address zroPayer) {
    assumeOutsideCaller(e);
    // Scenario under test: every condition `execute` checks is met
    require aclAllows(e.msg.sender, "execute(uint16,bytes,bytes,address)");
    require !paused() && e.msg.value != 0 && payload.length != 0 && remoteLength(chain) != 0;
    bytes32 key = keccak256(payload);
    // The payload check accepts the payload
    require !malformedG[key] && fitsDailyLimit(e, chain, commandCountG[key]);
    // The caller can pay the fee, and the count is far from 2^256, as it rises by one per call
    require nativeBalances[e.msg.sender] >= e.msg.value && proposalCount() < max_uint256;
    // The endpoint is a deployed contract
    require nativeCodesize[endpoint] != 0;
    // Scope: lengths within the hash limit of the conf. A length near 2^64 reverts in the ABI encoder
    require payload.length <= 512 && params.length <= 128;
    execute@withrevert(e, chain, payload, params, zroPayer);
    assert !lastReverted;
}

/// LayerZero rejects the message and `execute` still goes through
rule executeGoesThroughOtherwiseSatisfy(env e, uint16 chain, bytes payload, bytes params, address zroPayer) {
    execute@withrevert(e, chain, payload, params, zroPayer);
    satisfy !lastReverted && endpoint.rejects();
}

// ---------------------------------------------------------------- what it records

/// Every `execute` that goes through raises the proposal count by exactly one, sent or not
/// (OmnichainProposalSender.sol:145)
rule executeCountsOneProposal(env e, uint16 chain, bytes payload, bytes params, address zroPayer) {
    mathint count0 = proposalCount();
    execute(e, chain, payload, params, zroPayer);
    assert to_mathint(proposalCount()) == count0 + 1;
}

rule executeCountsOneProposalSatisfy(env e, uint16 chain, bytes payload, bytes params, address zroPayer) {
    uint256 count0 = proposalCount();
    execute(e, chain, payload, params, zroPayer);
    satisfy count0 == 7 && proposalCount() == 8;
}

/// Every `execute` that goes through counts its commands in the window of its destination, sent or not. Other chains
/// keep their windows (OmnichainProposalSender.sol:144)
rule executeCountsTowardDailyLimit(
    env e, uint16 chain, bytes payload, bytes params, address zroPayer, uint16 other
) {
    mathint expected = countAfter(e, chain, commandCountG[keccak256(payload)]);
    uint256 otherSent0 = chainIdToLast24HourCommandsSent(other);
    uint256 otherLast0 = chainIdToLastProposalSentTimestamp(other);
    execute(e, chain, payload, params, zroPayer);
    assert to_mathint(chainIdToLast24HourCommandsSent(chain)) == expected;
    assert chainIdToLastProposalSentTimestamp(chain) == e.block.timestamp;
    assert other != chain => chainIdToLast24HourCommandsSent(other) == otherSent0
        && chainIdToLastProposalSentTimestamp(other) == otherLast0;
}

/// A rejected message uses up the limit too
rule executeCountsTowardDailyLimitSatisfy(env e, uint16 chain, bytes payload, bytes params, address zroPayer) {
    uint256 sent0 = chainIdToLast24HourCommandsSent(chain);
    execute(e, chain, payload, params, zroPayer);
    satisfy endpoint.rejects() && sent0 != 0 && chainIdToLast24HourCommandsSent(chain) > sent0;
}

// ---------------------------------------------------------------- what it sends and stores

/// A send that went through is one message: to this chain and its trusted remote, with the payload and the new proposal
/// id, the given parameters and ZRO payer, the whole fee, and the caller as refund address. No hash is stored and the
/// sender keeps no ether (OmnichainProposalSender.sol:146 to :158)
rule sentMessageIsExact(env e, uint16 chain, bytes payload, bytes params, address zroPayer) {
    assumeOutsideCaller(e);
    mathint sends0 = endpoint.sentCount();
    bytes32 remote = remoteHash(chain);
    uint256 held0 = nativeBalances[currentContract];
    execute(e, chain, payload, params, zroPayer);
    uint256 id = proposalCount();
    // Scenario under test: LayerZero took the message
    require !endpoint.rejects() && to_mathint(endpoint.sentCount()) != sends0;
    assert to_mathint(endpoint.sentCount()) == sends0 + 1;
    assert endpoint.sentChain() == chain;
    assert endpoint.sentDestination() == remote;
    assert endpoint.sentPayload() == messageHash(payload, id);
    assert endpoint.sentParams() == keccak256(params);
    assert endpoint.sentValue() == e.msg.value;
    assert endpoint.sentRefundTo() == e.msg.sender;
    assert endpoint.sentZroPayer() == zroPayer;
    assert nativeBalances[currentContract] == held0;
}

rule sentMessageIsExactSatisfy(env e, uint16 chain, bytes payload, bytes params, address zroPayer) {
    assumeOutsideCaller(e);
    uint256 sends0 = endpoint.sentCount();
    execute(e, chain, payload, params, zroPayer);
    satisfy endpoint.sentCount() > sends0 && remoteLength(chain) == 40 && params.length == 34
        && e.msg.value > endpoint.unused() && endpoint.unused() != 0;
}

/// A hash is written for the new proposal exactly when the send failed, and the send fails only when LayerZero rejects
/// the message or the refund of an unused fee fails. The hash covers the chain, the message with the
/// proposal id, the parameters and the fee, and the sender keeps that fee. No other stored hash changes
/// (OmnichainProposalSender.sol:159, :160)
rule failedSendStoresHash(env e, uint16 chain, bytes payload, bytes params, address zroPayer, uint256 other) {
    assumeOutsideCaller(e);
    uint256 sends0 = endpoint.sentCount();
    // The endpoint is a deployed contract, and the model's message counter does not wrap
    require nativeCodesize[endpoint] != 0 && sends0 < max_uint256;
    // All the ether there is stays far below 2^256. A transfer that would pass it fails
    require nativeBalances[endpoint] + e.msg.value <= max_uint256;
    mathint held0 = nativeBalances[currentContract];
    bytes32 other0 = storedExecutionHashes(other);
    execute(e, chain, payload, params, zroPayer);
    uint256 id = proposalCount();
    bool failed = endpoint.sentCount() == sends0;
    assert !endpoint.rejects() && endpoint.unused() == 0 => !failed;
    assert failed => storedExecutionHashes(id) == failedSendHash(chain, payload, id, params, e.msg.value);
    assert failed => to_mathint(nativeBalances[currentContract]) == held0 + e.msg.value;
    assert endpoint.rejects() => failed;
    assert other != id || !failed => storedExecutionHashes(other) == other0;
}

rule failedSendStoresHashSatisfy(env e, uint16 chain, bytes payload, bytes params, address zroPayer, uint256 other) {
    assumeOutsideCaller(e);
    uint256 sends0 = endpoint.sentCount();
    execute(e, chain, payload, params, zroPayer);
    satisfy endpoint.sentCount() == sends0 && storedExecutionHashes(proposalCount()) != to_bytes32(0)
        && other < proposalCount() && storedExecutionHashes(other) != to_bytes32(0);
}

// ---------------------------------------------------------------- calls back in

/// Nothing the sender records is written after an outside call that went through, so a call back from the refund or
/// from the receiver of a withdrawal works on final state. The lock of `retryExecute` and `fallbackWithdraw` is opened
/// again at their end and is not part of the records (OmnichainProposalSender.sol:149, :204, :251)
rule stateIsFinalBeforeOutsideCall(env e, method f, calldataarg args) filtered {
    f -> isExecute(f) || isRetry(f) || isWithdraw(f)
} {
    // Start of the recording
    require !outsideCallDoneG && !wroteAfterCallG;
    f(e, args);
    assert !wroteAfterCallG;
}

rule stateIsFinalBeforeOutsideCallSatisfy(env e, method f, calldataarg args) filtered {
    f -> isExecute(f) || isRetry(f) || isWithdraw(f)
} {
    // Start of the recording
    require !outsideCallDoneG && !wroteAfterCallG;
    f(e, args);
    satisfy outsideCallDoneG;
}
