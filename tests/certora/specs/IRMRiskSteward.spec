import "./RiskStewardAccess.spec";
import "./RiskStewardOwnership.spec";
import "../helpers/InitializeOnce.spec";

/*
 * IRMRiskSteward: who can apply a rate model update, which market it writes, that such an update always waits for the
 * timelock, and the settings. The update's pool is not read. The steward accepts the zero address as a model and leaves
 * the check of the model to the market.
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

methods {
    function INTEREST_RATE_MODEL_KEY() external returns (bytes32) envfree;
}

/// The update type is the hash of "interestRateModel" (IRMRiskSteward.sol:24)
rule updateTypeIsTheDocumentedOne() {
    assert INTEREST_RATE_MODEL_KEY() == to_bytes32(0xf75408e574901a1e186e15f549424e67ef3d922f87ae58b527ea22f51cf7ef25);
}

rule updateTypeIsTheDocumentedOneSatisfy() {
    satisfy INTEREST_RATE_MODEL_KEY() != to_bytes32(0);
}

/// `applyUpdate` works exactly for the receiver, its own type, a value that is one encoded address, and a market that
/// accepts the model. A Core market must return no error code (IRMRiskSteward.sol:116 to :125, :167, :183)
rule applyNeedsReceiverTypeAndAddress(env e, IRMRiskSteward.RiskParameterUpdate update) {
    assumeMarketHasPool(update.market);
    bool known = update.updateTypeKey == INTEREST_RATE_MODEL_KEY();
    bool isAddress = update.newValue.length == 32 && values.word(update.newValue, 0) < 2^160;
    bool accepted = !rateModelSetterRevertsG && (isCoreMarket(update.market) => rateModelErrorG == 0);
    bool allowed = e.msg.sender == RISK_STEWARD_RECEIVER() && e.msg.value == 0;
    applyUpdate@withrevert(e, update);
    assert !lastReverted <=> allowed && known && isAddress && accepted;
}

/// A Core market returns an error code and the update reverts
rule applyNeedsReceiverTypeAndAddressSatisfy(env e, IRMRiskSteward.RiskParameterUpdate update) {
    uint256 value = values.word(update.newValue, 0);
    applyUpdate@withrevert(e, update);
    bool rejected = lastReverted;
    satisfy rejected && e.msg.sender == RISK_STEWARD_RECEIVER() && e.msg.value == 0
        && update.updateTypeKey == INTEREST_RATE_MODEL_KEY() && update.newValue.length == 32
        && value != 0 && value < 2^160 && isCoreMarket(update.market) && !rateModelSetterRevertsG
        && rateModelErrorG != 0;
}

/// An update sets the rate model of its market to the given address. Every other market keeps its model
/// (IRMRiskSteward.sol:162 to :169)
rule applyWritesOneRateModel(env e, IRMRiskSteward.RiskParameterUpdate update, address market) {
    address value = values.addressWord(update.newValue);
    address model0 = rateModelG[market];
    applyUpdate(e, update);
    assert rateModelG[market] == (market == update.market ? value : model0);
}

rule applyWritesOneRateModelSatisfy(env e, IRMRiskSteward.RiskParameterUpdate update, address other) {
    address model0 = rateModelG[update.market];
    applyUpdate(e, update);
    satisfy isIsolatedMarket(update.market) && model0 != 0 && rateModelG[update.market] != model0
        && other != update.market && rateModelG[other] == model0;
}

/// A rate model update changes no cap, collateral factor or liquidation threshold
rule applyLeavesCapsAndFactors(
    env e, IRMRiskSteward.RiskParameterUpdate update, address market, uint96 poolId
) {
    uint256 coreSupply0 = corePool.supplyCaps(market);
    uint256 coreBorrow0 = corePool.borrowCaps(market);
    uint256 coreFactor0 = corePool.factor(poolId, market);
    uint256 coreThreshold0 = corePool.threshold(poolId, market);
    uint256 isolatedSupply0 = isolatedPool.supplyCaps(market);
    uint256 isolatedBorrow0 = isolatedPool.borrowCaps(market);
    uint256 isolatedFactor0 = isolatedPool.factor(poolId, market);
    uint256 isolatedThreshold0 = isolatedPool.threshold(poolId, market);
    applyUpdate(e, update);
    assert corePool.supplyCaps(market) == coreSupply0 && corePool.borrowCaps(market) == coreBorrow0;
    assert corePool.factor(poolId, market) == coreFactor0 && corePool.threshold(poolId, market) == coreThreshold0;
    assert isolatedPool.supplyCaps(market) == isolatedSupply0 && isolatedPool.borrowCaps(market) == isolatedBorrow0;
    assert isolatedPool.factor(poolId, market) == isolatedFactor0
        && isolatedPool.threshold(poolId, market) == isolatedThreshold0;
}

rule applyLeavesCapsAndFactorsSatisfy(env e, IRMRiskSteward.RiskParameterUpdate update) {
    address model0 = rateModelG[update.market];
    applyUpdate(e, update);
    satisfy isCoreMarket(update.market) && rateModelG[update.market] != model0
        && corePool.supplyCaps(update.market) != 0;
}

/// The check answers exactly for its own type, a value that is one encoded address, and a model that differs from the
/// market's current one. The answer is always no, so every rate model update waits (IRMRiskSteward.sol:137 to :151)
rule rateModelUpdateIsNeverSafe(env e, IRMRiskSteward.RiskParameterUpdate update) {
    bool known = update.updateTypeKey == INTEREST_RATE_MODEL_KEY();
    bool isAddress = update.newValue.length == 32 && values.word(update.newValue, 0) < 2^160;
    bool changes = values.addressWord(update.newValue) != rateModelG[update.market];
    bool safe = isSafeForDirectExecution@withrevert(e, update);
    bool answered = !lastReverted;
    assert answered <=> known && isAddress && changes && e.msg.value == 0;
    assert answered => !safe;
}

rule rateModelUpdateIsNeverSafeSatisfy(env e, IRMRiskSteward.RiskParameterUpdate update) {
    bool safe = isSafeForDirectExecution(e, update);
    satisfy !safe && rateModelG[update.market] != 0 && update.updateTypeKey == INTEREST_RATE_MODEL_KEY();
}

/// The receiver replaces the model of a Core market
rule marketsChangeOnlyThroughReceiverSatisfy(env e, IRMRiskSteward.RiskParameterUpdate update) {
    address model0 = rateModelG[update.market];
    applyUpdate(e, update);
    satisfy isCoreMarket(update.market) && rateModelG[update.market] != model0
        && e.msg.sender == RISK_STEWARD_RECEIVER();
}
