/*
 * AccessControlManager roles: who can give, revoke and renounce a role, and what each call changes.
 *
 * Roles are read straight from storage (`_roles`). `giveCallPermission` and `revokeCallPermission` are part of every
 * rule over all functions here. Their exact effect is in AccessControlManagerPermissions.spec.
 *
 * Limits: loops run up to 65 times, which covers the longest one, the 64 hex digits of the role in the error text of a
 * denied call. A lower bound would silently drop every denied call. Permission strings have at most 140 bytes.
 */

methods {
    function hasRole(bytes32, address) external returns (bool) envfree;
    function getRoleAdmin(bytes32) external returns (bytes32) envfree;
    function DEFAULT_ADMIN_ROLE() external returns (bytes32) envfree;
}

definition ADMIN() returns bytes32 = to_bytes32(0);
definition isMember(bytes32 role, address account) returns bool = currentContract._roles[role].members[account];
definition adminOf(bytes32 role) returns bytes32 = currentContract._roles[role].adminRole;

definition isGive(method f) returns bool =
    f.selector == sig:giveCallPermission(address,string,address).selector
    || f.selector == sig:grantRole(bytes32,address).selector;
definition isRevoke(method f) returns bool =
    f.selector == sig:revokeCallPermission(address,string,address).selector
    || f.selector == sig:revokeRole(bytes32,address).selector;

/// The default admin role is the admin of every role, itself included. No function can change that
/// (AccessControlManager.sol:52 never calls `_setRoleAdmin`, AccessControl.sol:215)
invariant everyRoleAdminIsDefaultAdmin(bytes32 role)
    adminOf(role) == ADMIN();

/// A role other than the default admin role gets a member and keeps its admin
rule everyRoleAdminIsDefaultAdminSatisfy(env e, bytes32 role, address account) {
    requireInvariant everyRoleAdminIsDefaultAdmin(role);
    bool member0 = isMember(role, account);
    grantRole(e, role, account);
    satisfy role != ADMIN() && !member0 && isMember(role, account) && adminOf(role) == ADMIN();
}

/// Right after deployment the deployer holds the default admin role, and nobody holds any other role
/// (AccessControlManager.sol:64). Only the constructor is checked here: the filter leaves no function that writes
invariant deployerStartsAsOnlyAdmin(address deployer, bytes32 role, address account)
    isMember(role, account) <=> role == ADMIN() && account == deployer
    filtered { f -> f.isView }
    {
        preserved constructor() with (env e) {
            // Names the deployer
            require e.msg.sender == deployer;
        }
    }

/// The first admin hands the admin role to a second account
rule deployerStartsAsOnlyAdminSatisfy(env e, address second) {
    requireInvariant everyRoleAdminIsDefaultAdmin(ADMIN());
    bool second0 = isMember(ADMIN(), second);
    grantRole(e, ADMIN(), second);
    satisfy isMember(ADMIN(), e.msg.sender) && second != e.msg.sender && !second0 && isMember(ADMIN(), second);
}

/// An account gets a role only from a default admin, through a give function. It loses a role only to a default admin
/// through a revoke function, or by renouncing it itself (AccessControl.sol:145, :160, :181). View and pure functions
/// are filtered: they change nothing
rule rolesChangeOnlyByAdminOrOwnRenounce(
    env e, method f, calldataarg args, bytes32 role, address account
) filtered { f -> !f.isView && !f.isPure } {
    requireInvariant everyRoleAdminIsDefaultAdmin(role);
    bool member0 = isMember(role, account);
    bool callerIsAdmin = isMember(ADMIN(), e.msg.sender);
    f(e, args);
    bool member1 = isMember(role, account);
    assert !member0 && member1 => callerIsAdmin && isGive(f);
    assert member0 && !member1 => (callerIsAdmin && isRevoke(f))
        || (f.selector == sig:renounceRole(bytes32,address).selector && e.msg.sender == account);
}

