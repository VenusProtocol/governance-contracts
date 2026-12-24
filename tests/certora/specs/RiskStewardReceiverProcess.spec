import "./RiskStewardReceiverStewards.spec";

/*
 * RiskStewardReceiver `processUpdate` for an update of this chain: what it needs, when it must work, and what it
 * stores. Updates for another chain are in RiskStewardReceiverRemote.spec.
 *
 * Anyone may call it: the rule that says when it works has no condition on the caller.
 * `_sendRemoteUpdate` is replaced by a failing assert: the rules are about local updates only, and reaching it from one
 * of them fails the rule.
 */

methods {
    function RiskStewardReceiver._sendRemoteUpdate(
        RiskStewardReceiver.RiskParameterUpdate memory, bytes memory, uint256
    ) internal => sendsNothing();
}

function sendsNothing() {
    assert false, "a local update was sent to another chain";
}

/// Whether a registered update of the same type and market is still Pending and within its 2 days at `time`
definition blockedBy(uint256 existing, mathint time) returns bool =
    existing != 0 && isPending(existing) && !outlived(existing, time);

/// Whether `debounce` has passed since `last`, where 0 means nothing was processed yet
definition debounced(uint256 last, uint256 debounce, mathint time) returns bool =
    last == 0 || last + debounce <= time;

/// A local update goes through only when: not paused, the update exists and is new, its type is active, it is the
/// latest of its type and market, it is within its 2 days and still will be when it unlocks, the debounce has passed,
/// no other one is open, and the steward's safety check did not revert (RiskStewardReceiver.sol:273 to :291, :583,
/// :615)
rule localUpdateNeedsEveryCheck(env e, uint256 id) {
    // Scenario under test: an update of this chain
    require isLocal(id);
    bytes32 key = configuredFor(id);
    address market = marketOf(id);
    uint256 latest = oracle.latestFor(id);
    bool paused0 = paused();
    bool none0 = isNone(id);
    bool active0 = configActive(key);
    uint256 last = currentContract.updates[processedFor(key, market)].executedAt;
    bool blocked0 = blockedBy(registeredFor(key, market), e.block.timestamp);
    processUpdate@withrevert(e, id);
    bool ran = !lastReverted;
    assert ran => !paused0 && e.msg.value == 0;
    assert ran => inOracle(id) && none0 && active0;
    assert ran => latest == id;
    assert ran => !outlived(id, e.block.timestamp);
    assert ran => !outlived(id, e.block.timestamp + configTimelock(key));
    assert ran => debounced(last, configDebounce(key), e.block.timestamp);
    assert ran => !blocked0;
    assert ran => !steward.checkReverts && (steward.safe[id] => !steward.applyReverts);
}

/// The debounce ends in this very second, and the update expires in the second it unlocks
rule localUpdateNeedsEveryCheckSatisfy(env e, uint256 id) {
    // Scenario under test: an update of this chain
    require isLocal(id);
    bytes32 key = configuredFor(id);
    uint256 last = currentContract.updates[processedFor(key, marketOf(id))].executedAt;
    processUpdate@withrevert(e, id);
    bool ran = !lastReverted;
    satisfy ran && last != 0 && configDebounce(key) != 0
        && last + configDebounce(key) == to_mathint(e.block.timestamp)
        && configTimelock(key) != 0
        && oracle.stored[id].timestamp + LIFETIME() == e.block.timestamp + configTimelock(key);
}

