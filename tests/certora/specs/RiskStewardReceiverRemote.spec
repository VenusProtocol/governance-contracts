import "./RiskStewardReceiverStewards.spec";

using LzEndpointV2Model as lzEndpoint;

/*
 * RiskStewardReceiver: updates for another chain. `processUpdate` sends them at once, a whitelisted executor can
 * resend them. The LayerZero endpoint is LzEndpointV2Model.sol: it records the message, or reverts, and returns the
 * unused part of the fee to the refund address.
 *
 * Limits: message options of at most 96 bytes (`loop_iter` in the conf), messages of at most 1024 bytes
 * (`hashing_length_bound`). The messages here have 736 or 768 bytes. The options themselves are checked in
 * RiskStewardReceiverContent.spec.
 */

methods {
    function LzEndpointV2Model.sentCount() external returns (uint256) envfree;
}

/// A remote update goes through only when: not paused, the update exists and is new, its type is active, it is the
/// latest of its type and market, it is within its 2 days also after the timelock, the destination has a peer, and the
/// receiver holds the fee the endpoint asks for (RiskStewardReceiver.sol:273, :615 to :650, :557, :562)
rule remoteUpdateNeedsEveryCheck(env e, uint256 id) {
    // Scenario under test: an update for another chain
    require !isLocal(id);
    bytes32 key = oracle.typeKeyOf(id);
    uint256 latest = oracle.latestFor(id);
    bytes32 peer = peers(oracle.stored[id].destLzEid);
    bool paused0 = paused();
    bool none0 = isNone(id);
    mathint balance0 = nativeBalances[currentContract];
    processUpdate@withrevert(e, id);
    bool ran = !lastReverted;
    assert ran => !paused0 && e.msg.value == 0;
    assert ran => inOracle(id) && none0 && configActive(key);
    assert ran => latest == id;
    assert ran => !outlived(id, e.block.timestamp + configTimelock(key));
    assert ran => peer != to_bytes32(0);
    assert ran => !lzEndpoint.rejects && balance0 >= to_mathint(lzEndpoint.fee);
}

/// A local update of the same type and market is open and the debounce has not passed: a remote update needs neither
rule remoteUpdateNeedsEveryCheckSatisfy(env e, uint256 id) {
    // Scenario under test: an update for another chain
    require !isLocal(id);
    bytes32 key = oracle.typeKeyOf(id);
    address market = marketOf(id);
    uint256 existing = registeredFor(key, market);
    bool open0 = existing != 0 && isPending(existing) && !outlived(existing, e.block.timestamp);
    uint256 last = currentContract.updates[processedFor(key, market)].executedAt;
    processUpdate@withrevert(e, id);
    bool ran = !lastReverted;
    satisfy ran && open0 && isPending(existing) && last != 0
        && last + configDebounce(key) > to_mathint(e.block.timestamp);
}

/// When all of that holds, `processUpdate` works for any caller
rule remoteUpdateWorksWhenChecksPass(env e, uint256 id) {
    // Scenario under test: an update for another chain, every condition of `remoteUpdateNeedsEveryCheck` holds
    require !isLocal(id);
    bytes32 key = oracle.typeKeyOf(id);
    assumeClock(e, id);
    // Not paused, and the function takes no BNB
    require e.msg.value == 0 && !paused();
    // An unregistered update of an active type
    require inOracle(id) && isNone(id) && configActive(key);
    // The latest of its type and market
    require oracle.latestFor(id) == id;
    // Not expired once the timelock of its type has passed
    require !outlived(id, e.block.timestamp + configTimelock(key));
    // Its chain has a peer
    require peers(oracle.stored[id].destLzEid) != to_bytes32(0);
    // LayerZero takes the message and the receiver can pay the fee
    require !lzEndpoint.rejects && nativeBalances[currentContract] >= lzEndpoint.fee;
    // The endpoint refunds at most what it was paid, and its message counter does not wrap
    require lzEndpoint.unused <= lzEndpoint.fee && lzEndpoint.sentCount() < max_uint256;
    // All the ether there is stays far below 2^128 wei. A transfer that would pass 2^256 fails
    require nativeBalances[currentContract] <= max_uint128 && nativeBalances[lzEndpoint] <= max_uint128;
    // The receiver is a deployed contract, it calls itself
    require nativeCodesize[currentContract] != 0;
    processUpdate@withrevert(e, id);
    assert !lastReverted;
}

