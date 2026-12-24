/*
 * AccessControlManager call permissions: who can give and revoke them, and when a call is allowed.
 *
 * A permission is the role with id keccak256(contract address followed by the function signature), read through
 * `roleFor` in AccessControlManagerHarness.sol. Contract address 0 is the wildcard: it counts for every contract.
 * As usual for the Prover, two different inputs never hash to the same value, and no hash is 0.
 *
 * Limits: signatures of at most 140 bytes (`hashing_length_bound` 160 in the conf, less the 20 address bytes). Loops
 * run up to 65 times, which covers the 64 hex digits of the role in the error text of a denied call.
 */

methods {
    function roleFor(address, string) external returns (bytes32) envfree;
    function hasPermission(address, address, string) external returns (bool) envfree;
}

definition ADMIN() returns bytes32 = to_bytes32(0);
definition isMember(bytes32 role, address account) returns bool = currentContract._roles[role].members[account];

/// Role of a permission. Its admin is the default admin role
function permissionRole(address target, string functionSig) returns bytes32 {
    // Scope: the hash limit in the header
    require functionSig.length <= 140;
    bytes32 role = roleFor(target, functionSig);
    // Shown by `everyRoleAdminIsDefaultAdmin` in AccessControlManagerRoles.spec
    require currentContract._roles[role].adminRole == ADMIN();
    return role;
}

/// `giveCallPermission` goes through exactly for a default admin. It gives the one permission to the one account and
/// changes no other membership of any role (AccessControlManager.sol:78, :79)
rule giveCallPermissionIsExact(
    env e, address target, string functionSig, address account, bytes32 otherRole, address other
) {
    bytes32 role = permissionRole(target, functionSig);
    bool callerIsAdmin = isMember(ADMIN(), e.msg.sender);
    bool other0 = isMember(otherRole, other);
    giveCallPermission@withrevert(e, target, functionSig, account);
    bool ran = !lastReverted;
    assert ran <=> callerIsAdmin && e.msg.value == 0;
    assert ran => isMember(role, account);
    assert otherRole != role || other != account => isMember(otherRole, other) == other0;
}

/// A caller who is no admin is denied. Also shows that the limits above keep denied calls in the check
rule giveCallPermissionIsExactSatisfy(env e, address target, string functionSig, address account) {
    bytes32 role = permissionRole(target, functionSig);
    bool callerIsAdmin = isMember(ADMIN(), e.msg.sender);
    bool member0 = isMember(role, account);
    giveCallPermission@withrevert(e, target, functionSig, account);
    satisfy lastReverted && !callerIsAdmin && !member0 && e.msg.value == 0 && functionSig.length == 17;
}

/// `revokeCallPermission` goes through exactly for a default admin. It takes the one permission from the one account
/// and changes no other membership of any role (AccessControlManager.sol:96, :97)
rule revokeCallPermissionIsExact(
    env e, address target, string functionSig, address account, bytes32 otherRole, address other
) {
    bytes32 role = permissionRole(target, functionSig);
    bool callerIsAdmin = isMember(ADMIN(), e.msg.sender);
    bool other0 = isMember(otherRole, other);
    revokeCallPermission@withrevert(e, target, functionSig, account);
    bool ran = !lastReverted;
    assert ran <=> callerIsAdmin && e.msg.value == 0;
    assert ran => !isMember(role, account);
    assert otherRole != role || other != account => isMember(otherRole, other) == other0;
}

rule revokeCallPermissionIsExactSatisfy(env e, address target, string functionSig, address account) {
    bytes32 role = permissionRole(target, functionSig);
    bool member0 = isMember(role, account);
    revokeCallPermission(e, target, functionSig, account);
    satisfy member0 && !isMember(role, account) && target != 0 && account != e.msg.sender && functionSig.length == 17;
}

/// A permission on one contract and signature is no permission on another contract or for another signature, and never
/// the default admin role. Giving or revoking it leaves all of those as they were (AccessControlManager.sol:78, :96)
rule permissionChangeStaysOnItsFunction(
    env e, bool give, address target, string functionSig, address account,
    address otherTarget, string otherSig, address other
) {
    // Scope: the hash limit in the header
    require functionSig.length <= 140 && otherSig.length <= 140;
    // Scenario under test: another contract or another signature. Two signatures differ exactly when their roles for one
    // same contract, here 0, differ
    require otherTarget != target || roleFor(0, otherSig) != roleFor(0, functionSig);
    bool other0 = hasPermission(other, otherTarget, otherSig);
    bool admin0 = isMember(ADMIN(), other);
    if (give) {
        giveCallPermission(e, target, functionSig, account);
    } else {
        revokeCallPermission(e, target, functionSig, account);
    }
    assert hasPermission(other, otherTarget, otherSig) == other0;
    assert isMember(ADMIN(), other) == admin0;
}

/// The account gets the permission on one contract and still lacks it on another one
rule permissionChangeStaysOnItsFunctionSatisfy(
    env e, address target, string functionSig, address account, address otherTarget
) {
    bool before = hasPermission(account, target, functionSig);
    giveCallPermission(e, target, functionSig, account);
    satisfy !before && hasPermission(account, target, functionSig) && otherTarget != target
        && !hasPermission(account, otherTarget, functionSig) && functionSig.length == 17;
}

/// A call is allowed exactly when the account holds the permission for the calling contract or for address 0. The
/// check itself never reverts (AccessControlManager.sol:110 to :116)
rule allowedExactlyWithPermissionOrWildcard(env e, address account, string functionSig) {
    bytes32 role = permissionRole(e.msg.sender, functionSig);
    bytes32 wildcard = permissionRole(0, functionSig);
    // A view call sends no BNB
    require e.msg.value == 0;
    bool allowed = isAllowedToCall@withrevert(e, account, functionSig);
    assert !lastReverted;
    assert allowed <=> isMember(role, account) || isMember(wildcard, account);
}

/// The wildcard alone is enough
rule allowedExactlyWithPermissionOrWildcardSatisfy(env e, address account, string functionSig) {
    bytes32 role = permissionRole(e.msg.sender, functionSig);
    bool allowed = isAllowedToCall(e, account, functionSig);
    satisfy allowed && e.msg.sender != 0 && !isMember(role, account) && functionSig.length == 17;
}

/// `hasPermission` is true exactly when the account holds the permission for the named contract. It never reverts and
/// does not count the wildcard (AccessControlManager.sol:133, :134)
rule hasPermissionIsExact(address account, address target, string functionSig) {
    bytes32 role = permissionRole(target, functionSig);
    bool held = hasPermission@withrevert(account, target, functionSig);
    assert !lastReverted;
    assert held <=> isMember(role, account);
}

/// The wildcard allows the call and `hasPermission` still answers no for the contract
rule hasPermissionIsExactSatisfy(env e, address account, string functionSig) {
    satisfy isAllowedToCall(e, account, functionSig) && !hasPermission(account, e.msg.sender, functionSig)
        && hasPermission(account, 0, functionSig);
}
