import "./RiskStewardAccess.spec";

/*
 * CollateralFactorsRiskSteward: which updates skip the timelock. Only pool 0 updates can, and only with both the
 * collateral factor and the liquidation threshold within the safe delta of nonzero current values.
 */

methods {
    function safeDeltaBps() external returns (uint256) envfree;
    function COLLATERAL_FACTORS_KEY() external returns (bytes32) envfree;
}

definition distance(mathint a, mathint b) returns mathint = a > b ? a - b : b - a;

/// Pool 0 values of the update's market, in that market's comptroller
function currentFactor(address market) returns uint256 {
    return isCoreMarket(market) ? corePool.factor(0, market) : isolatedPool.factor(0, market);
}

function currentThreshold(address market) returns uint256 {
    return isCoreMarket(market) ? corePool.threshold(0, market) : isolatedPool.threshold(0, market);
}

/// The check reverts for any other type (CollateralFactorsRiskSteward.sol:149, :169)
rule factorCheckNeedsItsType(env e, CollateralFactorsRiskSteward.RiskParameterUpdate update) {
    bool known = update.updateTypeKey == COLLATERAL_FACTORS_KEY();
    isSafeForDirectExecution@withrevert(e, update);
    assert !lastReverted => known;
}

rule factorCheckNeedsItsTypeSatisfy(env e, CollateralFactorsRiskSteward.RiskParameterUpdate update) {
    isSafeForDirectExecution@withrevert(e, update);
    bool rejected = lastReverted;
    satisfy rejected && e.msg.value == 0 && update.poolId != 0 && update.updateTypeKey != COLLATERAL_FACTORS_KEY();
}

/// An update for any other pool than 0 is never safe, and its value is not looked at: the check does not revert, also
/// for an unchanged value or one of a wrong length. Such an update fails only when it is applied
/// (CollateralFactorsRiskSteward.sol:151)
rule otherPoolsAreNeverSafe(env e, CollateralFactorsRiskSteward.RiskParameterUpdate update) {
    // Scenario under test: the steward's own type, for another pool than 0
    require update.updateTypeKey == COLLATERAL_FACTORS_KEY() && update.poolId != 0 && e.msg.value == 0;
    bool safe = isSafeForDirectExecution@withrevert(e, update);
    assert !lastReverted && !safe;
}

rule otherPoolsAreNeverSafeSatisfy(env e, CollateralFactorsRiskSteward.RiskParameterUpdate update) {
    bool safe = isSafeForDirectExecution(e, update);
    satisfy !safe && update.poolId != 0 && update.newValue.length == 32 && isIsolatedMarket(update.market);
}

/// For pool 0 the check reverts exactly when the value is not 64 bytes, when neither number changes, or when a
/// product with the safe delta it has to compute does not fit in 256 bits (CollateralFactorsRiskSteward.sol:155 to
/// :166)
rule factorCheckRevertsOnlyWhenDocumented(env e, CollateralFactorsRiskSteward.RiskParameterUpdate update) {
    assumeMarketHasPool(update.market);
    // Scenario under test: the steward's own type, for pool 0
    require update.updateTypeKey == COLLATERAL_FACTORS_KEY() && update.poolId == 0 && e.msg.value == 0;
    uint256 newFactor = values.word(update.newValue, 0);
    uint256 newThreshold = values.word(update.newValue, 1);
    uint256 factor0 = currentFactor(update.market);
    uint256 threshold0 = currentThreshold(update.market);
    mathint factorProduct = safeDeltaBps() * factor0;
    mathint thresholdProduct = safeDeltaBps() * threshold0;
    bool factorSafe = distance(newFactor, factor0) * 10000 <= factorProduct;
    bool overflows = factorProduct > max_uint256 || (factorSafe && thresholdProduct > max_uint256);
    isSafeForDirectExecution@withrevert(e, update);
    assert lastReverted <=> update.newValue.length != 64 || (newFactor == factor0 && newThreshold == threshold0)
        || (factor0 != 0 && threshold0 != 0 && overflows);
}

/// Only the threshold changes, which is enough
rule factorCheckRevertsOnlyWhenDocumentedSatisfy(env e, CollateralFactorsRiskSteward.RiskParameterUpdate update) {
    uint256 newFactor = values.word(update.newValue, 0);
    uint256 factor0 = currentFactor(update.market);
    isSafeForDirectExecution@withrevert(e, update);
    bool ran = !lastReverted;
    satisfy ran && isCoreMarket(update.market) && update.poolId == 0 && factor0 != 0 && newFactor == factor0;
}

/// A pool 0 update is safe exactly when both current values are nonzero and both changes are at most the safe delta
/// of them (CollateralFactorsRiskSteward.sol:164, :166, :251, :254)
rule factorsAreSafeOnlyWithinDelta(env e, CollateralFactorsRiskSteward.RiskParameterUpdate update) {
    assumeMarketHasPool(update.market);
    // Scenario under test: pool 0
    require update.poolId == 0;
    uint256 newFactor = values.word(update.newValue, 0);
    uint256 newThreshold = values.word(update.newValue, 1);
    uint256 factor0 = currentFactor(update.market);
    uint256 threshold0 = currentThreshold(update.market);
    mathint factorProduct = safeDeltaBps() * factor0;
    mathint thresholdProduct = safeDeltaBps() * threshold0;
    bool safe = isSafeForDirectExecution(e, update);
    assert safe <=> factor0 != 0 && threshold0 != 0
        && distance(newFactor, factor0) * 10000 <= factorProduct
        && distance(newThreshold, threshold0) * 10000 <= thresholdProduct;
}

/// The factor is within the delta and the threshold is not, so the update waits
rule factorsAreSafeOnlyWithinDeltaSatisfy(env e, CollateralFactorsRiskSteward.RiskParameterUpdate update) {
    uint256 newFactor = values.word(update.newValue, 0);
    uint256 newThreshold = values.word(update.newValue, 1);
    uint256 factor0 = currentFactor(update.market);
    uint256 threshold0 = currentThreshold(update.market);
    bool safe = isSafeForDirectExecution(e, update);
    satisfy !safe && update.poolId == 0 && safeDeltaBps() == 1000 && factor0 == 70 && threshold0 == 80
        && newFactor == 77 && newThreshold == 89;
}