rule remoteUpdateWorksWhenChecksPassSatisfy(env e, uint256 id) {
    // Scenario under test: an update for another chain
    require !isLocal(id);
    processUpdate@withrevert(e, id);
    bool ran = !lastReverted;
    satisfy ran && e.msg.sender != owner() && !whitelistedExecutors(e.msg.sender)
        && lzEndpoint.fee != 0 && lzEndpoint.unused != 0;
}

/// A remote update is marked as sent by this caller now, unlocked now, and is the last registered and processed one. No
/// steward of this chain is called (RiskStewardReceiver.sol:284, :287, :564 to :570)
rule remoteUpdateIsRecordedAsSent(env e, uint256 id) {
    // Scenario under test: an update for another chain
    require !isLocal(id);
    bytes32 key = oracle.typeKeyOf(id);
    address market = marketOf(id);
    uint256 count0 = steward.applyCount;
    uint256 otherCount0 = otherSteward.applyCount;
    processUpdate(e, id);
    assert isSent(id);
    assert currentContract.updates[id].updateId == id;
    assert currentContract.updates[id].unlockTime == e.block.timestamp;
    assert currentContract.updates[id].executor == e.msg.sender;
    assert currentContract.updates[id].executedAt == e.block.timestamp;
    assert registeredFor(key, market) == id && processedFor(key, market) == id;
    assert steward.applyCount == count0 && otherSteward.applyCount == otherCount0;
}

rule remoteUpdateIsRecordedAsSentSatisfy(env e, uint256 id) {
    // Scenario under test: an update for another chain
    require !isLocal(id);
    bytes32 key = oracle.typeKeyOf(id);
    uint256 previous = processedFor(key, marketOf(id));
    processUpdate(e, id);
    satisfy isSent(id) && previous != 0 && previous != id && configTimelock(key) != 0;
}

/// One message is sent, to the peer of the update's chain, and it carries the update as the oracle has it. The receiver
/// pays the endpoint's fee from its own balance and gets the unused part back (RiskStewardReceiver.sol:557 to :562,
/// OAppSenderUpgradeable.sol, `_lzSend`)
rule remoteUpdateSendsTheOracleUpdate(env e, uint256 id) {
    // Scenario under test: an update for another chain. The endpoint is another contract than the receiver
    require !isLocal(id) && lzEndpoint != currentContract;
    uint32 eid = oracle.stored[id].destLzEid;
    bytes32 peer = peers(eid);
    bytes32 encoded = oracle.encodedHash(id);
    uint256 sent0 = lzEndpoint.sentCount();
    mathint balance0 = nativeBalances[currentContract];
    processUpdate(e, id);
    assert lzEndpoint.sentCount() == sent0 + 1;
    assert lzEndpoint.sentEid == eid && lzEndpoint.sentReceiver == peer;
    assert lzEndpoint.sentMessage == encoded;
    assert lzEndpoint.sentValue == lzEndpoint.fee && lzEndpoint.sentRefundTo == currentContract;
    assert to_mathint(nativeBalances[currentContract]) == balance0 - lzEndpoint.fee + lzEndpoint.unused;
}

rule remoteUpdateSendsTheOracleUpdateSatisfy(env e, uint256 id) {
    mathint balance0 = nativeBalances[currentContract];
    processUpdate(e, id);
    satisfy !isLocal(id) && isSent(id) && lzEndpoint.sentEid == oracle.stored[id].destLzEid
        && lzEndpoint.fee > lzEndpoint.unused && lzEndpoint.unused != 0
        && to_mathint(nativeBalances[currentContract]) < balance0;
}

