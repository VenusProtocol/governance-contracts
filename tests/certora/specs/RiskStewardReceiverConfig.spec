import "./RiskStewardReceiverBase.spec";
import "./RiskStewardOwnership.spec";

using LzEndpointV2Model as lzEndpoint;

/*
 * RiskStewardReceiver: settings, who can change them, ownership and the contract's BNB.
 *
 * Each gated function must ask the Access Control Manager with its exact signature string.
 * Limit: update type names of at most 1024 bytes (`hashing_length_bound` in the conf). The contract takes at most 64 in
 * a config.
 */

methods {
    // The owner in `sweepNative`: only its answer matters here, see RiskStewardReceiverBase.spec
    unresolved external in _._ => DISPATCH(use_fallback=true) [] default NONDET;
}

use rule ownerChangesOnlyByAccept;
use rule ownerChangesOnlyByAcceptSatisfy;
use rule acceptWorksOnlyForPendingOwner;
use rule acceptWorksOnlyForPendingOwnerSatisfy;
use rule pendingOwnerChangesOnlyByOwner;
use rule pendingOwnerChangesOnlyByOwnerSatisfy;
use rule transferOwnershipStoresPendingOwner;
use rule transferOwnershipStoresPendingOwnerSatisfy;
use rule renounceAlwaysReverts;
use rule renounceAlwaysRevertsSatisfy;
use rule accessManagerChangesOnlyByOwner;
use rule accessManagerChangesOnlyByOwnerSatisfy;

/// BNB the receiver sends in a call: number of transfers, and target, amount and success of the last one
persistent ghost mathint transfersG;
persistent ghost address transferToG;
persistent ghost mathint transferAmountG;
persistent ghost bool transferWorkedG;

hook CALL(uint g, address target, uint amount, uint argsOffset, uint argsLength, uint retOffset, uint retLength)
    uint rc
{
    if (executingContract == currentContract && amount != 0) {
        transfersG = transfersG + 1;
        transferToG = target;
        transferAmountG = amount;
        transferWorkedG = rc != 0;
    }
}

// ---------------------------------------------------------------- pause and executors

/// `setPaused` works exactly for an allowed caller and a new value, and stores that value
/// (RiskStewardReceiver.sol:149 to :155)
rule setPausedStoresGivenValue(env e, bool value) {
    bool allowed = aclAllows(e.msg.sender, "setPaused(bool)");
    bool paused0 = paused();
    setPaused@withrevert(e, value);
    bool ran = !lastReverted;
    assert ran <=> allowed && value != paused0 && e.msg.value == 0;
    assert ran => paused() == value;
}

rule setPausedStoresGivenValueSatisfy(env e) {
    bool paused0 = paused();
    setPaused@withrevert(e, false);
    bool ran = !lastReverted;
    satisfy ran && paused0 && !paused();
}

/// `setWhitelistedExecutor` works exactly for an allowed caller, a nonzero executor and a new value. It changes this
/// executor only (RiskStewardReceiver.sol:249 to :258)
rule setWhitelistedExecutorStoresGivenValue(env e, address executor, bool approved, address other) {
    bool allowed = aclAllows(e.msg.sender, "setWhitelistedExecutor(address,bool)");
    bool approved0 = whitelistedExecutors(executor);
    bool other0 = whitelistedExecutors(other);
    setWhitelistedExecutor@withrevert(e, executor, approved);
    bool ran = !lastReverted;
    assert ran <=> allowed && executor != 0 && approved != approved0 && e.msg.value == 0;
    assert ran => whitelistedExecutors(executor) == approved;
    assert other != executor => whitelistedExecutors(other) == other0;
}

rule setWhitelistedExecutorStoresGivenValueSatisfy(env e, address executor, address other) {
    bool approved0 = whitelistedExecutors(executor);
    setWhitelistedExecutor@withrevert(e, executor, false);
    bool ran = !lastReverted;
    satisfy ran && approved0 && !whitelistedExecutors(executor) && other != executor
        && whitelistedExecutors(other);
}

/// The pause flag and the executor list change only through their own setters. View functions are filtered: they change
/// nothing
rule pauseAndExecutorsChangeOnlyBySetters(env e, method f, calldataarg args, address executor)
    filtered { f -> !f.isView }
{
    bool paused0 = paused();
    bool approved0 = whitelistedExecutors(executor);
    f(e, args);
    assert paused() != paused0 => f.selector == sig:setPaused(bool).selector;
    assert whitelistedExecutors(executor) != approved0
        => f.selector == sig:setWhitelistedExecutor(address, bool).selector;
}

rule pauseAndExecutorsChangeOnlyBySettersSatisfy(env e, uint256 id, address executor) {
    processUpdate(e, id);
    satisfy !paused() && whitelistedExecutors(executor) && executor != e.msg.sender;
}

