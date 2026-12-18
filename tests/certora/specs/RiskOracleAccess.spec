import "../helpers/AcmSummary.spec";
import "../helpers/InitializeOnce.spec";

/*
 * RiskOracle: who can authorize senders, and who holds the contract.
 *
 * The Access Control Manager answers any fixed value per caller and permission string (AcmSummary.spec). The update
 * type functions and their permissions are in RiskOracleTypes.spec, publishing is in RiskOraclePublish.spec. Removing
 * a sender stops only new updates: the ones it has published stay.
 *
 * Limits: in the rules over every function, lists hold at most 2 entries and strings and bytes at most 64 bytes.
 */

methods {
    function authorizedSenders(address) external returns (bool) envfree;
    function owner() external returns (address) envfree;
    function pendingOwner() external returns (address) envfree;
}

use rule initializeRunsOnce;
use rule initializeRunsOnceSatisfy;
use invariant implementationStaysLocked;
use rule implementationStaysLockedSatisfy;
use rule lockedImplementationRejectsInitialize;
use rule lockedImplementationRejectsInitializeSatisfy;

definition isAuthorized(address sender) returns bool = currentContract.authorizedSenders[sender];

/// Adding a sender goes through exactly with the permission for this function, for a nonzero address that is not
/// authorized yet. No other sender changes (RiskOracle.sol:76 to :81)
rule addAuthorizedSenderIsExact(env e, address sender, address other) {
    bool allowed = aclAllows(e.msg.sender, "addAuthorizedSender(address)");
    bool sender0 = isAuthorized(sender);
    bool other0 = isAuthorized(other);
    addAuthorizedSender@withrevert(e, sender);
    bool ran = !lastReverted;
    assert ran <=> allowed && sender != 0 && !sender0 && e.msg.value == 0;
    assert ran => isAuthorized(sender);
    assert other != sender => isAuthorized(other) == other0;
}

rule addAuthorizedSenderIsExactSatisfy(env e, address sender, address other) {
    bool sender0 = isAuthorized(sender);
    addAuthorizedSender(e, sender);
    satisfy !sender0 && isAuthorized(sender) && other != sender && !isAuthorized(other);
}

/// Removing a sender goes through exactly with the permission for this function, for an authorized address. No other
/// sender changes (RiskOracle.sol:94 to :98)
rule removeAuthorizedSenderIsExact(env e, address sender, address other) {
    bool allowed = aclAllows(e.msg.sender, "removeAuthorizedSender(address)");
    bool sender0 = isAuthorized(sender);
    bool other0 = isAuthorized(other);
    removeAuthorizedSender@withrevert(e, sender);
    bool ran = !lastReverted;
    assert ran <=> allowed && sender0 && e.msg.value == 0;
    assert ran => !isAuthorized(sender);
    assert other != sender => isAuthorized(other) == other0;
}

rule removeAuthorizedSenderIsExactSatisfy(env e, address sender, address other) {
    bool sender0 = isAuthorized(sender);
    removeAuthorizedSender(e, sender);
    satisfy sender0 && !isAuthorized(sender) && other != sender && isAuthorized(other);
}

/// A sender becomes authorized only through `addAuthorizedSender` and loses it only through `removeAuthorizedSender`,
/// each with its permission (RiskOracle.sol:81, :98). View and pure functions are filtered: they change nothing
rule sendersChangeOnlyWithPermission(env e, method f, calldataarg args, address sender) filtered {
    f -> !f.isView && !f.isPure
} {
    bool mayAdd = aclAllows(e.msg.sender, "addAuthorizedSender(address)");
    bool mayRemove = aclAllows(e.msg.sender, "removeAuthorizedSender(address)");
    bool sender0 = isAuthorized(sender);
    f(e, args);
    bool sender1 = isAuthorized(sender);
    assert !sender0 && sender1 => f.selector == sig:addAuthorizedSender(address).selector && mayAdd;
    assert sender0 && !sender1 => f.selector == sig:removeAuthorizedSender(address).selector && mayRemove;
}

/// A caller who may add but not remove adds a sender
rule sendersChangeOnlyWithPermissionSatisfy(env e, address sender) {
    bool mayRemove = aclAllows(e.msg.sender, "removeAuthorizedSender(address)");
    bool sender0 = isAuthorized(sender);
    addAuthorizedSender(e, sender);
    satisfy !sender0 && isAuthorized(sender) && !mayRemove;
}

/// Address 0 is never an authorized sender (RiskOracle.sol:77)
invariant zeroAddressIsNeverAuthorized()
    !currentContract.authorizedSenders[0];

