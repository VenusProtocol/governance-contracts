import "../helpers/AcmSummary.spec";
import "../helpers/InitializeOnce.spec";

/*
 * AuxiliaryCommandsAggregator access: the list of batchers, the Access Control Manager and the owner.
 * `addBatch` and `executeBatch` have their own specs.
 *
 * `executeBatch` calls other contracts, which may call back in. Each such call is itself one of the functions the rules
 * over every function cover, so the outside call leaves this contract's storage here. This includes a batch that uses
 * the aggregator's own permissions or ownership on the aggregator.
 *
 * Limits: lists of at most 2 accounts. View functions are filtered out of the rules over every function: they write
 * nothing.
 */

methods {
    function authorizedBatchers(address) external returns (bool) envfree;
    function accessControlManager() external returns (address) envfree;
    function owner() external returns (address) envfree;
    function pendingOwner() external returns (address) envfree;

    unresolved external in _._ => DISPATCH [] default HAVOC_ECF;
}

use rule initializeRunsOnce;
use rule initializeRunsOnceSatisfy;
use invariant implementationStaysLocked;
use rule implementationStaysLockedSatisfy;
use rule lockedImplementationRejectsInitialize;
use rule lockedImplementationRejectsInitializeSatisfy;

definition isInitialize(method f) returns bool = f.selector == sig:initialize(address).selector;

/// Whether `account` is in the list, for lists of at most 2 accounts (the loop limit of the conf)
definition inList(address[] accounts, address account) returns bool =
    (accounts.length > 0 && accounts[0] == account)
    || (accounts.length > 1 && accounts[1] == account);

// ---------------------------------------------------------------- batchers

/// `addAuthorizedBatchers` authorizes exactly the given accounts. It reverts exactly for a denied caller, an empty list
/// and a list with the zero address (AuxiliaryCommandsAggregator.sol:159 to :164)
rule addBatchersAuthorizesGivenAccounts(env e, address[] accounts, address account) {
    // The function takes no ether
    require e.msg.value == 0;
    // Scope: the loop limit of the conf
    require accounts.length <= 2;
    bool allowed = aclAllows(e.msg.sender, "addAuthorizedBatchers(address[])");
    bool authorized0 = authorizedBatchers(account);
    addAuthorizedBatchers@withrevert(e, accounts);
    bool reverted = lastReverted;
    assert reverted <=> !allowed || accounts.length == 0 || inList(accounts, 0);
    assert !reverted => authorizedBatchers(account) == (authorized0 || inList(accounts, account));
}

rule addBatchersAuthorizesGivenAccountsSatisfy(env e, address[] accounts, address other) {
    bool first0 = authorizedBatchers(accounts[0]);
    bool last0 = authorizedBatchers(accounts[1]);
    addAuthorizedBatchers(e, accounts);
    satisfy accounts.length == 2 && !first0 && !last0 && accounts[0] != accounts[1]
        && authorizedBatchers(accounts[0]) && authorizedBatchers(accounts[1]) && !authorizedBatchers(other);
}

/// `removeAuthorizedBatchers` revokes exactly the given accounts. It reverts exactly for a denied caller and an empty
/// list (AuxiliaryCommandsAggregator.sol:177 to :181)
rule removeBatchersRevokesGivenAccounts(env e, address[] accounts, address account) {
    // The function takes no ether
    require e.msg.value == 0;
    // Scope: the loop limit of the conf
    require accounts.length <= 2;
    bool allowed = aclAllows(e.msg.sender, "removeAuthorizedBatchers(address[])");
    bool authorized0 = authorizedBatchers(account);
    // Read before the call, so each entry is a well formed address. The ABI decoder rejects any other calldata
    bool given = inList(accounts, account);
    removeAuthorizedBatchers@withrevert(e, accounts);
    bool reverted = lastReverted;
    assert reverted <=> !allowed || accounts.length == 0;
    assert !reverted => authorizedBatchers(account) == (authorized0 && !given);
}

rule removeBatchersRevokesGivenAccountsSatisfy(env e, address[] accounts, address other) {
    bool last0 = authorizedBatchers(accounts[1]);
    removeAuthorizedBatchers(e, accounts);
    satisfy accounts.length == 2 && last0 && !authorizedBatchers(accounts[1]) && authorizedBatchers(other);
}

/// No other function changes who may add batches
rule batchersChangeOnlyThroughTheirFunctions(env e, method f, calldataarg args, address account) filtered {
    f -> !f.isView
} {
    bool authorized0 = authorizedBatchers(account);
    f(e, args);
    bool authorized1 = authorizedBatchers(account);
    assert !authorized0 && authorized1 => f.selector == sig:addAuthorizedBatchers(address[]).selector;
    assert authorized0 && !authorized1 => f.selector == sig:removeAuthorizedBatchers(address[]).selector;
}

