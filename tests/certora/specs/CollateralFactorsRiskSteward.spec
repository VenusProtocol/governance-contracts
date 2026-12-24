import "./RiskStewardAccess.spec";
import "./RiskStewardOwnership.spec";
import "./RiskStewardSafeDelta.spec";
import "../helpers/InitializeOnce.spec";

/*
 * CollateralFactorsRiskSteward: who can apply an update, which collateral factor and liquidation threshold it writes,
 * and the settings. The safety check is in CollateralFactorsRiskStewardSafe.spec.
 */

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
use rule initializeRunsOnce;
use rule initializeRunsOnceSatisfy;
use invariant implementationStaysLocked;
use rule implementationStaysLockedSatisfy;
use rule lockedImplementationRejectsInitialize;
use rule lockedImplementationRejectsInitializeSatisfy;
use rule initializeSetsOwnerAndManager;
use rule initializeSetsOwnerAndManagerSatisfy;
use rule marketsChangeOnlyThroughReceiver;
use rule setSafeDeltaStoresGivenValue;
use rule setSafeDeltaStoresGivenValueSatisfy;
use rule safeDeltaChangesOnlyBySetter;
use rule safeDeltaChangesOnlyBySetterSatisfy;
use invariant safeDeltaAtMostFull;
use rule safeDeltaAtMostFullSatisfy;

methods {
    function COLLATERAL_FACTORS_KEY() external returns (bytes32) envfree;
}

/// The update type is the hash of "collateralFactors" (CollateralFactorsRiskSteward.sol:22)
rule updateTypeIsTheDocumentedOne() {
    assert COLLATERAL_FACTORS_KEY() == to_bytes32(0x8370b9108dc54d549f7f967730058d7047833aa4750d10ac92879dc48e94db68);
}

rule updateTypeIsTheDocumentedOneSatisfy() {
    satisfy COLLATERAL_FACTORS_KEY() != to_bytes32(0);
}

/// `applyUpdate` works exactly for the receiver, its own type, a value of 64 bytes, and a comptroller that accepts
/// it. The Core comptroller must return no error code, and a market of an isolated pool takes only pool 0
/// (CollateralFactorsRiskSteward.sol:181 to :193, :224, :226, :269)
rule applyNeedsReceiverTypeAndLength(env e, CollateralFactorsRiskSteward.RiskParameterUpdate update) {
    assumeMarketHasPool(update.market);
    bool known = update.updateTypeKey == COLLATERAL_FACTORS_KEY();
    bool accepted = isCoreMarket(update.market)
        ? !corePool.rejects() && corePool.errorCode() == 0
        : !isolatedPool.rejects() && update.poolId == 0;
    bool allowed = e.msg.sender == RISK_STEWARD_RECEIVER() && e.msg.value == 0;
    applyUpdate@withrevert(e, update);
    assert !lastReverted <=> allowed && known && update.newValue.length == 64 && accepted;
}

/// The Core comptroller returns an error code and the update reverts
rule applyNeedsReceiverTypeAndLengthSatisfy(env e, CollateralFactorsRiskSteward.RiskParameterUpdate update) {
    applyUpdate@withrevert(e, update);
    bool rejected = lastReverted;
    satisfy rejected && e.msg.sender == RISK_STEWARD_RECEIVER() && e.msg.value == 0
        && update.updateTypeKey == COLLATERAL_FACTORS_KEY() && update.newValue.length == 64
        && isCoreMarket(update.market) && !corePool.rejects() && corePool.errorCode() != 0;
}

/// An update writes its two values as given to the factor and the threshold of its market, in that market's
/// comptroller and the update's pool. Every other market and pool stays, in both comptrollers
/// (CollateralFactorsRiskSteward.sol:215 to :232)
rule applyWritesOneMarketInOnePool(
    env e, CollateralFactorsRiskSteward.RiskParameterUpdate update, address market, uint96 poolId
) {
    assumeMarketHasPool(update.market);
    uint256 newFactor = values.word(update.newValue, 0);
    uint256 newThreshold = values.word(update.newValue, 1);
    bool core = isCoreMarket(update.market);
    bool named = market == update.market && poolId == update.poolId;
    uint256 coreFactor0 = corePool.factor(poolId, market);
    uint256 coreThreshold0 = corePool.threshold(poolId, market);
    uint256 isolatedFactor0 = isolatedPool.factor(poolId, market);
    uint256 isolatedThreshold0 = isolatedPool.threshold(poolId, market);
    applyUpdate(e, update);
    assert corePool.factor(poolId, market) == (named && core ? newFactor : coreFactor0);
    assert corePool.threshold(poolId, market) == (named && core ? newThreshold : coreThreshold0);
    assert isolatedPool.factor(poolId, market) == (named && !core ? newFactor : isolatedFactor0);
    assert isolatedPool.threshold(poolId, market) == (named && !core ? newThreshold : isolatedThreshold0);
}

/// Pool 2 of a Core market changes and pool 0 keeps its factor
rule applyWritesOneMarketInOnePoolSatisfy(env e, CollateralFactorsRiskSteward.RiskParameterUpdate update) {
    uint256 factor0 = corePool.factor(2, update.market);
    uint256 main0 = corePool.factor(0, update.market);
    applyUpdate(e, update);
    satisfy isCoreMarket(update.market) && update.poolId == 2 && corePool.factor(2, update.market) != factor0
        && corePool.threshold(2, update.market) > corePool.factor(2, update.market)
        && main0 != 0 && corePool.factor(0, update.market) == main0;
}

/// A factor update changes no cap or rate model
rule applyLeavesCapsAndModels(env e, CollateralFactorsRiskSteward.RiskParameterUpdate update, address market) {
    uint256 coreSupply0 = corePool.supplyCaps(market);
    uint256 coreBorrow0 = corePool.borrowCaps(market);
    uint256 isolatedSupply0 = isolatedPool.supplyCaps(market);
    uint256 isolatedBorrow0 = isolatedPool.borrowCaps(market);
    address model0 = rateModelG[market];
    applyUpdate(e, update);
    assert corePool.supplyCaps(market) == coreSupply0 && corePool.borrowCaps(market) == coreBorrow0;
    assert isolatedPool.supplyCaps(market) == isolatedSupply0 && isolatedPool.borrowCaps(market) == isolatedBorrow0;
    assert rateModelG[market] == model0;
}

rule applyLeavesCapsAndModelsSatisfy(env e, CollateralFactorsRiskSteward.RiskParameterUpdate update) {
    uint256 factor0 = isolatedPool.factor(0, update.market);
    applyUpdate(e, update);
    satisfy isolatedPool.factor(0, update.market) < factor0 && isolatedPool.supplyCaps(update.market) != 0;
}

/// The receiver raises the factor of an isolated market
rule marketsChangeOnlyThroughReceiverSatisfy(env e, CollateralFactorsRiskSteward.RiskParameterUpdate update) {
    uint256 factor0 = isolatedPool.factor(0, update.market);
    applyUpdate(e, update);
    satisfy factor0 != 0 && isolatedPool.factor(0, update.market) > factor0
        && e.msg.sender == RISK_STEWARD_RECEIVER();
}
