import "../helpers/InitializeOnce.spec";

/*
 * AccessControlledV8: the gate in front of every restricted function, and who can replace the Access Control Manager.
 *
 * The contract is abstract. AccessControlledV8Harness.sol adds the usual `initialize`, one gated setter, and the gate
 * with any permission string. The manager answers any value per manager address, calling contract, caller and string,
 * or reverts. So a gate that asks the wrong manager, for the wrong account or with the wrong string fails the rules.
 * The real manager is checked in AccessControlManagerPermissions.spec.
 *
 * Limits: permission strings of at most 160 bytes (`loop_iter` 5 and `hashing_length_bound` in the conf).
 */

methods {
    function value() external returns (uint256) envfree;
    function accessControlManager() external returns (address) envfree;
    function owner() external returns (address) envfree;
    function pendingOwner() external returns (address) envfree;

    function _.isAllowedToCall(address account, string functionSig) external with (env e)
        => managerAnswer(calledContract, e.msg.sender, account, functionSig) expect bool;
}

use rule initializeRunsOnce;
use rule initializeRunsOnceSatisfy;

/// Per manager, calling contract, caller and hash of the permission string
persistent ghost mapping(address => mapping(address => mapping(address => mapping(bytes32 => bool)))) allowedG;
/// The manager has no code or fails
persistent ghost mapping(address => bool) managerRevertsG;

function managerAnswer(address manager, address target, address account, string functionSig) returns bool {
    if (managerRevertsG[manager]) {
        revert();
    }
    return allowedG[manager][target][account][keccak256(functionSig)];
}

/// Whether the current manager answers yes for this caller and permission string on this contract
function gateOpen(address account, string functionSig) returns bool {
    address manager = currentContract._accessControlManager;
    return !managerRevertsG[manager] && allowedG[manager][currentContract][account][keccak256(functionSig)];
}

/// A gated function runs exactly when the current manager allows the caller with the function's own string
/// (AccessControlledV8.sol:75, :77)
rule gatedFunctionRunsExactlyWhenAllowed(env e, uint256 newValue) {
    bool allowed = gateOpen(e.msg.sender, "setValue(uint256)");
    setValue@withrevert(e, newValue);
    bool ran = !lastReverted;
    assert ran <=> allowed && e.msg.value == 0;
    assert ran => value() == newValue;
}

/// A denied caller is rejected
rule gatedFunctionRunsExactlyWhenAllowedSatisfy(env e, uint256 newValue) {
    bool allowed = gateOpen(e.msg.sender, "setValue(uint256)");
    bool managerFails = managerRevertsG[currentContract._accessControlManager];
    setValue@withrevert(e, newValue);
    satisfy lastReverted && !allowed && !managerFails && e.msg.value == 0;
}

/// The gate passes on any permission string unchanged (AccessControlledV8.sol:75)
rule gatePassesStringUnchanged(env e, string functionSig) {
    // Scope: the limit in the header
    require functionSig.length <= 160;
    bool allowed = gateOpen(e.msg.sender, functionSig);
    checkAccess@withrevert(e, functionSig);
    assert !lastReverted <=> allowed && e.msg.value == 0;
}

/// One string is allowed and another one is not, for the same caller. The other string is given by its hash
rule gatePassesStringUnchangedSatisfy(env e, string functionSig, bytes32 otherSigHash) {
    // Scope: the limit in the header
    require functionSig.length <= 160;
    bool allowed = gateOpen(e.msg.sender, functionSig);
    bool otherAllowed = allowedG[currentContract._accessControlManager][currentContract][e.msg.sender][otherSigHash];
    checkAccess@withrevert(e, functionSig);
    satisfy !lastReverted && allowed && !otherAllowed && functionSig.length != 0;
}

/// Only the owner replaces the manager, and it goes through exactly for a nonzero address. The owner stays
/// (AccessControlledV8.sol:48, :64, :66)
rule setAccessControlManagerIsExact(env e, address manager) {
    address owner0 = owner();
    address pending0 = pendingOwner();
    setAccessControlManager@withrevert(e, manager);
    bool ran = !lastReverted;
    assert ran <=> e.msg.sender == owner0 && manager != 0 && e.msg.value == 0;
    assert ran => accessControlManager() == manager && owner() == owner0 && pendingOwner() == pending0;
}

