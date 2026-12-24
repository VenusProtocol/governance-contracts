import "./RiskStewardReceiverStewards.spec";

/*
 * RiskStewardReceiver: executing and rejecting a registered update. Both are for whitelisted executors and both work
 * while the contract is paused. Execution goes to the steward in the config at that time, which may be a newer one
 * than at registration. It does not look again at the debounce, the steward's safety check, or whether a newer update
 * exists.
 */

/// Executing needs a whitelisted caller, a Pending update of an active type, within its 2 days and past its unlock time
/// (RiskStewardReceiver.sol:306, :673 to :696)
rule executeNeedsEveryCheck(env e, uint256 id) {
    bytes32 key = configuredFor(id);
    bool executor0 = whitelistedExecutors(e.msg.sender);
    bool pending0 = isPending(id);
    bool active0 = configActive(key);
    uint256 unlockTime0 = currentContract.updates[id].unlockTime;
    executeRegisteredUpdate@withrevert(e, id);
    bool ran = !lastReverted;
    assert ran => executor0 && e.msg.value == 0;
    assert ran => inOracle(id) && pending0 && active0;
    assert ran => !outlived(id, e.block.timestamp);
    assert ran => e.block.timestamp >= unlockTime0;
    assert ran => !steward.applyReverts;
}

/// Executed in the last second of its 2 days
rule executeNeedsEveryCheckSatisfy(env e, uint256 id) {
    uint256 unlockTime0 = currentContract.updates[id].unlockTime;
    executeRegisteredUpdate@withrevert(e, id);
    bool ran = !lastReverted;
    satisfy ran && unlockTime0 != 0 && unlockTime0 < e.block.timestamp
        && oracle.stored[id].timestamp + LIFETIME() == to_mathint(e.block.timestamp);
}

/// When all of that holds, executing works. The pause, the debounce, the safety check and a newer update do not matter
rule executeWorksWhenChecksPass(env e, uint256 id) {
    // Scenario under test: every condition of `executeNeedsEveryCheck` holds
    bytes32 key = configuredFor(id);
    assumeClock(e, id);
    // A whitelisted caller, who sends no BNB
    require whitelistedExecutors(e.msg.sender) && e.msg.value == 0;
    // A Pending update of an active type
    require inOracle(id) && isPending(id) && configActive(key);
    // Within its 2 days and past its unlock time
    require !outlived(id, e.block.timestamp) && e.block.timestamp >= currentContract.updates[id].unlockTime;
    // The steward is a deployed contract that accepts the update
    require !steward.applyReverts && nativeCodesize[steward] != 0;
    executeRegisteredUpdate@withrevert(e, id);
    assert !lastReverted;
}

/// Executed at the second it unlocks, while paused, with a newer update published and the debounce not passed
rule executeWorksWhenChecksPassSatisfy(env e, uint256 id) {
    bytes32 key = configuredFor(id);
    uint256 latest = oracle.latestFor(id);
    uint256 last = currentContract.updates[processedFor(key, marketOf(id))].executedAt;
    uint256 unlockTime0 = currentContract.updates[id].unlockTime;
    executeRegisteredUpdate@withrevert(e, id);
    bool ran = !lastReverted;
    satisfy ran && paused() && latest > id && unlockTime0 == e.block.timestamp
        && last != 0 && last + configDebounce(key) > to_mathint(e.block.timestamp);
}

/// Executing marks the update Executed by this caller now, makes it the last processed one, and hands it once to the
/// steward of its type and to no other steward. Its unlock time and the last registered id stay
/// (RiskStewardReceiver.sol:527 to :537)
rule executeRecordsAndApplies(env e, uint256 id) {
    bytes32 key = configuredFor(id);
    address market = marketOf(id);
    // Scope: the model's counter does not wrap
    require steward.applyCount < max_uint256;
    uint256 count0 = steward.applyCount;
    uint256 otherCount0 = otherSteward.applyCount;
    uint256 registered0 = registeredFor(key, market);
    uint256 unlockTime0 = currentContract.updates[id].unlockTime;
    executeRegisteredUpdate(e, id);
    assert isExecuted(id);
    assert currentContract.updates[id].executor == e.msg.sender;
    assert currentContract.updates[id].executedAt == e.block.timestamp;
    assert currentContract.updates[id].unlockTime == unlockTime0;
    assert processedFor(key, market) == id && registeredFor(key, market) == registered0;
    assert steward.applyCount == count0 + 1 && steward.appliedId == id && steward.appliedCaller == currentContract;
    assert otherSteward.applyCount == otherCount0;
}

