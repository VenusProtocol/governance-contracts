/*
 * The safe delta setting of MarketCapsRiskSteward and CollateralFactorsRiskSteward, imported by their specs, which also
 * import AcmSummary.spec. IRMRiskSteward has no setter for it.
 */

methods {
    function safeDeltaBps() external returns (uint256) envfree;
}

/// `setSafeDeltaBps` works exactly for an allowed caller and a new value of at most 10,000, and stores it
/// (MarketCapsRiskSteward.sol:118, CollateralFactorsRiskSteward.sol:127)
rule setSafeDeltaStoresGivenValue(env e, uint256 value) {
    bool allowed = aclAllows(e.msg.sender, "setSafeDeltaBps(uint256)");
    uint256 value0 = safeDeltaBps();
    setSafeDeltaBps@withrevert(e, value);
    bool ran = !lastReverted;
    assert ran <=> allowed && value <= 10000 && value != value0 && e.msg.value == 0;
    assert ran => safeDeltaBps() == value;
}

rule setSafeDeltaStoresGivenValueSatisfy(env e, uint256 value) {
    uint256 value0 = safeDeltaBps();
    setSafeDeltaBps@withrevert(e, value);
    bool ran = !lastReverted;
    satisfy ran && value0 != 0 && value == 10000 && safeDeltaBps() == 10000;
}

/// No other function changes the safe delta. View functions are filtered: they change nothing
rule safeDeltaChangesOnlyBySetter(env e, method f, calldataarg args) filtered { f -> !f.isView } {
    uint256 value0 = safeDeltaBps();
    f(e, args);
    assert safeDeltaBps() != value0 => f.selector == sig:setSafeDeltaBps(uint256).selector;
}

rule safeDeltaChangesOnlyBySetterSatisfy(env e, uint256 value) {
    uint256 value0 = safeDeltaBps();
    setSafeDeltaBps(e, value);
    satisfy value0 != 0 && safeDeltaBps() == 0;
}

/// The safe delta is never above 100%
invariant safeDeltaAtMostFull()
    safeDeltaBps() <= 10000
    filtered { f -> !f.isView }

rule safeDeltaAtMostFullSatisfy(env e, uint256 value) {
    // The state after deployment
    require safeDeltaBps() == 0;
    setSafeDeltaBps(e, value);
    satisfy safeDeltaBps() == 10000;
}
