import "./RiskStewardReceiverBase.spec";
import "../helpers/MarketSummary.spec";

using MarketCapsRiskSteward as capsSteward;
using CollateralFactorsRiskSteward as factorsSteward;
using IRMRiskSteward as modelSteward;

/*
 * RiskStewardReceiver together with the three real risk stewards: a market value changes only through an update that
 * passed the checks, only for the market that update names, and only to the value it carries.
 *
 * The steward specs show that a steward takes calls from the receiver only. The receiver can have any of the three
 * stewards, and only these, configured for any update type. Comptrollers and markets are the models in
 * MarketSummary.spec.
 */

methods {
    function RiskStewardOracleModel.firstValue(uint256) external returns (uint256) envfree;
    function RiskStewardOracleModel.secondValue(uint256) external returns (uint256) envfree;
    function RiskStewardOracleModel.addressValue(uint256) external returns (address) envfree;
    function MarketCapsRiskSteward.SUPPLY_CAP_KEY() external returns (bytes32) envfree;
    function MarketCapsRiskSteward.BORROW_CAP_KEY() external returns (bytes32) envfree;
    function CollateralFactorsRiskSteward.COLLATERAL_FACTORS_KEY() external returns (bytes32) envfree;
    function IRMRiskSteward.INTEREST_RATE_MODEL_KEY() external returns (bytes32) envfree;

    // The owner in `sweepNative`: only its answer matters here, see RiskStewardReceiverBase.spec
    unresolved external in _._ => DISPATCH(use_fallback=true) [] default NONDET;
}

definition isProcessOrExecute(method f) returns bool =
    f.selector == sig:processUpdate(uint256).selector || f.selector == sig:executeRegisteredUpdate(uint256).selector;

/// Processes or executes one update, and returns whether the checks of that path held before the call. The exact checks
/// are in RiskStewardReceiverProcess.spec and RiskStewardReceiverExecute.spec
function checkedCall(env e, uint256 id, bool process) returns bool {
    bool active = configActive(oracle.typeKeyOf(id));
    bool timely = !outlived(id, e.block.timestamp);
    bool path = process
        ? !paused() && isNone(id)
        : whitelistedExecutors(e.msg.sender) && isPending(id)
            && e.block.timestamp >= currentContract.updates[id].unlockTime;
    if (process) {
        processUpdate(e, id);
    } else {
        executeRegisteredUpdate(e, id);
    }
    return active && timely && path && isExecuted(id);
}

/// A supply or borrow cap changes only when a checked update of that type is executed, for its market, in that market's
/// comptroller, to its value
rule capsChangeOnlyThroughCheckedUpdate(env e, uint256 id, bool process, address market) {
    bytes32 key = oracle.typeKeyOf(id);
    uint256 value = oracle.firstValue(id);
    uint256 coreSupply0 = corePool.supplyCaps(market);
    uint256 coreBorrow0 = corePool.borrowCaps(market);
    uint256 isolatedSupply0 = isolatedPool.supplyCaps(market);
    uint256 isolatedBorrow0 = isolatedPool.borrowCaps(market);
    bool checked = checkedCall(e, id, process);
    uint256 coreSupply1 = corePool.supplyCaps(market);
    uint256 coreBorrow1 = corePool.borrowCaps(market);
    uint256 isolatedSupply1 = isolatedPool.supplyCaps(market);
    uint256 isolatedBorrow1 = isolatedPool.borrowCaps(market);
    bytes32 supplyKey = capsSteward.SUPPLY_CAP_KEY();
    bytes32 borrowKey = capsSteward.BORROW_CAP_KEY();
    assert coreSupply1 != coreSupply0 => checked && market == marketOf(id) && isCoreMarket(market)
        && key == supplyKey && coreSupply1 == value;
    assert coreBorrow1 != coreBorrow0 => checked && market == marketOf(id) && isCoreMarket(market)
        && key == borrowKey && coreBorrow1 == value;
    assert isolatedSupply1 != isolatedSupply0 => checked && market == marketOf(id) && isIsolatedMarket(market)
        && key == supplyKey && isolatedSupply1 == value;
    assert isolatedBorrow1 != isolatedBorrow0 => checked && market == marketOf(id) && isIsolatedMarket(market)
        && key == borrowKey && isolatedBorrow1 == value;
}

/// A safe supply cap update is applied in the call that registers it
rule capsChangeOnlyThroughCheckedUpdateSatisfy(env e, uint256 id) {
    address market = marketOf(id);
    uint256 supply0 = corePool.supplyCaps(market);
    processUpdate(e, id);
    satisfy supply0 == 1000 && corePool.supplyCaps(market) == 1500 && isExecuted(id)
        && capsSteward.safeDeltaBps(e) == 5000;
}