// ---------------------------------------------------------------- config of an update type

/// `setRiskParameterConfig` works exactly for an allowed caller, a nonzero steward, a name of 1 to 64 bytes, a nonzero
/// debounce and a timelock below 2 days (RiskStewardReceiver.sol:171 to :188)
rule setConfigNeedsValidValues(
    env e, string updateType, address riskSteward, uint256 debounce, uint256 timelock
) {
    bool allowed = aclAllows(e.msg.sender, "setRiskParameterConfig(string,address,uint256,uint256)");
    setRiskParameterConfig@withrevert(e, updateType, riskSteward, debounce, timelock);
    assert !lastReverted <=> allowed && riskSteward != 0 && updateType.length >= 1 && updateType.length <= 64
        && debounce != 0 && timelock < 172800 && e.msg.value == 0;
}

/// The longest name, the smallest debounce and the longest timelock
rule setConfigNeedsValidValuesSatisfy(
    env e, string updateType, address riskSteward, uint256 debounce, uint256 timelock
) {
    setRiskParameterConfig@withrevert(e, updateType, riskSteward, debounce, timelock);
    bool ran = !lastReverted;
    satisfy ran && updateType.length == 64 && debounce == 1 && timelock == 172799;
}

/// `setRiskParameterConfig` stores exactly the given values for this type and switches it on. Every other type keeps
/// its config (RiskStewardReceiver.sol:190 to :198)
rule setConfigStoresGivenValues(
    env e, string updateType, address riskSteward, uint256 debounce, uint256 timelock, bytes32 other
) {
    bytes32 key = oracle.hashOf(updateType);
    bool active0 = configActive(other);
    address steward0 = configSteward(other);
    uint256 debounce0 = configDebounce(other);
    uint256 timelock0 = configTimelock(other);
    setRiskParameterConfig(e, updateType, riskSteward, debounce, timelock);
    assert configActive(key) && configSteward(key) == riskSteward;
    assert configDebounce(key) == debounce && configTimelock(key) == timelock;
    assert other != key => configActive(other) == active0 && configSteward(other) == steward0
        && configDebounce(other) == debounce0 && configTimelock(other) == timelock0;
}

/// A type that was switched off gets a new steward
rule setConfigStoresGivenValuesSatisfy(
    env e, string updateType, address riskSteward, uint256 debounce, uint256 timelock, bytes32 other
) {
    bytes32 key = oracle.hashOf(updateType);
    bool active0 = configActive(key);
    address steward0 = configSteward(key);
    setRiskParameterConfig(e, updateType, riskSteward, debounce, timelock);
    satisfy !active0 && steward0 != 0 && steward0 != riskSteward && configActive(key)
        && other != key && configActive(other);
}

/// `setConfigActive` works exactly for an allowed caller, a type that has a steward, and a new value. It changes only
/// the flag of this type (RiskStewardReceiver.sol:223 to :236)
rule setConfigActiveStoresGivenValue(env e, string updateType, bool active, bytes32 any) {
    bool allowed = aclAllows(e.msg.sender, "setConfigActive(string,bool)");
    bytes32 key = oracle.hashOf(updateType);
    bool keyActive0 = configActive(key);
    bool active0 = configActive(any);
    address steward0 = configSteward(any);
    uint256 debounce0 = configDebounce(any);
    uint256 timelock0 = configTimelock(any);
    bool hasSteward = configSteward(key) != 0;
    setConfigActive@withrevert(e, updateType, active);
    bool ran = !lastReverted;
    assert ran <=> allowed && hasSteward && active != keyActive0 && e.msg.value == 0;
    assert ran => configActive(key) == active;
    assert any != key => configActive(any) == active0;
    assert configSteward(any) == steward0 && configDebounce(any) == debounce0 && configTimelock(any) == timelock0;
}

rule setConfigActiveStoresGivenValueSatisfy(env e, string updateType, bytes32 other) {
    bytes32 key = oracle.hashOf(updateType);
    setConfigActive@withrevert(e, updateType, false);
    bool ran = !lastReverted;
    satisfy ran && !configActive(key) && configSteward(key) != 0 && other != key && configActive(other);
}

/// The config of a type changes only through these two setters. View functions are filtered: they change nothing
rule configChangesOnlyBySetters(env e, method f, calldataarg args, bytes32 key) filtered { f -> !f.isView } {
    bool active0 = configActive(key);
    address steward0 = configSteward(key);
    uint256 debounce0 = configDebounce(key);
    uint256 timelock0 = configTimelock(key);
    f(e, args);
    bool changed = configSteward(key) != steward0 || configDebounce(key) != debounce0
        || configTimelock(key) != timelock0;
    assert changed => f.selector == sig:setRiskParameterConfig(string, address, uint256, uint256).selector;
    assert configActive(key) != active0
        => f.selector == sig:setRiskParameterConfig(string, address, uint256, uint256).selector
            || f.selector == sig:setConfigActive(string, bool).selector;
}