/// When all of that holds, `processUpdate` works for any caller
rule localUpdateWorksWhenChecksPass(env e, uint256 id) {
    // Scenario under test: an update of this chain, every condition of `localUpdateNeedsEveryCheck` holds
    require isLocal(id);
    bytes32 key = configuredFor(id);
    address market = marketOf(id);
    uint256 existing = registeredFor(key, market);
    uint256 last = currentContract.updates[processedFor(key, market)].executedAt;
    assumeClock(e, id);
    assumeClock(e, existing);
    // Not paused, and the function takes no BNB
    require e.msg.value == 0 && !paused();
    // An unregistered update of an active type
    require inOracle(id) && isNone(id) && configActive(key);
    // The latest of its type and market
    require oracle.latestFor(id) == id;
    // Implies that the update is not expired now
    require !outlived(id, e.block.timestamp + configTimelock(key));
    require debounced(last, configDebounce(key), e.block.timestamp);
    require !blockedBy(existing, e.block.timestamp);
    require !steward.checkReverts && (steward.safe[id] => !steward.applyReverts);
    // The steward is a deployed contract
    require nativeCodesize[steward] != 0;
    // Only updates the oracle has are registered, see `registeredUpdatesExist` in RiskStewardReceiverStatus.spec
    require existing != 0 => inOracle(existing);
    processUpdate@withrevert(e, id);
    assert !lastReverted;
}

/// An open update of the same type and market has expired, and the new one goes through
rule localUpdateWorksWhenChecksPassSatisfy(env e, uint256 id) {
    // Scenario under test: an update of this chain
    require isLocal(id);
    bytes32 key = configuredFor(id);
    uint256 existing = registeredFor(key, marketOf(id));
    bool pending0 = existing != 0 && isPending(existing);
    processUpdate@withrevert(e, id);
    bool ran = !lastReverted;
    satisfy ran && pending0 && e.msg.sender != owner() && !whitelistedExecutors(e.msg.sender);
}

/// A safe local update is Executed at once: the caller is the executor, now is its unlock time and its time, and it is
/// the last registered and last processed one (RiskStewardReceiver.sol:284, :289)
rule safeLocalUpdateExecutesAtOnce(env e, uint256 id) {
    // Scenario under test: an update of this chain the steward calls safe
    require isLocal(id) && steward.safe[id];
    bytes32 key = configuredFor(id);
    address market = marketOf(id);
    // Scope: the model's counter does not wrap
    require steward.applyCount < max_uint256;
    uint256 count0 = steward.applyCount;
    uint256 otherCount0 = otherSteward.applyCount;
    processUpdate(e, id);
    assert isExecuted(id);
    assert currentContract.updates[id].updateId == id;
    assert currentContract.updates[id].unlockTime == e.block.timestamp;
    assert currentContract.updates[id].executor == e.msg.sender;
    assert currentContract.updates[id].executedAt == e.block.timestamp;
    assert registeredFor(key, market) == id && processedFor(key, market) == id;
    assert steward.applyCount == count0 + 1 && steward.appliedId == id && steward.appliedCaller == currentContract;
    assert otherSteward.applyCount == otherCount0;
}

rule safeLocalUpdateExecutesAtOnceSatisfy(env e, uint256 id) {
    // Scenario under test: an update of this chain
    require isLocal(id);
    bytes32 key = configuredFor(id);
    uint256 previous = processedFor(key, marketOf(id));
    processUpdate(e, id);
    satisfy steward.safe[id] && isExecuted(id) && previous != 0 && configTimelock(key) != 0;
}

/// Any other local update is Pending until now plus the timelock of its type. No steward is called to apply it, and the
/// last processed one stays (RiskStewardReceiver.sol:505 to :515)
rule otherLocalUpdateWaitsForTimelock(env e, uint256 id) {
    // Scenario under test: an update of this chain the steward does not call safe
    require isLocal(id) && !steward.safe[id];
    bytes32 key = configuredFor(id);
    address market = marketOf(id);
    uint256 processed0 = processedFor(key, market);
    uint256 count0 = steward.applyCount;
    uint256 otherCount0 = otherSteward.applyCount;
    processUpdate(e, id);
    assert isPending(id);
    assert currentContract.updates[id].updateId == id;
    assert to_mathint(currentContract.updates[id].unlockTime) == e.block.timestamp + configTimelock(key);
    assert currentContract.updates[id].executor == 0 && currentContract.updates[id].executedAt == 0;
    assert registeredFor(key, market) == id && processedFor(key, market) == processed0;
    assert steward.applyCount == count0 && otherSteward.applyCount == otherCount0;
}