rule setAccessControlManagerIsExactSatisfy(env e, address manager) {
    address manager0 = accessControlManager();
    setAccessControlManager(e, manager);
    satisfy manager0 != 0 && manager != manager0 && accessControlManager() == manager && e.msg.sender != 0;
}

/// The manager changes only by the owner's `setAccessControlManager` or by `initialize`, which runs once, and never to
/// address 0 (AccessControlledV8.sol:38, :48, :64). View and pure functions are filtered: they change nothing
rule managerChangesOnlyByOwner(env e, method f, calldataarg args) filtered { f -> !f.isView && !f.isPure } {
    address manager0 = currentContract._accessControlManager;
    address owner0 = owner();
    f(e, args);
    address manager1 = currentContract._accessControlManager;
    assert manager1 != manager0 => manager1 != 0;
    assert manager1 != manager0 => f.selector == sig:initialize(address).selector
        || (f.selector == sig:setAccessControlManager(address).selector && e.msg.sender == owner0);
}

/// A gated call runs and the manager stays
rule managerChangesOnlyByOwnerSatisfy(env e, uint256 newValue) {
    address manager0 = currentContract._accessControlManager;
    uint256 value0 = value();
    setValue(e, newValue);
    satisfy manager0 != 0 && value0 != newValue && e.msg.sender != owner()
        && currentContract._accessControlManager == manager0;
}

/// Once `initialize` has run the manager is never address 0 (AccessControlledV8.sol:64)
invariant managerIsSetOnceInitialized()
    currentContract._initialized != 0 => currentContract._accessControlManager != 0;

rule managerIsSetOnceInitializedSatisfy(env e, address manager) {
    requireInvariant managerIsSetOnceInitialized();
    setAccessControlManager(e, manager);
    satisfy currentContract._initialized == 1 && currentContract._accessControlManager == manager;
}

/// `initialize` makes the caller the owner, leaves no pending owner and stores the manager. It rejects address 0
/// (AccessControlledV8.sol:33, :34, :64)
rule initializeSetsOwnerAndManager(env e, address manager) {
    initialize@withrevert(e, manager);
    bool ran = !lastReverted;
    assert ran => manager != 0 && owner() == e.msg.sender && pendingOwner() == 0
        && accessControlManager() == manager;
}

rule initializeSetsOwnerAndManagerSatisfy(env e, address manager) {
    address owner0 = owner();
    initialize(e, manager);
    satisfy owner0 == 0 && owner() == e.msg.sender && e.msg.sender != 0;
}

/// `transferOwnership` only names the next owner, and only the owner can call it (Ownable2StepUpgradeable.sol:42, :43)
rule transferOwnershipOnlyNamesNextOwner(env e, address next) {
    address owner0 = owner();
    transferOwnership@withrevert(e, next);
    bool ran = !lastReverted;
    assert ran <=> e.msg.sender == owner0 && e.msg.value == 0;
    assert ran => pendingOwner() == next && owner() == owner0;
}

rule transferOwnershipOnlyNamesNextOwnerSatisfy(env e, address next) {
    address owner0 = owner();
    transferOwnership(e, next);
    satisfy owner0 != 0 && next != 0 && next != owner0 && pendingOwner() == next && owner() == owner0;
}

/// Only the named next owner can accept, and becomes the owner (Ownable2StepUpgradeable.sol:61, :62)
rule acceptOwnershipNeedsPendingOwner(env e) {
    address pending0 = pendingOwner();
    acceptOwnership@withrevert(e);
    bool ran = !lastReverted;
    assert ran <=> e.msg.sender == pending0 && e.msg.value == 0;
    assert ran => owner() == e.msg.sender && pendingOwner() == 0;
}

rule acceptOwnershipNeedsPendingOwnerSatisfy(env e) {
    address owner0 = owner();
    acceptOwnership(e);
    satisfy e.msg.sender != 0 && owner0 != e.msg.sender && owner() == e.msg.sender;
}