rule executeRecordsAndAppliesSatisfy(env e, uint256 id) {
    bytes32 key = configuredFor(id);
    uint256 previous = processedFor(key, marketOf(id));
    executeRegisteredUpdate(e, id);
    satisfy previous != 0 && previous != id && steward.appliedId == id && isExecuted(id);
}

/// Whether the steward was called to apply an update, and whether the receiver wrote its records after that call
persistent ghost bool stewardCalledG;
persistent ghost bool wroteAfterStewardG;

hook CALL(uint g, address target, uint amount, uint argsOffset, uint argsLength, uint retOffset, uint retLength)
    uint rc
{
    if (executingContract == currentContract && target == steward && rc != 0) {
        stewardCalledG = true;
    }
}

hook Sstore currentContract.updates[KEY uint256 id].status IRiskStewardReceiver.UpdateStatus value {
    wroteAfterStewardG = wroteAfterStewardG || stewardCalledG;
}

hook Sstore currentContract.updates[KEY uint256 id].executor address value {
    wroteAfterStewardG = wroteAfterStewardG || stewardCalledG;
}

hook Sstore currentContract.updates[KEY uint256 id].executedAt uint256 value {
    wroteAfterStewardG = wroteAfterStewardG || stewardCalledG;
}

hook Sstore currentContract.lastProcessedUpdate[KEY bytes32 key][KEY address market] uint256 value {
    wroteAfterStewardG = wroteAfterStewardG || stewardCalledG;
}

/// The receiver writes everything it records before it calls the steward, at registration and at execution, so a
/// steward that called back would find the update Executed (RiskStewardReceiver.sol:532 to :535 before :537)
rule recordsAreWrittenBeforeStewardCall(env e, uint256 id, bool process) {
    // Start of the recording
    require !stewardCalledG && !wroteAfterStewardG;
    configuredFor(id);
    if (process) {
        processUpdate(e, id);
    } else {
        executeRegisteredUpdate(e, id);
    }
    assert !wroteAfterStewardG;
}

rule recordsAreWrittenBeforeStewardCallSatisfy(env e, uint256 id) {
    // Start of the recording
    require !stewardCalledG && !wroteAfterStewardG;
    configuredFor(id);
    executeRegisteredUpdate(e, id);
    satisfy stewardCalledG && isExecuted(id);
}

/// Executing changes no other update, and no last processed or registered id of another type or market
rule executeChangesNothingElse(env e, uint256 id, uint256 other, bytes32 key2, address market2) {
    // Scenario under test: a different update
    require other != id;
    bytes32 key = oracle.typeKeyOf(id);
    IRiskStewardReceiver.UpdateStatus status0 = statusOf(other);
    uint256 storedId0 = currentContract.updates[other].updateId;
    uint256 unlockTime0 = currentContract.updates[other].unlockTime;
    address executor0 = currentContract.updates[other].executor;
    uint256 executedAt0 = currentContract.updates[other].executedAt;
    uint256 registered0 = registeredFor(key2, market2);
    uint256 processed0 = processedFor(key2, market2);
    executeRegisteredUpdate(e, id);
    assert statusOf(other) == status0;
    assert currentContract.updates[other].updateId == storedId0;
    assert currentContract.updates[other].unlockTime == unlockTime0;
    assert currentContract.updates[other].executor == executor0;
    assert currentContract.updates[other].executedAt == executedAt0;
    assert registeredFor(key2, market2) == registered0;
    assert key2 != key || market2 != marketOf(id) => processedFor(key2, market2) == processed0;
}