rule otherLocalUpdateWaitsForTimelockSatisfy(env e, uint256 id) {
    // Scenario under test: an update of this chain
    require isLocal(id);
    bytes32 key = configuredFor(id);
    processUpdate(e, id);
    satisfy !steward.safe[id] && isPending(id) && configTimelock(key) == 86400
        && currentContract.updates[id].unlockTime == e.block.timestamp + 86400;
}

/// Processing a local update changes no other update, except that an open one of the same type and market past its
/// 2 days turns Expired. The last registered and processed ids of every other type and market stay
/// (RiskStewardReceiver.sol:595)
rule localUpdateChangesNothingElse(env e, uint256 id, uint256 other, bytes32 key2, address market2) {
    // Scenario under test: an update of this chain, and a different update
    require isLocal(id) && other != id;
    bytes32 key = oracle.typeKeyOf(id);
    address market = marketOf(id);
    uint256 existing = registeredFor(key, market);
    IRiskStewardReceiver.UpdateStatus status0 = statusOf(other);
    bool pending0 = isPending(other);
    uint256 storedId0 = currentContract.updates[other].updateId;
    uint256 unlockTime0 = currentContract.updates[other].unlockTime;
    address executor0 = currentContract.updates[other].executor;
    uint256 executedAt0 = currentContract.updates[other].executedAt;
    uint256 registered0 = registeredFor(key2, market2);
    uint256 processed0 = processedFor(key2, market2);
    processUpdate(e, id);
    bool turnsExpired = other != 0 && other == existing && pending0;
    assert turnsExpired => isExpired(other) && outlived(other, e.block.timestamp);
    assert !turnsExpired => statusOf(other) == status0;
    assert currentContract.updates[other].updateId == storedId0;
    assert currentContract.updates[other].unlockTime == unlockTime0;
    assert currentContract.updates[other].executor == executor0;
    assert currentContract.updates[other].executedAt == executedAt0;
    assert key2 != key || market2 != market
        => registeredFor(key2, market2) == registered0 && processedFor(key2, market2) == processed0;
}

/// The same type has an update registered for another market, which stays the last one there
rule localUpdateChangesNothingElseSatisfy(env e, uint256 id, uint256 other) {
    // Scenario under test: an update of this chain
    require isLocal(id);
    bytes32 key = oracle.typeKeyOf(id);
    bool pending0 = isPending(other);
    processUpdate(e, id);
    satisfy pending0 && isPending(other) && marketOf(other) != marketOf(id) && other != 0
        && registeredFor(key, marketOf(other)) == other && registeredFor(key, marketOf(id)) == id;
}

/// A registered update is still within its 2 days at the second it unlocks, and it can be executed in that second as
/// long as its type stays active (RiskStewardReceiver.sol:648, :694, :718)
rule registeredUpdateIsValidWhenItUnlocks(env e1, env e2, uint256 id) {
    // Scenario under test: an update of this chain that has to wait, seen at the second it unlocks
    require isLocal(id) && !steward.safe[id];
    bytes32 key = configuredFor(id);
    processUpdate(e1, id);
    // The second it unlocks
    require e2.block.timestamp == currentContract.updates[id].unlockTime && e2.msg.value == 0;
    assert !outlived(id, e2.block.timestamp);
    bool executable = isUpdateExecutable@withrevert(e2, id);
    assert !lastReverted && executable;
}

rule registeredUpdateIsValidWhenItUnlocksSatisfy(env e1, env e2, uint256 id) {
    // Scenario under test: an update of this chain
    require isLocal(id);
    bytes32 key = configuredFor(id);
    processUpdate(e1, id);
    bool executable = isUpdateExecutable(e2, id);
    satisfy executable && isPending(id) && e2.block.timestamp > e1.block.timestamp
        && e2.block.timestamp == currentContract.updates[id].unlockTime;
}
