import "../helpers/AcmSummary.spec";

using RiskStewardOracleModel as oracle;

/*
 * Shared setup of the RiskStewardReceiver specs.
 *
 * - The Risk Oracle is RiskStewardOracleModel.sol: any stored updates, and any of them the latest for its type and
 *   market. An update never changes, as in RiskOracle.sol. Its text and bytes fields hold 32 bytes, the value 32 or 64.
 * - A steward is one of the steward contracts in the conf. Stewards do not call back: the real ones call only a market
 *   and its comptroller. A call back would be one more call of a function the rules over every function cover.
 * - The fee refund goes to the receiver itself and runs its real `receive`. The owner is called at the end of
 *   `sweepNative`. If it calls the receiver again, that is one more call of a function the rules over every function
 *   cover. Each spec says what a call to an unknown address may do.
 * - `lzSend` can also name another refund address and a fee in the LayerZero token. Only the receiver can call it, and
 *   it names itself and no token fee. The rules over every function allow both, and the token and the refund address
 *   change the receiver only by calling its functions, like the owner above.
 */

methods {
    function paused() external returns (bool) envfree;
    function owner() external returns (address) envfree;
    function pendingOwner() external returns (address) envfree;
    function peers(uint32) external returns (bytes32) envfree;
    function whitelistedExecutors(address) external returns (bool) envfree;
    function LAYER_ZERO_EID() external returns (uint32) envfree;

    function RiskStewardOracleModel.typeKeyOf(uint256) external returns (bytes32) envfree;
    function RiskStewardOracleModel.latestFor(uint256) external returns (uint256) envfree;
    function RiskStewardOracleModel.encodedHash(uint256) external returns (bytes32) envfree;
    function RiskStewardOracleModel.hashOf(string) external returns (bytes32) envfree;

    // Reads the type of the message options, only on the default options the receiver has just built, whose type is 3
    // (OptionsBuilder.sol, `newOptions` and `onlyType3`). RiskStewardReceiverContent.spec checks those options. The real
    // code reads across memory words, which makes the Prover run out of memory
    function _.toUint16(bytes memory, uint256) internal => ALWAYS(3);

    // The LayerZero token in `lzSend`: only its answer matters here, see above
    function _.transferFrom(address, address, uint256) external => NONDET;
    function _.isSafeForDirectExecution(RiskStewardReceiver.RiskParameterUpdate) external => DISPATCHER(true);
    function _.applyUpdate(RiskStewardReceiver.RiskParameterUpdate) external => DISPATCHER(true);
}

/// An update is valid up to and including 2 days after its timestamp
definition LIFETIME() returns mathint = 172800;

definition statusOf(uint256 id) returns IRiskStewardReceiver.UpdateStatus = currentContract.updates[id].status;
definition isNone(uint256 id) returns bool = statusOf(id) == IRiskStewardReceiver.UpdateStatus.None;
definition isPending(uint256 id) returns bool = statusOf(id) == IRiskStewardReceiver.UpdateStatus.Pending;
definition isExecuted(uint256 id) returns bool = statusOf(id) == IRiskStewardReceiver.UpdateStatus.Executed;
definition isRejected(uint256 id) returns bool = statusOf(id) == IRiskStewardReceiver.UpdateStatus.Rejected;
definition isExpired(uint256 id) returns bool = statusOf(id) == IRiskStewardReceiver.UpdateStatus.Expired;
definition isSent(uint256 id) returns bool = statusOf(id) == IRiskStewardReceiver.UpdateStatus.SENT_TO_DESTINATION;

definition marketOf(uint256 id) returns address = oracle.stored[id].market;
definition inOracle(uint256 id) returns bool = id != 0 && id <= oracle.updateCounter;
definition isLocal(uint256 id) returns bool =
    oracle.stored[id].destLzEid == 0 || oracle.stored[id].destLzEid == LAYER_ZERO_EID();

/// Whether the update's 2 days are over at `time`
definition outlived(uint256 id, mathint time) returns bool = oracle.stored[id].timestamp + LIFETIME() < time;

definition registeredFor(bytes32 key, address market) returns uint256 =
    currentContract.lastRegisteredUpdate[key][market];
definition processedFor(bytes32 key, address market) returns uint256 =
    currentContract.lastProcessedUpdate[key][market];
definition configActive(bytes32 key) returns bool = currentContract.riskParameterConfigs[key].active;
definition configSteward(bytes32 key) returns address = currentContract.riskParameterConfigs[key].riskSteward;
definition configDebounce(bytes32 key) returns uint256 = currentContract.riskParameterConfigs[key].debounce;
definition configTimelock(bytes32 key) returns uint256 = currentContract.riskParameterConfigs[key].timelock;

/// A published update carries the time of its publish (RiskOracle.sol, `_publishUpdate`), and the clock fits in 64 bits
function assumeClock(env e, uint256 id) {
    // See above
    require oracle.stored[id].timestamp <= e.block.timestamp && e.block.timestamp < 2^64;
}