rule zeroAddressIsNeverAuthorizedSatisfy(env e, address sender) {
    requireInvariant zeroAddressIsNeverAuthorized();
    addAuthorizedSender(e, sender);
    satisfy isAuthorized(sender) && !isAuthorized(0);
}

/// The getter answers what is stored
rule authorizedSendersGetterIsExact(address sender) {
    assert authorizedSenders(sender) == isAuthorized(sender);
}

rule authorizedSendersGetterIsExactSatisfy(address sender, address other) {
    satisfy authorizedSenders(sender) && !authorizedSenders(other);
}

/// Nobody can renounce the ownership (RiskOracle.sol:383)
rule renounceOwnershipAlwaysReverts(env e) {
    renounceOwnership@withrevert(e);
    assert lastReverted;
}

/// Even the owner cannot
rule renounceOwnershipAlwaysRevertsSatisfy(env e) {
    renounceOwnership@withrevert(e);
    satisfy lastReverted && e.msg.sender == owner() && e.msg.value == 0;
}

/// The owner changes only when the named next owner accepts, or in `initialize`, which runs once. It never becomes
/// address 0 (Ownable2StepUpgradeable.sol:61, RiskOracle.sol:63). View and pure functions are filtered: they change
/// nothing
rule ownerChangesOnlyByAccept(env e, method f, calldataarg args) filtered { f -> !f.isView && !f.isPure } {
    // Nobody can send a transaction from address 0
    require e.msg.sender != 0;
    address owner0 = owner();
    address pending0 = pendingOwner();
    f(e, args);
    address owner1 = owner();
    assert owner1 != owner0 => owner1 == e.msg.sender;
    assert owner1 != owner0 => f.selector == sig:initialize(address).selector
        || (f.selector == sig:acceptOwnership().selector && e.msg.sender == pending0);
}

rule ownerChangesOnlyByAcceptSatisfy(env e) {
    address owner0 = owner();
    acceptOwnership(e);
    satisfy owner0 != 0 && e.msg.sender != 0 && owner() != owner0;
}

/// Only the owner names the next owner (Ownable2StepUpgradeable.sol:42). `acceptOwnership` and `initialize` clear the
/// name. View and pure functions are filtered: they change nothing
rule onlyOwnerNamesNextOwner(env e, method f, calldataarg args) filtered { f -> !f.isView && !f.isPure } {
    address owner0 = owner();
    address pending0 = pendingOwner();
    f(e, args);
    address pending1 = pendingOwner();
    assert pending1 != pending0 && pending1 != 0 =>
        f.selector == sig:transferOwnership(address).selector && e.msg.sender == owner0;
}

rule onlyOwnerNamesNextOwnerSatisfy(env e, address next) {
    address pending0 = pendingOwner();
    transferOwnership(e, next);
    satisfy pending0 == 0 && next != 0 && pendingOwner() == next;
}

/// Only the owner replaces the Access Control Manager, or `initialize`, which runs once. It never becomes address 0
/// (AccessControlledV8.sol:48, :64). View and pure functions are filtered: they change nothing
rule managerChangesOnlyByOwner(env e, method f, calldataarg args) filtered { f -> !f.isView && !f.isPure } {
    address manager0 = currentContract._accessControlManager;
    address owner0 = owner();
    f(e, args);
    address manager1 = currentContract._accessControlManager;
    assert manager1 != manager0 => manager1 != 0;
    assert manager1 != manager0 => f.selector == sig:initialize(address).selector
        || (f.selector == sig:setAccessControlManager(address).selector && e.msg.sender == owner0);
}

rule managerChangesOnlyByOwnerSatisfy(env e, address manager) {
    address manager0 = currentContract._accessControlManager;
    setAccessControlManager(e, manager);
    satisfy manager0 != 0 && manager != manager0 && currentContract._accessControlManager == manager;
}

/// `initialize` makes the caller the owner with no next owner named, and rejects a zero manager
/// (RiskOracle.sol:63, AccessControlledV8.sol:64)
rule initializeSetsOwner(env e, address manager) {
    initialize@withrevert(e, manager);
    bool ran = !lastReverted;
    assert ran => manager != 0 && owner() == e.msg.sender && pendingOwner() == 0;
}

rule initializeSetsOwnerSatisfy(env e, address manager) {
    address owner0 = owner();
    initialize(e, manager);
    satisfy owner0 == 0 && e.msg.sender != 0 && owner() == e.msg.sender;
}
