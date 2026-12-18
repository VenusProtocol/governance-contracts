import "../helpers/AcmSummary.spec";
import "../helpers/MarketSummary.spec";

using RiskStewardValues as values;

/*
 * What every risk steward has in common, imported by the steward specs.
 *
 * - The markets and comptrollers are the models in MarketSummary.spec, one Core and one isolated comptroller. Their
 *   setters write what they are given without the limits of the real ones, so the rules show what a steward asks for.
 * - The receiver is any address. What it sends is in the RiskStewardReceiver specs.
 * - The text and bytes fields of an update are of any length up to the conf's loop limit, 96 bytes.
 */

methods {
    function RISK_STEWARD_RECEIVER() external returns (address) envfree;
    function RiskStewardValues.word(bytes, uint256) external returns (uint256) envfree;
    function RiskStewardValues.addressWord(bytes) external returns (address) envfree;
}

/// Scope: a market of one of the two comptrollers, which is all the models cover. All three are deployed contracts
function assumeMarketHasPool(address market) {
    // The models cover no other market
    require isCoreMarket(market) || isIsolatedMarket(market);
    // Deployed contracts
    require nativeCodesize[market] != 0 && nativeCodesize[corePool] != 0 && nativeCodesize[isolatedPool] != 0;
}

/// Caps, factors and rate models change only in a call from the receiver, whatever function is called. View functions
/// are filtered: they change nothing (MarketCapsRiskSteward.sol:176, CollateralFactorsRiskSteward.sol:182,
/// IRMRiskSteward.sol:117)
rule marketsChangeOnlyThroughReceiver(env e, method f, calldataarg args, address market, uint96 poolId)
    filtered { f -> !f.isView }
{
    uint256 coreSupply0 = corePool.supplyCaps(market);
    uint256 coreBorrow0 = corePool.borrowCaps(market);
    uint256 coreFactor0 = corePool.factor(poolId, market);
    uint256 coreThreshold0 = corePool.threshold(poolId, market);
    uint256 isolatedSupply0 = isolatedPool.supplyCaps(market);
    uint256 isolatedBorrow0 = isolatedPool.borrowCaps(market);
    uint256 isolatedFactor0 = isolatedPool.factor(poolId, market);
    uint256 isolatedThreshold0 = isolatedPool.threshold(poolId, market);
    address model0 = rateModelG[market];
    f(e, args);
    bool sameCore = corePool.supplyCaps(market) == coreSupply0 && corePool.borrowCaps(market) == coreBorrow0
        && corePool.factor(poolId, market) == coreFactor0 && corePool.threshold(poolId, market) == coreThreshold0;
    bool sameIsolated = isolatedPool.supplyCaps(market) == isolatedSupply0
        && isolatedPool.borrowCaps(market) == isolatedBorrow0
        && isolatedPool.factor(poolId, market) == isolatedFactor0
        && isolatedPool.threshold(poolId, market) == isolatedThreshold0;
    assert !sameCore || !sameIsolated || rateModelG[market] != model0 => e.msg.sender == RISK_STEWARD_RECEIVER();
}

/// `initialize` sets a nonzero Access Control Manager, and the caller becomes the owner
rule initializeSetsOwnerAndManager(env e, address manager) {
    initialize(e, manager);
    assert manager != 0 && currentContract._accessControlManager == manager;
    assert owner(e) == e.msg.sender && pendingOwner(e) == 0;
}

rule initializeSetsOwnerAndManagerSatisfy(env e, address manager) {
    address owner0 = owner(e);
    initialize(e, manager);
    satisfy owner0 == 0 && owner(e) != 0 && manager != owner(e);
}
