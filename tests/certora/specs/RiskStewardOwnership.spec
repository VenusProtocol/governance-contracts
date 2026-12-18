/*
 * Ownership of RiskStewardReceiver and the risk stewards, imported by their specs. The owner hands over in two steps,
 * can not renounce, and alone replaces the Access Control Manager. View functions are filtered: they change nothing.
 */

methods {
    function owner() external returns (address) envfree;
    function pendingOwner() external returns (address) envfree;
}

/// `initialize(address)` of the stewards and `initialize(address,address)` of the receiver, by selector, since no
/// contract has both. Filtered below: on a contract that is set up they always revert, which the rules on `initialize` show
definition isSetup(method f) returns bool = f.selector == 0xc4d66de8 || f.selector == 0x485cc955;

function assumeInitialized() {
    // Scenario under test: the contract is set up, so `initialize` reverts (Initializable.sol, `initializer`)
    require currentContract._initialized == 1 && !currentContract._initializing;
    // The proxy the code runs behind is a deployed contract
    require nativeCodesize[currentContract] != 0;
}

/// The owner changes only when the pending owner accepts (Ownable2StepUpgradeable.sol, `acceptOwnership`)
rule ownerChangesOnlyByAccept(env e, method f, calldataarg args) filtered { f -> !f.isView && !isSetup(f) } {
    assumeInitialized();
    address owner0 = owner();
    address pending0 = pendingOwner();
    f(e, args);
    assert owner() != owner0 => f.selector == sig:acceptOwnership().selector
        && e.msg.sender == pending0 && owner() == pending0 && pendingOwner() == 0;
}

rule ownerChangesOnlyByAcceptSatisfy(env e) {
    address owner0 = owner();
    acceptOwnership(e);
    satisfy owner0 != 0 && owner() == e.msg.sender && e.msg.sender != owner0;
}

/// Only the pending owner can accept, and accepting always works for it
rule acceptWorksOnlyForPendingOwner(env e) {
    address pending0 = pendingOwner();
    acceptOwnership@withrevert(e);
    bool ran = !lastReverted;
    assert ran <=> e.msg.sender == pending0 && e.msg.value == 0;
    assert ran => owner() == pending0;
}

rule acceptWorksOnlyForPendingOwnerSatisfy(env e) {
    address owner0 = owner();
    acceptOwnership@withrevert(e);
    bool rejected = lastReverted;
    satisfy rejected && e.msg.sender == owner0 && e.msg.value == 0 && pendingOwner() != 0;
}

/// Only the owner names a pending owner, and the owner stays the same until that one accepts
rule pendingOwnerChangesOnlyByOwner(env e, method f, calldataarg args) filtered { f -> !f.isView && !isSetup(f) } {
    assumeInitialized();
    address owner0 = owner();
    address pending0 = pendingOwner();
    f(e, args);
    assert pendingOwner() != pending0
        => (f.selector == sig:transferOwnership(address).selector && e.msg.sender == owner0)
            || f.selector == sig:acceptOwnership().selector;
}

rule pendingOwnerChangesOnlyByOwnerSatisfy(env e, address newOwner) {
    address pending0 = pendingOwner();
    transferOwnership(e, newOwner);
    satisfy pending0 != 0 && newOwner != pending0 && pendingOwner() == newOwner;
}

/// `transferOwnership` works exactly for the owner and only stores the pending owner
rule transferOwnershipStoresPendingOwner(env e, address newOwner) {
    address owner0 = owner();
    transferOwnership@withrevert(e, newOwner);
    bool ran = !lastReverted;
    assert ran <=> e.msg.sender == owner0 && e.msg.value == 0;
    assert ran => pendingOwner() == newOwner && owner() == owner0;
}

rule transferOwnershipStoresPendingOwnerSatisfy(env e, address newOwner) {
    transferOwnership@withrevert(e, newOwner);
    bool ran = !lastReverted;
    satisfy ran && newOwner != 0 && newOwner != owner();
}

/// Ownership cannot be renounced, not even by the owner (RiskStewardReceiver.sol:730, BaseRiskSteward.sol:33)
rule renounceAlwaysReverts(env e) {
    renounceOwnership@withrevert(e);
    assert lastReverted;
}

/// The owner is the caller and is still the owner after the revert
rule renounceAlwaysRevertsSatisfy(env e) {
    address owner0 = owner();
    renounceOwnership@withrevert(e);
    bool rejected = lastReverted;
    satisfy rejected && e.msg.sender == owner0 && owner0 != 0 && owner() == owner0;
}

/// The Access Control Manager changes only through the owner's `setAccessControlManager`, and never to zero
/// (AccessControlledV8.sol:48)
rule accessManagerChangesOnlyByOwner(env e, method f, calldataarg args) filtered { f -> !f.isView && !isSetup(f) } {
    assumeInitialized();
    address manager0 = currentContract._accessControlManager;
    address owner0 = owner();
    f(e, args);
    address manager1 = currentContract._accessControlManager;
    assert manager1 != manager0 => f.selector == sig:setAccessControlManager(address).selector
        && e.msg.sender == owner0 && manager1 != 0;
}

rule accessManagerChangesOnlyByOwnerSatisfy(env e, address manager) {
    address manager0 = currentContract._accessControlManager;
    setAccessControlManager(e, manager);
    satisfy manager0 != 0 && manager != manager0 && currentContract._accessControlManager == manager;
}