rule configChangesOnlyBySettersSatisfy(env e, uint256 id) {
    bytes32 key = oracle.typeKeyOf(id);
    processUpdate(e, id);
    satisfy configActive(key) && configSteward(key) != 0 && configTimelock(key) != 0;
}

/// Every type with a steward has a nonzero debounce and a timelock below 2 days, and only such a type can be active
/// (RiskStewardReceiver.sol:183, :186, :227)
invariant configuredTypeHasDelays(bytes32 key)
    (configSteward(key) != 0 => configDebounce(key) != 0 && configTimelock(key) < 172800)
        && (configActive(key) => configSteward(key) != 0)
    filtered { f -> !f.isView }

rule configuredTypeHasDelaysSatisfy(
    env e, string updateType, address riskSteward, uint256 debounce, uint256 timelock
) {
    bytes32 key = oracle.hashOf(updateType);
    // The state before the first config of this type
    require configSteward(key) == 0 && !configActive(key);
    setRiskParameterConfig(e, updateType, riskSteward, debounce, timelock);
    satisfy configActive(key) && configDebounce(key) == 86400 && configTimelock(key) == 21600;
}

/// The getters that take a type name return what is stored under the hash of that name (RiskStewardReceiver.sol:407,
/// :418, :429)
rule gettersReadTheNamedType(env e, string updateType, address market) {
    bytes32 key = oracle.hashOf(updateType);
    IRiskStewardReceiver.RiskParamConfig config = getRiskParameterConfig(e, updateType);
    assert config.active == configActive(key) && config.riskSteward == configSteward(key);
    assert config.debounce == configDebounce(key) && config.timelock == configTimelock(key);
    assert getLastProcessedUpdate(e, updateType, market) == processedFor(key, market);
    assert getLastRegisteredUpdate(e, updateType, market) == registeredFor(key, market);
}

rule gettersReadTheNamedTypeSatisfy(env e, string updateType, address market) {
    uint256 processed = getLastProcessedUpdate(e, updateType, market);
    uint256 registered = getLastRegisteredUpdate(e, updateType, market);
    satisfy processed != 0 && registered > processed && updateType.length == 9;
}

// ---------------------------------------------------------------- setup

/// `initialize` works only with a nonzero manager and delegate. The caller becomes the owner
/// (RiskStewardReceiver.sol:120 to :122)
rule initializeSetsOwnerManagerAndDelegate(env e, address manager, address delegate) {
    initialize(e, manager, delegate);
    assert manager != 0 && currentContract._accessControlManager == manager;
    assert delegate != 0 && lzEndpoint.delegate == delegate;
    assert owner() == e.msg.sender && pendingOwner() == 0;
}

rule initializeSetsOwnerManagerAndDelegateSatisfy(env e, address manager, address delegate) {
    uint8 version0 = currentContract._initialized;
    initialize(e, manager, delegate);
    satisfy version0 == 0 && currentContract._initialized == 1 && delegate != e.msg.sender && manager != delegate;
}

/// After one `initialize`, another one reverts whoever calls it (the `initializer` modifier, Initializable.sol)
rule initializeWorksOnce(
    env e1, env e2, address manager1, address manager2, address delegate1, address delegate2
) {
    initialize(e1, manager1, delegate1);
    // The proxy the code runs behind is a deployed contract
    require nativeCodesize[currentContract] != 0;
    initialize@withrevert(e2, manager2, delegate2);
    assert lastReverted;
}

rule initializeWorksOnceSatisfy(env e, address manager, address delegate) {
    uint8 version0 = currentContract._initialized;
    initialize@withrevert(e, manager, delegate);
    bool ran = !lastReverted;
    satisfy ran && version0 == 0 && currentContract._initialized == 1;
}

/// The implementation behind the proxy is locked by its constructor, and no function unlocks it
/// (RiskStewardReceiver.sol:106). `initialize` is filtered: it always reverts on the locked contract, see
/// `lockedImplementationRejectsInitialize`
invariant implementationStaysLocked()
    currentContract._initialized == 255
    filtered { f -> f.selector != sig:initialize(address, address).selector }

rule implementationStaysLockedSatisfy(env e) {
    requireInvariant implementationStaysLocked();
    acceptOwnership(e);
    satisfy currentContract._initialized == 255;
}

/// On the locked implementation `initialize` reverts whoever calls it (RiskStewardReceiver.sol:106, :119)
rule lockedImplementationRejectsInitialize(env e, address manager, address delegate) {
    requireInvariant implementationStaysLocked();
    initialize@withrevert(e, manager, delegate);
    assert lastReverted;
}

