import "./RiskStewardReceiverStewards.spec";

/*
 * RiskStewardReceiver: the life of one update. Which status can follow which, through which function, what of the
 * stored record can still change, and how often a steward can receive it.
 *
 * The rules look at one call from any state, so they hold over any number of calls. View functions are filtered: they
 * change nothing.
 */

/// A status only moves forward: None to Pending, Executed or sent, and Pending to Executed, Rejected or Expired. Each
/// move has its own function (RiskStewardReceiver.sol:329, :510, :532, :565, :595)
rule statusOnlyMovesForward(env e, method f, calldataarg args, uint256 id) filtered { f -> !f.isView } {
    bool none0 = isNone(id);
    bool pending0 = isPending(id);
    IRiskStewardReceiver.UpdateStatus status0 = statusOf(id);
    f(e, args);
    bool changed = statusOf(id) != status0;
    assert changed => none0 || pending0;
    assert changed && none0 => (isPending(id) || isExecuted(id) || isSent(id))
        && f.selector == sig:processUpdate(uint256).selector;
    assert changed && pending0 => isExecuted(id) || isRejected(id) || isExpired(id);
    assert changed && pending0 && isExecuted(id) => f.selector == sig:executeRegisteredUpdate(uint256).selector;
    assert changed && pending0 && isRejected(id) => f.selector == sig:rejectUpdate(uint256).selector;
    assert changed && pending0 && isExpired(id) => f.selector == sig:processUpdate(uint256).selector;
}

/// A registered update is executed
rule statusOnlyMovesForwardSatisfy(env e, uint256 id) {
    bool pending0 = isPending(id);
    executeRegisteredUpdate(e, id);
    satisfy pending0 && isExecuted(id);
}

/// Once registered, the stored id and unlock time never change. The executor and time of an Executed, Rejected or
/// Expired update never change either. Those of a sent update change only in a resend, to the caller and the time of
/// the resend (RiskStewardReceiver.sol:533, :534, :566, :567)
rule recordOfRegisteredUpdateIsKept(env e, method f, calldataarg args, uint256 id) filtered { f -> !f.isView } {
    // Scenario under test: the update was registered before this call
    require !isNone(id);
    bool closed0 = isExecuted(id) || isRejected(id) || isExpired(id);
    bool sent0 = isSent(id);
    uint256 storedId0 = currentContract.updates[id].updateId;
    uint256 unlockTime0 = currentContract.updates[id].unlockTime;
    address executor0 = currentContract.updates[id].executor;
    uint256 executedAt0 = currentContract.updates[id].executedAt;
    f(e, args);
    address executor1 = currentContract.updates[id].executor;
    uint256 executedAt1 = currentContract.updates[id].executedAt;
    bool changed = executor1 != executor0 || executedAt1 != executedAt0;
    assert currentContract.updates[id].updateId == storedId0;
    assert currentContract.updates[id].unlockTime == unlockTime0;
    assert closed0 => !changed;
    assert sent0 && changed => f.selector == sig:resendRemoteUpdate(uint256, bytes).selector
        && executor1 == e.msg.sender && executedAt1 == e.block.timestamp;
}

/// A resend by another executor at a later time
rule recordOfRegisteredUpdateIsKeptSatisfy(env e, uint256 id, bytes options) {
    address executor0 = currentContract.updates[id].executor;
    uint256 executedAt0 = currentContract.updates[id].executedAt;
    resendRemoteUpdate(e, id, options);
    satisfy executor0 != e.msg.sender && currentContract.updates[id].executor == e.msg.sender
        && executedAt0 != 0 && currentContract.updates[id].executedAt > executedAt0;
}

/// What a record holds in each status: nothing before registration, the update's own id after it, and an executor and
/// time only once executed or sent (RiskStewardReceiver.sol:507)
invariant recordMatchesStatus(uint256 id)
    (isNone(id) => currentContract.updates[id].updateId == 0 && currentContract.updates[id].unlockTime == 0)
        && (!isNone(id) => currentContract.updates[id].updateId == id)
        && (!isExecuted(id) && !isSent(id)
            => currentContract.updates[id].executor == 0 && currentContract.updates[id].executedAt == 0)
    filtered { f -> !f.isView }

rule recordMatchesStatusSatisfy(env e, uint256 id) {
    // The state before any registration of this update, see `recordMatchesStatus`
    require isNone(id) && currentContract.updates[id].updateId == 0;
    processUpdate(e, id);
    satisfy isPending(id) && currentContract.updates[id].updateId == id
        && currentContract.updates[id].unlockTime > e.block.timestamp;
}

/// Only updates the oracle has are ever registered. The oracle never removes one, its counter only rises
invariant registeredUpdatesExist(uint256 id)
    !isNone(id) => inOracle(id)
    filtered { f -> !f.isView }

rule registeredUpdatesExistSatisfy(env e, uint256 id) {
    bool none0 = isNone(id);
    processUpdate(e, id);
    satisfy none0 && !isNone(id) && id == oracle.updateCounter && id > 1;
}

/// An update for another chain is only ever sent, never Pending or Executed here, and only such an update is sent
/// (RiskStewardReceiver.sol:276, :286)
invariant statusMatchesChain(uint256 id)
    (isPending(id) || isExecuted(id) || isRejected(id) || isExpired(id) => isLocal(id)) && (isSent(id) => !isLocal(id))
    filtered { f -> !f.isView }

rule statusMatchesChainSatisfy(env e, uint256 id) {
    bool none0 = isNone(id);
    processUpdate(e, id);
    satisfy none0 && isSent(id) && oracle.stored[id].destLzEid != 0 && LAYER_ZERO_EID() != 0;
}

