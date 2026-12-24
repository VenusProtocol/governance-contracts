import "./RiskStewardAccess.spec";
import "./RiskStewardOwnership.spec";
import "./RiskStewardSafeDelta.spec";
import "../helpers/InitializeOnce.spec";

/*
 * MarketCapsRiskSteward: who can apply an update, which cap it writes, and the settings. The safety check is in
 * MarketCapsRiskStewardSafe.spec. The update's pool is not read: a cap belongs to a market, not to a pool.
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
    function SUPPLY_CAP_KEY() external returns (bytes32) envfree;
    function BORROW_CAP_KEY() external returns (bytes32) envfree;
}

/// The two update types are the hashes of "supplyCap" and "borrowCap" (MarketCapsRiskSteward.sol:21, :31)
rule updateTypesAreTheDocumentedOnes() {
    assert SUPPLY_CAP_KEY() == to_bytes32(0x068e90f21e6e5d3d0c48f5983b5b5b9b9e7c4efbb8b596ef6c729c6870a3c943);
    assert BORROW_CAP_KEY() == to_bytes32(0xcec723f9fbde52ce895e2dc35ea3c6d14c9e1de94ef0a9e37f9d251de1a78175);
}

rule updateTypesAreTheDocumentedOnesSatisfy() {
    satisfy SUPPLY_CAP_KEY() != BORROW_CAP_KEY();
}

/// `applyUpdate` works exactly for the receiver, one of the two types, a value of 32 bytes, and a comptroller that
/// accepts it (MarketCapsRiskSteward.sol:175 to :187, :236)
rule applyNeedsReceiverTypeAndLength(env e, MarketCapsRiskSteward.RiskParameterUpdate update) {
    assumeMarketHasPool(update.market);
    bool known = update.updateTypeKey == SUPPLY_CAP_KEY() || update.updateTypeKey == BORROW_CAP_KEY();
    bool accepted = isCoreMarket(update.market) ? !corePool.rejects() : !isolatedPool.rejects();
    bool allowed = e.msg.sender == RISK_STEWARD_RECEIVER() && e.msg.value == 0;
    applyUpdate@withrevert(e, update);
    assert !lastReverted <=> allowed && known && update.newValue.length == 32 && accepted;
}

rule applyNeedsReceiverTypeAndLengthSatisfy(env e, MarketCapsRiskSteward.RiskParameterUpdate update) {
    applyUpdate@withrevert(e, update);
    bool rejected = lastReverted;
    satisfy rejected && e.msg.sender == RISK_STEWARD_RECEIVER() && update.updateTypeKey == BORROW_CAP_KEY()
        && update.newValue.length == 64 && e.msg.value == 0;
}

/// An update writes its value as given to the one cap it names: the supply or the borrow cap of its market, in that
/// market's comptroller. Every other cap of every market stays, in both comptrollers
/// (MarketCapsRiskSteward.sol:197 to :205, :216 to :224)
rule applyWritesOneCap(env e, MarketCapsRiskSteward.RiskParameterUpdate update, address market) {
    assumeMarketHasPool(update.market);
    uint256 value = values.word(update.newValue, 0);
    bool supply = update.updateTypeKey == SUPPLY_CAP_KEY();
    bool core = isCoreMarket(update.market);
    bool named = market == update.market;
    uint256 coreSupply0 = corePool.supplyCaps(market);
    uint256 coreBorrow0 = corePool.borrowCaps(market);
    uint256 isolatedSupply0 = isolatedPool.supplyCaps(market);
    uint256 isolatedBorrow0 = isolatedPool.borrowCaps(market);
    applyUpdate(e, update);
    assert corePool.supplyCaps(market) == (named && supply && core ? value : coreSupply0);
    assert corePool.borrowCaps(market) == (named && !supply && core ? value : coreBorrow0);
    assert isolatedPool.supplyCaps(market) == (named && supply && !core ? value : isolatedSupply0);
    assert isolatedPool.borrowCaps(market) == (named && !supply && !core ? value : isolatedBorrow0);
}

/// A borrow cap of an isolated market is set to 0
rule applyWritesOneCapSatisfy(env e, MarketCapsRiskSteward.RiskParameterUpdate update) {
    uint256 borrow0 = isolatedPool.borrowCaps(update.market);
    applyUpdate(e, update);
    satisfy isIsolatedMarket(update.market) && update.updateTypeKey == BORROW_CAP_KEY() && borrow0 != 0
        && isolatedPool.borrowCaps(update.market) == 0;
}

/// A cap update changes no collateral factor, liquidation threshold or rate model
rule applyLeavesFactorsAndModels(
    env e, MarketCapsRiskSteward.RiskParameterUpdate update, address market, uint96 poolId
) {
    uint256 coreFactor0 = corePool.factor(poolId, market);
    uint256 coreThreshold0 = corePool.threshold(poolId, market);
    uint256 isolatedFactor0 = isolatedPool.factor(poolId, market);
    uint256 isolatedThreshold0 = isolatedPool.threshold(poolId, market);
    address model0 = rateModelG[market];
    applyUpdate(e, update);
    assert corePool.factor(poolId, market) == coreFactor0 && corePool.threshold(poolId, market) == coreThreshold0;
    assert isolatedPool.factor(poolId, market) == isolatedFactor0
        && isolatedPool.threshold(poolId, market) == isolatedThreshold0;
    assert rateModelG[market] == model0;
}

rule applyLeavesFactorsAndModelsSatisfy(env e, MarketCapsRiskSteward.RiskParameterUpdate update) {
    uint256 supply0 = corePool.supplyCaps(update.market);
    applyUpdate(e, update);
    satisfy corePool.supplyCaps(update.market) > supply0 && corePool.factor(0, update.market) != 0;
}

/// The receiver raises a Core supply cap
rule marketsChangeOnlyThroughReceiverSatisfy(env e, MarketCapsRiskSteward.RiskParameterUpdate update) {
    uint256 supply0 = corePool.supplyCaps(update.market);
    applyUpdate(e, update);
    satisfy supply0 != 0 && corePool.supplyCaps(update.market) > supply0
        && e.msg.sender == RISK_STEWARD_RECEIVER();
}