/// Each function that writes can change a membership
rule rolesChangeOnlyByAdminOrOwnRenounceSatisfy(
    env e, method f, calldataarg args, bytes32 role, address account
) filtered { f -> !f.isView && !f.isPure } {
    requireInvariant everyRoleAdminIsDefaultAdmin(role);
    bool member0 = isMember(role, account);
    f(e, args);
    satisfy member0 != isMember(role, account);
}

/// `grantRole` goes through exactly for a default admin, gives the one role to the one account and changes no other
/// membership (AccessControl.sol:145, :230)
rule grantRoleIsExact(env e, bytes32 role, address account, bytes32 otherRole, address other) {
    requireInvariant everyRoleAdminIsDefaultAdmin(role);
    bool callerIsAdmin = isMember(ADMIN(), e.msg.sender);
    bool other0 = isMember(otherRole, other);
    grantRole@withrevert(e, role, account);
    bool ran = !lastReverted;
    assert ran <=> callerIsAdmin && e.msg.value == 0;
    assert ran => isMember(role, account);
    assert otherRole != role || other != account => isMember(otherRole, other) == other0;
}

/// A caller who is no admin is denied. Also shows that the limits above keep denied calls in the check
rule grantRoleIsExactSatisfy(env e, bytes32 role, address account) {
    requireInvariant everyRoleAdminIsDefaultAdmin(role);
    bool callerIsAdmin = isMember(ADMIN(), e.msg.sender);
    grantRole@withrevert(e, role, account);
    satisfy lastReverted && !callerIsAdmin && e.msg.value == 0 && role != ADMIN();
}

/// `revokeRole` goes through exactly for a default admin, takes the one role from the one account and changes no other
/// membership (AccessControl.sol:160, :244)
rule revokeRoleIsExact(env e, bytes32 role, address account, bytes32 otherRole, address other) {
    requireInvariant everyRoleAdminIsDefaultAdmin(role);
    bool callerIsAdmin = isMember(ADMIN(), e.msg.sender);
    bool other0 = isMember(otherRole, other);
    revokeRole@withrevert(e, role, account);
    bool ran = !lastReverted;
    assert ran <=> callerIsAdmin && e.msg.value == 0;
    assert ran => !isMember(role, account);
    assert otherRole != role || other != account => isMember(otherRole, other) == other0;
}

/// One admin takes the admin role from another
rule revokeRoleIsExactSatisfy(env e, address account) {
    requireInvariant everyRoleAdminIsDefaultAdmin(ADMIN());
    bool member0 = isMember(ADMIN(), account);
    revokeRole(e, ADMIN(), account);
    satisfy member0 && account != e.msg.sender && !isMember(ADMIN(), account) && isMember(ADMIN(), e.msg.sender);
}

/// Anybody can renounce a role for itself and for nobody else. Only that membership changes
/// (AccessControl.sol:181, :183)
rule renounceRoleIsExact(env e, bytes32 role, address account, bytes32 otherRole, address other) {
    bool other0 = isMember(otherRole, other);
    renounceRole@withrevert(e, role, account);
    bool ran = !lastReverted;
    assert ran <=> account == e.msg.sender && e.msg.value == 0;
    assert ran => !isMember(role, account);
    assert otherRole != role || other != account => isMember(otherRole, other) == other0;
}

/// A holder who is no admin drops its role
rule renounceRoleIsExactSatisfy(env e, bytes32 role) {
    bool member0 = isMember(role, e.msg.sender);
    renounceRole(e, role, e.msg.sender);
    satisfy member0 && !isMember(role, e.msg.sender) && !isMember(ADMIN(), e.msg.sender);
}

/// The role getters answer what is stored, and the default admin role is id 0 (AccessControl.sol:58, :86, :130)
rule roleGettersAreExact(bytes32 role, address account) {
    assert hasRole(role, account) == isMember(role, account);
    assert getRoleAdmin(role) == adminOf(role);
    assert DEFAULT_ADMIN_ROLE() == ADMIN();
}

rule roleGettersAreExactSatisfy(bytes32 role, address account, address other) {
    satisfy role != ADMIN() && hasRole(role, account) && !hasRole(role, other);
}