/// Sending a remote update changes no other update, also not an open local one, and no last registered or processed
/// id of another type or market
rule remoteUpdateChangesNothingElse(env e, uint256 id, uint256 other, bytes32 key2, address market2) {
    // Scenario under test: an update for another chain, and a different update
    require !isLocal(id) && other != id;
    bytes32 key = oracle.typeKeyOf(id);
    IRiskStewardReceiver.UpdateStatus status0 = statusOf(other);
    uint256 storedId0 = currentContract.updates[other].updateId;
    uint256 unlockTime0 = currentContract.updates[other].unlockTime;
    address executor0 = currentContract.updates[other].executor;
    uint256 executedAt0 = currentContract.updates[other].executedAt;
    uint256 registered0 = registeredFor(key2, market2);
    uint256 processed0 = processedFor(key2, market2);
    processUpdate(e, id);
    assert statusOf(other) == status0;
    assert currentContract.updates[other].updateId == storedId0;
    assert currentContract.updates[other].unlockTime == unlockTime0;
    assert currentContract.updates[other].executor == executor0;
    assert currentContract.updates[other].executedAt == executedAt0;
    assert key2 != key || market2 != marketOf(id)
        => registeredFor(key2, market2) == registered0 && processedFor(key2, market2) == processed0;
}

rule remoteUpdateChangesNothingElseSatisfy(env e, uint256 id, uint256 other) {
    // Scenario under test: an update for another chain
    require !isLocal(id);
    processUpdate(e, id);
    satisfy other != 0 && other != id && isPending(other) && outlived(other, e.block.timestamp);
}

/// Resending needs a whitelisted caller, an update that was sent and is within its 2 days, a peer, and the fee: the BNB
/// sent along, or without any the receiver's own balance (RiskStewardReceiver.sol:345 to :358)
rule resendNeedsEveryCheck(env e, uint256 id, bytes options) {
    bool executor0 = whitelistedExecutors(e.msg.sender);
    bool sent0 = isSent(id);
    bytes32 peer = peers(oracle.stored[id].destLzEid);
    mathint balance0 = nativeBalances[currentContract];
    resendRemoteUpdate@withrevert(e, id, options);
    bool ran = !lastReverted;
    assert ran => executor0 && sent0 && inOracle(id);
    assert ran => !outlived(id, e.block.timestamp);
    assert ran => peer != to_bytes32(0) && !lzEndpoint.rejects;
    assert ran && e.msg.value == 0 => balance0 >= to_mathint(lzEndpoint.fee);
}

/// Resent in the last second of its 2 days, while paused and with the type switched off
rule resendNeedsEveryCheckSatisfy(env e, uint256 id, bytes options) {
    bytes32 key = oracle.typeKeyOf(id);
    resendRemoteUpdate@withrevert(e, id, options);
    bool ran = !lastReverted;
    satisfy ran && paused() && !configActive(key)
        && oracle.stored[id].timestamp + LIFETIME() == to_mathint(e.block.timestamp);
}

/// When all of that holds, a resend works, with a fee in BNB or without
rule resendWorksWhenChecksPass(env e, uint256 id, bytes options) {
    // Scenario under test: every condition of `resendNeedsEveryCheck` holds
    assumeClock(e, id);
    // A whitelisted caller and an update that was sent
    require whitelistedExecutors(e.msg.sender) && isSent(id) && inOracle(id);
    // Within its 2 days, and its chain has a peer
    require !outlived(id, e.block.timestamp) && peers(oracle.stored[id].destLzEid) != to_bytes32(0);
    // The caller has the BNB it sends
    require nativeBalances[e.msg.sender] >= e.msg.value;
    // LayerZero takes the message, and the model's counter does not wrap
    require !lzEndpoint.rejects && lzEndpoint.sentCount() < max_uint256;
    // The endpoint refunds at most what it was paid
    require e.msg.value == 0 => nativeBalances[currentContract] >= lzEndpoint.fee
        && lzEndpoint.unused <= lzEndpoint.fee;
    // The same when the caller pays
    require e.msg.value != 0 => lzEndpoint.unused <= e.msg.value;
    // Scope: options the conf's loop bound covers
    require options.length <= 96;
    // All the ether there is stays far below 2^128 wei. A transfer that would pass 2^256 fails
    require nativeBalances[currentContract] <= max_uint128 && nativeBalances[lzEndpoint] <= max_uint128
        && e.msg.value <= max_uint128;
    // The receiver is a deployed contract, it calls itself
    require nativeCodesize[currentContract] != 0;
    resendRemoteUpdate@withrevert(e, id, options);
    assert !lastReverted;
}

