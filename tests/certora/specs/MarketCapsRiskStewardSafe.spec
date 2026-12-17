import "./RiskStewardAccess.spec";

/*
 * MarketCapsRiskSteward: which cap updates skip the timelock. A current cap of 0 or a change beyond the safe delta
 * waits. The rules cover the full range of caps and of the safe delta.
 */

methods {
    function safeDeltaBps() external returns (uint256) envfree;
    function SUPPLY_CAP_KEY() external returns (bytes32) envfree;
    function BORROW_CAP_KEY() external returns (bytes32) envfree;

    // The compiler merges the two cap reads into one call whose selector depends on the update type, so the Prover
    // needs both functions listed here. The rules below use only markets of the two models
    unresolved external in MarketCapsRiskSteward.isSafeForDirectExecution(MarketCapsRiskSteward.RiskParameterUpdate)
        => DISPATCH [
            _.supplyCaps(address),
            _.borrowCaps(address)
        ] default NONDET;
}

definition distance(mathint a, mathint b) returns mathint = a > b ? a - b : b - a;

/// The cap an update would replace: of its type and market, in that market's comptroller
function currentCap(MarketCapsRiskSteward.RiskParameterUpdate update) returns uint256 {
    bool supply = update.updateTypeKey == SUPPLY_CAP_KEY();
    if (isCoreMarket(update.market)) {
        return supply ? corePool.supplyCaps(update.market) : corePool.borrowCaps(update.market);
    }
    return supply ? isolatedPool.supplyCaps(update.market) : isolatedPool.borrowCaps(update.market);
}

/// The check reverts exactly for an unknown type, a value that is not 32 bytes, an unchanged cap, or a current cap
/// whose product with the safe delta does not fit in 256 bits (MarketCapsRiskSteward.sol:138 to :163, :236)
rule capCheckRevertsOnlyWhenDocumented(env e, MarketCapsRiskSteward.RiskParameterUpdate update) {
    assumeMarketHasPool(update.market);
    uint256 value = values.word(update.newValue, 0);
    uint256 current = currentCap(update);
    bool known = update.updateTypeKey == SUPPLY_CAP_KEY() || update.updateTypeKey == BORROW_CAP_KEY();
    bool fits = safeDeltaBps() * current <= max_uint256;
    isSafeForDirectExecution@withrevert(e, update);
    assert !lastReverted <=> e.msg.value == 0 && known && update.newValue.length == 32 && value != current && fits;
}

rule capCheckRevertsOnlyWhenDocumentedSatisfy(env e, MarketCapsRiskSteward.RiskParameterUpdate update) {
    uint256 value = values.word(update.newValue, 0);
    uint256 current = currentCap(update);
    isSafeForDirectExecution@withrevert(e, update);
    bool rejected = lastReverted;
    satisfy rejected && e.msg.value == 0 && update.updateTypeKey == SUPPLY_CAP_KEY()
        && update.newValue.length == 32 && value == current && safeDeltaBps() == 0;
}

/// A cap update is safe exactly when the current cap is nonzero and the change is at most the safe delta of it
/// (MarketCapsRiskSteward.sol:145, :147, :158, :163)
rule capIsSafeOnlyWithinDelta(env e, MarketCapsRiskSteward.RiskParameterUpdate update) {
    assumeMarketHasPool(update.market);
    uint256 value = values.word(update.newValue, 0);
    uint256 current = currentCap(update);
    mathint product = safeDeltaBps() * current;
    bool safe = isSafeForDirectExecution(e, update);
    assert safe <=> current != 0 && distance(value, current) * 10000 <= product;
}

/// A borrow cap of an isolated market lowered by exactly the safe delta of 50%
rule capIsSafeOnlyWithinDeltaSatisfy(env e, MarketCapsRiskSteward.RiskParameterUpdate update) {
    uint256 value = values.word(update.newValue, 0);
    uint256 current = currentCap(update);
    bool safe = isSafeForDirectExecution(e, update);
    satisfy safe && isIsolatedMarket(update.market) && update.updateTypeKey == BORROW_CAP_KEY()
        && safeDeltaBps() == 5000 && current == 1000 && value == 500;
}
