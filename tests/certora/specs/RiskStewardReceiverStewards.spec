import "./RiskStewardReceiverBase.spec";

using RiskStewardModel as steward;
using RiskStewardSecondModel as otherSteward;

/*
 * Two stewards that record what they receive. `steward` is the one in the config of the update's type, `otherSteward`
 * stands for the steward of any other type.
 */

methods {
    // The owner in `sweepNative`: only its answer matters here, see RiskStewardReceiverBase.spec
    unresolved external in _._ => DISPATCH(use_fallback=true) [] default NONDET;
}

/// Scenario under test: `steward` is configured for the type of this update. Returns the key of the type
function configuredFor(uint256 id) returns bytes32 {
    bytes32 key = oracle.typeKeyOf(id);
    // See above
    require configSteward(key) == steward;
    return key;
}