rule resendWorksWhenChecksPassSatisfy(env e, uint256 id, bytes options) {
    resendRemoteUpdate@withrevert(e, id, options);
    bool ran = !lastReverted;
    satisfy ran && e.msg.value != 0 && options.length == 22;
}

/// A resend sends the same update again to the peer of its chain. The fee is exactly the BNB sent along, or without any
/// the endpoint's price from the receiver's balance. The unused part goes to the receiver, not to the caller
/// (RiskStewardReceiver.sol:556 to :562)
rule resendSendsTheOracleUpdate(env e, uint256 id, bytes options) {
    // The endpoint and the executor are other contracts than the receiver
    require lzEndpoint != currentContract && e.msg.sender != currentContract;
    uint32 eid = oracle.stored[id].destLzEid;
    bytes32 peer = peers(eid);
    bytes32 encoded = oracle.encodedHash(id);
    uint256 sent0 = lzEndpoint.sentCount();
    mathint balance0 = nativeBalances[currentContract];
    resendRemoteUpdate(e, id, options);
    mathint paid = e.msg.value == 0 ? lzEndpoint.fee : e.msg.value;
    assert lzEndpoint.sentCount() == sent0 + 1;
    assert lzEndpoint.sentEid == eid && lzEndpoint.sentReceiver == peer;
    assert lzEndpoint.sentMessage == encoded;
    assert to_mathint(lzEndpoint.sentValue) == paid && lzEndpoint.sentRefundTo == currentContract;
    assert to_mathint(nativeBalances[currentContract]) == balance0 + e.msg.value - paid + lzEndpoint.unused;
}

rule resendSendsTheOracleUpdateSatisfy(env e, uint256 id, bytes options) {
    uint256 sent0 = lzEndpoint.sentCount();
    resendRemoteUpdate(e, id, options);
    satisfy e.msg.value == 0 && lzEndpoint.fee != 0 && lzEndpoint.sentValue == lzEndpoint.fee
        && lzEndpoint.sentCount() == sent0 + 1;
}

/// A resend writes the caller and the time, and makes the update the last processed one of its type and market, also
/// when a newer one was processed since. The last registered id and every other update stay
/// (RiskStewardReceiver.sol:564 to :570)
rule resendRecordsCallerAndTime(
    env e, uint256 id, bytes options, uint256 other, bytes32 key2, address market2
) {
    // Scenario under test: a different update
    require other != id;
    bytes32 key = oracle.typeKeyOf(id);
    address market = marketOf(id);
    uint256 unlockTime0 = currentContract.updates[id].unlockTime;
    IRiskStewardReceiver.UpdateStatus status0 = statusOf(other);
    address executor0 = currentContract.updates[other].executor;
    uint256 executedAt0 = currentContract.updates[other].executedAt;
    uint256 registered0 = registeredFor(key2, market2);
    uint256 processed0 = processedFor(key2, market2);
    resendRemoteUpdate(e, id, options);
    assert isSent(id) && currentContract.updates[id].unlockTime == unlockTime0;
    assert currentContract.updates[id].executor == e.msg.sender;
    assert currentContract.updates[id].executedAt == e.block.timestamp;
    assert processedFor(key, market) == id;
    assert statusOf(other) == status0 && currentContract.updates[other].executor == executor0
        && currentContract.updates[other].executedAt == executedAt0;
    assert registeredFor(key2, market2) == registered0;
    assert key2 != key || market2 != market => processedFor(key2, market2) == processed0;
}