/// A batcher stays authorized through an ACM change
rule batchersChangeOnlyThroughTheirFunctionsSatisfy(env e, address manager, address account) {
    address manager0 = accessControlManager();
    setAccessControlManager(e, manager);
    satisfy manager != manager0 && authorizedBatchers(account);
}

// ---------------------------------------------------------------- Access Control Manager and owner

/// `initialize` makes its caller the owner and stores the given ACM, which cannot be zero
/// (AuxiliaryCommandsAggregator.sol:146, AccessControlledV8.sol:64, :66)
rule initializeSetsOwnerAndManager(env e, address manager) {
    initialize@withrevert(e, manager);
    bool reverted = lastReverted;
    assert manager == 0 => reverted;
    assert !reverted => owner() == e.msg.sender && accessControlManager() == manager;
}

rule initializeSetsOwnerAndManagerSatisfy(env e, address manager) {
    address owner0 = owner();
    initialize@withrevert(e, manager);
    satisfy !lastReverted && owner0 == 0 && owner() != 0 && owner() != manager;
}

/// The owner replaces the ACM with any nonzero address. Anything else reverts (AccessControlledV8.sol:48, :64, :66)
rule setAccessControlManagerStoresManager(env e, address manager) {
    // The function takes no ether
    require e.msg.value == 0;
    bool isOwner = e.msg.sender == owner();
    setAccessControlManager@withrevert(e, manager);
    bool reverted = lastReverted;
    assert reverted <=> !isOwner || manager == 0;
    assert !reverted => accessControlManager() == manager;
}

rule setAccessControlManagerStoresManagerSatisfy(env e, address manager) {
    address manager0 = accessControlManager();
    setAccessControlManager(e, manager);
    satisfy manager0 != 0 && accessControlManager() != manager0;
}

/// After setup, the ACM changes only through `setAccessControlManager`. The owner changes only when the pending owner
/// accepts or the owner renounces, and only the owner names a pending owner
/// (AccessControlledV8.sol:48, Ownable2StepUpgradeable.sol `transferOwnership`, `acceptOwnership`)
rule managerAndOwnerChangeOnlyThroughTheirFunctions(env e, method f, calldataarg args) filtered {
    f -> !f.isView && !isInitialize(f)
} {
    address manager0 = accessControlManager();
    address owner0 = owner();
    address pending0 = pendingOwner();
    f(e, args);
    assert accessControlManager() != manager0
        => f.selector == sig:setAccessControlManager(address).selector && e.msg.sender == owner0;
    assert owner() != owner0 => (f.selector == sig:acceptOwnership().selector
            && e.msg.sender == pending0 && owner() == pending0)
        || (f.selector == sig:renounceOwnership().selector && e.msg.sender == owner0 && owner() == 0);
    assert pendingOwner() != pending0
        => (f.selector == sig:transferOwnership(address).selector && e.msg.sender == owner0)
            || (f.selector == sig:acceptOwnership().selector && e.msg.sender == pending0 && pendingOwner() == 0)
            || (f.selector == sig:renounceOwnership().selector && e.msg.sender == owner0 && pendingOwner() == 0);
}

rule managerAndOwnerChangeOnlyThroughTheirFunctionsSatisfy(env e1, env e2, address newOwner) {
    address owner0 = owner();
    transferOwnership(e1, newOwner);
    bool waits = owner() == owner0 && pendingOwner() == newOwner;
    acceptOwnership(e2);
    satisfy waits && owner() == newOwner && newOwner != owner0 && pendingOwner() == 0;
}

/// `renounceOwnership` is not disabled. Once the owner has renounced, no function changes the ACM or sets an owner
/// again, whoever calls (OwnableUpgradeable.sol `renounceOwnership`)
rule renouncedOwnershipFreezesManager(env e1, env e2, method f, calldataarg args) filtered { f -> !f.isView } {
    // Reachable state: set up once (`initializeRunsOnce`), behind a deployed proxy
    require currentContract._initialized == 1 && nativeCodesize[currentContract] != 0;
    // The zero address has no key
    require e2.msg.sender != 0;
    renounceOwnership(e1);
    address manager0 = accessControlManager();
    assert owner() == 0 && pendingOwner() == 0;
    // Most of these calls revert, which is one way to change nothing
    f@withrevert(e2, args);
    assert accessControlManager() == manager0;
    assert owner() == 0 && pendingOwner() == 0;
}

/// The owner renounces while a pending owner is named, and batchers can still be added
rule renouncedOwnershipFreezesManagerSatisfy(env e1, env e2, address[] accounts) {
    address owner0 = owner();
    address pending0 = pendingOwner();
    renounceOwnership(e1);
    addAuthorizedBatchers(e2, accounts);
    satisfy owner0 != 0 && pending0 != 0 && owner() == 0 && pendingOwner() == 0;
}