/// The last registered update of a type and market is a registered update of that type and market
/// (RiskStewardReceiver.sol:515)
invariant lastRegisteredMatchesTypeAndMarket(bytes32 key, address market)
    registeredFor(key, market) != 0 => !isNone(registeredFor(key, market))
        && oracle.typeKeyOf(registeredFor(key, market)) == key && marketOf(registeredFor(key, market)) == market
    filtered { f -> !f.isView }

rule lastRegisteredMatchesTypeAndMarketSatisfy(env e, uint256 id) {
    bytes32 key = oracle.typeKeyOf(id);
    uint256 previous = registeredFor(key, marketOf(id));
    processUpdate(e, id);
    satisfy previous != 0 && previous != id && registeredFor(key, marketOf(id)) == id;
}

/// The last processed update of a type and market is an executed or sent update of that type and market
/// (RiskStewardReceiver.sol:535, :570)
invariant lastProcessedMatchesTypeAndMarket(bytes32 key, address market)
    processedFor(key, market) != 0
        => (isExecuted(processedFor(key, market)) || isSent(processedFor(key, market)))
            && oracle.typeKeyOf(processedFor(key, market)) == key && marketOf(processedFor(key, market)) == market
    filtered { f -> !f.isView }

rule lastProcessedMatchesTypeAndMarketSatisfy(env e, uint256 id) {
    bytes32 key = oracle.typeKeyOf(id);
    uint256 previous = processedFor(key, marketOf(id));
    executeRegisteredUpdate(e, id);
    satisfy previous != 0 && previous != id && processedFor(key, marketOf(id)) == id;
}

/// An update turns Expired only while an update with a higher id, of the same type and market, is processed, and only
/// after its own 2 days (RiskStewardReceiver.sol:583 to :598)
rule expiredOnlyByNewerUpdate(env e, uint256 newId, uint256 id) {
    bytes32 key = oracle.typeKeyOf(newId);
    address market = marketOf(newId);
    requireInvariant lastRegisteredMatchesTypeAndMarket(key, market);
    // The oracle's latest update for a type and market has the highest id of that type and market (RiskOracle.sol,
    // `_publishUpdate`: ids only rise and each publish becomes the latest)
    require oracle.typeKeyOf(id) == key && marketOf(id) == market => id <= oracle.latestFor(newId);
    bool expired0 = isExpired(id);
    processUpdate(e, newId);
    bool turned = !expired0 && isExpired(id);
    assert turned => newId > id && oracle.typeKeyOf(id) == key && marketOf(id) == market;
    assert turned => outlived(id, e.block.timestamp);
}

rule expiredOnlyByNewerUpdateSatisfy(env e, uint256 newId, uint256 id) {
    bool pending0 = isPending(id);
    processUpdate(e, newId);
    satisfy pending0 && isExpired(id) && isPending(newId);
}

/// A steward receives an update at most once per call, and only in a call that turns this update from None or Pending
/// to Executed. Executed is final, so no update reaches a steward twice (RiskStewardReceiver.sol:532, :537)
rule stewardReceivesAnUpdateOnce(env e, method f, calldataarg args, uint256 id) filtered { f -> !f.isView } {
    bool open0 = isNone(id) || isPending(id);
    uint256 count0 = steward.applyCount;
    uint256 otherCount0 = otherSteward.applyCount;
    // Scope: the models' counters do not wrap
    require count0 < max_uint256 && otherCount0 < max_uint256;
    f(e, args);
    mathint received = steward.applyCount - count0;
    mathint otherReceived = otherSteward.applyCount - otherCount0;
    assert received >= 0 && otherReceived >= 0 && received + otherReceived <= 1;
    assert received == 1 && steward.appliedId == id => open0 && isExecuted(id);
    assert otherReceived == 1 && otherSteward.appliedId == id => open0 && isExecuted(id);
}

/// A safe update reaches the steward in the call that registers it
rule stewardReceivesAnUpdateOnceSatisfy(env e, uint256 id) {
    bool none0 = isNone(id);
    uint256 count0 = steward.applyCount;
    processUpdate(e, id);
    satisfy none0 && isExecuted(id) && steward.appliedId == id && steward.applyCount == count0 + 1;
}

/// The time the debounce of a type and market counts from never moves back, also when a resend makes an older update
/// the last processed one: a resend restarts the debounce (RiskStewardReceiver.sol:567, :570)
rule debounceClockNeverMovesBack(env e, method f, calldataarg args, bytes32 key, address market)
    filtered { f -> !f.isView }
{
    uint256 clock0 = currentContract.updates[processedFor(key, market)].executedAt;
    // Every stored time is the time of an earlier call (RiskStewardReceiver.sol:534, :567)
    require clock0 <= e.block.timestamp;
    requireInvariant lastProcessedMatchesTypeAndMarket(key, market);
    // Update 0 does not exist in the oracle, so it has no record
    requireInvariant registeredUpdatesExist(0);
    requireInvariant recordMatchesStatus(0);
    f(e, args);
    assert currentContract.updates[processedFor(key, market)].executedAt >= clock0;
}

/// A resend puts an older update back as the last processed one
rule debounceClockNeverMovesBackSatisfy(env e, uint256 id, bytes options) {
    bytes32 key = oracle.typeKeyOf(id);
    address market = marketOf(id);
    uint256 previous = processedFor(key, market);
    uint256 clock0 = currentContract.updates[previous].executedAt;
    resendRemoteUpdate(e, id, options);
    satisfy previous > id && processedFor(key, market) == id && clock0 != 0
        && currentContract.updates[id].executedAt > clock0;
}