rule resendRecordsCallerAndTimeSatisfy(env e, uint256 id, bytes options) {
    bytes32 key = oracle.typeKeyOf(id);
    uint256 previous = processedFor(key, marketOf(id));
    resendRemoteUpdate(e, id, options);
    satisfy previous > id && processedFor(key, marketOf(id)) == id;
}

/// `lzSend` is public but works only for the receiver itself (RiskStewardReceiver.sol:466)
rule lzSendNeedsTheReceiverItself(
    env e, uint32 eid, RiskStewardReceiver.RiskParameterUpdate update, bytes options,
    RiskStewardReceiver.MessagingFee fee, address refundTo
) {
    lzSend@withrevert(e, eid, update, options, fee, refundTo);
    assert !lastReverted => e.msg.sender == currentContract;
}

rule lzSendNeedsTheReceiverItselfSatisfy(
    env e, uint32 eid, RiskStewardReceiver.RiskParameterUpdate update, bytes options,
    RiskStewardReceiver.MessagingFee fee, address refundTo
) {
    lzSend@withrevert(e, eid, update, options, fee, refundTo);
    bool ran = !lastReverted;
    satisfy ran && lzEndpoint.sentEid == eid && e.msg.value != 0;
}

/// Messages leave only through `processUpdate` and `resendRemoteUpdate`, one per call. View functions are filtered:
/// they change nothing
rule onlyProcessAndResendSend(env e, method f, calldataarg args) filtered { f -> !f.isView } {
    // Scope: the model's message counter does not wrap
    require lzEndpoint.sentCount() < max_uint256;
    uint256 sent0 = lzEndpoint.sentCount();
    f(e, args);
    uint256 sent1 = lzEndpoint.sentCount();
    assert sent1 == sent0 || sent1 == sent0 + 1;
    assert sent1 != sent0 => f.selector == sig:processUpdate(uint256).selector
        || f.selector == sig:resendRemoteUpdate(uint256, bytes).selector
        // `lzSend`, see `lzSendNeedsTheReceiverItself`
        || e.msg.sender == currentContract;
}

rule onlyProcessAndResendSendSatisfy(env e, uint256 id) {
    uint256 sent0 = lzEndpoint.sentCount();
    processUpdate(e, id);
    satisfy lzEndpoint.sentCount() == sent0 + 1;
}

/// Peers and the delegate change only through the owner's two setters
rule lzSettingsChangeOnlyByOwner(env e, method f, calldataarg args, uint32 eid) filtered {
    // `initialize` always reverts on a contract that is set up. Its effect is in RiskStewardReceiverConfig.spec
    f -> !f.isView && f.selector != sig:initialize(address, address).selector
} {
    // Scope: the contract is set up, behind a deployed proxy
    require currentContract._initialized == 1 && !currentContract._initializing;
    require nativeCodesize[currentContract] != 0;
    address owner0 = owner();
    bytes32 peer0 = peers(eid);
    address delegate0 = lzEndpoint.delegate;
    f(e, args);
    assert peers(eid) != peer0 => f.selector == sig:setPeer(uint32, bytes32).selector && e.msg.sender == owner0;
    assert lzEndpoint.delegate != delegate0
        => f.selector == sig:setDelegate(address).selector && e.msg.sender == owner0;
}

rule lzSettingsChangeOnlyByOwnerSatisfy(env e, uint32 eid, bytes32 peer) {
    bytes32 peer0 = peers(eid);
    address delegate0 = lzEndpoint.delegate;
    setPeer(e, eid, peer);
    satisfy peer != peer0 && peers(eid) == peer && delegate0 != 0 && lzEndpoint.delegate == delegate0;
}