rule executeChangesNothingElseSatisfy(env e, uint256 id, uint256 other) {
    bytes32 key = oracle.typeKeyOf(id);
    uint256 processed0 = processedFor(key, marketOf(other));
    executeRegisteredUpdate(e, id);
    satisfy other != id && isPending(other) && marketOf(other) != marketOf(id)
        && processed0 != 0 && processedFor(key, marketOf(other)) == processed0;
}

/// `isUpdateExecutable` says yes exactly when a whitelisted executor can execute the update, as far as this contract
/// decides it (RiskStewardReceiver.sol:704 to :723)
rule executableAnswerMatchesExecute(env e, uint256 id) {
    bytes32 key = configuredFor(id);
    // Scenario under test: a whitelisted caller, and a deployed steward that accepts the update
    require whitelistedExecutors(e.msg.sender) && e.msg.value == 0;
    require !steward.applyReverts && nativeCodesize[steward] != 0;
    assumeClock(e, id);
    // Only updates the oracle has are registered, see `registeredUpdatesExist` in RiskStewardReceiverStatus.spec
    require isPending(id) => inOracle(id);
    bool executable = isUpdateExecutable@withrevert(e, id);
    assert !lastReverted;
    executeRegisteredUpdate@withrevert(e, id);
    assert executable <=> !lastReverted;
}

/// The answer is no one second before the update unlocks
rule executableAnswerMatchesExecuteSatisfy(env e, uint256 id) {
    bytes32 key = configuredFor(id);
    bool executable = isUpdateExecutable(e, id);
    satisfy !executable && isPending(id) && configActive(key) && !outlived(id, e.block.timestamp)
        && currentContract.updates[id].unlockTime == e.block.timestamp + 1;
}

/// Rejecting works exactly for a whitelisted caller and a Pending update, paused or not, expired or not, and whatever
/// the config says (RiskStewardReceiver.sol:322 to :327)
rule rejectWorksOnlyForExecutorsOnPending(env e, uint256 id) {
    bool allowed = whitelistedExecutors(e.msg.sender) && isPending(id) && e.msg.value == 0;
    rejectUpdate@withrevert(e, id);
    assert !lastReverted <=> allowed;
}

/// A paused contract, an inactive type and an expired update
rule rejectWorksOnlyForExecutorsOnPendingSatisfy(env e, uint256 id) {
    bytes32 key = oracle.typeKeyOf(id);
    rejectUpdate@withrevert(e, id);
    bool ran = !lastReverted;
    satisfy ran && paused() && !configActive(key) && outlived(id, e.block.timestamp);
}

/// Rejecting changes the status of this update to Rejected and nothing else (RiskStewardReceiver.sol:329)
rule rejectChangesOnlyTheStatus(env e, uint256 id, uint256 any, bytes32 key2, address market2) {
    IRiskStewardReceiver.UpdateStatus status0 = statusOf(any);
    uint256 storedId0 = currentContract.updates[any].updateId;
    uint256 unlockTime0 = currentContract.updates[any].unlockTime;
    address executor0 = currentContract.updates[any].executor;
    uint256 executedAt0 = currentContract.updates[any].executedAt;
    uint256 registered0 = registeredFor(key2, market2);
    uint256 processed0 = processedFor(key2, market2);
    uint256 count0 = steward.applyCount;
    rejectUpdate(e, id);
    assert isRejected(id);
    assert any != id => statusOf(any) == status0;
    assert currentContract.updates[any].updateId == storedId0;
    assert currentContract.updates[any].unlockTime == unlockTime0;
    assert currentContract.updates[any].executor == executor0;
    assert currentContract.updates[any].executedAt == executedAt0;
    assert registeredFor(key2, market2) == registered0 && processedFor(key2, market2) == processed0;
    assert steward.applyCount == count0;
}

rule rejectChangesOnlyTheStatusSatisfy(env e, uint256 id, uint256 other) {
    rejectUpdate(e, id);
    satisfy other != id && isPending(other) && isRejected(id) && currentContract.updates[id].unlockTime != 0;
}
