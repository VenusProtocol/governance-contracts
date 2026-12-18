import "./RiskStewardReceiverBase.spec";

using RiskStewardRecordingModel as recorder;
using RiskStewardOptionsEndpoint as optionsEndpoint;

/*
 * RiskStewardReceiver: the content it passes on. A steward gets the whole update as the oracle has it, and a message
 * carries the right LayerZero options.
 *
 * Limits: an encoded update of at most 1024 bytes (`hashing_length_bound` in the conf), here it has 736 or 768. Options
 * of at most 96 bytes (`loop_iter`).
 */

methods {
    function RiskStewardOptionsEndpoint.defaultOptionsHash() external returns (bytes32) envfree;
    function RiskStewardOptionsEndpoint.hashOf(bytes) external returns (bytes32) envfree;

    // The call of the options endpoint to its own `hashOf` runs the real code. The other one is to the owner in
    // `sweepNative`: only its answer matters here, see RiskStewardReceiverBase.spec
    unresolved external in _._ => DISPATCH(use_fallback=true) [
        RiskStewardOptionsEndpoint.hashOf(bytes)
    ] default NONDET;
}

/// The steward of the type gets every field of the update exactly as the oracle has it, when the update is processed
/// and when it is executed later (RiskStewardReceiver.sol:274, :308, :537)
rule stewardGetsTheOracleUpdate(env e, uint256 id, bool process) {
    bytes32 key = oracle.typeKeyOf(id);
    // Scenario under test: the type has a steward that records what it gets. Its counter does not wrap
    require configSteward(key) == recorder && recorder.applyCount < max_uint256;
    bytes32 encoded = oracle.encodedHash(id);
    uint256 count0 = recorder.applyCount;
    if (process) {
        processUpdate(e, id);
    } else {
        executeRegisteredUpdate(e, id);
    }
    assert recorder.applyCount != count0 => recorder.appliedHash == encoded;
    assert !process => recorder.applyCount != count0;
}

rule stewardGetsTheOracleUpdateSatisfy(env e, uint256 id) {
    uint256 count0 = recorder.applyCount;
    processUpdate(e, id);
    satisfy recorder.applyCount != count0 && recorder.appliedId == id && oracle.stored[id].poolId != 0;
}

/// Without options a message carries the default ones, 1,000,000 gas for the receiving contract and no value. The fee
/// is paid in BNB (RiskStewardReceiver.sol:551, :557)
rule processedUpdateCarriesDefaultOptions(env e, uint256 id) {
    // Scenario under test: an update for another chain
    require !isLocal(id);
    bytes32 expected = optionsEndpoint.defaultOptionsHash();
    processUpdate(e, id);
    assert optionsEndpoint.optionsLength == 22 && optionsEndpoint.optionsHash == expected;
    assert !optionsEndpoint.paidInLzToken;
}

rule processedUpdateCarriesDefaultOptionsSatisfy(env e, uint256 id) {
    processUpdate(e, id);
    satisfy isSent(id) && optionsEndpoint.optionsLength == 22;
}

/// A resend carries the options it is given, or the default ones when it is given none (RiskStewardReceiver.sol:550)
rule resentUpdateCarriesGivenOptions(env e, uint256 id, bytes options) {
    bytes32 given = optionsEndpoint.hashOf(options);
    bytes32 byDefault = optionsEndpoint.defaultOptionsHash();
    resendRemoteUpdate(e, id, options);
    assert options.length != 0
        => optionsEndpoint.optionsLength == options.length && optionsEndpoint.optionsHash == given;
    assert options.length == 0 => optionsEndpoint.optionsLength == 22 && optionsEndpoint.optionsHash == byDefault;
    assert !optionsEndpoint.paidInLzToken;
}

rule resentUpdateCarriesGivenOptionsSatisfy(env e, uint256 id, bytes options) {
    resendRemoteUpdate(e, id, options);
    satisfy options.length == 22 && optionsEndpoint.optionsHash != optionsEndpoint.defaultOptionsHash();
}
