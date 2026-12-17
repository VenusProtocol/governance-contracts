/*
 * The safe delta check every risk steward inherits (BaseRiskSteward.sol:43), read through RiskStewardMathHarness.sol,
 * over the full range of every number.
 */

methods {
    function safeDeltaBps() external returns (uint256) envfree;
    function isWithinSafeDelta(uint256, uint256) external returns (bool) envfree;
}

definition distance(mathint a, mathint b) returns mathint = a > b ? a - b : b - a;

/// The check reverts exactly when `safeDeltaBps * currentValue` does not fit in 256 bits (BaseRiskSteward.sol:45)
rule safeDeltaRevertsOnlyOnOverflow(uint256 newValue, uint256 currentValue) {
    bool fits = safeDeltaBps() * currentValue <= max_uint256;
    isWithinSafeDelta@withrevert(newValue, currentValue);
    assert !lastReverted <=> fits;
}

/// With the largest delta of 10,000 a current value of 2^250 does not fit
rule safeDeltaRevertsOnlyOnOverflowSatisfy(uint256 newValue, uint256 currentValue) {
    uint256 bps = safeDeltaBps();
    isWithinSafeDelta@withrevert(newValue, currentValue);
    bool rejected = lastReverted;
    satisfy rejected && bps == 10000 && currentValue == 2^250;
}

/// The answer is yes exactly when the change is at most `safeDeltaBps / 10000` of the current value, rounded down. So
/// the rounding never lets a larger change through (BaseRiskSteward.sol:44 to :46)
rule safeDeltaIsExact(uint256 newValue, uint256 currentValue) {
    mathint product = safeDeltaBps() * currentValue;
    bool within = isWithinSafeDelta(newValue, currentValue);
    assert within <=> distance(newValue, currentValue) * 10000 <= product;
}

/// A lower value exactly at the limit
rule safeDeltaIsExactSatisfy(uint256 newValue, uint256 currentValue) {
    uint256 bps = safeDeltaBps();
    bool within = isWithinSafeDelta(newValue, currentValue);
    satisfy within && bps == 1000 && currentValue == 1000 && newValue == 900;
}

/// The limit rounds down: 10% of 1,009 is 100.9, so a change of 100 is safe and a change of 101 is not
rule safeDeltaRoundsDown(uint256 newValue, uint256 currentValue) {
    // Scenario under test: a delta of 10% on a value that does not divide evenly
    require safeDeltaBps() == 1000 && currentValue == 1009;
    bool within = isWithinSafeDelta(newValue, currentValue);
    assert within <=> newValue >= 909 && newValue <= 1109;
}

rule safeDeltaRoundsDownSatisfy(uint256 newValue, uint256 currentValue) {
    uint256 bps = safeDeltaBps();
    bool within = isWithinSafeDelta(newValue, currentValue);
    satisfy !within && bps == 1000 && currentValue == 1009 && newValue == 1110;
}

/// With a delta of at most 100%, which the setter enforces, a safe change at most doubles a value
rule safeChangeAtMostDoubles(uint256 newValue, uint256 currentValue) {
    // See `safeDeltaAtMostFull` in RiskStewardSafeDelta.spec
    require safeDeltaBps() <= 10000;
    bool within = isWithinSafeDelta(newValue, currentValue);
    assert within => to_mathint(newValue) <= 2 * currentValue;
}

rule safeChangeAtMostDoublesSatisfy(uint256 newValue, uint256 currentValue) {
    uint256 bps = safeDeltaBps();
    bool within = isWithinSafeDelta(newValue, currentValue);
    satisfy within && bps == 10000 && currentValue == 5 && newValue == 10;
}