/// A collateral factor or liquidation threshold changes only when a checked update of that type is executed, for its
/// market and pool, in that market's comptroller, to its two values
rule factorsChangeOnlyThroughCheckedUpdate(env e, uint256 id, bool process, address market, uint96 poolId) {
    bytes32 key = oracle.typeKeyOf(id);
    uint256 newFactor = oracle.firstValue(id);
    uint256 newThreshold = oracle.secondValue(id);
    uint256 coreFactor0 = corePool.factor(poolId, market);
    uint256 coreThreshold0 = corePool.threshold(poolId, market);
    uint256 isolatedFactor0 = isolatedPool.factor(poolId, market);
    uint256 isolatedThreshold0 = isolatedPool.threshold(poolId, market);
    bool checked = checkedCall(e, id, process);
    uint256 coreFactor1 = corePool.factor(poolId, market);
    uint256 coreThreshold1 = corePool.threshold(poolId, market);
    uint256 isolatedFactor1 = isolatedPool.factor(poolId, market);
    uint256 isolatedThreshold1 = isolatedPool.threshold(poolId, market);
    bool named = market == marketOf(id) && poolId == oracle.stored[id].poolId
        && key == factorsSteward.COLLATERAL_FACTORS_KEY();
    assert coreFactor1 != coreFactor0 || coreThreshold1 != coreThreshold0 => checked && named
        && isCoreMarket(market) && coreFactor1 == newFactor && coreThreshold1 == newThreshold;
    assert isolatedFactor1 != isolatedFactor0 || isolatedThreshold1 != isolatedThreshold0 => checked && named
        && isIsolatedMarket(market) && isolatedFactor1 == newFactor && isolatedThreshold1 == newThreshold;
}

/// An update for pool 1 of a Core market is executed after its timelock
rule factorsChangeOnlyThroughCheckedUpdateSatisfy(env e, uint256 id) {
    address market = marketOf(id);
    uint256 factor0 = corePool.factor(1, market);
    executeRegisteredUpdate(e, id);
    satisfy oracle.stored[id].poolId == 1 && corePool.factor(1, market) != factor0 && isExecuted(id);
}

/// A rate model changes only when a checked update of that type is executed, for its market, to its address, and only
/// by executing it after its timelock, never in the call that registers it
rule rateModelChangesOnlyThroughCheckedUpdate(env e, uint256 id, bool process, address market) {
    bytes32 key = oracle.typeKeyOf(id);
    address value = oracle.addressValue(id);
    address model0 = rateModelG[market];
    bool checked = checkedCall(e, id, process);
    address model1 = rateModelG[market];
    bytes32 modelKey = modelSteward.INTEREST_RATE_MODEL_KEY();
    assert model1 != model0 => checked && !process && market == marketOf(id) && key == modelKey && model1 == value;
}

rule rateModelChangesOnlyThroughCheckedUpdateSatisfy(env e, uint256 id) {
    address market = marketOf(id);
    address model0 = rateModelG[market];
    executeRegisteredUpdate(e, id);
    satisfy model0 != 0 && rateModelG[market] != model0 && isIsolatedMarket(market) && isExecuted(id);
}

/// No other function of the receiver changes a market value. The two that can are covered by the rules above. View
/// functions are filtered: they change nothing
rule otherFunctionsChangeNoMarketValue(env e, method f, calldataarg args, address market, uint96 poolId)
    filtered { f -> !f.isView && !isProcessOrExecute(f) }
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
    assert corePool.supplyCaps(market) == coreSupply0 && corePool.borrowCaps(market) == coreBorrow0;
    assert corePool.factor(poolId, market) == coreFactor0 && corePool.threshold(poolId, market) == coreThreshold0;
    assert isolatedPool.supplyCaps(market) == isolatedSupply0 && isolatedPool.borrowCaps(market) == isolatedBorrow0;
    assert isolatedPool.factor(poolId, market) == isolatedFactor0
        && isolatedPool.threshold(poolId, market) == isolatedThreshold0;
    assert rateModelG[market] == model0;
}

rule otherFunctionsChangeNoMarketValueSatisfy(env e, uint256 id) {
    uint256 supply0 = corePool.supplyCaps(marketOf(id));
    rejectUpdate(e, id);
    satisfy isRejected(id) && supply0 != 0 && corePool.supplyCaps(marketOf(id)) == supply0;
}