/// Also for a nonzero manager and delegate
rule lockedImplementationRejectsInitializeSatisfy(env e, address manager, address delegate) {
    requireInvariant implementationStaysLocked();
    initialize@withrevert(e, manager, delegate);
    satisfy lastReverted && manager != 0 && delegate != 0 && e.msg.value == 0;
}

// ---------------------------------------------------------------- LayerZero settings

/// `setPeer` works exactly for the owner and changes the peer of this chain only (OAppCoreUpgradeable.sol, `setPeer`)
rule setPeerStoresGivenPeer(env e, uint32 eid, bytes32 peer, uint32 other) {
    address owner0 = owner();
    bytes32 other0 = peers(other);
    setPeer@withrevert(e, eid, peer);
    bool ran = !lastReverted;
    assert ran <=> e.msg.sender == owner0 && e.msg.value == 0;
    assert ran => peers(eid) == peer;
    assert other != eid => peers(other) == other0;
}

rule setPeerStoresGivenPeerSatisfy(env e, uint32 eid, uint32 other) {
    bytes32 peer0 = peers(eid);
    setPeer@withrevert(e, eid, to_bytes32(0));
    bool ran = !lastReverted;
    satisfy ran && peer0 != to_bytes32(0) && other != eid && peers(other) != to_bytes32(0);
}

/// `setDelegate` works exactly for the owner and passes the delegate on to the endpoint
rule setDelegatePassesGivenDelegate(env e, address delegate) {
    // The endpoint is a deployed contract
    require nativeCodesize[lzEndpoint] != 0;
    address owner0 = owner();
    setDelegate@withrevert(e, delegate);
    bool ran = !lastReverted;
    assert ran <=> e.msg.sender == owner0 && e.msg.value == 0;
    assert ran => lzEndpoint.delegate == delegate;
}

rule setDelegatePassesGivenDelegateSatisfy(env e, address delegate) {
    address delegate0 = lzEndpoint.delegate;
    setDelegate@withrevert(e, delegate);
    bool ran = !lastReverted;
    satisfy ran && delegate != delegate0 && lzEndpoint.delegate == delegate;
}

// ---------------------------------------------------------------- BNB of the contract

/// `sweepNative` works only for the owner and sends the whole balance to the owner in one transfer that succeeds. With
/// no balance it sends nothing (RiskStewardReceiver.sol:134 to :138)
rule sweepSendsWholeBalanceToOwner(env e) {
    // The count starts at 0, see `transfersG`
    require transfersG == 0;
    address owner0 = owner();
    mathint balance0 = nativeBalances[currentContract];
    sweepNative(e);
    assert e.msg.sender == owner0;
    assert balance0 == 0 => transfersG == 0;
    assert balance0 != 0
        => transfersG == 1 && transferToG == owner0 && transferAmountG == balance0 && transferWorkedG;
}

rule sweepSendsWholeBalanceToOwnerSatisfy(env e) {
    // The count starts at 0, see `transfersG`
    require transfersG == 0;
    sweepNative(e);
    satisfy transfersG == 1 && transferToG == e.msg.sender && transferAmountG == 10^18;
}

/// The owner's sweep reverts exactly when the transfer fails (RiskStewardReceiver.sol:137)
rule sweepFailsOnlyWithItsTransfer(env e) {
    // The count starts at 0, see `transfersG`
    require transfersG == 0;
    // Scenario under test: the owner calls. The function takes no BNB
    require e.msg.sender == owner() && e.msg.value == 0;
    sweepNative@withrevert(e);
    bool reverted = lastReverted;
    assert reverted <=> transfersG != 0 && !transferWorkedG;
}

/// The owner rejects the BNB
rule sweepFailsOnlyWithItsTransferSatisfy(env e) {
    // The count starts at 0, see `transfersG`
    require transfersG == 0;
    sweepNative@withrevert(e);
    bool reverted = lastReverted;
    satisfy reverted && transfersG == 1 && e.msg.value == 0;
}

/// BNB leaves the receiver only in a sweep, or as the fee of a message. View functions are filtered: they send nothing
rule bnbLeavesOnlyBySweepOrFee(env e, method f, calldataarg args) filtered { f -> !f.isView } {
    // The count starts at 0, see `transfersG`
    require transfersG == 0;
    f(e, args);
    assert transfersG != 0 => f.selector == sig:sweepNative().selector
        || f.selector == sig:processUpdate(uint256).selector
        || f.selector == sig:resendRemoteUpdate(uint256, bytes).selector
        // `lzSend`, which only the receiver can call, see RiskStewardReceiverRemote.spec
        || e.msg.sender == currentContract;
}

rule bnbLeavesOnlyBySweepOrFeeSatisfy(env e, uint256 id) {
    // The count starts at 0, see `transfersG`
    require transfersG == 0;
    processUpdate(e, id);
    satisfy transfersG != 0 && !isLocal(id) && lzEndpoint.fee != 0;
}
